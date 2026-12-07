# Reference dataset `motion-nano-v1`

These are **real measurements** from the accelerometer of an **original** Nano 33 BLE Sense (LSM9DS1), recorded on 23 November 2026 with the `imu_capture` firmware 0.1.0 and the capture tool of this workspace, on macOS 15.6.

They let you do Labs 9–10 to 13 **without a board**, or compare your own recordings with those of the reference board.

```sh
uv run python -m aiot_motion.build_features --data datasets/motion-nano-v1
uv run python -m aiot_motion.train_motion --test-session s05
```

## Content

- 5 sessions (`s01` to `s05`) × 3 gestures (`stationary`, `periodic`, `impact`) × 20 s ≈ 2,315 samples per file, at 116.2 Hz measured.
- All 15 recordings passed the quality check: no gap, no sequence break, no saturation.
- `manifest.csv`: one recording per row (format in [`docs/DATA_CONTRACT.md`](../../docs/DATA_CONTRACT.md)).
- `raw/<session>/<id>.csv`: `seq,t_us,ax_g,ay_g,az_g`.
- `raw/<session>/<id>.json`: the metadata and the full quality check. The `board_id` field is a truncated digest of the board serial number, which identifies no person.

## Protocol actually followed

One person, one board, one table. Between two sessions, the board was moved and turned a quarter turn. For `periodic` and `impact`, the gesture started about 4 s before the recording.

| Session | Particular instruction | Observation |
| :---- | :---- | :---- |
| s01–s02 | standard instruction | — |
| s03 | standard instruction | taps about 10 times stronger than in the other sessions |
| s04 | "slow" sliding, "strong" taps | sliding stayed near 0.9 Hz; taps weaker than in s03 |
| s05 | "fast" sliding, "medium" taps | **test session** of Lab 9–10 (sliding near 1.4 Hz) |

## Limits

The conditions are unique: one person, one table, one original board. This dataset says nothing about generalization to other people, other surfaces or a Rev2.

The recordings are kept byte for byte as captured. Two consequences:

- In the JSON files, `firmware` reads `imu_capture`: the version number, separated by a space in the board's answer, was cut off. The real version is 0.1.0.
- The `protocol` field of the JSON files keeps the instruction in French, as it was displayed during the capture. For `stationary` and `impact` it matches the current instruction. For `periodic` it reads "slide the board from left to right, steadily (about one round trip per second), without turning it". The current tool says "along the cable (x axis)" instead, which removes the ambiguity about the direction. The recordings show the oscillation on the x axis, the axis the features use.

## License

CC BY 4.0, like the other teaching material of these labs.
