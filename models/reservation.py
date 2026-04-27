from datetime import datetime, date, time
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, Numeric, Date, Time, Text
from sqlalchemy.orm import relationship
from database import Base
from models.user import UserType
import enum


class DiningAreaType(enum.Enum):
    PUBLIC = "public"
    PRIVATE = "private"
    VIP = "vip"
    STAFF = "staff"


class SeatStatus(enum.Enum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    OCCUPIED = "occupied"
    MAINTAINANCE = "maintainance"
    DISABLED = "disabled"


class ReservationStatus(enum.Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class CheckInStatus(enum.Enum):
    PENDING = "pending"
    CHECKED_IN = "checked_in"
    LATE = "late"
    MISSED = "missed"


class DiningArea(Base):
    __tablename__ = 'dining_areas'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    code = Column(String(50), unique=True, index=True)
    area_type = Column(Enum(DiningAreaType), default=DiningAreaType.PUBLIC)
    description = Column(Text)
    floor = Column(Integer)
    building = Column(String(100))
    capacity = Column(Integer, default=0)
    max_reservation_hours = Column(Integer, default=2)
    min_reservation_minutes = Column(Integer, default=30)
    advance_booking_days = Column(Integer, default=7)
    cancellation_hours_before = Column(Integer, default=24)
    allowed_user_types = Column(String(200))
    require_approval = Column(Boolean, default=False)
    approval_role = Column(String(50))
    is_active = Column(Boolean, default=True)
    image_url = Column(String(255))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    seats = relationship('Seat', back_populates='area', cascade='all, delete-orphan')
    reservations = relationship('SeatReservation', back_populates='area')


class Seat(Base):
    __tablename__ = 'seats'

    id = Column(Integer, primary_key=True, autoincrement=True)
    area_id = Column(Integer, ForeignKey('dining_areas.id'), nullable=False)
    seat_number = Column(String(20), nullable=False)
    row_number = Column(Integer)
    column_number = Column(Integer)
    seat_type = Column(String(50), default="regular")
    capacity = Column(Integer, default=1)
    is_fixed = Column(Boolean, default=False)
    fixed_user_id = Column(Integer, ForeignKey('users.id'))
    status = Column(Enum(SeatStatus), default=SeatStatus.AVAILABLE)
    x_coordinate = Column(Numeric(10, 2))
    y_coordinate = Column(Numeric(10, 2))
    has_power_outlet = Column(Boolean, default=False)
    has_usb_port = Column(Boolean, default=False)
    is_accessible = Column(Boolean, default=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    area = relationship('DiningArea', back_populates='seats')
    reservations = relationship('SeatReservation', back_populates='seat')
    check_ins = relationship('ReservationCheckIn', back_populates='seat')


class SeatReservation(Base):
    __tablename__ = 'seat_reservations'

    id = Column(Integer, primary_key=True, autoincrement=True)
    reservation_no = Column(String(50), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    area_id = Column(Integer, ForeignKey('dining_areas.id'), nullable=False)
    seat_id = Column(Integer, ForeignKey('seats.id'), nullable=False)
    reservation_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    number_of_guests = Column(Integer, default=1)
    purpose = Column(String(200))
    special_requests = Column(Text)
    status = Column(Enum(ReservationStatus), default=ReservationStatus.PENDING)
    qr_code = Column(String(255))
    check_in_code = Column(String(20))
    approved_by_id = Column(Integer, ForeignKey('users.id'))
    approved_at = Column(DateTime)
    approval_comment = Column(Text)
    cancelled_by_id = Column(Integer, ForeignKey('users.id'))
    cancelled_at = Column(DateTime)
    cancel_reason = Column(Text)
    check_in_status = Column(Enum(CheckInStatus), default=CheckInStatus.PENDING)
    check_in_time = Column(DateTime)
    check_out_time = Column(DateTime)
    reminder_sent = Column(Boolean, default=False)
    hour_reminder_sent = Column(Boolean, default=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user = relationship('User', back_populates='reservations')
    area = relationship('DiningArea', back_populates='reservations')
    seat = relationship('Seat', back_populates='reservations')
    check_ins = relationship('ReservationCheckIn', back_populates='reservation')


class ReservationCheckIn(Base):
    __tablename__ = 'reservation_check_ins'

    id = Column(Integer, primary_key=True, autoincrement=True)
    reservation_id = Column(Integer, ForeignKey('seat_reservations.id'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    seat_id = Column(Integer, ForeignKey('seats.id'))
    check_in_time = Column(DateTime, nullable=False)
    check_out_time = Column(DateTime)
    status = Column(Enum(CheckInStatus), default=CheckInStatus.CHECKED_IN)
    check_in_method = Column(String(50))
    qr_code_scanned = Column(Boolean, default=False)
    is_late = Column(Boolean, default=False)
    late_minutes = Column(Integer, default=0)
    dining_period = Column(String(50))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    reservation = relationship('SeatReservation', back_populates='check_ins')
    user = relationship('User', back_populates='check_ins')
    seat = relationship('Seat', back_populates='check_ins')
