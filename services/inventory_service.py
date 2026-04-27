from typing import List, Optional, Tuple, Dict
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from models.inventory import (
    Supplier, IngredientCategory, Ingredient, Inventory, InventoryLog,
    UnitType, InventoryStatus
)
from models.food_safety import TemperatureLog, TemperatureType
from models.notification import Notification, NotificationType
from models.user import User, UserType
from datetime import datetime, date, timedelta
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)


class InventoryService:
    def __init__(self, db: Session):
        self.db = db

    def create_ingredient_category(self, name: str, description: str = None,
                                     parent_id: int = None, sort_order: int = 0) -> IngredientCategory:
        if self.db.query(IngredientCategory).filter(
            IngredientCategory.name == name,
            IngredientCategory.parent_id == parent_id
        ).first():
            raise ValueError(f"分类 '{name}' 已存在")
        
        if parent_id:
            parent = self.db.query(IngredientCategory).filter(
                IngredientCategory.id == parent_id
            ).first()
            if not parent:
                raise ValueError("父分类不存在")
        
        category = IngredientCategory(
            name=name,
            description=description,
            parent_id=parent_id,
            sort_order=sort_order
        )
        
        self.db.add(category)
        self.db.commit()
        self.db.refresh(category)
        return category

    def create_supplier(self, name: str, contact_person: str = None,
                         phone: str = None, email: str = None,
                         address: str = None, business_license: str = None,
                         health_certificate: str = None, rating: int = 3,
                         notes: str = None) -> Supplier:
        supplier = Supplier(
            name=name,
            contact_person=contact_person,
            phone=phone,
            email=email,
            address=address,
            business_license=business_license,
            health_certificate=health_certificate,
            rating=rating,
            notes=notes,
            is_active=True
        )
        
        self.db.add(supplier)
        self.db.commit()
        self.db.refresh(supplier)
        return supplier

    def create_ingredient(self, name: str, category_id: int, unit: UnitType,
                           minimum_stock: float = 0.0, maximum_stock: float = None,
                           default_price: float = 0.0, shelf_life_days: int = None,
                           description: str = None, supplier_ids: List[int] = None) -> Ingredient:
        category = self.db.query(IngredientCategory).filter(
            IngredientCategory.id == category_id
        ).first()
        if not category:
            raise ValueError("分类不存在")
        
        ingredient = Ingredient(
            name=name,
            category_id=category_id,
            unit=unit,
            minimum_stock=minimum_stock,
            maximum_stock=maximum_stock,
            default_price=default_price,
            shelf_life_days=shelf_life_days,
            description=description,
            is_active=True
        )
        
        if supplier_ids:
            suppliers = self.db.query(Supplier).filter(
                Supplier.id.in_(supplier_ids)
            ).all()
            ingredient.suppliers = suppliers
        
        self.db.add(ingredient)
        self.db.flush()
        
        inventory = Inventory(
            ingredient_id=ingredient.id,
            quantity=0.00,
            reserved_quantity=0.00,
            average_cost=0.0000,
            status=InventoryStatus.OUT_OF_STOCK
        )
        self.db.add(inventory)
        
        self.db.commit()
        self.db.refresh(ingredient)
        return ingredient

    def get_ingredient_by_id(self, ingredient_id: int) -> Optional[Ingredient]:
        return self.db.query(Ingredient).filter(Ingredient.id == ingredient_id).first()

    def get_inventory_by_ingredient(self, ingredient_id: int) -> Optional[Inventory]:
        return self.db.query(Inventory).filter(
            Inventory.ingredient_id == ingredient_id
        ).first()

    def update_stock(self, ingredient_id: int, quantity_change: float,
                     operation_type: str, operator_id: int = None,
                     reference_id: int = None, reference_type: str = None,
                     unit_cost: float = None, notes: str = None) -> Tuple[bool, str, Optional[Inventory]]:
        ingredient = self.get_ingredient_by_id(ingredient_id)
        if not ingredient:
            return False, "食材不存在", None
        
        inventory = self.get_inventory_by_ingredient(ingredient_id)
        if not inventory:
            inventory = Inventory(
                ingredient_id=ingredient_id,
                quantity=0.00,
                reserved_quantity=0.00,
                average_cost=0.0000,
                status=InventoryStatus.OUT_OF_STOCK
            )
            self.db.add(inventory)
            self.db.flush()
        
        quantity_before = float(inventory.quantity)
        quantity_after = quantity_before + quantity_change
        
        if quantity_after < 0:
            return False, "库存不足", None
        
        log = InventoryLog(
            inventory_id=inventory.id,
            ingredient_id=ingredient_id,
            operation_type=operation_type,
            reference_id=reference_id,
            reference_type=reference_type,
            quantity_before=quantity_before,
            quantity_change=quantity_change,
            quantity_after=quantity_after,
            unit_cost=unit_cost,
            operator_id=operator_id,
            notes=notes
        )
        self.db.add(log)
        
        inventory.quantity = quantity_after
        
        if quantity_change > 0 and unit_cost:
            old_total = quantity_before * float(inventory.average_cost)
            new_total = quantity_change * unit_cost
            if quantity_after > 0:
                inventory.average_cost = (old_total + new_total) / quantity_after
            inventory.last_purchase_price = unit_cost
            inventory.last_purchase_date = date.today()
        
        old_status = inventory.status
        
        if quantity_after <= 0:
            inventory.status = InventoryStatus.OUT_OF_STOCK
        elif quantity_after <= float(ingredient.minimum_stock):
            inventory.status = InventoryStatus.LOW_STOCK
        else:
            inventory.status = InventoryStatus.IN_STOCK
        
        inventory.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(inventory)
        
        if quantity_change < 0 and old_status == InventoryStatus.IN_STOCK:
            if inventory.status in [InventoryStatus.LOW_STOCK, InventoryStatus.OUT_OF_STOCK]:
                self._trigger_inventory_alert(ingredient, inventory)
        
        return True, "库存更新成功", inventory
    
    def _trigger_inventory_alert(self, ingredient: Ingredient, inventory: Inventory) -> None:
        try:
            cutoff_time = datetime.now() - timedelta(hours=4)
            
            existing_alert = self.db.query(Notification).filter(
                Notification.reference_id == ingredient.id,
                Notification.notification_type == NotificationType.INVENTORY,
                Notification.created_at >= cutoff_time
            ).first()
            
            if existing_alert:
                logger.info(f"Inventory alert for {ingredient.name} already sent recently, skipping")
                return
            
            admin_users = self.db.query(User).filter(
                User.user_type.in_([UserType.ADMIN, UserType.STAFF]),
                User.status == 'active'
            ).all()
            
            if not admin_users:
                logger.warning("No admin users found to notify inventory alert")
                return
            
            status_text = "库存预警" if inventory.status == InventoryStatus.LOW_STOCK else "库存耗尽"
            title = f"{status_text}: {ingredient.name}"
            content = (
                f"食材 {ingredient.name} 当前库存为 {float(inventory.quantity)} {ingredient.unit.value}，"
                f"低于最低库存 {float(ingredient.minimum_stock)} {ingredient.unit.value}，请及时补充。"
            )
            
            for admin in admin_users:
                notification = Notification(
                    user_id=admin.id,
                    title=title,
                    content=content,
                    notification_type=NotificationType.INVENTORY,
                    reference_id=ingredient.id,
                    reference_type="ingredient",
                    priority=1
                )
                self.db.add(notification)
            
            self.db.commit()
            logger.info(f"Inventory alert sent for {ingredient.name} to {len(admin_users)} admins")
            
        except Exception as e:
            logger.error(f"Error triggering inventory alert: {e}", exc_info=True)
            self.db.rollback()

    def check_low_stock(self) -> List[Dict]:
        low_stock_items = self.db.query(
            Inventory, Ingredient
        ).join(
            Ingredient, Inventory.ingredient_id == Ingredient.id
        ).filter(
            Inventory.quantity <= Ingredient.minimum_stock,
            Inventory.status.in_([InventoryStatus.LOW_STOCK, InventoryStatus.OUT_OF_STOCK]),
            Ingredient.is_active == True
        ).all()
        
        result = []
        for inventory, ingredient in low_stock_items:
            result.append({
                'ingredient_id': ingredient.id,
                'ingredient_name': ingredient.name,
                'category': ingredient.category.name if ingredient.category else None,
                'current_quantity': float(inventory.quantity),
                'minimum_stock': float(ingredient.minimum_stock),
                'unit': ingredient.unit.value,
                'status': inventory.status.value,
                'average_cost': float(inventory.average_cost)
            })
        
        return result

    def get_all_suppliers(self, is_active: bool = None) -> List[Supplier]:
        query = self.db.query(Supplier)
        if is_active is not None:
            query = query.filter(Supplier.is_active == is_active)
        return query.order_by(Supplier.name).all()

    def search_ingredients(self, keyword: str = None, category_id: int = None,
                            is_active: bool = True, page: int = 1,
                            page_size: int = 20) -> Tuple[List[Ingredient], int]:
        query = self.db.query(Ingredient)
        
        if keyword:
            query = query.filter(
                or_(
                    Ingredient.name.contains(keyword),
                    Ingredient.description.contains(keyword)
                )
            )
        
        if category_id:
            query = query.filter(Ingredient.category_id == category_id)
        
        if is_active is not None:
            query = query.filter(Ingredient.is_active == is_active)
        
        total = query.count()
        ingredients = query.order_by(Ingredient.name).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return ingredients, total

    def get_inventory_logs(self, ingredient_id: int = None,
                            start_date: date = None, end_date: date = None,
                            operation_type: str = None, page: int = 1,
                            page_size: int = 20) -> Tuple[List[InventoryLog], int]:
        query = self.db.query(InventoryLog)
        
        if ingredient_id:
            query = query.filter(InventoryLog.ingredient_id == ingredient_id)
        
        if start_date:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            query = query.filter(InventoryLog.created_at >= start_datetime)
        
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(InventoryLog.created_at <= end_datetime)
        
        if operation_type:
            query = query.filter(InventoryLog.operation_type == operation_type)
        
        total = query.count()
        logs = query.order_by(
            InventoryLog.created_at.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return logs, total

    def create_temperature_log(self, log_type: TemperatureType, temperature: float,
                                location: str = None, equipment_id: str = None,
                                equipment_name: str = None, min_temperature: float = None,
                                max_temperature: float = None, operator_id: int = None,
                                notes: str = None) -> TemperatureLog:
        log = TemperatureLog(
            log_date=datetime.now(),
            log_type=log_type,
            location=location,
            equipment_id=equipment_id,
            equipment_name=equipment_name,
            temperature=temperature,
            min_temperature=min_temperature,
            max_temperature=max_temperature,
            operator_id=operator_id,
            notes=notes
        )
        
        log.check_range()
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        
        return log

    def get_out_of_range_temperatures(self, log_type: TemperatureType = None,
                                        hours: int = 24) -> List[TemperatureLog]:
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        query = self.db.query(TemperatureLog).filter(
            TemperatureLog.log_date >= cutoff_time,
            TemperatureLog.is_out_of_range == True
        )
        
        if log_type:
            query = query.filter(TemperatureLog.log_type == log_type)
        
        return query.order_by(TemperatureLog.log_date.desc()).all()

    def get_inventory_summary(self) -> Dict:
        total_items = self.db.query(Ingredient).filter(
            Ingredient.is_active == True
        ).count()
        
        low_stock = self.db.query(Inventory).filter(
            Inventory.status == InventoryStatus.LOW_STOCK
        ).count()
        
        out_of_stock = self.db.query(Inventory).filter(
            Inventory.status == InventoryStatus.OUT_OF_STOCK
        ).count()
        
        total_value = self.db.query(
            func.sum(Inventory.quantity * Inventory.average_cost)
        ).scalar() or 0.0
        
        return {
            'total_items': total_items,
            'low_stock': low_stock,
            'out_of_stock': out_of_stock,
            'total_value': float(total_value)
        }

    def update_supplier_status(self, supplier_id: int, is_active: bool) -> Tuple[bool, str]:
        supplier = self.db.query(Supplier).filter(
            Supplier.id == supplier_id
        ).first()
        
        if not supplier:
            return False, "供应商不存在"
        
        supplier.is_active = is_active
        supplier.updated_at = datetime.now()
        self.db.commit()
        
        return True, f"供应商状态已更新为 {'激活' if is_active else '停用'}"
