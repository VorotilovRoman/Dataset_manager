from hashlib import sha256
from io import BytesIO

import pytest
from PIL import Image

from app.domain.jobs import JobError
from app.jobs.yolo_export import conversion_pixels, export_source


def test_full_range_rounding_preserves_coordinates():
    image = Image.new("I;16", (4, 1))
    for x, value in enumerate((0, 1234, 32768, 65535)):
        image.putpixel((x, 0), value)
    with conversion_pixels(image) as result:
        assert result.size == image.size
        assert result.tobytes() == bytes([0, 5, 128, 255])
    assert image.getpixel((1, 0)) == 1234


@pytest.mark.parametrize("policy", ["png", "jpeg"])
def test_converted_copy_checks_digest_and_flattens_transparency(policy):
    source = BytesIO()
    Image.new("RGBA", (16, 12), (30, 10, 40, 0)).save(source, "PNG")
    raw = source.getvalue()
    facts = {"byte_size": len(raw), "sha256": sha256(raw).hexdigest()}
    def encode():
        source.seek(0)
        with export_source(source, facts, policy, lambda: None) as (encoded, _):
            return encoded.read()
    result = encode()
    assert result == encode() and source.getvalue() == raw
    with Image.open(BytesIO(result)) as image:
        assert image.size == (16, 12) and image.getpixel((0, 0)) == (255, 255, 255)
    facts["sha256"] = "0" * 64
    with pytest.raises(JobError, match="Original differs"):
        encode()
