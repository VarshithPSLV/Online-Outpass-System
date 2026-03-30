"""
CampusPass — Auth Utilities
JWT creation/verification, password hashing, and role-based dependencies.
"""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from database import get_db
from models import Student, Staff, StaffRoleEnum

# ──────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────

SECRET_KEY = "campuspass-secret-key-change-in-production-2026"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7

# ──────────────────────────────────────────────
# PASSWORD HASHING
# ──────────────────────────────────────────────

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)

security = HTTPBearer()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


# ──────────────────────────────────────────────
# JWT TOKENS
# ──────────────────────────────────────────────

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str, expected_type: str = "access") -> dict:
    """Decode and validate a JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != expected_type:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token type. Expected {expected_type}.",
            )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ──────────────────────────────────────────────
# CURRENT USER DEPENDENCY
# ──────────────────────────────────────────────

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> dict:
    """
    Extract and validate the current user from JWT.
    Returns a dict with: user_id, college_id, role, user_type, db_user
    """
    payload = decode_token(credentials.credentials)
    user_id: int = int(payload.get("sub"))
    role: str = payload.get("role")
    user_type: str = payload.get("user_type")

    if user_id is None or role is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )

    # Fetch the actual user from DB
    if user_type == "student":
        db_user = db.query(Student).filter(Student.id == user_id).first()
    elif user_type == "staff":
        db_user = db.query(Staff).filter(Staff.id == user_id).first()
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user type")

    if not db_user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    if not db_user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    return {
        "user_id": db_user.id,
        "college_id": db_user.college_id,
        "role": role,
        "user_type": user_type,
        "db_user": db_user,
    }


# ──────────────────────────────────────────────
# ROLE-BASED DEPENDENCIES
# ──────────────────────────────────────────────

def require_student(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["user_type"] != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students only",
        )
    return current_user


def require_caretaker(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["role"] != StaffRoleEnum.CARETAKER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Caretaker access required",
        )
    return current_user


def require_warden(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["role"] != StaffRoleEnum.WARDEN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Warden access required",
        )
    return current_user


def require_security(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["role"] != StaffRoleEnum.SECURITY.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Security access required",
        )
    return current_user


def require_staff(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["user_type"] != "staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff access required",
        )
    return current_user


def require_caretaker_or_warden(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["role"] not in (StaffRoleEnum.CARETAKER.value, StaffRoleEnum.WARDEN.value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Caretaker or Warden access required",
        )
    return current_user
