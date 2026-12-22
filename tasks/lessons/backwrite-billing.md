# Lessons — Backwrite and billing

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

---

## A Check That Rounds Each Row Before Adding Reports a Mismatch Excel Does Not Have — Sum the Way the Book Sums, and the Criterion Is the User's Sentence, Not Mine

**Session:** Lee, billing book 2610 month-end check — "Wait. I think you are wrong … Crispin, if I highlight the lines for net on the cleaned tab, comes out to 5280.13. That's exactly what the affidavit shows" (2026-11-02)

**Rule:** `check_billing_book.py` quantized every Station Net to cents (needed for row MATCHING)
and then also summed those quantized values for the totals, so a column of 100.0025s printed
5,280.00 while the affidavit footer and Excel's SUM of the same CLEANED cells both say
5,280.13. I reported "rows/CLEANED 5,280.00 vs printed 5,280.13" as a rounding problem, and
started tracing the gross-up path, when the affidavit and CLEANED agreed to the cent. Lee's
criterion is one sentence: the affidavit's net must equal the CLEANED net for that contract.
Sub-cent per-spot nets are not a defect under it.

**How to apply:**
1. A reconciliation totals the way the artifact it checks totals: raw cell values for Excel
   SUMs, quantized values only for matching keys. Say which one a printed number is.
2. Before calling a cents difference a problem, reproduce the user's own check (highlight the
   rows, read the footer); if they agree, there is no problem to trace.
3. Ask for the pass/fail sentence before proposing a fix to the pipeline; "I have got to fix
   whatever is introducing these rounding errors" was retracted once the totals agreed.

---

## A Column Named "Month" Held the AIR DATE on Half the Contracts — a Label Hid It; Changing the Key to the Raw Value Exposed It. Normalise a Key to What Its Name Says Before Grouping On It

**Session:** Lee, Resorts World one-click backwrite "backwrites the monthly amounts horribly" (2026-10-24)

**Rule:** EtereBridge's `Month` column is the broadcast-month date (the 1st) for Broadcast
contracts and the raw AIR DATE for Calendar contracts; its own workbook formats the cell
mmm-yy, so the two shapes were indistinguishable on screen. For years the breakdown keyed on
`strftime("%B")`, which collapsed the day for free. The 10/12 chronological-sort fix keyed on
`m.date()` ("the broadcast-month date") and was tested on rows that were already the 1st, so
every Calendar contract since then listed one row per air date (RWNY: 70 rows, $0 rows for
bonus-only days) while Broadcast contracts stayed correct. Same family as 9/30 DATESTART vs
DATA_INIZIO and 10/16 ORA_FINE vs ORA_FINEF: a column's name is not its contents; read a row
from each PRODUCER (here Broadcast and Calendar) before keying on it.

**How to apply:**
1. A grouping key is derived by one helper that enforces the key's definition
   (`_month_key` = first of the month), never the column value as-is; both aggregation
   sites (SC breakdown in `generate_excel`, Sheet1 pivot in `_fill_pivot`) use it.
2. When changing a key from a label to a raw value, list every producer of that value and
   fixture a row from each; the 10/12 test used hand-written 1st-of-month rows and so could
   not see the Calendar shape. `test_calendar_rows_carrying_air_dates_collapse_to_one_row_per_month`
   now carries air-date rows.
3. Diagnostic signature: a per-month table with more rows than months, repeated month
   labels, and `$-` rows (days that aired only bonus spots).

## A Parser's Line Fields Were Never Read by the Bridge, So the Backwrite Built a $0 Confirmation — and a Bookend Row at the LINE Rate Bills the Pair Twice

**Session:** Lee, Imprenta PGE WS 26Q4 (3185) one-click backwrite: "Gross: run sheet $7,528.96 vs SC lines $0.00" (2026-10-20)

