from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Table, Enum, Numeric, Date
from sqlalchemy.orm import relationship
from database import Base
import enum


class UserType(enum.Enum):
    STUDENT = "student"
    TEACHER = "teacher"
    STAFF = "staff"
    ADMIN = "admin"
    CHEF = "chef"
    NUTRITIONIST = "nutritionist"


class UserStatus(enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"


user_role = Table(
    'user_role',
    Base.metadata,
    Column('user_id', Integer, ForeignKey('users.id'), primary_key=True),
    Column('role_id', Integer, ForeignKey('roles.id'), primary_key=True)
)

role_permission = Table(
    'role_permission',
    Base.metadata,
    Column('role_id', Integer, ForeignKey('roles.id'), primary_key=True),
    Column('permission_id', Integer, ForeignKey('permissions.id'), primary_key=True)
)


class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True)
    phone = Column(String(20))
    user_type = Column(Enum(UserType), nullable=False, default=UserType.STUDENT)
    department = Column(String(100))
    student_id = Column(String(50))
    employee_id = Column(String(50))
    card_number = Column(String(50), unique=True, index=True)
    balance = Column(Numeric(10, 2), default=0.00)
    status = Column(Enum(UserStatus), default=UserStatus.ACTIVE)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    last_login_at = Column(DateTime)

    roles = relationship('Role', secondary=user_role, back_populates='users')
    subsidies = relationship('UserSubsidy', back_populates='user')
    subsidy_usages = relationship('SubsidyUsage', back_populates='user')
    transactions = relationship('Transaction', back_populates='user')
    reservations = relationship('SeatReservation', back_populates='user')
    check_ins = relationship('ReservationCheckIn', back_populates='user')
    notifications = relationship('Notification', back_populates='user')
    todos = relationship('Todo', back_populates='user')
    recipes = relationship('Recipe', back_populates='creator')
    recipe_reviews = relationship('RecipeReview', back_populates='reviewer')
    food_safety_records = relationship('FoodSafetyRecord', back_populates='operator')

    def has_permission(self, permission_name):
        for role in self.roles:
            for permission in role.permissions:
                if permission.name == permission_name:
                    return True
        return False

    def get_all_permissions(self):
        permissions = set()
        for role in self.roles:
            for permission in role.permissions:
                permissions.add(permission.name)
        return list(permissions)


class Role(Base):
    __tablename__ = 'roles'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)
    description = Column(String(255))
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    users = relationship('User', secondary=user_role, back_populates='roles')
    permissions = relationship('Permission', secondary=role_permission, back_populates='roles')


class Permission(Base):
    __tablename__ = 'permissions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(String(255))
    module = Column(String(50))
    created_at = Column(DateTime, default=datetime.now)

    roles = relationship('Role', secondary=role_permission, back_populates='permissions')
