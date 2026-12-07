"""Python code shared by Labs 7-8 to 13 of AIoT Engineering."""

__version__ = "0.1.0"

import os as _os

# TensorFlow's internal messages (C++ logs, MLIR warnings) drown the lab results.
# They are hidden by default; AIOT_VERBOSE=1 shows them again.
if not _os.environ.get("AIOT_VERBOSE"):
    _os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import sys as _sys

# Windows: when the output is not a Windows console (Git Bash/mintty, pipe, file),
# Python writes cp1252 and non-ASCII characters (µ, ², ±) come out garbled. Force UTF-8.
for _stream in (_sys.stdout, _sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
