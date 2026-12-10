"""Image preparation and optional OCR support."""

import base64
import io
from pathlib import Path


_ocr_warning_shown = False


def load_image_b64(path: Path, max_side: int = 1280) -> str:
    """Downscale an image when Pillow is installed, then return base64 PNG."""
    try:
        from PIL import Image

        with Image.open(path) as image:
            image.thumbnail((max_side, max_side))
            buffer = io.BytesIO()
            image.convert("RGB").save(buffer, format="PNG")
            image_bytes = buffer.getvalue()
    except Exception:
        image_bytes = path.read_bytes()

    return base64.b64encode(image_bytes).decode("ascii")


def ocr_image(path: Path) -> str:
    """Return OCR text, or an empty string when OCR dependencies are unavailable."""
    global _ocr_warning_shown

    try:
        import pytesseract
        from PIL import Image

        with Image.open(path) as image:
            return pytesseract.image_to_string(image).strip()
    except Exception as error:
        if not _ocr_warning_shown:
            print(
                f"[OCR unavailable: {error.__class__.__name__}. "
                "Install Tesseract + pytesseract + Pillow. "
                "Falling back to the vision model.]\n"
            )
            _ocr_warning_shown = True
        return ""
