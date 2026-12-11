# SIM-SO-001: partial shipment through final payment

**SIMULATED — training only.** This continues [the booking-stage example](sample-sale.md). The business name is from the original prospect list; every shipment, carrier reference, inspection result, invoice, payment, cost, conversation and date here is invented. No goods were shipped, no invoice was sent, no money moved and no customer was contacted. No real customer conversion or manufacturing capability is established.

The completed fictional timeline runs through **2027-02-10**. Future-dated entries are scenario assumptions, not events claimed to have happened today. All transaction rows carry `is_simulated=1`; workbook training rows are yellow. The other 44 companies remain unchanged. Original factual verification flags remain zero. No approved-supplier or repeat-customer status is assumed.

## Fulfillment and settlement

Original order: **500 spacers × USD 12.50 = USD 6,250**. Original promised ship date: January 5, 2027. Required arrival: January 8. Both original promises are preserved to measure the failure rather than moving the target.

| Fictional date | Event | Result |
|---|---|---|
| 2026-12-07 | Order review completed | PO, drawing and production plan reviewed within the scenario |
| 2027-01-04 | SIM-SHIP-001 | 300 shipped; 200 still backordered. Customer informed of material delay. Order remains In production, with no complete-order ship date. |
| 2027-01-04 | SIM-INV-001 | USD 3,750 invoiced for 300; Net 30, due February 3 |
| 2027-01-06 | First delivery | 300 received; 200 remain undelivered |
| 2027-01-07 | SIM-SHIP-002 | Remaining 200 shipped; final order ship date is two calendar days late |
| 2027-01-07 | SIM-INV-002 | USD 2,500 invoiced for 200; Net 30, due February 6 |
| 2027-01-11 | Final delivery and feedback | All 500 accepted in the simulation; final 200 arrived three calendar days late, disrupting a fictional assembly plan |
| 2027-02-03 | SIM-PAY-001 | USD 3,750 received on time; USD 2,500 still outstanding |
| 2027-02-08 | Collections follow-up | Second invoice overdue; fictional customer promises settlement February 10 |
| 2027-02-10 | SIM-PAY-002 | USD 2,500 received four calendar days late; balance becomes zero |
| 2027-02-17 | Next action, still open | Review satisfaction and ask about a reorder; no repeat order invented |

Net 30 uses calendar days and no weekend extension for this sample; February 6 is the second invoice's contractual due date. No late fee is assumed. All quoted quantities were invoiced exactly once at the accepted price. The sample assumes zero tax and no freight billed to the customer solely to keep training totals explicit; this is not a tax determination.

The consolidated simulated inspection reports 500 inspected, zero rejected and zero reworked. The first 300 are assumed inspected before shipment; the remaining 200 before January 7 shipment. There is no genuine inspection certificate. The customer accepts the parts but reports the late-delivery disruption. Corrective action: reserve material before promising a date and communicate shortages earlier.

## Estimated versus actual job profit — all amounts simulated, USD

| Component | Quote estimate | Final job cost | Difference |
|---|---:|---:|---:|
| Material | 1,250 | 1,300 | +50 |
| Setup / programming | 500 | 500 | 0 |
| Machining | 1,500 | 1,600 | +100 |
| Inspection | 400 | 450 | +50 |
| Packaging | 100 | 100 | 0 |
| Overhead | 500 | 500 | 0 |
| Expedited freight absorbed by seller | 0 | 200 | +200 |
| **Total cost** | **4,250** | **4,650** | **+400** |
| **Order value** | **6,250** | **6,250** | **0** |
| **Job profit** | **2,000** | **1,600** | **−400** |
| **Job margin** | **32.0%** | **25.6%** | **−6.4 percentage points** |

Job profit uses all listed job costs, including allocated overhead and absorbed freight. It is not company net income or a determination of accounting revenue recognition. Expected opportunity value, booked order value, invoiced amount and collected cash are different measures of the same USD 6,250 sale; **do not add them together**. Invoice and payment amounts are stored in integer cents to avoid fractional-cent ledger entries.

