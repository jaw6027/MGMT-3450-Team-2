# Simulated sale: TOTAL CHAOS Fabrication

**Update:** The [fulfillment and payment continuation](sample-closeout.md) now completes this fictional order as of 2027-02-10. The booking-stage timeline and figures below are retained as history. Current artifacts show two shipments, two paid invoices, USD 4,650 final cost, USD 1,600 job profit and the next follow-up on 2027-02-17. No real transactions occurred.

**SIMULATED — classroom test only.** The company name and original prospect ID 1 come from the existing directory. Every request, specification, date, price, capability assessment, acceptance, PO and sales event below is invented. No company was contacted. No real buyer, supplier approval or machining capability has been verified. This CNC example exercises the earlier automotive prospect system; it does not establish a fit with Saif's aviation-parts supply business.

The workbook and database now contain these sample records, marked `is_simulated=1`. Workbook sample rows are yellow. The Companies and Pipeline rows show a simulated Customer / Trial order; their factual verification flags remain unconfirmed. Original company, qualification and pipeline values are retained in database metadata `SIM-TC-001`. The other 44 companies are unchanged. Original `companies.csv` and `qualification.csv` remain historical snapshots, not synchronized transaction exports.

## Scenario timeline — all events are simulated

| Date | Stage | Reference / result |
|---|---|---|
| 2026-12-01 | Prospect | TOTAL CHAOS Fabrication selected from the existing 45-company list |
| 2026-12-01 | Qualification | Assume a purchasing role requests an outsourced spacer, a fictional drawing is reviewed, and sufficient material, inspection capability and capacity are available. These assumptions are not real evidence. |
| 2026-12-02 | RFQ | SIM-RFQ-TC-001, 500 spacers, delivery required 2027-01-08 |
| 2026-12-03 | Quote | SIM-Q-001 submitted: USD 12.50 each; total USD 6,250 |
| 2026-12-04 | Acceptance / order | Fictional SIM-PO-TC-001 accepts the quote and drawing; internal order SIM-SO-001 booked |
| 2026-12-04 | Follow-up arranged | Open review due 2026-12-07; delivery-feedback task due 2027-01-11 |

These dates describe a fictional scenario, including future events. The Stage history sheet and `sales_stage_history` table preserve each transition. Follow-up is scheduled, not completed. Final pipeline stage is Trial order, opportunity status Won, conversion status Trial booked. There is no shipment, invoice, payment, approved-supplier status or repeat-customer conversion.

## Sample RFQ — SIMULATED, not sent

> From: SIMULATED purchasing role at TOTAL CHAOS Fabrication (no invented person or contact address).
>
> Please quote 500 pieces of training spacer SIM-TC-500, drawing revision A, in one lot. Material: 6061-T6 aluminum. OD 25.00 ±0.05 mm; bore 10.20 +0.10/-0.00 mm; length 15.00 ±0.10 mm. Maximum surface roughness Ra 3.2 micrometers. Deburr and break edges 0.2–0.5 mm; no coating. Supply a material certificate, first-article dimensional results and final sampling report. Submit price, lead time and payment terms by December 3, 2026. Required arrival: January 8, 2027. Identify any exceptions before acceptance.

There is no actual engineering drawing. The dimensional description is a training specification and cannot authorize manufacturing.

## Sample quote — SIMULATED

| Field | Value |
|---|---|
| Quote / RFQ | SIM-Q-001 / SIM-RFQ-TC-001 |
| Quote date / expiration | 2026-12-03 / 2026-12-10, inclusive |
| Part / revision | SIM-TC-500 / A |
| Quantity / unit price | 500 / USD 12.50 |
| Extended price | USD 6,250.00 |
| Estimated job cost | USD 4,250.00 |
| Estimated gross profit / margin | USD 2,000.00 / 32% |
| Lead time | 20 business days after accepted PO and approved drawing; weekends, Dec 25 and Jan 1 excluded |
| Planned ship / required arrival | 2027-01-05 / 2027-01-08; assumed three-day transit |
| Payment | Net 30 from invoice, subject to credit approval |
| Exclusions | Freight and tax excluded; no separate setup charge; USD only |

Fictional cost estimate: material USD 1,250 + setup/programming 500 + machining 1,500 + inspection 400 + packaging 100 + overhead 500 = USD 4,250. Estimated machining: 25 hours. No actual cost or capacity booking is asserted.

## Sample order and follow-up — SIMULATED

Fictional customer PO SIM-PO-TC-001 accepts SIM-Q-001 on 2026-12-04, before its expiration. Internal order SIM-SO-001 is a booked Trial for 500 pieces at USD 12.50, total USD 6,250. Opportunity expected revenue and booked order value both equal USD 6,250; they represent the same sale and must not be added together. Booked order value is not recognized revenue. Actual costs and ship date remain blank.

The training owner has two open tasks: confirm PO/drawing/material/production slot on 2026-12-07, then check delivery and feedback on 2027-01-11 after shipment. Company, opportunity and pipeline next-action dates agree with the earliest task.

## Problems found and changes made

| Gap | Implemented fix |
|---|---|
| Integer RFQ ID existed, but no external RFQ number | Unique `rfq_reference`; sample SIM-RFQ-TC-001 |
| Customer PO existed, but no internal order number | Unique `order_reference`; sample SIM-SO-001 |
| Quote/order totals lacked explicit unit prices | Added `unit_price`; SQLite guards check quantity × price against total |
| Pipeline stored only its latest stage | Added six dated, referenced stage-history entries |
| Won opportunity did not distinguish trial from repeat conversion | Added `conversion_status`; sample Trial booked |
| Invented transactions could inflate the real dashboard | Added simulation flags, labels, yellow workbook rows, separate training metrics, and real-metric exclusions |
| Quote expiration was nullable and chronology unchecked | SQLite insert/update guards require valid expiration and check acceptance timing; order ship date cannot precede order date |
| Records could cross between real and test sales chains | SQLite guards reject mismatched simulation flags between linked transactional records |
| Next follow-up and expected revenue existed but were unused | Populated both; added `sales_funnel_summary` view linking stage, conversion, expected/booked values and earliest open follow-up |

The dashboard has 44 non-demo prospect rows plus one real prospect used as the simulated customer; there are still zero established real customers. Do not delete or reinterpret the company's real identity. Use `is_simulated=0` for real transaction reports and inspect retained baseline metadata when reviewing the sample company's original real status. The funnel summary exposes the flag and currency; always filter both before aggregating. Existing quote/order calculation views also expose `is_simulated` and require filtering.

SQLite enforces the new guards; Excel is an independent editable copy and does not enforce all database constraints. There is still no automatic synchronization. The exercise updates both copies together once. Workbook formulas recalculate when opened in Excel; cached formula results are not supplied by openpyxl. No spreadsheet calculation engine was used to evaluate them.

## Reproduce and validate

From the repository root:

```sh
python3 customer-management/run_sample_sale.py
python3 -m unittest discover -s customer-management -p 'test_sample_sale.py' -v
```

The application script backs up both artifacts locally and refuses to modify the selected company if existing sales activity is detected. A second invocation detects the scenario metadata and leaves later edits untouched. Do not remove the marker to replay against edited records. The original three generators remain for new empty directories only; they do not rebuild this demonstration automatically. Tests generate an isolated original dataset, apply the exercise, and validate relationships, simulation isolation, rejection of invalid records, totals, workbook parity and replay behavior.
