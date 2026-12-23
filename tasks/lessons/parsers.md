# Lessons — Parsers (reading order documents)

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

---


## The December Sweep for a Single-Year Assumption Was Done on ONE Parser (2026-12-23)

**What happened.** On 12/10 Daviselen entered four contracts with January weeks in 2026 and the
lesson said "each December, sweep order AND traffic parsers for a single-year assumption". The fix
went into Daviselen only. On 12/23 RPM Thunder Valley 11146 (flight 12/28/26 - 3/28/27, columns
12/28, 1/4 ... 3/22) entered contracts 3359 and 3360 on January to March 2026: every column took the
flight start's year. Lee: "contracts 3359 and 3360 entered wrong - with 2026 finish dates", then
"please fix other parsers to not do this".

**What the sweep found (grep `year` in every `parsers/*_parser.py`, then read each hit).**
Same defect, three shapes:
- one year for every week column: RPM, Opad, HL BDR, Charmaine, Misfit, Imprenta, Fight the Bite;
- the year of the END or of the quarter for every column: Sagent, Impact (a 28-Dec column of Q1 2027
  became December 2027);
- one year for both ends of a flight or for every month column: Charmaine, TCAA added-value,
  Polaris, RWNY; Lexus put a 12/28 header of a January month in the January year.
Two parsers had a hard-coded `2026` default (Fight the Bite PDF, TCAA added-value) that would have
dated every 2027 order in 2026.

