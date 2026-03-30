"""
CampusPass — Passes Router
Apply, approve, reject, cancel passes + student profile & data endpoints.
"""

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from models import (
    Student, Staff, Pass, Guardian, StudentGuardianMap,
    WeeklyOutingLog, Notification,
    PassTypeEnum, PassStatusEnum, GenderEnum,
    RecipientTypeEnum, NotificationTypeEnum, NotificationChannelEnum,
    NotificationStatusEnum, StaffRoleEnum,
)
from schemas import (
    PassApplyRequest, PassResponse, PassRejectRequest,
    StudentProfile, WeeklyCountResponse, NotificationResponse,
    GuardianCreate, GuardianResponse,
)
from auth.utils import (
    get_current_user, require_student,
    require_caretaker_or_warden, require_staff,
)
from passes.logic import validate_pass_application, get_week_start, get_weekly_outing_count

router = APIRouter(tags=["Passes"])


# ──────────────────────────────────────────────
# HELPER: Build PassResponse from ORM Pass
# ──────────────────────────────────────────────

def _pass_to_response(p: Pass) -> PassResponse:
    return PassResponse(
        id=p.id,
        student_id=p.student_id,
        student_name=p.student.full_name if p.student else None,
        student_college_id=p.student.college_id if p.student else None,
        student_gender=p.student.gender.value if p.student else None,
        student_hostel=p.student.hostel_block if p.student else None,
        student_room=p.student.room_number if p.student else None,
        pass_type=p.pass_type,
        reason=p.reason,
        start_date=p.start_date,
        end_date=p.end_date,
        out_time=p.out_time,
        expected_in_time=p.expected_in_time,
        exit_time=p.exit_time,
        entry_time=p.entry_time,
        status=p.status,
        guardian_id=p.guardian_id,
        guardian_name=p.guardian.name if p.guardian else None,
        guardian_verified=p.guardian_verified,
        approved_by=p.approved_by,
        approver_name=p.approver.full_name if p.approver else None,
        approved_at=p.approved_at,
        rejection_reason=p.rejection_reason,
        week_limit_override=p.week_limit_override,
        created_at=p.created_at,
    )


# ──────────────────────────────────────────────
# STUDENT PROFILE ENDPOINTS
# ──────────────────────────────────────────────

@router.get("/student/profile", response_model=StudentProfile)
def get_student_profile(current_user: dict = Depends(require_student)):
    student = current_user["db_user"]
    return StudentProfile.model_validate(student)


