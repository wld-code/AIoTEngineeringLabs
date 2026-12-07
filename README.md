![AIoT Engineering](./figures/banner.jpeg)

# AIoT Engineering

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)

Hands-on labs for building IoT systems and deploying TinyML models. Chapters 7–8 and 9–10 each share a lab.

This is the companion lab repository for *AIoT Engineering* by Walid Abdaoui, published by Elektor. Each lab includes runnable code: Docker stacks, firmware for real boards, and a step-by-step procedure with expected outputs. Read this page before starting any lab.

## Contents

- [Before you start: prerequisites](#before-you-start-prerequisites)
- [Startup tutorials](#startup-tutorials)
- [Technology deep-dives](#technology-deep-dives)
- [Labs 1 to 13](#labs-1-to-13)
- [Motion pipeline hand-offs](#motion-pipeline-hand-offs)
- [Conventions](#conventions)
- [Something is wrong](#something-is-wrong)
- [License](#license)

Open each lab README for the procedure. Run the five motion labs from the shared `tinyml-motion/` workspace so that each step can find the outputs of the previous one.

## Before you start: prerequisites

Install the tools for the lab you plan to run. The Docker stacks, ESP32-S3 exercises and Nano motion pipeline have separate requirements.

**[See the full prerequisites and per-lab hardware/software list →](./docs/prerequisites.md)**

## Startup tutorials

Seven step-by-step tutorials, each covering Windows, macOS, and Linux. Do the ones your path through the labs needs, the [prerequisites page](./docs/prerequisites.md) tells you which.

| # | Tutorial | Covers |
| :---- | :---- | :---- |
| T1 | [Docker startup](./tutorials/docker-startup.md) | Docker Desktop (Windows/macOS) or Docker Engine plus Compose v2 (Linux). Verifying the install. Which shell to use on Windows. |
| T2 | [ESP32-S3 startup](./tutorials/esp32-s3-startup.md) | Driver and port detection, PlatformIO install, first flash. The fast path onto the chip. |
| T3 | [FreeRTOS for ESP32-S3 startup](./tutorials/freertos-esp32-s3-startup.md) | Installing raw ESP-IDF, the toolchain PlatformIO hides. What FreeRTOS actually gives you. Building and flashing with `idf.py`. |
| T4 | [Raspberry Pi startup](./tutorials/raspberrypi-startup.md) | Imaging the SD card headless, first SSH login, installing Docker on the Pi. |
| T5 | [Arduino Nano 33 BLE startup](./tutorials/arduino-nano33ble-startup.md) | Arduino IDE 2.x, the Mbed OS Nano board package, first upload, verifying the onboard IMU. |
| T6 | [Node-RED startup](./tutorials/nodered-startup.md) | Flows, nodes and Deploy explained, running Node-RED in Docker versus natively on the host, the Node-RED Dashboard, and a real config-node bug worth knowing about. |
| T7 | [Jetson Nano startup](./tutorials/jetson-nano-startup.md) | Flashing the SD card image, first boot with a monitor, SSH in, verifying the GPU with `tegrastats`/`jtop`, Docker with GPU passthrough. |

## Technology deep-dives

Not a per-OS startup guide, but a technical explainer for a technology used across the labs: how it works internally, its schemas, and the commands to operate it.

| Tutorial | Covers |
| :---- | :---- |
| [Data Processing Technologies](./tutorials/data-processing-technologies.md) | Redpanda: the Kafka wire protocol, partitions and Raft-based replication, the produce/fetch path, record schemas, and the `rpk` command reference. TimescaleDB: hypertables, chunks, retention, compression, and continuous aggregates. Used in Lab 6. |

## Labs 1 to 13

Follow the lab READMEs in order for the motion pipeline. The audio dataset exercise remains available as a separate Lab 7 exercise.

| Lab | Chapter | What you build | Folder |
| :--- | :--- | :--- | :--- |
| 1 | Chapter 1: IoT Platforms | Simulate IoT devices publishing MQTT telemetry, process the stream with Node-RED, store the latest state in Redis, and visualize it live with Streamlit. | [ch01-mosquitto-nodered/](./ch01-mosquitto-nodered/README.md) |
| 2 | Chapter 2: Hardware and Firmware | Run the same workload on a real ESP32-S3 using a polling super-loop and FreeRTOS, then measure how task priorities affect worst-case latency. | [ch02-rtos-latency/](./ch02-rtos-latency/README.md) |
| 3 | Chapter 3: Connectivity | Measure the real network cost of the same telemetry message over MQTT and HTTP, with and without TLS, using packet captures. | [ch03-mqtt-vs-http-cost/](./ch03-mqtt-vs-http-cost/README.md) |
| 4 | Chapter 4: IoT Security | Build a two-level PKI from scratch, issue a certificate to each device, establish mutual TLS, and test what happens when identity or authorization rules are broken. | [ch04-pki-security/](./ch04-pki-security/README.md) |
| 5 | Chapter 5: Edge Computing & Digital Twins | Build a Device Twin and close the loop between the platform's desired state and the device's reported state. | [ch05-edge-device-twin/](./ch05-edge-device-twin/README.md) |
| 6 | Chapter 6: AIoT Data-Intensive Systems | Stream real IMU measurements from an Arduino Nano 33 BLE Sense through USB and Node-RED into an event pipeline and TimescaleDB, then observe the data live. | [ch06-imu-streaming/](./ch06-imu-streaming/README.md) |
| 7–8 | Understanding and Preparing Sensor Data, Signal Processing and Feature Extraction | Check accelerometer captures, cut 256-sample windows and export four features per window. | [Lab 7–8](./ch07-08-acceleration-features/README.md) |
| 9–10 | Machine Learning Fundamentals, Building and Evaluating TinyML Models | Split by session, compare models and export a trained FP32 classifier with its preprocessing. | [Lab 9–10](./ch09-10-motion-classifier/README.md) |
| 11 | TinyML Runtimes and Model Optimization | Convert the classifier to INT8, compare predictions and generate firmware headers with golden vectors. | [Lab 11](./ch11-int8-quantization/README.md) |
| 12 | Embedded Inference and Deployment | Compile for the Nano 33 BLE Sense, replay the golden vectors and classify gestures live. | [Lab 12](./ch12-nano-deployment/README.md) |
| 13 | Edge MLOps | Package versions, validate digests, verify an update over USB and restore a previous release. | [Lab 13](./ch13-edge-model-update/README.md) |

**Additional Lab 7 exercise.** Explore and prepare an audio dataset. [Audio dataset EDA](./ch07-eda-dataset-preparation/README.md)

### Motion pipeline hand-offs

The five motion labs use one workspace. Keep the recordings and model artifacts from one dataset run together; Lab 11 checks that its inputs match the Lab 9–10 selection.

| Lab | Main result | Used by |
| :--- | :--- | :--- |
| 7–8 | `results/lab07-08/features.csv`, quality report and source recordings | 9–10 and 11 |
| 9–10 | `artifacts/architecture-study/selection.json` and the selected FP32 model | 11 |
| 11 | INT8 model, release manifest, firmware headers and eight golden vectors | 12 and 13 |
| 12 | Compiled firmware, replay result and live board logs | 13 |
| 13 | Versioned release packages, flash logs and confirmed board state | Recovery and future updates |

**Validation status:** the redesigned end-to-end sequence was run on macOS 15.6 (Apple Silicon) with an original Nano 33 BLE Sense. Capture, replay, live inference and USB update/rollback were observed on that board. Nano Rev2 firmware compiled, but the redesigned sequence has not yet been rerun on Rev2, Windows or Linux. See the [validation log](./tinyml-motion/docs/VALIDATION.md) for evidence and dates.

### Start the motion pipeline

From the repository root, set up the shared workspace once.

```sh
cd tinyml-motion
./scripts/setup.sh
```

With the supplied recordings, Labs 7–8 through 11 run without a board. Use an original Nano 33 BLE Sense or a Rev2 for on-device work in Labs 12 and 13. The reference runs used the original board. [Workspace and installation](./tinyml-motion/README.md) · [Validation records](./tinyml-motion/docs/VALIDATION.md)


## Conventions

The numbered lab folders contain procedures and reference material. Use the commands in each README to run its checks. The motion workspace contains the shared firmware, notebooks, dataset and tests.

Numbers in this book are stated precisely on purpose. A lab's README prints a real measurement, not an illustrative round number, and says so when a number is from one run on one machine rather than a specification.

## Something is wrong

Every lab ships mistakes eventually. Found one? [Open an issue](https://github.com/wld-code/AIoTEngineeringLabs/issues) on this repository.

## License

[MIT](./LICENSE).
