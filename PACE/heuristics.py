# heuristics.py
from openpyxl import load_workbook

# Global cache
_cache = {}

def load_heuristics(wb_path: str):
    """Load all heuristics once"""
    global _cache
    
    wb = load_workbook(wb_path)
    
    def get_column(sheet_name: str, column_name: str) -> list:
        ws = wb[sheet_name]
        headers = {cell.value: idx for idx, cell in enumerate(ws[1], start=1)}
        if column_name not in headers:
            return []
        col_idx = headers[column_name]
        values = [ws.cell(row=row, column=col_idx).value for row in range(2, ws.max_row + 1)]
        return [v for v in values if v is not None]
    
    _cache = {
        'FLAVOURS': get_column("Part IV Assessments", "FLAVOUR"),
        'LIFESTYLE': get_column("Part IV Assessments", "LIFESTYLE"),
        'NICOTINE_LABELS': get_column("Part IV Assessments", "NICOTINE CONCENTRATION LABELS"),
        'NICOTINE_VALUES': get_column("Part IV Assessments", "NICOTINE CONCENTRATION"),
        'SUBMIT_VALUES': get_column("Input Type", "SUBMIT"),
        'PROVINCES': get_column("Input Type", "PROVINCE"),
        'MONTHS': get_column("Input Type", "MONTH"),
        'MONTH_PLACEHOLDERS': get_column("Input Type", "MONTH PLACEHOLDER"),
        'DAYS': get_column("Input Type", "DAY"),
        'DAY_PLACEHOLDERS': get_column("Input Type", "DAY PLACEHOLDER"),
        'YEARS': get_column("Input Type", "YEAR"),
        'YEAR_PLACEHOLDERS': get_column("Input Type", "YEAR PLACEHOLDER"),
        'PROD': get_column("Page Type", "PROD"),
        'GAL': get_column("Page Type", "GAL"),
        'PROD_URL': get_column("Page Type", "PROD URL"),
        'GAL_URL': get_column("Page Type", "GAL URL"),
        'MANUFACTURER': get_column("Manufacturer", "MANUFACTURER"),
    }
    
    wb.close()

def get(key: str) -> list:
    """Get cached heuristic list"""
    return _cache.get(key, [])
