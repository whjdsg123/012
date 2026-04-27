from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from models.user import User, UserType
from models.reservation import (
    DiningArea, DiningAreaType, Seat, SeatStatus,
    SeatReservation, ReservationStatus, ReservationCheckIn,
    CheckInStatus
)
from models.notification import Notification, NotificationType
from utils.helpers import generate_random_string
from datetime import datetime, date, time, timedelta
import qrcode
import io
import base64
import logging

logger = logging.getLogger(__name__)


class ReservationService:
    def __init__(self, db: Session):
        self.db = db

    def create_dining_area(self, name: str, code: str,
                            area_type: DiningAreaType = DiningAreaType.PUBLIC,
                            description: str = None, floor: int = None,
                            building: str = None, capacity: int = 0,
                            max_reservation_hours: int = 2,
                            min_reservation_minutes: int = 30,
                            advance_booking_days: int = 7,
                            cancellation_hours_before: int = 24,
                            allowed_user_types: str = None,
                            require_approval: bool = False,
                            approval_role: str = None,
                            is_active: bool = True) -> DiningArea:
        if self.db.query(DiningArea).filter(DiningArea.code == code).first():
            raise ValueError(f"区域代码 '{code}' 已存在")
        
        area = DiningArea(
            name=name,
            code=code,
            area_type=area_type,
            description=description,
            floor=floor,
            building=building,
            capacity=capacity,
            max_reservation_hours=max_reservation_hours,
            min_reservation_minutes=min_reservation_minutes,
            advance_booking_days=advance_booking_days,
            cancellation_hours_before=cancellation_hours_before,
            allowed_user_types=allowed_user_types,
            require_approval=require_approval,
            approval_role=approval_role,
            is_active=is_active
        )
        
        self.db.add(area)
        self.db.commit()
        self.db.refresh(area)
        return area

    def add_seat(self, area_id: int, seat_number: str,
                 seat_type: str = "regular", capacity: int = 1,
                 row_number: int = None, column_number: int = None,
                 is_fixed: bool = False, fixed_user_id: int = None,
                 has_power_outlet: bool = False, has_usb_port: bool = False,
                 is_accessible: bool = False) -> Seat:
        area = self.db.query(DiningArea).filter(DiningArea.id == area_id).first()
        if not area:
            raise ValueError("就餐区域不存在")
        
        existing = self.db.query(Seat).filter(
            Seat.area_id == area_id,
            Seat.seat_number == seat_number
        ).first()
        
        if existing:
            raise ValueError(f"座位号 '{seat_number}' 在该区域已存在")
        
        seat = Seat(
            area_id=area_id,
            seat_number=seat_number,
            row_number=row_number,
            column_number=column_number,
            seat_type=seat_type,
            capacity=capacity,
            is_fixed=is_fixed,
            fixed_user_id=fixed_user_id,
            status=SeatStatus.AVAILABLE,
            has_power_outlet=has_power_outlet,
            has_usb_port=has_usb_port,
            is_accessible=is_accessible
        )
        
        self.db.add(seat)
        self.db.commit()
        self.db.refresh(seat)
        
        area.capacity = (area.capacity or 0) + 1
        self.db.commit()
        
        return seat

    def get_available_areas(self, user_type: UserType = None) -> List[DiningArea]:
        query = self.db.query(DiningArea).filter(DiningArea.is_active == True)
        
        if user_type:
            query = query.filter(
                or_(
                    DiningArea.allowed_user_types.is_(None),
                    DiningArea.allowed_user_types.contains(user_type.value)
                )
            )
        
        return query.all()

    def get_available_seats(self, area_id: int, reservation_date: date,
                             start_time: time, end_time: time) -> List[Seat]:
        area = self.db.query(DiningArea).filter(DiningArea.id == area_id).first()
        if not area:
            return []
        
        overlapping_reservations = self.db.query(SeatReservation).filter(
            SeatReservation.area_id == area_id,
            SeatReservation.reservation_date == reservation_date,
            SeatReservation.status.in_([
                ReservationStatus.PENDING,
                ReservationStatus.CONFIRMED,
                ReservationStatus.CHECKED_IN
            ]),
            and_(
                SeatReservation.start_time < end_time,
                SeatReservation.end_time > start_time
            )
        ).all()
        
        occupied_seat_ids = {r.seat_id for r in overlapping_reservations}
        
        available_seats = self.db.query(Seat).filter(
            Seat.area_id == area_id,
            Seat.status == SeatStatus.AVAILABLE,
            Seat.id.notin_(occupied_seat_ids)
        ).all()
        
        return available_seats

    def check_user_permission(self, user: User, area: DiningArea) -> Tuple[bool, str]:
        if not area.is_active:
            return False, "该区域暂不可用"
        
        if area.allowed_user_types:
            allowed_types = [t.strip() for t in area.allowed_user_types.split(',')]
            if user.user_type.value not in allowed_types:
                return False, f"您没有权限预订该区域"
        
        if area.area_type == DiningAreaType.VIP:
            if user.user_type not in [UserType.TEACHER, UserType.STAFF, UserType.ADMIN]:
                return False, "VIP区域仅限教职工预订"
        
        return True, None

    def create_reservation(self, user_id: int, area_id: int, seat_id: int,
                           reservation_date: date, start_time: time, end_time: time,
                           number_of_guests: int = 1, purpose: str = None,
                           special_requests: str = None) -> Tuple[bool, str, Optional[SeatReservation]]:
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return False, "用户不存在", None
        
        area = self.db.query(DiningArea).filter(DiningArea.id == area_id).first()
        if not area:
            return False, "就餐区域不存在", None
        
        seat = self.db.query(Seat).filter(
            Seat.id == seat_id,
            Seat.area_id == area_id
        ).first()
        if not seat:
            return False, "座位不存在", None
        
        allowed, message = self.check_user_permission(user, area)
        if not allowed:
            return False, message, None
        
        today = date.today()
        max_booking_date = today + timedelta(days=area.advance_booking_days)
        
        if reservation_date < today:
            return False, "不能预订过去的日期", None
        
        if reservation_date > max_booking_date:
            return False, f"最多只能提前 {area.advance_booking_days} 天预订", None
        
        start_datetime = datetime.combine(reservation_date, start_time)
        end_datetime = datetime.combine(reservation_date, end_time)
        
        duration_minutes = int((end_datetime - start_datetime).total_seconds() / 60)
        
        if duration_minutes < area.min_reservation_minutes:
            return False, f"预订时长最少为 {area.min_reservation_minutes} 分钟", None
        
        if duration_minutes > area.max_reservation_hours * 60:
            return False, f"预订时长最多为 {area.max_reservation_hours} 小时", None
        
        available_seats = self.get_available_seats(area_id, reservation_date, start_time, end_time)
        available_seat_ids = {s.id for s in available_seats}
        
        if seat_id not in available_seat_ids:
            return False, "该座位在所选时段已被预订", None
        
        status = ReservationStatus.PENDING if area.require_approval else ReservationStatus.CONFIRMED
        
        check_in_code = generate_random_string(6, use_digits=True, use_letters=False)
        qr_code_data = self._generate_qr_code_data(check_in_code, user_id, seat_id)
        
        reservation = SeatReservation(
            reservation_no=f"RES{datetime.now().strftime('%Y%m%d%H%M%S')}",
            user_id=user_id,
            area_id=area_id,
            seat_id=seat_id,
            reservation_date=reservation_date,
            start_time=start_time,
            end_time=end_time,
            duration_minutes=duration_minutes,
            number_of_guests=number_of_guests,
            purpose=purpose,
            special_requests=special_requests,
            status=status,
            check_in_code=check_in_code,
            qr_code=qr_code_data
        )
        
        self.db.add(reservation)
        self.db.commit()
        self.db.refresh(reservation)
        
        self._send_reservation_confirmation(reservation, user, area, seat)
        
        return True, "预订成功", reservation
    
    def _send_reservation_confirmation(self, reservation: SeatReservation,
                                         user: User, area: DiningArea, seat: Seat) -> None:
        try:
            if reservation.status == ReservationStatus.PENDING:
                status_text = "待审核"
                title = "座位预约已提交，等待审核"
            else:
                status_text = "已确认"
                title = "座位预约成功"
            
            content_parts = [
                f"您的座位预约 {status_text}！",
                f"预约号: {reservation.reservation_no}",
                f"日期: {reservation.reservation_date}",
                f"时间: {reservation.start_time} - {reservation.end_time}",
                f"区域: {area.name}",
                f"座位号: {seat.seat_number}",
                f"人数: {reservation.number_of_guests} 人"
            ]
            
            if reservation.purpose:
                content_parts.append(f"用途: {reservation.purpose}")
            
            if reservation.special_requests:
                content_parts.append(f"特殊要求: {reservation.special_requests}")
            
            if reservation.status == ReservationStatus.CONFIRMED:
                content_parts.append(f"签到码: {reservation.check_in_code}")
                content_parts.append("请准时到达，提前15分钟可扫码签到。")
            
            content = "\n".join(content_parts)
            
            notification = Notification(
                user_id=user.id,
                title=title,
                content=content,
                notification_type=NotificationType.RESERVATION,
                reference_id=reservation.id,
                reference_type="reservation_confirm",
                action_url=f"/reservations/{reservation.id}",
                action_text="查看详情",
                priority=0
            )
            
            self.db.add(notification)
            self.db.commit()
            
            logger.info(f"Reservation confirmation sent to user {user.id} for reservation {reservation.reservation_no}")
            
        except Exception as e:
            logger.error(f"Error sending reservation confirmation: {e}", exc_info=True)
            self.db.rollback()

    def _generate_qr_code_data(self, check_in_code: str, user_id: int, seat_id: int) -> str:
        data = f"CANT:{check_in_code}:U{user_id}:S{seat_id}:{datetime.now().strftime('%Y%m%d%H%M')}"
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        
        return base64.b64encode(buffer.getvalue()).decode()

    def get_user_reservations(self, user_id: int, status: ReservationStatus = None,
                                include_past: bool = False, page: int = 1,
                                page_size: int = 20) -> Tuple[List[SeatReservation], int]:
        query = self.db.query(SeatReservation).filter(
            SeatReservation.user_id == user_id
        )
        
        if status:
            query = query.filter(SeatReservation.status == status)
        elif not include_past:
            today = date.today()
            query = query.filter(
                or_(
                    SeatReservation.reservation_date > today,
                    and_(
                        SeatReservation.reservation_date == today,
                        SeatReservation.status.in_([
                            ReservationStatus.PENDING,
                            ReservationStatus.CONFIRMED,
                            ReservationStatus.CHECKED_IN
                        ])
                    )
                )
            )
        
        total = query.count()
        reservations = query.order_by(
            SeatReservation.reservation_date.desc(),
            SeatReservation.start_time.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return reservations, total

    def cancel_reservation(self, reservation_id: int, user_id: int,
                            cancel_reason: str = None) -> Tuple[bool, str]:
        reservation = self.db.query(SeatReservation).filter(
            SeatReservation.id == reservation_id
        ).first()
        
        if not reservation:
            return False, "预订不存在"
        
        if reservation.user_id != user_id:
            return False, "您没有权限取消该预订"
        
        if reservation.status in [ReservationStatus.CANCELLED, ReservationStatus.NO_SHOW, 
                                   ReservationStatus.COMPLETED]:
            return False, f"预订状态为 {reservation.status.value}，无法取消"
        
        area = self.db.query(DiningArea).filter(
            DiningArea.id == reservation.area_id
        ).first()
        
        if area:
            now = datetime.now()
            reservation_start = datetime.combine(
                reservation.reservation_date,
                reservation.start_time
            )
            
            hours_before = (reservation_start - now).total_seconds() / 3600
            
            if hours_before < area.cancellation_hours_before:
                return False, f"距离预订开始不足 {area.cancellation_hours_before} 小时，无法取消"
        
        reservation.status = ReservationStatus.CANCELLED
        reservation.cancelled_at = datetime.now()
        reservation.cancel_reason = cancel_reason
        
        self.db.commit()
        
        return True, "预订已取消"

    def check_in(self, reservation_id: int, check_in_method: str = "qr_code",
                 qr_code_scanned: bool = False, check_in_code: str = None) -> Tuple[bool, str]:
        reservation = self.db.query(SeatReservation).filter(
            SeatReservation.id == reservation_id
        ).first()
        
        if not reservation:
            return False, "预订不存在"
        
        if reservation.status == ReservationStatus.CANCELLED:
            return False, "预订已取消"
        
        if reservation.status == ReservationStatus.NO_SHOW:
            return False, "预订已标记为未到"
        
        if reservation.status == ReservationStatus.COMPLETED:
            return False, "预订已完成"
        
        if check_in_code and check_in_code != reservation.check_in_code:
            return False, "签到码不正确"
        
        now = datetime.now()
        reservation_date = reservation.reservation_date
        start_time = reservation.start_time
        end_time = reservation.end_time
        
        reservation_start = datetime.combine(reservation_date, start_time)
        reservation_end = datetime.combine(reservation_date, end_time)
        
        is_late = False
        late_minutes = 0
        
        if now > reservation_start:
            is_late = True
            late_minutes = int((now - reservation_start).total_seconds() / 60)
        
        check_in = ReservationCheckIn(
            reservation_id=reservation_id,
            user_id=reservation.user_id,
            seat_id=reservation.seat_id,
            check_in_time=now,
            status=CheckInStatus.CHECKED_IN,
            check_in_method=check_in_method,
            qr_code_scanned=qr_code_scanned,
            is_late=is_late,
            late_minutes=late_minutes,
            dining_period=self._determine_dining_period(start_time)
        )
        
        self.db.add(check_in)
        
        reservation.status = ReservationStatus.CHECKED_IN
        reservation.check_in_status = CheckInStatus.CHECKED_IN
        reservation.check_in_time = now
        
        self.db.commit()
        
        message = "签到成功"
        if is_late:
            message = f"签到成功，迟到 {late_minutes} 分钟"
        
        return True, message

    def _determine_dining_period(self, t: time) -> str:
        hour = t.hour
        if 6 <= hour < 9:
            return "breakfast"
        elif 11 <= hour < 14:
            return "lunch"
        elif 17 <= hour < 20:
            return "dinner"
        elif 20 <= hour < 22:
            return "supper"
        else:
            return "other"

    def approve_reservation(self, reservation_id: int, approver_id: int,
                            approval_comment: str = None) -> Tuple[bool, str]:
        reservation = self.db.query(SeatReservation).filter(
            SeatReservation.id == reservation_id
        ).first()
        
        if not reservation:
            return False, "预订不存在"
        
        if reservation.status != ReservationStatus.PENDING:
            return False, f"预订状态为 {reservation.status.value}，无需审批"
        
        reservation.status = ReservationStatus.CONFIRMED
        reservation.approved_by_id = approver_id
        reservation.approved_at = datetime.now()
        reservation.approval_comment = approval_comment
        
        self.db.commit()
        
        return True, "预订已批准"

    def get_pending_approvals(self, area_id: int = None) -> List[SeatReservation]:
        query = self.db.query(SeatReservation).filter(
            SeatReservation.status == ReservationStatus.PENDING
        )
        
        if area_id:
            query = query.filter(SeatReservation.area_id == area_id)
        
        return query.order_by(SeatReservation.reservation_date).all()

    def get_reservation_by_id(self, reservation_id: int) -> Optional[SeatReservation]:
        return self.db.query(SeatReservation).filter(
            SeatReservation.id == reservation_id
        ).first()

    def get_check_in_history(self, user_id: int, start_date: date = None,
                              end_date: date = None, page: int = 1,
                              page_size: int = 20) -> Tuple[List[ReservationCheckIn], int]:
        query = self.db.query(ReservationCheckIn).filter(
            ReservationCheckIn.user_id == user_id
        )
        
        if start_date:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            query = query.filter(ReservationCheckIn.check_in_time >= start_datetime)
        
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(ReservationCheckIn.check_in_time <= end_datetime)
        
        total = query.count()
        check_ins = query.order_by(
            ReservationCheckIn.check_in_time.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return check_ins, total

    def update_seat_status(self, seat_id: int, status: SeatStatus) -> Tuple[bool, str]:
        seat = self.db.query(Seat).filter(Seat.id == seat_id).first()
        
        if not seat:
            return False, "座位不存在"
        
        seat.status = status
        self.db.commit()
        
        return True, f"座位状态已更新为 {status.value}"
