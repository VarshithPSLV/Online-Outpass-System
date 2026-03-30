"""
CampusPass — Notifications Router
Get notifications, mark as read.
"""

from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from models import (
    Notification, RecipientTypeEnum, NotificationStatusEnum,
)
from schemas import NotificationResponse
from auth.utils import get_current_user

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=List[NotificationResponse])
def get_notifications(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get current user's notifications."""
    user_id = current_user["user_id"]
    user_type = current_user["user_type"]

    recipient_type = (
        RecipientTypeEnum.STUDENT
        if user_type == "student"
        else RecipientTypeEnum.STAFF
    )

    notifications = db.query(Notification).filter(
        Notification.recipient_id == user_id,
        Notification.recipient_type == recipient_type,
    ).order_by(desc(Notification.sent_at)).limit(100).all()

    return notifications


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark a notification as read."""
    user_id = current_user["user_id"]
    user_type = current_user["user_type"]

    recipient_type = (
        RecipientTypeEnum.STUDENT
        if user_type == "student"
        else RecipientTypeEnum.STAFF
    )

    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.recipient_id == user_id,
        Notification.recipient_type == recipient_type,
    ).first()

    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")

    notification.read_at = datetime.utcnow()
    notification.status = NotificationStatusEnum.READ
    db.commit()
    db.refresh(notification)

    return notification
