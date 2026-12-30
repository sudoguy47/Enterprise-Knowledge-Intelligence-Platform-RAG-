from __future__ import annotations

import io
import threading

import numpy as np
from PIL import Image

from app.observability.logging import get_logger

logger = get_logger("ekip.ocr")


class OCREngine:
    """Local OCR engine preferring RapidOCR (ONNX Runtime, Windows+Linux CPU) with pytesseract fallback."""

    def __init__(self) -> None:
        self._rapid_ocr = None
        self._rapid_init_attempted = False
        self._lock = threading.Lock()

    def _get_rapid_ocr(self):
        if not self._rapid_init_attempted:
            with self._lock:
                if not self._rapid_init_attempted:
                    self._rapid_init_attempted = True
                    try:
                        from rapidocr_onnxruntime import RapidOCR

                        self._rapid_ocr = RapidOCR()
                        logger.info("ocr_engine_initialized", backend="rapidocr_onnxruntime")
                    except Exception as exc:
                        logger.warning("rapidocr_unavailable", error=str(exc))
                        self._rapid_ocr = None
        return self._rapid_ocr

    def status(self) -> dict[str, object]:
        rapid = self._get_rapid_ocr()
        tess_ok = False
        try:
            import pytesseract

            pytesseract.get_tesseract_version()
            tess_ok = True
        except Exception:
            tess_ok = False
        return {
            "rapidocr_available": rapid is not None,
            "tesseract_available": tess_ok,
            "active_backend": (
                "rapidocr_onnxruntime" if rapid is not None else ("pytesseract" if tess_ok else "none")
            ),
        }

    def extract_text_from_image_bytes(self, image_bytes: bytes) -> tuple[str, str]:
        """Return (extracted_text, backend_used)."""
        rapid = self._get_rapid_ocr()
        if rapid is not None:
            try:
                img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                arr = np.array(img)
                result, _elapse = rapid(arr)
                if result:
                    lines = [item[1].strip() for item in result if len(item) >= 2 and item[1].strip()]
                    if lines:
                        return "\n".join(lines), "rapidocr_onnxruntime"
            except Exception as exc:
                logger.warning("rapidocr_failed", error=str(exc))

        try:
            import pytesseract

            img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            txt = pytesseract.image_to_string(img)
            if txt and txt.strip():
                return txt.strip(), "pytesseract"
        except Exception:
            pass

        return "", "none"


ocr_engine = OCREngine()
