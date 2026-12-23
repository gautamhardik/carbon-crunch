import io

import numpy as np
import pytest
from PIL import Image

from receipt_reader.layout import Token
from receipt_reader.ocr import Reading


def lines(*texts, height=20, confidence=0.98):
    """Tokens for a receipt given as lines. ``|`` splits a line into separate tokens."""
    tokens = []
    for index, line in enumerate(texts):
        y = 100 + index * 40
        x = 50
        for part in line.split("|"):
            text = part.strip()
            width = max(12 * len(text), 12)
            if text:
                box = ((x, y), (x + width, y), (x + width, y + height), (x, y + height))
                tokens.append(Token(text, box, confidence))
            x += width + 60
    return tokens


def image_bytes(size=(200, 300), fmt="JPEG", color="white", mode="RGB", **kwargs):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, fmt, **kwargs)
    return buffer.getvalue()


class FakeEngine:
    """Returns fixed tokens, or raises, without loading any model."""

    def __init__(self, tokens=(), error=None):
        self.tokens, self.error, self.images = list(tokens), error, []
        self.turns = 0

    def read(self, image: np.ndarray):
        self.images.append(image)
        if self.error:
            raise self.error
        return Reading(self.tokens, self.turns)


@pytest.fixture
def good_receipt():
    return lines(
        "BOOK TALK SDN BHD",
        "81100 JOHOR BAHRU",
        "Date: 25/12/2018 8:13 PM",
        "Item|Qty|Price|Amount",
        "MODELLING CLAY|1|9.00|9.00",
        "NOTEBOOK|2|3.00|6.00",
        "Total:|15.00",
        "Cash|20.00",
        "Change|5.00",
    )
