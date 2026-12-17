"""
ARTHALENS — File loader.

Reads CSV and XLSX files into pandas DataFrames.

Responsibilities:
- Read CSV (with common encodings) and XLSX files
- Handle Bank C's non-standard multi-row metadata header
- Detect and skip pre-data metadata rows
- Return raw DataFrame + detected format name + actual column list
- Enforce file type and size limits
- Never silently swallow parse errors — raise descriptive exceptions
"""

import io
import re
import logging
from pathlib import Path
from typing import Union, Tuple

import pandas as pd

logger = logging.getLogger(__name__)

# Max allowed file size: 50 MB
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class LoadError(Exception):
    """Raised when a file cannot be loaded."""


class FileSizeError(LoadError):
    """Raised when file exceeds the size limit."""


class UnsupportedFormatError(LoadError):
    """Raised for unsupported file extensions."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_data_row(row_values: list) -> bool:
    """
    Heuristic: a row looks like a data row if it has at least one numeric
    value and at least 2 non-empty cells.
    """
    non_empty = [str(v).strip() for v in row_values if str(v).strip() not in ("", "nan", "None")]
    if len(non_empty) < 2:
        return False
    has_numeric = any(
        re.match(r"^-?\d+(\.\d+)?$", v.replace(",", ""))
        for v in non_empty
    )
    return has_numeric


def _looks_like_header(row_values: list, known_keywords: list) -> bool:
    """
    Return True if the row contains column-header keywords.
    """
    text = " ".join(str(v).lower().strip() for v in row_values)
    matches = sum(1 for kw in known_keywords if kw in text)
    return matches >= 2


HEADER_KEYWORDS = [
    "date", "narration", "description", "debit", "credit",
    "withdrawal", "deposit", "amount", "balance", "txn",
    "transaction", "ref", "sl.", "sl no", "sl. no"
]


def _find_header_row(df_raw: pd.DataFrame) -> int:
    """
    Scan from top to find the row index that contains column headers.
    Returns the index of the header row (0-based).
    Raises LoadError if no header row found in the first 20 rows.
    """
    for i, row in df_raw.head(20).iterrows():
        vals = list(row.values)
        if _looks_like_header(vals, HEADER_KEYWORDS):
            return int(i)
    raise LoadError(
        "Could not find a header row in the first 20 rows. "
        "Please ensure the file starts with column headers."
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_file_path(path: Union[str, Path]) -> Path:
    """Validate file exists, extension is allowed, size is within limit."""
    p = Path(path)
    if not p.exists():
        raise LoadError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedFormatError(
            f"Unsupported file type '{ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )
    size = p.stat().st_size
    if size > MAX_FILE_SIZE_BYTES:
        raise FileSizeError(
            f"File size {size / (1024*1024):.1f} MB exceeds the {MAX_FILE_SIZE_BYTES // (1024*1024)} MB limit."
        )
    return p


def load_csv(
    source: Union[str, Path, bytes, io.IOBase],
    file_name: str = "upload.csv",
) -> Tuple[pd.DataFrame, str]:
    """
    Load a CSV file and return (DataFrame, format_name).

    Handles:
    - Standard bank_a / bank_b headers starting at row 0
    - Bank C style: metadata rows before the actual header
    - Multiple encodings (utf-8 → latin-1 → cp1252)
    - Comma, semicolon, pipe delimiters

    Returns the raw DataFrame with original column names preserved.
    Raises LoadError on unrecoverable parse failures.
    """
    # Normalize source
    if isinstance(source, (str, Path)):
        p = validate_file_path(source)
        raw_bytes = p.read_bytes()
    elif isinstance(source, bytes):
        raw_bytes = source
    else:
        raw_bytes = source.read()

    # Try encodings
    content = None
    for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
        try:
            content = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if content is None:
        raise LoadError("Cannot decode file — unknown encoding.")

    # Try delimiters. For files with inconsistent column counts (bank_c metadata rows),
    # we pre-scan to find the max column count and the header row position, then
    # re-read from that row onwards.
    df_probe = None
    for sep in (",", ";", "\t", "|"):
        try:
            # First attempt: strict read
            df_probe = pd.read_csv(io.StringIO(content), sep=sep, header=None, dtype=str)
            if df_probe.shape[1] >= 3:
                break
            df_probe = None
        except Exception:
            # Tokenization error — likely inconsistent column counts (bank_c style).
            # Find the header row by scanning lines directly.
            lines = content.splitlines()
            best_header_line = -1
            max_cols = 0
            for i, line in enumerate(lines):
                if not line.strip():
                    continue
                try:
                    import csv as _csv
                    row = next(_csv.reader([line], delimiter=sep))
                    ncols = len(row)
                    if ncols > max_cols:
                        max_cols = ncols
                    # Check if this line looks like a header
                    if ncols >= 3 and _looks_like_header(row, HEADER_KEYWORDS):
                        best_header_line = i
                        break
                except Exception:
                    continue

            if best_header_line >= 0 and max_cols >= 3:
<<<<<<< HEAD
                # Re-read from the detected header; malformed data rows must not disappear.
=======
                # Re-read starting from the header line, skip bad rows
>>>>>>> origin/main
                sub_content = "\n".join(lines[best_header_line:])
                try:
                    df_probe = pd.read_csv(
                        io.StringIO(sub_content),
                        sep=sep,
                        header=0,
                        dtype=str,
                        engine="python",
<<<<<<< HEAD
                        on_bad_lines="error",
=======
                        on_bad_lines="skip",
>>>>>>> origin/main
                    )
                    if df_probe.shape[1] >= 3:
                        # Rename columns for consistency and return directly
                        df_probe.columns = [str(c).strip() for c in df_probe.columns]
                        df_probe = df_probe.dropna(how="all").reset_index(drop=True)
                        from src.ingestion.column_mapper import detect_format
                        fmt = detect_format(list(df_probe.columns))
                        logger.info(
                            "Loaded CSV '%s' (skipped pre-header rows): %d rows, format=%s",
                            file_name, len(df_probe), fmt,
                        )
                        return df_probe, fmt
                except Exception:
                    pass
            df_probe = None

    if df_probe is None or df_probe.shape[1] < 3:
        raise LoadError(f"Could not parse '{file_name}' — fewer than 3 columns detected.")

    # Detect if first row is already a header or if there are pre-data rows
    first_row_vals = list(df_probe.iloc[0].values)
    if _looks_like_header(first_row_vals, HEADER_KEYWORDS):
        # Normal: header is row 0
        df_probe.columns = df_probe.iloc[0]
        df = df_probe.iloc[1:].reset_index(drop=True)
    else:
        # Non-standard: scan for the header row
        try:
            header_row_idx = _find_header_row(df_probe)
        except LoadError:
            # Last resort: assume row 0 is header
            df_probe.columns = df_probe.iloc[0]
            df = df_probe.iloc[1:].reset_index(drop=True)
        else:
            df_probe.columns = df_probe.iloc[header_row_idx]
            df = df_probe.iloc[header_row_idx + 1:].reset_index(drop=True)

    # Strip column names
    df.columns = [str(c).strip() for c in df.columns]

    # Drop fully-empty rows
    df = df.dropna(how="all").reset_index(drop=True)

    # Detect format
    from src.ingestion.column_mapper import detect_format
    fmt = detect_format(list(df.columns))

    logger.info("Loaded CSV '%s': %d rows, format=%s", file_name, len(df), fmt)
    return df, fmt


def load_xlsx(
    source: Union[str, Path, bytes, io.IOBase],
    file_name: str = "upload.xlsx",
    sheet_name: Union[str, int] = 0,
) -> Tuple[pd.DataFrame, str]:
    """
    Load an XLSX file and return (DataFrame, format_name).

    Handles:
    - Single-sheet statements
    - Pre-data metadata rows (same heuristic as CSV loader)
    - Merged cells (they will show as NaN in pandas — handled downstream)

    Raises LoadError on failure.
    """
    if isinstance(source, (str, Path)):
        p = validate_file_path(source)
        raw_bytes = p.read_bytes()
    elif isinstance(source, bytes):
        raw_bytes = source
    else:
        raw_bytes = source.read()

    try:
        df_probe = pd.read_excel(
            io.BytesIO(raw_bytes),
            sheet_name=sheet_name,
            header=None,
            dtype=str,
        )
    except Exception as exc:
        raise LoadError(f"Cannot read Excel file '{file_name}': {exc}") from exc

    if df_probe.empty or df_probe.shape[1] < 3:
        raise LoadError(f"Excel file '{file_name}' has fewer than 3 columns.")

    # Find header row
    first_row_vals = list(df_probe.iloc[0].fillna("").values)
    if _looks_like_header(first_row_vals, HEADER_KEYWORDS):
        df_probe.columns = df_probe.iloc[0].fillna("").astype(str)
        df = df_probe.iloc[1:].reset_index(drop=True)
    else:
        try:
            header_row_idx = _find_header_row(df_probe.fillna(""))
        except LoadError:
            df_probe.columns = df_probe.iloc[0].fillna("").astype(str)
            df = df_probe.iloc[1:].reset_index(drop=True)
        else:
            df_probe.columns = df_probe.iloc[header_row_idx].fillna("").astype(str)
            df = df_probe.iloc[header_row_idx + 1:].reset_index(drop=True)

    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)

    from src.ingestion.column_mapper import detect_format
    fmt = detect_format(list(df.columns))

    logger.info("Loaded XLSX '%s': %d rows, format=%s", file_name, len(df), fmt)
    return df, fmt


def load_file(
    source: Union[str, Path, bytes, io.IOBase],
    file_name: str = "",
) -> Tuple[pd.DataFrame, str]:
    """
    Unified entry point: dispatch to load_csv or load_xlsx based on extension.
    For bytes/stream inputs, file_name must include the extension.
    """
    name = file_name or (str(source) if isinstance(source, (str, Path)) else "")
    ext = Path(name).suffix.lower() if name else ""

    if ext in (".csv", ""):
        return load_csv(source, file_name=name or "upload.csv")
    elif ext in (".xlsx", ".xls"):
        return load_xlsx(source, file_name=name or "upload.xlsx")
    else:
        raise UnsupportedFormatError(
            f"Cannot determine file type from name '{name}'. "
            f"Supported: .csv, .xlsx"
        )
