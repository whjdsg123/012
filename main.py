from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import timedelta, datetime, date

from database import get_db, init_db, test_connection
from config import get_config
from utils.security import (
    verify_password, get_password_hash,
    create_access_token, decode_access_token
)
from utils.helpers import validate_email, validate_phone

from models.user import User, UserStatus, UserType, Role, Permission
from models.sales import PaymentMethod, MenuItemStatus
from models.reservation import DiningAreaType, ReservationStatus, CheckInStatus
from models.notification import TodoStatus, TodoPriority, NotificationType
from models.production import RecipeStatus, DifficultyLevel
from models.procurement import PurchasePlanStatus, PurchaseOrderStatus

from services.user_service import UserService
from services.auth_service import AuthService
from services.subsidy_service import SubsidyService
from services.sales_service import SalesService
from services.inventory_service import InventoryService
from services.procurement_service import ProcurementService
from services.production_service import ProductionService
from services.recipe_review_service import RecipeReviewService
from services.reservation_service import ReservationService
from services.notification_service import NotificationService
from services.food_safety_service import FoodSafetyService

from pydantic import BaseModel, Field
from decimal import Decimal
import enum

config = get_config()

app = FastAPI(
    title="食堂餐饮管理系统",
    description="食堂全流程管理系统，支持采购、入库、加工、售卖、补贴管控、菜谱审核、座位预约等功能",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception
    user_id: int = payload.get("sub")
    if user_id is None:
        raise credentials_exception
    
    user_service = UserService(db)
    user = user_service.get_user_by_id(user_id)
    if user is None:
        raise credentials_exception
    return user


class UserCreate(BaseModel):
    username: str
    password: str
    name: str
    user_type: str
    email: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    student_id: Optional[str] = None
    employee_id: Optional[str] = None
    card_number: Optional[str] = None


class UserLogin(BaseModel):
    username: str
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str
    user: dict


class MessageResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None


@app.on_event("startup")
async def startup_event():
    try:
        if test_connection():
            print("数据库连接成功")
            init_db()
            print("数据库表初始化完成")
        else:
            print("数据库连接失败")
    except Exception as e:
        print(f"初始化数据库时出错: {e}")
    
    try:
        from scheduler.scheduler import init_scheduler
        init_scheduler()
        print("任务调度器已启动")
    except Exception as e:
        print(f"启动任务调度器时出错: {e}")


@app.on_event("shutdown")
async def shutdown_event():
    try:
        from scheduler.scheduler import shutdown_scheduler
        shutdown_scheduler()
        print("任务调度器已关闭")
    except Exception as e:
        print(f"关闭任务调度器时出错: {e}")


@app.get("/")
def root():
    return {"message": "食堂餐饮管理系统 API", "version": "1.0.0"}


@app.get("/api/health")
def health_check():
    return {"status": "healthy", "timestamp": datetime.now()}


@app.post("/api/auth/register", response_model=MessageResponse)
def register(user_data: UserCreate, db: Session = Depends(get_db)):
    try:
        user_type_enum = UserType(user_data.user_type.lower())
        
        if user_data.email and not validate_email(user_data.email):
            return MessageResponse(success=False, message="邮箱格式不正确")
        
        if user_data.phone and not validate_phone(user_data.phone):
            return MessageResponse(success=False, message="手机号格式不正确")
        
        user_service = UserService(db)
        user = user_service.create_user(
            username=user_data.username,
            password=user_data.password,
            name=user_data.name,
            user_type=user_type_enum,
            email=user_data.email,
            phone=user_data.phone,
            department=user_data.department,
            student_id=user_data.student_id,
            employee_id=user_data.employee_id,
            card_number=user_data.card_number
        )
        
        return MessageResponse(
            success=True,
            message="注册成功",
            data={
                "user_id": user.id,
                "username": user.username,
                "name": user.name
            }
        )
    except ValueError as e:
        return MessageResponse(success=False, message=str(e))
    except Exception as e:
        return MessageResponse(success=False, message=f"注册失败: {str(e)}")


@app.post("/api/auth/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user_service = UserService(db)
    user = user_service.authenticate_user(form_data.username, form_data.password)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账户已被禁用"
        )
    
    access_token_expires = timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.id, "username": user.username, "user_type": user.user_type.value},
        expires_delta=access_token_expires
    )
    
    return Token(
        access_token=access_token,
        token_type="bearer",
        user={
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "user_type": user.user_type.value,
            "email": user.email,
            "phone": user.phone,
            "department": user.department,
            "card_number": user.card_number
        }
    )


