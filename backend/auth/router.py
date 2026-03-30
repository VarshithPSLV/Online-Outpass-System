"""
CampusPass — Auth Router
Login + JWT refresh endpoints.
"""

import re
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from models import Student, Staff
from schemas import LoginRequest, TokenResponse, RefreshRequest
from auth.utils import (
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """
    Authenticate a student or staff member.
    College ID is normalized to uppercase; role is auto-detected.
    """
    college_id = request.college_id.strip().upper()

    # Validate format
    if not re.match(r"^N\d{6}$", college_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid college ID format. Must be N followed by 6 digits.",
        )

    # Try student first
    user = db.query(Student).filter(Student.college_id == college_id).first()
    user_type = "student"
    role = "STUDENT"

    if not user:
        # Try staff
        user = db.query(Staff).filter(Staff.college_id == college_id).first()
        user_type = "staff"
        if user:
            role = user.role.value if hasattr(user.role, 'value') else user.role

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid college ID or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact administration.",
        )

    if not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid college ID or password",
        )

    # Build JWT payload
    token_data = {
        "sub": str(user.id),
        "college_id": user.college_id,
        "role": role,
        "user_type": user_type,
    }

    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        role=role,
        user_id=user.id,
        full_name=user.full_name,
        college_id=user.college_id,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(request: RefreshRequest, db: Session = Depends(get_db)):
    """Refresh an access token using a valid refresh token."""
    payload = decode_token(request.refresh_token, expected_type="refresh")

    user_id = int(payload.get("sub"))
    user_type = payload.get("user_type")
    role = payload.get("role")

    # Verify user still exists and is active
    if user_type == "student":
        user = db.query(Student).filter(Student.id == user_id).first()
    else:
        user = db.query(Staff).filter(Staff.id == user_id).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or deactivated",
        )

    token_data = {
        "sub": str(user.id),
        "college_id": user.college_id,
        "role": role,
        "user_type": user_type,
    }

    new_access = create_access_token(token_data)
    new_refresh = create_refresh_token(token_data)

    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        role=role,
        user_id=user.id,
        full_name=user.full_name,
        college_id=user.college_id,
    )