**Rule:** Two defects behind one popup. (1) `ImprentaLine` (and `LexusLine`) store money as
`rate_net`/`rate_gross` and spots as `spots_by_week`; the generic `_normalize_line` reads
`rate|gross_rate|net_rate|…` and `weekly_spots|total_spots|…`, so every Imprenta manifest since
the one-click pipeline shipped (April) carried its lines at $0 / 0 spots, and the SC tab summed
$0 against the run sheet. TS 26Q4 (3167) had the same manifest and was archived to Used/ by
hand. (2) The run sheet was ALSO wrong: a bookend line is entered as N pairs at the pair rate
(16 x $117.64 for 32 IO spots at $50 net) and Etere places two rows per pair, so the placement
CSV's row-at-line-rate billed $7,528.96 for a $3,764.48 order. Etere's own
`ContrattiImportiGiornalieri` is N x IMPORTO, and Lee's billed PGE tabs carry each aired half
at IMPORTO/2 (WSQ3 $58.82, TSQ3 $29.41) — he had been halving by hand every month. I first
read "PGE" as Puget Sound Energy from the previous week's Vida work and spent minutes in the
wrong parser; Lee: "I have no idea where you got puget sound out of all of this."

**How to apply:**
1. A parser with its own field names needs its own normalizer, and the registry is swept
   structurally: `tests/unit/test_parser_bridge_line_fields.py` fails any registered parser
   whose line dataclass has a money/spot field under a name the generic normalizer cannot
   read (TCAA_AV has no money field at all and passes). Imprenta/Lexus now go through
   `_normalize_net_weekly` (NET rate + `rates_are_net`, the iGraphix rule).
2. A manifest whose IO detail has lines but no money and no spots is a normalizer miss, not
   an order: `awaiting_backwrite_generate` re-parses the IO from Entered/ and rewrites the
   manifest (`_refresh_manifest_io_detail`), so the fix reaches an already-entered order on
   the retry without re-entry.
3. The gross a PLACED row bills depends on the line's placement shape: Top AND Bottom =
   half the line rate per row (`placed_row_rate`); Top-only, Bottom-only and rotation keep
   it. Verify a run sheet against Etere's N x IMPORTO (CIG), never against itself.
4. Before touching a parser, read the client name off the PDF the user named, not off the
   last order in memory; one `ls` of `!Orders` would have settled it.
5. Rehearsal that proved it: `build_placement_csv_from_db(3185)` + the fixed bridge detail
   through `generate_excel` reconciles at $3,764.71 / $3,200.00 on all three totals.

## A Calendar Contract Backwritten as Broadcast Silently Drops Its Month-Boundary Spots — The Billing Type Comes From Etere, Not the Operator

**Session:** Sky River 2608-034, one aired 8/31 spot missing from the affidavit (2026-09-03)

**Rule:** Calendar August ends 8/31; broadcast August ends 8/30 (broadcast September starts Mon
8/31). Three Calendar contracts (CENTROMEDIA 317) were backwritten by hand as Broadcast, so the
8/31 spot was tagged Sep-26 and fell off the August invoice; the totals reconciliation could not
see it because the affidavit's own total was internally consistent. Only the days where calendar
month != broadcast month (the 1st..first-Monday tail, or the last days of a month) are ever
affected, so the error is invisible on most months and most contracts.

**How to apply:**
1. Billing type is a property of the CONTRACT in Etere (`CONTRATTITESTATA.CENTROMEDIA`,
   316 Broadcast / 317 Calendar), never an operator choice. The one-click path already reads
   it and refuses when unset; the legacy `/backwrite` page now pre-selects it from Etere and
   pops a confirm when the dropdown disagrees (`/backwrite/etere-billing-type`).
2. Audit = diff the Commercial Log's Billing Type column (Y) per contract against CENTROMEDIA
   (the live log holds only unbilled rows; use `Commercial Log - Backup.xlsx` for billed
   ones), then list Calendar contracts with STATUS Q spots on boundary days. Both queries are
   in the 2026-09-03 session; a mismatch with zero boundary spots is label-only.
3. Reconciling an invoice: match every Etere placement (trafficPalinse→TPALINSE) to an
   affidavit row by date + time-out (±90 s); the leftover IS the missing spot. Aired =
   STATUS 'Q' (or 'D' intraday); 'A' is aborted.

---

## Commercial-Log "Agency" Column (Z) Is Agency-ATTACHED, Not Commission — and Only Ever "Agency"/"Non-Agency"

**Session:** Crispin backwrote as "direct" in col Z (2026-07-22)

