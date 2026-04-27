from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Date, Text, Table
from sqlalchemy.orm import relationship, backref
from database import Base
import enum


class UnitType(enum.Enum):
    KG = "kg"
    G = "g"
    L = "l"
    ML = "ml"
    PIECE = "piece"
    BOX = "box"
    BAG = "bag"
    BOTTLE = "bottle"
    CAN = "can"
    PACK = "pack"


class InventoryStatus(enum.Enum):
    IN_STOCK = "in_stock"
    LOW_STOCK = "low_stock"
    OUT_OF_STOCK = "out_of_stock"
    EXPIRED = "expired"


class Supplier(Base):
    __tablename__ = 'suppliers'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    contact_person = Column(String(50))
    phone = Column(String(20))
    email = Column(String(100))
    address = Column(String(255))
    business_license = Column(String(100))
    health_certificate = Column(String(100))
    is_active = Column(Boolean, default=True)
    rating = Column(Integer, default=3)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    purchase_orders = relationship('PurchaseOrder', back_populates='supplier')
    ingredients = relationship('Ingredient', secondary='ingredient_supplier', back_populates='suppliers')


ingredient_supplier = Table(
    'ingredient_supplier',
    Base.metadata,
    Column('ingredient_id', Integer, ForeignKey('ingredients.id'), primary_key=True),
    Column('supplier_id', Integer, ForeignKey('suppliers.id'), primary_key=True)
)


class IngredientCategory(Base):
    __tablename__ = 'ingredient_categories'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)
    description = Column(String(255))
    parent_id = Column(Integer, ForeignKey('ingredient_categories.id'))
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)

    children = relationship('IngredientCategory', backref=backref('parent', remote_side=[id]))
    ingredients = relationship('Ingredient', back_populates='category')


class Ingredient(Base):
    __tablename__ = 'ingredients'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey('ingredient_categories.id'))
    unit = Column(Enum(UnitType), nullable=False)
    minimum_stock = Column(Numeric(10, 2), default=0.00)
    maximum_stock = Column(Numeric(10, 2))
    default_price = Column(Numeric(10, 2), default=0.00)
    shelf_life_days = Column(Integer)
    description = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    category = relationship('IngredientCategory', back_populates='ingredients')
    suppliers = relationship('Supplier', secondary='ingredient_supplier', back_populates='ingredients')
    inventory = relationship('Inventory', back_populates='ingredient', uselist=False)
    inventory_logs = relationship('InventoryLog', back_populates='ingredient')
    recipe_ingredients = relationship('RecipeIngredient', back_populates='ingredient')
    purchase_plan_items = relationship('PurchasePlanItem', back_populates='ingredient')
    purchase_order_items = relationship('PurchaseOrderItem', back_populates='ingredient')
    purchase_receives = relationship('PurchaseReceive', back_populates='ingredient')


class Inventory(Base):
    __tablename__ = 'inventory'

    id = Column(Integer, primary_key=True, autoincrement=True)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), unique=True, nullable=False)
    quantity = Column(Numeric(10, 2), default=0.00)
    reserved_quantity = Column(Numeric(10, 2), default=0.00)
    average_cost = Column(Numeric(10, 4), default=0.0000)
    last_purchase_price = Column(Numeric(10, 2), default=0.00)
    last_purchase_date = Column(Date)
    status = Column(Enum(InventoryStatus), default=InventoryStatus.IN_STOCK)
    location = Column(String(100))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    ingredient = relationship('Ingredient', back_populates='inventory')
    logs = relationship('InventoryLog', back_populates='inventory')


class InventoryLog(Base):
    __tablename__ = 'inventory_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    inventory_id = Column(Integer, ForeignKey('inventory.id'), nullable=False)
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'), nullable=False)
    operation_type = Column(String(50), nullable=False)
    reference_id = Column(Integer)
    reference_type = Column(String(50))
    quantity_before = Column(Numeric(10, 2), nullable=False)
    quantity_change = Column(Numeric(10, 2), nullable=False)
    quantity_after = Column(Numeric(10, 2), nullable=False)
    unit_cost = Column(Numeric(10, 4))
    operator_id = Column(Integer, ForeignKey('users.id'))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now, index=True)

    inventory = relationship('Inventory', back_populates='logs')
    ingredient = relationship('Ingredient', back_populates='inventory_logs')
