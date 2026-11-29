"""Draw the three synthetic golden images in backend/data/golden/.

Dev-only (needs Pillow, which is not a runtime dependency). Every image is marked
SAMPLE, uses invented names, and shows a fake account number. The printed receipt
and the bank alert are the supermarket's week-8 pair: 250 L at N1,750 (N437,500)
against a N358,750 transfer.

Run from the repo root:  python scripts/make_golden_images.py
"""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "data" / "golden"
FONTS = Path("/usr/share/fonts/truetype/dejavu")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def sample_mark(img: Image.Image) -> None:
    d = ImageDraw.Draw(img)
    f = font("DejaVuSans-Bold.ttf", 34)
    w = d.textlength("SAMPLE", font=f)
    x, y = img.width - w - 30, 20
    d.rectangle([x - 12, y - 6, x + w + 12, y + 46], outline=(200, 30, 30), width=4)
    d.text((x, y), "SAMPLE", font=f, fill=(200, 30, 30))


def printed_receipt() -> Image.Image:
    img = Image.new("RGB", (620, 900), (250, 249, 244))
    d = ImageDraw.Draw(img)
    mono, bold = font("DejaVuSansMono.ttf", 24), font("DejaVuSansMono-Bold.ttf", 28)
    lines = [
        (bold, "SAMPLE FILLING STATION"),
        (mono, "12 Sample Road, Surulere"),
        (mono, "Lagos"),
        (mono, "-" * 36),
        (mono, "Receipt No:  004812"),
        (mono, "Date: 27/10/2026   Time: 10:42"),
        (mono, "Pump: 3        Attendant: 07"),
        (mono, "-" * 36),
        (mono, "Product:  AGO (Diesel)"),
        (mono, "Qty:      250.00 L"),
        (mono, "Price:    NGN 1,750.00 / L"),
        (bold, "AMOUNT:   NGN 437,500.00"),
        (mono, "-" * 36),
        (mono, "Payment:  TRANSFER"),
        (mono, ""),
        (mono, "   Thank you. Come again."),
    ]
    y = 110
    for f, text in lines:
        d.text((40, y), text, font=f, fill=(30, 30, 30))
        y += 44
    sample_mark(img)
    return img


def bank_alert() -> Image.Image:
    img = Image.new("RGB", (640, 900), (245, 247, 250))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 640, 110], fill=(22, 60, 110))
    d.text((32, 34), "SAMPLE BANK", font=font("DejaVuSans-Bold.ttf", 36), fill="white")
    d.rounded_rectangle([28, 150, 612, 780], radius=22, fill="white", outline=(210, 215, 225), width=2)
    title, body, strong = font("DejaVuSans-Bold.ttf", 30), font("DejaVuSans.ttf", 25), font("DejaVuSans-Bold.ttf", 27)
    d.text((56, 180), "Debit Alert", font=title, fill=(170, 30, 30))
    rows = [
        ("Acct:", "0123456789"),
        ("Amt:", "NGN 358,750.00 DR"),
        ("Desc:", "TRF/AGO DIESEL/"),
        ("", "SAMPLE FILLING STN"),
        ("Date:", "27-Oct-2026 10:47"),
        ("Bal:", "NGN 1,204,330.12"),
    ]
    y = 260
    for label, value in rows:
        d.text((56, y), label, font=body, fill=(90, 95, 105))
        d.text((170, y), value, font=strong if label == "Amt:" else body, fill=(20, 20, 30))
        y += 70
    d.text((56, 700), "This is a sample alert for a demo.", font=font("DejaVuSans.ttf", 20), fill=(120, 120, 130))
    sample_mark(img)
    return img


def handwritten_ledger() -> Image.Image:
    rng = random.Random(7)
    img = Image.new("RGB", (900, 700), (252, 250, 238))
    d = ImageDraw.Draw(img)
    for y in range(120, 700, 64):
        d.line([(0, y), (900, y)], fill=(170, 200, 230), width=2)
    d.line([(90, 0), (90, 700)], fill=(230, 150, 150), width=2)
    ink = (25, 40, 120)
    hand = font("DejaVuSansMono-Oblique.ttf", 30)
    lines = [
        "Diesel book - Nov 2026",
        "20/11  diesel  95L  @1750 = 166,250  cash",
        "24/11  diesel 120L  @1760 = 211,200  cash",
        "26/11  diesel  80L  @1750 = 140,000  POS",
    ]
    y = 70
    for i, text in enumerate(lines):
        layer = Image.new("RGBA", (880, 60), (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((0, 6), text, font=hand, fill=ink)
        layer = layer.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC, expand=False)
        img.paste(layer, (110 + rng.randint(-6, 6), y + (0 if i == 0 else 12)), layer)
        y += 64 if i else 76
    # a coffee ring and a smudge over the last line, so one row reads less clearly
    d.ellipse([640, 380, 790, 520], outline=(190, 160, 120), width=6)
    d.rectangle([255, 300, 300, 330], fill=(200, 200, 210))
    sample_mark(img)
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, make in [
        ("receipt_printed.png", printed_receipt),
        ("bank_alert.png", bank_alert),
        ("ledger_handwritten.png", handwritten_ledger),
    ]:
        make().save(OUT / name, optimize=True)
        print(f"wrote {OUT.relative_to(ROOT) / name}")


if __name__ == "__main__":
    main()
