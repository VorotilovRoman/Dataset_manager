"""Validate and checksum uploaded images without changing their original bytes.

Bytes are read in bounded chunks into a *temporary* SpooledTemporaryFile.
The caller owns the returned PreparedImage and MUST close it (prefer `with`).
There is no SQL, S3, HTTP or permanent filesystem storage in this module.
"""
from __future__ import annotations

import hashlib
import tempfile
import warnings
from dataclasses import dataclass
from pathlib import PurePath
from typing import BinaryIO

from PIL import Image, UnidentifiedImageError

from app.domain.assets import AssetError, ImageFacts, validate_original_filename

DEFAULT_MAX_BYTES = 128 * 1024 * 1024
DEFAULT_MAX_PIXELS = 80_000_000
DEFAULT_MAX_FRAMES = 32
CHUNK_BYTES = 1024 * 1024
SPOOL_BYTES = 8 * 1024 * 1024

MIME_BY_FORMAT = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "TIFF": "image/tiff",
    "WEBP": "image/webp",
}
EXT_BY_FORMAT = {
    "JPEG": frozenset({".jpg", ".jpeg"}),
    "PNG": frozenset({".png"}),
    "TIFF": frozenset({".tif", ".tiff"}),
    "WEBP": frozenset({".webp"}),
}


@dataclass(slots=True)
class PreparedImage:
    """Validated original stream, rewound to 0; cleanup is caller-owned."""

    facts: ImageFacts
    stream: BinaryIO

    def close(self) -> None:
        self.stream.close()

    def __enter__(self) -> "PreparedImage":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


def _bit_depth(image: Image.Image) -> int:
    """Bits per *channel*, not multiplied by channels."""
    if image.format == "TIFF" and hasattr(image, "tag_v2"):
        bits = image.tag_v2.get(258)  # TIFF BitsPerSample
        if bits:
            values = bits if isinstance(bits, (tuple, list)) else (bits,)
            return max(int(value) for value in values)
    mode = image.mode
    if mode.startswith("I;16"):
        return 16
    if mode in {"I", "F"}:
        return 32
    if mode == "1":
        return 1
    return 8


def _image_facts(stream: BinaryIO, *, filename: str, declared_type: str | None,
                 sha256: str, size: int, max_pixels: int, max_frames: int) -> ImageFacts:
    try:
        stream.seek(0)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(stream) as image:
                fmt = image.format
                if fmt not in MIME_BY_FORMAT:
                    raise AssetError(415, "UNSUPPORTED_IMAGE_FORMAT", "Unsupported image encoding")
                if PurePath(filename).suffix.casefold() not in EXT_BY_FORMAT[fmt]:
                    raise AssetError(415, "FILE_EXTENSION_MISMATCH", "Filename extension does not match image encoding")
                mime_type = MIME_BY_FORMAT[fmt]
                declared = (declared_type or "").split(";", 1)[0].strip().lower()
                if declared and declared != "application/octet-stream" and declared != mime_type:
                    raise AssetError(415, "MIME_MISMATCH", "Declared content type does not match image encoding")
                width, height = image.size
                frames = getattr(image, "n_frames", 1)
                if width <= 0 or height <= 0:
                    raise AssetError(422, "INVALID_IMAGE", "Invalid image dimensions")
                if frames < 1 or frames > max_frames or width * height * frames > max_pixels:
                    raise AssetError(413, "IMAGE_DECODE_LIMIT", "Image dimensions or frame count exceed configured limits")
                channels = len(image.getbands())
                bit_depth = _bit_depth(image)
                mode = image.mode
                # A header-only check is insufficient for a truncated/corrupt image.
                for index in range(frames):
                    image.seek(index)
                    image.load()
        return ImageFacts(
            original_filename=filename, sha256=sha256, byte_size=size,
            mime_type=mime_type, width=width, height=height,
            channels=channels, bit_depth=bit_depth, frame_count=frames,
            source_mode=mode,
        )
    except AssetError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError) as exc:
        raise AssetError(422, "INVALID_IMAGE", "Image cannot be decoded safely") from exc
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise AssetError(413, "IMAGE_DECODE_LIMIT", "Image dimensions exceed configured limits") from exc
    finally:
        stream.seek(0)


def prepare_image(source: BinaryIO, filename: str, *,
                  declared_content_type: str | None = None,
                  max_bytes: int = DEFAULT_MAX_BYTES,
                  max_pixels: int = DEFAULT_MAX_PIXELS,
                  max_frames: int = DEFAULT_MAX_FRAMES,
                  chunk_bytes: int = CHUNK_BYTES) -> PreparedImage:
    """Read an incoming stream once, compute SHA, and validate a real decoder.

    `source` is borrowed and never closed. On failure, the temporary spool is
    always closed. The byte limit is enforced even with a lying Content-Length.
    """
    name = validate_original_filename(filename)
    if min(max_bytes, max_pixels, max_frames, chunk_bytes) < 1:
        raise ValueError("All upload limits must be positive")

    spool = tempfile.SpooledTemporaryFile(max_size=SPOOL_BYTES, mode="w+b")
    try:
        digest = hashlib.sha256()
        size = 0
        while True:
            data = source.read(min(chunk_bytes, max_bytes - size + 1))
            if not data:
                break
            if not isinstance(data, bytes):
                raise TypeError("Source must yield bytes")
            size += len(data)
            if size > max_bytes:
                raise AssetError(413, "IMAGE_TOO_LARGE", "Image exceeds configured upload limit")
            digest.update(data)
            spool.write(data)
        if size == 0:
            raise AssetError(422, "EMPTY_IMAGE", "Empty image is not allowed")
        facts = _image_facts(
            spool, filename=name, declared_type=declared_content_type,
            sha256=digest.hexdigest(), size=size,
            max_pixels=max_pixels, max_frames=max_frames,
        )
        return PreparedImage(facts=facts, stream=spool)
    except BaseException:
        spool.close()
        raise
