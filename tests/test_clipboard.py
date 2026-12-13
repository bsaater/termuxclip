"""Mocked unit tests for TermuxClip.

These tests never run a real Termux command, so they can run on any machine.
They prove the library's own logic (argument handling, error translation,
laziness). They do NOT prove that Termux behaves the way the library assumes;
that is the job of tests/test_integration_termux.py.
"""

import importlib
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import termuxclip
from termuxclip import clipboard

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SET_PATH = "/fake/bin/termux-clipboard-set"
GET_PATH = "/fake/bin/termux-clipboard-get"

# Text samples covering the reliability requirements.
SAMPLES = {
    "plain": "Hello",
    "multiline": "line one\nline two\n\nline four",
    "crlf": "a\r\nb\r\n",
    "unicode": "caf\u00e9 \u00fcber \u65e5\u672c\u8a9e \u0645\u0631\u062d\u0628\u0627",
    "emoji": "party \U0001F389 family \U0001F468\u200D\U0001F469\u200D\U0001F467",
    "quotes": "it's \"quoted\" and `back`",
    "shell_special": "$(echo hi); rm -rf / | cat > x & echo $HOME \\ * ? ~",
    "leading_dash": "--help",
    "leading_trailing_ws": "   padded \t ",
    "trailing_newline": "ends with newline\n",
    "only_newlines": "\n\n",
    "empty": "",
}


def fake_which(available=("termux-clipboard-get", "termux-clipboard-set")):
    """Return a which() replacement that only finds the given commands."""

    def _which(name):
        return f"/fake/bin/{name}" if name in available else None

    return _which


def completed(returncode=0, stdout=b"", stderr=b""):
    return subprocess.CompletedProcess(
        args=["fake"], returncode=returncode, stdout=stdout, stderr=stderr
    )