@app.get("/api/users/me")
def get_current_user_info(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "name": current_user.name,
        "user_type": current_user.user_type.value,
        "email": current_user.email,
        "phone": current_user.phone,
        "department": current_user.department,
        "card_number": current_user.card_number,
        "balance": float(current_user.balance),
        "status": current_user.status.value,
        "roles": [role.name for role in current_user.roles]
    }


@app.put("/api/users/me/change-password")
def change_password(
    old_password: str,
    new_password: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_service = UserService(db)
    success = user_service.change_password(current_user.id, old_password, new_password)
    
    if success:
        return {"success": True, "message": "密码修改成功"}
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="原密码错误"
        )


@app.get("/api/subsidy/current")
def get_current_subsidy(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subsidy_service = SubsidyService(db)
    summary = subsidy_service.get_user_subsidy_summary(current_user.id)
    current_subsidy = summary.get("current_subsidy")
    
    result = {
        "today_usage_count": summary.get("today_usage_count"),
        "today_usage_amount": summary.get("today_usage_amount"),
        "total_transactions": summary.get("total_transactions")
    }
    
    if current_subsidy:
        result["subsidy"] = {
            "id": current_subsidy.id,
            "year": current_subsidy.subsidy_year,
            "month": current_subsidy.subsidy_month,
            "total_amount": float(current_subsidy.total_amount),
            "used_amount": float(current_subsidy.used_amount),
            "remaining_amount": float(current_subsidy.remaining_amount),
            "rollover_amount": float(current_subsidy.rollover_amount),
            "status": current_subsidy.status.value,
            "is_frozen": current_subsidy.is_frozen
        }
    else:
        result["subsidy"] = None
    
    return result


@app.get("/api/subsidy/history")
def get_subsidy_history(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subsidy_service = SubsidyService(db)
    usages, total = subsidy_service.get_subsidy_usage_history(
        user_id=current_user.id,
        page=page,
        page_size=page_size
    )
    
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": [
            {
                "id": u.id,
                "usage_date": u.usage_date,
                "amount": float(u.amount),
                "before_balance": float(u.before_balance) if u.before_balance else None,
                "after_balance": float(u.after_balance) if u.after_balance else None,
                "subsidy_year": u.subsidy_year,
                "subsidy_month": u.subsidy_month
            }
            for u in usages
        ]
    }


@app.get("/api/menu/current")
def get_current_menu(db: Session = Depends(get_db)):
    sales_service = SalesService(db)
    default_menu = sales_service.get_default_menu()
    
    if not default_menu:
        menus = sales_service.get_published_menus()
        if menus:
            default_menu = menus[0]
    
    if not default_menu:
        return {"menu": None, "items": []}
    
    items = sales_service.get_menu_items(menu_id=default_menu.id)
    
    categories = {}
    for item in items:
        cat = item.category or "其他"
        if cat not in categories:
            categories[cat] = []
        categories[cat].append({
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "price": float(item.price),
            "member_price": float(item.member_price) if item.member_price else None,
            "student_price": float(item.student_price) if item.student_price else None,
            "teacher_price": float(item.teacher_price) if item.teacher_price else None,
            "status": item.status.value,
            "daily_limit": item.daily_limit,
            "daily_sold": item.daily_sold,
            "is_recommended": item.is_recommended,
            "is_new": item.is_new,
            "calories": float(item.calories) if item.calories else None
        })
    
    return {
        "menu": {
            "id": default_menu.id,
            "name": default_menu.name,
            "menu_type": default_menu.menu_type,
            "effective_date": default_menu.effective_date,
            "expire_date": default_menu.expire_date
        },
        "categories": categories
    }