**Rule:** Commercial-log **col Z ("Agency")** holds ONLY `Agency` or `Non-Agency`
(distinct from col Y "Billing Type" = Broadcast/Calendar). Backwrite emitted the
invalid `Direct`, derived from **commission** (`P_AGENZIA > 0`) — so a 0%-commission
**agency** order (Crispin / Bay Area AQMD) was mislabeled. Agency-vs-not is whether
an **agency is ATTACHED** (`CONTRATTITESTATA.AGENZIA > 0` / `header.agency` present),
NOT whether a commission exists. A 0-commission agency is still `Agency`.

**How to apply (backwrite):**
1. From-DB path (`orders.py::awaiting_backwrite_generate`): derive `agency_flag`
   from `ct.AGENZIA` (agency id), not `ct.P_AGENZIA`. Values `Agency`/`Non-Agency`.
2. All emission sites use `Non-Agency` (never `Direct`): `backwrite.py` prefill,
   `transformer.py` parse-SC default.
3. `transformer._canon_agency()` is the single canonicalizer — maps any input
   (incl. legacy `Direct`, blank, `client`) to `Agency`/`Non-Agency`; applied to
   `user_inputs["agency_flag"]` and the EB `Agency?` passthrough so old manifests
   with `Direct` self-correct. Gross-up/broker still key on the real `agency_fee`
   (0 for a no-commission agency → no gross-up, broker fees 0).

---

## "Penny-Accurate" Means EXACT — Never Round the Gross Rate; Feed the Backwrite the NET Rate + `rates_are_net`

**Session:** iGraphix (Sky River) backwrite gross-up (2026-07-21)

**Rule:** The backwrite's Net Amount is what we bill the customer and MUST equal
the IO net to the penny — a green check within $0.02 is a FAIL, not a pass (Lee:
"we aren't trying to get CLOSE"). The killer is rounding the *gross* rate to 2
decimals: `$52.94 × 18 × 0.85 = $809.98`, not `$810.00`. The clean number is the
*net* per spot ($45.00); the gross ($52.9411…) must stay full-precision so the
round-trip lands exactly. Excel money cells are formulas (no `round()`), so the
ONLY thing that must carry full precision is the gross unit rate.

**What was wrong:** iGraphix pre-grossed and rounded (`round(net/0.85, 2)`) and
its normalizer omitted `rates_are_net` + handed the backwrite that rounded gross.
So the backwrite skipped gross-up and billed the rounded value. Unlike
intertrend/mediasol, whose io_detail carries the **net** rate + `rates_are_net=True`.

**How to apply — any net-rate agency parser:**
1. `_normalize_<agency>` (parser_bridge.py) MUST set `"rates_are_net": True` and
   put the **net** per-spot rate on each line (`net_total / paid_spots`), NEVER a
   pre-grossed/rounded rate. Etere entry can still store gross — that's separate.
2. The backwrite's auto gross-up fallback maps `{Etere-rounded-gross: net}` (not
   `{net: net}`) so BOTH the SC tab (reads IO net) and the run sheet (reads
   Etere's rounded gross) gross to full precision. Key = `round(net/(1-fee), 2)`
   reconstructs exactly what Etere stored.
3. Verify by generating the real from-DB workbook and asserting SC net AND run
   sheet net both equal the IO net to the penny — reconstruct via the formulas,
   don't eyeball the cached cell.

**Related:** the estimate/purchase number lives in `CONTRATTITESTATA.CUSTOMERREF`
(the customer order ref set at entry) — pre-fill the backwrite Estimate field
from there, not a `\d{4,}` scrape of the description.

**Two backwrite generate paths exist — fix BOTH or you've under-fixed:**
1. **Manual `/backwrite` page** — `backwrite.py::backwrite_generate` (from-DB
   search or uploaded CSV). Gets `io_detail` ONLY if the user also drops the IO
   PDF; the from-DB search alone has no IO, so it can't know rates are net.
2. **One-click** — `orders.py::awaiting_backwrite_generate` (awaiting-queue →
   review modal). Reads the manifest, which carries `io_detail` + `rates_are_net`,
   so it grosses up automatically. Modal contact/estimate prefill is a THIRD
   endpoint (`awaiting_backwrite_contact`).
The gross-up mapping and the CUSTOMERREF estimate fallback had to be applied in
all of these. When you change backwrite gross-up/estimate logic, grep for every
`gross_up`/`rates_are_net`/`estimate` site across `backwrite.py` AND `orders.py`
— they were copy-paste siblings and drift silently.

---

