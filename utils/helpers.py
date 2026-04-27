import uuid
import random
import string
from datetime import datetime, date
from typing import Optional
import re


def generate_uuid() -> str:
    return str(uuid.uuid4())


def generate_random_string(length: int = 8, use_digits: bool = True, use_letters: bool = True) -> str:
    chars = ""
    if use_letters:
        chars += string.ascii_letters
    if use_digits:
        chars += string.digits
    if not chars:
        chars = string.digits
    return ''.join(random.choice(chars) for _ in range(length))


def generate_order_no(prefix: str = "ORD") -> str:
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    random_suffix = generate_random_string(4, use_digits=True, use_letters=False)
    return f"{prefix}{timestamp}{random_suffix}"


def format_datetime(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def parse_datetime(date_str: str) -> Optional[datetime]:
    if not date_str:
        return None
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    return None


def format_date(d: Optional[date]) -> Optional[str]:
    if d is None:
        return None
    return d.strftime("%Y-%m-%d")


def parse_date(date_str: str) -> Optional[date]:
    if not date_str:
        return None
    formats = ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    return None


def validate_email(email: str) -> bool:
    if not email:
        return False
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def validate_phone(phone: str) -> bool:
    if not phone:
        return False
    pattern = r'^1[3-9]\d{9}$'
    return bool(re.match(pattern, phone))


def mask_phone(phone: str) -> str:
    if not phone or len(phone) < 11:
        return phone
    return phone[:3] + "****" + phone[-4:]


def mask_email(email: str) -> str:
    if not email or '@' not in email:
        return email
    parts = email.split('@')
    if len(parts[0]) <= 2:
        return parts[0][0] + "***@" + parts[1]
    return parts[0][:2] + "***@" + parts[1]


def round_amount(amount: float, decimals: int = 2) -> float:
    return round(amount, decimals)


def to_decimal(value):
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def is_valid_amount(amount) -> bool:
    if amount is None:
        return False
    try:
        num = float(amount)
        return num >= 0
    except (ValueError, TypeError):
        return False