@app.post("/api/transaction/create")
def create_transaction(
    items: List[dict],
    payment_method: str = "card",
    use_subsidy: bool = True,
    use_balance: bool = True,
    dining_hall: str = None,
    window_no: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    sales_service = SalesService(db)
    
    try:
        payment_enum = PaymentMethod(payment_method.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="无效的支付方式"
        )
    
    result = sales_service.create_transaction(
        user_id=current_user.id,
        items=items,
        payment_method=payment_enum,
        dining_hall=dining_hall,
        window_no=window_no,
        use_subsidy=use_subsidy,
        use_balance=use_balance
    )
    
    if not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("message")
        )
    
    transaction = result.get("transaction")
    payment_details = result.get("payment_details")
    
    return {
        "success": True,
        "transaction": {
            "id": transaction.id,
            "transaction_no": transaction.transaction_no,
            "total_amount": float(transaction.total_amount),
            "created_at": transaction.created_at
        },
        "payment_details": {
            "total_amount": payment_details.get("total_amount"),
            "subsidy_used": payment_details.get("subsidy_used"),
            "balance_used": payment_details.get("balance_used"),
            "cash_used": payment_details.get("cash_used")
        }
    }


@app.get("/api/transaction/history")
def get_transaction_history(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    sales_service = SalesService(db)
    transactions, total = sales_service.get_transactions_by_user(
        user_id=current_user.id,
        page=page,
        page_size=page_size
    )
    
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": [
            {
                "id": t.id,
                "transaction_no": t.transaction_no,
                "total_amount": float(t.total_amount),
                "subsidy_used": float(t.subsidy_used),
                "balance_used": float(t.balance_used),
                "cash_used": float(t.cash_used),
                "status": t.status.value,
                "payment_method": t.payment_method.value,
                "dining_hall": t.dining_hall,
                "window_no": t.window_no,
                "created_at": t.created_at
            }
            for t in transactions
        ]
    }


