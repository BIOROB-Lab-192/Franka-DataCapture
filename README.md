# Franka-DataCapture

A multi-sensor data capture framework for human-robot interaction experiments. This system integrates a **Franka Research 3** robot with **fNIRS**, **EMG**, **Intel RealSense** hand tracking, a **webcam**, and a **facial expression classifier** — all synchronized to a single CSV timeline with user-triggered markers.

---

## Table of Contents

- [Overview](#overview)
- [Hardware Requirements](#hardware-requirements)
- [Software Dependencies](#software-dependencies)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
  - [1. Start the EMG Trigger Server (remote machine)](#1-start-the-emg-trigger-server-remote-machine)
  - [2. Configure and Run](#2-configure-and-run)
  - [3. Marker System](#3-marker-system)
- [Output](#output)
- [Project Structure](#project-structure)
- [Sensor Details](#sensor-details)
  - [Franka Robot (`source/robot.py`)](#franka-robot-sourcerobotpy)
  - [fNIRS (`source/fNIRS.py`)](#fnirs-sourcefnirspy)
  - [EMG (`source/EMG.py`)](#emg-sourceemgpy)
  - [Hand Tracking (`source/hand_tracking.py`)](#hand-tracking-sourcehand_trackingpy)
  - [Webcam (`source/webcam.py`)](#webcam-sourcewebcampy)
  - [Facial Expression (`source/expression.py`)](#facial-expression-sourceexpressionpy)
- [Data Flow](#data-flow)
- [Notes & Caveats](#notes--caveats)

---

## Overview

At its core, `Franka-DataCapture` is an **asynchronous sensor fusion pipeline**. Each sensor implements a `read()` method that returns a standardised dictionary with a timestamp, data payload, and source name. An `AsyncDataCapture` loop polls these sensors continuously, merges their readings into rows aligned to a configurable time window (default 10 ms), and writes them to a CSV file.

A **marker protocol** lets the experimenter send numbered event markers (via Enter key presses) to both the EMG trigger server and the fNIRS LSL stream, alternating between active markers and rest (`0`) markers.

---

## Hardware Requirements

| Component                | Details                                                              |
| ------------------------ | -------------------------------------------------------------------- |
| **Franka Research 3**    | Robotic arm with `libfranka` / `pylibfranka` driver.                |
| **NIRx fNIRS device**    | Accessed via **Lab Streaming Layer (LSL)** through `pylsl`.          |
| **EMG sensor**           | Any sensor whose data can be triggered via a TCP command. The framework sends markers to a separate machine running `simple_click_server.py` (which presses F5). |
| **Intel RealSense D4xx** | Depth camera used for hand landmark tracking. Requires the `realsense_mediapipe_tracking` library (Linux only). |
| **USB Webcam**           | Standard webcam (any resolution up to 1920×1080 supported).          |

---

## Software Dependencies

- **Python = 3.12**
- See [`pyproject.toml`](pyproject.toml) for the core dependencies:

| Package        | Version   | Purpose                                 |
| -------------- | --------- | --------------------------------------- |
| `pylsl`        | ≥ 1.17.6  | Lab Streaming Layer for fNIRS markers   |
| `torch`        | ≥ 2.10.0  | PyTorch — expression model inference     |
| `torchvision`  | ≥ 0.25.0  | Image transforms for the expression model |
| `vidgear`      | ≥ 0.3.4   | High-performance video capture + encoding |

### Additional requirements (install manually)

| Library                          | Why                                       |
| -------------------------------- | ----------------------------------------- |
| `realsense_mediapipe_tracking`   | RealSense + MediaPipe hand tracking (**Linux only**) |
| `pyautogui`                      | Used by `simple_click_server.py` to press F5 |
| `opencv-python`                  | Face detection (Haar cascade) and video frame manipulation |
| `pylibfranka`                    | Franka robot control and state reading    |

> **Note on `realsense_mediapipe_tracking`:** This is a Linux-only library and is **not** published on PyPI. It must be installed separately (e.g. from a private repository or a local wheel). On non-Linux systems the hand tracking sensor will fail — see [Notes & Caveats](#notes--caveats).

---

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/your-org/Franka-DataCapture.git
cd Franka-DataCapture

# 2. (Recommended) Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Install core dependencies
#    Using uv (fast package manager — install via `pip install uv` if needed):
uv sync

#    Or using pip:
pip install -e .

# 4. Install additional system-level libraries:
#    - realsense_mediapipe_tracking (Linux only, see above)
#    - pylibfranka (from the Franka ROS / libfranka ecosystem)
```

---

## Configuration

Create a `config_file.py` in the project root (it is gitignored). Use this template:

```python
# config_file.py

# ---- Network ----
hostname = "192.168.1.100"          # Franka robot IP
emg_ip   = "192.168.1.101"          # EMG trigger server IP (remote machine)
emg_port = 5555

# ---- Output ----
output_dir  = "output"              # parent output directory
save_dir    = "test"                # sub-directory name (will be created)
identity    = "person"              # participant / session identifier
vid_out     = "test_vid.mp4"        # output video filename

# ---- Model Paths ----
model_path  = "happy-nothappy_export.pt2"   # torch.export'd expression model

# ---- Capture Options ----
tick_rate   = 0.01                  # batch duration in seconds (default 10 ms)
```

> ⚠️ **IMPORTANT:** The output directory structure is created **only once** per run. If `save_dir` already exists, `main.py` will raise a `FileExistsError`. Delete or rename the old directory before re-running to avoid data being accidentally overwritten.

---

## Usage

### 1. Set up the EMG Recording Machine (Delsys Trigno + EMGworks)

The **Delsys Trigno EMG sensors** connect to a dedicated acquisition machine (e.g. a Windows laptop running the Delsys **EMGworks** software). This machine is separate from the one running `main.py`.

On the EMG machine:

1. **Connect the Delsys Trigno sensors** and open **EMGworks** (or your EMG acquisition software).
2. **Configure EMGworks** to use a keyboard shortcut (the **F5 key**) as an event marker input. This is typically done in EMGworks by:
   - Going to the *Signal* or *Trigger* settings.
   - Assigning the **F5** key to insert a marker/annotation into the EMG data stream.
3. **Note the IP address** of the EMG machine — you'll need it for the next steps.

### 2. Start the EMG Trigger Server (on the EMG machine)

Still on the EMG machine, open a terminal and run:

```bash
python utils/simple_click_server.py
```

Before running, edit the script to set the correct IP and port for your network:
```python
# At the bottom of simple_click_server.py:
start_server(host="0.0.0.0", port=5566)
```

- ``host="0.0.0.0"`` makes the server listen on all network interfaces.
- ``port`` must match the ``emg_port`` in your ``config_file.py`` (default ``5566``).

Once running, the server waits for an incoming TCP connection and presses **F5** every time it receives data.

> **Important:** Leave this terminal open — the server must be running before you start ``main.py``.

### 3. Configure the Main Machine's ``config_file.py``

On the main recording machine, set ``emg_ip`` to the IP address of the EMG machine:

```python
# config_file.py
emg_ip   = "192.168.1.100"    # IP of the EMG machine (the one running simple_click_server.py)
emg_port = 5566               # Must match simple_click_server.py's port
```

### 4. Run the Main Capture

```bash
# Activate your environment (if not already)
source .venv/bin/activate

# Run the main capture script
python main.py
```

The program will:
1. Connect to the Franka robot.
2. Start the fNIRS LSL outlet.
3. Connect to the remote EMG trigger server.
4. Launch the RealSense hand tracking in a separate process.
5. Initialise the webcam and expression model.
6. Prompt you to press **Enter** to send markers.

### 5. Marker System

The marker protocol is designed for **event-related** experimental designs:

1. **Press Enter** → sends an **active marker** (1, 2, 3, …) to both the EMG server (via TCP) and the fNIRS LSL stream.
2. **Press Enter again** → sends a **rest marker** (`0`).
3. **Repeat** — the system alternates between active and rest markers indefinitely.
4. Type `quit` and press Enter to stop gracefully.

**CSV representation:** The `fnirs_epoch` column records the last marker value sent, so every CSV row is labelled with the marker that was active at that moment.

> **Tip:** Because the marker value persists until a new marker is sent, all data rows collected between markers share the same marker value — making epoch alignment straightforward.

---

## Output

All output is written under the directory configured in `config_file.py`:

```
output/
└── <save_dir>/
    ├── <identity>.csv          # Merged sensor data (one row per tick)
    └── <vid_out>               # Webcam recording with overlaid timestamps
```

### CSV columns

The CSV header is dynamically built from the sensor list. A typical file looks like:

| timestamp | Franka_ee | Franka_q | Franka_dq | Franka_tau_J | fnirs_epoch | expression_happy_index | hand_landmarks_mark_0 | hand_landmarks_mark_1 | … | hand_landmarks_mark_20 |
| --------- | --------- | -------- | --------- | ------------ | ----------- | ---------------------- | --------------------- | --------------------- | - | ---------------------- |

Each column is named `<sensor_name>_<field_name>` except for scalar values which use the sensor name directly.

---

## Project Structure

```
Franka-DataCapture/
├── main.py                 # Entry point — initialises sensors, runs async loop, handles markers
├── data_capture.py         # AsyncDataCapture — polls sensors, merges rows in batches, writes CSV
├── config_file.py          # 🔒 User-editable configuration (gitignored)
├── pyproject.toml          # Python package metadata and dependencies
├── source/
│   ├── EMG.py              # TCP client — sends markers to simple_click_server, reads placeholder data
│   ├── expression.py       # Facial expression classifier (PyTorch, Haar cascade face detection)
│   ├── fNIRS.py            # fNIRS LSL marker stream (pylsl StreamOutlet)
│   ├── hand_tracking.py    # RealSense + MediaPipe hand landmarks (21 keypoints via multiprocessing)
│   ├── robot.py            # Franka torque control + state reading (multiprocessing)
│   └── webcam.py           # Webcam recording with timestamp overlay (vidgear)
└── utils/
    ├── CSV_writer.py        # Buffered CSV DictWriter with flush on every row
    ├── output_meta.py       # Creates output directories and files
    ├── simple_click_server.py # TCP server — receives messages, presses F5 (runs on EMG machine)
    └── epochs.py            # 📝 Unfinished — planned epoch marker writer
```

---

## Sensor Details

### Franka Robot (`source/robot.py`)

- **Interface:** `pylibfranka`
- **Mode:** Joint torque control (zero-torque mode — the arm remains compliant).
- **Data:** End-effector pose (`O_T_EE`, 16 elements), joint positions (`q`, 7), joint velocities (`dq`, 7), joint torques (`tau_J`, 7).
- **Process:** Runs in a separate `multiprocessing.Process` to avoid blocking the async loop.
- **CSV columns:** `Franka_ee`, `Franka_q`, `Franka_dq`, `Franka_tau_J`.

### fNIRS (`source/fNIRS.py`)

- **Interface:** `pylsl`
- **Stream:** Creates an LSL `StreamOutlet` named `"Trigger"` with a single `int32` channel.
- **Data:** Returns the last marker sent via `send_markers()`. Defaults to `0` if no marker has been sent yet.
- **CSV column:** `fnirs_epoch`.

### EMG (`source/EMG.py`)

- **Interface:** TCP socket
- **Data:** Currently returns **random placeholder** values (`node1`, `node2`, `node3`). Replace the `read()` method to integrate real EMG hardware.
- **Marker delivery:** The `send()` method writes the marker integer to the TCP socket (consumed by `simple_click_server.py` on the remote machine).
- **CSV columns:** `emg_node1`, `emg_node2`, `emg_node3`.

### Hand Tracking (`source/hand_tracking.py`)

- **Hardware:** Intel RealSense D4xx series
- **Library:** `realsense_mediapipe_tracking` (Linux only)
- **Data:** 21 hand landmarks, each as an `(x, y, z)` tuple (in metres).
- **Fallback:** If no landmarks are available (or the library is missing), all 21 landmarks are set to `(NaN, NaN, NaN)`.
- **Process:** Runs RealSense capture + MediaPipe inference in a separate `multiprocessing.Process`.
- **CSV columns:** `hand_landmarks_mark_0` … `hand_landmarks_mark_20` (21 columns).

### Webcam (`source/webcam.py`)

- **Library:** `vidgear` (`CamGear` for capture, `WriteGear` for H.264 encoding).
- **Recording:** Saves video to `<output_dir>/<save_dir>/<vid_out>` with Unix timestamp and local datetime overlaid on every frame.
- **Frame sharing:** Each captured frame is also pushed into an `asyncio.Queue` (maxsize=1) for consumption by the expression sensor.
- **Resolution:** Default 1920×1080 at 30 FPS (configurable in the `Camera` constructor).

### Facial Expression (`source/expression.py`)

- **Model:** A pre-trained PyTorch model exported via `torch.export` (expects a 100×100 RGB input).
- **Face detection:** OpenCV Haar cascade (`haarcascade_frontalface_default.xml`).
- **Output:**
  - `-1` → no face detected (or no frame available)
  - `0` → not happy
  - `1` → happy
- **Frame source:** Reads frames from the same `asyncio.Queue` that the webcam populates. Classifies at ~5 Hz (200 ms sleep between reads).
- **CSV column:** `expression_happy_index`.

---

## Data Flow

```
┌───────────────────────────────────────────────────────────┐
│                        main.py                            │
│  ┌─────────────┐   ┌──────────────────────────────┐       │
│  │  Sensor      │   │  AsyncDataCapture            │       │
│  │  Initialise  │   │  ┌──────────────────────┐    │       │
│  │  ┌─────┐     │   │  │ _sensor_loop(s)      │    │       │
│  │  │Franka│─────┼───┼─→│ polls sensor.read() │    │       │
│  │  │fNIRS │     │   │  │ puts into Queue      │    │       │
│  │  │EMG   │     │   │  └──────────┬───────────┘    │       │
│  │  │Hand  │     │   │  ┌──────────┴───────────┐    │       │
│  │  │Cam   │     │   │  │ _writer_loop()        │    │  CSV  │
│  │  │Expr. │     │   │  │ merges readings by    ├────→ rows │
│  │  └─────┘     │   │  │ batch_duration window  │    │       │
│  │              │   │  └──────────────────────┘    │       │
│  │  ┌─────────┐ │   └──────────────────────────────┘       │
│  │  │ Markers │ │                                         │
│  │  │ Enter → │─┼──→ EMG.send() + fNIRS.send_markers()   │
│  │  │ Quit    │ │                                         │
│  │  └─────────┘ │                                         │
│  └──────────────┘                                         │
│                                                           │
│  ┌─────────────────────────────────────────────┐           │
│  │ process_frames()                            │           │
│  │  Cam.get_and_write() → video file           │           │
│  │  frame_queue.put() → expression.read()     │           │
│  └─────────────────────────────────────────────┘           │
└───────────────────────────────────────────────────────────┘
```

---

## Notes & Caveats

- **Linux requirement for hand tracking:** The `realsense_mediapipe_tracking` library only works on Linux. On macOS or Windows the `HandSensor` process will fail to import. You can either disable the hand sensor in `main.py` or the fallback mechanism (all `NaN` landmarks) will handle the failure gracefully.
- **Output directory already exists:** `main.py` calls `output_meta.make_directory()` which uses `exist_ok=False` — it will crash if the `save_dir` already exists. This is intentional to prevent accidental data overwrites.
- **`epochs.py` is unfinished:** The `EpochWriter` class exists but is not wired into the main loop. It was intended to write a separate epoch log alongside the main CSV.
- **Graceful shutdown:** Pressing `Ctrl+C` triggers a graceful shutdown — all processes are terminated, sensors stopped, the CSV file closed, and the video writer released.
- **Franka in zero-torque mode:** The robot runs in gravity-compensated zero-torque mode (`Torques([0.0]*7)`), meaning the arm is compliant and can be moved freely. The code does **not** enforce any safety limits — ensure the robot's collision behaviour thresholds are appropriate for your setup.
