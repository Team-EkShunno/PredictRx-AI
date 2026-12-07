"""Dashboard overview and system metrics endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_clinician_access
from app.db.session import get_db
from app.models.analysis import PrescriptionAnalysis
from app.models.prescription import Prescription
from app.models.user import User
from app.repositories.drug_repo import DrugRepository
from app.repositories.interaction_repo import InteractionRepository
from app.repositories.prescription_repo import PrescriptionRepository
from app.schemas.dashboard import DashboardOverviewResponse

router = APIRouter()


@router.get("/overview", response_model=DashboardOverviewResponse, summary="Get Dashboard Overview Metrics")
def get_dashboard_overview(
    db: Session = Depends(get_db),
    _current_user: Optional[User] = Depends(require_clinician_access),
) -> DashboardOverviewResponse:
    """Retrieve high-level clinical metrics and analysis counts for the dashboard header."""
    rx_repo = PrescriptionRepository(db)
    drug_repo = DrugRepository(db)
    interaction_repo = InteractionRepository(db)

    total_rx = rx_repo.count_total()
    critical_count = rx_repo.count_by_risk_level("critical")
    high_count = rx_repo.count_by_risk_level("high")
    moderate_count = rx_repo.count_by_risk_level("moderate")
    low_count = rx_repo.count_by_risk_level("low")
    pending_reviews = rx_repo.count_pending_reviews()
    catalog_count = drug_repo.count()
    rules_count = interaction_repo.count()

    risk_distribution = {
        "LOW": low_count,
        "MODERATE": moderate_count,
        "HIGH": high_count,
        "CRITICAL": critical_count,
    }

    # 7-day rolling activity aggregation from database
    today = datetime.now(timezone.utc).date()
    day_buckets: Dict[str, Dict[str, Any]] = {}
    ordered_dates: List[Any] = []
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        ordered_dates.append(d)
        day_buckets[d.isoformat()] = {
            "date": d.isoformat(),
            "day": d.strftime("%a"),
            "analyzed": 0,
            "alerts": 0,
        }

    cutoff_dt = datetime.combine(ordered_dates[0], datetime.min.time(), tzinfo=timezone.utc)
    recent_rows = db.execute(
        select(Prescription.created_at, PrescriptionAnalysis.risk_level)
        .outerjoin(PrescriptionAnalysis, PrescriptionAnalysis.prescription_id == Prescription.id)
        .where(Prescription.created_at >= cutoff_dt)
    ).all()
    for created_at, risk_level in recent_rows:
        if created_at is None:
            continue
        key = created_at.date().isoformat()
        if key in day_buckets:
            day_buckets[key]["analyzed"] += 1
            if (risk_level or "").upper() in ("CRITICAL", "HIGH"):
                day_buckets[key]["alerts"] += 1

    weekly_activity = [day_buckets[d.isoformat()] for d in ordered_dates]

    recent_prescriptions = rx_repo.list_prescriptions(limit=5)
    recent_list = [
        {
            "prescription_id": rx.prescription_number,
            "patient_name": rx.patient.full_name if rx.patient else "Unknown",
            "risk_score": rx.analysis.overall_risk_score if rx.analysis else 0,
            "risk_level": rx.analysis.risk_level.upper() if rx.analysis else "UNKNOWN",
            "date": rx.created_at.strftime("%Y-%m-%d %H:%M"),
        }
        for rx in recent_prescriptions
    ]

    return DashboardOverviewResponse(
        total_prescriptions_analyzed=total_rx,
        critical_interventions_count=critical_count,
        high_risk_patients_count=high_count,
        pending_clinician_reviews=pending_reviews,
        dgda_drug_catalog_count=catalog_count,
        active_interaction_rules_count=rules_count,
        risk_distribution=risk_distribution,
        weekly_activity=weekly_activity,
        recent_analyses=recent_list,
    )