@router.get("/student/weekly-count", response_model=WeeklyCountResponse)
def get_student_weekly_count(
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    student = current_user["db_user"]
    week_start = get_week_start(date.today())
    count = get_weekly_outing_count(db, student.id)
    return WeeklyCountResponse(week_start=week_start, count=count, limit=3)


@router.get("/student/passes", response_model=List[PassResponse])
def get_student_passes(
    status_filter: Optional[str] = Query(None),
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    student = current_user["db_user"]
    query = db.query(Pass).filter(Pass.student_id == student.id)

    if status_filter:
        try:
            s = PassStatusEnum(status_filter.upper())
            query = query.filter(Pass.status == s)
        except ValueError:
            pass

    passes = query.order_by(desc(Pass.created_at)).all()
    return [_pass_to_response(p) for p in passes]


@router.get("/student/notifications", response_model=List[NotificationResponse])
def get_student_notifications(
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    student = current_user["db_user"]
    notifications = db.query(Notification).filter(
        Notification.recipient_id == student.id,
        Notification.recipient_type == RecipientTypeEnum.STUDENT,
    ).order_by(desc(Notification.sent_at)).limit(50).all()
    return notifications


# ──────────────────────────────────────────────
# GUARDIAN ENDPOINTS
# ──────────────────────────────────────────────

@router.get("/student/guardians", response_model=List[GuardianResponse])
def get_student_guardians(
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    student = current_user["db_user"]
    maps = db.query(StudentGuardianMap).filter(
        StudentGuardianMap.student_id == student.id,
    ).all()

    result = []
    for m in maps:
        g = db.query(Guardian).filter(Guardian.id == m.guardian_id).first()
        if g:
            resp = GuardianResponse(
                id=g.id,
                name=g.name,
                phone=g.phone,
                relation=g.relation,
                id_proof_type=g.id_proof_type,
                id_proof_number=g.id_proof_number,
                is_verified=g.is_verified,
                verified_at=g.verified_at,
                is_primary=m.is_primary,
            )
            result.append(resp)
    return result


@router.post("/student/guardians", response_model=GuardianResponse, status_code=201)
def register_guardian(
    request: GuardianCreate,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    student = current_user["db_user"]

    # Check if guardian with this phone already exists
    existing = db.query(Guardian).filter(Guardian.phone == request.phone).first()
    if existing:
        # Check if already linked to this student
        link = db.query(StudentGuardianMap).filter(
            StudentGuardianMap.student_id == student.id,
            StudentGuardianMap.guardian_id == existing.id,
        ).first()
        if link:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This guardian is already registered to your account.",
            )
        # Link existing guardian
        new_map = StudentGuardianMap(
            student_id=student.id,
            guardian_id=existing.id,
            is_primary=False,
        )
        db.add(new_map)
        db.commit()
        return GuardianResponse(
            id=existing.id, name=existing.name, phone=existing.phone,
            relation=existing.relation, is_verified=existing.is_verified,
            verified_at=existing.verified_at, is_primary=False,
        )

    # Create new guardian
    guardian = Guardian(
        name=request.name,
        phone=request.phone,
        relation=request.relation,
        id_proof_type=request.id_proof_type,
        id_proof_number=request.id_proof_number,
        is_verified=False,
    )
    db.add(guardian)
    db.flush()

    # Check if student has any guardians
    existing_maps = db.query(StudentGuardianMap).filter(
        StudentGuardianMap.student_id == student.id,
    ).count()

    new_map = StudentGuardianMap(
        student_id=student.id,
        guardian_id=guardian.id,
        is_primary=(existing_maps == 0),  # First guardian is primary
    )
    db.add(new_map)
    db.commit()
    db.refresh(guardian)

    return GuardianResponse(
        id=guardian.id, name=guardian.name, phone=guardian.phone,
        relation=guardian.relation, is_verified=guardian.is_verified,
        is_primary=new_map.is_primary,
    )


# ──────────────────────────────────────────────
# PASS APPLICATION
# ──────────────────────────────────────────────

@router.post("/passes/apply", response_model=PassResponse, status_code=201)
def apply_pass(
    request: PassApplyRequest,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    student = current_user["db_user"]

    # Validate all business rules
    routing = validate_pass_application(db, student, request)

    # Create the pass
    new_pass = Pass(
        student_id=student.id,
        pass_type=request.pass_type,
        reason=request.reason,
        start_date=request.start_date,
        end_date=request.end_date,
        out_time=request.out_time,
        expected_in_time=request.expected_in_time,
        status=PassStatusEnum.PENDING,
        guardian_id=request.guardian_id,
        week_limit_override=routing["week_limit_override"],
    )
    db.add(new_pass)
    db.flush()

    # Add to weekly outing log
    week_start = get_week_start(request.start_date)
    log_entry = WeeklyOutingLog(
        student_id=student.id,
        pass_id=new_pass.id,
        week_start=week_start,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(new_pass)

    return _pass_to_response(new_pass)


@router.get("/passes/{pass_id}", response_model=PassResponse)
def get_pass(
    pass_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    # Students can only see their own passes
    if current_user["user_type"] == "student" and p.student_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Access denied")

    return _pass_to_response(p)


@router.patch("/passes/{pass_id}/cancel", response_model=PassResponse)
def cancel_pass(
    pass_id: int,
    current_user: dict = Depends(require_student),
    db: Session = Depends(get_db),
):
    student = current_user["db_user"]
    p = db.query(Pass).filter(Pass.id == pass_id, Pass.student_id == student.id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    if p.status not in (PassStatusEnum.PENDING, PassStatusEnum.APPROVED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel a pass with status {p.status.value}",
        )

    p.status = PassStatusEnum.CANCELLED
    db.commit()
    db.refresh(p)
    return _pass_to_response(p)


# ──────────────────────────────────────────────
# PASS APPROVAL / REJECTION (Staff)
# ──────────────────────────────────────────────

@router.get("/passes/pending/list", response_model=List[PassResponse])
def get_pending_passes(
    current_user: dict = Depends(require_caretaker_or_warden),
    db: Session = Depends(get_db),
):
    """Get all pending passes that the current staff can approve.
    For female students with guardians: only show if guardian already verified by security.
    """
    staff = current_user["db_user"]
    role = current_user["role"]

    query = db.query(Pass).filter(Pass.status == PassStatusEnum.PENDING)

    if role == StaffRoleEnum.CARETAKER.value:
        # Caretaker sees GENERAL passes (non-overridden)
        query = query.filter(
            Pass.pass_type == PassTypeEnum.GENERAL,
            Pass.week_limit_override == False,
        )
    elif role == StaffRoleEnum.WARDEN.value:
        # Warden sees EMERGENCY, LEAVE, and limit-overridden GENERAL
        query = query.filter(
            (Pass.pass_type == PassTypeEnum.EMERGENCY) |
            (Pass.pass_type == PassTypeEnum.LEAVE) |
            ((Pass.pass_type == PassTypeEnum.GENERAL) & (Pass.week_limit_override == True))
        )

    passes = query.order_by(Pass.created_at).all()
    
    # Filter: Female students with guardians must be verified by security first
    # Hide from caretaker view until security verifies
    approved_for_caretaker = [
        p for p in passes
        if not (p.student.gender == GenderEnum.FEMALE and p.guardian_id and not p.guardian_verified)
    ]
    
    return [_pass_to_response(p) for p in approved_for_caretaker]


@router.post("/passes/{pass_id}/verify-guardian-security", response_model=PassResponse)
def verify_guardian_security(
    pass_id: int,
    current_user: dict = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Security staff verifies guardian details before caretaker can approve.
    Only for female students with guardians.
    """
    staff = current_user["db_user"]
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    if p.status != PassStatusEnum.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pass must be PENDING to verify guardian. Current status: {p.status.value}",
        )

    # Only required for female students
    student = p.student
    if student.gender != GenderEnum.FEMALE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Guardian verification is only required for female students.",
        )

    if not p.guardian_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This pass has no guardian assigned.",
        )

    # Mark guardian as verified by security
    p.guardian_verified = True
    db.commit()
    db.refresh(p)

    # Create notification for caretaker
    notification = Notification(
        recipient_id=student.id,
        recipient_type=RecipientTypeEnum.STUDENT,
        pass_id=p.id,
        type=NotificationTypeEnum.APPROVED,
        message=f"Guardian verification completed. Waiting for caretaker approval.",
        channel=NotificationChannelEnum.IN_APP,
        status=NotificationStatusEnum.SENT,
    )
    db.add(notification)
    db.commit()

    return _pass_to_response(p)


@router.post("/passes/{pass_id}/approve", response_model=PassResponse)
def approve_pass(
    pass_id: int,
    current_user: dict = Depends(require_caretaker_or_warden),
    db: Session = Depends(get_db),
):
    staff = current_user["db_user"]
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    if p.status != PassStatusEnum.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pass is not pending. Current status: {p.status.value}",
        )

    # RULE: Female students require guardian verification before approval
    student = p.student
    if student.gender == GenderEnum.FEMALE and p.guardian_id:
        if not p.guardian_verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Guardian must be verified before approving pass for female student. Contact security office.",
            )

    # Validate role can approve this pass type
    role = current_user["role"]
    if p.pass_type == PassTypeEnum.GENERAL and not p.week_limit_override:
        if role != StaffRoleEnum.CARETAKER.value and role != StaffRoleEnum.WARDEN.value:
            raise HTTPException(status_code=403, detail="Not authorized to approve this pass type")
    elif p.pass_type in (PassTypeEnum.EMERGENCY, PassTypeEnum.LEAVE):
        if role != StaffRoleEnum.WARDEN.value:
            raise HTTPException(status_code=403, detail="Only warden can approve this pass type")
    elif p.week_limit_override:
        if role != StaffRoleEnum.WARDEN.value:
            raise HTTPException(status_code=403, detail="Weekly limit exceeded — warden approval required")

    p.status = PassStatusEnum.APPROVED
    p.approved_by = staff.id
    p.approved_at = datetime.utcnow()
    db.commit()
    db.refresh(p)

    # Create approval notification
    notification = Notification(
        recipient_id=p.student_id,
        recipient_type=RecipientTypeEnum.STUDENT,
        pass_id=p.id,
        type=NotificationTypeEnum.APPROVED,
        message=f"Your {p.pass_type.value} pass for {p.start_date} has been approved.",
        channel=NotificationChannelEnum.IN_APP,
        status=NotificationStatusEnum.SENT,
    )
    db.add(notification)
    db.commit()

    return _pass_to_response(p)


@router.post("/passes/{pass_id}/reject", response_model=PassResponse)
def reject_pass(
    pass_id: int,
    request: PassRejectRequest,
    current_user: dict = Depends(require_caretaker_or_warden),
    db: Session = Depends(get_db),
):
    staff = current_user["db_user"]
    p = db.query(Pass).filter(Pass.id == pass_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pass not found")

    if p.status != PassStatusEnum.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pass is not pending. Current status: {p.status.value}",
        )

    p.status = PassStatusEnum.REJECTED
    p.rejection_reason = request.rejection_reason
    p.approved_by = staff.id
    p.approved_at = datetime.utcnow()
    db.commit()
    db.refresh(p)

    # Create rejection notification
    notification = Notification(
        recipient_id=p.student_id,
        recipient_type=RecipientTypeEnum.STUDENT,
        pass_id=p.id,
        type=NotificationTypeEnum.REJECTED,
        message=f"Your {p.pass_type.value} pass for {p.start_date} has been rejected. Reason: {request.rejection_reason}",
        channel=NotificationChannelEnum.IN_APP,
        status=NotificationStatusEnum.SENT,
    )
    db.add(notification)
    db.commit()

    return _pass_to_response(p)
