# Face Detection / Attendance System

Automates employee/student attendance tracking using webcam face recognition.
Register a person once (a reference photo), and the system recognizes them from
the live camera feed and logs a single attendance entry per day — no manual
sign-in sheets, no proxy attendance.

Built on `deepface` (ArcFace embedding model) for high-accuracy recognition,
not just detection, and OpenCV for camera access and annotation.

---

## Features

- **Register** a person from a live webcam photo (saved under their name).
- **Recognize** known faces from the webcam or a static test image.
- **Log attendance** once per person per day (deduplicated via CSV).
- **Unknown faces** are flagged in the UI but never logged.
- **Cached encodings** — reference photos are encoded once, then reused until
  the `data/known_faces/` folder changes.
- CLI-only, local storage (CSV), no cloud dependency.

---

## Folder structure

```
4.8_Face_Detection_Attendance_System/
├── data/
│   ├── known_faces/            # one reference photo per person (filename = name)
│   └── attendance.csv          # append-only log (name, date, time) — auto-created
├── src/
│   ├── config.py               # paths, match threshold, backend, camera index, cooldown
│   ├── encoder.py              # build & cache face encodings from known_faces/
│   ├── recognizer.py           # detect & match faces; camera loop
│   ├── attendance_logger.py    # dedup'd CSV writes + reporting
│   └── main.py                 # CLI entry point (register / run / report / test)
├── requirements.txt
└── README.md
```

---

## Setup

> Requires **Python 3.11/3.12/3.13** — steady `tensorflow` (a `deepface`
> requirement) has no wheels for Python 3.14 yet. This project's venv uses
> Python 3.13 (created with `uv`).

### 1. Create a virtual environment

```bash
cd 4.8_Face_Detection_Attendance_System
uv venv .venv --python 3.13     # or: python -m venv .venv (Python 3.11–3.13)

### 2. Activate it

- **Windows (PowerShell):**
  ```bash
  .venv\Scripts\Activate.ps1
  ```
- **Windows (CMD):**
  ```bash
  .venv\Scripts\activate.bat
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

### 3. Install dependencies

```bash
pip install -r requirements.txt
# or: uv pip install -r requirements.txt
```

> **First run — model download:** the first time a face is encoded/recognized,
> `deepface` downloads the ArcFace model weights (~137 MB) from GitHub into
> `~/.deepface/weights/`. This requires internet; later runs use the cached
> copy.
>
> **opencv-python 4.x pin:** `opencv-python` 5.x no longer bundles the
> `haarcascade_*.xml` files that deepface's default `opencv` detector backend
> needs, so `requirements.txt` pins `opencv-python>=4.10,<5`.

### 4. Sanity check

```bash
python -c "from deepface import DeepFace; import cv2, numpy; print('OK')"
```

---

## Usage

All commands run from the project root inside the virtual env.

### Register a face

```bash
python src/main.py register --name "Alice"
```

Look at the camera; the system waits 3 seconds, captures a frame, verifies it
contains exactly **one** face, saves it as `data/known_faces/Alice.jpg`, and
rebuilds the encoding cache automatically.

> Multiple reference photos per person: add more images named
> `Alice_2.jpg`, `Alice_3.jpg`, etc. inside `data/known_faces/` and the
> encoder will average their matches at recognition time.

### Run the live attendance loop

```bash
python src/main.py run
```

- A window opens showing the webcam feed.
- Known faces get a **green** box + name; unknown faces get a **red** box.
- The first time a known person is seen on a given day, attendance is written
  to `data/attendance.csv` (subsequent sightings that day are ignored).
- Press **`q`** (or Ctrl+C) to exit cleanly.

### Report attendance

```bash
# All records
python src/main.py report

# Only a specific date (YYYY-MM-DD)
python src/main.py report --date 2026-09-06
```

### Test recognition on a static image

```bash
python src/main.py test --image path/to/someone.jpg
```

