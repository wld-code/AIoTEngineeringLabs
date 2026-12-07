# Installation

The setup creates a local virtual environment and installs the pinned Arduino toolchain inside `tinyml-motion/`. uv keeps its download cache and any Python interpreter it fetches in its own directories.

| Folder | Content | Size |
| :---- | :---- | :---- |
| `.venv/` | Python 3.12 and the locked libraries (TensorFlow, NumPy, SciPy...) | about 1.5 GB |
| `.arduino/` | Arduino CLI 1.5.1, Mbed OS Nano core 4.6.0, ARM compiler, libraries | about 0.9 GB |

Plan for **3 GB of free disk** and an Internet connection. After that, everything works offline. To start from scratch, delete these two folders and run `./scripts/setup.sh` again.

## 1. Base tools

You need `git` and the Python manager [uv](https://docs.astral.sh/uv/).

**macOS**

```sh
xcode-select --install      # git; ignore the error if it is already installed
brew install uv             # Homebrew: https://brew.sh
```

**Linux (Debian, Ubuntu)**

```sh
sudo apt install git curl g++
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Windows 10 or 11**

1. Install [Git for Windows](https://git-scm.com/download/win). It provides **Git Bash**: run every lab command in Git Bash, not in PowerShell.
2. Install uv, in PowerShell:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

3. Install a recent [Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). Without it, TensorFlow does not load (`DLL load failed`).

**Check:** `git --version` and `uv --version` both print a version.

## 2. Install everything

```sh
cd tinyml-motion
./scripts/setup.sh
```

The script:

1. downloads Arduino CLI 1.5.1 and **stops if its SHA-256 digest is not the expected one**;
2. installs the `arduino:mbed_nano@4.6.0` core and the libraries of both IMUs;
3. fetches `Arduino_TensorFlowLite` at its pinned commit;
4. creates `.venv/` with `uv sync --frozen`, using the versions in `uv.lock`.

**Expected output (end):**

```text
=== Summary
ID                Installed Latest Name
arduino:mbed_nano 4.6.0     4.6.0  Arduino Mbed OS Nano Boards

Name                   Installed     Available    Location Description
Arduino_BMI270_BMM150  1.2.4         -            user     -
Arduino_LSM9DS1        1.1.1         -            user     -
Arduino_TensorFlowLite 2.4.0-ALPHA   -            user     -

Python 3.12.7 | TensorFlow 2.21.0 | NumPy 2.5.5
```

**Check:**

```sh
uv run pytest -q
```

On a fresh clone, pytest skips the tests that require the trained model or generated golden vectors. Run the suite again after Lab 11 to include those checks.

> Do not `pip install` into the system Python: `uv run` always uses the Python of this folder.

## Arduino IDE 2 (optional)

The labs use the scripts of this folder, whose versions are pinned. You can also open `firmware/imu_capture/imu_capture.ino` or `firmware/infer_nano/infer_nano.ino` in [Arduino IDE 2](https://www.arduino.cc/en/software). Install the same core and library versions as in `config/versions.lock`, and add `Arduino_TensorFlowLite` from its repository at the pinned commit. For a Rev2 board, uncomment `#define NANO_REV2` at the top of the sketch. The IDE uses its own folders, not the ones of this workspace.

## Troubleshooting

| Problem | Fix |
| :---- | :---- |
| `uv: command not found` | Open a new terminal after installing uv |
| Windows: `printf: '': not a valid identifier` | The clone was made with CRLF line endings: clone again, `.gitattributes` forces LF |
| Windows: `DLL load failed while importing _pywrap_tensorflow_internal` | Install a recent Visual C++ Redistributable x64 |
| Windows: compilation fails with `exit status 0xc0000142` | A one-off Windows process start failure: run the same command again |
| `No space left on device` | Free 3 GB |
| Linux: serial port `permission denied` | Add yourself to the `dialout` group (`sudo usermod -aG dialout $USER`), then log in again; never `chmod 777` |

## Pinned versions

| Component | Version | File |
| :---- | :---- | :---- |
| Arduino CLI | 1.5.1 (SHA-256 checked) | `config/versions.lock` |
| Core | `arduino:mbed_nano@4.6.0` | `config/versions.lock` |
| Arduino_LSM9DS1 / Arduino_BMI270_BMM150 | 1.1.1 / 1.2.4 | `config/versions.lock` |
| Arduino_TensorFlowLite | commit `7948b85e` (official repository) | `config/versions.lock` |
| Python | 3.12 | `.python-version` |
| TensorFlow / NumPy | 2.21.0 / 2.5.5 | `uv.lock` |

**Why Python 3.12?** TensorFlow 2.21 ships packages only for Python 3.10 to 3.13, and NumPy 2.5 needs at least 3.12.
