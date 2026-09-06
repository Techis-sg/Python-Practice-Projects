# Defect Detection in Manufacturing Images

Automated quality control for manufactured parts. Scans a surface image for
defects — scratches, cracks, stains, and bright specks — using classical
computer vision (thresholding, morphology, connected-component analysis).
No deep learning required, so it runs fast on modest hardware and needs no
training data.

---

## Features

- **Four detectors** tuned for common manufacturing defects:
  - `Bright_Spec` — small unusually-bright blemishes.
  - `Edge` — regions of dense edges (surface damage, tool marks).
  - `Scratch` / `Crack` — elongated linear features, classified by aspect ratio.
  - `Stain` — large compact discolouration blobs.
- **Automatic merging** of overlapping detections (a scratch detected by three
  detectors is reported once).
- **Clean vs. defective verdict** per image (PASS/FAIL).
- **Annotated output images** with colour-coded bounding boxes.
- **Batch inspection** with a CSV quality report.
- **Synthetic demo generator** so the pipeline can be demonstrated with no
  real production data.

---

## Folder structure

```
4.9_Defect_Detection_Manufacturing/
├── data/
│   └── samples/               # inspection images (drop production photos here)
├── src/
│   ├── config.py              # paths, thresholds, detector tuning
│   ├── preprocessing.py       # load, blur, binarize, morphology, components
│   ├── defects.py             # detector algorithms + inspection pipeline
│   ├── annotate.py            # annotated output + CSV report helpers
│   └── main.py                # CLI (inspect / batch / demo)
├── output/                    # annotated images + inspection_report.csv
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Virtual environment

```bash
cd 4.9_Defect_Detection_Manufacturing
python -m venv .venv
```

### 2. Activate it

- **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

### 3. Install

```bash
pip install -r requirements.txt
```

Only needs `opencv-python` and `numpy` — no CUDA, no model downloads, no build
tools required.

---

## Usage

Run from the project root inside the virtual environment.

### Inspect a single image

```bash
python src/main.py inspect data/samples/part_001.png
```

Prints the verdict (PASS/FAIL), each defect's kind, bounding box, area, and
centroid, and writes an annotated copy to `output/`. Add `--no-annotate` to
skip the image copy.

### Inspect a whole directory (batch + report)

```bash
python src/main.py batch data/samples
```

- Scans every `.jpg`/`.png`/`.bmp`/`.webp` file in the directory.
- Prints a per-image verdict line.
- Writes a CSV report to `output/inspection_report.csv`:

  | image | ok | total_defects | kinds |
  | --- | --- | --- | --- |
  | data\samples\clean_part.png | PASS | 0 | none |
  | data\samples\demo_defect.png | FAIL | 4 | Bright_Spec:1; Edge:3 |

- `--report <path>` overrides the report destination.

### Generate a synthetic demo

```bash
python src/main.py demo
```

Writes `data/samples/demo_defect.png` (a simulated scratch + stain + specks on
a dark surface), inspects it, and saves the annotated result — a quick way to
see the whole pipeline without real production imagery.

---

## How detection works

1. **Preprocess** (`preprocessing.py`): the image is converted to grayscale and
   blurred (Gaussian) to suppress fine surface texture.
2. **Detect** (`defects.py`): each detector produces candidate regions:
   - *Bright specks* — pixels brighter than `SIMPLE_THRESHOLD`, closed
     morphologically, kept if above `MIN_DEFECT_AREA`.
   - *Edge damage* — Canny edges, dilated to bridge gaps, kept by area.
   - *Scratches/cracks* — elongated morphological openings along horizontal and
     vertical line kernels, classified by bounding-box aspect ratio.
   - *Stains* — components whose diameter exceeds `STAIN_MIN_DIAMETER` of the
     image width.
3. **Merge** — overlapping detections (IoU ≥ 0.5) are collapsed so one physical
   anomaly is reported once, keeping the largest bounding box.
4. **Judge** — if any defect remains, the image is `FAIL`.

---

## Tuning (`src/config.py`)

The detection is driven by a handful of parameters. Adjust them per production
line:

| Constant | Default | Effect |
| --- | --- | --- |
| `BLUR_KERNEL` | `(5, 5)` | Larger = smoother texture, larger defects detected |
| `SIMPLE_THRESHOLD` | `50` | Brightness cut-off for specks/scratches |
| `CANNY_LOW` / `CANNY_HIGH` | `30` / `100` | Edge-sensitivity window |
| `MORPH_KERNEL` | `5` | Closes gaps between defect fragments |
| `MIN_DEFECT_AREA` | `80` px | Smaller regions are treated as noise |
| `ASPECT_RATIO_CRACK` | `3.0` | Elongation threshold for Crack vs Scratch |
| `STAIN_MIN_DIAMETER` | `0.15` | Min stain diameter as fraction of width |

Each can also be overridden with an environment variable
(`DEFECT_SIMPLE_THRESHOLD`, `DEFECT_MIN_AREA`, etc.).

**Workflow tip:** run your own production images through `inspect`, and if
texture noise is flagged as defects, raise `MIN_DEFECT_AREA` / `BLUR_KERNEL`; if
real defects are missed, lower `SIMPLE_THRESHOLD` / increase `MORPH_KERNEL`.
Tuning for 0 false-negatives on good parts usually means a small false-positive
rate on genuinely textured surfaces.

---

## Known limitations

- **Lighting dependent:** consistent directional lighting (as in a real
  inspection booth) gives far better results than uncontrolled photos.
- **Texture is not distinguished from damage:** parts with strong normal
  surface texture (brushed metal, machining marks) need larger blur /
  `MIN_DEFECT_AREA` or they will produce false positives.
- **Two-class vision only:** no defect-*type* severity grading beyond the
  heuristic labels — an "Edge" region could be a scratch or a tool mark.
- **No ML fallback:** if your defects are subtle (sub-pixel or heavily
  textured backgrounds), consider adding a trained model; this tool is the
  fast classical-CV baseline.

---

## Success criteria

- Defect-free parts pass (`PASS`, 0 defects) under normal lighting.
- Obvious defects — scratches, cracks, stains, specks — are localized with a
  bounding box and a colour-coded label.
- Batch runs produce a CSV the quality team can import into a spreadsheet or
  dashboard.