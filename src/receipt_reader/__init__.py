"""Receipt OCR and key information extraction with an evidence-based review gate."""

import json
from pathlib import Path

__version__ = "2.0.0"

#: The public name. Change it in brand.json only; the app, the page and the docs test read it there.
BRAND: dict[str, str] = json.loads((Path(__file__).parent / "brand.json").read_text(encoding="utf-8"))