class CopyTests(unittest.TestCase):
    def setUp(self):
        which = mock.patch("shutil.which", side_effect=fake_which())
        run = mock.patch("subprocess.run", return_value=completed())
        self.which = which.start()
        self.run = run.start()
        self.addCleanup(mock.patch.stopall)

    def test_copy_sends_utf8_bytes_on_stdin(self):
        termuxclip.copy("Hello")
        self.run.assert_called_once()
        args, kwargs = self.run.call_args
        self.assertEqual(args[0], [SET_PATH])
        self.assertEqual(kwargs["input"], b"Hello")

    def test_copy_returns_none(self):
        self.assertIsNone(termuxclip.copy("x"))

    def test_text_is_never_placed_in_argv_and_no_shell_is_used(self):
        termuxclip.copy("$(touch /tmp/pwned); --help")
        args, kwargs = self.run.call_args
        self.assertEqual(args[0], [SET_PATH])
        self.assertFalse(kwargs.get("shell", False))

    def test_copy_samples_are_sent_unchanged(self):
        for label, text in SAMPLES.items():
            with self.subTest(label):
                self.run.reset_mock()
                termuxclip.copy(text)
                self.assertEqual(self.run.call_args.kwargs["input"], text.encode("utf-8"))

    def test_empty_string_is_sent_as_empty_input_not_skipped(self):
        termuxclip.copy("")
        kwargs = self.run.call_args.kwargs
        self.assertEqual(kwargs["input"], b"")
        self.assertNotIn("stdin", kwargs)

    def test_copy_uses_timeout_and_does_not_use_check(self):
        termuxclip.copy("x")
        kwargs = self.run.call_args.kwargs
        self.assertEqual(kwargs["timeout"], clipboard._TIMEOUT_SECONDS)
        self.assertFalse(kwargs["check"])

    def test_copy_rejects_non_strings_with_type_error(self):
        class Custom:
            def __str__(self):
                return "custom!"

        cases = {
            "int": 42,
            "zero": 0,
            "float": 3.5,
            "bool": True,
            "None": None,
            "list": [1, "a"],
            "tuple": ("a",),
            "dict": {"a": 1},
            "bytes": b"abc",
            "bytearray": bytearray(b"abc"),
            "custom object with __str__": Custom(),
        }
        for label, value in cases.items():
            with self.subTest(label):
                self.run.reset_mock()
                self.which.reset_mock()
                with self.assertRaises(TypeError) as ctx:
                    termuxclip.copy(value)
                message = str(ctx.exception)
                self.assertIn("requires a str", message)
                self.assertIn(type(value).__name__, message)
                # A programming error, deliberately not a TermuxClipError.
                self.assertNotIsInstance(ctx.exception, termuxclip.TermuxClipError)
                # Rejected before any command lookup or execution.
                self.which.assert_not_called()
                self.run.assert_not_called()

    def test_str_is_never_called_on_rejected_values(self):
        class Broken:
            def __str__(self):
                raise RuntimeError("must never be called")

        with self.assertRaises(TypeError):
            termuxclip.copy(Broken())
        self.run.assert_not_called()

    def test_str_subclass_is_accepted(self):
        class MyStr(str):
            pass

        termuxclip.copy(MyStr("sub"))
        self.assertEqual(self.run.call_args.kwargs["input"], b"sub")

    def test_missing_set_command_raises_not_found(self):
        self.which.side_effect = fake_which(available=("termux-clipboard-get",))
        with self.assertRaises(clipboard.ClipboardCommandNotFoundError) as ctx:
            termuxclip.copy("x")
        message = str(ctx.exception)
        self.assertIn("termux-clipboard-set", message)
        self.assertIn("pkg install termux-api", message)
        self.run.assert_not_called()

    def test_nonzero_exit_raises_operation_error_with_details(self):
        self.run.return_value = completed(returncode=3, stderr=b"app not installed\n")
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.copy("x")
        self.assertEqual(ctx.exception.returncode, 3)
        self.assertEqual(ctx.exception.stderr, "app not installed")
        self.assertIn("exit status 3", str(ctx.exception))
        self.assertIn("app not installed", str(ctx.exception))

    def test_nonzero_exit_with_empty_stderr(self):
        self.run.return_value = completed(returncode=1)
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.copy("x")
        self.assertIsNone(ctx.exception.stderr)

    def test_negative_exit_status_is_a_failure(self):
        self.run.return_value = completed(returncode=-9)
        with self.assertRaises(clipboard.ClipboardOperationError):
            termuxclip.copy("x")

    def test_undecodable_stderr_does_not_mask_the_real_error(self):
        self.run.return_value = completed(returncode=2, stderr=b"bad \xff byte")
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.copy("x")
        self.assertEqual(ctx.exception.returncode, 2)

    def test_timeout_raises_operation_error(self):
        self.run.side_effect = subprocess.TimeoutExpired(cmd="x", timeout=10)
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.copy("x")
        self.assertIsInstance(ctx.exception.__cause__, subprocess.TimeoutExpired)
        self.assertIn("did not finish", str(ctx.exception))

    def test_oserror_raises_operation_error(self):
        self.run.side_effect = PermissionError("denied")
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.copy("x")
        self.assertIsInstance(ctx.exception.__cause__, PermissionError)

    def test_unencodable_text_raises_operation_error_before_running(self):
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.copy("lone surrogate \ud800")
        self.assertIsInstance(ctx.exception.__cause__, UnicodeEncodeError)
        self.run.assert_not_called()


class PasteTests(unittest.TestCase):
    def setUp(self):
        which = mock.patch("shutil.which", side_effect=fake_which())
        run = mock.patch("subprocess.run", return_value=completed())
        self.which = which.start()
        self.run = run.start()
        self.addCleanup(mock.patch.stopall)

    def test_paste_returns_decoded_output(self):
        self.run.return_value = completed(stdout=b"Hello")
        self.assertEqual(termuxclip.paste(), "Hello")
        args, kwargs = self.run.call_args
        self.assertEqual(args[0], [GET_PATH])
        self.assertEqual(kwargs["timeout"], clipboard._TIMEOUT_SECONDS)
        self.assertFalse(kwargs["check"])

    def test_paste_does_not_inherit_stdin(self):
        termuxclip.paste()
        kwargs = self.run.call_args.kwargs
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertNotIn("input", kwargs)

    def test_paste_preserves_output_exactly(self):
        for label, text in SAMPLES.items():
            with self.subTest(label):
                self.run.return_value = completed(stdout=text.encode("utf-8"))
                result = termuxclip.paste()
                self.assertIsInstance(result, str)
                self.assertEqual(result, text)

    def test_paste_empty_output_returns_empty_string(self):
        self.run.return_value = completed(stdout=b"")
        self.assertEqual(termuxclip.paste(), "")

    def test_paste_only_requires_the_get_command(self):
        self.which.side_effect = fake_which(available=("termux-clipboard-get",))
        self.assertEqual(termuxclip.paste(), "")

    def test_missing_get_command_raises_not_found(self):
        self.which.side_effect = fake_which(available=("termux-clipboard-set",))
        with self.assertRaises(clipboard.ClipboardCommandNotFoundError) as ctx:
            termuxclip.paste()
        self.assertIn("termux-clipboard-get", str(ctx.exception))
        self.run.assert_not_called()

    def test_nonzero_exit_raises_operation_error(self):
        self.run.return_value = completed(returncode=1, stdout=b"partial", stderr=b"boom")
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.paste()
        self.assertEqual(ctx.exception.returncode, 1)
        self.assertEqual(ctx.exception.stderr, "boom")

    def test_timeout_raises_operation_error(self):
        self.run.side_effect = subprocess.TimeoutExpired(cmd="x", timeout=10)
        with self.assertRaises(clipboard.ClipboardOperationError):
            termuxclip.paste()

    def test_oserror_raises_operation_error(self):
        self.run.side_effect = OSError("exec format error")
        with self.assertRaises(clipboard.ClipboardOperationError):
            termuxclip.paste()

    def test_invalid_utf8_output_raises_operation_error(self):
        self.run.return_value = completed(stdout=b"\xff\xfe")
        with self.assertRaises(clipboard.ClipboardOperationError) as ctx:
            termuxclip.paste()
        self.assertIsInstance(ctx.exception.__cause__, UnicodeDecodeError)


