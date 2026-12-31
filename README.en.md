# Accident Sentinel

**Second Prize, National Finals · AMD Cup, National 3D Digital Innovation Design Competition** · [中文](README.md) · [Setup guide](docs/setup.md)

**I developed Accident Sentinel independently.** I trained YOLOv8n, quantized the model to INT8, deployed it to the NPU, wrote the XIAO firmware and built the Flask map dashboard. I also integrated the hardware and software and tested the complete workflow.

> **What this repository contains**: the independently runnable alert dashboard (Flask + MQTT + SQLite + Leaflet map), which can be demoed end to end with simulated messages. The full competition project's architecture, training and deployment results are described below; training, model-conversion and on-device deployment code and model weights are not published here for third-party licensing reasons, and demo videos are withheld because they contain license plates and other private details.

An edge camera detects traffic collisions. A Seeed Studio XIAO ESP32C3 sends the alert first, then requests a snapshot for high-confidence detections. The dashboard joins both messages by `match_id` so the map can show an alert while the photo is still in transit.

```mermaid
flowchart LR
    C[Camera] --> G[Grove Vision AI V2]
    G <-->|I²C| X[XIAO ESP32C3]
    X -->|Wi-Fi| B[MQTT broker]
    B -->|Alerts and photos| F[Flask + Paho]
    F <--> D[(SQLite)]
    F -->|Socket.IO| L[Leaflet dashboard]
```

### Device decisions

The model classifies collisions as `moderate` or `severe`. The firmware selects the highest scoring detection. A confidence of at least 0.70 triggers a CRITICAL alert and a capture attempt. Scores from 0.50 up to 0.70 exclusive trigger a WARNING without a photo. Lower scores are discarded. Markers use configured coordinates with a small display offset. Connectivity loss can drop events.

### Experiment

YOLOv8n · RTX 3090 · 200 epochs · batch 32 · 640×640. The dataset contains 10,518 images, with 7,362 for training and 3,156 for validation.

| Validation epoch | Precision | Recall | mAP@50 | mAP@50–95 |
|---|---:|---:|---:|---:|
| 200 | 99.58% | 97.40% | 99.01% | 94.86% |

Independent test results and on-device accuracy after quantization remain unmeasured.

### Deployment

```mermaid
flowchart LR
    P[PyTorch] --> O[ONNX] --> S[TensorFlow SavedModel] --> I[INT8 TFLite] --> V[Arm Vela] --> G[Grove Vision AI V2]
```

The deployed model input is 192×192. The board runs inference and the XIAO reads detection results over I²C.

### Local demo

The map shows event markers by default. To enable Esri street tiles, verify service access and configure data credits as described in the [setup guide](docs/setup.md).

Start Mosquitto on localhost port 1883. From the repository root with Python 3.11 and PowerShell, run the following commands and visit [the dashboard](http://127.0.0.1:5000/). Use an isolated demo network and synthetic messages.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r dashboard/requirements.txt
.\.venv\Scripts\python dashboard/app.py
```

- **dashboard/** — [Service](dashboard/app.py), [data layer](dashboard/db.py), [environment variables](dashboard/.env.example), [map template](dashboard/templates/map.html)
- **docs/** — [Setup and simulated-message walkthrough](docs/setup.md), [third-party notices](docs/rights.md) (Chinese)

Model binaries, datasets, snapshots, databases and CAD files are not part of this public release. Project licensing awaits clearance. [License status](LICENSE) · [Exclusions](.gitignore)
