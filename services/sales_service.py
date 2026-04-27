from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from models.user import User
from models.sales import (
    Menu, MenuItem, MenuStatus, MenuItemStatus,
    Transaction, TransactionItem, TransactionStatus, PaymentMethod,
    DailyReport
)
from models.subsidy import SubsidyUsage
from models.notification import Notification, NotificationType, Todo, TodoPriority
from utils.helpers import generate_order_no
from datetime import datetime, date, timedelta
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)


class SalesService:
    def __init__(self, db: Session):
        self.db = db

    def create_menu(self, name: str, menu_type: str = None,
                    effective_date: date = None, expire_date: date = None,
                    is_default: bool = False, creator_id: int = None) -> Menu:
        menu = Menu(
            name=name,
            code=f"MENU{datetime.now().strftime('%Y%m%d%H%M%S')}",
            menu_type=menu_type,
            effective_date=effective_date,
            expire_date=expire_date,
            is_default=is_default,
            status=MenuStatus.DRAFT,
            creator_id=creator_id
        )
        
        self.db.add(menu)
        self.db.commit()
        self.db.refresh(menu)
        return menu

    def add_menu_item(self, menu_id: int, name: str, price: float,
                      recipe_id: int = None, description: str = None,
                      category: str = None, member_price: float = None,
                      student_price: float = None, teacher_price: float = None,
                      daily_limit: int = None, sort_order: int = 0,
                      is_recommended: bool = False, is_new: bool = False,
                      tags: str = None, calories: float = None) -> MenuItem:
        menu = self.db.query(Menu).filter(Menu.id == menu_id).first()
        if not menu:
            raise ValueError("菜单不存在")
        
        menu_item = MenuItem(
            menu_id=menu_id,
            recipe_id=recipe_id,
            name=name,
            description=description,
            category=category,
            price=price,
            member_price=member_price,
            student_price=student_price,
            teacher_price=teacher_price,
            status=MenuItemStatus.AVAILABLE,
            sort_order=sort_order,
            daily_limit=daily_limit,
            daily_sold=0,
            is_recommended=is_recommended,
            is_new=is_new,
            tags=tags,
            calories=calories
        )
        
        self.db.add(menu_item)
        self.db.commit()
        self.db.refresh(menu_item)
        return menu_item

    def get_default_menu(self) -> Optional[Menu]:
        today = date.today()
        return self.db.query(Menu).filter(
            Menu.is_default == True,
            Menu.status == MenuStatus.PUBLISHED,
            and_(
                or_(Menu.effective_date.is_(None), Menu.effective_date <= today),
                or_(Menu.expire_date.is_(None), Menu.expire_date >= today)
            )
        ).first()

    def get_published_menus(self) -> List[Menu]:
        today = date.today()
        return self.db.query(Menu).filter(
            Menu.status == MenuStatus.PUBLISHED,
            and_(
                or_(Menu.effective_date.is_(None), Menu.effective_date <= today),
                or_(Menu.expire_date.is_(None), Menu.expire_date >= today)
            )
        ).order_by(Menu.is_default.desc()).all()

    def get_menu_items(self, menu_id: int, category: str = None,
                        status: MenuItemStatus = None) -> List[MenuItem]:
        query = self.db.query(MenuItem).filter(MenuItem.menu_id == menu_id)
        
        if category:
            query = query.filter(MenuItem.category == category)
        if status:
            query = query.filter(MenuItem.status == status)
        
        return query.order_by(MenuItem.sort_order).all()

    def get_price_for_user(self, menu_item: MenuItem, user: User) -> float:
        if user.user_type.value == 'student' and menu_item.student_price:
            return float(menu_item.student_price)
        elif user.user_type.value == 'teacher' and menu_item.teacher_price:
            return float(menu_item.teacher_price)
        elif menu_item.member_price:
            return float(menu_item.member_price)
        return float(menu_item.price)

    def create_transaction(self, user_id: int, items: List[dict],
                           payment_method: PaymentMethod, dining_hall: str = None,
                           window_no: str = None, operator_id: int = None,
                           terminal_id: str = None, order_source: str = "counter",
                           use_subsidy: bool = True, use_balance: bool = True) -> dict:
        from services.subsidy_service import SubsidyService
        
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return {"success": False, "message": "用户不存在"}
        
        total_amount = 0.00
        transaction_items = []
        
        for item in items:
            menu_item_id = item.get('menu_item_id')
            quantity = item.get('quantity', 1)
            
            menu_item = self.db.query(MenuItem).filter(MenuItem.id == menu_item_id).first()
            if not menu_item:
                return {"success": False, "message": f"菜品不存在: {menu_item_id}"}
            
            if menu_item.status != MenuItemStatus.AVAILABLE:
                return {"success": False, "message": f"菜品不可用: {menu_item.name}"}
            
            if menu_item.daily_limit and menu_item.daily_sold + quantity > menu_item.daily_limit:
                return {"success": False, "message": f"菜品{menu_item.name}今日已售罄"}
            
            unit_price = self.get_price_for_user(menu_item, user)
            original_price = float(menu_item.price)
            discount_amount = (original_price - unit_price) * quantity
            item_total = unit_price * quantity
            
            total_amount += item_total
            
            transaction_items.append({
                'menu_item_id': menu_item_id,
                'menu_item': menu_item,
                'quantity': quantity,
                'unit_price': unit_price,
                'original_price': original_price,
                'discount_amount': discount_amount,
                'total_amount': item_total
            })
        
        subsidy_used = 0.00
        balance_used = 0.00
        cash_used = 0.00
        discount_amount = 0.00
        
        subsidy_service = SubsidyService(self.db)
        
        if use_subsidy and total_amount > 0:
            current_subsidy = subsidy_service.get_current_month_subsidy(user_id)
            if current_subsidy and float(current_subsidy.remaining_amount) > 0:
                available, _ = subsidy_service.check_subsidy_availability(
                    user_id, min(total_amount, float(current_subsidy.remaining_amount))
                )
                
                if available:
                    subsidy_used = min(total_amount, float(current_subsidy.remaining_amount))
        
        remaining_after_subsidy = total_amount - subsidy_used
        
        if use_balance and remaining_after_subsidy > 0 and float(user.balance) > 0:
            balance_used = min(remaining_after_subsidy, float(user.balance))
        
        remaining_after_balance = remaining_after_subsidy - balance_used
        
        if remaining_after_balance > 0:
            cash_used = remaining_after_balance
            if payment_method not in [PaymentMethod.CASH, PaymentMethod.ALIPAY, PaymentMethod.WECHAT]:
                payment_method = PaymentMethod.CASH
        
        if total_amount > 0:
            user_balance_needed = balance_used
            if float(user.balance) < user_balance_needed:
                return {"success": False, "message": "余额不足"}
        
        transaction = Transaction(
            transaction_no=generate_order_no("TXN"),
            user_id=user_id,
            card_number=user.card_number,
            status=TransactionStatus.COMPLETED,
            payment_method=payment_method,
            total_amount=total_amount,
            discount_amount=discount_amount,
            subsidy_used=subsidy_used,
            balance_used=balance_used,
            cash_used=cash_used,
            paid_amount=total_amount,
            change_amount=0.00,
            dining_hall=dining_hall,
            window_no=window_no,
            operator_id=operator_id,
            terminal_id=terminal_id,
            order_source=order_source
        )
        
        self.db.add(transaction)
        self.db.flush()
        
        for item in transaction_items:
            transaction_item = TransactionItem(
                transaction_id=transaction.id,
                menu_item_id=item['menu_item_id'],
                item_name=item['menu_item'].name,
                quantity=item['quantity'],
                unit_price=item['unit_price'],
                original_price=item['original_price'],
                discount_amount=item['discount_amount'],
                total_amount=item['total_amount']
            )
            self.db.add(transaction_item)
            
            menu_item = item['menu_item']
            menu_item.daily_sold = (menu_item.daily_sold or 0) + item['quantity']
            
            if menu_item.daily_limit and menu_item.daily_sold >= menu_item.daily_limit:
                menu_item.status = MenuItemStatus.SOLD_OUT
        
        if subsidy_used > 0:
            success, message = subsidy_service.use_subsidy(
                user_id=user_id,
                amount=subsidy_used,
                transaction_id=transaction.id,
                operator_id=operator_id,
                terminal_id=terminal_id
            )
            if not success:
                self.db.rollback()
                return {"success": False, "message": message}
        
        if balance_used > 0:
            user.balance = float(user.balance) - balance_used
        
        self.db.commit()
        self.db.refresh(transaction)
        
        self._send_transaction_notification(transaction, user, transaction_items, subsidy_used, balance_used)
        self._create_evaluation_reminder(transaction, user)
        
        return {
            "success": True,
            "transaction": transaction,
            "items": transaction_items,
            "payment_details": {
                "total_amount": total_amount,
                "subsidy_used": subsidy_used,
                "balance_used": balance_used,
                "cash_used": cash_used
            }
        }
    
    def _send_transaction_notification(self, transaction: Transaction, user: User,
                                        items: List[dict], subsidy_used: float,
                                        balance_used: float) -> None:
        try:
            title = "消费通知"
            
            content_parts = [f"您在食堂消费了 {transaction.total_amount} 元"]
            
            item_names = ", ".join([f"{item['menu_item'].name} x{item['quantity']}" for item in items[:3]])
            if len(items) > 3:
                item_names += f" 等{len(items)}项"
            content_parts.append(f"商品: {item_names}")
            
            payment_parts = []
            if subsidy_used > 0:
                payment_parts.append(f"补贴: {subsidy_used} 元")
            if balance_used > 0:
                payment_parts.append(f"余额: {balance_used} 元")
            if transaction.cash_used and float(transaction.cash_used) > 0:
                payment_parts.append(f"现金/第三方: {transaction.cash_used} 元")
            
            if payment_parts:
                content_parts.append("支付方式: " + "，".join(payment_parts))
            
            content_parts.append(f"交易号: {transaction.transaction_no}")
            content_parts.append(f"时间: {transaction.created_at}")
            
            content = "\n".join(content_parts)
            
            notification = Notification(
                user_id=user.id,
                title=title,
                content=content,
                notification_type=NotificationType.SALES,
                reference_id=transaction.id,
                reference_type="transaction",
                priority=0
            )
            
            self.db.add(notification)
            self.db.commit()
            
            logger.info(f"Transaction notification sent to user {user.id} for transaction {transaction.transaction_no}")
            
        except Exception as e:
            logger.error(f"Error sending transaction notification: {e}", exc_info=True)
            self.db.rollback()
    
    def _create_evaluation_reminder(self, transaction: Transaction, user: User) -> None:
        try:
            existing_todo = self.db.query(Todo).filter(
                Todo.user_id == user.id,
                Todo.reference_id == transaction.id,
                Todo.reference_type == "meal_evaluation"
            ).first()
            
            if existing_todo:
                return
            
            due_date = datetime.now() + timedelta(hours=24)
            
            todo = Todo(
                user_id=user.id,
                title="用餐评价待填",
                description=f"请对您在 {transaction.created_at.strftime('%Y-%m-%d %H:%M')} 的用餐进行评价",
                status="pending",
                priority=TodoPriority.LOW,
                category="meal_evaluation",
                reference_id=transaction.id,
                reference_type="meal_evaluation",
                action_url=f"/transactions/{transaction.id}/evaluate",
                action_text="去评价",
                due_date=due_date
            )
            
            self.db.add(todo)
            
            notification = Notification(
                user_id=user.id,
                title="用餐评价待填",
                content=f"感谢您的用餐！请对本次用餐进行评价，帮助我们改进服务。",
                notification_type=NotificationType.MESSAGE,
                reference_id=transaction.id,
                reference_type="meal_evaluation",
                action_url=f"/transactions/{transaction.id}/evaluate",
                action_text="去评价",
                priority=0
            )
            
            self.db.add(notification)
            self.db.commit()
            
            logger.info(f"Evaluation reminder created for user {user.id}, transaction {transaction.transaction_no}")
            
        except Exception as e:
            logger.error(f"Error creating evaluation reminder: {e}", exc_info=True)
            self.db.rollback()

    def get_transaction_by_id(self, transaction_id: int) -> Optional[Transaction]:
        return self.db.query(Transaction).filter(Transaction.id == transaction_id).first()

    def get_transactions_by_user(self, user_id: int, start_date: date = None,
                                   end_date: date = None, page: int = 1,
                                   page_size: int = 20) -> tuple:
        query = self.db.query(Transaction).filter(Transaction.user_id == user_id)
        
        if start_date:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            query = query.filter(Transaction.created_at >= start_datetime)
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(Transaction.created_at <= end_datetime)
        
        total = query.count()
        transactions = query.order_by(Transaction.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return transactions, total

    def cancel_transaction(self, transaction_id: int, reason: str,
                            cancelled_by_id: int = None) -> tuple:
        transaction = self.get_transaction_by_id(transaction_id)
        
        if not transaction:
            return False, "交易不存在"
        
        if transaction.status == TransactionStatus.CANCELLED:
            return False, "交易已被取消"
        
        if transaction.status == TransactionStatus.REFUNDED:
            return False, "交易已退款"
        
        transaction.status = TransactionStatus.CANCELLED
        transaction.cancelled_by_id = cancelled_by_id
        transaction.cancelled_at = datetime.now()
        transaction.cancel_reason = reason
        
        if float(transaction.balance_used) > 0:
            user = self.db.query(User).filter(User.id == transaction.user_id).first()
            if user:
                user.balance = float(user.balance) + float(transaction.balance_used)
        
        if float(transaction.subsidy_used) > 0:
            usage = self.db.query(SubsidyUsage).filter(
                SubsidyUsage.transaction_id == transaction_id
            ).first()
            if usage:
                user_subsidy = self.db.query(SubsidyUsage).filter(
                    SubsidyUsage.id == usage.id
                ).first()
                if user_subsidy and user_subsidy.user_subsidy:
                    subsidy = user_subsidy.user_subsidy
                    subsidy.used_amount = float(subsidy.used_amount) - float(usage.amount)
                    subsidy.remaining_amount = float(subsidy.remaining_amount) + float(usage.amount)
        
        self.db.commit()
        return True, "交易已取消"

    def generate_daily_report(self, report_date: date = None) -> DailyReport:
        if report_date is None:
            report_date = date.today()
        
        existing = self.db.query(DailyReport).filter(
            DailyReport.report_date == report_date
        ).first()
        
        if existing:
            return existing
        
        start_datetime = datetime.combine(report_date, datetime.min.time())
        end_datetime = datetime.combine(report_date, datetime.max.time())
        
        transactions = self.db.query(Transaction).filter(
            Transaction.created_at >= start_datetime,
            Transaction.created_at <= end_datetime,
            Transaction.status == TransactionStatus.COMPLETED
        ).all()
        
        total_transactions = len(transactions)
        total_amount = sum(float(t.total_amount) for t in transactions)
        total_subsidy_used = sum(float(t.subsidy_used) for t in transactions)
        total_balance_used = sum(float(t.balance_used) for t in transactions)
        total_cash_used = sum(float(t.cash_used) for t in transactions)
        
        student_count = 0
        teacher_count = 0
        staff_count = 0
        other_count = 0
        
        for t in transactions:
            if t.user:
                ut = t.user.user_type.value
                if ut == 'student':
                    student_count += 1
                elif ut == 'teacher':
                    teacher_count += 1
                elif ut == 'staff':
                    staff_count += 1
                else:
                    other_count += 1
        
        average_spending = total_amount / total_transactions if total_transactions > 0 else 0.00
        
        report = DailyReport(
            report_date=report_date,
            total_transactions=total_transactions,
            total_amount=total_amount,
            total_subsidy_used=total_subsidy_used,
            total_balance_used=total_balance_used,
            total_cash_used=total_cash_used,
            student_count=student_count,
            teacher_count=teacher_count,
            staff_count=staff_count,
            other_count=other_count,
            average_spending=average_spending
        )
        
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        
        return report

    def get_daily_report(self, report_date: date = None) -> Optional[DailyReport]:
        if report_date is None:
            report_date = date.today()
        
        return self.db.query(DailyReport).filter(
            DailyReport.report_date == report_date
        ).first()

    def update_menu_item_status(self, menu_item_id: int, status: MenuItemStatus) -> tuple:
        menu_item = self.db.query(MenuItem).filter(MenuItem.id == menu_item_id).first()
        
        if not menu_item:
            return False, "菜品不存在"
        
        menu_item.status = status
        menu_item.updated_at = datetime.now()
        self.db.commit()
        
        return True, f"菜品状态已更新为: {status.value}"