class IsAvailableTests(unittest.TestCase):
    def test_true_when_both_commands_found(self):
        with mock.patch("shutil.which", side_effect=fake_which()):
            self.assertIs(termuxclip.is_available(), True)

    def test_false_when_get_missing(self):
        with mock.patch("shutil.which", side_effect=fake_which(("termux-clipboard-set",))):
            self.assertIs(termuxclip.is_available(), False)

    def test_false_when_set_missing(self):
        with mock.patch("shutil.which", side_effect=fake_which(("termux-clipboard-get",))):
            self.assertIs(termuxclip.is_available(), False)

    def test_false_when_both_missing(self):
        with mock.patch("shutil.which", return_value=None):
            self.assertIs(termuxclip.is_available(), False)

    def test_never_runs_a_subprocess(self):
        with mock.patch("shutil.which", side_effect=fake_which()), mock.patch(
            "subprocess.run"
        ) as run:
            termuxclip.is_available()
        run.assert_not_called()


class ExceptionAndApiTests(unittest.TestCase):
    def test_exception_hierarchy(self):
        self.assertTrue(issubclass(termuxclip.TermuxClipError, Exception))
        self.assertTrue(
            issubclass(termuxclip.ClipboardCommandNotFoundError, termuxclip.TermuxClipError)
        )
        self.assertTrue(
            issubclass(termuxclip.ClipboardOperationError, termuxclip.TermuxClipError)
        )
        self.assertFalse(
            issubclass(
                termuxclip.ClipboardCommandNotFoundError, termuxclip.ClipboardOperationError
            )
        )

    def test_base_class_catches_every_library_failure(self):
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaises(termuxclip.TermuxClipError):
                termuxclip.copy("x")
            with self.assertRaises(termuxclip.TermuxClipError):
                termuxclip.paste()

    def test_public_api_is_exposed_from_package(self):
        expected = {
            "copy",
            "paste",
            "is_available",
            "TermuxClipError",
            "ClipboardCommandNotFoundError",
            "ClipboardOperationError",
        }
        self.assertEqual(set(termuxclip.__all__), expected)
        for name in expected:
            self.assertTrue(hasattr(termuxclip, name), name)
            self.assertIs(getattr(termuxclip, name), getattr(clipboard, name))


class ImportWithoutTermuxTests(unittest.TestCase):
    def test_import_does_no_lookup_and_runs_nothing(self):
        """Re-importing must not search for or execute anything."""
        with mock.patch("shutil.which") as which, mock.patch("subprocess.run") as run:
            importlib.reload(clipboard)
            importlib.reload(termuxclip)
        which.assert_not_called()
        run.assert_not_called()

    def test_import_succeeds_in_fresh_interpreter_with_empty_path(self):
        """Import in a clean process where no Termux commands can be found."""
        with tempfile.TemporaryDirectory() as empty_dir:
            env = dict(os.environ, PATH=empty_dir)
            code = (
                "import termuxclip;"
                "assert termuxclip.is_available() is False;"
                "print('import-ok')"
            )
            result = subprocess.run(
                [sys.executable, "-c", code],
                cwd=PROJECT_ROOT,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("import-ok", result.stdout)


if __name__ == "__main__":
    unittest.main()
