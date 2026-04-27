from typing import Optional
from sqlalchemy.orm import Session
from models.user import User, UserStatus
from utils.security import (
    get_password_hash, verify_password,
    create_access_token, create_refresh_token,
    generate_reset_token, verify_reset_token
)
from datetime import timedelta, datetime
from config import get_config

config = get_config()


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def authenticate(self, username: str, password: str) -> Optional[User]:
        user = self.db.query(User).filter(User.username == username).first()
        
        if not user:
            user = self.db.query(User).filter(User.card_number == username).first()
        
        if not user:
            return None
        
        if not verify_password(password, user.password_hash):
            return None
        
        if user.status != UserStatus.ACTIVE:
            return None
        
        user.last_login_at = datetime.now()
        self.db.commit()
        
        return user

    def login(self, username: str, password: str) -> tuple:
        user = self.authenticate(username, password)
        
        if not user:
            return False, "用户名或密码错误", None, None
        
        access_token_expires = timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={"sub": user.id, "username": user.username, "user_type": user.user_type.value},
            expires_delta=access_token_expires
        )
        
        refresh_token = create_refresh_token(
            data={"sub": user.id, "username": user.username}
        )
        
        return True, "登录成功", access_token, refresh_token

    def refresh_token(self, refresh_token: str) -> tuple:
        from utils.security import decode_access_token
        
        payload = decode_access_token(refresh_token)
        
        if not payload:
            return False, "无效的刷新令牌", None
        
        if payload.get("type") != "refresh":
            return False, "无效的令牌类型", None
        
        user_id = payload.get("sub")
        if not user_id:
            return False, "无效的令牌", None
        
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user or user.status != UserStatus.ACTIVE:
            return False, "用户不存在或已被禁用", None
        
        access_token_expires = timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={"sub": user.id, "username": user.username, "user_type": user.user_type.value},
            expires_delta=access_token_expires
        )
        
        return True, "令牌刷新成功", access_token

    def change_password(self, user_id: int, old_password: str, new_password: str) -> tuple:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            return False, "用户不存在"
        
        if not verify_password(old_password, user.password_hash):
            return False, "原密码错误"
        
        user.password_hash = get_password_hash(new_password)
        user.updated_at = datetime.now()
        self.db.commit()
        
        return True, "密码修改成功"

    def reset_password_request(self, email: str) -> tuple:
        user = self.db.query(User).filter(User.email == email).first()
        
        if not user:
            return False, "该邮箱未注册"
        
        reset_token = generate_reset_token(user.id)
        
        return True, "重置密码邮件已发送", reset_token

    def reset_password(self, token: str, new_password: str) -> tuple:
        user_id = verify_reset_token(token)
        
        if not user_id:
            return False, "无效的重置令牌"
        
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            return False, "用户不存在"
        
        user.password_hash = get_password_hash(new_password)
        user.updated_at = datetime.now()
        self.db.commit()
        
        return True, "密码重置成功"

    def verify_user_status(self, user_id: int) -> tuple:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            return False, "用户不存在"
        
        if user.status == UserStatus.INACTIVE:
            return False, "用户账户未激活"
        
        if user.status == UserStatus.SUSPENDED:
            return False, "用户账户已被暂停"
        
        return True, "用户状态正常"
