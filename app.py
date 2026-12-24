"""Entry point for hosts that import an ASGI app, such as Vercel.

As with ``receipt-reader serve``, access has to be decided on purpose: set RECEIPT_READER_API_KEY, or
RECEIPT_READER_ALLOW_ANONYMOUS=1 to let anyone who has the address use it.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from receipt_reader.api import create_app
from receipt_reader.config import Settings

settings = Settings.from_env()
if not settings.api_key and os.environ.get("RECEIPT_READER_ALLOW_ANONYMOUS") != "1":
    raise RuntimeError("set RECEIPT_READER_API_KEY, or RECEIPT_READER_ALLOW_ANONYMOUS=1 for open access")

app = create_app(settings)
