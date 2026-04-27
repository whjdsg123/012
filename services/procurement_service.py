from typing import List, Optional, Tuple, Dict
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from models.procurement import (
    PurchasePlan, PurchasePlanItem, PurchasePlanStatus,
    PurchaseOrder, PurchaseOrderItem, PurchaseOrderStatus,
    PurchaseReceive, PurchaseReceiveStatus
)
from models.inventory import Supplier, Ingredient, Inventory, InventoryLog
from datetime import datetime, date
from utils.helpers import generate_order_no


class ProcurementService:
    def __init__(self, db: Session):
        self.db = db

    def create_purchase_plan(self, plan_date: date, title: str,
                               description: str = None, creator_id: int = None) -> PurchasePlan:
        plan = PurchasePlan(
            plan_no=generate_order_no("PP"),
            plan_date=plan_date,
            title=title,
            description=description,
            status=PurchasePlanStatus.DRAFT,
            creator_id=creator_id
        )
        
        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)
        return plan

    def add_plan_item(self, plan_id: int, ingredient_id: int, quantity: float,
                       estimated_price: float = 0.0, required_date: date = None,
                       purpose: str = None, sort_order: int = 0) -> PurchasePlanItem:
        plan = self.db.query(PurchasePlan).filter(
            PurchasePlan.id == plan_id
        ).first()
        if not plan:
            raise ValueError("采购计划不存在")
        
        if plan.status != PurchasePlanStatus.DRAFT:
            raise ValueError("只能修改草稿状态的采购计划")
        
        ingredient = self.db.query(Ingredient).filter(
            Ingredient.id == ingredient_id
        ).first()
        if not ingredient:
            raise ValueError("食材不存在")
        
        item = PurchasePlanItem(
            plan_id=plan_id,
            ingredient_id=ingredient_id,
            quantity=quantity,
            unit=ingredient.unit.value,
            estimated_price=estimated_price,
            estimated_total=quantity * estimated_price,
            required_date=required_date,
            purpose=purpose,
            sort_order=sort_order
        )
        
        self.db.add(item)
        self.db.flush()
        
        self._update_plan_totals(plan_id)
        
        self.db.commit()
        self.db.refresh(item)
        return item

    def _update_plan_totals(self, plan_id: int):
        items = self.db.query(PurchasePlanItem).filter(
            PurchasePlanItem.plan_id == plan_id
        ).all()
        
        total = sum(float(item.estimated_total) for item in items)
        
        plan = self.db.query(PurchasePlan).filter(
            PurchasePlan.id == plan_id
        ).first()
        
        if plan:
            plan.estimated_total = total

    def submit_plan(self, plan_id: int) -> Tuple[bool, str]:
        plan = self.db.query(PurchasePlan).filter(
            PurchasePlan.id == plan_id
        ).first()
        
        if not plan:
            return False, "采购计划不存在"
        
        if plan.status != PurchasePlanStatus.DRAFT:
            return False, f"采购计划状态为 {plan.status.value}，不能提交"
        
        items = self.db.query(PurchasePlanItem).filter(
            PurchasePlanItem.plan_id == plan_id
        ).all()
        
        if not items:
            return False, "采购计划不能为空，请先添加采购项"
        
        plan.status = PurchasePlanStatus.SUBMITTED
        plan.updated_at = datetime.now()
        
        self.db.commit()
        return True, "采购计划已提交"

    def approve_plan(self, plan_id: int, reviewer_id: int = None,
                     review_comment: str = None) -> Tuple[bool, str]:
        plan = self.db.query(PurchasePlan).filter(
            PurchasePlan.id == plan_id
        ).first()
        
        if not plan:
            return False, "采购计划不存在"
        
        if plan.status != PurchasePlanStatus.SUBMITTED:
            return False, f"采购计划状态为 {plan.status.value}，不能审批"
        
        plan.status = PurchasePlanStatus.APPROVED
        plan.reviewer_id = reviewer_id
        plan.review_comment = review_comment
        plan.reviewed_at = datetime.now()
        plan.updated_at = datetime.now()
        
        self.db.commit()
        return True, "采购计划已批准"

    def reject_plan(self, plan_id: int, reviewer_id: int = None,
                    review_comment: str = None) -> Tuple[bool, str]:
        if not review_comment:
            return False, "请提供拒绝原因"
        
        plan = self.db.query(PurchasePlan).filter(
            PurchasePlan.id == plan_id
        ).first()
        
        if not plan:
            return False, "采购计划不存在"
        
        if plan.status != PurchasePlanStatus.SUBMITTED:
            return False, f"采购计划状态为 {plan.status.value}，不能拒绝"
        
        plan.status = PurchasePlanStatus.REJECTED
        plan.reviewer_id = reviewer_id
        plan.review_comment = review_comment
        plan.reviewed_at = datetime.now()
        plan.updated_at = datetime.now()
        
        self.db.commit()
        return True, "采购计划已拒绝"

    def create_purchase_order(self, plan_id: int, supplier_id: int,
                                order_date: date, expected_delivery_date: date = None,
                                title: str = None, description: str = None,
                                creator_id: int = None) -> PurchaseOrder:
        if plan_id:
            plan = self.db.query(PurchasePlan).filter(
                PurchasePlan.id == plan_id
            ).first()
            if not plan:
                raise ValueError("采购计划不存在")
            if plan.status != PurchasePlanStatus.APPROVED:
                raise ValueError("采购计划未批准，不能创建订单")
        
        supplier = self.db.query(Supplier).filter(
            Supplier.id == supplier_id
        ).first()
        if not supplier:
            raise ValueError("供应商不存在")
        if not supplier.is_active:
            raise ValueError("供应商已停用")
        
        order = PurchaseOrder(
            order_no=generate_order_no("PO"),
            plan_id=plan_id,
            supplier_id=supplier_id,
            order_date=order_date,
            expected_delivery_date=expected_delivery_date,
            title=title,
            description=description,
            status=PurchaseOrderStatus.DRAFT,
            creator_id=creator_id
        )
        
        self.db.add(order)
        self.db.commit()
        self.db.refresh(order)
        return order

    def add_order_item(self, order_id: int, ingredient_id: int, quantity: float,
                        unit_price: float = 0.0, sort_order: int = 0,
                        notes: str = None) -> PurchaseOrderItem:
        order = self.db.query(PurchaseOrder).filter(
            PurchaseOrder.id == order_id
        ).first()
        if not order:
            raise ValueError("采购订单不存在")
        
        if order.status != PurchaseOrderStatus.DRAFT:
            raise ValueError("只能修改草稿状态的采购订单")
        
        ingredient = self.db.query(Ingredient).filter(
            Ingredient.id == ingredient_id
        ).first()
        if not ingredient:
            raise ValueError("食材不存在")
        
        item = PurchaseOrderItem(
            order_id=order_id,
            ingredient_id=ingredient_id,
            quantity=quantity,
            unit=ingredient.unit.value,
            unit_price=unit_price,
            total_amount=quantity * unit_price,
            received_quantity=0.00,
            rejected_quantity=0.00,
            sort_order=sort_order,
            notes=notes
        )
        
        self.db.add(item)
        self.db.flush()
        
        self._update_order_totals(order_id)
        
        self.db.commit()
        self.db.refresh(item)
        return item

    def _update_order_totals(self, order_id: int):
        items = self.db.query(PurchaseOrderItem).filter(
            PurchaseOrderItem.order_id == order_id
        ).all()
        
        total = sum(float(item.total_amount) for item in items)
        
        order = self.db.query(PurchaseOrder).filter(
            PurchaseOrder.id == order_id
        ).first()
        
        if order:
            order.total_amount = total
            order.final_amount = total - float(order.discount_amount) + float(order.tax_amount)

    def issue_order(self, order_id: int) -> Tuple[bool, str]:
        order = self.db.query(PurchaseOrder).filter(
            PurchaseOrder.id == order_id
        ).first()
        
        if not order:
            return False, "采购订单不存在"
        
        if order.status != PurchaseOrderStatus.DRAFT:
            return False, f"采购订单状态为 {order.status.value}，不能下发"
        
        items = self.db.query(PurchaseOrderItem).filter(
            PurchaseOrderItem.order_id == order_id
        ).all()
        
        if not items:
            return False, "采购订单不能为空，请先添加采购项"
        
        order.status = PurchaseOrderStatus.ISSUED
        order.updated_at = datetime.now()
        
        self.db.commit()
        return True, "采购订单已下发"

    def confirm_order(self, order_id: int, confirmed_by_id: int = None) -> Tuple[bool, str]:
        order = self.db.query(PurchaseOrder).filter(
            PurchaseOrder.id == order_id
        ).first()
        
        if not order:
            return False, "采购订单不存在"
        
        if order.status != PurchaseOrderStatus.ISSUED:
            return False, f"采购订单状态为 {order.status.value}，不能确认"
        
        order.status = PurchaseOrderStatus.CONFIRMED
        order.confirmed_by_id = confirmed_by_id
        order.confirmed_at = datetime.now()
        order.updated_at = datetime.now()
        
        self.db.commit()
        return True, "采购订单已确认"

    def receive_order_item(self, order_id: int, ingredient_id: int,
                            received_quantity: float, rejected_quantity: float = 0.0,
                            batch_no: str = None, production_date: date = None,
                            expiry_date: date = None, inspector_id: int = None,
                            warehouse_keeper_id: int = None, storage_location: str = None,
                            notes: str = None) -> Tuple[bool, str]:
        order = self.db.query(PurchaseOrder).filter(
            PurchaseOrder.id == order_id
        ).first()
        
        if not order:
            return False, "采购订单不存在"
        
        if order.status not in [PurchaseOrderStatus.CONFIRMED, PurchaseOrderStatus.PARTIALLY_RECEIVED]:
            return False, f"采购订单状态为 {order.status.value}，不能入库"
        
        order_item = self.db.query(PurchaseOrderItem).filter(
            PurchaseOrderItem.order_id == order_id,
            PurchaseOrderItem.ingredient_id == ingredient_id
        ).first()
        
        if not order_item:
            return False, "采购订单中没有该食材"
        
        total_received = float(order_item.received_quantity) + received_quantity
        if total_received > float(order_item.quantity):
            return False, f"入库数量超过订单数量，订单数量: {order_item.quantity}，已入库: {order_item.received_quantity}"
        
        status = PurchaseReceiveStatus.PASSED if rejected_quantity == 0 else PurchaseReceiveStatus.WARNING
        
        receive = PurchaseReceive(
            receive_no=generate_order_no("PR"),
            order_id=order_id,
            ingredient_id=ingredient_id,
            receive_date=date.today(),
            batch_no=batch_no,
            production_date=production_date,
            expiry_date=expiry_date,
            ordered_quantity=float(order_item.quantity),
            received_quantity=received_quantity,
            rejected_quantity=rejected_quantity,
            unit=order_item.unit,
            unit_price=float(order_item.unit_price),
            total_amount=received_quantity * float(order_item.unit_price),
            status=status,
            inspector_id=inspector_id,
            warehouse_keeper_id=warehouse_keeper_id,
            storage_location=storage_location,
            notes=notes
        )
        
        self.db.add(receive)
        self.db.flush()
        
        order_item.received_quantity = total_received
        order_item.rejected_quantity = float(order_item.rejected_quantity) + rejected_quantity
        
        from services.inventory_service import InventoryService
        inventory_service = InventoryService(self.db)
        
        if received_quantity > 0:
            success, message, inventory = inventory_service.update_stock(
                ingredient_id=ingredient_id,
                quantity_change=received_quantity,
                operation_type="purchase_receive",
                reference_id=receive.id,
                reference_type="purchase_receive",
                unit_cost=float(order_item.unit_price),
                operator_id=warehouse_keeper_id
            )
            
            if not success:
                self.db.rollback()
                return False, message
        
        all_items = self.db.query(PurchaseOrderItem).filter(
            PurchaseOrderItem.order_id == order_id
        ).all()
        
        all_received = all(
            float(item.received_quantity) >= float(item.quantity)
            for item in all_items
        )
        
        if all_received:
            order.status = PurchaseOrderStatus.RECEIVED
        else:
            order.status = PurchaseOrderStatus.PARTIALLY_RECEIVED
        
        order.updated_at = datetime.now()
        
        self.db.commit()
        return True, "入库成功"

    def get_purchase_plans(self, status: PurchasePlanStatus = None,
                            creator_id: int = None, start_date: date = None,
                            end_date: date = None, page: int = 1,
                            page_size: int = 20) -> Tuple[List[PurchasePlan], int]:
        query = self.db.query(PurchasePlan)
        
        if status:
            query = query.filter(PurchasePlan.status == status)
        
        if creator_id:
            query = query.filter(PurchasePlan.creator_id == creator_id)
        
        if start_date:
            query = query.filter(PurchasePlan.plan_date >= start_date)
        
        if end_date:
            query = query.filter(PurchasePlan.plan_date <= end_date)
        
        total = query.count()
        plans = query.order_by(
            PurchasePlan.plan_date.desc(),
            PurchasePlan.created_at.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return plans, total

    def get_purchase_orders(self, status: PurchaseOrderStatus = None,
                              supplier_id: int = None, plan_id: int = None,
                              start_date: date = None, end_date: date = None,
                              page: int = 1, page_size: int = 20) -> Tuple[List[PurchaseOrder], int]:
        query = self.db.query(PurchaseOrder)
        
        if status:
            query = query.filter(PurchaseOrder.status == status)
        
        if supplier_id:
            query = query.filter(PurchaseOrder.supplier_id == supplier_id)
        
        if plan_id:
            query = query.filter(PurchaseOrder.plan_id == plan_id)
        
        if start_date:
            query = query.filter(PurchaseOrder.order_date >= start_date)
        
        if end_date:
            query = query.filter(PurchaseOrder.order_date <= end_date)
        
        total = query.count()
        orders = query.order_by(
            PurchaseOrder.order_date.desc(),
            PurchaseOrder.created_at.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return orders, total

    def get_plan_by_id(self, plan_id: int) -> Optional[PurchasePlan]:
        return self.db.query(PurchasePlan).filter(
            PurchasePlan.id == plan_id
        ).first()

    def get_order_by_id(self, order_id: int) -> Optional[PurchaseOrder]:
        return self.db.query(PurchaseOrder).filter(
            PurchaseOrder.id == order_id
        ).first()
