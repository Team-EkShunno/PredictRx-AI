"""Week 2 tests: CLAHE/Deskew/Unsharp preprocessing, Multi-View voting, and DGDA Grounding Loop."""

import io
import sys
from pathlib import Path
from typing import List, Optional

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.pipeline import analyze_prescription_image
from app.preprocess import prepare_enhanced_image, prepare_image
from app.schemas import RawMedicine, RawPrescription
from app.validator import get_top_dgda_candidates


def _make_sample_rx_jpeg(rotate_deg: float = 0.0) -> bytes:
    img = Image.new("RGB", (600, 400), color=(240, 238, 230))
    draw = ImageDraw.Draw(img)
    draw.text((40, 60), "Rx: Tab. Rolac 10mg  1+0+1  x 14 days", fill=(30, 30, 30))
    draw.text((40, 120), "Tab. Napa Extend 665mg  1+0+1", fill=(40, 40, 40))
    if rotate_deg:
        img = img.rotate(rotate_deg, expand=False, fillcolor=(240, 238, 230))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def test_prepare_enhanced_image_deskew_clahe_unsharp():
    """Enhanced preprocessing returns valid upscaled JPEG bytes and passes PDFs through."""
    raw_jpg = _make_sample_rx_jpeg(rotate_deg=4.0)
    std_bytes, std_mime = prepare_image(raw_jpg)
    enh_bytes, enh_mime = prepare_enhanced_image(raw_jpg)

    assert std_mime == "image/jpeg"
    assert enh_mime == "image/jpeg"
    assert len(std_bytes) > 1000
    assert len(enh_bytes) > 1000

    enh_img = Image.open(io.BytesIO(enh_bytes))
    assert max(enh_img.size) >= 1600

    pdf_bytes, pdf_mime = prepare_enhanced_image(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n")
    assert pdf_mime == "application/pdf"
    assert pdf_bytes.startswith(b"%PDF-")


def test_multiview_voting_uses_distinct_temperatures_and_views():
    """votes=3 sends Pass 1 (temp=0.0), Pass 2 (temp=0.2, enhanced), Pass 3 (temp=0.3, diverse)."""
    calls: List[dict] = []

    class RecordingExtractor:
        last_provider_used = "gemini"
        last_model_used = "gemini-2.5-flash"

        def extract(
            self,
            image: bytes,
            media_type: str = "image/jpeg",
            temperature: float = 0.0,
            prompt_override: Optional[str] = None,
            prefer_diverse: bool = False,
        ) -> RawPrescription:
            calls.append(
                {
                    "temperature": temperature,
                    "prefer_diverse": prefer_diverse,
                    "prompt_override": prompt_override,
                    "image_len": len(image),
                }
            )
            return RawPrescription(
                is_prescription=True,
                legibility=0.88,
                medicines=[
                    RawMedicine(
                        brand_name="Rolac 10",
                        form="Tab",
                        strength="10 mg",
                        dosage_raw="1+0+1",
                        duration_raw="5 days",
                        confidence=0.92,
                    )
                ],
            )

    raw_jpg = _make_sample_rx_jpeg()
    result = analyze_prescription_image(raw_jpg, extractor=RecordingExtractor(), votes=3)

    assert len(calls) == 3
    temps = sorted(c["temperature"] for c in calls)
    assert temps == [0.0, 0.2, 0.3]
    assert any(c["prefer_diverse"] is True for c in calls)
    assert result["meta"]["multiview_used"] is True
    assert result["meta"]["votes_executed"] == 3
    assert "Multi-View 3-Pass Vote" in result["meta"]["ocr_engine"]


def test_dgda_grounding_candidates_and_two_stage_self_correction():
    """
    When Pass 1 misreads 'Rolac' as 'Polac' with confidence < 0.75,
    Stage-2 DGDA Grounding Loop supplies 'Rolac' in top-5 candidates and self-corrects.
    """
    candidates = get_top_dgda_candidates("Polac", limit=5)
    cand_brands = [b.lower() for b, _g, _s in candidates]
    assert "rolac" in cand_brands

    prompts_seen: List[Optional[str]] = []

    class GroundingTestExtractor:
        last_provider_used = "gemini"
        last_model_used = "gemini-2.5-flash"

        def __init__(self):
            self.pass_num = 0

        def extract(
            self,
            image: bytes,
            media_type: str = "image/jpeg",
            temperature: float = 0.0,
            prompt_override: Optional[str] = None,
            prefer_diverse: bool = False,
        ) -> RawPrescription:
            self.pass_num += 1
            prompts_seen.append(prompt_override)
            if prompt_override and "SECOND-PASS DGDA GROUNDING SELF-CORRECTION" in prompt_override:
                return RawPrescription(
                    is_prescription=True,
                    legibility=0.85,
                    medicines=[
                        RawMedicine(
                            brand_name="Rolac 10",
                            form="Tab",
                            strength="10 mg",
                            dosage_raw="1+0+1",
                            duration_raw="14 days",
                            confidence=0.91,
                        )
                    ],
                )
            return RawPrescription(
                is_prescription=True,
                legibility=0.82,
                medicines=[
                    RawMedicine(
                        brand_name="Polac 10",
                        form="Tab",
                        strength="10 mg",
                        dosage_raw="1+0+1",
                        duration_raw="14 days",
                        confidence=0.60,
                    )
                ],
            )

    raw_jpg = _make_sample_rx_jpeg()
    result = analyze_prescription_image(
        raw_jpg,
        extractor=GroundingTestExtractor(),
        votes=1,
        adaptive=False,
    )

    assert result["meta"]["grounding_loop_triggered"] is True
    assert result["meta"]["grounding_candidates_count"] == 1
    assert any(p and "Rolac" in p for p in prompts_seen)
    meds = result["extracted_prescription"]
    assert len(meds) == 1
    assert meds[0]["brand_name"] == "Rolac 10"
    assert meds[0]["generic_name"] == "Ketorolac Tromethamine"
