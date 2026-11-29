"""Generate an independently stored WebP display copy, never edit source bytes."""
from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageOps

from app.domain.assets import Thumbnail
from app.imaging.inspection import PreparedImage


def _display_image(image: Image.Image) -> Image.Image:
    # Pillow may report a 16-bit grayscale TIFF as I;16 or I. Normalize the
    # preview only; NEVER save the transformed data to the original stream.
    if image.mode.startswith("I;16") or image.mode in {"I", "F"}:
        wide = image.convert("I")
        lo, hi = wide.getextrema()
        if lo == hi:
            return Image.new("L", wide.size, 0)
        return wide.point(lambda x: (x - lo) * (255.0 / (hi - lo))).convert("L")
    if image.mode == "P" and "transparency" in image.info:
        return image.convert("RGBA")
    if image.mode in {"RGBA", "LA"}:
        return image.convert("RGBA")
    return image.convert("RGB")


def make_thumbnail(image: PreparedImage, *, max_edge: int = 320,
                   quality: int = 80) -> Thumbnail:
    """Return a small WebP copy; keep the validated input bytes unchanged."""
    if not 1 <= max_edge <= 2048 or not 1 <= quality <= 100:
        raise ValueError("Invalid thumbnail configuration")
    image.stream.seek(0)
    try:
        with Image.open(image.stream) as original:
            original.seek(0)
            oriented = ImageOps.exif_transpose(original)
            display = _display_image(oriented)
            try:
                display.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
                with BytesIO() as buffer:
                    display.save(buffer, format="WEBP", quality=quality, method=4)
                    return Thumbnail(
                        data=buffer.getvalue(), width=display.width,
                        height=display.height,
                    )
            finally:
                display.close()
                if oriented is not original:
                    oriented.close()
    finally:
        image.stream.seek(0)