**Fix.** `parsers/week_years.py` holds the rules once: `roll_years` (year by position; a month that
falls back by half a year or more is New Year), `roll_years_back` (columns given the END's year),
`guess_year` (no year on the document: nearest to today, a Monday within half a year first; never
a constant and never "the current year"). `tests/unit/test_order_week_years.py` has one test per
parser. RPM also refuses an order whose week columns are outside the flight.

**How to apply.** A lesson that says "sweep every X" is not done until the grep over every X is in
the same commit. A new parser that reads month/day without a year imports `week_years`; it does
not write `date(year, m, d)` in a loop with one `year`. Not changed, still open: a year taken from
some OTHER date printed on the document (a proposal date in December for a January flight) on
Charmaine's sheets.

## A Plan That Reads the Real Clock Has Tests That Expire — Inject `today`, Pin It to the Day the IO Arrived, and Test the Trim on Its Own

**Session:** Lee, "I'm getting github errors" on a push that touched nothing near Graton (2026-11-03)

**Rule:** `TimeAdvertisingLine.get_etere_lines()` trims a first week that is already in the past to
its first spot day (`datetime.today()`), and the 10/31 tests asserted the untrimmed 11/02 dates.
They were green for two days and failed on 11/03 in CI and locally, on a commit about the Phoenix
recorder. The placeability test had a second latent error the trim exposed: a Friday-to-Friday
block (11/06-11/27, 21 days) was counted as three weeks by `(d1 - d0 + 6) // 7` while it holds
four Fridays, so a correct 8-spot block "could not place". Same family as the 9/29 "a buyer's
date cell carries the year it was typed with": a date derived from the clock at test-writing time
is a typo waiting for the calendar.

**How to apply:**
1. Any function whose output depends on the current date takes `today=` (default the real
   clock); callers in production pass nothing, tests pass a fixed date (`_RECEIVED`, the day the
   fixture arrived) and never read the clock.
2. The clock-dependent branch gets its OWN test with a `today` that triggers it (11/03: R opens
   11/05, F opens 11/06, spot counts unchanged), and the invariant test runs across several
   `today` values (received, after Monday, after the first week).
3. A week count for a block that starts on its first spot day and ends on its last is
   `days // 7 + 1`, never a rounded-up quotient.
4. When CI fails on a push, read the failing test NAMES before the diff: a test about a parser
   you did not touch, failing on a date assertion, is the calendar, not the push.

---

## A Day-Grid Cell Is a COUNT, Not a Mark — a Line Builder Keyed on the SET of Marked Days Hard-Codes 1/Day, and "Th 1x + Fri 2x" Becomes a Line That Can Never Place

**Session:** Lee, Graton 3232/3233 — "The first line has 1x on thursday and 2x on Friday. This was written as one line of 3 airings with a max of 1 per day. This never will place." (2026-10-31)

**Rule:** The Time Advertising parser read the M-T-W-T-F-S-S grid by x position and kept the
per-day counts, then `get_etere_lines` grouped weeks by `days_str` (the set of marked days) with
`per_day_max = 1` hard-coded. Every Graton IO before November carried only 1s, so the shape was
never exercised; the first `2` (Friday) produced 'RF, 3 spots, max 1/day' and 'WRF, 12 spots,
max 1/day' — 2 and 9 slots for 3 and 12 spots. The same morning's GROSS TOTAL fix had already
proved the money and the per-week totals; neither check can see an unplaceable line.

**How to apply:**
1. A line is `(days, per-day count)`: split each week's cells by their count, consolidate
   consecutive weeks on that pair, and set `max_daily_run` to the count. Assert per block
   `spots == count × |days| × weeks` and per row `Σ blocks == ordered spots`
   (`test_every_block_is_placeable_and_holds_every_ordered_spot`).
2. A fixture set whose cells are all 1 cannot pin a count rule; the November PDFs are the
   fixture for the 2, and an all-ones snapshot test pins that the split is a no-op there.
3. A dry run / gather summary that prints `N spots max K/day over D days × W weeks` lets the
   operator see `N > K·D·W` before entry; the gather printed spots and dates but not the cap.
4. Repair = Lee deletes the two wrong lines in the Etere app, then
   `scripts/reline_graton_2611_cantonese.py --apply` adds the three lines onto the existing
   headers (sibling separation/rowstatus copied, in-txn readback, 15 spots / row total asserted).

---

## One Regex Spanning Four Labelled Fields Breaks When the Agency Adds a Fifth — Match Each Label on Its Own; and a Grid That Fit on One Page Will Not Always (third appearance of "read every page")

**Session:** Lee, IW Group / Covered California OE Action 35569/35581/35588 — "I need to find out why these three parsers are not working" (2026-10-28)

**Rule:** IW's October export added `Market: Sacramnto-Stkton-Modesto` to the station line and
moved `Flight Dates` to its own line with the page count. The header was one regex that required
Station → Flight Dates → OrderNo → Date in that order on one line, so all three orders failed at
"header line not found". Behind that, the eight-line Chinese order continued its grid on page 2
(with the repeated order header above it and the Subtotal below), and the grid reader took
`pages[0]` only — the 7/22 SAGENT "read EVERY page" lesson and the 9/29 EQC "walk every header"
lesson, seen a third time. The two-line header had been in the 10/15 opAD lesson as a rule ("a
field regex ends at the NEXT label on the line or end of line") and was not applied here.

**How to apply:**
1. A labelled header is read field by field: `label:` → value → lookahead to the next known
   label or end of line (`_header_field`), each required field raising with ITS name. Any new
   field the agency inserts is then a no-op, and one it renames fails by name.
2. A grid reader walks every page that carries the grid header, keeps only the rows BELOW a
   continuation page's last header row (the whole order header repeats above it), drops
   `Page N of M` footers, and asserts the week columns sit at page 1's x positions before
   stitching (`_grid_rows`; shifted page-2 columns refuse). Reconciliation then runs over the
   whole order: 392 spots / $7,880 / monthly 60-104-228 matched the printed summary.
3. When the document names the market (`Market:` DMA), it becomes the gather's default
   (`_market_from_dma`: Sacramento → CVC) — a stated value, not an inference. `Station:
   Crossings TV` alone still offers no market.
4. Fixture every new shape the day it arrives (`tests/fixtures/iwcca/cca_355*_oe.pdf`), plus
   the no-op and tamper pairs; the six older fixtures parse identically.

---

## A Template Reader Built for ONE Client Is Gated on That Client — Gate the ROUTE on the Client and the READER on the Template, So the Next Client Is a Routing Line, Not a Parser

**Session:** Lee, Asian Law Caucus ACoM proposal held pending approval — "whatever we need to do to tweak the ACM parser to accept this order as ACM, let's do that now" (2026-10-28)

**Rule:** The CBM parser (10/26) read Charmaine's ACoM proposal template but gated the reader
itself on `AMERICAN COMMUNITY MEDIA: SOS`, and the "ACM parser" read only ACM's own Excel
workbook. Two days later the same template arrived for another ACM client and nothing could
read it: the scanner sent it to the Charmaine parser (0 orders), the CBM reader refused on the
gate, and behind the gate four smaller shape differences waited (a single date-RANGE column
`10/30-11/3` instead of `26-Oct` weeks, a Production row inside the Paid total, no Bonus
footer or column on a paid-only sheet, a summary by LANGUAGE rather than by market). Lee's
operating rule makes the split explicit: the agency line's client decides the order type (SOS →
CBM, anything else → ACM; "if this is CA Black Media, Charmaine edits the PDF so the right
parser runs"), and one reader handles the template.

**How to apply:**
1. Detection keys on the party (`Agency: AMERICAN COMMUNITY MEDIA: <client>` → ACM, the SOS
   gate stays CBM's); the reader (`parse_acom_proposal`) takes any client and the CBM entry
   point is that reader behind its gate. One order type, one dispatcher, two readers
   (`parse_acm`: xlsx | pdf) — the Crispin rule — and BOTH call sites (service + bridge) use it.
2. Every "the sheet always has X" in a reader is a guess from one client's sheets: a Bonus
   footer, a Bonus Units column, Monday week columns, market-keyed summary rows. Make each
   optional with the reconciliation adjusted (Paid NET = airtime + production; Total Contract
   = airtime + production; summary rows by market OR language) rather than raising.
3. A clock-time end on the last day is Lee's split rule, not Viewpoint's trim: the day before
   keeps its full window, the last day gets its own line ending at the cutoff
   (`plan_cutoff_ranges`: 40 M-F spots over Fri/Mon/Tue → 27 through 11/2 at 14/day + 13 on
   11/3 4p-5p). Caps are computed per range from the ACTIVE days, never from the pattern width.
4. Separation stated on a sheet ("No separation requirement") only sets the DEFAULT offered;
   the value is Lee's at the prompt (3/0/0 here, like the Viewpoint political buys).
5. Rehearse before the order exists: `python -m browser_automation.acm_automation <pdf>
   --dry-run --cutoff 5p` writes header + lines + the Production box in a transaction, verifies
   CONTRATTISPESE, and rolls back; the fixture and tamper tests pin the sheet's own totals.

---

## A Buyer's Date Cell Carries the Year It Was TYPED With — Validate Dates Against What They Must Be (Monday, Ascending, Inside the Season), Never Take the Cell as Truth

**Session:** Lee, TH Media EQC 2026-2027 proposal — "it's detecting NEXT YEAR's months as 2026" (2026-09-29)

**Rule:** The EQC reader took each week-column date cell verbatim. The buyer built the January-
March columns by copying the October ones and changing month/day, so the cells said 01/11/2026 …
03/22/2026 — a Sunday, nine months BEFORE the 12/21/2026 column beside them — while the title
read "2026-2027 Flight schedule" and the month labels ran October→March. The gather offered a
26Q1 contract dated 01/11/2026 with code TH EQC 2601; Lee caught it at the prompt. Every value in
the sheet except the year digits said 2027.

**How to apply:**
1. A parsed date has PROPERTIES the domain fixes: a week-start is a Monday, columns ascend in
   time, a season title bounds the years. Check them all (`repair_week_years`); a cell that
   fails one is a typo, not data. Same family as "a missing time is never defaulted" and "map by
   header label" — the sheet's own structure is the oracle for its cells.
2. Repair only when the repair is DETERMINISTIC (roll a backwards date forward until it ascends)
   and re-verify the result (still a Monday, inside the season); anything else raises with the
   cell named. Print every repair in the gather (`⚠ sheet year corrected: …`) so the operator
   sees the sheet was wrong, not just that the tool was right.
3. Print dates with their YEAR in gather summaries (`1/11/27`, not `01/11`) — the `Weeks:` line
   had the bug in plain sight and hid it by format.
4. Commit the real workbook as the fixture the day the bug is found (`tests/fixtures/eqc/`), and
   pair the repair test with a no-op test: a corrected copy of the same sheet parses identically
   with zero repairs.
5. **Same sheet, twenty minutes later (Lee: "it only entered half the order ... There is a whole
   second row"):** the reader `break`-ed at the first footer ("Paid Units"), and the season
   proposal stacks a SECOND program table (Apr-Sep) below it. 26Q4 + 27Q1 entered; 27Q2 + 27Q3
   were never read. A parser must walk EVERY header it can recognise (`_read_blocks`), never
   stop at the first footer -- the SCWA "header is not always row 0" and SAGENT "read every
   page" lessons, seen from the bottom of the sheet instead of the top. Reconcile each table
   against ITS OWN footer (Paid Units / Bonus Units per column, Gross Amount) and raise; that
   guard alone would not have caught this (each table footed on its own), so ALSO print what
   was read in units the operator can compare with the sheet (`4 quarters ... 2 table(s)`), and
   let a re-run skip quarters already in Etere (`_existing_contract` -> "Skip this quarter?
   [Y/n]") so a partial entry is completed, not doubled.

---

## A Missing Time Defaulted to the Whole Broadcast Day — a Paid Line's Window Is Never Defaultable

**Session:** Lee, "I think I made some incorrect language entries" — RPM Muckleshoot 11062 (2026-09-22)

**Rule:** The RPM parser's wrapped-time regex listed five daypart codes (RT|DT|PA|WK|PT); an
`AV` (bonus) and an `LF` (late fringe) line whose end time wrapped to the next PDF line lost
their time (`???`), and `_parse_rpm_daypart` defaulted a missing time to `6a-12m`. Line 13,
the $57 Cantonese late news at 11:30p-12a, entered with 42 blocks across the whole day and a
description of `M-F ??? Chinese`; Lee saw only a language prompt he could not judge and
answered M/C. Fixed in place (window 23:30-23:59, one C block, LANG C; restore in
`logs/muckleshoot-3086-line13-restore-20260922.sql`) — nothing was placed yet.

**How to apply:**
1. A value that decides WHERE spots air (time window, days, market) is never defaulted when
   unreadable; the gather refuses and names the line (`"???" in daypart` guard). Same family
   as the `except: rate = 0` rule — a wrong default that looks like data is worse than a stop.
2. A code list copied from the rows you had (`RT|DT|PA|WK|PT`) is a guess about the vocabulary;
   match the SHAPE (`[A-Z]{2}\b`) and let the row's other columns validate it.
3. A line description drives the language-catalog prompt, so it must carry what the human
   needs to answer: keep the dialect (`Cantonese`/`Mandarin`) when the program names it.
4. When a user reports "wrong language entries", check the WINDOW and blocks of every
   suspicious line too — the language was the visible symptom, the window was the damage.

---

## The PROPOSAL and the OFFICIAL IO Are Different Documents — Same Order Type, Two Readers, and the Money Basis Flips

**Session:** Crispin official IO for BAAQMD, order 212735 rev 2 (2026-08-10)

**Rule:** We trained Crispin on Charmaine's Excel **proposal**; the agency then sent
the official **IO**, a "Brand Time Schedule" PDF (the same agency-system layout
Daviselen and Intertrend send) that nothing in the repo could read. Critically the
proposal quoted **net** ($120/$100 discounted) while the IO quotes **gross**
(141.18/117.65 = net ÷ 0.85). Entering the IO's numbers under the proposal's 0%
commission would have booked **17.6% more revenue than the deal**.

**How to apply:**
1. **One order type, one dispatcher, two readers.** `parse_crispin(path)` routes on
   extension into `parse_crispin_pdf` / `parse_crispin_xlsx`, both returning the same
   `CrispinOrder`. The automation and bridge never learn there are two formats. Do
   NOT fork a second OrderType — that duplicates the automation and drifts.
2. **Never fix a gross/net mismatch with a multiplier in the parser.** Rates enter
   verbatim from whichever document we read and the **ANAGRAF commission** nets them
   down (`lookup_customer_defaults=True`). Lee set Crispin 0% → 15% in ANAGRAF for
   exactly this; the "use the commission linked to the client/agency" rule is what
   makes mixing a net-quoting proposal and a gross-quoting IO safe at all.
   Diagnostic: rate ÷ 0.85 landing on a round number means the doc is gross.
3. **Detection order:** a Brand Time Schedule carries no agency name on page 1 (a
   14-word cover), so match `"Brand Time Schedule" + "<AGENCY>"` on **page 2**, and
   test it **before** Intertrend/Daviselen, which share the marker. Bump
   `_SCAN_CACHE_VERSION` — the scan cache keys on file signature, so stale
   classifications outlive the code fix.
4. **The file is parsed at TWO call sites — fix both.** Pointing the gather and
   `parser_bridge._REGISTRY` at the dispatcher was not enough:
   `OrderProcessingService._process_crispin_order` re-parses the source itself and
   still imported `parse_crispin_xlsx`. So the entire interactive gather ran clean
   (IO read, late start replanned, customer resolved, separation confirmed) and
   entry then died on `openpyxl does not support .pdf`. **A gather that succeeds is
   not evidence the handler agrees.** `tests/unit/test_order_processing_service.py`
   now AST-walks every `_process_*_order` for its parser imports and asserts they
   match the bridge's registered entry point — verify a structural test like this
   FAILS on the drift it was written for before trusting it.

**Four traps in the Brand Time Schedule layout itself:**
1. **Column regimes.** A long flight is split into ~13-week column blocks and every
   line prints **once per regime** — merge by LINE#. A page can carry **two
   regimes** (regime-1's summary, a `-----` divider, then regime-2's header
   mid-page), so bind each data row to the nearest **preceding** day-number header:
   per-REGION, never per-page.
2. **Zero cells are not printed.** A "3" only means SEP14 by its x-position. Match a
   cell to a column by **centre distance** (tol 8 against a ~19pt pitch), and map
   the FIELD columns by **header label** (`LINE#`/`DAY(S)`/…/`TOT`) so an added
   column is a no-op and a renamed one raises. Cluster rows on **raw** `top` floats.
3. **Flight dates are PER LINE** (the DATES column): M-F lines ended 10/30 while
   M-Su lines ran to 11/01, so an order-level `flight_end` stretches the M-F lines
   two days. Also **trim each line to its own flight** — a line is zero-padded
   across the other regime's 13 columns, so without trimming every line reports a
   26-week grid; spots outside the stated flight are a contradiction, so raise.
4. **A non-airtime row rides in the grid as an ordinary line** (`TRANSLATION COST`,
   1 unit @ $2,447.06, complete with a `:15` length and a `RO` daypart code). Rule:
   a row naming **no language** is not airtime; accept it as a charge only if it
   also names a recognisable cost, else **raise** — guessing either way is wrong.

**Reconcile three ways and RAISE** (the doc is its own oracle): per line
`sum(week cells) == the line's TOT`; per regime against the `PTS/WEEK` summary row's
cells, spots AND dollars; and the whole order against `<station> TOT`
(324 units / $23,529.94, hit exactly). **Verify guards by tampering the word
stream**, not by asserting they exist — a dropped cell, a cell slid one column, a
renamed header, a blanked rate and an unclassifiable row must each refuse, and a
no-op mutation must still parse or the negative tests pass for the wrong reason.

**Production money does NOT become a contract line** (Lee): it goes in the line
form's **Production box** — `add_contract_line(production_cost=…)`, SP params
`@production`/`@productionLabel` (label IS the charge DESCRIZIONE, and only
'Production'/'Dubbing' are visible to the proposals app). Etere writes the
CONTRATTISPESE row itself, dated the carrier line's flight start; ride the **first
paid** line so it sits on billable airtime. Backwrite is not tuned for a production
line, and a zero-spot carrier line reads as airtime there — that pattern is
reserved for **production-ONLY** orders. The SP is encrypted, so "the box writes a
charge" is an observation about historical rows, not a contract: re-read
CONTRATTISPESE **inside the transaction** and roll back on a mismatch, or the money
silently vanishes.

**A LATE order's start-date answer must drive max-per-day, not just the dates.** A
later start does not reduce the week's spots — it compresses them into fewer days, so
the truncated first week needs a **higher** cap than the full weeks behind it.
`add_contract_line`'s auto-calc divides by the day PATTERN's width (M-F → 5) and has
no idea the line opens on a Wednesday, so compute the cap **per range** and **split
the range** when the short week and the full weeks disagree — one IO line becomes two
Etere lines. Order 212735 started Wed 8/12 instead of Mon 8/10: 16 lines → **19**,
zero spots lost, each M-F daypart gaining an 8/12–8/16 line at **2/day** (Wed–Fri = 3
of 5 days) while M-Su lines didn't split (Wed–Sun still holds 4 spots at 1/day).
Rules: (1) the gather preview and the entry loop must walk **one planner object**
(`_line_plan`) so what the user approves is what gets written; (2) when a start date
makes spots undeliverable — a Saturday start on an M-F line, or skipping whole weeks —
list them, print `entered of ordered`, and require an explicit `y`, never enter short
silently; (3) assert the invariant `cap × available days >= spots_per_week` across
every weekday × day-pattern, or you hand Etere a line it can never fill; (4) the
prompt asks "**What date should this order start?**" and re-prompts until it parses
and lands inside the flight — it feeds every date calculation, so it fails where the
human is standing.

**Testing a PDF parser without authoring a PDF:** commit the real IO as a fixture
(9.5 KB, and it carries its own totals) and drive the negative tests by mutating
`extract_words()` through a `sys.modules['pdfplumber']` shim — it targets exactly
the layer that fails in the wild. `tests/conftest.py` MagicMocks pdfplumber suite-
wide, so swap the real library in with a **module-scoped fixture that restores the
mock on teardown** (verified by running the modules in both orders) — a permanent
replacement is the order-dependence trap that same conftest warns about.

---

## An Agency Inserting ONE Column Silently Zeroed Every Rate — Map by Header Label + Reconcile

**Session:** DART Aug/Sept entered $3,000 as $0 on every line (2026-08-07)

**Rule:** `dart_parser` read the rate from a hardcoded `row[3]` (col D). DART inserted
a **Length** column between Schedule and Rate, so D became `":15s"`, `Decimal(":15s")`
raised, and a bare `except: rate = Decimal("0")` turned the whole buy into free
airtime. Contract 3010 entered with **$0 on all 9 lines**. The same order exposed a
second positional assumption: only the FIRST week date was read and the rest
**synthesized** as `first + 7i`, so the sheet's real 8/17, **9/14, 9/21** columns
became 8/17, 8/24, 8/31 and the flight entered as 8/17–9/6 instead of 8/17–9/27 — spots
in the wrong weeks. Both silent. The April order (DART 2604, $2,000) had entered fine
because the sheet had no Length column yet.

**How to apply:**
1. **Map columns by HEADER LABEL, never by index** (`_COLUMN_LABELS` +
   `_find_header_row`). An agency adding a column is routine and must be a no-op; a
   *renamed* column must fail loudly (`_require_columns`) rather than fall back to a
   positional guess.
2. **Read every week date from its own header cell.** Week columns are NOT necessarily
   consecutive — this order skips four weeks. Never synthesize `first + 7i`.
3. **Never `except: → 0` on money.** `_money()` returns **None** for an unreadable
   cell and a paid line with `None` raises. A zero rate is a legitimate value (bonus),
   so it can never double as "couldn't read it" — same family as the ANAGRAF-commission
   and iGraphix net-rate traps.
4. **Reconcile against the sheet's own arithmetic and RAISE** (the SCWA/SAGENT/Brentan
   rule, now applied here): per line `rate × units == Total Cost` and
   `sum(week columns) == Total Units`, plus the whole order against the **PAID summary
   row's Total Cost**. Any of those three would have caught this at parse time. Verified:
   relabel/blank the rate column and the parse now refuses instead of entering $0.
5. **Spot length is PER LINE** (paid :15s alongside bonus :30s) — `DartLine.spot_length`,
   with the order-level duration as fallback. Same lesson as the Charmaine/XML per-line
   length note.
6. **Diagnostic signature:** the gather summary printed `$0/spot` and `Cost: $0.00`
   **before** entry. A totals line reading $0 on a real buy is a parse failure, not a
   display quirk — stop and reconcile before answering the prompts.

---

## A Grid Digit Can Be GLUED to Overlapping Text by `extract_words` — Tolerance, Not Font

**Session:** Admerasia Vietnamese Seattle refused entry (2026-08-07)

**Rule:** Admerasia's positional reader took `extract_words()` at pdfplumber's default
`y_tolerance=3`. The program-name column **physically overlaps the first calendar
columns** in these PDFs, and a grid row's spot digits sit only ~1.1pt above the title
text on the same visual line — so a spot over the title merged into one word:
`"Life"` + `"1"` → **`"Life1"`**, which fails `.isdigit()` and **the spot vanishes**.
Row 4 summed to 1 against a printed total of 2 and the reconciliation guard correctly
refused the whole order. It looked like a vision/metadata problem; it was neither.

**How to apply:**
1. `extract_words(y_tolerance=SPOT_Y_TOL)` with `SPOT_Y_TOL = 0.5` — below the ~1.1pt
   digit/title offset, above the intra-word jitter (which is **zero**: a word is one
   text-show operator, so all its chars share an exact `top`).
2. Do **not** discriminate by font, even though the spot digits here are
   Calibri-Bold 3.84 vs Calibri 4.56 body text — that's the "detect by content, not
   encoding trait" trap. Geometry is the durable signal.
3. **Regression-sweep every fixture** before shipping a coordinate/tolerance change
   (the same discipline as the `round()`-clustering lesson): 8 Admerasia PDFs, exactly
   one recovered cell in the target file, the other 7 byte-identical cell-for-cell.
4. **Diagnostic signature:** the guard reports a row short by exactly the number of
   spots that sit in the leftmost calendar columns. Dump `extract_words` in the grid
   band and look for a digit fused to a text word — the digit is present in `.chars`
   but absent from the word list.

**The guard did its job.** It refused a 11-of-12-spot order rather than entering it
short. Trust it — when it fires, find the missing digit, never relax the threshold.

---

## Multi-Page PDFs: Read EVERY Page, and Parse Columnar Tables by Word Coordinates — Not Text-Flow

**Session:** SAGENT Stormwater Fall 2026 — only page 1 entered (2026-07-22)

**Rule:** `parse_sagent_pdf` did `pdf.pages[0].extract_text()` — it read ONLY page 1,
silently dropping lines 11–24 (a 4-page order → 10 of 24 lines, 405 of 945 spots).
Worse, its text-flow line-regex mis-read the GaleForce columns: the layout puts the
**language under the "Network" column and the market under "Program"**, and the
language often **wraps onto the time-period line above** the data row. Text
extraction interleaves those, so markets came out as "CHINESE"/"FILIPINO" (→ NYC at
entry), languages defaulted to Chinese, and every daypart collapsed to 6a-11:59p.

**How to apply:**
1. **Always iterate `pdf.pages`**, never `pages[0]`. Header/column headers repeat
   per page, so header fields still resolve from the concatenated text.
2. **Parse columnar order grids by word x-coordinates** (`page.extract_words()`),
   not by splitting `extract_text()` on spaces. Group words into visual rows by
   rounded `top`, then read each field by its x-band (line# <90, len 130–185, rate
   180–220, language 220–315, market 315–405, weekly spots x≥405). Time period is
   the row directly above; days are the row below. This survives per-page x-shifts
   (page 3 was shifted ~14px yet parsed clean). See `_extract_sagent_lines`.
3. For weekly spots, take the **first n_weeks integers** in the spot region
   (n_weeks from the reliably-parsed week headers) — do NOT match flaky per-page
   header day-number centers (page 3's header dropped its first day number).
4. **Reconcile against the order's own grand total** ("Total $59,675.00 945") and
   **raise** on mismatch — a dropped page/line must refuse to enter, never enter
   partially (same family as the SCWA/Brentan totals lesson). This is the guard
   that would have caught the original bug at parse time.

**Note:** the already-entered contract from the buggy run (SAGENT 2971) has only 10
wrong lines — it must be deleted and re-entered, not patched.

---

## Format Detectors Must Not Hinge on a Single Encoding Trait — Detect by Content, Not Font

**Session:** Toyota CRSF-TV Q3 BDR parse failure (2026-06-24)

**Rule:** When a detector keys on an *encoding* artifact (custom font, `(cid:)` garble, rotation, image-only page) rather than the *content* of the document, it silently misroutes the day the source system changes its export. A new, valid file fails with **zero estimates and no error** — the worst kind of failure.

**What happened:** `is_bdr_pdf()` detected H/L Buy Detail Reports *only* by a Type3 custom-font fingerprint. H/L started exporting clean-text BDRs (normal embedded font, extractable text). Those fell through to the generic `hl_parser`, which can't read the BDR layout → returned `[]` silently. Compounding it, `parse_bdr_pdf` was OCR-only (always rasterize + rotate), so even called directly it produced garbage on the un-rotated clean PDF.

**How to apply:**
1. **Detect by content with a self-validating signature.** Add a text-based check (`is_bdr_text`) that matches the actual *row layout* (BDR rows are day-pattern-first, no line number, no daypart code). A layout guard means it won't steal sibling formats (`hl_parser` rows are line-numbered) even when header markers ("Buy Detail Report", "H/L Agency") overlap. The font-fingerprint check may be kept as a cheap pre-check **only if it self-validates too** — 2026-07-17: a DocuSign-signed RWNY proposal was misrouted to HL_BDR because DocuSign stamps embed Type3 ArialMT fonts and `is_bdr_pdf()` treated any page-1 Type3 as proof. The guard: a genuine Type3 BDR extracts as control-character garbage, so readable page text → NOT a BDR. Also bump `_SCAN_CACHE_VERSION` whenever detection logic changes — the scan cache keys on file signature only, so stale classifications survive code fixes.
2. **Text-source must degrade gracefully.** Parsers that OCR should try `pdfplumber.extract_text()` first and fall back to OCR only when the text is `(cid:`-garbled or < ~50 chars. Never assume a format always needs OCR.
3. **Order matters:** check the more-specific format before the format it shares markers with (`_is_bdr` before `_is_hl_partners` in `detect_from_text`).
4. **A station/market name is never an agency signature — and when the user
   names the definer, use THAT** (Wallrich xlsx, 2026-08-21, two corrections).
   The first Wallrich xlsx detector matched any `KBTV` cell; Lee objected (KBTV
   is the *station* — any agency's Sacramento buy could carry it). Tightening
   to Strata-layout+KBTV was still rejected: "anyone can use Strata layouts.
   A CLEAR definer of a Wallrich order is the client SD15 … or simply SMUD."
   Final rule keys on the client (filename `SMUD`; cell `SMUD` or exact
   `SD15`), with the other-client Strata/KBTV negative pinned in a test
   (5e76efa). Lesson: ask which token the user considers the identity of an
   order type before inventing a structural signature — the client/advertiser
   is usually more durable than station, layout, or template branding.

**Why:** Two parsers (`hl_parser`, `hl_bdr_parser`) share the same agency markers and differ only in table layout. The discriminator must be the layout, available in the extractable text — never a transient encoding trait.

---

## Table Headers Are Not Always Row 0 — pdfplumber Merges Section Banners Into Tables; Scan for the Header Row and Reconcile Totals

**Session:** SCWA Aug-Sept partial entry (2026-07-16)

**Rule:** `extract_tables()` can absorb a section banner ("Central Valley, CA
(KBTV 8.2, ...)") as a table's row 0, pushing the real column header to row 1.
A parser that tests only `table[0]` for its header markers silently DROPS that
table. SCWA Aug-Sept: the August table had the banner merged, September didn't
→ contract 2958 entered with only the September month (5 of 10 lines), no error.

**How to apply (any multi-table grid parser):**
1. Scan each table's rows for the header row (`"Language Block" and "Total Unit"
   in row_text`), keep `(table, header_row_index)`, and parse rows from
   `header_ri + 1`. Map columns per table, not from the first table only.
2. Reconcile `sum(spots × rate)` against the PDF's own summary total
   ("Total (Net)") and **raise** on mismatch — a dropped table must refuse to
   enter, never enter partially. (Same family as the Brentan totals lesson.)
3. Partial-entry symptom: parsed subtotal equals ONE month's subtotal and all
   line dates carry the later month (later table overwrote nothing — the earlier
   one was never seen).

---

## Never Cluster on `round(coordinate)` — Round Manufactures Phantom Gaps at .5 Boundaries

**Session:** Admerasia positional reader — Vietnamese McValue July SF (2026-07-01)

**Rule:** When grouping PDF words into rows/columns by a coordinate (`top`/`x0`),
cluster the **raw float** values, never `round()`-ed ones. Rounding to int buckets
first splits a single row whose baseline straddles a .5 boundary into two buckets
(e.g. `top=299.48→299` and `299.81→300`), inventing a phantom row. In Admerasia this
made positional return 4 rows vs vision's 3 → `AdmerasiaVisionError` row-count
mismatch → the order silently refused to enter.

**How to apply:**
1. Sort the words by raw coordinate and start a new cluster only when the gap exceeds
   a tolerance that sits **between the intra-row jitter and the inter-row pitch**.
   Measure both before picking the tolerance — don't assume. In these grids the pitch
   is only ~5-7pt (dense 12-row Chinese order), and jitter is <0.5pt, so `ROW_TOL=2.0`.
   A too-big tolerance is as bad as rounding: a first attempt at `6` merged distinct
   rows in nearly every order (dense Chinese collapsed to 1 row of 73 spots).
2. **Regression-sweep coordinate changes across ALL known-good fixtures** before
   shipping — assert the new splitter reproduces the old row counts on every prior file
   and only changes the one you meant to fix. Cheap: the positional/coordinate half
   needs no API key, so batch it over the whole fixtures folder.

## An Admerasia IO's Market Is the `DMA:` Line — the File Name Is a Label, Not a Field

**Session:** Lee, McDonald's APA Next Q4 IOs — "DMA Seattle means it's the seattle market, regardless of filename" (2026-11-06)

**Rule:** I flagged the Chinese IO because its file name said "Crossings TV" with no market while
the sheet said `DMA: Seattle`, and asked Lee to check it at the market prompt. The DMA field is
the document's own statement of the market; the file name is whatever the buyer typed. The
parser already reads the market from the DMA line only, so the flag was noise that cost Lee a
reply. Same family as 10/28 ("when the document names the market, it becomes the default: a
stated value, not an inference") and 9/28 ("file names and row labels disagree; the sheet is
the truth").

**How to apply:**
1. A value the document states in a labelled field is settled; do not raise it as a question
   because a file name, email subject or folder name differs.
2. Flag a market only when the DOCUMENT is silent or self-contradictory (two DMA values, a
   DMA that maps to no station), never on metadata outside the document.

## A Line's Last Range Took the FLIGHT End, Not Its Last Week Column — a Header Can Run a Week Past the Grid, and the Tail Week Then Gets Spots Nobody Ordered

**Session:** Lee, H/L Toyota SFO 13938 (contract 3138) — "there should be zero spots this week" (2026-11-30)

**Rule:** `analyze_weekly_distribution` closed every range at its week boundary except the LAST one,
which it ended at `flight_end`. Estimate 13938 has week columns 11/2-11/23 and a flight end of
12/6, so the M-F line (8 + 8) entered as 11/16-12/4 with 16 spots: 10 aired in the two ordered
weeks, 6 placed in the week of 11/30, and the Added Value line (which follows the paid span)
put 7 more there. Spot totals and money matched the IO, so no reconciliation could see it.

**How to apply:**
1. Every range ends at `min(end of its last counted week, flight end)`
   (`tests/unit/test_hl_last_range_ends_with_its_week.py`).
2. A check on totals cannot see a date error; the gather preview must show each line's dates
   beside the IO's week columns, and a line that ends after the last column's week is a stop.
3. When a flight header and the week grid disagree on the last week, the grid is the order.

## A Period Line Dates Only the FIRST Week Column — Every Later Column Earns Its Year From Its Place in the Row; a Line That Ends Before It Starts Must Refuse at Entry

**Session:** Lee, Daviselen Toyota 1776-1779 (contracts 3296-3299) — "it entered 2026 end dates so nothing is really placing right" (2026-12-10)

**Rule:** `_extract_week_dates` read the year from `PERIOD FROM DEC28/26` and gave it to every
week column, so the JAN columns of a DEC28/26 - JAN31/27 flight became January 2026. Thirty of
33 lines entered with an end before their start (12/28/2026 -> 1/31/2026) or wholly in January
2026; no blocks loaded, no day revenue was written, nothing could place. Spot counts and money
matched the IO, so no reconciliation saw it. It was the first Daviselen flight to cross New
Year since the parser was written. The shared `consolidate_weeks` had the mirror fault for
year-less strings (flight END's year for every week: "Dec 28" -> 12/28/2027). Same family as
9/29 EQC ("a week-start ascends in time") and 11/30 ("a check on totals cannot see a date error").

**How to apply:**
1. A year-less week column is dated by its POSITION: columns ascend, so one that reads earlier
   than the column before it is in the next year; a year-less week that lands after the flight
   end is in the year before. Then assert every week is inside the order's own period and
   refuse otherwise (`_check_week_dates`, `tests/unit/test_daviselen_week_years.py`).
2. Every December, grep the parsers for a single-year assumption (`year =`, `20{`) before the
   first January order arrives; fixture a cross-year order for each layout family.
3. Repair pattern (nothing placed): re-parse with the fixed parser, match the contract's lines
   to the plan one for one, write all four date columns, reload blocks, rebuild day revenue
   (`scripts/repair_daviselen_toyota_2701_dates.py`).
4. **Recurrence a week later (Tatari Better Sleep week of 1/4/27, dropped 12/17):** step 2 said
   "grep the parsers" and I swept the ORDER parsers only. The Tatari TRAFFIC parser prints
   month/day and took `date.today().year`, so the flight read 1/4/2026. Lee's rule for every
   year-less traffic date: it is never more than a month late, so take the nearest year that
   puts it no more than a month in the past (`parsers/traffic_dates.infer_year`, used by Tatari
   and RPM; `tests/unit/test_traffic_year_inference.py`). A year the document PRINTS stays as
   printed. A sweep for a date assumption covers order parsers AND traffic parsers.

## The Flight Dates Are Boundaries; the Week COLUMNS Are the Order — Never Count Weeks From the Flight Start When the Grid Prints Its Own Dates

**Session:** Lee, TCAA OCT26 (est 9715) — "it is super important to match the dates of the columns. The flight dates are just boundaries" (2026-12-10)

**Rule:** TCAA dated its lines with `consolidate_weeks_from_flight`: week 1 = the flight start,
+7 days per cell. That is right only when the grid has one column per flight week. OCT26 is a
9/28-10/25 flight with THREE columns (10/5, 10/12, 10/19), so the three cells would book from
9/28. I saw it while fixing the 2027 layout and reported it as an aside; Lee made it the rule.
(Contract 2481 itself is right in Etere: lines and airings 10/5-10/25.) Same family as 11/30
("when a flight header and the week grid disagree, the grid is the order").

**How to apply:**
1. A grid that prints week dates is dated FROM them (`_extract_week_starts`: first day on the
   row above the header, last day on the header row; 7 days each, ascending, inside the flight,
   year rolled across New Year; anything else refuses). `tcaa_automation.line_ranges` is the
   only range builder and a test refuses `consolidate_weeks_from_flight` in the module.
2. Before reusing a "derive weeks from the flight" helper in a parser, check a fixture where
   columns != flight weeks; if the document carries dates, the helper is the wrong tool.

