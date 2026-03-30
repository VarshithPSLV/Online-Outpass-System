"""
CampusPass — Gate Router
Security endpoints: exit, entry, guardian verify, dashboard.
"""

from datetime import datetime, date
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import and_

from database import get_db
from models import (
    Pass, Student, Guardian, Notification,
    PassStatusEnum, GenderEnum,
    RecipientTypeEnum, NotificationTypeEnum,
    NotificationChannelEnum, NotificationStatusEnum,
)
from schemas import GateDashboardItem, PassResponse, GuardianVerifyRequest
from auth.utils import require_security, get_current_user

router = APIRouter(prefix="/gate", tags=["Gate"])


def _pass_to_gate_item(p: Pass) -> GateDashboardItem:
    return GateDashboardItem(
        pass_id=p.id,
        student_name=p.student.full_name,
        student_college_id=p.student.college_id,
        student_gender=p.student.gender.value,
        hostel_block=p.student.hostel_block,
        room_number=p.student.room_number,
        pass_type=p.pass_type.value,
        out_time=p.out_time,
        expected_in_time=p.expected_in_time,
        status=p.status.value,
        guardian_id=p.guardian_id,
        guardian_name=p.guardian.name if p.guardian else None,
        guardian_verified=p.guardian_verified,
        exit_time=p.exit_time,
        entry_time=p.entry_time,
        created_at=p.created_at,
        approved_at=p.approved_at,
        rejection_reason=p.rejection_reason,
        approver_name=p.approver.full_name if p.approver else None,
        start_date=p.start_date,
    )


@router.get("/dashboard", response_model=List[GateDashboardItem])
def gate_dashboard(
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Get today's and upcoming approved passes for the gate dashboard."""
    today = date.today()
    passes = db.query(Pass).filter(
        Pass.end_date >= today,
        Pass.status.in_([
            PassStatusEnum.APPROVED,
            PassStatusEnum.OUTSIDE,
            PassStatusEnum.LATE,
        ]),
    ).all()
    return [_pass_to_gate_item(p) for p in passes]


@router.get("/pending-guardian-verification", response_model=List[GateDashboardItem])
def get_pending_guardian_verification(
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Get pending passes from FEMALE students that need guardian verification.
    Security staff must verify these before caretaker can approve.
    """
    passes = db.query(Pass).filter(
        Pass.status == PassStatusEnum.PENDING,
        Student.gender == GenderEnum.FEMALE,
        Pass.guardian_id.isnot(None),
        Pass.guardian_verified == False,
    ).join(Student).all()
    return [_pass_to_gate_item(p) for p in passes]


@router.get("/live", response_model=List[GateDashboardItem])
def get_live_outside(
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Get currently outside students."""
    passes = db.query(Pass).filter(
        Pass.status.in_([PassStatusEnum.OUTSIDE, PassStatusEnum.LATE]),
    ).all()
    return [_pass_to_gate_item(p) for p in passes]


@router.get("/student/{college_id}/passes", response_model=List[GateDashboardItem])
def get_student_passes(
    college_id: str,
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Get all passes for a student by college ID.
    Shows: pending, approved, rejected, cancelled status.
    Used by security to see pass history and approval status.
    """
    student = db.query(Student).filter(Student.college_id == college_id).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {college_id} not found")

    passes = db.query(Pass).filter(Pass.student_id == student.id).order_by(Pass.created_at.desc()).all()
    return [_pass_to_gate_item(p) for p in passes]


@router.get("/pass-status/{pass_id}", response_model=GateDashboardItem)
def get_pass_status(
    pass_id: int,
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Get detailed status of a specific pass.
    Shows: approval status, rejection reason, approver info, timestamps.
    """
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")
    return _pass_to_gate_item(p)


@router.post("/{pass_id}/exit", response_model=GateDashboardItem)
def record_exit(
    pass_id: int,
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Record student exit. Sets exit_time and status=OUTSIDE."""
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    if p.status != PassStatusEnum.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pass must be APPROVED to record exit. Current status: {p.status.value}",
        )

    # RULE 5: Guardian verification for girls
    student = db.query(Student).filter(Student.id == p.student_id).first()
    if student.gender == GenderEnum.FEMALE and p.guardian_id:
        if not p.guardian_verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Guardian must be verified before allowing exit for female students. Use /gate/{id}/verify-guardian first.",
            )

    p.exit_time = datetime.utcnow()
    p.status = PassStatusEnum.OUTSIDE
    db.commit()
    db.refresh(p)

    return _pass_to_gate_item(p)


@router.post("/{pass_id}/entry", response_model=GateDashboardItem)
def record_entry(
    pass_id: int,
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Record student entry. Sets entry_time and status=RETURNED."""
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    if p.status not in (PassStatusEnum.OUTSIDE, PassStatusEnum.LATE):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Student must be OUTSIDE or LATE to record entry. Current status: {p.status.value}",
        )

    p.entry_time = datetime.utcnow()
    p.status = PassStatusEnum.RETURNED
    db.commit()
    db.refresh(p)

    # Create return notification
    notification = Notification(
        recipient_id=p.student_id,
        recipient_type=RecipientTypeEnum.STUDENT,
        pass_id=p.id,
        type=NotificationTypeEnum.RETURNED,
        message="Welcome back! You have successfully returned to campus.",
        channel=NotificationChannelEnum.IN_APP,
        status=NotificationStatusEnum.SENT,
    )
    db.add(notification)
    db.commit()

    return _pass_to_gate_item(p)


@router.post("/{pass_id}/verify-guardian", response_model=GateDashboardItem)
def verify_guardian(
    pass_id: int,
    request: GuardianVerifyRequest = GuardianVerifyRequest(),
    current_user: dict = Depends(require_security),
    db: Session = Depends(get_db),
):
    """Mark guardian as present/verified for a female student's pass."""
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    if not p.guardian_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This pass has no guardian assigned.",
        )

    student = db.query(Student).filter(Student.id == p.student_id).first()
    if student.gender != GenderEnum.FEMALE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Guardian verification is only required for female students.",
        )

    p.guardian_verified = request.verified
    db.commit()
    db.refresh(p)

    return _pass_to_gate_item(p)
