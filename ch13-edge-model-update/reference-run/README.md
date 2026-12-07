# Lab 13 reference run

One board cycle, 3 December 2026, original Nano 33 BLE Sense, `infer_nano 0.2.0`, macOS 15.6: `motion-v1` → `motion-v2` → `motion-v2-faulty` → `motion-v1`. Each `flash` was confirmed by typing `y`. The README screenshots come from this cycle.

| File | Content |
| :---- | :---- |
| `mlops-cycle-2026-12-03.txt` | Terminal contents of the four `release flash` runs and their `release status`, in order |
| `flash-motion-v1-20261203T162230Z.log` | Board output after the first upload of motion-v1 (model `458f18b5…`, arena 788 bytes): replay 8/8 OK |
| `flash-motion-v2-20261203T162445Z.log` | motion-v2 (model `58a26ac0…`, 2,752 bytes, arena 836 bytes): replay 8/8 OK |
| `flash-motion-v2-faulty-20261203T162528Z.log` | motion-v2-faulty: 6 windows with INT8 input codes off by 17 to 91 steps and output codes off by up to 23, same classes, `REPLAY STATUS FAIL` |
| `flash-motion-v1-20261203T162600Z.log` | motion-v1 restored: replay 8/8 OK |
| `device_state.json` | Final state: motion-v1 desired and confirmed |

After the cycle, the `motion-v1` headers were regenerated in the workspace and the firmware recompiled: `model_data.h`, `model_params.h`, `golden.h` and `infer_nano.ino.bin` were byte-identical (`cmp`) to those in `releases/motion-v1/`.
