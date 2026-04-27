from typing import List, Optional, Tuple, Dict
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from models.food_safety import (
    FoodSafetyRecord, FoodSafetyType,
    InspectionRecord, InspectionResult,
    TemperatureLog, TemperatureType
)
from models.user import User
from datetime import datetime, date, timedelta


class FoodSafetyService:
    def __init__(self, db: Session):
        self.db = db

    def create_record(self, record_type: FoodSafetyType, title: str,
                       operator_id: int = None, description: str = None,
                       location: str = None, equipment: str = None,
                       batch_no: str = None, ingredient_id: int = None,
                       supplier_id: int = None, purchase_receive_id: int = None,
                       production_plan_id: int = None, temperature: float = None,
                       temperature_type: TemperatureType = None,
                       ph_value: float = None, humidity: float = None,
                       notes: str = None) -> FoodSafetyRecord:
        record = FoodSafetyRecord(
            record_no=f"FSR{datetime.now().strftime('%Y%m%d%H%M%S')}",
            record_type=record_type,
            record_date=datetime.now(),
            operator_id=operator_id,
            title=title,
            description=description,
            location=location,
            equipment=equipment,
            batch_no=batch_no,
            ingredient_id=ingredient_id,
            supplier_id=supplier_id,
            purchase_receive_id=purchase_receive_id,
            production_plan_id=production_plan_id,
            temperature=temperature,
            temperature_type=temperature_type,
            ph_value=ph_value,
            humidity=humidity,
            inspection_result=InspectionResult.PENDING,
            notes=notes
        )
        
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def create_temperature_log(self, log_type: TemperatureType, temperature: float,
                                location: str = None, equipment_id: str = None,
                                equipment_name: str = None, min_temperature: float = None,
                                max_temperature: float = None, operator_id: int = None,
                                notes: str = None) -> TemperatureLog:
        log = TemperatureLog(
            log_date=datetime.now(),
            log_type=log_type,
            location=location,
            equipment_id=equipment_id,
            equipment_name=equipment_name,
            temperature=temperature,
            min_temperature=min_temperature,
            max_temperature=max_temperature,
            operator_id=operator_id,
            notes=notes
        )
        
        log.check_range()
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        
        return log

    def create_inspection_record(self, inspection_type: str, title: str,
                                   inspector_id: int = None, inspected_area: str = None,
                                   description: str = None, checklist_items: Dict = None,
                                   total_score: float = None, passing_score: float = 70.0,
                                   findings: str = None, recommendations: str = None,
                                   corrective_actions_required: bool = False,
                                   corrective_action_deadline: datetime = None) -> InspectionRecord:
        record = InspectionRecord(
            inspection_no=f"INSP{datetime.now().strftime('%Y%m%d%H%M%S')}",
            inspection_type=inspection_type,
            inspection_date=datetime.now(),
            inspector_id=inspector_id,
            inspected_area=inspected_area,
            title=title,
            description=description,
            checklist_items=checklist_items,
            total_score=total_score,
            passing_score=passing_score,
            result=InspectionResult.PENDING,
            findings=findings,
            recommendations=recommendations,
            corrective_actions_required=corrective_actions_required,
            corrective_action_deadline=corrective_action_deadline
        )
        
        if total_score is not None:
            if total_score >= passing_score:
                record.result = InspectionResult.PASS
            else:
                record.result = InspectionResult.FAIL
        
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def get_records_by_type(self, record_type: FoodSafetyType,
                             start_date: date = None, end_date: date = None,
                             page: int = 1, page_size: int = 20) -> Tuple[List[FoodSafetyRecord], int]:
        query = self.db.query(FoodSafetyRecord).filter(
            FoodSafetyRecord.record_type == record_type
        )
        
        if start_date:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            query = query.filter(FoodSafetyRecord.record_date >= start_datetime)
        
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(FoodSafetyRecord.record_date <= end_datetime)
        
        total = query.count()
        records = query.order_by(
            FoodSafetyRecord.record_date.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return records, total

    def get_critical_records(self, hours: int = 24) -> List[FoodSafetyRecord]:
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        return self.db.query(FoodSafetyRecord).filter(
            FoodSafetyRecord.record_date >= cutoff_time,
            FoodSafetyRecord.is_critical == True
        ).order_by(FoodSafetyRecord.record_date.desc()).all()

    def get_out_of_range_temperatures(self, log_type: TemperatureType = None,
                                        hours: int = 24) -> List[TemperatureLog]:
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        query = self.db.query(TemperatureLog).filter(
            TemperatureLog.log_date >= cutoff_time,
            TemperatureLog.is_out_of_range == True
        )
        
        if log_type:
            query = query.filter(TemperatureLog.log_type == log_type)
        
        return query.order_by(TemperatureLog.log_date.desc()).all()

    def update_inspection_result(self, record_id: int, result: InspectionResult,
                                   inspector_id: int = None, findings: str = None,
                                   recommendations: str = None) -> Tuple[bool, str]:
        record = self.db.query(InspectionRecord).filter(
            InspectionRecord.id == record_id
        ).first()
        
        if not record:
            return False, "检查记录不存在"
        
        record.result = result
        record.inspector_id = inspector_id
        record.findings = findings
        record.recommendations = recommendations
        
        self.db.commit()
        return True, "检查结果已更新"

    def mark_corrective_action_complete(self, record_id: int,
                                           completion_notes: str = None) -> Tuple[bool, str]:
        record = self.db.query(InspectionRecord).filter(
            InspectionRecord.id == record_id
        ).first()
        
        if not record:
            return False, "检查记录不存在"
        
        if not record.corrective_actions_required:
            return False, "该记录不需要整改"
        
        record.corrective_action_status = "completed"
        record.corrective_action_completed_at = datetime.now()
        
        self.db.commit()
        return True, "整改已标记为完成"

    def get_food_safety_summary(self, days: int = 7) -> Dict:
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        total_records = self.db.query(FoodSafetyRecord).filter(
            FoodSafetyRecord.record_date >= start_date,
            FoodSafetyRecord.record_date <= end_date
        ).count()
        
        critical_records = self.db.query(FoodSafetyRecord).filter(
            FoodSafetyRecord.record_date >= start_date,
            FoodSafetyRecord.record_date <= end_date,
            FoodSafetyRecord.is_critical == True
        ).count()
        
        temp_logs = self.db.query(TemperatureLog).filter(
            TemperatureLog.log_date >= start_date,
            TemperatureLog.log_date <= end_date
        )
        total_temp_logs = temp_logs.count()
        out_of_range_temp_logs = temp_logs.filter(
            TemperatureLog.is_out_of_range == True
        ).count()
        
        inspections = self.db.query(InspectionRecord).filter(
            InspectionRecord.inspection_date >= start_date,
            InspectionRecord.inspection_date <= end_date
        )
        total_inspections = inspections.count()
        failed_inspections = inspections.filter(
            InspectionRecord.result == InspectionResult.FAIL
        ).count()
        
        return {
            "period_days": days,
            "total_records": total_records,
            "critical_records": critical_records,
            "temperature_logs": {
                "total": total_temp_logs,
                "out_of_range": out_of_range_temp_logs,
                "out_of_range_percentage": round(
                    (out_of_range_temp_logs / total_temp_logs * 100) if total_temp_logs > 0 else 0, 2
                )
            },
            "inspections": {
                "total": total_inspections,
                "failed": failed_inspections,
                "pass_rate": round(
                    ((total_inspections - failed_inspections) / total_inspections * 100) if total_inspections > 0 else 100, 2
                )
            }
        }

    def get_record_by_id(self, record_id: int) -> Optional[FoodSafetyRecord]:
        return self.db.query(FoodSafetyRecord).filter(
            FoodSafetyRecord.id == record_id
        ).first()

    def get_inspection_by_id(self, record_id: int) -> Optional[InspectionRecord]:
        return self.db.query(InspectionRecord).filter(
            InspectionRecord.id == record_id
        ).first()

    def get_temperature_logs(self, log_type: TemperatureType = None,
                              start_date: date = None, end_date: date = None,
                              page: int = 1, page_size: int = 20) -> Tuple[List[TemperatureLog], int]:
        query = self.db.query(TemperatureLog)
        
        if log_type:
            query = query.filter(TemperatureLog.log_type == log_type)
        
        if start_date:
            start_datetime = datetime.combine(start_date, datetime.min.time())
            query = query.filter(TemperatureLog.log_date >= start_datetime)
        
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(TemperatureLog.log_date <= end_datetime)
        
        total = query.count()
        logs = query.order_by(
            TemperatureLog.log_date.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return logs, total
