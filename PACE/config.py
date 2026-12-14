# config.py
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
from openpyxl import load_workbook, Workbook

@dataclass
class Config:
    """Configuration for PACE inspection runs"""
    
    # Execution settings
    testing: bool = True
    page_cutoff: int = 500
    logging: bool = False
    log_level: int = 0  # 0=Info, 1=Warn, 2=Error, 3=None
    save_logs: bool = False
    headless: bool = True
    slowmo: int = 0#500
    max_concurrency: int = 10
    page_timeout: int = 20
    
    # Runtime state (should be set during run)
    base_url: str = ""
    indexing_method: int = 0  # 0=sitemap, 1=recursive
    pages_visited: int = 0
    pages_skipped: int = 0
    screenshot_count: int = 0
    inspection_path: Path = "" #field(default=Path)
    
    # Files
    heuristics_wb: Path = Path(__file__).parent / "Inspection Heuristics.xlsx"
    log_path: str = ""
    
    # DAF generation
    DAF_PREFIX: str = "DAF"
    DATE: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d'))
    DATETIME: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    
    def reset_counters(self):
        """Reset per-run counters"""
        self.pages_visited = 0
        self.screenshot_count = 0
    
# TODO: Refactor to pass config object instead of using global
_default_config = Config()

screenshot_lock = threading.Lock()

def __getattr__(name):
    """Allow module.attribute access to default config"""
    return getattr(_default_config, name)
