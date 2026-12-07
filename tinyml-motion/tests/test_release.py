"""Edge MLOps: an inconsistent release must be refused BEFORE any upload."""

import json
import shutil

import pytest

from aiot_motion import release as R


@pytest.fixture
def good_release(tmp_path):
    d = tmp_path / "motion-vX"
    (d / "firmware").mkdir(parents=True)
    (d / "model_int8.tflite").write_bytes(b"TFL3 fake model")
    (d / "golden_vectors.npz").write_bytes(b"golden")
    (d / "firmware" / "infer_nano.ino.bin").write_bytes(b"\x00binary")
    lock = R.versions_lock()
    files = {p.relative_to(d).as_posix(): R.sha256(p) for p in d.rglob("*") if p.is_file()}
    man = {"model_version": "motion-vX", "firmware_version": "infer_nano 0.2.0",
           "model_int8_sha256": R.sha256(d / "model_int8.tflite"), "firmware_bin": "infer_nano.ino.bin",
           "files": files, "board": lock["ARDUINO_FQBN"], "board_core": lock["ARDUINO_CORE"],
           "board_revision": "original", "runtime": "x", "feature_schema": R.EXPECTED_SCHEMA,
           "labels": R.EXPECTED_LABELS, "tested_os": [], "acceptance_status": "candidate"}
    (d / "release_manifest.json").write_text(json.dumps(man), encoding="utf-8", newline="\n")
    return d


def _edit(d, **changes):
    m = json.loads((d / "release_manifest.json").read_text(encoding="utf-8"))
    m.update(changes)
    (d / "release_manifest.json").write_text(json.dumps(m), encoding="utf-8", newline="\n")


def test_good_release_is_valid(good_release):
    assert R.validate(good_release)["model_version"] == "motion-vX"


def test_corrupted_json_refused(good_release):
    (good_release / "release_manifest.json").write_text("{not json", encoding="utf-8", newline="\n")
    with pytest.raises(R.ReleaseError, match="unreadable"):
        R.validate(good_release)


def test_modified_model_refused(good_release):
    (good_release / "model_int8.tflite").write_bytes(b"another model")
    with pytest.raises(R.ReleaseError, match="modified"):
        R.validate(good_release)


def test_wrong_label_order_refused(good_release):
    _edit(good_release, labels=["periodic", "stationary", "impact"])
    with pytest.raises(R.ReleaseError, match="labels"):
        R.validate(good_release)


def test_other_feature_schema_refused(good_release):
    _edit(good_release, feature_schema=["rms_g", "crest_factor", "dominant_hz", "band_power_g2"])
    with pytest.raises(R.ReleaseError, match="schema"):
        R.validate(good_release)


def test_missing_field_and_missing_file_refused(good_release, tmp_path):
    other = tmp_path / "copy"
    shutil.copytree(good_release, other)
    m = json.loads((other / "release_manifest.json").read_text(encoding="utf-8"))
    del m["board_revision"]
    (other / "release_manifest.json").write_text(json.dumps(m), encoding="utf-8", newline="\n")
    with pytest.raises(R.ReleaseError, match="fields missing"):
        R.validate(other)
    (good_release / "golden_vectors.npz").unlink()
    with pytest.raises(R.ReleaseError, match="missing file"):
        R.validate(good_release)


def test_wrong_board_core_refused(good_release):
    _edit(good_release, board_core="arduino:mbed_nano@4.0.0")
    with pytest.raises(R.ReleaseError, match="core"):
        R.validate(good_release)


def test_unlisted_file_refused(good_release):
    (good_release / "firmware" / "unlisted.bin").write_bytes(b"unexpected")
    with pytest.raises(R.ReleaseError, match="file missing from the manifest: firmware/unlisted.bin"):
        R.validate(good_release)


def test_failed_replay_retains_last_confirmed_release(good_release, monkeypatch, tmp_path):
    import subprocess
    from aiot_motion import release as R

    monkeypatch.setattr(R, "STATE", tmp_path / "device_state.json")
    R._write_state({"desired": "previous", "confirmed": "previous"})
    monkeypatch.setattr(R, "pick_port", lambda port: "test-port")
    monkeypatch.setattr(R, "arduino_cli", lambda *args: subprocess.CompletedProcess(args, 0, "", ""))
    monkeypatch.setattr(R.time, "sleep", lambda _: None)
    monkeypatch.setattr(R, "read_device", lambda _: {"replay": "FAIL", "log": []})
    assert R.flash(good_release, None, yes=True) == 3
    assert R.load_state()["confirmed"] is None
    assert R.load_state()["last_confirmed"] == "previous"
