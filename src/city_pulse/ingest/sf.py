"""Ingest SF Police Department incident reports into raw Parquet files."""

import json
import logging
import os
import shutil
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

URL = "https://data.sf.gov/api/v3/views/wg3w-h783/query.json"

# src/city_pulse/ingest/sf.py -> repo root is three levels up.
RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw" / "sf"
# Runs write here first, then swap into RAW_DIR only if the whole run succeeds.
TMP_DIR = RAW_DIR.with_name("sf.tmp")

MAX_ATTEMPTS = 5
RETRYABLE_STATUS = {429, 500, 502, 503, 504}

# Refuse to replace existing data if a new load is more than 5% smaller.
MAX_ROW_DROP = 0.05

# The raw-layer contract: every column the API sends, all stored as strings.
# Types, renames and cleanup happen in dbt staging.
FIELD_NAMES = [
    ":@computed_region_26cr_cadq",
    ":@computed_region_h4ep_8xdi",
    ":@computed_region_jg9y_a9du",
    ":@computed_region_jwn9_ihcz",
    ":@computed_region_n4xg_c4py",
    ":@computed_region_nqbw_i6c3",
    ":@computed_region_qgnn_b9vv",
    ":created_at",
    ":id",
    ":updated_at",
    ":version",
    "analysis_neighborhood",
    "cad_number",
    "cnn",
    "data_as_of",
    "data_loaded_at",
    "filed_online",
    "incident_category",
    "incident_code",
    "incident_date",
    "incident_datetime",
    "incident_day_of_week",
    "incident_description",
    "incident_id",
    "incident_number",
    "incident_subcategory",
    "incident_time",
    "incident_year",
    "intersection",
    "latitude",
    "longitude",
    "point",
    "police_district",
    "report_datetime",
    "report_type_code",
    "report_type_description",
    "resolution",
    "row_id",
    "supervisor_district",
    "supervisor_district_2012",
]
SCHEMA = pa.schema([(name, pa.string()) for name in FIELD_NAMES])


def post_with_retry(client: httpx.Client, body: dict) -> httpx.Response:
    """POST, retrying timeouts and transient server errors with exponential backoff."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.post(URL, json=body)
            if response.status_code not in RETRYABLE_STATUS:
                # Fail on other 4xx/5xx before parsing, so errors aren't mistaken for data.
                response.raise_for_status()
                return response
            reason = f"HTTP {response.status_code}"
        except httpx.TransportError as exc:  # timeouts, dropped connections
            reason = type(exc).__name__
        if attempt == MAX_ATTEMPTS:
            raise RuntimeError(f"giving up after {attempt} attempts: {reason}")
        wait = 2**attempt  # 2s, 4s, 8s, 16s
        logger.warning("attempt %d failed (%s); retrying in %ds", attempt, reason, wait)
        time.sleep(wait)
    raise AssertionError("unreachable")


def fetch_page(
    client: httpx.Client, page_size: int, after_id: str | None = None
) -> list[dict]:
    """Fetch the next page of rows whose :id sorts after `after_id` (keyset paging)."""
    where = ""
    if after_id is not None:
        safe_id = after_id.replace("'", "''")  # escape quotes inside the SoQL string
        where = f"WHERE :id > '{safe_id}' "
    body = {
        "query": f"SELECT * {where}ORDER BY :id",
        # Always page 1: the WHERE clause moves the window, not an offset.
        "page": {"pageNumber": 1, "pageSize": page_size},
    }
    return post_with_retry(client, body).json()


def fetch_pages(
    client: httpx.Client, page_size: int, max_pages: int | None = None
) -> Iterator[list[dict]]:
    """Yield pages until the API runs out of rows or max_pages is reached."""
    after_id = None
    pages = 0
    while max_pages is None or pages < max_pages:
        rows = fetch_page(client, page_size, after_id)
        if not rows:
            return
        yield rows
        pages += 1
        # A short page is the last one; skip the extra empty request.
        if len(rows) < page_size:
            return
        after_id = rows[-1][":id"]


def to_raw_string(value: object) -> str | None:
    """Null stays null, strings pass through, everything else becomes JSON text."""
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value)


def normalize_row(row: dict) -> dict:
    return {key: to_raw_string(value) for key, value in row.items()}


def check_drift(rows: list[dict]) -> None:
    """Warn about fields the API sent that SCHEMA doesn't know about."""
    seen = set().union(*(row.keys() for row in rows))
    unknown = seen - set(SCHEMA.names)
    if unknown:
        logger.warning("Schema drift: unknown fields dropped: %s", sorted(unknown))


def write_page(rows: list[dict], page_number: int, out_dir: Path) -> Path:
    table = pa.Table.from_pylist([normalize_row(r) for r in rows], schema=SCHEMA)
    path = out_dir / f"page_{page_number:04d}.parquet"
    pq.write_table(table, path)
    return path


def count_rows(directory: Path) -> int:
    """Count rows from Parquet footers, without reading the data itself."""
    return sum(pq.read_metadata(path).num_rows for path in directory.glob("*.parquet"))


def check_row_count(new: int, previous: int) -> None:
    """Raise if a load looks truncated compared to the data it would replace."""
    if new == 0:
        raise RuntimeError("API returned no rows; keeping existing data")
    if new < previous * (1 - MAX_ROW_DROP):
        raise RuntimeError(
            f"row count fell from {previous} to {new}; keeping existing data. "
            f"If the drop is real, delete {RAW_DIR} and rerun."
        )


def run(page_size: int = 10_000, max_pages: int | None = None) -> int:
    """Full reload: write every page to TMP_DIR, then swap it in as RAW_DIR.

    Passing max_pages makes it a trial run: output stays in TMP_DIR.
    """
    load_dotenv()
    token = os.getenv("SOCRATA_APP_TOKEN")
    if not token:
        raise SystemExit("SOCRATA_APP_TOKEN is not set. Add it to .env")

    # Start clean so leftovers from a crashed run can't leak in.
    shutil.rmtree(TMP_DIR, ignore_errors=True)
    TMP_DIR.mkdir(parents=True)
    total = 0
    # httpx's default timeout is 5s; 10k-row pages can take longer.
    with httpx.Client(headers={"X-App-Token": token}, timeout=120.0) as client:
        pages = fetch_pages(client, page_size, max_pages)
        for page_number, rows in enumerate(pages, start=1):
            check_drift(rows)
            path = write_page(rows, page_number, TMP_DIR)
            total += len(rows)
            logger.info("page %d: %d rows -> %s", page_number, len(rows), path.name)

    if max_pages is not None:
        logger.info("trial run: %d rows left in %s", total, TMP_DIR)
        return total

    check_row_count(total, previous=count_rows(RAW_DIR))

    # Only now does the new data become visible. A failed run above leaves the
    # previous RAW_DIR untouched, and no stale page files survive a reload.
    shutil.rmtree(RAW_DIR, ignore_errors=True)
    TMP_DIR.rename(RAW_DIR)
    logger.info("done: %d rows -> %s", total, RAW_DIR)
    return total


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # hide per-request logs
    run()
