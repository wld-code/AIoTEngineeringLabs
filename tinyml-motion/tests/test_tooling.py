"""Workspace hygiene: text encoding, Windows compatibility, and the toolchain itself.

- Every text read/write is explicit UTF-8 with LF line endings. Without `encoding=`,
  Python uses the locale encoding (cp1252 on Windows), which corrupted the generated
  headers (`model_data.h`, `golden.h`) on a Windows 10 test machine.
- Python code never launches a .sh script: Windows cannot run it (WinError 193).
- The desktop toolchain trains a 4-8-3 network and converts it to full INT8.
"""

import ast
import re
import sys
from pathlib import Path

import numpy as np
import pytest

from aiot_motion import release

ROOT = Path(__file__).resolve().parents[1]
DIRS = ["src", "tests"]
SEED = 2027


def _calls():
    for d in DIRS:
        for f in sorted((ROOT / d).rglob("*.py")):
            tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    yield f.relative_to(ROOT), node


def _kw(node, name):
    return any(k.arg == name for k in node.keywords)


def _binary_open(node):
    mode = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "mode"), None)
    return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value


def test_text_io_is_explicit_utf8():
    bad = []
    for path, node in _calls():
        name = node.func.attr
        if name in ("read_text", "write_text") and not _kw(node, "encoding"):
            bad.append(f"{path}:{node.lineno} {name} without encoding=")
        if name == "write_text" and not _kw(node, "newline"):
            bad.append(f'{path}:{node.lineno} write_text without newline="\\n"')
        if name == "open" and isinstance(node.func.value, (ast.Name, ast.Attribute, ast.Call)) \
                and not (isinstance(node.func.value, ast.Name) and node.func.value.id == "os") \
                and not _binary_open(node) and not _kw(node, "encoding"):
            bad.append(f"{path}:{node.lineno} text .open() without encoding=")
    assert not bad, "\n".join(bad)


def test_no_shell_script_launched_from_python():
    bad = []
    for f in sorted((ROOT / "src").rglob("*.py")):
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"scripts/\w+\.sh", line) and not line.lstrip().startswith("#") \
                    and ("subprocess" in line or "[str(ROOT" in line):
                bad.append(f"{f.relative_to(ROOT)}:{i}")
    assert not bad, bad


def test_arduino_cli_runs_without_bash():
    if not (ROOT / ".arduino/bin").exists():
        pytest.skip("arduino-cli not installed (./scripts/setup.sh)")
    r = release.arduino_cli("version")
    assert r.returncode == 0, r.stderr
    assert "arduino-cli" in r.stdout.lower()


def test_python_version_supported_by_tensorflow():
    assert (3, 12) <= sys.version_info[:2] <= (3, 13)


def test_full_int8_conversion_and_litert_parity():
    """Keras trains a 4-8-3 network; the converter makes it full INT8; LiteRT runs it
    and its dequantized scores stay close to FP32. Synthetic, well-separated data:
    this checks the toolchain, not model performance."""
    tf = pytest.importorskip("tensorflow")
    from aiot_motion import tflite_tools as tt

    rng = np.random.default_rng(SEED)
    centers = np.array([[0, 0, 0, 0], [3, 1, 0, -1], [-2, 2, 3, 1]], dtype=np.float32)
    x = np.concatenate([c + rng.normal(0, 0.6, (200, 4)) for c in centers]).astype(np.float32)
    y = np.repeat(np.arange(3), 200)
    tf.keras.utils.set_random_seed(SEED)
    model = tf.keras.Sequential([tf.keras.Input(shape=(4,)), tf.keras.layers.Dense(8, activation="relu"),
                                 tf.keras.layers.Dense(3, activation="softmax")])
    model.compile(optimizer="adam", loss="sparse_categorical_crossentropy")
    model.fit(x, y, epochs=40, batch_size=32, verbose=0)
    assert model.count_params() == 4 * 8 + 8 + 8 * 3 + 3  # 67 parameters
    fp32 = model.predict(x, verbose=0)
    assert (fp32.argmax(axis=1) == y).mean() > 0.9

    flat = tt.convert_int8(model, x[::5])
    rep = tt.inspect(flat)
    tt.check_int8(rep)
    tt.check_tflm_compatible(rep)
    int8 = tt.run(flat, x)["y"]
    assert (fp32.argmax(axis=1) == int8.argmax(axis=1)).mean() > 0.97
    assert np.abs(fp32 - int8).max() < 0.1
