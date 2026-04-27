from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Date, Text
from sqlalchemy.orm import relationship
from database import Base
import enum


class PurchasePlanStatus(enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"


class PurchaseOrderStatus(enum.Enum):
    DRAFT = "draft"
    ISSUED = "issued"
    CONFIRMED = "confirmed"
    PARTIALLY_RECEIVED = "partially_received"
    RECEIVED = "received"
    CANCELLED = "cancelled"


class PurchaseReceiveStatus(enum.Enum):
    PENDING = "pending"
    IN_SPECTION = "in_inspection"
    PASSED = "passed"
    FAILED = "failed"
    RETURNED = "returned"


class PurchasePlan(Base):
    __tablename__ = 'purchase_plans'

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_no = Column(String(50), unique=True, nullable=False, index=True)
    plan_date = Column(Date, nullable=False, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text)
    status = Column(Enum(PurchasePlanStatus), default=PurchasePlanStatus.DRAFT)
    creator_id = Column(Integer, ForeignKey('users.id'))
    reviewer_id = Column(Integer, ForeignKey('users.id'))
    review_comment = Column(Text)
    reviewed_at = Column(DateTime)
    approved_id = Column(Integer, ForeignKey('users.id'))
    approved_at = Column(DateTime)
    estimated_total = Column(Numeric(12, 2), default=0.00)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    items = relationship('PurchasePlanItem', back_populates='plan', cascade='all, delete-orphan')
    purchase_orders = relationship('PurchaseOrder', back_populates='plan')


class PurchasePlanItem(Base):
    __tablename__ = 'purchase_plan_items'

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_id = Column(Integer, ForeignKey('purchase_plans.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    quantity = Column(Numeric(10, 2), nullable=False)
    unit = Column(String(20))
    estimated_price = Column(Numeric(10, 2), default=0.00)
    estimated_total = Column(Numeric(12, 2), default=0.00)
    required_date = Column(Date)
    purpose = Column(String(200))
    sort_order = Column(Integer, default=0)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    plan = relationship('PurchasePlan', back_populates='items')
    ingredient = relationship('Ingredient', back_populates='purchase_plan_items')


class PurchaseOrder(Base):
    __tablename__ = 'purchase_orders'

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_no = Column(String(50), unique=True, nullable=False, index=True)
    plan_id = Column(Integer, ForeignKey('purchase_plans.id'))
    supplier_id = Column(Integer, ForeignKey('suppliers.id'), nullable=False)
    order_date = Column(Date, nullable=False)
    expected_delivery_date = Column(Date)
    title = Column(String(200))
    description = Column(Text)
    status = Column(Enum(PurchaseOrderStatus), default=PurchaseOrderStatus.DRAFT)
    creator_id = Column(Integer, ForeignKey('users.id'))
    confirmed_by_id = Column(Integer, ForeignKey('users.id'))
    confirmed_at = Column(DateTime)
    total_amount = Column(Numeric(12, 2), default=0.00)
    tax_amount = Column(Numeric(12, 2), default=0.00)
    discount_amount = Column(Numeric(12, 2), default=0.00)
    final_amount = Column(Numeric(12, 2), default=0.00)
    payment_terms = Column(String(200))
    delivery_address = Column(String(255))
    contact_person = Column(String(50))
    contact_phone = Column(String(20))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    plan = relationship('PurchasePlan', back_populates='purchase_orders')
    supplier = relationship('Supplier', back_populates='purchase_orders')
    items = relationship('PurchaseOrderItem', back_populates='order', cascade='all, delete-orphan')
    receives = relationship('PurchaseReceive', back_populates='order')


class PurchaseOrderItem(Base):
    __tablename__ = 'purchase_order_items'

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey('purchase_orders.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    quantity = Column(Numeric(10, 2), nullable=False)
    unit = Column(String(20))
    unit_price = Column(Numeric(10, 2), default=0.00)
    total_amount = Column(Numeric(12, 2), default=0.00)
    received_quantity = Column(Numeric(10, 2), default=0.00)
    rejected_quantity = Column(Numeric(10, 2), default=0.00)
    sort_order = Column(Integer, default=0)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    order = relationship('PurchaseOrder', back_populates='items')
    ingredient = relationship('Ingredient', back_populates='purchase_order_items')


class PurchaseReceive(Base):
    __tablename__ = 'purchase_receives'

    id = Column(Integer, primary_key=True, autoincrement=True)
    receive_no = Column(String(50), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey('purchase_orders.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    receive_date = Column(Date, nullable=False)
    batch_no = Column(String(50), index=True)
    production_date = Column(Date)
    expiry_date = Column(Date)
    ordered_quantity = Column(Numeric(10, 2), default=0.00)
    received_quantity = Column(Numeric(10, 2), default=0.00)
    rejected_quantity = Column(Numeric(10, 2), default=0.00)
    unit = Column(String(20))
    unit_price = Column(Numeric(10, 2), default=0.00)
    total_amount = Column(Numeric(12, 2), default=0.00)
    status = Column(Enum(PurchaseReceiveStatus), default=PurchaseReceiveStatus.PENDING)
    inspector_id = Column(Integer, ForeignKey('users.id'))
    inspection_date = Column(DateTime)
    inspection_result = Column(Text)
    quality_rating = Column(Integer)
    reject_reason = Column(Text)
    return_quantity = Column(Numeric(10, 2), default=0.00)
    return_reason = Column(Text)
    warehouse_keeper_id = Column(Integer, ForeignKey('users.id'))
    storage_location = Column(String(100))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    order = relationship('PurchaseOrder', back_populates='receives')
    ingredient = relationship('Ingredient', back_populates='purchase_receives')
