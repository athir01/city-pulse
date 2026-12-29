"""Serve crime metrics from the dbt marts as JSON, plus a one-page dashboard."""

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Literal

import duckdb
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse

# src/city_pulse/api/main.py -> repo root is three levels up.
DB_PATH = Path(__file__).resolve().parents[3] / "data" / "city_pulse.duckdb"
PAGE = Path(__file__).with_name("index.html")

# Placeholder metric definition: new crimes, one per offense per report.
# The semantic layer should own this later.
CRIMES = "from fct_offenses where is_crime and not is_supplement"

# The only SQL a caller can select, so no user text ever reaches the query.
# Hour uses when the crime happened; everything else counts by report date.
GROUPINGS = {
    "month": "strftime(reported_at, '%Y-%m')",
    "category": "category",
    "district": "police_district",
    "hour": "hour(incident_at)",
}

app = FastAPI(title="City Pulse")


def get_db() -> Iterator[duckdb.DuckDBPyConnection]:
    """Open a short-lived read-only connection, so dbt can write between requests."""
    try:
        db = duckdb.connect(DB_PATH, read_only=True)
    except duckdb.IOException as exc:
        raise HTTPException(503, "Database missing or busy. Is dbt running?") from exc
    try:
        yield db
    finally:
        db.close()


Db = Annotated[duckdb.DuckDBPyConnection, Depends(get_db)]
Year = Annotated[int | None, Query(description="Report year. Omit for all years.")]


@app.get("/api/meta")
def meta(db: Db) -> dict:
    """The years available and how recent the data is."""
    years = db.execute(
        f"select distinct year(reported_at) {CRIMES} order by 1 desc"
    ).fetchall()
    (through,) = db.execute(
        "select max(reported_at)::date from fct_offenses"
    ).fetchone()
    return {"years": [year for (year,) in years], "data_through": through}


@app.get("/api/crimes")
def crimes(
    db: Db,
    by: Literal["month", "category", "district", "hour"],
    year: Year = None,
) -> list[dict]:
    """Count crimes grouped by one dimension, optionally for a single year."""
    order = "label" if by in ("month", "hour") else "crimes desc"
    rows = db.execute(
        f"""
        select {GROUPINGS[by]} as label, count(*) as crimes
        {CRIMES} and ($year is null or year(reported_at) = $year)
        group by 1
        order by {order}
        """,
        {"year": year},
    ).fetchall()
    return [{"label": str(label), "crimes": count} for label, count in rows]


@app.get("/api/latest-month")
def latest_month(db: Db, year: Year = None) -> dict | None:
    """The last complete month (within `year`, if given) and the same month a year before."""
    row = db.execute(
        f"""
        with monthly as (
            select date_trunc('month', reported_at)::date as month, count(*) as crimes
            {CRIMES}
            group by 1
        ),
        latest as (
            select * from monthly
            -- The newest month is still filling up, so leave it out.
            where month < (select max(month) from monthly)
              and ($year is null or year(month) = $year)
            order by month desc
            limit 1
        )
        select strftime(latest.month, '%Y-%m'), latest.crimes, prior.crimes
        from latest
        left join monthly as prior on prior.month = latest.month - interval 1 year
        """,
        {"year": year},
    ).fetchone()
    if row is None:
        return None
    month, count, year_ago = row
    return {"month": month, "crimes": count, "crimes_year_ago": year_ago}


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(PAGE)
