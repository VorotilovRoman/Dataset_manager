"""Stage 3-B validation: original bytes, content sniffing and bounded uploads."""
from __future__ import annotations

import hashlib
import io

import pytest
from PIL import Image

from app.domain.assets import AssetError, validate_original_filename
from app.imaging.inspection import prepare_image
from app.imaging.thumbnail import make_thumbnail


def encoded(mode: str, fmt: str, *, size=(8, 6), color=None) -> bytes:
    if color is None:
        color = (100, 120, 150) if mode == "RGB" else 250
    with Image.new(mode, size, color) as image:
        with io.BytesIO() as stream:
            image.save(stream, format=fmt)
            return stream.getvalue()


@pytest.mark.parametrize(("fmt", "ext", "mime"), [
    ("JPEG", ".jpg", "image/jpeg"),
    ("PNG", ".png", "image/png"),
    ("TIFF", ".tif", "image/tiff"),
    ("WEBP", ".webp", "image/webp"),
])
def test_formats_check_sha_and_original_bytes_unchanged(fmt, ext, mime):
    contents = encoded("RGB", fmt)
    source = io.BytesIO(contents)
    with prepare_image(source, "test" + ext, declared_content_type=mime) as prepared:
        facts = prepared.facts
        assert facts.sha256 == hashlib.sha256(contents).hexdigest()
        assert facts.byte_size == len(contents)
        assert facts.mime_type == mime
        assert (facts.width, facts.height, facts.channels, facts.bit_depth) == (8, 6, 3, 8)
        assert prepared.stream.read() == contents
        preview = make_thumbnail(prepared, max_edge=4)
        assert preview.mime_type == "image/webp"
        assert (preview.width, preview.height) == (4, 3)
        assert prepared.stream.read() == contents
        with Image.open(io.BytesIO(preview.data)) as thumb:
            assert thumb.format == "WEBP"
    assert prepared.stream.closed
    assert not source.closed  # borrow input, do not own it


def test_genuine_16_bit_tiff_keeps_depth_and_normalizes_preview():
    image = Image.new("I;16", (4, 1))
    image.putpixel((0, 0), 0)
    image.putpixel((1, 0), 1024)
    image.putpixel((2, 0), 32768)
    image.putpixel((3, 0), 65535)
    out = io.BytesIO()
    image.save(out, format="TIFF")
    contents = out.getvalue()
    with prepare_image(io.BytesIO(contents), "x.TIFF") as prepared:
        assert prepared.facts.bit_depth == 16
        assert prepared.facts.channels == 1
        thumbnail = make_thumbnail(prepared)
        with Image.open(io.BytesIO(thumbnail.data)) as shown:
            # Lossy WebP is allowed for *preview*, full input must remain intact.
            assert shown.getpixel((0, 0)) != shown.getpixel((3, 0))
        assert prepared.stream.read() == contents


def test_constant_16_bit_image_preview_does_not_divide_by_zero():
    content = encoded("I;16", "TIFF", color=4000)
    with prepare_image(io.BytesIO(content), "constant.tif") as prepared:
        thumb = make_thumbnail(prepared)
        assert thumb.data
        assert prepared.stream.read() == content


def test_multiframe_tiff_is_counted_and_validated():
    frames = [Image.new("RGB", (4, 3), color=x) for x in ("red", "blue")]
    out = io.BytesIO()
    frames[0].save(out, format="TIFF", save_all=True, append_images=frames[1:])
    content = out.getvalue()
    with prepare_image(io.BytesIO(content), "frames.tif", max_frames=2) as prepared:
        assert prepared.facts.frame_count == 2
        assert prepared.stream.read() == content
    with pytest.raises(AssetError) as exc:
        prepare_image(io.BytesIO(content), "frames.tif", max_frames=1)
    assert (exc.value.status, exc.value.code) == (413, "IMAGE_DECODE_LIMIT")


@pytest.mark.parametrize(("filename", "declared", "error"), [
    ("test.jpg", "image/png", "FILE_EXTENSION_MISMATCH"),
    ("test.png", "image/jpeg", "MIME_MISMATCH"),
    ("test.txt", None, "FILE_EXTENSION_MISMATCH"),
])
def test_filename_extension_and_mime_are_checked(filename, declared, error):
    with pytest.raises(AssetError) as exc:
        prepare_image(io.BytesIO(encoded("RGB", "PNG")), filename,
                      declared_content_type=declared)
    assert exc.value.status == 415
    assert exc.value.code == error


@pytest.mark.parametrize("bad", ["../x.png", "dir/x.png", r"C:\x.png", "..", "\u202ex.png", "x\x00.png", " "])
def test_filename_is_a_display_name_not_path(bad):
    with pytest.raises(AssetError) as exc:
        validate_original_filename(bad)
    assert exc.value.code == "INVALID_FILENAME"


@pytest.mark.parametrize(("data", "code"), [
    (b"", "EMPTY_IMAGE"),
    (b"this is not a PNG", "INVALID_IMAGE"),
    (b"\x89PNG\r\n\x1a\n", "INVALID_IMAGE"),
])
def test_empty_corrupt_and_truncated_uploads_rejected(data, code):
    source = io.BytesIO(data)
    with pytest.raises(AssetError) as exc:
        prepare_image(source, "x.png")
    assert exc.value.code == code
    assert not source.closed


