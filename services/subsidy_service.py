from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_
from models.user import User, UserType
from models.subsidy import SubsidyRule, SubsidyStatus, UserSubsidy, UserSubsidyStatus, SubsidyUsage
from models.sales import Transaction, TransactionStatus, PaymentMethod
from datetime import datetime, date, timedelta
from decimal import Decimal


class SubsidyService:
    def __init__(self, db: Session):
        self.db = db

    def create_subsidy_rule(self, name: str, code: str, user_type: UserType,
                            monthly_amount: float, description: str = None,
                            daily_limit: float = None, per_transaction_limit: float = None,
                            valid_from: date = None, valid_to: date = None,
                            is_rollover: bool = False, rollover_max_months: int = 0,
                            priority: int = 0, department: str = None) -> SubsidyRule:
        if self.db.query(SubsidyRule).filter(SubsidyRule.code == code).first():
            raise ValueError(f"补贴规则代码 '{code}' 已存在")
        
        rule = SubsidyRule(
            name=name,
            code=code,
            user_type=user_type,
            monthly_amount=monthly_amount,
            description=description,
            daily_limit=daily_limit,
            per_transaction_limit=per_transaction_limit,
            valid_from=valid_from,
            valid_to=valid_to,
            is_rollover=is_rollover,
            rollover_max_months=rollover_max_months,
            priority=priority,
            department=department,
            status=SubsidyStatus.ACTIVE
        )
        
        self.db.add(rule)
        self.db.commit()
        self.db.refresh(rule)
        return rule

    def get_all_rules(self) -> List[SubsidyRule]:
        return self.db.query(SubsidyRule).order_by(SubsidyRule.priority.desc()).all()

    def get_active_rules(self) -> List[SubsidyRule]:
        today = date.today()
        return self.db.query(SubsidyRule).filter(
            SubsidyRule.status == SubsidyStatus.ACTIVE,
            and_(
                SubsidyRule.valid_from <= today,
                or_(SubsidyRule.valid_to.is_(None), SubsidyRule.valid_to >= today)
            )
        ).order_by(SubsidyRule.priority.desc()).all()

    def get_rules_for_user_type(self, user_type: UserType, department: str = None) -> List[SubsidyRule]:
        today = date.today()
        query = self.db.query(SubsidyRule).filter(
            SubsidyRule.status == SubsidyStatus.ACTIVE,
            SubsidyRule.user_type == user_type,
            and_(
                SubsidyRule.valid_from <= today,
                or_(SubsidyRule.valid_to.is_(None), SubsidyRule.valid_to >= today)
            )
        )
        
        if department:
            query = query.filter(
                or_(SubsidyRule.department.is_(None), SubsidyRule.department == department)
            )
        
        return query.order_by(SubsidyRule.priority.desc()).all()

    def generate_monthly_subsidies(self, year: int, month: int) -> int:
        today = date.today()
        rules = self.get_active_rules()
        created_count = 0
        
        for rule in rules:
            users = self.db.query(User).filter(
                User.user_type == rule.user_type,
                User.status == 'active'
            )
            
            if rule.department:
                users = users.filter(User.department == rule.department)
            
            users = users.all()
            
            for user in users:
                existing = self.db.query(UserSubsidy).filter(
                    UserSubsidy.user_id == user.id,
                    UserSubsidy.rule_id == rule.id,
                    UserSubsidy.subsidy_year == year,
                    UserSubsidy.subsidy_month == month
                ).first()
                
                if not existing:
                    rollover_amount = 0.00
                    if rule.is_rollover:
                        prev_subsidy = self.db.query(UserSubsidy).filter(
                            UserSubsidy.user_id == user.id,
                            UserSubsidy.rule_id == rule.id
                        ).order_by(
                            UserSubsidy.subsidy_year.desc(),
                            UserSubsidy.subsidy_month.desc()
                        ).first()
                        
                        if prev_subsidy and prev_subsidy.remaining_amount > 0:
                            months_diff = (year - prev_subsidy.subsidy_year) * 12 + (month - prev_subsidy.subsidy_month)
                            if months_diff <= rule.rollover_max_months:
                                rollover_amount = float(prev_subsidy.remaining_amount)
                    
                    total_amount = float(rule.monthly_amount) + rollover_amount
                    
                    user_subsidy = UserSubsidy(
                        user_id=user.id,
                        rule_id=rule.id,
                        subsidy_year=year,
                        subsidy_month=month,
                        total_amount=total_amount,
                        used_amount=0.00,
                        frozen_amount=0.00,
                        remaining_amount=total_amount,
                        rollover_amount=rollover_amount,
                        status=UserSubsidyStatus.ACTIVE,
                        valid_from=date(year, month, 1),
                        valid_to=date(year, month + 1, 1) if month < 12 else date(year + 1, 1, 1)
                    )
                    
                    self.db.add(user_subsidy)
                    created_count += 1
        
        self.db.commit()
        return created_count

    def get_user_subsidy(self, user_id: int, year: int, month: int) -> Optional[UserSubsidy]:
        return self.db.query(UserSubsidy).filter(
            UserSubsidy.user_id == user_id,
            UserSubsidy.subsidy_year == year,
            UserSubsidy.subsidy_month == month,
            UserSubsidy.status == UserSubsidyStatus.ACTIVE
        ).first()

    def get_current_month_subsidy(self, user_id: int) -> Optional[UserSubsidy]:
        today = date.today()
        return self.get_user_subsidy(user_id, today.year, today.month)

    def check_subsidy_availability(self, user_id: int, amount: float) -> tuple:
        subsidy = self.get_current_month_subsidy(user_id)
        
        if not subsidy:
            return False, "本月没有可用补贴"
        
        if subsidy.status != UserSubsidyStatus.ACTIVE:
            return False, f"补贴状态异常: {subsidy.status.value}"
        
        if subsidy.is_frozen:
            return False, f"补贴已被冻结: {subsidy.frozen_reason or '未知原因'}"
        
        if subsidy.remaining_amount < amount:
            return False, f"补贴余额不足，剩余: {subsidy.remaining_amount}，需要: {amount}"
        
        rule = subsidy.rule
        if rule:
            if rule.per_transaction_limit and amount > rule.per_transaction_limit:
                return False, f"单笔交易补贴限额为 {rule.per_transaction_limit}"
            
            if rule.daily_limit:
                today = date.today()
                daily_usage = self.db.query(SubsidyUsage).filter(
                    SubsidyUsage.user_id == user_id,
                    SubsidyUsage.usage_date == today
                ).all()
                
                daily_total = sum(float(u.amount) for u in daily_usage)
                if daily_total + amount > rule.daily_limit:
                    return False, f"今日补贴限额已用尽，已使用: {daily_total}，限额: {rule.daily_limit}"
        
        return True, None

    def use_subsidy(self, user_id: int, amount: float, transaction_id: int = None,
                    operator_id: int = None, terminal_id: str = None) -> tuple:
        available, message = self.check_subsidy_availability(user_id, amount)
        
        if not available:
            return False, message
        
        subsidy = self.get_current_month_subsidy(user_id)
        
        if subsidy.remaining_amount < amount:
            return False, "补贴余额不足"
        
        before_balance = float(subsidy.remaining_amount)
        subsidy.used_amount = float(subsidy.used_amount) + amount
        subsidy.remaining_amount = float(subsidy.remaining_amount) - amount
        
        if subsidy.remaining_amount <= 0:
            subsidy.status = UserSubsidyStatus.USED_UP
        
        usage = SubsidyUsage(
            user_id=user_id,
            user_subsidy_id=subsidy.id,
            transaction_id=transaction_id,
            usage_date=date.today(),
            amount=amount,
            subsidy_year=subsidy.subsidy_year,
            subsidy_month=subsidy.subsidy_month,
            before_balance=before_balance,
            after_balance=float(subsidy.remaining_amount),
            operator_id=operator_id,
            terminal_id=terminal_id
        )
        
        self.db.add(usage)
        self.db.commit()
        
        return True, f"成功使用补贴 {amount} 元，剩余: {subsidy.remaining_amount} 元"

    def freeze_user_subsidy(self, user_id: int, reason: str, frozen_by_id: int = None) -> tuple:
        subsidy = self.get_current_month_subsidy(user_id)
        
        if not subsidy:
            return False, "本月没有可用补贴"
        
        if subsidy.is_frozen:
            return False, "补贴已经被冻结"
        
        subsidy.is_frozen = True
        subsidy.frozen_reason = reason
        subsidy.frozen_at = datetime.now()
        subsidy.frozen_by_id = frozen_by_id
        subsidy.status = UserSubsidyStatus.FROZEN
        
        self.db.commit()
        return True, "补贴已成功冻结"

    def unfreeze_user_subsidy(self, user_id: int) -> tuple:
        subsidy = self.get_current_month_subsidy(user_id)
        
        if not subsidy:
            return False, "本月没有可用补贴"
        
        if not subsidy.is_frozen:
            return False, "补贴未被冻结"
        
        subsidy.is_frozen = False
        subsidy.frozen_reason = None
        subsidy.frozen_at = None
        subsidy.frozen_by_id = None
        subsidy.status = UserSubsidyStatus.ACTIVE
        
        self.db.commit()
        return True, "补贴已成功解冻"

    def get_subsidy_usage_history(self, user_id: int, start_date: date = None,
                                    end_date: date = None, page: int = 1,
                                    page_size: int = 20) -> tuple:
        query = self.db.query(SubsidyUsage).filter(SubsidyUsage.user_id == user_id)
        
        if start_date:
            query = query.filter(SubsidyUsage.usage_date >= start_date)
        if end_date:
            query = query.filter(SubsidyUsage.usage_date <= end_date)
        
        total = query.count()
        usages = query.order_by(SubsidyUsage.usage_date.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return usages, total

    def get_user_subsidy_summary(self, user_id: int) -> dict:
        today = date.today()
        current_subsidy = self.get_user_subsidy(user_id, today.year, today.month)
        
        total_usage = self.db.query(SubsidyUsage).filter(
            SubsidyUsage.user_id == user_id,
            SubsidyUsage.subsidy_year == today.year,
            SubsidyUsage.subsidy_month == today.month
        ).count()
        
        today_usage = self.db.query(SubsidyUsage).filter(
            SubsidyUsage.user_id == user_id,
            SubsidyUsage.usage_date == today
        ).all()
        
        today_total = sum(float(u.amount) for u in today_usage)
        
        return {
            "current_subsidy": current_subsidy,
            "total_transactions": total_usage,
            "today_usage_count": len(today_usage),
            "today_usage_amount": today_total
        }

    def process_transaction_with_subsidy(self, user_id: int, total_amount: float,
                                          use_subsidy: bool = True, use_balance: bool = True,
                                          operator_id: int = None, terminal_id: str = None) -> dict:
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return {"success": False, "message": "用户不存在"}
        
        remaining_amount = total_amount
        subsidy_used = 0.00
        balance_used = 0.00
        cash_needed = 0.00
        
        if use_subsidy:
            current_subsidy = self.get_current_month_subsidy(user_id)
            if current_subsidy and current_subsidy.remaining_amount > 0:
                subsidy_amount = min(remaining_amount, float(current_subsidy.remaining_amount))
                available, message = self.check_subsidy_availability(user_id, subsidy_amount)
                
                if available:
                    subsidy_used = subsidy_amount
                    remaining_amount -= subsidy_amount
        
        if use_balance and remaining_amount > 0 and float(user.balance) > 0:
            balance_amount = min(remaining_amount, float(user.balance))
            balance_used = balance_amount
            remaining_amount -= balance_amount
        
        if remaining_amount > 0:
            cash_needed = remaining_amount
        
        return {
            "success": True,
            "total_amount": total_amount,
            "subsidy_used": subsidy_used,
            "balance_used": balance_used,
            "cash_needed": cash_needed,
            "remaining_after_subsidy": total_amount - subsidy_used,
            "remaining_after_balance": total_amount - subsidy_used - balance_used
        }
