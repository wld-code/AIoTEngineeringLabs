"""Shared tools to inspect, run and export a .tflite model.

The desktop engine is ai_edge_litert with the reference kernels (BUILTIN_REF),
closer to TensorFlow Lite Micro than the optimized XNNPACK kernels. It is still
not bit-exact with TFLM, which is why the golden vectors carry tolerances and
the board replay has the last word.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import sys
from dataclasses import dataclass

import numpy as np

# FlatBuffer schema version expected by Arduino_TensorFlowLite @7948b85e
# (TFLITE_SCHEMA_VERSION in tensorflow/lite/schema/schema_generated.h).
TFLM_SCHEMA_VERSION = 3

# Operators for which the firmware registers a kernel explicitly.
# Any other operator is refused at conversion time rather than failing on the board.
SUPPORTED_OPS = {"FULLY_CONNECTED", "SOFTMAX", "RELU", "RESHAPE", "QUANTIZE", "DEQUANTIZE"}


@dataclass
class TensorInfo:
    name: str
    dtype: str
    shape: tuple
    scale: float
    zero_point: int


@dataclass
class ModelReport:
    size_bytes: int
    sha256: str
    schema_version: int
    file_identifier: str
    ops: list[str]
    inputs: list[TensorInfo]
    outputs: list[TensorInfo]
    tensor_dtypes: dict[str, str]
    per_channel_tensors: list[str]


@contextlib.contextmanager
def quiet():
    """Temporarily hides everything TensorFlow writes to standard output and error,
    including from its C++ code (redirection of file descriptors 1 and 2).
    Disabled when the AIOT_VERBOSE environment variable is set."""
    if os.environ.get("AIOT_VERBOSE"):
        yield
        return
    import contextlib
    import io
    import logging
    tf_log = logging.getLogger("tensorflow")      # its handler keeps the original stderr
    level = tf_log.level
    tf_log.setLevel(logging.ERROR)
    sys.stdout.flush(); sys.stderr.flush()
    saved = os.dup(1), os.dup(2)
    null = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, 1); os.dup2(null, 2)
        # Python-level messages too: in Jupyter, sys.stdout is not file descriptor 1.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            yield
    finally:
        tf_log.setLevel(level)
        sys.stdout.flush(); sys.stderr.flush()
        os.dup2(saved[0], 1); os.dup2(saved[1], 2)
        for fd in (*saved, null):
            os.close(fd)


def _interpreter(model_bytes: bytes):
    from ai_edge_litert.interpreter import Interpreter, OpResolverType

    it = Interpreter(model_content=model_bytes, experimental_op_resolver_type=OpResolverType.BUILTIN_REF)
    it.allocate_tensors()
    return it


def schema_version(model_bytes: bytes) -> int:
    """Reads the `version` field of the FlatBuffer (Model table, first field)."""
    from tensorflow.lite.python import schema_py_generated as schema

    return int(schema.Model.GetRootAsModel(model_bytes, 0).Version())


def _info(d) -> TensorInfo:
    scale, zp = d["quantization"]
    return TensorInfo(d["name"], np.dtype(d["dtype"]).name, tuple(int(v) for v in d["shape"]), float(scale), int(zp))


def inspect(model_bytes: bytes) -> ModelReport:
    it = _interpreter(model_bytes)
    return ModelReport(
        size_bytes=len(model_bytes),
        sha256=hashlib.sha256(model_bytes).hexdigest(),
        schema_version=schema_version(model_bytes),
        file_identifier=model_bytes[4:8].decode("ascii", "replace"),
        ops=[o["op_name"] for o in it._get_ops_details()],
        inputs=[_info(d) for d in it.get_input_details()],
        outputs=[_info(d) for d in it.get_output_details()],
        tensor_dtypes={t["name"]: np.dtype(t["dtype"]).name for t in it.get_tensor_details()},
        per_channel_tensors=[t["name"] for t in it.get_tensor_details()
                             if len(t["quantization_parameters"]["scales"]) > 1],
    )


def check_tflm_compatible(report: ModelReport, allowed_ops: set[str] = SUPPORTED_OPS) -> None:
    """Raises ValueError if the model cannot run with the lab firmware."""
    if report.file_identifier != "TFL3":
        raise ValueError(f"unexpected file identifier: {report.file_identifier!r}")
    if report.schema_version != TFLM_SCHEMA_VERSION:
        raise ValueError(f"schema {report.schema_version}, TFLM expects {TFLM_SCHEMA_VERSION}")
    unknown = sorted(set(report.ops) - allowed_ops)
    if unknown:
        raise ValueError(f"operators not registered in the firmware: {unknown}")


def quantize(x: np.ndarray, scale: float, zero_point: int) -> np.ndarray:
    """float -> int8, round to nearest and explicit saturation to [-128, 127]."""
    return np.clip(np.round(np.asarray(x, np.float64) / scale + zero_point), -128, 127).astype(np.int8)


def dequantize(q: np.ndarray, scale: float, zero_point: int) -> np.ndarray:
    return (np.asarray(q, np.float32) - zero_point) * np.float32(scale)


def run(model_bytes: bytes, x: np.ndarray) -> dict:
    """Runs the model one sample at a time (batch 1, as on the board).

    `x` is in physical units (float). For an INT8 model, the input is quantized
    with the input tensor parameters, and the output is returned both as int8
    codes (`q`) and dequantized (`y`).
    """
    it = _interpreter(model_bytes)
    inp, out = it.get_input_details()[0], it.get_output_details()[0]
    x = np.asarray(x, np.float32).reshape((-1, *inp["shape"][1:]))
    s_in, z_in = inp["quantization"]
    s_out, z_out = out["quantization"]
    ys, qs = [], []
    for row in x:
        if inp["dtype"] == np.int8:
            it.set_tensor(inp["index"], quantize(row, s_in, z_in)[None])
        else:
            it.set_tensor(inp["index"], row[None].astype(np.float32))
        it.invoke()
        o = it.get_tensor(out["index"])[0]
        if out["dtype"] == np.int8:
            qs.append(o.copy())
            ys.append(dequantize(o, s_out, z_out))
        else:
            ys.append(o.astype(np.float32))
    res = {"y": np.array(ys)}
    if qs:
        res["q"] = np.array(qs)
    return res


def c_array(model_bytes: bytes, symbol: str, source: str) -> str:
    """Generates a self-contained C++ header holding the model (16-byte aligned)."""
    digest = hashlib.sha256(model_bytes).hexdigest()
    lines = [
        "// Generated file: do not edit by hand.",
        f"// Source: {source}",
        f"// Size: {len(model_bytes)} bytes",
        f"// SHA-256: {digest}",
        "#pragma once",
        "#include <stdint.h>",
        "",
        f'constexpr char {symbol}_sha256[] = "{digest}";',
        f"constexpr unsigned int {symbol}_len = {len(model_bytes)};",
        f"alignas(16) const unsigned char {symbol}[] = {{",
    ]
    for i in range(0, len(model_bytes), 12):
        chunk = model_bytes[i : i + 12]
        lines.append("  " + ", ".join(f"0x{b:02x}" for b in chunk) + ",")
    lines += ["};", ""]
    return "\n".join(lines)


def check_int8(report: ModelReport) -> None:
    """Raises ValueError unless the model is full INT8 and per tensor (required by the Arduino library)."""
    bad = {n: d for n, d in report.tensor_dtypes.items() if d not in ("int8", "int32")}
    if bad:
        raise ValueError(f"non-integer tensors in the INT8 model: {bad}")
    for t in report.inputs + report.outputs:
        if t.dtype != "int8" or t.scale <= 0:
            raise ValueError(f"input/output not int8 or invalid scale: {t}")
    if report.per_channel_tensors:
        raise ValueError("per-channel quantization is not supported by the Arduino library: "
                         f"{report.per_channel_tensors}")


def convert_int8(keras_model, calibration: np.ndarray) -> bytes:
    """Full INT8 conversion, calibrated on `calibration` (TRAINING data only),
    with per-tensor quantization of the dense layers."""
    import tensorflow as tf

    def representative_dataset():
        for row in calibration:
            yield [np.asarray(row, np.float32)[None, ...]]

    conv = tf.lite.TFLiteConverter.from_keras_model(keras_model)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = representative_dataset
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.int8
    conv.inference_output_type = tf.int8
    conv._experimental_disable_per_channel_quantization_for_dense_layers = True
    with quiet():
        return conv.convert()
