from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR
import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None


def get_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler()
    return _scheduler


def job_executed_listener(event):
    logger.info(f"Job executed successfully: {event.job_id} at {datetime.now()}")


def job_error_listener(event):
    logger.error(f"Job {event.job_id} failed with exception: {event.exception}")
    if event.traceback:
        logger.error(event.traceback)


def init_scheduler() -> AsyncIOScheduler:
    global _scheduler
    
    _scheduler = AsyncIOScheduler()
    
    _scheduler.add_listener(job_executed_listener, EVENT_JOB_EXECUTED)
    _scheduler.add_listener(job_error_listener, EVENT_JOB_ERROR)
    
    from scheduler.tasks import (
        check_inventory_alert_task,
        check_reservation_reminder_task,
        check_overdue_todos_task,
        generate_daily_report_task,
        generate_monthly_subsidy_task,
        check_temperature_alert_task
    )
    
    _scheduler.add_job(
        check_inventory_alert_task,
        CronTrigger(hour='8,12,18'),
        id='check_inventory_alert',
        name='库存预警检查',
        replace_existing=True
    )
    
    _scheduler.add_job(
        check_reservation_reminder_task,
        CronTrigger(hour='*/2'),
        id='check_reservation_reminder',
        name='预约提醒检查',
        replace_existing=True
    )
    
    _scheduler.add_job(
        check_overdue_todos_task,
        CronTrigger(hour='9,17'),
        id='check_overdue_todos',
        name='待办事项过期检查',
        replace_existing=True
    )
    
    _scheduler.add_job(
        generate_daily_report_task,
        CronTrigger(hour='1', minute='0'),
        id='generate_daily_report',
        name='生成日报表',
        replace_existing=True
    )
    
    _scheduler.add_job(
        check_temperature_alert_task,
        IntervalTrigger(minutes=30),
        id='check_temperature_alert',
        name='温度异常检查',
        replace_existing=True
    )
    
    _scheduler.add_job(
        generate_monthly_subsidy_task,
        CronTrigger(day='1', hour='0', minute='0'),
        id='generate_monthly_subsidy',
        name='生成月度补贴',
        replace_existing=True
    )
    
    _scheduler.start()
    logger.info("Scheduler initialized and started")
    
    return _scheduler


def shutdown_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown()
        logger.info("Scheduler shut down")


def run_task_immediately(task_id: str):
    global _scheduler
    if _scheduler:
        job = _scheduler.get_job(task_id)
        if job:
            job.modify(next_run_time=datetime.now())
            logger.info(f"Task {task_id} scheduled to run immediately")
            return True
    return False