@app.get("/api/reservation/areas")
def get_available_areas(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    reservation_service = ReservationService(db)
    areas = reservation_service.get_available_areas(user_type=current_user.user_type)
    
    return {
        "data": [
            {
                "id": a.id,
                "name": a.name,
                "code": a.code,
                "area_type": a.area_type.value,
                "description": a.description,
                "floor": a.floor,
                "building": a.building,
                "capacity": a.capacity,
                "max_reservation_hours": a.max_reservation_hours,
                "min_reservation_minutes": a.min_reservation_minutes,
                "advance_booking_days": a.advance_booking_days,
                "require_approval": a.require_approval
            }
            for a in areas
        ]
    }


@app.get("/api/reservation/available-seats/{area_id}")
def get_available_seats(
    area_id: int,
    reservation_date: date,
    start_time: str,
    end_time: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from datetime import time
    from datetime import datetime as dt
    
    try:
        start_t = dt.strptime(start_time, "%H:%M").time()
        end_t = dt.strptime(end_time, "%H:%M").time()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="时间格式错误，请使用 HH:MM 格式"
        )
    
    reservation_service = ReservationService(db)
    seats = reservation_service.get_available_seats(
        area_id=area_id,
        reservation_date=reservation_date,
        start_time=start_t,
        end_time=end_t
    )
    
    return {
        "area_id": area_id,
        "reservation_date": reservation_date,
        "start_time": start_time,
        "end_time": end_time,
        "available_count": len(seats),
        "seats": [
            {
                "id": s.id,
                "seat_number": s.seat_number,
                "row_number": s.row_number,
                "column_number": s.column_number,
                "seat_type": s.seat_type,
                "capacity": s.capacity,
                "has_power_outlet": s.has_power_outlet,
                "has_usb_port": s.has_usb_port,
                "is_accessible": s.is_accessible
            }
            for s in seats
        ]
    }


@app.post("/api/reservation/create")
def create_reservation(
    area_id: int,
    seat_id: int,
    reservation_date: date,
    start_time: str,
    end_time: str,
    number_of_guests: int = 1,
    purpose: str = None,
    special_requests: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from datetime import time
    from datetime import datetime as dt
    
    try:
        start_t = dt.strptime(start_time, "%H:%M").time()
        end_t = dt.strptime(end_time, "%H:%M").time()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="时间格式错误，请使用 HH:MM 格式"
        )
    
    reservation_service = ReservationService(db)
    success, message, reservation = reservation_service.create_reservation(
        user_id=current_user.id,
        area_id=area_id,
        seat_id=seat_id,
        reservation_date=reservation_date,
        start_time=start_t,
        end_time=end_t,
        number_of_guests=number_of_guests,
        purpose=purpose,
        special_requests=special_requests
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return {
        "success": True,
        "message": message,
        "reservation": {
            "id": reservation.id,
            "reservation_no": reservation.reservation_no,
            "status": reservation.status.value,
            "check_in_code": reservation.check_in_code
        }
    }


@app.get("/api/reservation/my-reservations")
def get_my_reservations(
    status: str = None,
    include_past: bool = False,
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    reservation_service = ReservationService(db)
    
    status_enum = None
    if status:
        try:
            status_enum = ReservationStatus(status.lower())
        except ValueError:
            pass
    
    reservations, total = reservation_service.get_user_reservations(
        user_id=current_user.id,
        status=status_enum,
        include_past=include_past,
        page=page,
        page_size=page_size
    )
    
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": [
            {
                "id": r.id,
                "reservation_no": r.reservation_no,
                "reservation_date": r.reservation_date,
                "start_time": r.start_time,
                "end_time": r.end_time,
                "duration_minutes": r.duration_minutes,
                "number_of_guests": r.number_of_guests,
                "purpose": r.purpose,
                "status": r.status.value,
                "check_in_code": r.check_in_code,
                "check_in_status": r.check_in_status.value if r.check_in_status else None,
                "check_in_time": r.check_in_time,
                "area": {
                    "id": r.area.id,
                    "name": r.area.name
                } if r.area else None,
                "seat": {
                    "id": r.seat.id,
                    "seat_number": r.seat.seat_number
                } if r.seat else None
            }
            for r in reservations
        ]
    }


@app.post("/api/reservation/cancel/{reservation_id}")
def cancel_reservation(
    reservation_id: int,
    cancel_reason: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    reservation_service = ReservationService(db)
    success, message = reservation_service.cancel_reservation(
        reservation_id=reservation_id,
        user_id=current_user.id,
        cancel_reason=cancel_reason
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return {"success": True, "message": message}


@app.post("/api/reservation/check-in/{reservation_id}")
def check_in_reservation(
    reservation_id: int,
    check_in_code: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    reservation_service = ReservationService(db)
    success, message = reservation_service.check_in(
        reservation_id=reservation_id,
        check_in_method="user_input",
        check_in_code=check_in_code
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return {"success": True, "message": message}


@app.get("/api/notifications/unread")
def get_unread_notifications(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notification_service = NotificationService(db)
    notifications, total = notification_service.get_user_notifications(
        user_id=current_user.id,
        is_read=False,
        page=page,
        page_size=page_size
    )
    
    unread_count = notification_service.get_unread_count(current_user.id)
    
    return {
        "unread_count": unread_count,
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "notification_type": n.notification_type.value,
                "created_at": n.created_at,
                "action_url": n.action_url
            }
            for n in notifications
        ]
    }


@app.post("/api/notifications/mark-read/{notification_id}")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notification_service = NotificationService(db)
    success, message = notification_service.mark_as_read(
        notification_id=notification_id,
        user_id=current_user.id
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return {"success": True, "message": message}


@app.post("/api/notifications/mark-all-read")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notification_service = NotificationService(db)
    count = notification_service.mark_all_as_read(current_user.id)
    
    return {"success": True, "marked_count": count}


@app.get("/api/todos/pending")
def get_pending_todos(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notification_service = NotificationService(db)
    todos, total = notification_service.get_user_todos(
        user_id=current_user.id,
        status=TodoStatus.PENDING,
        include_overdue=True,
        page=page,
        page_size=page_size
    )
    
    pending_count = notification_service.get_pending_todo_count(current_user.id)
    
    return {
        "pending_count": pending_count,
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": [
            {
                "id": t.id,
                "title": t.title,
                "description": t.description,
                "priority": t.priority.value,
                "category": t.category,
                "due_date": t.due_date,
                "action_url": t.action_url,
                "created_at": t.created_at
            }
            for t in todos
        ]
    }


@app.post("/api/todos/complete/{todo_id}")
def complete_todo(
    todo_id: int,
    completion_notes: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notification_service = NotificationService(db)
    success, message = notification_service.complete_todo(
        todo_id=todo_id,
        user_id=current_user.id,
        completion_notes=completion_notes
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return {"success": True, "message": message}


@app.get("/api/inventory/low-stock")
def get_low_stock_items(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    inventory_service = InventoryService(db)
    low_stock = inventory_service.check_low_stock()
    
    return {
        "count": len(low_stock),
        "items": low_stock
    }


@app.get("/api/inventory/summary")
def get_inventory_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    inventory_service = InventoryService(db)
    summary = inventory_service.get_inventory_summary()
    
    return summary


@app.get("/api/recipes/published")
def get_published_recipes(
    category: str = None,
    difficulty: str = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db)
):
    production_service = ProductionService(db)
    
    difficulty_enum = None
    if difficulty:
        try:
            difficulty_enum = DifficultyLevel(difficulty.lower())
        except ValueError:
            pass
    
    recipes, total = production_service.get_published_recipes(
        category=category,
        difficulty=difficulty_enum,
        page=page,
        page_size=page_size
    )
    
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": [
            {
                "id": r.id,
                "name": r.name,
                "code": r.code,
                "category": r.category,
                "cuisine_type": r.cuisine_type,
                "description": r.description,
                "difficulty": r.difficulty.value,
                "prep_time_minutes": r.prep_time_minutes,
                "cook_time_minutes": r.cook_time_minutes,
                "servings": r.servings,
                "calories_per_serving": float(r.calories_per_serving) if r.calories_per_serving else None,
                "image_url": r.image_url,
                "is_featured": r.is_featured,
                "rating": float(r.rating) if r.rating else None,
                "review_count": r.review_count,
                "use_count": r.use_count
            }
            for r in recipes
        ]
    }


@app.get("/api/recipes/{recipe_id}")
def get_recipe_detail(
    recipe_id: int,
    db: Session = Depends(get_db)
):
    production_service = ProductionService(db)
    recipe = production_service.get_recipe_by_id(recipe_id)
    
    if not recipe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="菜谱不存在"
        )
    
    ingredients = []
    for ri in recipe.ingredients:
        ing = ri.ingredient
        ingredients.append({
            "id": ri.id,
            "ingredient_id": ing.id if ing else None,
            "ingredient_name": ing.name if ing else None,
            "quantity": float(ri.quantity),
            "unit": ri.unit,
            "notes": ri.notes,
            "is_optional": ri.is_optional
        })
    
    return {
        "id": recipe.id,
        "name": recipe.name,
        "code": recipe.code,
        "category": recipe.category,
        "cuisine_type": recipe.cuisine_type,
        "description": recipe.description,
        "status": recipe.status.value,
        "difficulty": recipe.difficulty.value,
        "prep_time_minutes": recipe.prep_time_minutes,
        "cook_time_minutes": recipe.cook_time_minutes,
        "servings": recipe.servings,
        "calories_per_serving": float(recipe.calories_per_serving) if recipe.calories_per_serving else None,
        "protein_per_serving": float(recipe.protein_per_serving) if recipe.protein_per_serving else None,
        "carbs_per_serving": float(recipe.carbs_per_serving) if recipe.carbs_per_serving else None,
        "fat_per_serving": float(recipe.fat_per_serving) if recipe.fat_per_serving else None,
        "dietary_tags": recipe.dietary_tags,
        "image_url": recipe.image_url,
        "video_url": recipe.video_url,
        "instructions": recipe.instructions,
        "tips": recipe.tips,
        "version": recipe.version,
        "is_original": recipe.is_original,
        "published_at": recipe.published_at,
        "is_featured": recipe.is_featured,
        "rating": float(recipe.rating) if recipe.rating else None,
        "review_count": recipe.review_count,
        "use_count": recipe.use_count,
        "ingredients": ingredients,
        "creator": {
            "id": recipe.creator.id,
            "name": recipe.creator.name
        } if recipe.creator else None
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=config.HOST,
        port=config.PORT,
        reload=config.DEBUG
    )
