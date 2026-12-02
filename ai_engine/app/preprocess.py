"""Document & image cleanup before sending to the Vision LLM (PDF pass-through, rotation, CLAHE, Deskew, Unsharp)."""
from __future__ import annotations

import io
import logging
from typing import Optional
from PIL import Image, ImageFilter, ImageOps

logger = logging.getLogger("ai_engine.preprocess")

MIN_SIDE, MAX_SIDE = 1600, 3000
MAX_INPUT_BYTES = 10 * 1024 * 1024  # 10 MB hard safety ceiling
Image.MAX_IMAGE_PIXELS = 25_000_000  # Protect against decompression bombs


def is_pdf_bytes(data: bytes) -> bool:
    """Check PDF magic header."""
    return data.lstrip()[:5] == b"%PDF-"


def _validate_and_load_rgb(data: bytes) -> tuple[Optional[Image.Image], Optional[str]]:
    """Validate payload limits, pass through PDFs, or load EXIF-transposed RGB Image."""
    if not data:
        raise ValueError("Empty prescription document payload.")
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError(f"Prescription document exceeds maximum allowed size of {MAX_INPUT_BYTES // (1024 * 1024)} MB.")

    if is_pdf_bytes(data):
        return None, "application/pdf"

    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    long_side = max(w, h)
    if long_side < MIN_SIDE:
        s = MIN_SIDE / long_side
        img = img.resize((int(w * s), int(h * s)), Image.LANCZOS)
    elif long_side > MAX_SIDE:
        s = MAX_SIDE / long_side
        img = img.resize((int(w * s), int(h * s)), Image.LANCZOS)
    return img, None


def _encode_jpeg(img: Image.Image) -> tuple[bytes, str]:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue(), "image/jpeg"


def prepare_image(data: bytes) -> tuple[bytes, str]:
    """Standard preprocessing pass (EXIF transpose, resize, autocontrast) for Pass 1."""
    img, pdf_mime = _validate_and_load_rgb(data)
    if pdf_mime:
        return data, pdf_mime
    assert img is not None
    img = ImageOps.autocontrast(img, cutoff=1)
    return _encode_jpeg(img)


def _deskew_pil_or_cv2(img: Image.Image) -> Image.Image:
    """Estimate small prescription tilt (0.5..15 deg) and deskew with white background fill."""
    try:
        import cv2  # type: ignore
        import numpy as np

        arr = np.array(img)
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        inv = cv2.bitwise_not(gray)
        _, thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 50:
            return img
        rect = cv2.minAreaRect(coords)
        angle = rect[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if 0.5 <= abs(angle) <= 15.0:
            h, w = arr.shape[:2]
            center = (w // 2, h // 2)
            mat = cv2.getRotationMatrix2D(center, angle, 1.0)
            rotated = cv2.warpAffine(arr, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            return Image.fromarray(rotated)
        return img
    except ImportError:
        # Pure-numpy / PIL fallback when cv2 is not installed
        try:
            import numpy as np

            gray = np.asarray(img.convert("L"), dtype=np.float32)
            # Sample dark foreground pixels
            thresh = gray < (np.mean(gray) - 0.5 * np.std(gray))
            if np.sum(thresh) < 50:
                return img
            best_angle = 0.0
            best_var = float(np.var(np.sum(thresh, axis=1)))
            for deg in (-6.0, -4.0, -2.0, 2.0, 4.0, 6.0):
                rot = img.convert("L").rotate(deg, resample=Image.BICUBIC, fillcolor=255)
                r_arr = np.asarray(rot, dtype=np.float32) < (np.mean(gray) - 0.5 * np.std(gray))
                var = float(np.var(np.sum(r_arr, axis=1)))
                if var > best_var * 1.03:
                    best_var = var
                    best_angle = deg
            if best_angle != 0.0:
                return img.rotate(best_angle, resample=Image.BICUBIC, fillcolor=(255, 255, 255))
        except Exception as exc:
            logger.debug("Fallback deskew skipped: %s", exc)
        return img


def _apply_clahe(img: Image.Image) -> Image.Image:
    """Apply CLAHE on L-channel to normalize uneven shadows and boost faded ink."""
    try:
        import cv2  # type: ignore
        import numpy as np

        arr = np.array(img)
        lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        cl = clahe.apply(l_ch)
        merged = cv2.merge((cl, a_ch, b_ch))
        rgb = cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)
        return Image.fromarray(rgb)
    except ImportError:
        return ImageOps.autocontrast(img, cutoff=2)


def _apply_unsharp_mask(img: Image.Image) -> Image.Image:
    """Sharpen faint handwritten pen strokes via unsharp masking."""
    try:
        import cv2  # type: ignore
        import numpy as np

        arr = np.array(img)
        blurred = cv2.GaussianBlur(arr, (0, 0), sigmaX=1.5)
        sharpened = cv2.addWeighted(arr, 1.5, blurred, -0.5, 0)
        return Image.fromarray(sharpened)
    except ImportError:
        return img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=150, threshold=3))


def prepare_enhanced_image(data: bytes) -> tuple[bytes, str]:
    """
    Advanced preprocessing pass for blurry, shadowed, or tilted handwritten prescriptions:
    Deskew -> CLAHE contrast normalization -> Unsharp Masking.
    """
    img, pdf_mime = _validate_and_load_rgb(data)
    if pdf_mime:
        return data, pdf_mime
    assert img is not None
    img = _deskew_pil_or_cv2(img)
    img = _apply_clahe(img)
    img = _apply_unsharp_mask(img)
    return _encode_jpeg(img)
