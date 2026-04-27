from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Date, Text, JSON
from sqlalchemy.orm import relationship
from database import Base
import enum


class FoodSafetyType(enum.Enum):
    PROCUREMENT = "procurement"
    STORAGE = "storage"
    PROCESSING = "processing"
    COOKING = "cooking"
    SERVING = "serving"
    WASTE = "waste"
    CLEANING = "cleaning"
    INSPECTION = "inspection"


class InspectionResult(enum.Enum):
    PASS = "pass"
    FAIL = "fail"
    WARNING = "warning"
    PENDING = "pending"


class TemperatureType(enum.Enum):
    REFRIGERATOR = "refrigerator"
    FREEZER = "freezer"
    COOKING = "cooking"
    HOLDING = "holding"
    COOLING = "cooling"
    DELIVERY = "delivery"


class FoodSafetyRecord(Base):
    __tablename__ = 'food_safety_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    record_no = Column(String(50), unique=True, nullable=False, index=True)
    record_type = Column(Enum(FoodSafetyType), nullable=False)
    record_date = Column(DateTime, nullable=False, index=True)
    operator_id = Column(Integer, ForeignKey('users.id'))
    title = Column(String(200), nullable=False)
    description = Column(Text)
    location = Column(String(100))
    equipment = Column(String(100))
    batch_no = Column(String(50))
    ingredient_id = Column(Integer, ForeignKey('ingredients.id'))
    supplier_id = Column(Integer, ForeignKey('suppliers.id'))
    purchase_order_id = Column(Integer, ForeignKey('purchase_orders.id'))
    purchase_receive_id = Column(Integer, ForeignKey('purchase_receives.id'))
    production_plan_id = Column(Integer, ForeignKey('production_plans.id'))
    temperature = Column(Numeric(5, 2))
    temperature_type = Column(Enum(TemperatureType))
    ph_value = Column(Numeric(4, 2))
    humidity = Column(Numeric(5, 2))
    inspection_result = Column(Enum(InspectionResult), default=InspectionResult.PENDING)
    inspector_id = Column(Integer, ForeignKey('users.id'))
    inspection_date = Column(DateTime)
    issues_found = Column(Text)
    corrective_actions = Column(Text)
    action_completed = Column(Boolean, default=False)
    action_completed_at = Column(DateTime)
    verification_date = Column(DateTime)
    verifier_id = Column(Integer, ForeignKey('users.id'))
    verification_result = Column(Enum(InspectionResult))
    verification_notes = Column(Text)
    images = Column(JSON)
    attachments = Column(JSON)
    is_critical = Column(Boolean, default=False)
    follow_up_required = Column(Boolean, default=False)
    follow_up_date = Column(DateTime)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    operator = relationship('User', back_populates='food_safety_records')


class InspectionRecord(Base):
    __tablename__ = 'inspection_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    inspection_no = Column(String(50), unique=True, nullable=False, index=True)
    inspection_type = Column(String(100))
    inspection_date = Column(DateTime, nullable=False, index=True)
    inspector_id = Column(Integer, ForeignKey('users.id'))
    inspected_area = Column(String(100))
    title = Column(String(200))
    description = Column(Text)
    checklist_items = Column(JSON)
    total_score = Column(Numeric(5, 2))
    passing_score = Column(Numeric(5, 2), default=70.00)
    result = Column(Enum(InspectionResult), default=InspectionResult.PENDING)
    findings = Column(Text)
    recommendations = Column(Text)
    corrective_actions_required = Column(Boolean, default=False)
    corrective_action_deadline = Column(DateTime)
    corrective_action_status = Column(String(50))
    corrective_action_completed_at = Column(DateTime)
    follow_up_inspection_date = Column(DateTime)
    follow_up_inspection_result = Column(Enum(InspectionResult))
    images = Column(JSON)
    attachments = Column(JSON)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class TemperatureLog(Base):
    __tablename__ = 'temperature_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    log_date = Column(DateTime, nullable=False, index=True)
    log_type = Column(Enum(TemperatureType), nullable=False)
    location = Column(String(100))
    equipment_id = Column(String(50))
    equipment_name = Column(String(100))
    temperature = Column(Numeric(5, 2), nullable=False)
    min_temperature = Column(Numeric(5, 2))
    max_temperature = Column(Numeric(5, 2))
    is_out_of_range = Column(Boolean, default=False)
    operator_id = Column(Integer, ForeignKey('users.id'))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    def check_range(self):
        if self.min_temperature is not None and self.max_temperature is not None:
            self.is_out_of_range = self.temperature < self.min_temperature or self.temperature > self.max_temperature
        elif self.min_temperature is not None:
            self.is_out_of_range = self.temperature < self.min_temperature
        elif self.max_temperature is not None:
            self.is_out_of_range = self.temperature > self.max_temperature
        return self.is_out_of_range
