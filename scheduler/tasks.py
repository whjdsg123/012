from datetime import datetime, date, timedelta
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)


def get_db_session():
    from database import SessionLocal
    return SessionLocal()


async def check_inventory_alert_task():
    logger.info("Starting inventory alert check task...")
    
    db = get_db_session()
    try:
        from services.inventory_service import InventoryService
        from services.notification_service import NotificationService
        from models.notification import NotificationType
        from models.user import User, UserType
        
        inventory_service = InventoryService(db)
        notification_service = NotificationService(db)
        
        low_stock_items = inventory_service.check_low_stock()
        
        if not low_stock_items:
            logger.info("No low stock items found")
            return
        
        admin_users = db.query(User).filter(
            User.user_type.in_([UserType.ADMIN, UserType.STAFF]),
            User.status == 'active'
        ).all()
        
        admin_ids = [user.id for user in admin_users]
        
        if not admin_ids:
            logger.warning("No admin users found to notify")
            return
        
        existing_alerts = db.execute(
            "SELECT reference_id FROM notifications "
            "WHERE notification_type = :type AND created_at >= :cutoff",
            {
                "type": NotificationType.INVENTORY.value,
                "cutoff": datetime.now() - timedelta(hours=4)
            }
        ).fetchall()
        
        notified_ingredient_ids = {row[0] for row in existing_alerts}
        
        for item in low_stock_items:
            ingredient_id = item['ingredient_id']
            
            if ingredient_id in notified_ingredient_ids:
                continue
            
            notification_service.create_inventory_alert(
                ingredient_name=item['ingredient_name'],
                current_stock=item['current_quantity'],
                minimum_stock=item['minimum_stock'],
                user_ids=admin_ids
            )
            
            logger.info(f"Inventory alert sent for ingredient: {item['ingredient_name']}")
        
        db.commit()
        logger.info(f"Inventory alert check completed. Processed {len(low_stock_items)} items.")
        
    except Exception as e:
        logger.error(f"Error in inventory alert task: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


async def check_reservation_reminder_task():
    logger.info("Starting reservation reminder task...")
    
    db = get_db_session()
    try:
        from services.reservation_service import ReservationService
        from services.notification_service import NotificationService
        from models.reservation import ReservationStatus
        from models.notification import NotificationType
        
        reservation_service = ReservationService(db)
        notification_service = NotificationService(db)
        
        upcoming_reservations = db.execute(
            """
            SELECT r.id, r.user_id, r.reservation_date, r.start_time, r.reservation_no,
                   a.name as area_name, s.seat_number
            FROM seat_reservations r
            JOIN dining_areas a ON r.area_id = a.id
            JOIN seats s ON r.seat_id = s.id
            WHERE r.status = :status
            AND r.reservation_date = :tomorrow
            AND r.reminder_sent IS NOT TRUE
            """,
            {
                "status": ReservationStatus.CONFIRMED.value,
                "tomorrow": date.today() + timedelta(days=1)
            }
        ).fetchall()
        
        for row in upcoming_reservations:
            reservation_id = row[0]
            user_id = row[1]
            reservation_date = row[2]
            start_time = row[3]
            reservation_no = row[4]
            area_name = row[5]
            seat_number = row[6]
            
            title = "就餐预约提醒"
            content = (
                f"您预约的座位将于明天 ({reservation_date}) {start_time} 开始用餐。\n"
                f"区域: {area_name}，座位号: {seat_number}\n"
                f"预约号: {reservation_no}\n"
                f"请准时到达，提前15分钟可以扫码签到。"
            )
            
            notification_service.create_notification(
                user_id=user_id,
                title=title,
                content=content,
                notification_type=NotificationType.RESERVATION,
                reference_id=reservation_id,
                reference_type="reservation_reminder_24h"
            )
            
            db.execute(
                "UPDATE seat_reservations SET reminder_sent = TRUE WHERE id = :id",
                {"id": reservation_id}
            )
            
            logger.info(f"Reservation reminder sent for reservation: {reservation_no}")
        
        today_reservations = db.execute(
            """
            SELECT r.id, r.user_id, r.reservation_date, r.start_time, r.reservation_no,
                   a.name as area_name, s.seat_number
            FROM seat_reservations r
            JOIN dining_areas a ON r.area_id = a.id
            JOIN seats s ON r.seat_id = s.id
            WHERE r.status = :status
            AND r.reservation_date = :today
            AND r.hour_reminder_sent IS NOT TRUE
            AND r.start_time <= :two_hours_later
            AND r.start_time > :now
            """,
            {
                "status": ReservationStatus.CONFIRMED.value,
                "today": date.today(),
                "two_hours_later": (datetime.now() + timedelta(hours=2)).time(),
                "now": datetime.now().time()
            }
        ).fetchall()
        
        for row in today_reservations:
            reservation_id = row[0]
            user_id = row[1]
            reservation_date = row[2]
            start_time = row[3]
            reservation_no = row[4]
            area_name = row[5]
            seat_number = row[6]
            
            title = "就餐即将开始提醒"
            content = (
                f"您预约的座位将于 {start_time} 开始用餐。\n"
                f"区域: {area_name}，座位号: {seat_number}\n"
                f"请准备前往，提前扫码签到。"
            )
            
            notification_service.create_notification(
                user_id=user_id,
                title=title,
                content=content,
                notification_type=NotificationType.RESERVATION,
                reference_id=reservation_id,
                reference_type="reservation_reminder_2h"
            )
            
            db.execute(
                "UPDATE seat_reservations SET hour_reminder_sent = TRUE WHERE id = :id",
                {"id": reservation_id}
            )
            
            logger.info(f"2-hour reminder sent for reservation: {reservation_no}")
        
        db.commit()
        logger.info("Reservation reminder task completed.")
        
    except Exception as e:
        logger.error(f"Error in reservation reminder task: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


async def check_overdue_todos_task():
    logger.info("Starting overdue todos check task...")
    
    db = get_db_session()
    try:
        from services.notification_service import NotificationService
        from models.notification import Todo, TodoStatus, NotificationType
        
        notification_service = NotificationService(db)
        
        overdue_count = notification_service.check_overdue_todos()
        
        if overdue_count > 0:
            overdue_todos = db.query(Todo).filter(
                Todo.status == TodoStatus.OVERDUE,
                Todo.overdue_notification_sent.isnot(True)
            ).all()
            
            for todo in overdue_todos:
                title = "待办事项已过期"
                content = (
                    f"您的待办事项 '{todo.title}' 已超过截止日期。\n"
                    f"请尽快处理或取消该任务。"
                )
                
                notification_service.create_notification(
                    user_id=todo.user_id,
                    title=title,
                    content=content,
                    notification_type=NotificationType.SYSTEM,
                    reference_id=todo.id,
                    reference_type="overdue_todo"
                )
                
                todo.overdue_notification_sent = True
            
            db.commit()
        
        logger.info(f"Overdue todos check completed. {overdue_count} todos marked as overdue.")
        
    except Exception as e:
        logger.error(f"Error in overdue todos task: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


async def generate_daily_report_task():
    logger.info("Starting daily report generation task...")
    
    db = get_db_session()
    try:
        from services.sales_service import SalesService
        from services.notification_service import NotificationService
        from models.user import User, UserType
        from models.notification import NotificationType
        
        sales_service = SalesService(db)
        notification_service = NotificationService(db)
        
        report = sales_service.generate_daily_report(date.today() - timedelta(days=1))
        
        if report:
            admin_users = db.query(User).filter(
                User.user_type.in_([UserType.ADMIN, UserType.STAFF]),
                User.status == 'active'
            ).all()
            
            for user in admin_users:
                title = f"日报表已生成 - {report.report_date}"
                content = (
                    f"日期: {report.report_date}\n"
                    f"交易笔数: {report.total_transactions}\n"
                    f"总金额: {report.total_amount} 元\n"
                    f"补贴使用: {report.total_subsidy_used} 元\n"
                    f"人均消费: {report.average_spending} 元\n"
                    f"学生: {report.student_count} 人次\n"
                    f"教职工: {report.teacher_count + report.staff_count} 人次"
                )
                
                notification_service.create_notification(
                    user_id=user.id,
                    title=title,
                    content=content,
                    notification_type=NotificationType.SYSTEM,
                    reference_id=report.id,
                    reference_type="daily_report"
                )
            
            db.commit()
            logger.info(f"Daily report generated for {report.report_date}")
        
    except Exception as e:
        logger.error(f"Error in daily report task: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


async def generate_monthly_subsidy_task():
    today = date.today()
    if today.day != 1:
        logger.info("Not first day of month, skipping monthly subsidy task")
        return
    
    logger.info("Starting monthly subsidy generation task...")
    
    db = get_db_session()
    try:
        from services.subsidy_service import SubsidyService
        from services.notification_service import NotificationService
        from models.subsidy import UserSubsidy
        from models.notification import NotificationType
        
        subsidy_service = SubsidyService(db)
        notification_service = NotificationService(db)
        
        count = subsidy_service.generate_monthly_subsidies(today.year, today.month)
        
        if count > 0:
            new_subsidies = db.query(UserSubsidy).filter(
                UserSubsidy.subsidy_year == today.year,
                UserSubsidy.subsidy_month == today.month,
                UserSubsidy.notification_sent.isnot(True)
            ).all()
            
            for subsidy in new_subsidies:
                notification_service.create_subsidy_notification(
                    user_id=subsidy.user_id,
                    amount=float(subsidy.total_amount),
                    month=today.month,
                    year=today.year
                )
                subsidy.notification_sent = True
            
            db.commit()
        
        logger.info(f"Monthly subsidy generation completed. {count} subsidies generated.")
        
    except Exception as e:
        logger.error(f"Error in monthly subsidy task: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


async def check_temperature_alert_task():
    logger.info("Starting temperature alert check task...")
    
    db = get_db_session()
    try:
        from services.food_safety_service import FoodSafetyService
        from services.notification_service import NotificationService
        from models.user import User, UserType
        from models.notification import NotificationType
        
        food_safety_service = FoodSafetyService(db)
        notification_service = NotificationService(db)
        
        out_of_range_logs = food_safety_service.get_out_of_range_temperatures(hours=1)
        
        if out_of_range_logs:
            admin_users = db.query(User).filter(
                User.user_type.in_([UserType.ADMIN, UserType.STAFF]),
                User.status == 'active'
            ).all()
            
            admin_ids = [user.id for user in admin_users]
            
            for log in out_of_range_logs:
                title = f"温度异常警报 - {log.log_type.value}"
                content = (
                    f"设备: {log.equipment_name or log.location}\n"
                    f"当前温度: {log.temperature}°C\n"
                    f"允许范围: {log.min_temperature or '无下限'} - {log.max_temperature or '无上限'} °C\n"
                    f"时间: {log.log_date}\n"
                    f"请立即检查并处理！"
                )
                
                notification_service.send_notification_to_users(
                    user_ids=admin_ids,
                    title=title,
                    content=content,
                    notification_type=NotificationType.FOOD_SAFETY
                )
                
                logger.warning(f"Temperature alert sent: {log.log_type.value} - {log.temperature}°C")
        
        logger.info(f"Temperature alert check completed. {len(out_of_range_logs)} alerts found.")
        
    except Exception as e:
        logger.error(f"Error in temperature alert task: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()
