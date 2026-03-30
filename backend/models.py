"""
CampusPass — SQLAlchemy ORM Models
All 8 database models with proper relationships, enums, and constraints.
"""

import enum
from datetime import datetime, date

from sqlalchemy import (
    Column, Integer, String, Boolean, Date, DateTime, Time,
    ForeignKey, Enum, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database import Base


# ──────────────────────────────────────────────
# ENUMS
# ──────────────────────────────────────────────

class GenderEnum(str, enum.Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"


class StaffRoleEnum(str, enum.Enum):
    CARETAKER = "CARETAKER"
    WARDEN = "WARDEN"
    SECURITY = "SECURITY"


class PassTypeEnum(str, enum.Enum):
    GENERAL = "GENERAL"
    EMERGENCY = "EMERGENCY"
    LEAVE = "LEAVE"


class PassStatusEnum(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    OUTSIDE = "OUTSIDE"
    RETURNED = "RETURNED"
    LATE = "LATE"
    NOT_RETURNED = "NOT_RETURNED"
    CANCELLED = "CANCELLED"


class RecipientTypeEnum(str, enum.Enum):
    STUDENT = "STUDENT"
    STAFF = "STAFF"


class NotificationTypeEnum(str, enum.Enum):
    APPROVED = "APPROVED"
    REMINDER = "REMINDER"
    LATE = "LATE"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"
    ESCALATION = "ESCALATION"


class NotificationChannelEnum(str, enum.Enum):
    IN_APP = "IN_APP"
    EMAIL = "EMAIL"


class NotificationStatusEnum(str, enum.Enum):
    SENT = "SENT"
    READ = "READ"
    FAILED = "FAILED"


# ──────────────────────────────────────────────
# 1. STUDENTS
# ──────────────────────────────────────────────

class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(String(10), unique=True, nullable=False, index=True)
    email = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    gender = Column(Enum(GenderEnum), nullable=False)
    year = Column(Integer, nullable=False)
    hostel_block = Column(String(20), nullable=False)
    room_number = Column(String(10), nullable=False)
    phone = Column(String(15), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    passes = relationship("Pass", back_populates="student", lazy="dynamic")
    guardian_maps = relationship("StudentGuardianMap", back_populates="student", lazy="joined")
    weekly_logs = relationship("WeeklyOutingLog", back_populates="student", lazy="dynamic")


# ──────────────────────────────────────────────
# 2. STAFF
# ──────────────────────────────────────────────

class Staff(Base):
    __tablename__ = "staff"

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(String(10), unique=True, nullable=False, index=True)
    email = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    role = Column(Enum(StaffRoleEnum), nullable=False)
    hostel_block = Column(String(20), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


# ──────────────────────────────────────────────
# 3. GUARDIANS
# ──────────────────────────────────────────────

class Guardian(Base):
    __tablename__ = "guardians"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(15), unique=True, nullable=False)
    relation = Column(String(30), nullable=False)
    id_proof_type = Column(String(30), nullable=True)
    id_proof_number = Column(String(50), nullable=True)
    is_verified = Column(Boolean, default=False, nullable=False)
    verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    student_maps = relationship("StudentGuardianMap", back_populates="guardian", lazy="joined")


# ──────────────────────────────────────────────
# 4. STUDENT–GUARDIAN MAP
# ──────────────────────────────────────────────

class StudentGuardianMap(Base):
    __tablename__ = "student_guardian_map"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    guardian_id = Column(Integer, ForeignKey("guardians.id"), nullable=False)
    is_primary = Column(Boolean, default=False, nullable=False)

    __table_args__ = (
        UniqueConstraint("student_id", "guardian_id", name="uq_student_guardian"),
    )

    # Relationships
    student = relationship("Student", back_populates="guardian_maps")
    guardian = relationship("Guardian", back_populates="student_maps")


# ──────────────────────────────────────────────
# 5. PASSES
# ──────────────────────────────────────────────

class Pass(Base):
    __tablename__ = "passes"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    pass_type = Column(Enum(PassTypeEnum), nullable=False)
    reason = Column(Text, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    out_time = Column(DateTime, nullable=False)       # User inputs
    expected_in_time = Column(DateTime, nullable=False)  # User inputs
    exit_time = Column(DateTime, nullable=True)         # Security records
    entry_time = Column(DateTime, nullable=True)        # Security records
    status = Column(
        Enum(PassStatusEnum),
        nullable=False,
        default=PassStatusEnum.PENDING,
    )
    guardian_id = Column(Integer, ForeignKey("guardians.id"), nullable=True)
    guardian_verified = Column(Boolean, default=False, nullable=False)
    approved_by = Column(Integer, ForeignKey("staff.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    week_limit_override = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    student = relationship("Student", back_populates="passes")
    guardian = relationship("Guardian", lazy="joined")
    approver = relationship("Staff", foreign_keys=[approved_by], lazy="joined")
    notifications = relationship("Notification", back_populates="pass_ref", lazy="dynamic")
    otp_verification = relationship("OTPVerification", back_populates="pass_ref", uselist=False)
    weekly_log = relationship("WeeklyOutingLog", back_populates="pass_ref", uselist=False)


# ──────────────────────────────────────────────
# 6. NOTIFICATIONS
# ──────────────────────────────────────────────

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    recipient_id = Column(Integer, nullable=False)
    recipient_type = Column(Enum(RecipientTypeEnum), nullable=False)
    pass_id = Column(Integer, ForeignKey("passes.id"), nullable=True)
    type = Column(Enum(NotificationTypeEnum), nullable=False)
    message = Column(Text, nullable=False)
    channel = Column(
        Enum(NotificationChannelEnum),
        nullable=False,
        default=NotificationChannelEnum.IN_APP,
    )
    sent_at = Column(DateTime, default=datetime.utcnow)
    read_at = Column(DateTime, nullable=True)
    status = Column(
        Enum(NotificationStatusEnum),
        nullable=False,
        default=NotificationStatusEnum.SENT,
    )

    # Relationships
    pass_ref = relationship("Pass", back_populates="notifications")


# ──────────────────────────────────────────────
# 7. OTP VERIFICATIONS
# ──────────────────────────────────────────────

class OTPVerification(Base):
    __tablename__ = "otp_verifications"

    id = Column(Integer, primary_key=True, index=True)
    pass_id = Column(Integer, ForeignKey("passes.id"), nullable=False)
    guardian_id = Column(Integer, ForeignKey("guardians.id"), nullable=False)
    otp_hash = Column(String(255), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    verified_at = Column(DateTime, nullable=True)
    is_used = Column(Boolean, default=False, nullable=False)

    # Relationships
    pass_ref = relationship("Pass", back_populates="otp_verification")
    guardian = relationship("Guardian", lazy="joined")


# ──────────────────────────────────────────────
# 8. WEEKLY OUTING LOG
# ──────────────────────────────────────────────

class WeeklyOutingLog(Base):
    __tablename__ = "weekly_outing_log"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    pass_id = Column(Integer, ForeignKey("passes.id"), nullable=False)
    week_start = Column(Date, nullable=False)  # Monday date

    __table_args__ = (
        UniqueConstraint("student_id", "pass_id", name="uq_student_pass_week"),
    )

    # Relationships
    student = relationship("Student", back_populates="weekly_logs")
    pass_ref = relationship("Pass", back_populates="weekly_log")
