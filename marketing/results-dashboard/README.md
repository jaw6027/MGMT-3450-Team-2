# SAIF marketing results dashboard

A working campaign tracker for the class project. Add, edit, and delete reporting records; totals, the date chart, channel comparison, and the filtered table recalculate together. Other tabs connected to the same running server receive live updates. Records persist in a local SQLite database across restarts. No invented campaign performance is seeded.

## Run

Requires Node.js 24 or newer. No package installation or account credentials are needed.

```powershell
cd marketing/results-dashboard
node server.mjs
```

Open **http://127.0.0.1:3450**. Keep the server running while using the dashboard. Stop it with Ctrl+C. Set `PORT` if 3450 is occupied. The built-in Node SQLite module may print an experimental-feature notice.

## Enter results

1. Choose **Add record**, enter the reporting period's end date, channel, campaign, and optional ad name.
2. Enter known results. Blank means unreported; enter 0 only for a measured zero. Spend and attributed revenue use USD. Describe the reporting period and attribution method in Notes.
3. Save. Use **Edit** to correct a record, view all its fields and notes, or delete it. Changes from another tab cannot silently overwrite a newer version; reopen a record if a conflict is reported.
4. Filter by date, channel, or campaign/creative. All totals, channel comparisons, chart values, and CSV exports respect those filters. **Export CSV** downloads the visible records, including meetings, quotes and notes.

Enter each period/ad combination once. Do not enter overlapping daily, weekly, and cumulative campaign totals, or include the same inquiry under multiple ads. Revenue must be attributed consistently by the team. The application does not deduplicate contacts or verify attribution. Delete duplicate records if entered accidentally. Date filters use the record's reporting date, not every date within a period.

CTR = sum(clicks) / sum(impressions) × 100. Cost per inquiry = sum(spend) / sum(inquiries). Each rate uses only rows where both values were reported, with coverage shown. These are weighted aggregate rates; zero denominators display a dash. Totals include known values only, so they can be partial. Impressions are displays, not unique reach. The chart aggregates by reporting date, switching to calendar months when more than 14 dates are shown.

## Data, backup and sharing

Data is saved to `data/results.sqlite` beside the app, excluded from Git. To make a complete restorable backup, stop the server and copy that file. To restore, stop the server and replace the database with the backup. CSV is a portable report, not an automated restore/import feature. Do not commit private marketing results or the database.

This is manual reporting, not an Instagram/LinkedIn account connection or a live ad-buying service. It does not poll the earlier blank campaign CSV templates or the separate customer-management database. It updates when records in this dashboard change. No social accounts, campaigns, or ads are published.

The default server listens only on this computer. Everyone accessing the same server sees the same records; separate checkouts have separate databases. This classroom tool has no login or permissions system. Do not expose it publicly; add authentication and a deployment/backup plan before any shared hosting. Google Fonts is optional styling; system fonts work offline.

## Verify

```powershell
node --test test.mjs
```

Tests cover weighted totals, missing vs zero values, validation, CSV safety, persisted CRUD, concurrent-edit conflicts, static routes, cross-origin requests, and live change events. Run the existing marketing package validator separately with `node marketing/social-media-campaigns/validate.mjs` from the repository root.
