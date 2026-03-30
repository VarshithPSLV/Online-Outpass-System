"""
CampusPass — Main Application
FastAPI app with all routers, CORS, seed data, and APScheduler.
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.background import BackgroundScheduler

from database import engine, SessionLocal, Base
from models import (
    Student, Staff, Guardian, StudentGuardianMap,
    GenderEnum, StaffRoleEnum,
)
from auth.utils import hash_password
from notifications.scheduler import check_pass_notifications

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("campuspass")

# APScheduler instance
scheduler = BackgroundScheduler()


def seed_data():
    """Create test accounts on first run."""
    db = SessionLocal()
    try:
        # Check if data already exists
        if db.query(Student).count() > 0:
            logger.info("[Seed] Data already exists, skipping seed.")
            return

        logger.info("[Seed] Creating seed data...")

        # ─── Students ───
        student1 = Student(
            college_id="N230001",
            email="n230001@rguktn.ac.in",
            password_hash=hash_password("Test@123"),
            full_name="Ravi Kumar",
            gender=GenderEnum.MALE,
            year=2,
            hostel_block="BH-1",
            room_number="201",
            phone="9876543210",
            is_active=True,
        )
        student2 = Student(
            college_id="N230002",
            email="n230002@rguktn.ac.in",
            password_hash=hash_password("Test@123"),
            full_name="Priya Sharma",
            gender=GenderEnum.FEMALE,
            year=2,
            hostel_block="GH-1",
            room_number="105",
            phone="9876543211",
            is_active=True,
        )
        db.add_all([student1, student2])
        db.flush()

        # ─── Staff ───
        caretaker = Staff(
            college_id="N210001",
            email="n210001@rguktn.ac.in",
            password_hash=hash_password("Staff@123"),
            full_name="Mr. Suresh (Caretaker)",
            role=StaffRoleEnum.CARETAKER,
            hostel_block="BH-1",
            is_active=True,
        )
        warden = Staff(
            college_id="N210002",
            email="n210002@rguktn.ac.in",
            password_hash=hash_password("Staff@123"),
            full_name="Dr. Ramesh (Warden)",
            role=StaffRoleEnum.WARDEN,
            hostel_block="BH-1",
            is_active=True,
        )
        security = Staff(
            college_id="N210003",
            email="n210003@rguktn.ac.in",
            password_hash=hash_password("Staff@123"),
            full_name="Mr. Venkat (Security)",
            role=StaffRoleEnum.SECURITY,
            is_active=True,
        )
        db.add_all([caretaker, warden, security])
        db.flush()

        # ─── Guardian (for N230002 - female student) ───
        guardian = Guardian(
            name="Ramaiah K",
            phone="9000000001",
            relation="Father",
            id_proof_type="Aadhar",
            id_proof_number="XXXX-XXXX-1234",
            is_verified=True,
            verified_at=datetime.utcnow(),
        )
        db.add(guardian)
        db.flush()

        # Link guardian to student2
        guardian_map = StudentGuardianMap(
            student_id=student2.id,
            guardian_id=guardian.id,
            is_primary=True,
        )
        db.add(guardian_map)

        db.commit()
        logger.info("[Seed] ✅ Seed data created successfully!")
        logger.info("[Seed] Students: N230001 (MALE), N230002 (FEMALE)")
        logger.info("[Seed] Staff: N210001 (CARETAKER), N210002 (WARDEN), N210003 (SECURITY)")
        logger.info("[Seed] Guardian: Ramaiah K (linked to N230002)")

    except Exception as e:
        logger.error(f"[Seed] Error creating seed data: {str(e)}")
        db.rollback()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    # Startup
    logger.info("🚀 CampusPass starting up...")

    # Create tables
    Base.metadata.create_all(bind=engine)
    logger.info("[DB] Tables created/verified.")

    # Seed data
    seed_data()

    # Start APScheduler
    scheduler.add_job(
        check_pass_notifications,
        "interval",
        minutes=15,
        id="pass_notification_check",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("[Scheduler] APScheduler started (15-minute interval).")

    yield

    # Shutdown
    scheduler.shutdown()
    logger.info("🛑 CampusPass shutting down.")


# ──────────────────────────────────────────────
# APP INITIALIZATION
# ──────────────────────────────────────────────

app = FastAPI(
    title="CampusPass API",
    description="Smart Campus Pass & Guardian Verification System for RGUKTN",
    version="1.0.0",
    lifespan=lifespan,
)

# ──────────────────────────────────────────────
# CORS
# ──────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to frontend origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ──────────────────────────────────────────────
# ROUTERS
# ──────────────────────────────────────────────

from auth.router import router as auth_router
from passes.router import router as passes_router
from gate.router import router as gate_router
from notifications.router import router as notifications_router
from analytics.router import router as analytics_router

app.include_router(auth_router)
app.include_router(passes_router)
app.include_router(gate_router)
app.include_router(notifications_router)
app.include_router(analytics_router)


@app.get("/", tags=["Root"])
def root():
    return {
        "name": "CampusPass API",
        "version": "1.0.0",
        "description": "Smart Campus Pass & Guardian Verification System",
        "docs": "/docs",
    }


@app.get("/health", tags=["Root"])
def health():
    return {"status": "healthy"}
