"""
CampusPass — APScheduler Background Tasks
Runs every 15 minutes to check for reminders, late alerts, and escalations.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from database import SessionLocal
from models import (
    Pass, Student, Staff, Notification,
    PassStatusEnum, StaffRoleEnum,
    RecipientTypeEnum, NotificationTypeEnum,
    NotificationChannelEnum, NotificationStatusEnum,
)

logger = logging.getLogger("campuspass.scheduler")


def check_pass_notifications():
    """
    Background job that runs every 15 minutes.
    Checks for:
      - Return reminders (45 min before expected_in_time)
      - Late alerts (past expected_in_time)
      - Escalations (2 hours past expected_in_time)
    """
    db: Session = SessionLocal()

    try:
        now = datetime.utcnow()
        logger.info(f"[Scheduler] Running notification check at {now}")

        # ─── EVENT 2: Return Reminder ───
        # 45 minutes before expected_in_time, student is OUTSIDE
        reminder_threshold = now + timedelta(minutes=45)
        outside_passes = db.query(Pass).filter(
            Pass.status == PassStatusEnum.OUTSIDE,
            Pass.expected_in_time <= reminder_threshold,
            Pass.expected_in_time > now,  # Not yet late
        ).all()

        for p in outside_passes:
            # Check if reminder already sent
            existing = db.query(Notification).filter(
                Notification.pass_id == p.id,
                Notification.type == NotificationTypeEnum.REMINDER,
            ).first()

            if not existing:
                student = db.query(Student).filter(Student.id == p.student_id).first()
                notification = Notification(
                    recipient_id=p.student_id,
                    recipient_type=RecipientTypeEnum.STUDENT,
                    pass_id=p.id,
                    type=NotificationTypeEnum.REMINDER,
                    message=f"Reminder: You must return to campus by {p.expected_in_time.strftime('%I:%M %p')}.",
                    channel=NotificationChannelEnum.IN_APP,
                    status=NotificationStatusEnum.SENT,
                )
                db.add(notification)
                logger.info(f"[Scheduler] Sent return reminder for pass {p.id} to student {student.college_id if student else p.student_id}")

        # ─── EVENT 3: Late Alert ───
        # Past expected_in_time, student is still OUTSIDE
        late_passes = db.query(Pass).filter(
            Pass.status == PassStatusEnum.OUTSIDE,
            Pass.expected_in_time <= now,
        ).all()

        for p in late_passes:
            student = db.query(Student).filter(Student.id == p.student_id).first()
            student_name = student.full_name if student else "Unknown"

            # Update status to LATE
            p.status = PassStatusEnum.LATE
            logger.info(f"[Scheduler] Marked pass {p.id} as LATE for student {student_name}")

            # Check if late notification already sent
            existing = db.query(Notification).filter(
                Notification.pass_id == p.id,
                Notification.type == NotificationTypeEnum.LATE,
            ).first()

            if not existing:
                # Notify student
                student_notif = Notification(
                    recipient_id=p.student_id,
                    recipient_type=RecipientTypeEnum.STUDENT,
                    pass_id=p.id,
                    type=NotificationTypeEnum.LATE,
                    message=f"Alert: You are late! Expected return was {p.expected_in_time.strftime('%I:%M %p')}.",
                    channel=NotificationChannelEnum.IN_APP,
                    status=NotificationStatusEnum.SENT,
                )
                db.add(student_notif)

                # Notify caretaker(s)
                caretakers = db.query(Staff).filter(
                    Staff.role == StaffRoleEnum.CARETAKER,
                    Staff.is_active == True,
                ).all()
                for ct in caretakers:
                    ct_notif = Notification(
                        recipient_id=ct.id,
                        recipient_type=RecipientTypeEnum.STAFF,
                        pass_id=p.id,
                        type=NotificationTypeEnum.LATE,
                        message=f"Alert: {student_name} is late. Expected return was {p.expected_in_time.strftime('%I:%M %p')}.",
                        channel=NotificationChannelEnum.IN_APP,
                        status=NotificationStatusEnum.SENT,
                    )
                    db.add(ct_notif)

        # ─── EVENT 4: Escalation ───
        # 2 hours past expected_in_time, still OUTSIDE or LATE
        escalation_threshold = now - timedelta(hours=2)
        escalation_passes = db.query(Pass).filter(
            Pass.status.in_([PassStatusEnum.OUTSIDE, PassStatusEnum.LATE]),
            Pass.expected_in_time <= escalation_threshold,
        ).all()

        for p in escalation_passes:
            student = db.query(Student).filter(Student.id == p.student_id).first()
            student_name = student.full_name if student else "Unknown"

            # Update status to NOT_RETURNED
            p.status = PassStatusEnum.NOT_RETURNED
            logger.info(f"[Scheduler] Escalated pass {p.id} to NOT_RETURNED for student {student_name}")

            # Check if escalation notification already sent
            existing = db.query(Notification).filter(
                Notification.pass_id == p.id,
                Notification.type == NotificationTypeEnum.ESCALATION,
            ).first()

            if not existing:
                # Notify warden(s)
                wardens = db.query(Staff).filter(
                    Staff.role == StaffRoleEnum.WARDEN,
                    Staff.is_active == True,
                ).all()
                for w in wardens:
                    w_notif = Notification(
                        recipient_id=w.id,
                        recipient_type=RecipientTypeEnum.STAFF,
                        pass_id=p.id,
                        type=NotificationTypeEnum.ESCALATION,
                        message=f"URGENT: {student_name} has not returned since {p.exit_time.strftime('%I:%M %p') if p.exit_time else 'exit'}.",
                        channel=NotificationChannelEnum.IN_APP,
                        status=NotificationStatusEnum.SENT,
                    )
                    db.add(w_notif)

        db.commit()
        logger.info("[Scheduler] Notification check completed successfully.")

    except Exception as e:
        logger.error(f"[Scheduler] Error during notification check: {str(e)}")
        db.rollback()
    finally:
        db.close()
