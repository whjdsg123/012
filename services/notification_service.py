from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from models.user import User
from models.notification import (
    Notification, NotificationType, NotificationChannel,
    Todo, TodoStatus, TodoPriority, NotificationTemplate
)
from datetime import datetime, date, timedelta
from utils.helpers import generate_random_string


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    def create_notification(self, user_id: int, title: str, content: str = None,
                              notification_type: NotificationType = NotificationType.SYSTEM,
                              channel: NotificationChannel = NotificationChannel.IN_APP,
                              reference_id: int = None, reference_type: str = None,
                              action_url: str = None, action_text: str = None,
                              metadata: Dict = None, expires_at: datetime = None,
                              priority: int = 0) -> Notification:
        notification = Notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type=notification_type,
            channel=channel,
            reference_id=reference_id,
            reference_type=reference_type,
            action_url=action_url,
            action_text=action_text,
            metadata=metadata,
            expires_at=expires_at,
            priority=priority
        )
        
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        
        return notification

    def send_notification_to_users(self, user_ids: List[int], title: str, content: str = None,
                                      notification_type: NotificationType = NotificationType.SYSTEM,
                                      channel: NotificationChannel = NotificationChannel.IN_APP,
                                      **kwargs) -> int:
        count = 0
        for user_id in user_ids:
            try:
                self.create_notification(
                    user_id=user_id,
                    title=title,
                    content=content,
                    notification_type=notification_type,
                    channel=channel,
                    **kwargs
                )
                count += 1
            except Exception as e:
                print(f"Failed to send notification to user {user_id}: {e}")
        
        return count

    def broadcast_notification(self, title: str, content: str = None,
                           notification_type: NotificationType = NotificationType.SYSTEM,
                           user_type: str = None, **kwargs) -> int:
        query = self.db.query(User)
        if user_type:
            query = query.filter(User.user_type == user_type)
        
        users = query.all()
        user_ids = [u.id for u in users]
        
        return self.send_notification_to_users(
            user_ids=user_ids,
            title=title,
            content=content,
            notification_type=notification_type,
            **kwargs
        )

    def get_user_notifications(self, user_id: int, is_read: bool = None,
                                 notification_type: NotificationType = None,
                                 page: int = 1, page_size: int = 20) -> tuple:
        query = self.db.query(Notification).filter(Notification.user_id == user_id)
        
        if is_read is not None:
            query = query.filter(Notification.is_read == is_read)
        
        if notification_type:
            query = query.filter(Notification.notification_type == notification_type)
        
        total = query.count()
        notifications = query.order_by(
            Notification.priority.desc(),
            Notification.created_at.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return notifications, total

    def mark_as_read(self, notification_id: int, user_id: int) -> tuple:
        notification = self.db.query(Notification).filter(
            Notification.id == notification_id,
            Notification.user_id == user_id
        ).first()
        
        if not notification:
            return False, "通知不存在"
        
        notification.is_read = True
        notification.read_at = datetime.now()
        self.db.commit()
        
        return True, "已标记为已读"

    def mark_all_as_read(self, user_id: int) -> int:
        notifications = self.db.query(Notification).filter(
            Notification.user_id == user_id,
            Notification.is_read == False
        ).all()
        
        for n in notifications:
            n.is_read = True
            n.read_at = datetime.now()
        
        self.db.commit()
        return len(notifications)

    def get_unread_count(self, user_id: int) -> int:
        return self.db.query(Notification).filter(
            Notification.user_id == user_id,
            Notification.is_read == False
        ).count()

    def delete_notification(self, notification_id: int, user_id: int) -> tuple:
        notification = self.db.query(Notification).filter(
            Notification.id == notification_id,
            Notification.user_id == user_id
        ).first()
        
        if not notification:
            return False, "通知不存在"
        
        self.db.delete(notification)
        self.db.commit()
        
        return True, "通知已删除"

    def create_todo(self, user_id: int, title: str, description: str = None,
                     priority: TodoPriority = TodoPriority.MEDIUM,
                     category: str = None, reference_id: int = None,
                     reference_type: str = None, action_url: str = None,
                     due_date: datetime = None, tags: str = None,
                     assigned_by_id: int = None, metadata: Dict = None) -> Todo:
        todo = Todo(
            user_id=user_id,
            assigned_by_id=assigned_by_id,
            title=title,
            description=description,
            status=TodoStatus.PENDING,
            priority=priority,
            category=category,
            reference_id=reference_id,
            reference_type=reference_type,
            action_url=action_url,
            due_date=due_date,
            tags=tags,
            metadata=metadata
        )
        
        self.db.add(todo)
        self.db.commit()
        self.db.refresh(todo)
        
        return todo

    def get_user_todos(self, user_id: int, status: TodoStatus = None,
                        priority: TodoPriority = None, category: str = None,
                        include_overdue: bool = True, page: int = 1,
                        page_size: int = 20) -> tuple:
        query = self.db.query(Todo).filter(Todo.user_id == user_id)
        
        if status:
            query = query.filter(Todo.status == status)
        
        if priority:
            query = query.filter(Todo.priority == priority)
        
        if category:
            query = query.filter(Todo.category == category)
        
        if not include_overdue:
            now = datetime.now()
            query = query.filter(
                or_(
                    Todo.due_date.is_(None),
                    Todo.due_date >= now
                )
            )
        
        total = query.count()
        todos = query.order_by(
            Todo.priority.desc(),
            Todo.due_date.asc(),
            Todo.created_at.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return todos, total

    def update_todo_status(self, todo_id: int, user_id: int, status: TodoStatus,
                          completion_notes: str = None, completed_by_id: int = None) -> tuple:
        todo = self.db.query(Todo).filter(
            Todo.id == todo_id,
            Todo.user_id == user_id
        ).first()
        
        if not todo:
            return False, "待办事项不存在"
        
        todo.status = status
        
        if status == TodoStatus.COMPLETED:
            todo.completed_at = datetime.now()
            todo.completion_notes = completion_notes
            todo.completed_by_id = completed_by_id
        
        self.db.commit()
        
        return True, f"待办事项状态已更新为 {status.value}"

    def complete_todo(self, todo_id: int, user_id: int,
                       completion_notes: str = None,
                       completed_by_id: int = None) -> tuple:
        return self.update_todo_status(
            todo_id=todo_id,
            user_id=user_id,
            status=TodoStatus.COMPLETED,
            completion_notes=completion_notes,
            completed_by_id=completed_by_id
        )

    def check_overdue_todos(self) -> int:
        now = datetime.now()
        overdue_todos = self.db.query(Todo).filter(
            Todo.status == TodoStatus.PENDING,
            Todo.due_date < now
        ).all()
        
        for todo in overdue_todos:
            todo.status = TodoStatus.OVERDUE
        
        self.db.commit()
        return len(overdue_todos)

    def get_pending_todo_count(self, user_id: int) -> int:
        return self.db.query(Todo).filter(
            Todo.user_id == user_id,
            Todo.status.in_([TodoStatus.PENDING, TodoStatus.IN_PROGRESS])
        ).count()

    def create_inventory_alert(self, ingredient_name: str, current_stock: float,
                                 minimum_stock: float, user_ids: List[int] = None) -> int:
        title = f"库存预警: {ingredient_name}"
        content = f"食材 {ingredient_name} 当前库存为 {current_stock}，低于最低库存 {minimum_stock}，请及时补充。"
        
        if user_ids:
            return self.send_notification_to_users(
                user_ids=user_ids,
                title=title,
                content=content,
                notification_type=NotificationType.INVENTORY
            )
        
        from models.user import UserType
        return self.broadcast_notification(
            title=title,
            content=content,
            notification_type=NotificationType.INVENTORY,
            user_type=UserType.ADMIN
        )

    def create_recipe_review_todo(self, recipe_id: int, recipe_name: str,
                                   reviewer_id: int, creator_id: int) -> tuple:
        self.create_todo(
            user_id=reviewer_id,
            title=f"菜谱审核: {recipe_name}",
            description=f"请审核菜谱: {recipe_name}",
            priority=TodoPriority.HIGH,
            category="recipe_review",
            reference_id=recipe_id,
            reference_type="recipe",
            action_url=f"/recipes/review/{recipe_id}"
        )
        
        self.create_notification(
            user_id=creator_id,
            title=f"菜谱已提交审核: {recipe_name}",
            content=f"您的菜谱 {recipe_name} 已提交审核，请等待审核结果。",
            notification_type=NotificationType.RECIPE
        )
        
        return True, "已创建审核任务和通知"

    def create_reservation_reminder(self, reservation_id: int, user_id: int,
                                      reservation_date: date, start_time: time,
                                      hours_before: int = 24) -> tuple:
        title = "就餐预约提醒"
        content = f"您预约的座位将于 {reservation_date} {start_time} 开始，请准时到达。"
        
        self.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type=NotificationType.RESERVATION,
            reference_id=reservation_id,
            reference_type="reservation"
        )
        
        return True, "提醒已创建"

    def create_subsidy_notification(self, user_id: int, amount: float,
                                     month: int, year: int) -> Notification:
        return self.create_notification(
            user_id=user_id,
            title=f"{year}年{month}月补贴已发放",
            content=f"您的 {year}年{month}月 补贴 {amount} 元已发放到账。",
            notification_type=NotificationType.SUBSIDY
        )

    def create_payment_notification(self, user_id: int, transaction_no: str,
                                       amount: float, subsidy_used: float,
                                       balance_used: float) -> Notification:
        content_parts = []
        if subsidy_used > 0:
            content_parts.append(f"补贴: {subsidy_used} 元")
        if balance_used > 0:
            content_parts.append(f"余额: {balance_used} 元")
        
        content = f"消费金额: {amount} 元。" + " ".join(content_parts)
        
        return self.create_notification(
            user_id=user_id,
            title="消费通知",
            content=content,
            notification_type=NotificationType.SALES,
            reference_type="transaction"
        )

    def create_template(self, name: str, code: str, title_template: str,
                         content_template: str = None,
                         notification_type: NotificationType = NotificationType.SYSTEM,
                         channel: NotificationChannel = NotificationChannel.IN_APP,
                         variables: Dict = None, description: str = None) -> NotificationTemplate:
        if self.db.query(NotificationTemplate).filter(
            or_(
                NotificationTemplate.name == name,
                NotificationTemplate.code == code
            )
        ).first():
            raise ValueError("模板名称或代码已存在")
        
        template = NotificationTemplate(
            name=name,
            code=code,
            title_template=title_template,
            content_template=content_template,
            notification_type=notification_type,
            channel=channel,
            variables=variables,
            description=description
        )
        
        self.db.add(template)
        self.db.commit()
        self.db.refresh(template)
        
        return template

    def render_template(self, template_code: str, context: Dict) -> tuple:
        template = self.db.query(NotificationTemplate).filter(
            NotificationTemplate.code == template_code,
            NotificationTemplate.is_active == True
        ).first()
        
        if not template:
            return None, None, "模板不存在"
        
        title = template.title_template
        if context:
            for key, value in context.items():
                placeholder = f"{{{key}}}"
                title = title.replace(placeholder, str(value))
        
        content = template.content_template
        if content and context:
            for key, value in context.items():
                placeholder = f"{{{key}}}"
                content = content.replace(placeholder, str(value))
        
        return title, content, None