## System changes made

- **Shipments:** multiple shipment rows per order, quantities, ship/delivery dates, fictional tracking references and an exception reason. The order's shipping status and final ship date update from its shipment ledger; a partial shipment cannot mark the full order shipped. Arrival performance is measured separately from shipping performance.
- **Invoices:** one invoice per shipment in this deliberately limited workflow, unique invoice number, issue date, due date, currency and amount. An invoice must match its shipment's quantity at the accepted order price. Taxes, additional charges, credits and combined invoices are not modeled by this exercise.
- **Payments:** separate receipts linked to invoices, supporting partial settlement and calculating the final paid date, remaining balance and calendar days late. Full collection does not erase late-payment history.
- **Order costs:** seven itemized actual-cost allocations. Insert, update and delete operations refresh the existing Orders actual-cost total. Actual cost cannot be manually changed to conflict with this ledger.
- **Fulfillment history:** ten dated exception, shipment, billing, collection and feedback events. Existing sales-stage history remains the original prospect-to-booking record.
- **Summaries:** `invoice_balances` and `order_closeout` SQL views avoid duplicated totals from joining multiple shipments and payments. Closeout distinguishes unshipped, partially shipped, delivered, partially billed and paid states. Estimated cost is allocated by order quantity when an order fulfills part of a quote.
- **Guards:** SQLite rejects overshipments, overpayments, inconsistent invoice amounts, invalid dates, dates preceding related transactions, fractional-cent amounts, mismatched currencies and mixing real/test records. Parent order terms cannot silently change underneath fulfillment records.
- **Follow-up:** original order-review and feedback tasks are marked completed in the fictional timeline, the overdue-payment follow-up is recorded, and one satisfaction/reorder review remains open. Company, pipeline, opportunity and funnel-summary next-action dates agree on February 17.

## Where to inspect it

Open `saif_customer_management.xlsx` and review **Shipments, Invoices, Payments, Order costs, Fulfillment history, Invoice balances, Order closeout**, plus the updated **Orders, Quality, Follow-ups, Interactions, Pipeline** and **Dashboard** sheets. Read the workbook's warning and snapshot date first.

New summary sheets and final closeout dashboard values are **saved snapshots**, not live Excel formulas. Recalculate those summaries from SQLite after changes; the two files still do not synchronize automatically. The script refuses to export over workbook-only edits in the existing mapped CRM sheets. Excel's existing margin/on-time formulas remain and recalculate when opened; they have not been evaluated by a spreadsheet application here.

SQLite `invoice_balances` and `order_closeout` always reflect the currently recorded ledger, including all recorded payment dates. They are not historical as-of queries. For historical aging, filter invoices by issue date and receipts by receipt date before calculating balances. Example checkpoints in this scenario: January 6 has only invoice 1 issued and USD 3,750 outstanding; February 8 has USD 2,500 overdue; February 10 has zero outstanding. Filter `is_simulated=0` and a single currency for real reporting. The existing real Dashboard metrics continue to exclude all training rows, including quality records.

## Reproduce and test

From the repository root, with Python and openpyxl installed:

```sh
python3 customer-management/run_sample_sale.py
python3 customer-management/complete_sample_sale.py
python3 -m unittest discover -s customer-management -p 'test_sample*.py' -v
```

Both scripts detect their completed scenario marker and leave subsequent edits alone. Closeout backs up both artifacts before writing, requires the original sample order to still be unfulfilled, and refuses a workbook/database mismatch instead of overwriting independent workbook edits. Backups remain in ignored `customer-management/backups/`. Do not delete scenario markers to replay over edited data. The workbook and database were updated together for this exercise; neither script is a general-purpose synchronization tool.

The tests use isolated generated copies to check initial booking, partial shipment, partial/late payment, final reconciliation, date/amount/relationship guards, simulation isolation, other-company preservation, workbook/table parity, protection of workbook-only edits and repeated-run behavior. They also inspect the checked-in artifact pair for consistency.
