![An Arduino Nano 33 BLE Sense and a Seeed Studio XIAO ESP32-S3, two of the boards these labs run on](../figures/banner.jpeg)

# Prerequisites

What to install before starting a lab, and what hardware each one needs. Come back to this page whenever a lab's README points you here. The OS list describes the intended setup; current validation status is recorded separately in the [motion workspace validation log](../tinyml-motion/docs/VALIDATION.md).

## Software, at a glance

| Requirement | Needed for | Install |
| :---- | :---- | :---- |
| **Docker** with **Compose v2** | Labs 1, 3, 4, 5 and 6 | [Tutorial T1: Docker startup](../tutorials/docker-startup.md) |
| **Python 3** | Lab 1 (device simulator), Lab 3 (test runner, no extra packages needed) | Bundled with the Docker tutorial's OS steps, or install separately |
| **Node.js 22.9+** | Lab 6 (Node-RED runs natively on the host there, not in Docker) | [Tutorial T6: Node-RED startup](../tutorials/nodered-startup.md) |
| **OpenSSL** and **`mosquitto-clients`** | Lab 4 | `brew install mosquitto` (macOS). `apt install mosquitto-clients` (Debian/Ubuntu). See Lab 4's own README for Windows. |
| **ESP32-S3 board** and **PlatformIO** | Lab 2 | [Tutorial T2: ESP32-S3 startup](../tutorials/esp32-s3-startup.md) |
| **FreeRTOS / ESP-IDF** (optional, direct path) | Lab 2's raw `idf.py` alternative | [Tutorial T3: FreeRTOS for ESP32-S3 startup](../tutorials/freertos-esp32-s3-startup.md) |
| **Raspberry Pi** | Optional container host. | [Tutorial T4: Raspberry Pi startup](../tutorials/raspberrypi-startup.md) |
| **Arduino Nano 33 BLE Sense** | Original revision for Lab 6. Either Sense revision for motion capture and deployment. | [Tutorial T5: Arduino Nano 33 BLE startup](../tutorials/arduino-nano33ble-startup.md) |
| **Jetson Nano** (optional) | Not required by any numbered lab. One of Chapter 2's four core platforms, for GPU-accelerated vision work you extend yourself. | [Tutorial T7: Jetson Nano startup](../tutorials/jetson-nano-startup.md) |

No lab in Part I requires more than a laptop plus Docker, and for Lab 2 only, one ESP32-S3 board.

## Hardware and software per lab

| Lab | Hardware / software required | OS required |
| :---- | :---- | :---- |
| 1 | Docker, Compose v2, Python 3 | Windows (via WSL2), macOS, Linux |
| 2 | ESP32-S3 board, USB-C cable, PlatformIO (or ESP-IDF) | Windows, macOS, Linux |
| 3 | Docker, Compose v2 | Windows (via WSL2), macOS, Linux |
| 4 | Docker, Compose v2, OpenSSL, `mosquitto-clients` | Windows (via WSL2), macOS, Linux |
| 5 | Docker, Compose v2 | Windows (via WSL2), macOS, Linux |
| 6 | Docker, Compose v2, Node.js 22.9+, Arduino Nano 33 BLE Sense (required, streamed over USB serial) | Windows (via WSL2), macOS, Linux |
| 7–8 | git, uv, 3 GB of disk, optional Nano 33 BLE Sense with a USB data cable | macOS redesigned workflow validated; Windows (Git Bash) and Linux revalidation pending |
| 9–10, 11 | Same motion workspace. A C++ compiler for the Lab 11 parity test | macOS redesigned workflow validated; Windows (Git Bash) and Linux revalidation pending |
| 12, 13 | Same motion workspace and a Nano 33 BLE Sense (original or Rev2) with a USB data cable | macOS and original Nano redesigned workflow validated; Rev2, Windows (Git Bash) and Linux revalidation pending |
| Additional Lab 7 audio exercise | See the [audio EDA lab](../ch07-eda-dataset-preparation/README.md) for capture and notebook requirements | See the lab README |

All software used across the labs is open source. Every Dockerfile, `requirements.txt`, and `platformio.ini` ships in this repository.

## A note for Windows readers

Use WSL2 Ubuntu for the Docker-based labs and Git Bash for the five motion labs. Tutorial T1 covers Docker Desktop and WSL integration. The motion installation guide covers the pinned Python and Arduino toolchains. [Motion installation](../tinyml-motion/docs/INSTALLATION.md)

## Running more than one lab's stack at once

Do not. Labs 1, 3, 4, and 5 each bring up their own Mosquitto broker, and several reuse the same host ports (`1883`, `1880`). Before switching labs, stop the one you were just in:

```sh
docker compose down
```

Each lab's own troubleshooting table repeats this for the specific ports it binds, in case you hit a conflict.

## What you actually need to know

You need Docker for the Compose exercises, the ESP32-S3 toolchain for Lab 2, and the pinned motion workspace for Labs 7–8 through 13. Each lab README gives the commands and checks for its own procedure.
