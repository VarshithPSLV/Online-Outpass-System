"""
CampusPass — Pass Business Logic
All 6 business rules enforced before pass creation.
"""

from datetime import date, datetime, timedelta
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models import (
    Student, Pass, Guardian, StudentGuardianMap, WeeklyOutingLog,
    PassTypeEnum, PassStatusEnum, GenderEnum,
)
from schemas import PassApplyRequest


def get_week_start(d: date) -> date:
    """Get the Monday of the week for a given date."""
    return d - timedelta(days=d.weekday())


def get_weekly_outing_count(db: Session, student_id: int) -> int:
    """Count passes in the current Mon–Sun week from weekly_outing_log."""
    today = date.today()
    week_start = get_week_start(today)
    return db.query(WeeklyOutingLog).filter(
        WeeklyOutingLog.student_id == student_id,
        WeeklyOutingLog.week_start == week_start,
    ).count()


def validate_pass_application(
    db: Session,
    student: Student,
    request: PassApplyRequest,
) -> dict:
    """
    Validate all business rules for a pass application.
    Returns a dict with routing info: { approver_role, week_limit_override }
    Raises HTTPException on any rule violation.
    """

    # ─── RULE 2: One active pass at a time ───
    active_statuses = [
        PassStatusEnum.PENDING,
        PassStatusEnum.APPROVED,
        PassStatusEnum.OUTSIDE,
    ]
    active_pass = db.query(Pass).filter(
        Pass.student_id == student.id,
        Pass.status.in_(active_statuses),
    ).first()

    if active_pass:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You already have an active pass (ID: {active_pass.id}, Status: {active_pass.status.value}). "
                   f"Cancel or wait for it to complete before applying again.",
        )

    # ─── RULE 4: Pass advance requirement ───
    today = date.today()

    if request.pass_type == PassTypeEnum.GENERAL:
        if request.start_date < today + timedelta(days=1):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GENERAL pass requires start_date to be at least 1 day in advance.",
            )

    elif request.pass_type == PassTypeEnum.LEAVE:
        if request.start_date < today + timedelta(days=1):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="LEAVE pass requires start_date to be at least 1 day in advance.",
            )
    # EMERGENCY: no restriction

    # ─── RULE 5: Guardian logic (girls only) ───
    if student.gender == GenderEnum.FEMALE:
        if not request.guardian_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Female students must select a verified guardian when applying for a pass.",
            )

        # Verify guardian exists and is linked to student
        guardian_map = db.query(StudentGuardianMap).filter(
            StudentGuardianMap.student_id == student.id,
            StudentGuardianMap.guardian_id == request.guardian_id,
        ).first()

        if not guardian_map:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected guardian is not registered to your account.",
            )

        guardian = db.query(Guardian).filter(Guardian.id == request.guardian_id).first()
        if not guardian or not guardian.is_verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected guardian must be verified before applying for a pass.",
            )

    # ─── RULE 3: Weekly outing limit ───
    weekly_count = get_weekly_outing_count(db, student.id)
    week_limit_override = weekly_count >= 3

    # ─── RULE 6: Pass type routing ───
    if request.pass_type == PassTypeEnum.EMERGENCY:
        approver_role = "WARDEN"
    elif request.pass_type == PassTypeEnum.LEAVE:
        approver_role = "WARDEN"  # Requires caretaker + warden + parent
    elif request.pass_type == PassTypeEnum.GENERAL:
        if week_limit_override:
            approver_role = "WARDEN"
        else:
            approver_role = "CARETAKER"
    else:
        approver_role = "CARETAKER"

    return {
        "approver_role": approver_role,
        "week_limit_override": week_limit_override,
    }
