# TermuxClip

A lightweight Python library for accessing the Android clipboard through Termux:API.

> **Status: early release (0.1.0).** The unit tests and real-device integration tests pass on the environment documented under [Testing](#testing). Compatibility with other Python versions, Android devices, and Termux installations has not yet been verified.

## Origin

TermuxClip started while programming Python on Android in Termux. [Pyperclip](https://pypi.org/project/pyperclip/) did not work in that environment, but Termux provides its own clipboard commands: `termux-clipboard-get` and `termux-clipboard-set`. This library wraps those commands in a small, reusable Python API.

TermuxClip is specifically for Python running inside Termux. It is not a general Android clipboard library or a drop-in replacement for every Pyperclip feature.

## Supported environment

- Python running inside Termux on Android.
- Python **3.14 or newer** is declared as the minimum version for this initial release. The only version tested so far is Python 3.14.6.
- The `termux-api` package inside Termux and the Termux:API Android app.

Other environments, including desktop Linux, macOS, Windows, and other Android terminals, are not supported.

## Prerequisites

1. Install the **Termux:API Android app** from the same source as your Termux app. For example, both may be installed from F-Droid. Apps from different sources can have different signatures and may not communicate.
2. Install the Termux package:

   ```sh
   pkg install termux-api
   ```

3. Make sure Python is installed inside Termux:

   ```sh
   pkg install python
   ```

TermuxClip does not install or modify these requirements automatically. If a required command is missing, it raises an error with setup guidance.

You can check the Termux:API setup manually:

```sh
echo "test" | termux-clipboard-set
termux-clipboard-get
```

## Installation

TermuxClip has no third-party runtime dependencies. It is not currently published on PyPI.

**Option A: use a local copy.** Place the inner `termuxclip/` package directory beside your Python script, or add the project directory to `PYTHONPATH`:

```sh
export PYTHONPATH="$HOME/termuxclip:$PYTHONPATH"
```

**Option B: install from a local project copy.** From the project root:

```sh
pip install .
```

Pip may need network access to create an isolated build environment and obtain the build backend. If setuptools is already installed, you can use:

```sh
pip install --no-build-isolation .
```

**Option C: install from GitHub.** A GitHub repository URL will be added here after the project repository is created.

## Usage

```python
import termuxclip

termuxclip.copy("Hello")
text = termuxclip.paste()
print(repr(text))

if termuxclip.is_available():
    print("Termux clipboard commands found")
```

### Handling errors

```python
import termuxclip

try:
    termuxclip.copy("Hello \U0001F389")
except termuxclip.ClipboardCommandNotFoundError as err:
    print("Setup problem:", err)
except termuxclip.ClipboardOperationError as err:
    print("Clipboard command failed:", err)
```

## API reference

### `copy(text)`

Copies `text` to the Android clipboard and returns `None`.

- `text` must be a `str`. Any other type raises the built-in `TypeError`.
- Values are not converted automatically. Convert explicitly when needed, for example `termuxclip.copy(str(42))`.
- An empty string (`""`) is valid.
- Text is sent to `termux-clipboard-set` through standard input as UTF-8, not as a command-line argument.

### `paste()`

Returns the clipboard contents as a `str`. Command output is decoded as UTF-8 and returned without stripping whitespace or newline characters.

### `is_available()`

Returns `True` if both `termux-clipboard-get` and `termux-clipboard-set` can be found on `PATH`, otherwise `False`. This checks command availability only; it does not verify that the Termux:API Android app is installed, permitted, or functioning.

## Error handling

| Exception | Raised when |
|---|---|
| `TermuxClipError` | Base class for TermuxClip's custom exceptions. |
| `ClipboardCommandNotFoundError` | A required executable cannot be found on `PATH`. |
| `ClipboardOperationError` | A command exits unsuccessfully, times out, cannot be started, or its output/input cannot be handled as UTF-8. |

`copy()` also raises the built-in `TypeError` when its argument is not a string. This is a programming error, not a `TermuxClipError`.

`ClipboardOperationError` provides `returncode` and `stderr` attributes. The original underlying exception, when present, is available through `__cause__`.

Commands are located when `copy()` or `paste()` is called, not when the module is imported. Importing `termuxclip` therefore does not require the Termux commands to be available. `copy()` requires only `termux-clipboard-set`; `paste()` requires only `termux-clipboard-get`.

Each command has a fixed 10-second timeout in this release.

## Troubleshooting

**`ClipboardCommandNotFoundError`**

- Install the Termux package with `pkg install termux-api`.
- Check that the command is on `PATH` with `command -v termux-clipboard-set` and `command -v termux-clipboard-get`.

**The command exists, but clipboard access still fails**

- Confirm that the Termux:API Android app is installed.
- Install Termux and Termux:API from the same distribution source to avoid signature mismatches.
- Try the manual command checks in [Prerequisites](#prerequisites).
- Check the exception's message, `returncode`, and `stderr` for details.

**`paste()` returns an empty string or cannot read the expected clipboard content**

Recent Android versions restrict clipboard reads by apps that are not in the foreground. Bring Termux to the foreground and try again. Android or the API app may also affect clipboard access.

**A test changes the clipboard**

The integration tests use the real device clipboard. They intentionally replace its contents; see [Testing](#testing) before running them.

## Limitations

- Termux on Android only; no other platform or terminal is supported.
- Plain text only. Images, rich text, clipboard history, selection clipboard, and Pyperclip-style `waitForPaste` helpers are not supported.
- `is_available()` checks for executable files on `PATH`; it cannot confirm that Android-side clipboard access will succeed.
- The 10-second timeout is fixed in this release. TermuxClip does not guarantee cleanup of any helper process started by an unresponsive external command.
- Only the specific environment listed in [Testing](#testing) has been verified. Other devices and versions need testing.

## Testing

Run commands from the project root. The test suite uses Python's standard library.

**Unit tests (mocked):**

```sh
python -m unittest discover -s tests -t . -v
```

These tests do not access the real clipboard. The opt-in integration tests are skipped by default.

**Integration tests (real Termux):**

These tests use the actual Termux clipboard commands and overwrite the device clipboard. Run them inside Termux after installing the prerequisites:

```sh
TERMUXCLIP_INTEGRATION=1 python -m unittest tests.test_integration_termux -v
```

**Verified environment:**

- Device: Redmi 10C
- Android: 13
- Runtime: Termux
- Python: 3.14.6
- Result: all 41 tests passed when the integration tests were enabled (37 unit tests and 4 real-device integration tests).

This is a record of one tested setup, not a guarantee that every device or version behaves identically.

## Development and AI Assistance

AI tools were used during the development of TermuxClip to assist with generating portions of the source code, tests, documentation, and development suggestions.

The project maintainer directed the development process, evaluated design decisions, reviewed generated contributions, and performed testing on a real Android device running Termux.

AI-generated contributions were treated as development assistance and were not accepted as a substitute for review, testing, or maintainer responsibility.

The project is maintained by Bsaater.

## License

TermuxClip is distributed under the MIT License. See the [LICENSE](LICENSE) file for the full license text.
