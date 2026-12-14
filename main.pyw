# main.pyw
import os
import sys

os.environ["QT_QUICK_CONTROLS_STYLE"] = "Universal"

import asyncio
from qasync import QEventLoop
import re
import codecs
from urllib import parse
from pathlib import Path, PurePath
from typing import List, Optional, Dict
import csv
import traceback
import logging
from collections import deque
from datetime import datetime

from PySide6.QtCore import QCommandLineParser, QObject, Slot, Property, Signal, QTimer
from PySide6.QtGui import QGuiApplication, QIcon, QImageReader
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QFileDialog

try:
    from PACE.pace_logging import get_logger
except ImportError:
    # PACE folder missing: fall back to a plain stdout logger so messages still show as before
    import logging

    def get_logger(name):
        _logger = logging.getLogger(name)
        if not _logger.handlers:
            _logger.addHandler(logging.StreamHandler(sys.stdout))
            _logger.setLevel(logging.DEBUG)
            _logger.propagate = False
        return _logger

logger = get_logger("main")

class ConsoleLogHandler(logging.Handler):
    def __init__(self, capacity: int = 5000):
        super().__init__(logging.DEBUG)
        self.lines = deque(maxlen=capacity)
        self.sink = None

    def emit(self, record):
        try:
            text = record.getMessage().strip("\n")
            if record.exc_info:
                txt += "\n" + "".join(traceback.format_exception(*record.exc_info)).rstrip("\n")
            entry = {
                "time": datetime.fromtimestamp(record.created).strftime("%H:%M:%S"),
                "level": record.levelname,
                "text": text,
            }
            self.lines.append(entry)
            if self.sink is not None:
                self.sink(entry)
        except  Exception:
            self.handleError(record)

console_log_handler = ConsoleLogHandler()
logging.getLogger("pace_ripcord").addHandler(console_log_handler)
if not logger.name.startswith("pace_ripcord"): # fallback for RIPCORD only Usage
    logger.addHandler(console_log_handler)

try:
    from daf_tools import DAFParser, DAFWriter
except ImportError:
    logger.warning("[WARN] daf_tools not found, DAF generation will be unavailable")

try:
    from PACE import pace
    from PACE import config as pace_config
except ImportError as e:
    logger.error(f"[ERROR] PACE modules not found {e}")
    pace_config = None
    pace = None

QImageReader.setAllocationLimit(1024)

