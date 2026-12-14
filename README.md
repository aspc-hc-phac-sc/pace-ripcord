# PACE & RIPCORD

Tools to support online compliance inspections of tobacco and vaping product retailers.

- **PACE** (Promotion Analysis and Collection Engine) visits a retailer's website, gets past the age gate and takes screenshots of the pages that contain promotional material.
- **RIPCORD** (Rapid Image Processor for Compliance Operations Review and Decision) is a desktop app for reviewing the PACE screenshots, flagging non-compliances and generating the inspection report (DAF).

## Project structure

- `main.pyw` and `qml/`: RIPCORD
- `PACE/`: PACE, including `Inspection Heuristics.xlsx` (the keyword lists PACE uses)
- `daf_tools/`: needed by RIPCORD to generate the DAF

## Requirements

- Python 3.10+
- Python packages: `PySide6`, `qasync`, `playwright`, `beautifulsoup4`, `tldextract`, `openpyxl`, `requests`
- The Playwright Chromium browser

## Installation

```
pip install PySide6 qasync playwright beautifulsoup4 tldextract openpyxl requests
python -m playwright install chromium
```

## Usage

### RIPCORD

```
python main.pyw
```

1. **PACE → Begin PACE extraction**: enter the website URL and inspector name to run PACE. The results load automatically when it finishes.
2. To review an earlier inspection, use **File → Open Data File** and select its `inspection.dat`.
3. Review each screenshot and record any non-compliances in the side panel.
4. **File → Save Assessments** to save your work.
5. **Edit → Generate DAF** to create the inspection report.

### PACE on its own

From the `PACE` folder:

```
python pace.py https://www.example.com -i "Inspector Name"
```

| Option | Description |
|---|---|
| `-i`, `--inspector` | Inspector name (default: `Inspector`) |
| `--no-headless` | Show the browser window during the inspection |
| `-c`, `--cutoff` | Maximum pages to visit (default: 50, `0` for no limit) |
| `-t`, `--testing` | Testing mode |

## Output

Each run creates a folder under `PACE/Inspections/` named `<inspector> - <website> - <date>`, containing:

- `Images/`: the screenshots and `inspection.dat` (the data file RIPCORD opens)
- `PACE.log`: the run log
- `PACE Errors.csv`: pages that could not be processed

## Contact

Logan Toll, Office of Compliance and Regulatory Affairs, Health Canada: logan.toll@hc-sc.gc.ca
