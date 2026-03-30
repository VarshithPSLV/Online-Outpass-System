"""
CampusPass — Analytics Router
Weekly and monthly analytics endpoints for warden dashboard.
"""

from datetime import date, timedelta
from typing import List
from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, extract

from database import get_db
from models import Pass, PassTypeEnum, PassStatusEnum
from schemas import WeeklyAnalytics, MonthlyAnalytics, PassTypeDistribution
from auth.utils import require_caretaker_or_warden

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _get_week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


@router.get("/weekly", response_model=List[WeeklyAnalytics])
def get_weekly_analytics(
    weeks: int = Query(default=8, ge=1, le=52),
    current_user: dict = Depends(require_caretaker_or_warden),
    db: Session = Depends(get_db),
):
    """Get weekly analytics for the last N weeks."""
    today = date.today()
    results = []

    for i in range(weeks):
        week_start = _get_week_start(today - timedelta(weeks=i))
        week_end = week_start + timedelta(days=6)

        passes = db.query(Pass).filter(
            Pass.start_date >= week_start,
            Pass.start_date <= week_end,
        ).all()

        total = len(passes)
        general = sum(1 for p in passes if p.pass_type == PassTypeEnum.GENERAL)
        emergency = sum(1 for p in passes if p.pass_type == PassTypeEnum.EMERGENCY)
        leave = sum(1 for p in passes if p.pass_type == PassTypeEnum.LEAVE)
        late = sum(1 for p in passes if p.status in (PassStatusEnum.LATE, PassStatusEnum.NOT_RETURNED))
        not_returned = sum(1 for p in passes if p.status == PassStatusEnum.NOT_RETURNED)

        results.append(WeeklyAnalytics(
            week_start=week_start,
            total_passes=total,
            general_count=general,
            emergency_count=emergency,
            leave_count=leave,
            late_count=late,
            not_returned_count=not_returned,
        ))

    results.reverse()  # Oldest first
    return results


@router.get("/monthly", response_model=List[MonthlyAnalytics])
def get_monthly_analytics(
    months: int = Query(default=6, ge=1, le=24),
    current_user: dict = Depends(require_caretaker_or_warden),
    db: Session = Depends(get_db),
):
    """Get monthly analytics for the last N months."""
    today = date.today()
    results = []

    for i in range(months):
        # Calculate month start/end
        month = today.month - i
        year = today.year
        while month <= 0:
            month += 12
            year -= 1

        month_start = date(year, month, 1)
        if month == 12:
            month_end = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            month_end = date(year, month + 1, 1) - timedelta(days=1)

        passes = db.query(Pass).filter(
            Pass.created_at >= month_start.isoformat(),
            Pass.created_at <= (month_end + timedelta(days=1)).isoformat(),
        ).all()

        total = len(passes)
        approved = sum(1 for p in passes if p.status in (
            PassStatusEnum.APPROVED, PassStatusEnum.OUTSIDE,
            PassStatusEnum.RETURNED, PassStatusEnum.LATE,
            PassStatusEnum.NOT_RETURNED,
        ))
        rejected = sum(1 for p in passes if p.status == PassStatusEnum.REJECTED)
        cancelled = sum(1 for p in passes if p.status == PassStatusEnum.CANCELLED)

        results.append(MonthlyAnalytics(
            month=f"{year}-{month:02d}",
            total_requests=total,
            approved=approved,
            rejected=rejected,
            cancelled=cancelled,
        ))

    results.reverse()
    return results


@router.get("/pass-distribution", response_model=List[PassTypeDistribution])
def get_pass_distribution(
    current_user: dict = Depends(require_caretaker_or_warden),
    db: Session = Depends(get_db),
):
    """Get pass type distribution for pie chart."""
    total = db.query(Pass).count()
    if total == 0:
        return []

    result = []
    for pt in PassTypeEnum:
        count = db.query(Pass).filter(Pass.pass_type == pt).count()
        result.append(PassTypeDistribution(
            pass_type=pt.value,
            count=count,
            percentage=round((count / total) * 100, 1),
        ))

    return result
