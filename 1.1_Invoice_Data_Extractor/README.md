# Invoice/Receipt Data Extractor

Automates accounts-payable data entry by parsing invoices (PDF or image)
and extracting the vendor, amount, date, invoice number, and line items
into structured CSV records.

## Business value

- Replaces manual keying of invoice data, cutting processing time and
  transcription errors.
- Standardizes heterogeneous vendor invoices into one clean dataset that
  feeds accounting workflows, ERPs, or reporting.

## What it does

1. Accepts a single invoice file **or a directory** of invoices.
2. Extracts text with a structured PDF parser (`pdfplumber`).
3. If the PDF has no text layer (a scan), transparently falls back to OCR
   (`pdf2image` + `pytesseract`).
4. Applies field-specific extractors (vendor, date, total, invoice number,
   line items) via regex and table parsing.
5. Writes a UTF-8 CSV report; failures for individual files are reported
   without aborting the batch.

## Tech stack

- Python 3.9+ (type hints, dataclasses, stdlib `csv`)
- `pdfplumber` — structured PDF text/table extraction
- `pytesseract` + `pdf2image` — optional OCR for scanned documents
- `argparse` — CLI
- **No** pandas/NumPy: the flat-file export uses the stdlib `csv` module,
  keeping the dependency footprint minimal.

## Setup

```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. (Optional) Install OCR system binaries for scanned PDFs
#    macOS:        brew install poppler tesseract
#    Ubuntu/Debian: sudo apt install poppler-utils tesseract-ocr
#    Windows:      install poppler and tesseract binaries, ensure they're on PATH
```

OCR is optional at runtime. The structured PDF path works without it; OCR
is only consulted when a PDF is found to be image-only.

## Usage

```bash
# Single file
python __main__.py path/to/invoice.pdf

# Batch: a whole directory
python __main__.py path/to/invoices/

# Explicit output path
python __main__.py path/to/invoice.pdf -o out/invoices.csv
```

Without `-o`, output defaults to `<input_stem>_extracted.csv` in the
current directory.

### Example output (CSV)

```csv
source_file,vendor,date,invoice_number,item_description,quantity,unit_price,amount
invoices/a.pdf,Acme Corp,2024-03-15,INV-1001,Widget A,2,10.50,
invoices/a.pdf,Acme Corp,2024-03-15,INV-1001,Widget B,1,4.99,
invoices/b.pdf,Globex,2024-03-16,INV-2002,Gadget,3,2.00,6.00
```

One invoice maps to one or more rows (one per line item). Fields that
could not be extracted are left blank rather than guessed.

## Exit codes

- `0` — all files processed successfully.
- `1` — processed, but one or more files failed (failures logged to stderr).
- `2` — invalid CLI input (bad path or no supported files).

## Project layout

```
1.1_Invoice_Data_Extractor/
├── __init__.py     # package metadata
├── __main__.py     # CLI entry point
├── models.py       # Invoice / LineItem domain models
├── pdf_parser.py   # PDF + OCR text/tables backends
├── extract.py      # field extractors + orchestration
└── export.py       # CSV persistence
```

## Assumptions

- English-language invoices with conventional layouts: a header naming the
  vendor, a body table of line items, and a labelled total near the bottom.
- `requirements.txt` lives inside the package for self-contained installs;
  it is also portable to the repository root if preferred.
