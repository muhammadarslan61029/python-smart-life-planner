| Test Case ID | Description | Input | Expected Result | Actual Result | Status |
|---|---|---|---|---|---|
| TP-01 | Normal trip total (hand-calculated) | Murree, 4 travellers, 3 days/2 nights, Standard, from Lahore | Total PKR 106,480; PKR 26,620 per person | Total PKR 106,480; PKR 26,620 per person | PASS |
| TP-02 | Transportation = cost x travellers | Murree Private Car PKR 5,500 x 4 | PKR 22,000 | PKR 22,000 | PASS |
| TP-03 | Rooms = ceiling(travellers / capacity) | 5 travellers, Murree room capacity 4 | 2 rooms | 2 rooms | PASS |
| TP-04 | Zero-night trip has zero accommodation | 3 days / 0 nights | Accommodation PKR 0 | Accommodation PKR 0 | PASS |
| TP-05 | Budget exactly equal to cost | Budget PKR 106,480 | Exactly Within Budget, remaining PKR 0 | Exactly Within Budget, remaining PKR 0 | PASS |
| TP-06 | Budget PKR 1 below cost | Budget PKR 106,479 | Over Budget, shortage PKR 1 | Over Budget, shortage PKR 1 | PASS |
| TP-07 | Budget PKR 1 above cost | Budget PKR 106,481 | Within Budget, remaining PKR 1 | Within Budget, remaining PKR 1 | PASS |
| TP-08 | Emergency allowance makes plan unaffordable | Budget = subtotal PKR 96,800 (10% emergency not covered) | Over Budget, shortage PKR 9,680 | Over Budget, shortage PKR 9,680 | PASS |
| TP-09 | Invalid budgets rejected | '', 'abc', 0, -5 | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| TP-10 | Invalid traveller counts rejected | 0, -2, 'x', 51 (max 50) | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| TP-11 | Invalid days rejected | 0, -1, 'x', 31 (max 30) | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| TP-12 | Nights greater than days / negative nights rejected | 3 days, 4 nights; 3 days, -1 nights | ValidationError for both | ValidationError; ValidationError | PASS |
| TP-13 | Unknown destination rejected | Destination 'Atlantis' | Clear error message, no crash | NotFoundError: Unknown destination 'Atlantis'. Available destinations: Murree, Nathiagali, | PASS |
| TP-14 | Alternatives are recalculated and all fit the budget | Hunza, 5 travellers, 5d/4n, budget PKR 320,000 | Every ranked alternative total <= budget | 14 alternatives, max total PKR 312,400 | PASS |
| TP-15 | No affordable destination | Budget PKR 1,000, 4 travellers | No alternatives recommended, clear explanation | 0 alternatives; destinations fitting: 0 | PASS |
| TP-16 | Multiple parameters changed together | Travellers 4->6, days 3->4, nights 2->3, budget 300,000 | Draft total recalculated to PKR 218,460; confirmed plan untouched | Draft total PKR 218,460; confirmed still PKR 106,480 | PASS |
| TP-17 | Cancelled change keeps previous plan | Modify budget then cancel | Confirmed plan unchanged, no pending changes | travellers=4, pending=False | PASS |
| TP-18 | Confirmed change is saved to JSON | Modify travellers to 6, confirm, reload app | Saved plan has 6 travellers after restart | saved travellers: [6] | PASS |
| BM-01 | Create valid monthly budget | 2026-11, Home & Kitchen, PKR 100,000 | Budget created with default categories | Home & Kitchen, 11 categories | PASS |
| BM-02 | Invalid budget amounts rejected | 0, -500, 'abc', '' | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| BM-03 | Duplicate category rejected | Add 'Grocery' again | DuplicateError | DuplicateError | PASS |
| BM-04 | Custom category accepted, invalid rejected | 'Pets' vs '123' | Pets added; '123' rejected | Pets in categories: True; '123' -> ValidationError | PASS |
| BM-05 | Totals, remaining balance, savings % | Planned 70,000; actual 38,500 + 40,000 | Planned 70,000, actual 78,500, remaining 21,500, savings 21.5% | planned 70,000, actual 78,500, remaining 21,500, savings 21.5% | PASS |
| BM-06 | Category overspending detected | Grocery planned 30,000, spent 38,500 | Grocery flagged, over by 8,500 | Over budget, difference -8,500 | PASS |
| BM-07 | Overall overspending | Total 10,000; spend 12,000 | Overall overspend 2,000, savings 0 or negative flagged | overall overspend PKR 2,000 | PASS |
| BM-08 | Zero savings / all money allocated | Planned = total 100,000, spent 100,000 | Savings 0, unallocated 0 | savings 0, unallocated 0 | PASS |
| BM-09 | Planned amounts exceed budget | Planned 120,000 on 100,000 | Flagged as over-allocated (no crash) | over-allocated=True | PASS |
| BM-10 | Update / delete nonexistent expense | ID 'EXP-999' | NotFoundError for both | NotFoundError; NotFoundError | PASS |
| BM-11 | Duplicate and negative/non-numeric expenses | Same ID twice; -50; 'abc' | DuplicateError; ValidationError; ValidationError | DuplicateError; ValidationError; ValidationError | PASS |
| BM-12 | No expense records | Budget with zero expenses | Actual 0, savings = total available | actual 0, savings 100,000 | PASS |
| FP-01 | Budgets saved and reloaded | Create budget + expense, restart app | Same budget and expense after restart | 1 expense(s), actual 500 | PASS |
| FP-02 | Corrupted budgets.json handled | budgets.json = '{not json' | App starts with empty budgets and a warning | 0 budgets, 1 warning(s) | PASS |
| FP-03 | Missing / empty data files | Delete trips.json, empty budgets.json | App starts normally with empty records | 0 trips, 0 budgets | PASS |
| PDF-01 | PDF refused before confirmation | Generate trip PDF for an unconfirmed draft | NotConfirmedError, no file created | NotConfirmedError | PASS |
| PDF-02 | Trip PDF contents, footer on every page | Confirmed 30-day trip (multi-page) | Every page shows GitHub, email, report ID and page number | 6 pages; footer on all: True | PASS |
| PDF-03 | PDF figures match application calculation | Murree reference trip | PDF shows PKR 106,480 and PKR 26,620 | PKR 106,480 and PKR 26,620 present: True | PASS |
| PDF-04 | Missing reports folder is created; no overwrite | Generate two PDFs in the same second | Folder created, two distinct files | True (2 distinct files) | PASS |
| PDF-05 | Monthly budget PDF after confirmation | Confirmed Home & Kitchen budget | PDF contains report title, budget type and remaining balance | all present | PASS |

<!-- 38/38 scenario rows passed -->
