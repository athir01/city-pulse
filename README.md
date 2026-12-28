# City Pulse

# End-to-end Data Pipeline Combining Crime Data From Major Cities into One Uniform Source

## Source notes: SF (starting here)
- Incidents 2018–present: https://data.sfgov.org/d/wg3w-h783 (updated daily)
- Older 2003–2018: `tmnf-yvry` (different categories, later)
- Using API v3: `https://data.sf.gov/api/v3/views/wg3w-h783/query.json`
- v3 needs app token (header `X-App-Token`, keep in `.env`)
- TODO: grain (incident_id vs row_id), event vs report date, offense column, freshness

## Source notes: NYC (later)
- Current year: https://data.cityofnewyork.us/d/5uac-w243 (2026 YTD, ~427k rows)
- Historic: https://data.cityofnewyork.us/d/qgea-i56i (2006–2025, ~10M rows)
- Split by report date: historic ends 2025-12-31, current starts 2026-01-01
- API v2 `/resource/<id>.json`: default 1,000 rows/request, needs paging
- API v3: needs app token, ignores `$limit` without one
- All fields come back as text
- API flaky sometimes (retry)
- Bad dates (year 1010), ~2% of reports are for older crimes