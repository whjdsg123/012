from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Date, Text
from sqlalchemy.orm import relationship
from database import Base
import enum


class MenuStatus(enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class MenuItemStatus(enum.Enum):
    AVAILABLE = "available"
    SOLD_OUT = "sold_out"
    UNAVAILABLE = "unavailable"


class TransactionStatus(enum.Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class PaymentMethod(enum.Enum):
    CARD = "card"
    CASH = "cash"
    ALIPAY = "alipay"
    WECHAT = "wechat"
    SUBSIDY = "subsidy"
    BALANCE = "balance"


class Menu(Base):
    __tablename__ = 'menus'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    code = Column(String(50), unique=True, index=True)
    description = Column(Text)
    menu_type = Column(String(50))
    status = Column(Enum(MenuStatus), default=MenuStatus.DRAFT)
    effective_date = Column(Date)
    expire_date = Column(Date)
    is_default = Column(Boolean, default=False)
    creator_id = Column(Integer, ForeignKey('users.id'))
    published_by_id = Column(Integer, ForeignKey('users.id'))
    published_at = Column(DateTime)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    items = relationship('MenuItem', back_populates='menu', cascade='all, delete-orphan')


class MenuItem(Base):
    __tablename__ = 'menu_items'

    id = Column(Integer, primary_key=True, autoincrement=True)
    menu_id = Column(Integer, ForeignKey('menus.id'), nullable=False)
    recipe_id = Column(Integer, ForeignKey('recipes.id'))
    name = Column(String(100), nullable=False)
    description = Column(Text)
    category = Column(String(50))
    price = Column(Numeric(10, 2), nullable=False)
    member_price = Column(Numeric(10, 2))
    student_price = Column(Numeric(10, 2))
    teacher_price = Column(Numeric(10, 2))
    status = Column(Enum(MenuItemStatus), default=MenuItemStatus.AVAILABLE)
    sort_order = Column(Integer, default=0)
    daily_limit = Column(Integer)
    daily_sold = Column(Integer, default=0)
    image_url = Column(String(255))
    is_recommended = Column(Boolean, default=False)
    is_new = Column(Boolean, default=False)
    tags = Column(String(500))
    calories = Column(Numeric(8, 2))
    preparation_time_minutes = Column(Integer)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    menu = relationship('Menu', back_populates='items')
    recipe = relationship('Recipe', back_populates='menu_items')
    transaction_items = relationship('TransactionItem', back_populates='menu_item')


class Transaction(Base):
    __tablename__ = 'transactions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    transaction_no = Column(String(50), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    card_number = Column(String(50), index=True)
    transaction_type = Column(String(50))
    status = Column(Enum(TransactionStatus), default=TransactionStatus.PENDING)
    payment_method = Column(Enum(PaymentMethod), nullable=False)
    total_amount = Column(Numeric(12, 2), default=0.00)
    discount_amount = Column(Numeric(12, 2), default=0.00)
    subsidy_used = Column(Numeric(12, 2), default=0.00)
    balance_used = Column(Numeric(12, 2), default=0.00)
    cash_used = Column(Numeric(12, 2), default=0.00)
    paid_amount = Column(Numeric(12, 2), default=0.00)
    change_amount = Column(Numeric(12, 2), default=0.00)
    dining_hall = Column(String(50))
    window_no = Column(String(20))
    operator_id = Column(Integer, ForeignKey('users.id'))
    terminal_id = Column(String(50))
    order_source = Column(String(50), default="counter")
    notes = Column(Text)
    cancelled_by_id = Column(Integer, ForeignKey('users.id'))
    cancelled_at = Column(DateTime)
    cancel_reason = Column(Text)
    created_at = Column(DateTime, default=datetime.now, index=True)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user = relationship('User', back_populates='transactions')
    items = relationship('TransactionItem', back_populates='transaction', cascade='all, delete-orphan')
    subsidy_usages = relationship('SubsidyUsage', back_populates='transaction')


class TransactionItem(Base):
    __tablename__ = 'transaction_items'

    id = Column(Integer, primary_key=True, autoincrement=True)
    transaction_id = Column(Integer, ForeignKey('transactions.id'), nullable=False)
    menu_item_id = Column(Integer, ForeignKey('menu_items.id'))
    item_name = Column(String(100), nullable=False)
    quantity = Column(Numeric(10, 2), default=1.00)
    unit_price = Column(Numeric(10, 2), nullable=False)
    original_price = Column(Numeric(10, 2))
    discount_amount = Column(Numeric(10, 2), default=0.00)
    total_amount = Column(Numeric(12, 2), default=0.00)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    transaction = relationship('Transaction', back_populates='items')
    menu_item = relationship('MenuItem', back_populates='transaction_items')


class DailyReport(Base):
    __tablename__ = 'daily_reports'

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_date = Column(Date, unique=True, nullable=False, index=True)
    total_transactions = Column(Integer, default=0)
    total_amount = Column(Numeric(12, 2), default=0.00)
    total_subsidy_used = Column(Numeric(12, 2), default=0.00)
    total_balance_used = Column(Numeric(12, 2), default=0.00)
    total_cash_used = Column(Numeric(12, 2), default=0.00)
    student_count = Column(Integer, default=0)
    teacher_count = Column(Integer, default=0)
    staff_count = Column(Integer, default=0)
    other_count = Column(Integer, default=0)
    average_spending = Column(Numeric(10, 2), default=0.00)
    peak_hour = Column(String(20))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
