from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Date, Text
from sqlalchemy.orm import relationship
from database import Base
from models.user import UserType
import enum


class SubsidyStatus(enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    EXPIRED = "expired"


class UserSubsidyStatus(enum.Enum):
    ACTIVE = "active"
    FROZEN = "frozen"
    USED_UP = "used_up"
    EXPIRED = "expired"


class SubsidyRule(Base):
    __tablename__ = 'subsidy_rules'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    code = Column(String(50), unique=True, index=True)
    description = Column(Text)
    user_type = Column(Enum(UserType), nullable=False)
    department = Column(String(100))
    monthly_amount = Column(Numeric(10, 2), nullable=False)
    daily_limit = Column(Numeric(10, 2))
    per_transaction_limit = Column(Numeric(10, 2))
    valid_from = Column(Date)
    valid_to = Column(Date)
    is_rollover = Column(Boolean, default=False)
    rollover_max_months = Column(Integer, default=0)
    priority = Column(Integer, default=0)
    status = Column(Enum(SubsidyStatus), default=SubsidyStatus.ACTIVE)
    creator_id = Column(Integer, ForeignKey('users.id'))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user_subsidies = relationship('UserSubsidy', back_populates='rule')


class UserSubsidy(Base):
    __tablename__ = 'user_subsidies'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    rule_id = Column(Integer, ForeignKey('subsidy_rules.id'))
    subsidy_year = Column(Integer, nullable=False)
    subsidy_month = Column(Integer, nullable=False)
    total_amount = Column(Numeric(10, 2), nullable=False)
    used_amount = Column(Numeric(10, 2), default=0.00)
    frozen_amount = Column(Numeric(10, 2), default=0.00)
    remaining_amount = Column(Numeric(10, 2), default=0.00)
    rollover_amount = Column(Numeric(10, 2), default=0.00)
    status = Column(Enum(UserSubsidyStatus), default=UserSubsidyStatus.ACTIVE)
    is_frozen = Column(Boolean, default=False)
    frozen_reason = Column(Text)
    frozen_at = Column(DateTime)
    frozen_by_id = Column(Integer, ForeignKey('users.id'))
    valid_from = Column(Date)
    valid_to = Column(Date)
    notification_sent = Column(Boolean, default=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        {'sqlite_autoincrement': True},
    )

    user = relationship('User', back_populates='subsidies')
    rule = relationship('SubsidyRule', back_populates='user_subsidies')
    usages = relationship('SubsidyUsage', back_populates='user_subsidy')

    def update_remaining(self):
        self.remaining_amount = self.total_amount - self.used_amount


class SubsidyUsage(Base):
    __tablename__ = 'subsidy_usages'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    user_subsidy_id = Column(Integer, ForeignKey('user_subsidies.id'), nullable=False)
    transaction_id = Column(Integer, ForeignKey('transactions.id'))
    usage_date = Column(Date, nullable=False, index=True)
    usage_time = Column(DateTime, default=datetime.now)
    amount = Column(Numeric(10, 2), nullable=False)
    subsidy_year = Column(Integer)
    subsidy_month = Column(Integer)
    before_balance = Column(Numeric(10, 2))
    after_balance = Column(Numeric(10, 2))
    operator_id = Column(Integer, ForeignKey('users.id'))
    terminal_id = Column(String(50))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship('User', back_populates='subsidy_usages')
    user_subsidy = relationship('UserSubsidy', back_populates='usages')
    transaction = relationship('Transaction', back_populates='subsidy_usages')
