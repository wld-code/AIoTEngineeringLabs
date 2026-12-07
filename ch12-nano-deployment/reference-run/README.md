# Lab 12 reference run

Serial logs of `infer_nano 0.2.0` on an original Nano 33 BLE Sense (LSM9DS1), macOS 15.6, 3 December 2026. Model `motion-v1`, 2,136 bytes, SHA-256 `458f18b5d557253d9706be1cba0fa1bd954f7a0f6e3dd798a70e57a298c8c2b0`, the one Lab 11 produced. Each file is what `python -m aiot_motion.board` saved: a first `# host_utc=` line, then the lines exactly as the board printed them.

| File | Command | Content |
| :---- | :---- | :---- |
| `replay-2026-12-03.txt` | `board replay` | Header (arena 788 of 4,096 bytes) and replay: 8/8 OK, 0 LSB |
| `live-stationary-2026-12-03.txt` | `board live --gesture stationary` | 20 s, board left flat: 16/17 `stationary`; the first window (rms 0.0028 g) is `impact (uncertain)` |
| `live-periodic-2026-12-03.txt` | `board live --gesture periodic` | 20 s of sliding: 17/17 `periodic`, mean best score 0.98 |
| `live-impact-2026-12-03.txt` | `board live --gesture impact` | 20 s of tapping: 17/17 `impact`, 4 `uncertain`, mean best score 0.66 |
| `arena-512-2026-12-03.txt` | `board replay` on a copy of the sketch with `kArenaSize = 512` | `ERROR init=AllocateTensors`, no replay |

The gestures were made by a person; the commands were run from `tinyml-motion`. The real firmware was uploaded again after the 512-byte test, and its replay gave 8/8 OK.

Summarize the live logs without the board:

```sh
uv run python -m aiot_motion.board summary ../ch12-nano-deployment/reference-run/live-*.txt
```