def test_raw_byte_limit_is_enforced_before_decoding():
    data = encoded("RGB", "PNG")
    with pytest.raises(AssetError) as exc:
        prepare_image(io.BytesIO(data), "x.png", max_bytes=len(data) - 1)
    assert (exc.value.status, exc.value.code) == (413, "IMAGE_TOO_LARGE")
    with prepare_image(io.BytesIO(data), "x.png", max_bytes=len(data)) as prepared:
        assert prepared.facts.byte_size == len(data)


def test_decoded_pixel_limit():
    data = encoded("RGB", "PNG", size=(100, 100))
    with pytest.raises(AssetError) as exc:
        prepare_image(io.BytesIO(data), "x.png", max_pixels=100)
    assert (exc.value.status, exc.value.code) == (413, "IMAGE_DECODE_LIMIT")


class OneChunkAtATime(io.BytesIO):
    def read(self, n=-1):
        assert 1 <= n <= 7, "Caller should read in bounded chunks"
        return super().read(min(n, 7))


def test_streamed_read_supports_partial_chunks():
    data = encoded("RGB", "PNG")
    with prepare_image(OneChunkAtATime(data), "x.png", chunk_bytes=7) as prepared:
        assert prepared.facts.sha256 == hashlib.sha256(data).hexdigest()


def test_thumbnail_configuration_rejected_without_touching_bytes():
    data = encoded("RGBA", "PNG", color=(255, 0, 0, 20))
    with prepare_image(io.BytesIO(data), "x.png") as prepared:
        with pytest.raises(ValueError):
            make_thumbnail(prepared, max_edge=0)
        assert prepared.stream.read() == data



def test_large_rgb_tiff_resizes_before_exif_copy_and_preserves_source(monkeypatch):
    """Avoid costly full-resolution RGB conversion/transpose copies."""
    from app.imaging import thumbnail as thumbnail_module

    source = encoded("RGB", "TIFF", size=(2048, 682))
    transpose = thumbnail_module.ImageOps.exif_transpose
    seen_sizes = []

    def checked_transpose(image, *args, **kwargs):
        seen_sizes.append(image.size)
        return transpose(image, *args, **kwargs)

    def unexpected_conversion(_image):
        raise AssertionError("Large RGB should not make a second full-size RGB copy")

    # Patch only thumbnail.py's ImageOps binding. Patching the shared
    # PIL.ImageOps.exif_transpose function also intercepts Pillow-internal
    # calls made before make_thumbnail's own EXIF operation.
    from types import SimpleNamespace
    monkeypatch.setattr(thumbnail_module, "ImageOps",
                        SimpleNamespace(exif_transpose=checked_transpose))
    monkeypatch.setattr(thumbnail_module, "_display_image", unexpected_conversion)
    with prepare_image(io.BytesIO(source), "large.tif") as prepared:
        preview = make_thumbnail(prepared, max_edge=128)
        assert preview.width == 128
        assert preview.height < 128
        assert seen_sizes and max(seen_sizes[0]) <= 128
        assert prepared.stream.read() == source
        with Image.open(io.BytesIO(preview.data)) as shown:
            assert shown.format == "WEBP"


def test_large_exif_rotated_rgb_preview_is_oriented_and_close_to_legacy():
    """JPEG orientation=6 must stay correct; original bytes must not change."""
    from PIL import ImageChops, ImageStat, ImageDraw, ImageOps

    with Image.new("RGB", (900, 450)) as image:
        draw = ImageDraw.Draw(image)
        for x in range(900):
            draw.line((x, 0, x, 449),
                      fill=(x % 256, (x * 7) % 256, (x * 13) % 256))
        exif = Image.Exif()
        exif[274] = 6  # Rotate 90 degrees clockwise
        with io.BytesIO() as output:
            image.save(output, format="JPEG", exif=exif)
            original = output.getvalue()

    # Reference behaviour before the fast path.
    with Image.open(io.BytesIO(original)) as reference:
        oriented = ImageOps.exif_transpose(reference)
        converted = oriented.convert("RGB")
        converted.thumbnail((120, 120), Image.Resampling.LANCZOS)
        with io.BytesIO() as output:
            converted.save(output, format="WEBP", quality=80, method=4)
            reference_bytes = output.getvalue()

    with prepare_image(io.BytesIO(original), "portrait.jpg") as prepared:
        preview = make_thumbnail(prepared, max_edge=120)
        assert (preview.width, preview.height) == (60, 120)
        assert prepared.stream.read() == original

    with Image.open(io.BytesIO(reference_bytes)) as expected:
        with Image.open(io.BytesIO(preview.data)) as actual:
            assert actual.size == expected.size
            diff = ImageChops.difference(expected.convert("RGB"),
                                         actual.convert("RGB"))
            assert max(ImageStat.Stat(diff).mean) < 5.0


def test_small_rgb_still_uses_existing_conversion_pipeline(monkeypatch):
    """Do not change the old rendering semantics for already-small inputs."""
    from app.imaging import thumbnail as thumbnail_module

    calls = []
    original_display = thumbnail_module._display_image

    def tracked(image):
        calls.append(image.mode)
        return original_display(image)

    monkeypatch.setattr(thumbnail_module, "_display_image", tracked)
    data = encoded("RGB", "PNG", size=(8, 6))
    with prepare_image(io.BytesIO(data), "small.png") as prepared:
        preview = make_thumbnail(prepared, max_edge=16)
        assert (preview.width, preview.height) == (8, 6)
    assert calls == ["RGB"]
