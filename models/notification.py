from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Text, JSON
from sqlalchemy.orm import relationship
from database import Base
import enum


class NotificationType(enum.Enum):
    SYSTEM = "system"
    INVENTORY = "inventory"
    PROCUREMENT = "procurement"
    PRODUCTION = "production"
    SALES = "sales"
    SUBSIDY = "subsidy"
    RECIPE = "recipe"
    RESERVATION = "reservation"
    FOOD_SAFETY = "food_safety"
    MESSAGE = "message"


class NotificationChannel(enum.Enum):
    IN_APP = "in_app"
    EMAIL = "email"
    SMS = "sms"
    WECHAT = "wechat"
    PUSH = "push"


class TodoStatus(enum.Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    OVERDUE = "overdue"


class TodoPriority(enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class Notification(Base):
    __tablename__ = 'notifications'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    title = Column(String(200), nullable=False)
    content = Column(Text)
    notification_type = Column(Enum(NotificationType), default=NotificationType.SYSTEM)
    channel = Column(Enum(NotificationChannel), default=NotificationChannel.IN_APP)
    is_read = Column(Boolean, default=False)
    read_at = Column(DateTime)
    is_sent = Column(Boolean, default=False)
    sent_at = Column(DateTime)
    send_error = Column(Text)
    reference_id = Column(Integer)
    reference_type = Column(String(50))
    action_url = Column(String(255))
    action_text = Column(String(100))
    metadata = Column(JSON)
    expires_at = Column(DateTime)
    priority = Column(Integer, default=0)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now, index=True)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user = relationship('User', back_populates='notifications')

    def mark_as_read(self):
        self.is_read = True
        self.read_at = datetime.now()


class Todo(Base):
    __tablename__ = 'todos'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    assigned_by_id = Column(Integer, ForeignKey('users.id'))
    title = Column(String(200), nullable=False)
    description = Column(Text)
    status = Column(Enum(TodoStatus), default=TodoStatus.PENDING)
    priority = Column(Enum(TodoPriority), default=TodoPriority.MEDIUM)
    category = Column(String(50))
    reference_id = Column(Integer)
    reference_type = Column(String(50))
    action_url = Column(String(255))
    due_date = Column(DateTime)
    reminder_sent = Column(Boolean, default=False)
    reminder_sent_at = Column(DateTime)
    overdue_notification_sent = Column(Boolean, default=False)
    completed_at = Column(DateTime)
    completed_by_id = Column(Integer, ForeignKey('users.id'))
    completion_notes = Column(Text)
    tags = Column(String(500))
    metadata = Column(JSON)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now, index=True)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user = relationship('User', foreign_keys=[user_id], back_populates='todos')
    assigned_by = relationship('User', foreign_keys=[assigned_by_id])

    def complete(self, notes=None, completed_by_id=None):
        self.status = TodoStatus.COMPLETED
        self.completed_at = datetime.now()
        if notes:
            self.completion_notes = notes
        if completed_by_id:
            self.completed_by_id = completed_by_id

    def check_overdue(self):
        if self.due_date and datetime.now() > self.due_date and self.status == TodoStatus.PENDING:
            self.status = TodoStatus.OVERDUE
            return True
        return False


class NotificationTemplate(Base):
    __tablename__ = 'notification_templates'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(50), unique=True, index=True)
    notification_type = Column(Enum(NotificationType), default=NotificationType.SYSTEM)
    channel = Column(Enum(NotificationChannel), default=NotificationChannel.IN_APP)
    title_template = Column(String(200), nullable=False)
    content_template = Column(Text)
    subject_template = Column(String(200))
    variables = Column(JSON)
    is_active = Column(Boolean, default=True)
    description = Column(Text)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
