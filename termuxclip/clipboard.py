"""Clipboard access for Termux, built on the Termux:API command-line tools.

This module is a thin wrapper around two executables that the ``termux-api``
package installs:

* ``termux-clipboard-set`` - writes text to the Android clipboard
* ``termux-clipboard-get`` - reads text from the Android clipboard

Design notes
------------
* Text is sent to ``termux-clipboard-set`` on **stdin**, never as a command-line
  argument. That avoids argument-length limits and avoids any chance of the text
  (for example ``-n`` or ``--help``) being parsed as an option.
* All data crosses the process boundary as **bytes** with an explicit UTF-8
  codec, so behaviour does not depend on the locale of the Termux session.
* ``paste()`` returns the command's output exactly as received. Nothing is
  stripped, because silently removing whitespace would corrupt clipboard
  contents that legitimately end in a newline.
* Executables are looked up lazily, on each operation, so importing the package
  never touches the system and never fails outside Termux.

Assumptions that have NOT been verified on a real device
--------------------------------------------------------
The code below relies on the following Termux behaviours. They are believed to
be correct but must be confirmed with the integration tests (see README):

1. ``termux-clipboard-set`` reads the complete text from stdin and stores it
   unchanged (no trimmed or added newline, no CRLF translation).
2. ``termux-clipboard-get`` writes the clipboard text to stdout unchanged. In
   particular it is unknown whether it appends a trailing newline.
3. Both commands exit with a non-zero status when they fail.
4. Both commands use UTF-8, including characters outside the Basic Multilingual
   Plane (emoji).
5. Without a working Termux:API Android app the commands may hang rather than
   fail, which is why every call has a timeout.
"""

import shutil
import subprocess

_GET_COMMAND = "termux-clipboard-get"
_SET_COMMAND = "termux-clipboard-set"

# Upper bound for a single command. This is a guess, not a measured value; it
# exists so a missing or unresponsive Termux:API app produces an error instead
# of freezing the caller forever. Not public API.
_TIMEOUT_SECONDS = 10.0

_SETUP_HINT = (
    "TermuxClip only works inside Termux with Termux:API available. "
    "Install the Termux:API Android app (from the same source as your Termux "
    "app) and run 'pkg install termux-api' in Termux."
)


class TermuxClipError(Exception):
    """Base class for every error raised deliberately by TermuxClip."""


class ClipboardCommandNotFoundError(TermuxClipError):
    """A required Termux clipboard executable could not be found on PATH."""


class ClipboardOperationError(TermuxClipError):
    """A clipboard command was found but the operation did not succeed.

    Covers non-zero exit status, a timeout, a command that cannot be started,
    and text that cannot be converted to or from UTF-8.

    Attributes:
        returncode: Exit status of the command, or ``None`` if it did not exit
            normally (timeout, failure to start, encoding problem).
        stderr: Decoded standard error output of the command, or ``None``.
    """

    def __init__(self, message, *, returncode=None, stderr=None):
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


def _find(name: str) -> str:
    """Return the full path of ``name`` or raise ClipboardCommandNotFoundError."""
    path = shutil.which(name)
    if path is None:
        raise ClipboardCommandNotFoundError(
            f"Required command '{name}' was not found on your PATH. {_SETUP_HINT}"
        )
    return path


def _run(name: str, executable: str, data=None):
    """Run one clipboard command and return the finished process.

    ``data`` is the bytes to feed to stdin, or ``None`` for commands that take
    no input. The comparison with ``None`` is deliberate: an empty ``b""`` is
    valid input (copying an empty string).

    ``check=True`` is not used because ``CalledProcessError`` would leak a
    ``subprocess`` detail into the public API and hide our stderr handling.
    """
    if data is None:
        # Never let a read-only command inherit (and possibly wait on) the
        # caller's terminal input.
        stdin_args = {"stdin": subprocess.DEVNULL}
    else:
        stdin_args = {"input": data}

    try:
        completed = subprocess.run(
            [executable],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=_TIMEOUT_SECONDS,
            check=False,
            **stdin_args,
        )
    except subprocess.TimeoutExpired as exc:
        raise ClipboardOperationError(
            f"'{name}' did not finish within {_TIMEOUT_SECONDS:g} seconds. "
            "This can happen if the Termux:API Android app is missing, not "
            "allowed to run in the background, or not responding."
        ) from exc
    except OSError as exc:
        # which() found the file, but it could not be started (permissions,
        # broken interpreter line, ...).
        raise ClipboardOperationError(
            f"'{name}' could not be started: {exc}"
        ) from exc

    if completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", errors="replace").strip()
        detail = f" Command output: {stderr}" if stderr else ""
        raise ClipboardOperationError(
            f"'{name}' failed with exit status {completed.returncode}.{detail} "
            "Check that the Termux:API Android app is installed and that "
            f"running '{name}' by hand works.",
            returncode=completed.returncode,
            stderr=stderr or None,
        )
    return completed


def copy(text: str) -> None:
    """Copy ``text`` to the Android clipboard.

    ``text`` must be a :class:`str`. Other types are rejected rather than
    converted, so a stray ``None``, number or list can never end up on the
    clipboard as ``"None"``, ``"42"`` or ``"[1, 2]"``. Convert the value
    yourself (for example with ``str()``) if that is what you want. An empty
    string is valid.

    Raises:
        TypeError: ``text`` is not a ``str``.
        ClipboardCommandNotFoundError: ``termux-clipboard-set`` is not on PATH.
        ClipboardOperationError: the command failed or timed out, or the text
            cannot be encoded as UTF-8 (for example a lone surrogate).
    """
    # Validated first, before any encoding or command lookup. isinstance (not a
    # truthiness check) so that "" is accepted.
    if not isinstance(text, str):
        raise TypeError(
            f"copy() requires a str, not {type(text).__name__}. Convert the "
            "value yourself (for example with str()) if you want its text on "
            "the clipboard."
        )
    try:
        data = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ClipboardOperationError(
            "The text cannot be encoded as UTF-8 (it may contain unpaired "
            f"surrogate characters): {exc}"
        ) from exc

    executable = _find(_SET_COMMAND)
    _run(_SET_COMMAND, executable, data)


def paste() -> str:
    """Return the current Android clipboard contents as a string.

    The text is returned exactly as the command produced it, including any
    trailing newline. See the module docstring for what is still unverified.

    Raises:
        ClipboardCommandNotFoundError: ``termux-clipboard-get`` is not on PATH.
        ClipboardOperationError: the command failed or timed out, or its output
            is not valid UTF-8.
    """
    executable = _find(_GET_COMMAND)
    completed = _run(_GET_COMMAND, executable)
    try:
        return completed.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ClipboardOperationError(
            f"The output of '{_GET_COMMAND}' is not valid UTF-8: {exc}"
        ) from exc


def is_available() -> bool:
    """Return ``True`` if both Termux clipboard executables can be located.

    This only searches PATH. It does not run the commands, so it cannot tell
    whether the Termux:API Android app is installed or working, and it never
    blocks.
    """
    return (
        shutil.which(_GET_COMMAND) is not None
        and shutil.which(_SET_COMMAND) is not None
    )
