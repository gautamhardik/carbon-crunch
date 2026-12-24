"""Exceptions raised by the package. Each maps to a distinct, reportable outcome."""


class ReceiptReaderError(Exception):
    """Base class for all expected failures."""


class InvalidImageError(ReceiptReaderError):
    """The input is not a readable image in a supported format."""


class ImageTooLargeError(InvalidImageError):
    """The input exceeds the configured byte or pixel limit."""


class OcrError(ReceiptReaderError):
    """The OCR engine failed. This is not the same as finding no text."""
