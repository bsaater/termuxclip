"""TermuxClip - Android clipboard access for Termux.

Usage::

    import termuxclip

    termuxclip.copy("Hello")
    text = termuxclip.paste()

Importing this package has no side effects: it does not look for, or run, any
Termux executable. Checks happen when a clipboard function is called.
"""

from .clipboard import (
    ClipboardCommandNotFoundError,
    ClipboardOperationError,
    TermuxClipError,
    copy,
    is_available,
    paste,
)

__all__ = [
    "copy",
    "paste",
    "is_available",
    "TermuxClipError",
    "ClipboardCommandNotFoundError",
    "ClipboardOperationError",
]
