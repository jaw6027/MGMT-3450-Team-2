# SAIF automotive CNC marketing and customer dashboards

An automotive CNC campaign tracker and customer pipeline dashboard for the class project. Add, edit, and delete reporting records; totals, the date chart, channel comparison, and the filtered table recalculate together. Other tabs connected to the same running server receive live updates. Records persist in a local SQLite database across restarts. No invented campaign performance is seeded.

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

This is manual reporting, not an Instagram/LinkedIn account connection or a live ad-buying service. Marketing records remain independent of the earlier blank campaign CSV templates and the customer-management data. Marketing totals update when dashboard records change. The Customer pipeline view reads the shared SQLite database as described below. No social accounts, campaigns, or ads are published.

The default server listens only on this computer. Everyone accessing the same server sees the same records; separate checkouts have separate databases. This classroom tool has no login or permissions system. Do not expose it publicly; add authentication and a deployment/backup plan before any shared hosting. Google Fonts is optional styling; system fonts work offline.

## Verify

```powershell
node --test test.mjs
```

Tests cover weighted totals, missing vs zero values, validation, CSV safety, persisted CRUD, concurrent-edit conflicts, static routes, cross-origin requests, and live change events. Run the existing marketing package validator separately with `node marketing/social-media-campaigns/validate.mjs` from the repository root.

## Automotive CNC workflow and customer view

The marketing view focuses on verified automotive buyers, drawing/RFQ requests, and documented shop capability. It supports automotive buyer segments, campaign objectives, and LinkedIn, Email, Website, Instagram, Trade show, and Other channels. Existing marketing records remain intact; new segment/objective fields are optional. Strategies are proposed class-project activities, not claims that SAIF has verified CNC capabilities or automotive customers. Confirm capabilities before publishing machining claims.

Choose **Customer pipeline** to read `customer-management/saif_customer_management.sqlite` directly, without modifying it. The dashboard refreshes every 5 seconds while that view is visible; **Refresh customers** reads immediately. It also checks on window focus and when a hidden page becomes visible. Database changes appear on the next successful refresh. Excel edits do not synchronize to SQLite. Company stages and next actions reflect the database fields and are not inferred from order history. Maintain those records through the existing customer-management workflow.

Customer search, stage and real/training scope filters control every customer KPI and directory row. Customer metrics are all-time and independent of marketing date filters. Real activity excludes simulated company/pipeline rows and transactions flagged at any RFQ/opportunity/quote/order ancestor. Training mode shows only flagged training accounts and flagged transactions. The current simulated example is not a real sale. Qualified buyers must have all three buyer/outsourcing/capability-fit gates confirmed. RFQs count received records; quotes exclude withdrawn and superseded revisions; booked orders exclude cancelled orders and include shipped orders. Repeat buyers require recorded repeat orders. Booked value is grouped by currency and is not cash collected or marketing-attributed revenue. Follow-ups count open tasks, with overdue defined as before today in the browser’s local date.

The customer connector opens a fresh read-only transaction for each snapshot. Missing or unreadable source data produces a visible error and preserves any previous results as stale. No customer editing, outreach, advertising, or account creation is performed by this view.

## Saved workbook summaries and active refresh

Choose **Workbook snapshots** for [dated, saved workbook summaries](workbook-snapshots/README.md). Download the captured workbook or JSON; choose a capture and real/training scope. Historical figures stay frozen. A SHA-256 comparison reports whether the current source workbook still matches the selected capture. The saved Dashboard, Invoice balances, and Order closeout cells appear beneath the computed record totals. Uncached formulas are explicitly marked uncalculated; the source workbook is never recalculated or overwritten. These saved cells can include clearly labeled fictional training activity, independent of the scope filter for the computed totals.

Marketing records retain immediate server-sent updates and now also poll every five seconds while the page is visible, including changes made outside the dashboard API. Fetches time out after eight seconds. Both live views keep the last successful data and display stale warnings after a failed refresh; customer filter changes retain the warning. Snapshot archive/source-match status also refreshes every five seconds while that view is active, but captured values never change. Timers resume when the page becomes visible. The server must remain running; this is not an unattended cloud service or social-platform integration.

Use the snapshot instructions to capture a changed workbook again. New captures appear in the date selector; an already selected historical capture is not silently replaced. The live customer dashboard uses SQLite, not the workbook or its snapshots.
