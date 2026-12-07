"""Lab 12: parsing what the infer_nano firmware prints (no board needed)."""

import json

from aiot_motion import board as B

REPLAY = """# firmware=infer_nano 0.2.0 board_revision=original imu=LSM9DS1
# model_version=motion-v1
# model_sha256=abc123
# model_bytes=2136 arena_size=4096 arena_used=788
# commands: R = replay the golden vectors, L = live on/off
REPLAY begin
name,rms,crest,dominant_hz,band_power,features,xq,yq,class,expected,feat_us,invoke_us,status
s05_impact_t01@0,0.0041000,6.12000,7.7200,0.000001000,OK,0lsb,0lsb,impact,impact,664,109,OK
synthetic_constant,0.0000000,0.00000,0.0000,0.000000000,OK,0lsb,1lsb,stationary,stationary,173,108,MISMATCH
REPLAY SUMMARY n=2 ok=1 feat_us_max=664 invoke_us_max=109
REPLAY STATUS FAIL""".splitlines()

LIVE = """LIVE begin (first classification after 256 samples, ~2.2 s)
LIVE stationary stationary=0.95 periodic=0.01 impact=0.04 | rms=0.0006 crest=2.60 dom=9.01Hz fs=115.3 feat_us=663 invoke_us=108
LIVE impact (uncertain) stationary=0.43 periodic=0.04 impact=0.53 | rms=0.0019 crest=4.55 dom=8.56Hz fs=115.4 feat_us=659 invoke_us=108
LIVE invalid_window (gap or non-increasing time): skipped
LIVE end""".splitlines()


def test_header_keeps_values_with_spaces():
    h = B.parse_header(REPLAY + ["ERROR imu_begin: LSM9DS1 not found"])
    assert h["firmware"] == "infer_nano 0.2.0" and h["arena_used"] == "788" and h["model_bytes"] == "2136"
    assert h["errors"] == ["ERROR imu_begin: LSM9DS1 not found"]


def test_replay_table_and_summary():
    table, summary = B.parse_replay(REPLAY)
    assert list(table.name) == ["s05_impact_t01@0", "synthetic_constant"]
    assert list(table.yq_lsb) == [0, 1] and table.feat_us.max() == 664
    assert summary == {"n": 2, "ok": 1, "feat_us_max": 664, "invoke_us_max": 109, "status": "FAIL"}


def test_live_lines_and_summary():
    df = B.parse_live(LIVE)
    assert list(df.label) == ["stationary", "impact"] and list(df.uncertain) == [False, True]
    s = B.live_summary(df, "stationary")
    assert s["n"] == 2 and s["correct"] == 1 and s["uncertain"] == 1
    assert s["counts"] == {"stationary": 1, "periodic": 0, "impact": 1}
    assert abs(s["best_score_mean"] - 0.74) < 1e-9
    assert B.live_summary(B.parse_live([]), None) == {"n": 0}


def test_model_check_against_the_manifest(tmp_path):
    m = tmp_path / "release_manifest.json"
    m.write_text(json.dumps({"model_int8_sha256": "abc123"}), encoding="utf-8", newline="\n")
    assert B.check_model({"model_sha256": "abc123"}, m)["same_model"]
    assert not B.check_model({"model_sha256": "023e01"}, m)["same_model"]
    assert not B.check_model({"model_sha256": "abc123"}, tmp_path / "missing.json")["same_model"]


def test_summary_of_a_saved_log(tmp_path):
    log = tmp_path / "live-stationary.txt"
    log.write_text("\n".join(["# host_utc=2026-12-03T16:13:39+00:00 gesture=stationary seconds=20", *LIVE]) + "\n",
                   encoding="utf-8", newline="\n")
    df, gesture = B.read_log(log)
    assert gesture == "stationary" and len(df) == 2
    assert B.summary_line(B.live_summary(df, gesture)).startswith("2 windows: stationary 1, periodic 0, impact 1; 1/2 stationary")


def test_live_refuses_failed_replay_before_sending_live_command(monkeypatch, tmp_path):
    import pytest
    from aiot_motion.capture import CaptureError

    commands = []

    class Serial:
        def write(self, data):
            commands.append(data)

        def close(self):
            pass

    monkeypatch.setattr(B, "open_port", lambda _: Serial())
    monkeypatch.setattr(B, "_read_until", lambda *_: ["REPLAY STATUS FAIL"])
    with pytest.raises(CaptureError, match="live requires a passing replay"):
        B.live("test-port", 1, None, tmp_path)
    assert commands == [b"R"]
