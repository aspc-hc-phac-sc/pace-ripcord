# postprocess.py
import csv
import os
import sys
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

try:
    from . import pace_logging
except ImportError:
    import pace_logging

logger = pace_logging.get_logger(__name__)

SECTION_COLUMNS: Tuple[str, ...] = (
    "tvpa 30.1-1",
    "tvpa 30.1-2",
    "tvpa 30.2",
    "tvpa 30.21(1)",
    "tvpa 30.48(1)",
    "vppr 2(1)",
)

_BOM = b"\xef\xbb\xbf"

Row = List[str]


def read_rows(data_file: Path) -> Tuple[Row, List[Row], bool]:
    with open(data_file, "rb") as f:
        has_bom = f.read(len(_BOM)) == _BOM

    with open(data_file, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        rows = [row for row in reader if row]

    return header, rows, has_bom


def write_rows(data_file: Path, header: Row, rows: Sequence[Row], has_bom: bool = False) -> None:
    tmp = data_file.with_name(data_file.name + ".tmp")
    try:
        with open(tmp, "w", newline="", encoding="utf-8-sig" if has_bom else "utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        os.replace(tmp, data_file)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def flag_indexes(header: Row) -> List[int]:
    missing = [c for c in SECTION_COLUMNS if c not in header]
    if missing:
        logger.warning(f"[WARN] inspection.dat has no column for: {', '.join(missing)}")
    return [header.index(c) for c in SECTION_COLUMNS if c in header]


def is_flagged(row: Row, indexes: Sequence[int]) -> bool:
    return any(i < len(row) and row[i].strip() == "1" for i in indexes)


def presort_violations(header: Row, rows: Sequence[Row]) -> Tuple[List[Row], int]:
    indexes = flag_indexes(header)
    flagged = [r for r in rows if is_flagged(r, indexes)]
    others = [r for r in rows if not is_flagged(r, indexes)]
    return flagged + others, len(flagged)


def sort_inspection_data(data_file) -> Optional[int]:
    """
    Reorder inspection.dat in place.

    Returns the number of rows flagged as a potential non-compliance, or None if
    the file could not be sorted. If anything goes wrong the file
    is left exactly as PACE wrote it.
    """
    data_file = Path(data_file)
    try:
        if not data_file.is_file():
            logger.warning(f"[WARN] Nothing to sort, {data_file} not found")
            return None

        header, rows, has_bom = read_rows(data_file)
        if not header:
            logger.warning(f"[WARN] Nothing to sort, {data_file} is empty")
            return None

        ordered, flagged = presort_violations(header, rows)

        if ordered != rows:
            write_rows(data_file, header, ordered, has_bom)

        logger.info(
            f"[INFO] Sorted {data_file.name}: {flagged} of {len(rows)} screenshots "
            f"with a potential non-compliance placed first"
        )
        return flagged

    except Exception as e:
        logger.warning(f"[WARN] Could not sort {data_file}, left in crawl order: {e}")
        return None

    
if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python postprocess.py <path to inspection.dat>")
        sys.exit(2)
    sys.exit(0 if sort_inspection_data(sys.argv[1]) is not None else 1)
