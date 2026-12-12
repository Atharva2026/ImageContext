"""Make samples/travel-dashboard-v2.png: the travel dashboard after a small redesign, for the compare demo.

Changes: the greeting reads "Good evening, Mira"; "Book flight" becomes a wider "Book now" button;
"Manage trip" is gone; a "Price alert on" note appears in the price card. Needs macOS's Arial fonts.

    uv run python scripts/make_v2_sample.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONTS = Path("/System/Library/Fonts/Supplemental")
PAGE, BLUE, WHITE, INK, MUTED = (237, 234, 227), (47, 91, 234), (255, 255, 255), (28, 28, 30), (110, 110, 115)


def main() -> None:
    im = Image.open(ROOT / "samples" / "travel-dashboard.png").convert("RGB")
    w, h = im.size
    d = ImageDraw.Draw(im)

    def px(box):  # [ymin, xmin, ymax, xmax] on 0-1000 → pixel rectangle
        y0, x0, y1, x1 = box
        return (x0 / 1000 * w, y0 / 1000 * h, x1 / 1000 * w, y1 / 1000 * h)

    bold = lambda size: ImageFont.truetype(str(FONTS / "Arial Bold.ttf"), size)  # noqa: E731
    regular = lambda size: ImageFont.truetype(str(FONTS / "Arial.ttf"), size)  # noqa: E731

    # Greeting
    d.rectangle(px([128, 178, 192, 600]), fill=PAGE)
    d.text(px([135, 181, 185, 442])[:2], "Good evening, Mira", font=bold(40), fill=INK)
    # Manage trip removed, Book flight → wider Book now
    d.rectangle(px([565, 586, 640, 892]), fill=PAGE)
    d.rounded_rectangle(px([570, 588, 635, 800]), radius=12, fill=BLUE)
    x0, y0, x1, y1 = px([570, 588, 635, 800])
    d.text(((x0 + x1) / 2, (y0 + y1) / 2), "Book now", font=bold(22), fill=WHITE, anchor="mm")
    # New note in the price card
    d.text(px([285, 720, 304, 840])[:2], "Price alert on", font=regular(17), fill=MUTED)

    im.save(ROOT / "samples" / "travel-dashboard-v2.png", optimize=True)


if __name__ == "__main__":
    main()
