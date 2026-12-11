# Saved workbook snapshots

Each timestamped JSON summary has an exact, byte-for-byte XLSX copy with the same filename stem. Captures are append-only; a capture never rewrites an existing file. Capture times are UTC; the dashboard displays them in the viewer's local time.

The JSON records the source path, last-modified timestamp, SHA-256 hash, capture date, real/training totals computed from the workbook's saved record sheets, and the saved cells from Dashboard, Invoice balances, and Order closeout. Each cell retains its address, typed value, formula if present, and cache status. Formula cells without saved caches are labeled uncalculated, not converted to zero or presented as recalculated results. Existing saved caches may be stale; no Excel calculation is performed during capture.

Invoice balances and Order closeout are historical workbook summaries. Training entries may use fictional future dates. They are neither current real sales nor live database figures. The computed record summary uses the same definitions as the customer dashboard, with overdue tasks evaluated on the UTC capture date. It is separate from the source Dashboard sheet's saved formula values.

To capture the workbook again, use Python with openpyxl installed and Node 24:

```powershell
node marketing/results-dashboard/save-workbook-snapshot.mjs --python 'C:/path/to/python.exe'
```

You may instead set `SAIF_PYTHON` or use `python` on PATH. The dashboard runtime itself needs only Node: Python is used solely when explicitly capturing a new workbook snapshot. After capture, the dashboard discovers it on its next five-second archive check. Select it from the capture list; an already selected historical snapshot stays selected. Workbook edits do not update the live SQLite customer source.

Saved workbook copies can contain customer information. Review new captures before committing or sharing them. Only intentional project captures should be staged; operational/private captures should be kept outside this repository using the export function's `directory` option.
