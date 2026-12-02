"""Health check and diagnostic endpoint."""

from typing import Any, Dict
from fastapi import APIRouter, Response, status
from app.core.config import settings
from app.core.constants import MEDICAL_SAFETY_DISCLAIMER

router = APIRouter()


@router.get("/health", summary="System Health & Connectivity Check")
def get_health() -> Dict[str, Any]:
    """
    Returns API status, database connectivity status, and application version.
    Does not expose sensitive credentials or connection strings.
    """
    db_status = "unconfigured"
    db_details = None
    try:
        from app.db.session import check_database_connection
        db_details = check_database_connection()
        db_status = "connected" if db_details.get("status") == "healthy" else "disconnected"
    except Exception:
        db_status = "disconnected"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "api_status": "online",
        "database_status": db_status,
        "database_info": db_details,
        "version": settings.PROJECT_VERSION,
        "environment": settings.ENVIRONMENT,
        "clinical_safety": "active",
        "disclaimer": MEDICAL_SAFETY_DISCLAIMER,
    }


@router.get("/ready", summary="Production Readiness Probe")
def get_readiness(response: Response) -> Dict[str, Any]:
    """Readiness probe verifying DB, DGDA catalog, Redis, Clinical RAG, Multi-Output ML, PDF & OpenCV."""
    checks: Dict[str, Any] = {
        "database": False,
        "dgda_catalog_count": 0,
        "ml_model_loaded": False,
        "ml_models_loaded": [],
        "clinical_rag_loaded": False,
        "redis": "in_memory_fallback",
        "pdf_engine_ready": False,
        "opencv_available": False,
    }
    try:
        from sqlalchemy import func, select
        from app.db.session import SessionLocal, check_database_connection
        from app.models.drug import BDDrugCatalog
        from app.ml.risk_predictor import ClinicalRiskPredictor
        from app.services.clinical_rag_service import clinical_rag_service
        from app.cache.smart_cache import smart_cache

        db_ok = check_database_connection().get("status") == "healthy"
        checks["database"] = db_ok
        if db_ok:
            with SessionLocal() as db:
                checks["dgda_catalog_count"] = int(db.scalar(select(func.count(BDDrugCatalog.id))) or 0)

        predictor = ClinicalRiskPredictor()
        loaded_heads = sorted(list((predictor.models or {}).keys()))
        checks["ml_models_loaded"] = loaded_heads
        checks["ml_model_loaded"] = predictor.model is not None or len(loaded_heads) > 0
        checks["clinical_rag_loaded"] = len(clinical_rag_service.corpus) > 0

        if settings.REDIS_URL:
            try:
                if smart_cache._redis is not None and smart_cache._redis.ping():
                    checks["redis"] = "connected"
                else:
                    checks["redis"] = "disconnected"
            except Exception:
                checks["redis"] = "disconnected"

        try:
            import weasyprint  # noqa: F401
            checks["pdf_engine_ready"] = True
        except Exception:
            checks["pdf_engine_ready"] = False

        try:
            import cv2  # noqa: F401
            checks["opencv_available"] = True
        except Exception:
            checks["opencv_available"] = False
    except Exception:
        pass

    ready = bool(checks["database"] and checks["dgda_catalog_count"] > 0 and checks["ml_model_loaded"])
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"ready": ready, "checks": checks, "version": settings.PROJECT_VERSION}
