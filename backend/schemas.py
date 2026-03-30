"""
CampusPass — Pydantic v2 Schemas
Request/Response models with validators for all endpoints.
"""

import re
from datetime import date, datetime, time
from typing import Optional, List
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


# ──────────────────────────────────────────────
# ENUMS (mirrored for schema layer)
# ──────────────────────────────────────────────

class GenderEnum(str, Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"


class StaffRoleEnum(str, Enum):
    CARETAKER = "CARETAKER"
    WARDEN = "WARDEN"
    SECURITY = "SECURITY"


class PassTypeEnum(str, Enum):
    GENERAL = "GENERAL"
    EMERGENCY = "EMERGENCY"
    LEAVE = "LEAVE"


class PassStatusEnum(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    OUTSIDE = "OUTSIDE"
    RETURNED = "RETURNED"
    LATE = "LATE"
    NOT_RETURNED = "NOT_RETURNED"
    CANCELLED = "CANCELLED"


class RecipientTypeEnum(str, Enum):
    STUDENT = "STUDENT"
    STAFF = "STAFF"


class NotificationTypeEnum(str, Enum):
    APPROVED = "APPROVED"
    REMINDER = "REMINDER"
    LATE = "LATE"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"
    ESCALATION = "ESCALATION"


# ──────────────────────────────────────────────
# AUTH SCHEMAS
# ──────────────────────────────────────────────

class LoginRequest(BaseModel):
    college_id: str = Field(..., min_length=7, max_length=7)
    password: str = Field(..., min_length=1)

    @field_validator("college_id")
    @classmethod
    def normalize_college_id(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.match(r"^N\d{6}$", v):
            raise ValueError("College ID must match format N followed by 6 digits (e.g., N230001)")
        return v


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: str
    user_id: int
    full_name: str
    college_id: str


class RefreshRequest(BaseModel):
    refresh_token: str


# ──────────────────────────────────────────────
# STUDENT SCHEMAS
# ──────────────────────────────────────────────

class StudentProfile(BaseModel):
    id: int
    college_id: str
    email: str
    full_name: str
    gender: GenderEnum
    year: int
    hostel_block: str
    room_number: str
    phone: str
    is_active: bool

    model_config = {"from_attributes": True}


class WeeklyCountResponse(BaseModel):
    week_start: date
    count: int
    limit: int = 3


# ──────────────────────────────────────────────
# GUARDIAN SCHEMAS
# ──────────────────────────────────────────────

class GuardianCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(..., min_length=10, max_length=15)
    relation: str = Field(..., min_length=2, max_length=30)
    id_proof_type: Optional[str] = None
    id_proof_number: Optional[str] = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        v = v.strip()
        if not re.match(r"^\d{10,15}$", v):
            raise ValueError("Phone must be 10-15 digits")
        return v


class GuardianResponse(BaseModel):
    id: int
    name: str
    phone: str
    relation: str
    id_proof_type: Optional[str] = None
    id_proof_number: Optional[str] = None
    is_verified: bool
    verified_at: Optional[datetime] = None
    is_primary: Optional[bool] = None

    model_config = {"from_attributes": True}


# ──────────────────────────────────────────────
# PASS SCHEMAS
# ──────────────────────────────────────────────

class PassApplyRequest(BaseModel):
    pass_type: PassTypeEnum
    reason: str = Field(..., min_length=5, max_length=500)
    start_date: date
    end_date: date
    out_time: datetime
    expected_in_time: datetime
    guardian_id: Optional[int] = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date")
        if self.expected_in_time <= self.out_time:
            raise ValueError("expected_in_time must be after out_time")
        return self


class PassResponse(BaseModel):
    id: int
    student_id: int
    student_name: Optional[str] = None
    student_college_id: Optional[str] = None
    student_gender: Optional[str] = None
    student_hostel: Optional[str] = None
    student_room: Optional[str] = None
    pass_type: PassTypeEnum
    reason: str
    start_date: date
    end_date: date
    out_time: datetime
    expected_in_time: datetime
    exit_time: Optional[datetime] = None
    entry_time: Optional[datetime] = None
    status: PassStatusEnum
    guardian_id: Optional[int] = None
    guardian_name: Optional[str] = None
    guardian_verified: bool = False
    approved_by: Optional[int] = None
    approver_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    week_limit_override: bool = False
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PassRejectRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=3, max_length=500)


class PassCancelRequest(BaseModel):
    reason: Optional[str] = None


# ──────────────────────────────────────────────
# GATE SCHEMAS
# ──────────────────────────────────────────────

class GateDashboardItem(BaseModel):
    pass_id: int
    student_name: str
    student_college_id: str
    student_gender: str
    hostel_block: str
    room_number: str
    pass_type: str
    out_time: datetime
    expected_in_time: datetime
    status: str
    guardian_id: Optional[int] = None
    guardian_name: Optional[str] = None
    guardian_verified: bool = False
    exit_time: Optional[datetime] = None
    entry_time: Optional[datetime] = None
    created_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    approver_name: Optional[str] = None
    start_date: Optional[date] = None

    model_config = {"from_attributes": True}


class GuardianVerifyRequest(BaseModel):
    verified: bool = True


# ──────────────────────────────────────────────
# NOTIFICATION SCHEMAS
# ──────────────────────────────────────────────

class NotificationResponse(BaseModel):
    id: int
    pass_id: Optional[int] = None
    type: NotificationTypeEnum
    message: str
    channel: str
    sent_at: Optional[datetime] = None
    read_at: Optional[datetime] = None
    status: str

    model_config = {"from_attributes": True}


# ──────────────────────────────────────────────
# ANALYTICS SCHEMAS
# ──────────────────────────────────────────────

class WeeklyAnalytics(BaseModel):
    week_start: date
    total_passes: int
    general_count: int
    emergency_count: int
    leave_count: int
    late_count: int
    not_returned_count: int


class MonthlyAnalytics(BaseModel):
    month: str  # "2026-03"
    total_requests: int
    approved: int
    rejected: int
    cancelled: int


class PassTypeDistribution(BaseModel):
    pass_type: str
    count: int
    percentage: float
