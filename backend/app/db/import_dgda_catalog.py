"""Idempotent bulk DGDA drug catalog importer (CSV / JSON) for BDDrugCatalog.

Usage:
    cd backend
    python -m app.db.import_dgda_catalog --file app/db/seeds/dgda_import_sample.csv
    python -m app.db.import_dgda_catalog --file path/to/dgda_catalog.json --batch-size 500 --dry-run
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.models.drug import BDDrugCatalog
from app.services.drug_normalization_service import DrugNormalizationService

logger = get_logger("app.db.import_dgda_catalog")

_HEADER_ALIASES: Dict[str, str] = {
    # brand_name
    "brand_name": "brand_name",
    "brand": "brand_name",
    "trade_name": "brand_name",
    "medicine_name": "brand_name",
    "name": "brand_name",
    # generic_name
    "generic_name": "generic_name",
    "generic": "generic_name",
    "generic_composition": "generic_name",
    "salt": "generic_name",
    # strength
    "strength": "strength",
    "dose_strength": "strength",
    "potency": "strength",
    # dosage_form
    "dosage_form": "dosage_form",
    "form": "dosage_form",
    "type": "dosage_form",
    "dosage_type": "dosage_form",
    # manufacturer
    "manufacturer": "manufacturer",
    "company": "manufacturer",
    "manufacturer_name": "manufacturer",
    "pharma": "manufacturer",
    # dgda_dar
    "dgda_dar": "dgda_dar",
    "dar": "dgda_dar",
    "dar_no": "dgda_dar",
    "registration_no": "dgda_dar",
    # therapeutic_class
    "therapeutic_class": "therapeutic_class",
    "class": "therapeutic_class",
    "drug_class": "therapeutic_class",
    "category": "therapeutic_class",
    # clinical fields
    "adult_dose_standard": "adult_dose_standard",
    "adult_dose": "adult_dose_standard",
    "standard_dose": "adult_dose_standard",
    "max_daily_dose_mg": "max_daily_dose_mg",
    "max_daily_dose": "max_daily_dose_mg",
    "max_dose_mg": "max_daily_dose_mg",
    "indications": "indications",
    "contraindications": "contraindications",
    "renal_dose_adjustment": "renal_dose_adjustment",
    "renal_adjustment": "renal_dose_adjustment",
    "hepatic_dose_adjustment": "hepatic_dose_adjustment",
    "hepatic_adjustment": "hepatic_dose_adjustment",
    "is_controlled": "is_controlled",
    "controlled": "is_controlled",
    "is_active": "is_active",
    "active": "is_active",
}


@dataclass
class ImportSummary:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    errors: int = 0
    dry_run: bool = False


def _norm_header(key: str) -> str:
    cleaned = key.strip().lower().replace("-", "_").replace(" ", "_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return _HEADER_ALIASES.get(cleaned, cleaned)


def _clean_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _parse_float(val: Any) -> Optional[float]:
    s = _clean_str(val)
    if s is None:
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def _parse_bool(val: Any, default: bool = False) -> bool:
    if isinstance(val, bool):
        return val
    s = _clean_str(val)
    if s is None:
        return default
    return s.lower() in {"1", "true", "yes", "y"}


def _parse_str_list(val: Any) -> List[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    s = _clean_str(val)
    if not s:
        return []
    sep = ";" if ";" in s else ","
    return [part.strip() for part in s.split(sep) if part.strip()]


def _normalize_row(raw_row: Dict[str, Any]) -> Dict[str, Any]:
    mapped: Dict[str, Any] = {}
    for k, v in raw_row.items():
        if k is None:
            continue
        norm_k = _norm_header(str(k))
        if norm_k not in mapped or mapped[norm_k] in (None, ""):
            mapped[norm_k] = v
    return mapped


def _load_records(file_path: Path) -> List[Dict[str, Any]]:
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            return [_normalize_row(row) for row in reader]
    if suffix == ".json":
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            # Support {"drugs": [...]} or {"items": [...]} wrappers
            for key in ("drugs", "items", "records", "data"):
                if isinstance(payload.get(key), list):
                    payload = payload[key]
                    break
        if not isinstance(payload, list):
            raise ValueError("JSON input must be a list of drug objects.")
        return [_normalize_row(row) for row in payload if isinstance(row, dict)]
    raise ValueError(f"Unsupported file format '{suffix}'. Expected .csv or .json.")


def _row_key(brand_name: str, strength: str, dosage_form: str) -> Tuple[str, str, str]:
    return (brand_name.strip().lower(), strength.strip().lower(), dosage_form.strip().lower())


def import_catalog(
    db: Session,
    file_path: Path,
    batch_size: int = 500,
    dry_run: bool = False,
) -> ImportSummary:
    """Import/upsert DGDA catalog records from CSV or JSON into BDDrugCatalog."""
    if not file_path.exists():
        raise FileNotFoundError(f"Catalog file not found: {file_path}")

    records = _load_records(file_path)
    summary = ImportSummary(dry_run=dry_run)

    existing_rows: Iterable[BDDrugCatalog] = db.execute(select(BDDrugCatalog)).scalars().all()
    by_composite: Dict[Tuple[str, str, str], BDDrugCatalog] = {}
    by_dar: Dict[str, BDDrugCatalog] = {}
    for entry in existing_rows:
        by_composite[_row_key(entry.brand_name, entry.strength, entry.dosage_form)] = entry
        if entry.dgda_dar:
            by_dar[entry.dgda_dar.strip().lower()] = entry

    pending_ops = 0
    for idx, row in enumerate(records, start=1):
        try:
            brand_name = _clean_str(row.get("brand_name"))
            generic_name = _clean_str(row.get("generic_name"))
            if not brand_name and not generic_name:
                summary.skipped += 1
                continue
            if not brand_name or not generic_name:
                summary.skipped += 1
                logger.warning("Row %d skipped: missing brand_name or generic_name.", idx)
                continue

            strength = _clean_str(row.get("strength")) or "Standard"
            dosage_form = _clean_str(row.get("dosage_form")) or "Tablet"
            manufacturer = _clean_str(row.get("manufacturer")) or "Unknown"
            dgda_dar = _clean_str(row.get("dgda_dar"))

            key = _row_key(brand_name, strength, dosage_form)
            existing = by_dar.get(dgda_dar.lower()) if dgda_dar else None
            if existing is None:
                existing = by_composite.get(key)

            fields = {
                "brand_name": brand_name[:255],
                "generic_name": generic_name[:255],
                "strength": strength[:100],
                "dosage_form": dosage_form[:100],
                "dgda_dar": dgda_dar[:100] if dgda_dar else None,
                "manufacturer": manufacturer[:255],
                "therapeutic_class": (_clean_str(row.get("therapeutic_class")) or "")[:255] or None,
                "indications": _parse_str_list(row.get("indications")),
                "adult_dose_standard": (_clean_str(row.get("adult_dose_standard")) or "")[:255] or None,
                "max_daily_dose_mg": _parse_float(row.get("max_daily_dose_mg")),
                "contraindications": _parse_str_list(row.get("contraindications")),
                "renal_dose_adjustment": _clean_str(row.get("renal_dose_adjustment")),
                "hepatic_dose_adjustment": _clean_str(row.get("hepatic_dose_adjustment")),
                "is_controlled": _parse_bool(row.get("is_controlled"), default=False),
                "is_active": _parse_bool(row.get("is_active"), default=True),
            }

            if existing is not None:
                if not dry_run:
                    for k, v in fields.items():
                        setattr(existing, k, v)
                summary.updated += 1
            else:
                new_obj = BDDrugCatalog(**fields)
                by_composite[key] = new_obj
                if dgda_dar:
                    by_dar[dgda_dar.lower()] = new_obj
                if not dry_run:
                    db.add(new_obj)
                summary.inserted += 1

            pending_ops += 1
            if not dry_run and pending_ops >= max(1, batch_size):
                db.commit()
                pending_ops = 0
        except Exception as exc:
            summary.errors += 1
            logger.error("Row %d failed during import: %s", idx, exc)

    if not dry_run:
        if pending_ops > 0:
            db.commit()
        DrugNormalizationService.invalidate_cache()
    else:
        db.rollback()

    logger.info(
        "DGDA import complete (dry_run=%s): inserted=%d updated=%d skipped=%d errors=%d",
        dry_run,
        summary.inserted,
        summary.updated,
        summary.skipped,
        summary.errors,
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulk import DGDA drugs into BDDrugCatalog.")
    parser.add_argument("--file", required=True, help="Path to .csv or .json DGDA catalog file.")
    parser.add_argument("--batch-size", type=int, default=500, help="DB commit batch size (default: 500).")
    parser.add_argument("--dry-run", action="store_true", help="Validate and count without writing to DB.")
    args = parser.parse_args()

    with SessionLocal() as db:
        summary = import_catalog(
            db=db,
            file_path=Path(args.file),
            batch_size=args.batch_size,
            dry_run=args.dry_run,
        )
    print(
        f"DGDA Catalog Import (dry_run={summary.dry_run}): "
        f"inserted={summary.inserted}, updated={summary.updated}, "
        f"skipped={summary.skipped}, errors={summary.errors}"
    )


if __name__ == "__main__":
    main()