class Bridge(QObject):
    """Qt/QML bridge for UI interaction"""

    # Signals
    imagesLoaded = Signal(list)
    indexChange = Signal(int)
    screenshotNameChange = Signal(str)
    urlFoundChange = Signal(str)
    checkboxChange = Signal(str, bool)
    textFieldChange = Signal(str, str)
    paceInspectorChange = Signal(str)
    paceEstablishmentChange = Signal(str)
    logMessage = Signal(str, str, str)
    paceStatusChange = Signal(str)

    def __init__(self, test_dir: Optional[str] = None, test_data: Optional[str] = None):
        super().__init__()

        self._pace_task = None
        self._pace_status = "idle"

        console_log_handler.sink = self._forward_log

        # File state
        self._data_file: Optional[Path] = None
        self._wd: Optional[Path] = None
        self._data_index: Dict[str, dict] = {}
        self._data_headers: List[str] = []

        # UI state
        self._index: int = 0
        self._img_paths: List[str] = []
        self._screenshot_name: str = ""
        self._url_found: str = ""

        # Assessment state
        self._last_inspector: str = ""
        self._last_establishment: str = ""

        self._checkboxes: Dict[str, bool] = {
            "tvpa 30.1-1": False,
            "tvpa 30.1-1_label": False,
            "tvpa 30.1-1_image": False,
            "tvpa 30.1-1_desc": False,
            "tvpa 30.1-1_oth": False,

            "tvpa 30.1-2": False,
            "tvpa 30.1-2_label": False,
            "tvpa 30.1-2_image": False,
            "tvpa 30.1-2_desc": False,
            "tvpa 30.1-2_oth": False,

            "tvpa 30.2": False,
            "tvpa 30.2_label": False,
            "tvpa 30.2_image": False,
            "tvpa 30.2_desc": False,
            "tvpa 30.2_oth": False,

            "tvpa 30.21(1)": False,
            "tvpa 30.21_label": False,
            "tvpa 30.21_image": False,
            "tvpa 30.21_desc": False,
            "tvpa 30.21_oth": False,

            "tvpa 30.48(1)": False,
            "tvpa 30.48_label": False,
            "tvpa 30.48_image": False,
            "tvpa 30.48_desc": False,
            "tvpa 30.48_oth": False,

            "vppr 2(1)": False,
            "vppr 2(1)_label": False,
            "vppr 2(1)_image": False,
            "vppr 2(1)_desc": False,
            "vppr 2(1)_oth": False,
        }

        self._textfields: Dict[str, str] = {
            "productType": "vaping",
            "manufacturer": "",
            "brandname": "",
            "concentrations": "",
            "volume": "",
            "otherInfo": "",
            "urlFound": "",
            "tvpa 30.1-1_comment": "",
            "tvpa 30.1-2_comment": "",
            "tvpa 30.2_comment": "",
            "tvpa 30.21(1)_comment": "",
            "tvpa 30.48(1)_comment": "",
            "vppr 2(1)_comment": ""
        }

        # Auto-load test data if provided
        if test_data and Path(test_data).is_file():
            self._auto_load_test_dat(Path(test_data))
        elif test_dir and Path(test_dir).is_dir():
            self._auto_load_test_dir(Path(test_dir))

    # Properties
    def get_index(self) -> int:
        return self._index

    def set_index(self, idx: int) -> None:
        if idx != self._index:
            self._index = idx
            self.indexChange.emit(idx)

    index = Property(int, get_index, set_index, notify=indexChange)

    def get_img_paths(self) -> List[str]:
        return self._img_paths

    def set_img_paths(self, paths: List[str]) -> None:
        if paths != self._img_paths:
            self._img_paths = paths
            self.imagesLoaded.emit(paths)

    img_paths = Property(list, get_img_paths, set_img_paths, notify=imagesLoaded)

    def get_screenshot_name(self) -> str:
        return self._screenshot_name

    def set_screenshot_name(self, name: str) -> None:
        if name != self._screenshot_name:
            self._screenshot_name = name
            self.screenshotNameChange.emit(name)

    screenshot_name = Property(
        str, get_screenshot_name, set_screenshot_name,
        notify=screenshotNameChange
    )

    def get_url_found(self) -> str:
        return self._url_found

    def set_url_found(self, url: str) -> None:
        if url != self._url_found:
            self._url_found = url
            self.urlFoundChange.emit(url)

    url_found = Property(
        str, get_url_found, set_url_found, notify=urlFoundChange
    )

    def get_last_inspector(self) -> str:
        return self._last_inspector

    last_inspector = Property(str, get_last_inspector, notify=paceInspectorChange)

    def get_last_establishment(self) -> str:
        return self._last_establishment

    last_establishment = Property(str, get_last_establishment, notify=paceEstablishmentChange)


    def get_pace_status(self) -> str:
        return self._pace_status

    def set_pace_status(self, status: str) -> None:
        if status != self._pace_status:
            self._pace_status = status
            self.paceStatusChange.emit(status)

    pace_status = Property(str, get_pace_status, notify=paceStatusChange)


    # Public Slots
    @Slot(result=list)
    def load_dat(self) -> List[str]:
        """Load data file and extract image paths"""
        start = Path.home()
        chosen, _ = QFileDialog.getOpenFileName(
            caption="Select Inspection Data File",
            dir=str(start),
            filter="Inspection Data (*.dat);;All Files (*)",
            selectedFilter="Inspection Data (*.dat)",
        )

        if not chosen:
            return []

        self._wd = Path(chosen).parent
        return self._load_csv(Path(chosen))

    @Slot(result=list)
    def load_dir(self) -> List[str]:
        """Interactive directory picker"""
        start = Path.home()
        chosen = QFileDialog.getExistingDirectory(
            caption="Select Inspection Image Folder",
            dir=str(start),
            options=QFileDialog.Option.ShowDirsOnly,
        )

        if not chosen:
            return []

        self._wd = Path(chosen)
        imgs = self._load_imgs(self._wd)
        if imgs:
            self.set_img_paths(imgs)
            self.set_index(0)
        return imgs

    @Slot(result=list)
    def load_img(self) -> List[str]:
        """Pick single image"""
        start = Path.home()
        file_path, _ = QFileDialog.getOpenFileName(
            caption="Select Inspection Image",
            dir=str(start),
            filter="PNG Images (*.png);;All Files (*)",
            selectedFilter="PNG Images (*.png)",
        )

        if not file_path:
            return []

        self._wd = Path(file_path).parent
        imgs = self._load_imgs(Path(file_path))
        if imgs:
            self.set_img_paths(imgs)
            self.set_index(0)
        return imgs

    @Slot(result=int)
    def prev_img(self) -> int:
        """Navigate to previous image"""
        if self._index > 0:
            self.set_index(self._index - 1)
            self._update_sidepanel()
        return self._index

    @Slot(result=int)
    def next_img(self) -> int:
        """Navigate to next image"""
        if self._index < len(self._img_paths) - 1:
            self.set_index(self._index + 1)
            self._update_sidepanel()
        return self._index

    @Slot(int, result=int)
    def goto_img(self, number: int) -> int:
        """Jump to screenshot"""
        if not self._img_paths:
            return self._index
        target = max(0, min(number-1, len(self._img_paths)-1))
        if target != self._index:
            self.set_index(target)
            self._update_sidepanel()

    @Slot(result=int)
    def keep_img(self) -> int:
        """Keep current image and move to next"""
        return self.next_img()

    @Slot(result=int)
    def del_img(self) -> int:
        """Delete current image from disk and list"""
        if not self._img_paths:
            return self._index

        # Parse file URI
        file_uri = self._img_paths[self._index]
        p = parse.urlparse(file_uri)
        path = parse.unquote(p.path)

        # Handle Windows paths
        if path.startswith("/") and ":" in path[1:3]:
            path = path[1:]

        # Delete file
        try:
            if os.path.exists(path):
                os.remove(path)
                logger.info(f"[INFO] Deleted: {path}")
        except (FileNotFoundError, PermissionError) as e:
            logger.warning(f"[WARN] Could not delete {path}: {e}")

        # Remove from list
        del self._img_paths[self._index]

        # Adjust index
        if self._index >= len(self._img_paths):
            self._index = max(len(self._img_paths) - 1, 0)

        # Emit signals
        self.imagesLoaded.emit(self._img_paths)
        self.indexChange.emit(self._index)

        # Update sidepanel if images remain
        if self._img_paths:
            self._update_sidepanel()

        return self._index

    @Slot(str, bool)
    def set_checkbox(self, name: str, value: bool) -> None:
        """Set checkbox value"""
        self._checkboxes[name] = value

        # Update data index
        if self._img_paths and self._index < len(self._img_paths):
            img = self._img_paths[self._index]
            if img in self._data_index:
                self._data_index[img][name] = value

        self.checkboxChange.emit(name, value)

    @Slot(str, result=bool)
    def get_checkbox(self, name: str) -> bool:
        """Get checkbox value"""
        return self._checkboxes.get(name, False)

    @Slot(str, str)
    def set_text(self, name: str, value: str) -> None:
        """Set text field value"""
        self._textfields[name] = value

        # Update data index
        if self._img_paths and self._index < len(self._img_paths):
            img = self._img_paths[self._index]
            if img in self._data_index:
                self._data_index[img][name] = value

                if name == "productType":
                    logger.debug("HERE!!! %s", value)
                    #if value == "vaping":
                        #self._data_index[img]["vaping"] = "1"
                        #self._data_index[img]["tobacco"] = "0"
                    #elif value == "tobacco":
                        #self._data_index[img]["vaping"] = "0"
                        #self._data_index[img]["tobacco"] = "1"

        self.textFieldChange.emit(name, value)

    @Slot(str, result=str)
    def get_text(self, name: str) -> str:
        """Get text field value"""
        return self._textfields.get(name, "")

    @Slot()
    def save_data(self):
        """Save assessment data to file"""
        logger.info("[INFO] Saving data...")

        if not self._data_file:
            self._data_file = self._get_csv()
            if not self._data_file:
                logger.error("[ERROR] No data file found")
                return

        try:
            with self._data_file.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=self._data_headers)
                writer.writeheader()

                for img_uri in self._img_paths:
                    row = self._data_index.get(img_uri)
                    if row:
                        # Convert booleans to strings
                        for k, v in row.items():
                            if isinstance(v, bool):
                                row[k] = "1" if v else "0"
                        writer.writerow(row)

            logger.info(f"[INFO] Data saved to {self._data_file}")

        except Exception as e:
            logger.error(f"[ERROR] Failed to save data: {e}", exc_info=True)

    @Slot(str, bool, bool, int, str)
    def run_pace(self, url: str, headless: bool, testing: bool, cutoff: int, inspector: str):
        """Run PACE extraction (async)"""
        if pace is None:
            logger.error("[ERROR] PACE module not available")
            return

        logger.info(f"[INFO] Starting PACE for {url}")
        self._last_inspector = inspector
        self.set_pace_status("running")
        self.paceInspectorChange.emit(inspector)

        self._pace_task = asyncio.create_task(pace.main(url=url, headless=headless, testing=testing, cutoff=cutoff, inspector=inspector))

        def on_pace_complete(task):
            try:
                if task.cancelled():
                    # manually stopped
                    logger.info("[INFO] PACE run cancelled by user")
                    if pace_config and pace_config.inspection_path:
                        logger.info(f"[INFO] Partial results kept in: {pace_config.inspection_path}")
                    self.set_pace_status("cancelled")
                    return
                
                inspection_path = task.result()
                logger.info(f"[INFO] PACE completed: {inspection_path}")
                self.set_pace_status("done")


                # Load the inspection.dat file
                if inspection_path:
                    # PACE names folders like "{inspector} - {establishment} - {date}"
                    folder_name = Path(inspection_path).name
                    parts = folder_name.split(" - ")
                    if len(parts) >= 2:
                        self._last_establishment = parts[1]
                        self.paceEstablishmentChange.emit(parts[1])

                    dat_file = Path(inspection_path) / "Images" / "inspection.dat"
                    if dat_file.exists():
                        logger.info(f"[INFO] Loading inspection data: {dat_file}")
                        self._wd = dat_file.parent
                        self._dat_file = dat_file

                        QTimer.singleShot(0, lambda: self._load_csv(dat_file))
                    else:
                        logger.warning(f"[WARN] Inspection data file not found: {dat_file}")
                else:
                    logger.warning("[WARN] PACE did not return inspection path")
            except Exception as e:
                self.set_pace_status("failed")
                logger.error(f"[ERROR] PACE failed: {e}", exc_info=True)
            finally:
                self._pace_task = None

        self._pace_task.add_done_callback(on_pace_complete)

    @Slot(str, str, int)
    def generate_daf(self, establishment: str, inspector: str, cutoff: int):
        """Generate DAF report"""

        def map_assessment_value(checkbox_value: bool) -> str:
            if checkbox_value:
                return "nonCompliant"
            else:
                return "compliant"

        inspection_path = self._wd.parent
        logger.debug("DEBUG:  %s", inspection_path)
        if pace_config and pace_config.inspection_path:
            inspection_path = Path(pace_config.inspection_path)

        logger.debug("DEBUG:  %s", inspection_path)
        if not inspection_path:
            logger.error("[ERROR] No inspection path set")
            return

        try:
            # Generate DAF filename
            date = pace_config.DATE if pace_config else ""
            prefix = pace_config.DAF_PREFIX if pace_config else "DAF"
            daf_path = inspection_path / f"{prefix} - {establishment} - {date}.html"

            writer = DAFWriter.from_file("daf_tools/DAF_TEMPLATE.html")

            writer.change_value("inspector", inspector)
            writer.change_value("nameOfEstablishment", establishment)

            if pace_config:
                writer.change_value("url", pace_config.base_url)
                writer.change_value("inspectionDate", pace_config.DATE)

                #writer.change_value("inspectionType", "scheduled", "select")
                writer.change_value("agmType", "vvaAGM", "select") # update from PACE DATA
                writer.change_value("attestationCheckbox", "true", "checkbox")
                #writer.change_value("personalInformation", "true", "checkbox")
                #writer.change_value("creditCardPaymentMethod", "true", "checkbox")
                #writer.change_value("p4_isCommercial", "true", "checkbox")
                #writer.change_value("p4_consumers", "true", "checkbox")

            with open(os.path.join(inspection_path, "Images/inspection.dat"), newline="", encoding="utf-8-sig") as dat:
                reader = csv.DictReader(dat)

                for idx, row in enumerate(reader):
                    if cutoff > 0 and idx >= cutoff:
                        break

                    ncs = []
                    sections = ["tvpa 30.1-1", "tvpa 30.1-2", "tvpa 30.2", "tvpa 30.21(1)", "tvpa 30.48(1)", "vppr 2(1)"]
                    nenc = True
                    for s in sections:
                        if row[s] == "1":
                            nenc = False
                            #leg, sec = re.match(r"([a-zA-Z]+)(.*)", s).groups()
                            #code = leg.upper() + " " + sec
                            #code = leg + " " + sec
                            #ncs.append(code)
                            ncs.append(s)

                    if nenc: continue

                    concentrations_str = row["concentrations"] if row["concentrations"] else ""
                    volumes_str = row["volume"] if row["volume"] else ""
                    if concentrations_str and volumes_str: concentrations_str += ";"

                    for nc in ncs:
                        # one NC per assessment
                        assessment = {
                            "assessmentScreenshotName": (row["screenshotName"], "input"),
                            "assessmentType": ("vapingAssessment" if row["productType"] == "vaping" else "tobaccoAssessment", "select"),
                            "assessmentBrandName": (row["manufacturer"], "input"), # these are mixed up in DAF
                            "assessmentFlavour": (row["brandname"], "input"), # these are mixed up in DAF
                            "assessmentProductInfo": (concentrations_str + volumes_str, "input"),
                            "assessmentOtherInfo": (row["otherInfo"], "input"),
                            "assessmentURL": (row["urlFound"], "input"),
                            "vapingNonCompliance": (nc, "select"),
                            "whereLabel": ("true" if row[nc+"_label"] == "1" else "", "checkbox"),
                            "whereImage": ("true" if row[nc+"_image"] == "1" else "", "checkbox"),
                            "whereDescription": ("true" if row[nc+"_desc"] == "1" else "", "checkbox"),
                            "whereOther": ("true" if row[nc+"_oth"] == "1" else "", "checkbox"),
                            "assessmentComments": (row[nc+"_comment"], "input"),
                        }

                        logger.debug("DEBUG:  %s", row)
                        writer.add_assessment(assessment)

            writer.save(str(daf_path))

        except Exception as e:
            logger.error(f"[ERROR] Failed to generate DAF: {e}", exc_info=True)


    @Slot(result=list)
    def log_history(self) -> list:
        return list(console_log_handler.lines)

    @Slot()
    def clear_log(self) -> None:
        console_log_handler.lines.clear()

    @Slot()
    def copy_log(self) -> None:
        text = "\n".join(f"{e['time']}  {e['text']}" for e in list(console_log_handler.lines))
        QGuiApplication.clipboard().setText(text)

    @Slot()
    def stop_pace(self):
        if self._pace_task is None or self._pace_task.done():
            return
        if self._pace_status != "stopping":
            logger.info("[INFO] Stopping PACE (requested by user)...")
            self.set_pace_status("stopping")
        self._pace_task.cancel()

    # Helper methods
    def _auto_load_test_dat(self, data_path: Path) -> None:
        """Auto-load test data file"""
        self._data_file = data_path
        self._wd = data_path.parent
        imgs = self._load_csv(data_path)
        if imgs:
            logger.info(f"[Bridge] Loaded {len(imgs)} images from {data_path}")
            self.set_img_paths(imgs)
            self.set_index(0)
            self._update_sidepanel()

    def _auto_load_test_dir(self, directory: Path) -> None:
        """Auto-load test directory"""
        imgs = self._load_imgs(directory)
        if imgs:
            logger.info(f"[Bridge] Loaded {len(imgs)} images from {directory}")
            self.set_img_paths(imgs)
            self.set_index(0)

    def _load_csv(self, path: Path) -> List[str]:
        """Load CSV/DAT file and build index"""
        dat_file_path = None

        if path.is_dir():
            for f in path.iterdir():
                if f.is_file() and f.suffix.lower() == ".dat":
                    dat_file_path = f
                    break
        elif path.is_file() and path.suffix.lower() == ".dat":
            dat_file_path = path

        if not dat_file_path:
            logger.error("[ERROR] No .dat file found")
            return []

        self._data_file = dat_file_path
        self._wd = dat_file_path.parent

        try:
            inspection_folder = dat_file_path.parent.parent
            folder_name = inspection_folder.name
            parts = folder_name.split(" - ")
            if len(parts) >= 2:
                if not self._last_inspector:
                    self._last_inspector = parts[0]
                    self.paceInspectorChange.emit(parts[0])
                if not self._last_establishment:
                    self._last_establishment = parts[1]
                    self.paceEstablishmentChange.emit(parts[1])
        except Exception as e:
            logger.debug(f"[DEBUG] Could not infer establishment of inspector from folder: {e}")

        # Read CSV
        rows: List[dict] = []
        try:
            with dat_file_path.open("r", newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                self._data_headers = list(reader.fieldnames) if reader.fieldnames else []
        except Exception as e:
            logger.error(f"[ERROR] Failed to read {dat_file_path}: {e}")
            return []

        # Build index
        self._build_data_index(dat_file_path, rows)

        # Get image paths
        img_paths = list(self._data_index.keys())

        # Update UI
        if img_paths:
            self.set_img_paths(img_paths)
            self.set_index(0)
            self._update_sidepanel()

        return img_paths

    def _build_data_index(self, dat_path: Path, rows: List[dict]):
        """Build data index from rows"""
        self._data_index.clear()
        self._data_headers = list(rows[0].keys()) if rows else []

        inspection_dir = dat_path.parent
        for row in rows:
            entry = dict(row)
            # Convert file path to URI
            img_path = (inspection_dir / row['screenshotName']).resolve()
            self._data_index[img_path.as_uri()] = entry

    def _load_imgs(self, src: Path) -> List[str]:
        """Load images from path"""
        if src.is_dir():
            return [
                f.as_uri() for f in src.iterdir()
                if f.is_file() and f.suffix.lower() == ".png"
            ]
        elif src.is_file() and src.suffix.lower() == ".png":
            return [src.as_uri()]
        elif src.is_file() and src.suffix.lower() == ".dat":
            return self._load_csv(src)
        return []

    def _update_sidepanel(self):
        """Update UI with current image data"""
        if not self._img_paths or self._index >= len(self._img_paths):
            return

        img = self._img_paths[self._index]
        if img not in self._data_index:
            return

        data = self._data_index[img]

        # Update screenshot name and url
        self._screenshot_name = data.get("screenshotName", "")
        self.screenshotNameChange.emit(self._screenshot_name)

        self._url_found = data.get("urlFound", "")
        self.urlFoundChange.emit(self._url_found)

        # Update text fields
        self._textfields["productType"] = data.get("productType", "vaping")
        self.textFieldChange.emit("productType", self._textfields["productType"])

        for field in ["manufacturer", "brandname", "concentrations", "volume", "otherInfo", "urlFound" ]:
            value = data.get(field, "")
            self._textfields[field] = value
            self.textFieldChange.emit(field, value)

        # Update checkboxes and their comments
        top_level = {"tvpa 30.1-1", "tvpa 30.1-2", "tvpa 30.2", "tvpa 30.21(1)", "tvpa 30.48(1)", "vppr 2(1)"}
        for checkbox in ["tvpa 30.1-1",
                         "tvpa 30.1-1_label",
                         "tvpa 30.1-1_image",
                         "tvpa 30.1-1_desc",
                         "tvpa 30.1-1_oth",

                         "tvpa 30.1-2",
                         "tvpa 30.1-2_label",
                         "tvpa 30.1-2_image",
                         "tvpa 30.1-2_desc",
                         "tvpa 30.1-2_oth",

                         "tvpa 30.2",
                         "tvpa 30.2_label",
                         "tvpa 30.2_image",
                         "tvpa 30.2_desc",
                         "tvpa 30.2_oth",

                         "tvpa 30.21(1)",
                         "tvpa 30.21(1)_label",
                         "tvpa 30.21(1)_image",
                         "tvpa 30.21(1)_desc",
                         "tvpa 30.21(1)_oth",

                         "tvpa 30.48(1)",
                         "tvpa 30.48(1)_label",
                         "tvpa 30.48(1)_image",
                         "tvpa 30.48(1)_desc",
                         "tvpa 30.48(1)_oth",

                         "vppr 2(1)",
                         "vppr 2(1)_label",
                         "vppr 2(1)_image",
                         "vppr 2(1)_desc",
                         "vppr 2(1)_oth"
                         ]:
            checkbox_value = data.get(checkbox, 0)
            if checkbox_value is None or checkbox_value == "":
                checkbox_value = 0
            value = bool(int(checkbox_value))
            self._checkboxes[checkbox] = value
            self.checkboxChange.emit(checkbox, value)

            # Comment field
            if checkbox in top_level:
                comment_key = f"{checkbox}_comment"
                comment = data.get(comment_key, "")
                self._textfields[comment_key] = comment
                self.textFieldChange.emit(comment_key, comment)

    def _get_csv(self) -> Optional[Path]:
        """Find .dat file in working directory"""
        if not self._wd:
            return None

        for f in self._wd.iterdir():
            if f.suffix == ".dat":
                return f
        return None

    def _forward_log(self, entry: dict) -> None:
        try:
            self.logMessage.emit(entry["time"], entry["level"], entry["text"])
        except RuntimeError:
            console_log_handler.sink = None


def app_init() -> tuple:
    """Initialize Qt application"""

    # WINDOWS: Override taskbar icon (must be done before QApplication)
    if sys.platform == "win32":
        try:
            import ctypes
            myappid = 'ca.gc-hc.ripcord.03'
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        except Exception as e:
            logger.warning(f"[WARN] Could not set Windows App ID: {e}")

    app = QApplication(sys.argv)
    app.setOrganizationName("Health Canada")
    app.setApplicationName("RIPCORD")
    app.setApplicationVersion("0.3")

    icon_path = Path(sys.path[0]) / "qml" / "RIPCORD Icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # System tray
    tray_icon = QSystemTrayIcon()
    if icon_path.exists():
        tray_icon.setIcon(QIcon(str(icon_path)))
    tray_icon.show()

    # Command line parser
    parser = QCommandLineParser()
    parser.setApplicationDescription(
        "Rapid Image Processor for Compliance Operations Review and Decision"
    )
    parser.addHelpOption()
    parser.addVersionOption()
    parser.addPositionalArgument("", "Initial Directory", "[path]")
    parser.process(app)

    # QML engine
    engine = QQmlApplicationEngine()

    # Create bridge
    test_dir = os.environ.get("TEST_DIR")
    test_data = os.environ.get("TEST_DATA")
    bridge = Bridge(test_dir, test_data)

    # Register bridge with QML
    engine.rootContext().setContextProperty("bridge", bridge)

    # Load QML from module
    engine.addImportPath(sys.path[0])
    engine.loadFromModule("qml", "Main")

    if not engine.rootObjects():
        logger.error("[ERROR] Failed to load QML")
        sys.exit(-1)

    return app, parser, engine, bridge


def main() -> None:
    """Main entry point"""
    app, parser, engine, bridge = app_init()

    # Set up async event loop
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)

    # Run event loop
    with loop:
        loop.run_forever()


if __name__ == "__main__":
    main()
