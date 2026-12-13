"""Integration tests that talk to the REAL Termux clipboard.

These are different from tests/test_clipboard.py: nothing is mocked, so they are
the only tests that can confirm the Termux behaviour TermuxClip assumes.

They are skipped unless you opt in, because they OVERWRITE YOUR CLIPBOARD:

    TERMUXCLIP_INTEGRATION=1 python -m unittest tests.test_integration_termux -v

Run them inside Termux, with the termux-api package and the Termux:API Android
app installed. A failure message shows both values with repr(), which makes
differences such as an extra trailing newline visible.
"""

import os
import unittest

import termuxclip

ROUNDTRIP_SAMPLES = {
    "plain": "Hello",
    "multiline": "line one\nline two\n\nline four",
    "crlf": "a\r\nb",
    "unicode": "caf\u00e9 \u65e5\u672c\u8a9e \u0645\u0631\u062d\u0628\u0627",
    "emoji": "party \U0001F389 family \U0001F468\u200D\U0001F469\u200D\U0001F467",
    "quotes": "it's \"quoted\" and `back`",
    "shell_special": "$(echo hi); rm -rf / | cat > x & echo $HOME \\ * ? ~",
    "leading_dash": "--help",
    "leading_trailing_spaces": "   padded \t ",
    "trailing_newline": "ends with newline\n",
    "leading_newline": "\nstarts with newline",
    "only_newlines": "\n\n",
    "long_text": "0123456789abcdef" * 1000,  # 16,000 characters
}


@unittest.skipUnless(
    os.environ.get("TERMUXCLIP_INTEGRATION") == "1",
    "Real clipboard tests are opt-in: set TERMUXCLIP_INTEGRATION=1 (overwrites the clipboard).",
)
class RealTermuxClipboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not termuxclip.is_available():
            raise unittest.SkipTest(
                "termux-clipboard-get/set not found. Run inside Termux with 'pkg install termux-api'."
            )

    def test_roundtrip_preserves_text_exactly(self):
        for label, text in ROUNDTRIP_SAMPLES.items():
            with self.subTest(label):
                termuxclip.copy(text)
                self.assertEqual(termuxclip.paste(), text)

    def test_empty_string_roundtrip(self):
        # Unverified: Android/Termux may treat an empty clip differently.
        termuxclip.copy("something first")
        termuxclip.copy("")
        self.assertEqual(termuxclip.paste(), "")

    def test_non_string_values_are_rejected_and_clipboard_is_unchanged(self):
        termuxclip.copy("before")
        with self.assertRaises(TypeError):
            termuxclip.copy(12345)
        self.assertEqual(termuxclip.paste(), "before")

    def test_later_copy_replaces_earlier_copy(self):
        termuxclip.copy("first")
        termuxclip.copy("second")
        self.assertEqual(termuxclip.paste(), "second")


if __name__ == "__main__":
    unittest.main()
