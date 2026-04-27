from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_
from models.user import User, Role, Permission, UserStatus, UserType
from models.subsidy import UserSubsidy, UserSubsidyStatus
from utils.security import get_password_hash, verify_password
from utils.helpers import generate_random_string, validate_email, validate_phone
from datetime import datetime, date


class UserService:
    def __init__(self, db: Session):
        self.db = db

    def create_user(self, username: str, password: str, name: str, user_type: UserType,
                    email: str = None, phone: str = None, department: str = None,
                    student_id: str = None, employee_id: str = None,
                    card_number: str = None) -> User:
        if self.get_user_by_username(username):
            raise ValueError(f"用户名 '{username}' 已存在")
        
        if email and validate_email(email) and self.get_user_by_email(email):
            raise ValueError(f"邮箱 '{email}' 已被注册")
        
        if card_number and self.get_user_by_card_number(card_number):
            raise ValueError(f"卡号 '{card_number}' 已存在")
        
        user = User(
            username=username,
            password_hash=get_password_hash(password),
            name=name,
            user_type=user_type,
            email=email,
            phone=phone,
            department=department,
            student_id=student_id,
            employee_id=employee_id,
            card_number=card_number or self._generate_card_number(),
            status=UserStatus.ACTIVE,
            balance=0.00
        )
        
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        
        return user

    def _generate_card_number(self) -> str:
        while True:
            card_number = generate_random_string(10, use_digits=True, use_letters=False)
            if not self.get_user_by_card_number(card_number):
                return card_number

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        return self.db.query(User).filter(User.id == user_id).first()

    def get_user_by_username(self, username: str) -> Optional[User]:
        return self.db.query(User).filter(User.username == username).first()

    def get_user_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()

    def get_user_by_card_number(self, card_number: str) -> Optional[User]:
        return self.db.query(User).filter(User.card_number == card_number).first()

    def authenticate_user(self, username: str, password: str) -> Optional[User]:
        user = self.get_user_by_username(username)
        if not user:
            user = self.get_user_by_card_number(username)
        if not user:
            return None
        if not verify_password(password, user.password_hash):
            return None
        if user.status != UserStatus.ACTIVE:
            return None
        return user

    def update_user(self, user_id: int, **kwargs) -> Optional[User]:
        user = self.get_user_by_id(user_id)
        if not user:
            return None
        
        allowed_fields = ['name', 'email', 'phone', 'department', 
                          'student_id', 'employee_id', 'status']
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                if key == 'email' and value and not validate_email(value):
                    raise ValueError("无效的邮箱格式")
                if key == 'phone' and value and not validate_phone(value):
                    raise ValueError("无效的手机号格式")
                setattr(user, key, value)
        
        user.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(user)
        return user

    def change_password(self, user_id: int, old_password: str, new_password: str) -> bool:
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        if not verify_password(old_password, user.password_hash):
            return False
        
        user.password_hash = get_password_hash(new_password)
        user.updated_at = datetime.now()
        self.db.commit()
        return True

    def reset_password(self, user_id: int, new_password: str) -> bool:
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        user.password_hash = get_password_hash(new_password)
        user.updated_at = datetime.now()
        self.db.commit()
        return True

    def update_balance(self, user_id: int, amount: float) -> Optional[User]:
        user = self.get_user_by_id(user_id)
        if not user:
            return None
        
        new_balance = user.balance + amount
        if new_balance < 0:
            raise ValueError("余额不足")
        
        user.balance = new_balance
        user.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(user)
        return user

    def search_users(self, keyword: str = None, user_type: UserType = None,
                     status: UserStatus = None, page: int = 1, page_size: int = 20) -> tuple:
        query = self.db.query(User)
        
        if keyword:
            query = query.filter(
                or_(
                    User.username.contains(keyword),
                    User.name.contains(keyword),
                    User.card_number.contains(keyword),
                    User.email.contains(keyword)
                )
            )
        
        if user_type:
            query = query.filter(User.user_type == user_type)
        
        if status:
            query = query.filter(User.status == status)
        
        total = query.count()
        users = query.order_by(User.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return users, total

    def get_user_subsidies(self, user_id: int, year: int = None, month: int = None) -> List[UserSubsidy]:
        query = self.db.query(UserSubsidy).filter(UserSubsidy.user_id == user_id)
        
        if year:
            query = query.filter(UserSubsidy.subsidy_year == year)
        if month:
            query = query.filter(UserSubsidy.subsidy_month == month)
        
        return query.order_by(UserSubsidy.subsidy_year.desc(), 
                              UserSubsidy.subsidy_month.desc()).all()

    def get_current_subsidy(self, user_id: int) -> Optional[UserSubsidy]:
        today = date.today()
        return self.db.query(UserSubsidy).filter(
            UserSubsidy.user_id == user_id,
            UserSubsidy.subsidy_year == today.year,
            UserSubsidy.subsidy_month == today.month,
            UserSubsidy.status == UserSubsidyStatus.ACTIVE
        ).first()

    def add_role_to_user(self, user_id: int, role_id: int) -> bool:
        user = self.get_user_by_id(user_id)
        role = self.db.query(Role).filter(Role.id == role_id).first()
        
        if not user or not role:
            return False
        
        if role not in user.roles:
            user.roles.append(role)
            self.db.commit()
        
        return True

    def remove_role_from_user(self, user_id: int, role_id: int) -> bool:
        user = self.get_user_by_id(user_id)
        role = self.db.query(Role).filter(Role.id == role_id).first()
        
        if not user or not role:
            return False
        
        if role in user.roles:
            user.roles.remove(role)
            self.db.commit()
        
        return True

    def create_role(self, name: str, description: str = None) -> Role:
        if self.db.query(Role).filter(Role.name == name).first():
            raise ValueError(f"角色 '{name}' 已存在")
        
        role = Role(name=name, description=description)
        self.db.add(role)
        self.db.commit()
        self.db.refresh(role)
        return role

    def get_all_roles(self) -> List[Role]:
        return self.db.query(Role).all()

    def get_role_by_id(self, role_id: int) -> Optional[Role]:
        return self.db.query(Role).filter(Role.id == role_id).first()

    def add_permission_to_role(self, role_id: int, permission_id: int) -> bool:
        role = self.get_role_by_id(role_id)
        permission = self.db.query(Permission).filter(Permission.id == permission_id).first()
        
        if not role or not permission:
            return False
        
        if permission not in role.permissions:
            role.permissions.append(permission)
            self.db.commit()
        
        return True

    def create_permission(self, name: str, module: str, description: str = None) -> Permission:
        if self.db.query(Permission).filter(Permission.name == name).first():
            raise ValueError(f"权限 '{name}' 已存在")
        
        permission = Permission(name=name, module=module, description=description)
        self.db.add(permission)
        self.db.commit()
        self.db.refresh(permission)
        return permission

    def get_all_permissions(self) -> List[Permission]:
        return self.db.query(Permission).all()
