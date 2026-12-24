"""Draw the fictional sample receipts bundled with the app.

Run: python scripts/make_samples.py BOLD_MONOSPACE_FONT.ttf

They are ordinary images: the app reads them with the same recognition as any upload.
"""

import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent.parent / "src/receipt_reader/samples"
WIDTH, PAD = 760, 46
INK = (14, 15, 26)

SAMPLES: dict[str, tuple[int, list[str]]] = {
    # name: (rotation, lines). "#" large, "^" centred, "-" rule, "a|b" left and right.
    "kopi-tiga": (
        0,
        [
            "#KOPI TIGA",
            "^KOPI TIGA SUDUT SDN BHD",
            "^12 JALAN PASAR BARU",
            "^80000 JOHOR BAHRU",
            "-",
            "Date: 14/11/2026 08:42 AM",
            "Cashier: 02",
            "-",
            "Item  Qty|Amount",
            "-",
            "KOPI PENG  2|9.00",
            "ROTI BAKAR SET  1|7.50",
            "NASI LEMAK AYAM  1|12.90",
            "TELUR SEPARUH  2|5.00",
            "-",
            "Subtotal|34.40",
            "SST 6%|2.06",
            "Rounding|-0.01",
            "TOTAL RM|36.45",
            "-",
            "Cash|50.00",
            "Change|13.55",
            "-",
            "^THANK YOU, COME AGAIN",
        ],
    ),
    "paper-moon": (
        0,
        [
            "#PAPER MOON",
            "^PAPER MOON DINER LLC",
            "^418 LANTERN ST",
            "^AUSTIN TX 78701",
            "-",
            "11/21/2026  7:18 PM",
            "Server: June",
            "-",
            "SMASH BURGER|13.50",
            "CURLY FRIES|5.25",
            "CHERRY SODA|3.75",
            "-",
            "Subtotal|22.50",
            "Tax|1.86",
            "Total|24.36",
            "Tip|5.00",
            "Grand Total|29.36",
            "-",
            "VISA|29.36",
            "-",
            "^SEE YOU BY MOONLIGHT",
        ],
    ),
    "upside-down": (
        180,
        [
            "#NUTS & BOLTS",
            "^NUTS AND BOLTS HARDWARE LLC",
            "^77 FOUNDRY RD",
            "^PORTLAND OR 97209",
            "-",
            "10/30/2026  2:05 PM",
            "-",
            "CLAW HAMMER 16OZ|18.99",
            "WOOD SCREWS 100CT|6.49",
            "MASKING TAPE|4.25",
            "-",
            "Subtotal|29.73",
            "Tax|0.00",
            "TOTAL|29.73",
            "Cash|40.00",
            "Change|10.27",
            "-",
            "^MEASURE TWICE, CUT ONCE",
        ],
    ),
    "two-currencies": (
        0,
        [
            "#SKYGATE",
            "^SKYGATE TRAVEL MART SDN BHD",
            "^LEVEL 3 DEPARTURE HALL",
            "^64000 SEPANG SELANGOR",
            "-",
            "Date: 02/12/2026 21:10",
            "-",
            "Item  Qty|Amount",
            "-",
            "NECK PILLOW  1|59.00",
            "BATIK SCARF  1|89.00",
            "-",
            "Total RM|148.00",
            "Total USD|35.20",
            "-",
            "VISA USD|35.20",
            "-",
            "^SAFE TRAVELS",
        ],
    ),
    "credit-note": (
        0,
        [
            "#LAMPU",
            "^LAMPU & CO TRADING SDN BHD",
            "^9 JALAN CAHAYA",
            "^41050 KLANG SELANGOR",
            "-",
            "^CREDIT NOTE",
            "-",
            "Date: 28/11/2026 15:26",
            "-",
            "Item  Qty|Amount",
            "-",
            "BRASS DESK LAMP  1|119.00",
            "BULB E27 WARM  2|18.00",
            "-",
            "Subtotal|137.00",
            "SST 6%|8.22",
            "TOTAL RM|145.22",
            "-",
            "^KEEP THIS FOR YOUR RECORDS",
        ],
    ),
    "which-day": (
        0,
        [
            "#CORNER BOOKS",
            "^CORNER BOOKS TRADING",
            "^OPEN LATE ON FRIDAYS",
            "-",
            "Date 03/04/2026 18:31",
            "-",
            "SECOND HAND ATLAS|22.00",
            "POSTCARD PACK|6.50",
            "READING LIGHT|14.00",
            "-",
            "Subtotal|42.50",
            "TOTAL|42.50",
            "-",
            "Cash|45.00",
            "Change|2.50",
            "-",
            "^HAPPY READING",
        ],
    ),
}


def draw(name: str, rotation: int, lines: list[str], bold: str) -> None:
    rng = random.Random(name)
    body, large = ImageFont.truetype(bold, 32), ImageFont.truetype(bold, 74)
    step = {"#": 104, "-": 26}
    height = PAD * 2 + sum(step.get(line[0], 46) for line in lines) + 30
    paper = Image.new("RGB", (WIDTH, height), (250, 250, 247))
    pen = ImageDraw.Draw(paper)
    y = PAD
    for line in lines:
        if line == "-":
            for x in range(PAD, WIDTH - PAD, 18):
                pen.line((x, y + 10, x + 9, y + 10), fill=INK, width=2)
            y += 26
        elif line.startswith("#"):
            text = line[1:]
            font = large
            while pen.textlength(text, font) > WIDTH - 2 * PAD:
                font = ImageFont.truetype(bold, font.size - 2)
            pen.text(((WIDTH - pen.textlength(text, font)) / 2, y), text, INK, font)
            y += 104
        else:
            left, _, right = line.lstrip("^").partition("|")
            x = (WIDTH - pen.textlength(left, body)) / 2 if line.startswith("^") else PAD
            pen.text((x, y), left, INK, body)
            pen.text((WIDTH - PAD - pen.textlength(right, body), y), right, INK, body)
            y += 46
    # Thermal printing: faint vertical bands, paper grain and slightly soft edges.
    bands = Image.new("L", (WIDTH, 1))
    bands.putdata([250 - rng.randrange(0, 9) for _ in range(WIDTH)])
    paper = Image.blend(paper, Image.merge("RGB", [bands.resize(paper.size)] * 3), 0.08)
    grain = Image.effect_noise(paper.size, 9)
    paper = Image.blend(paper, Image.merge("RGB", [grain] * 3), 0.025)
    paper = paper.filter(ImageFilter.GaussianBlur(0.6)).rotate(rotation)
    paper.save(OUT / f"{name}.jpg", quality=88)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for sample, (turn, text) in SAMPLES.items():
        draw(sample, turn, text, sys.argv[1])
