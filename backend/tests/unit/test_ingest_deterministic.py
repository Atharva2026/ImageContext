import io

import pytest
from PIL import Image

from app.core.config import get_settings
from app.core.errors import AppError
from app.pipeline.deterministic import image_facts, palette
from app.pipeline.imaging import dhash, hamming
from app.pipeline.ingest import ingest


def jpeg_with_gps(orientation: int = 6) -> bytes:
    img = Image.new("RGB", (400, 200), (200, 30, 30))
    exif = Image.Exif()
    exif[0x0112] = orientation  # rotate 90° on display
    exif[0x8825] = {1: "N", 2: (51.0, 30.0, 0.0), 3: "W", 4: (0.0, 7.0, 0.0)}  # GPS IFD
    exif[0x010F] = "PhoneMaker"
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def test_exif_and_gps_are_stripped_and_orientation_applied():
    raw = jpeg_with_gps()
    assert Image.open(io.BytesIO(raw)).getexif()
    out = ingest(raw)
    clean = Image.open(io.BytesIO(out.data))
    assert not clean.getexif() and "exif" not in clean.info
    assert (clean.width, clean.height) == (200, 400)  # orientation 6 applied before stripping
    assert out.original["had_exif"] is True and "gps" not in str(out.original).lower()


def test_type_is_sniffed_not_trusted():
    with pytest.raises(AppError) as e:
        ingest(b"GIF89a" + b"\x00" * 100)
    assert e.value.code in ("UNSUPPORTED_TYPE", "DECODE_FAILED")
    with pytest.raises(AppError) as e:
        ingest(b"<svg xmlns='http://www.w3.org/2000/svg'/>")
    assert e.value.code == "DECODE_FAILED"
    gif = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif, "GIF")
    with pytest.raises(AppError) as e:
        ingest(gif.getvalue())
    assert e.value.code == "UNSUPPORTED_TYPE"


def test_decompression_bomb_is_rejected(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_pixels", 10_000)
    buf = io.BytesIO()
    Image.new("RGB", (200, 200)).save(buf, "PNG")
    with pytest.raises(AppError) as e:
        ingest(buf.getvalue())
    assert e.value.code == "TOO_MANY_PIXELS"


def test_size_limit(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    with pytest.raises(AppError) as e:
        ingest(b"\x89PNG" + b"\x00" * 10)
    assert e.value.code == "IMAGE_TOO_LARGE"


def test_downscale_long_edge_and_transparency():
    buf = io.BytesIO()
    Image.new("RGBA", (4096, 1024), (0, 0, 0, 0)).save(buf, "PNG")
    out = ingest(buf.getvalue())
    assert max(out.width, out.height) == get_settings().model_long_edge
    assert Image.open(io.BytesIO(out.data)).getpixel((5, 5)) == (255, 255, 255)


def test_palette_is_exact_for_flat_colours():
    img = Image.new("RGB", (100, 100), "#2F5BEA")
    img.paste(Image.new("RGB", (100, 25), "#FFFFFF"), (0, 0))
    pal = palette(img)
    assert pal[0] == {"hex": "#2F5BEA", "share": 0.75}
    assert pal[1] == {"hex": "#FFFFFF", "share": 0.25}


def test_image_facts():
    facts = image_facts(Image.new("RGB", (1600, 1000), "#EDEAE3"), {"format": "png", "bytes": 10})
    assert facts["aspect"] == "8:5" and facts["background"] == "#EDEAE3" and facts["exif_stripped"]


def test_perceptual_hash_survives_reencode():
    from tests.conftest import SAMPLES

    img = Image.open(SAMPLES / "network-diagram.png").convert("RGB")
    buf = io.BytesIO()
    img.resize((800, 500)).save(buf, "JPEG", quality=70)
    assert hamming(dhash(img), dhash(Image.open(buf))) <= 6