Shows the annotated image and prints matches to the terminal. Add
`--no-show` to skip the popup window (e.g. for headless scripting).

### Other options

```bash
python src/main.py --verbose ...   # debug logging
python src/main.py run --rebuild   # force-rebuild encodings before running
python src/main.py run --camera 1  # use a different camera device
```

---

## Configuration (`src/config.py`)

| Constant | Default | Meaning |
| --- | --- | --- |
| `KNOWN_FACES_DIR` | `data/known_faces` | Reference photo directory |
| `ATTENDANCE_FILE` | `data/attendance.csv` | Attendance log |
| `ENCODINGS_CACHE_PATH` | `data/known_encodings.pkl` | Encoding cache |
| `MATCH_THRESHOLD` | `0.68` | Cosine-distance match threshold (env: `FACE_MATCH_THRESHOLD`) |
| `CAMERA_INDEX` | `0` | Camera device (env: `FACE_CAMERA_INDEX`) |
| `MODEL_NAME` | `"ArcFace"` | DeepFace embedding model (env: `FACE_MODEL_NAME`) |
| `DETECTOR_BACKEND` | `"opencv"` | Face detector (`"opencv"`, `"retinaface"`, `"mtcnn"`, …) |
| `LOG_COOLDOWN_FRAMES` | `30` | Frames before re-attempting a person's log |

`MATCH_THRESHOLD` is the main accuracy knob (ArcFace cosine distance): lower =
stricter (fewer false positives, more false negatives); raise it if genuine
people are being missed, lower it if strangers are getting recognized.

---

## How it works

1. **Encoder** (`encoder.py`) scans `data/known_faces/`, runs each reference
   photo through DeepFace (`DeepFace.represent`, ArcFace model + configurable
   detector backend), and caches the L2-normalized 512-d encodings as a
   pickle. The cache is auto-invalidated when any reference image's mtime is
   newer than the cache, or when the cached vector dimension doesn't match the
   current model (e.g. after migrating from face_recognition's 128-d).
2. **Recognizer** (`recognizer.py`) captures frames (or reads an image),
   detects faces via DeepFace, and compares each embedding against the known
   set using **cosine distance** (`1 − cosine_similarity`). The closest known
   face within `MATCH_THRESHOLD` wins; otherwise the person is `Unknown`.
3. **Logger** (`attendance_logger.py`) writes `(name, date, time)` to CSV only
   if that person has no entry for the current day.
4. **CLI** (`main.py`) wires it together via `register` / `run` / `report`
   / `test`.

---

## Migration note

This project was migrated from `face_recognition` (dlib, 128-d Euclidean) to
`deepface` (ArcFace, 512-d cosine distance). Behavior preserved: CLI, CSV
schema, dedup, module structure, and the encoding cache pattern. Changes:

- Match threshold is now cosine-distance `0.68` (ArcFace default) instead of
  Euclidean `0.6` — expect a somewhat different false-positive/false-negative
  profile.
- The first run downloads ArcFace weights (~137 MB, cached in `~/.deepface`).
- deepface reports "no face detected" by raising; the encoder catches it the
  same way the old empty-list case was handled. In live frames, deepface can
  emit a confidence-0 "phantom" face when none is present; it is filtered out.
- Run `src/main.py run --rebuild` once to purge any pre-migration 128-d
  encodings (the encoder also does this automatically on dimension mismatch).

---

## Known limitations

- **Lighting / angle:** strong shadows, extreme angles, or low resolution can
  cause false negatives (a known person not being recognized).
- **No anti-spoofing:** a printed photo or video of someone could be used to
  fake attendance. Out of scope for this pass.
- **Single camera / single location** only.
- **One face per reference image** is required — images with 0 or multiple
  faces are skipped and logged to stderr.
- No GUI or web dashboard; CLI-only.

---

## Success criteria

- Register 3–5 known faces and recognize them via webcam or test images with
  >90% accuracy under normal lighting.
- No duplicate attendance entries per person per day.
- Unknown faces are never written to the attendance log.
