"""Generate an independently stored WebP display copy, never edit source bytes."""
from __future__ import annotations

from io import BytesIO
import tempfile
from typing import BinaryIO

from PIL import Image, ImageOps

from app.domain.assets import AssetError, Thumbnail
from app.imaging.inspection import PreparedImage


def _display_image(image: Image.Image) -> Image.Image:
    # Pillow may report a 16-bit grayscale TIFF as I;16 or I. Normalize the
    # preview only; NEVER save the transformed data to the original stream.
    if image.mode.startswith("I;16") or image.mode in {"I", "F"}:
        with image.convert("I") as wide:
            lo, hi = wide.getextrema()
            if lo == hi:
                return Image.new("L", wide.size, 0)
            with wide.point(lambda x: (x - lo) * (255.0 / (hi - lo))) as scaled:
                return scaled.convert("L")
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
            # RGB images have no palette/16-bit normalization to preserve.
            # Shrink *before* EXIF transpose and mode conversion, otherwise
            # a 128 MiB RGB TIFF creates multiple full-resolution RGB copies.
            # Isotropic thumbnail sizing commutes with EXIF rotate/flip;
            # orientation is still applied to the final preview.
            early_rgb = (original.mode == "RGB"
                         and max(original.size) > max_edge)
            if early_rgb:
                original.thumbnail((max_edge, max_edge),
                                   Image.Resampling.LANCZOS)
            oriented = ImageOps.exif_transpose(original)
            display = oriented if early_rgb else _display_image(oriented)
            try:
                if not early_rgb:
                    display.thumbnail((max_edge, max_edge),
                                      Image.Resampling.LANCZOS)
                with BytesIO() as buffer:
                    display.save(buffer, format="WEBP", quality=quality, method=4)
                    return Thumbnail(
                        data=buffer.getvalue(), width=display.width,
                        height=display.height,
                    )
            finally:
                display.close()
                if oriented is not original and display is not oriented:
                    oriented.close()
    finally:
        image.stream.seek(0)



def make_full_display(source: BinaryIO, *, width: int, height: int,
                      max_pixels: int) -> BinaryIO:
    """First frame, original pixel grid, lossless PNG encoding of display copy.

    No EXIF transpose: display coordinates refer to stored original pixels.
    High-bit-depth grayscale is normalized only for display. The result is
    temporary and caller-owned; no permanent derived full-resolution object.
    """
    if width * height > max_pixels:
        raise AssetError(413, "IMAGE_DECODE_LIMIT", "Image dimensions exceed configured limits")
    try:
        out = tempfile.SpooledTemporaryFile(max_size=1024 * 1024, mode="w+b")
    except OSError as exc:
        raise AssetError(507, "TEMP_STORAGE_UNAVAILABLE", "Temporary display storage unavailable") from exc
    try:
        source.seek(0)
        with Image.open(source) as original:
            original.seek(0)
            if original.size != (width, height):
                raise AssetError(503, "ASSET_INTEGRITY_ERROR", "Original dimensions differ from catalog")
            display = _display_image(original)
            try:
                display.save(out, format="PNG")
            finally:
                display.close()
        out.seek(0)
        return out
    except BaseException:
        try:
            out.close()
        except OSError:
            pass
        raise


def verify_thumbnail(preview: Thumbnail) -> None:
    """Validate actual encoding and size without altering the stored preview."""
    try:
        with Image.open(BytesIO(preview.data)) as image:
            if image.format != "WEBP" or image.size != (preview.width, preview.height):
                raise ValueError("Preview format or dimensions differ")
            image.load()
    except (OSError, ValueError, SyntaxError) as exc:
        raise AssetError(503, "PREVIEW_UNAVAILABLE", "Thumbnail is corrupt") from exc
