# Lessons Learned — Active Rulebook

Short rules only. This file loads every session, so keep each lesson to 1-3 lines.
The full story of each lesson (incident, numbers, how to apply, repair) is in `tasks/lessons/<topic>.md`
under the heading quoted after the section mark. **Before you work in a topic, open its story file**
(or grep it for the quoted heading) when a rule here applies to the task.
Older parser-specific quirks are in `tasks/lessons-archive.md`.

To add a lesson: put the full story at the TOP of the topic file under a `## ` heading, then add one
1-3 line rule here under the same topic, with the heading's first words after the section mark.

## Working with Lee (intent, go-aheads, shared files)
Stories: `tasks/lessons/working-with-lee.md`

- A live write is the last link of an all-`&&` chain and is never bundled with an edit: edit, test, commit, read the result, then write in a separate call. Billing type at entry is the operator's choice. (§ A Production Write Ran After a Failed Edit)
- A hand-made oracle shows what was done, not which parts are policy: ask about chosen values (suffixes, comments, dates, the buyer) before hardcoding. A habit Lee mentions is not a default. Ask for the condition behind a naming pattern. Two lookups over one store share one key. (§ A Hand-Built Oracle Shows WHAT Was Done, Not WHICH Parts Are Policy)
- `tasks/todo.md` is shared: append a `## <task> (date)` section, never overwrite the file. Stage and commit in one command; another session can sweep staged work into its commit. (§ `tasks/todo.md` Is a SHARED File)
- "No access" and "it works like X" are claims: probe first (resolve, GET, SSM `hostname`), list one box's directory before a fleet glob, and label inferences as inferences. (§ "I Don't Have Access" and "It Works Like X" Are Claims)
- "When we do it", "we could", "maybe together" state future intent: give the diagnosis and a plan, then stop. A production write needs an explicit, present-tense go-ahead. (§ "When We Do It" Is a Statement of FUTURE Intent)
- When Lee calls something wrong without naming the defect, list what I see and ask which item he means; do not promote my diagnosis to his rule. (§ "Sloppy" Is the User's Judgment, Not a Rule Specification)
- Anything an operator types per contract (code, description, comment) is a preference: offer rendered options and let Lee pick before it goes into a plan. (§ A Naming Convention Is the User's Call)
- When Lee states a naming or grouping rule in prose, hand back the concrete list for him to edit. Test a "precedent" against every prior batch. (§ A Rule Stated in Prose Has More Than One Rendering)
- "Do it with Y instead" means X leaves: ask in one line whether X stays before building anything that keeps it alive. A test must not depend on the user acting at a timed instant. (§ "Replace X With Y" Means X Leaves)

## Order entry (gathers, handlers, contract lines, scheduling types)
Stories: `tasks/lessons/order-entry.md`

- Paid money that is not airtime and not Production is its own hidden line (1 unit at the amount, 6:00a-6:01a, `hide_from_scheduler=True`); only `Production` goes in the Production box. Grep the notes for the precedent before offering options; ask for the line's date. (§ Paid Money That Is Not Airtime and Not Production Is a HIDDEN LINE)
- When the flight is a gather answer, pass the gathered dict to the bridge (`get_order_detail(user_inputs=)`) so the backwrite IO detail equals the entered plan. Rehearse the backwrite before a new parser ships. (§ An Order Whose Flight Is Not on the Document Normalizes to ONE Month i)
- When the document names no market for non-airtime money, ask which market; never default to NYC or infer it from the client. A corrected value is not a new default unless Lee says it is a rule. (§ The Market a Non-Airtime Contract's Money Lands In Is the Operator's C)
- State a prompt's default for each branch of an optional input, or run the gather on the exact input the user will use. A default the input cannot carry is a prompt. Read the manifest to learn what an entry saw. (§ A Prompt Default Described From the Flow I Tested Is Not the Default o)
- A parameter rename is done when `test_handler_kwargs_match_automations` is green. Field regexes end at the next label; token regexes match the shape, not a list; naming defaults come from the customer's prior contracts. (§ A Renamed Parameter Was Fixed at ONE Handler)
- `ROWSTATUS` is a state: every created, moved or re-dated line is set to 0 and asserted. Grep the notes before profiling a column. A copy diff is `SELECT *` minus the intended changes. After a re-date, reload blocks and diff them. (§ A "Copy of the Source Line" Copied Its SCHEDULED Status)
- Deleting a line inside the contract in the Etere app is a safe, full unschedule; ghosts come from our code. Do not extend a lesson about one tool to another without a reproduction. (§ Deleting a Line Inside the Contract in the Etere App Is the Safe By-Ha)
- Line dates by hand = `DATA_INIZIO`, `DATESTART`, `DATA_FINE`, `DATEEND` together (header: `DATA_INIZIO`, `DATA_TERMINE`, `DATA_ACQUISIZIONE`). Verify in the column the UI reads. (§ A Contract Line Has TWO Date Pairs)
- A derived line (AV, bonus, billboard) takes its dates from the paid lines as entered (`added_value.paid_span`, weekday-aware), never from the IO header. When the stated rule and the stated date differ, implement the rule and show the dates. (§ An Added-Value Line Spans the PAID Days, Not the IO Flight)
- A y/n prompt inside a multi-step write states what both answers do and offers abort. A skipped CHANGE whose rebook ADD still enters is a double-booking. (§ A Per-Line "Apply? [y/n]" Reads as "Continue or Back Out")
- A confirmation prompt needs a guess from every source the parser has (line description, then order language). The order hint never overrides a line; suppress a guess that is probably wrong. (§ Confirmation Prompts Need a GUESS From Every Source the Parser Already)
- Never `resp if resp else default`: use `customer_defaults.prompt_customer_id` (bracket default, y/yes accepted, validated). Validate at the prompt anything that feeds `int`/`Decimal`/`strptime`. (§ A Prompt Phrased as a Question Gets Answered "y")
- Every sidecar suffix is registered in `backwrite_manifest.SIDECAR_SUFFIXES` so it moves with the IO. Caches live inside the scanned directory, not its parent. (§ A Parser Sidecar Left in `incoming/` Renders as a PENDING Order Foreve)
- `check_language_window` takes the market; DAL has different dayparts. A validator that flags every line is looking at the wrong table. (§ A Validation Table Keyed to ONE Channel Must Take the Market)
- `Contract.contract_number` is the gathered CODE; a DB id goes in `etere_id`. A bare number with no "(ID: N)" in the batch summary means an etere_id post-pass was skipped. (§ `Contract.contract_number` Is the CODE)
- The orchestrator validates every paid line's language against its daypart before the gather (ROS/bonus exempt); `language_windows.py` holds the table. (§ Validate Paid-Line Language vs Daypart Before Entry)
- Commission comes from ANAGRAF verbatim; never `x or 15` on a number where 0 is valid. (§ Agency Commission Comes From the ANAGRAF Link)
- NEW PARSER CHECKLIST (direct DB; read the full 17 items before writing a parser): duration as `str(seconds)`; return `contracts` with the gathered code (multi-contract automations return the code list, per-contract identifiers by substitution); explicit `booking_code`; every prompt in `gather_*_inputs` (returns a dict; code + description asked; bracket-default form; y/Enter keeps a default date; no separation prompt); register in service + bridge (3 sets); CustomerRepository entity API; no `%-m`; `billing_type` from the customer record; confirm a start date of tomorrow or earlier and carry it to the lines; agency is not the customer and ANAGRAF wins; the client name may be in the filename; stop grids at the summary. (§ New Parser Checklist for Direct DB)
- `parse_day_bits` and `_select_days` support the same aliases; comma lists expand range segments ("M-F,Su"). Print the day flags when converting a parser. (§ `parse_day_bits`)
- Always pass `booking_code=10 if is_bonus else 2` to `add_contract_line`. (§ Direct DB Entry Must Always Pass `booking_code` Explicitly)
- Bonus/AV lines are Rotation (PRENOTAZIONE=1) unless position-locked; `add_contract_line` enforces it over the caller's `scheduling_type`. (§ Bonus / Added-Value Is ALWAYS Rotation)
- SQL in `etere_direct_client.py` runs as `sql.replace('?', self._ph)`, never with a hardcoded `?`. (§ EtereDirectClient SP Calls Must Use `self._ph`, Not Hardcoded `?`)
- Week columns: default scheduling. Month-only (`spots_per_week=0`, flight > 7 days): Rotation, set automatically. (§ Month-Only Orders Must Use Rotation Scheduling; Week-Column Orders Sta)
- Every parser's order object carries `rates_are_net`. (§ All Parsers Must Set `rates_are_net` on Their Order Object)
- The master market is set once by the session (NYC; DAL for WorldLink); automations never call `set_master_market`. (§ Master Market Is Always NYC)
- WorldLink lines are always Rotation (`WL_SCHEDULING_TYPE = 1`), paid and bonus; applies to new orders only. (§ WorldLink Lines Are ALWAYS Rotation)
- Separation tuples are (customer, order, event) everywhere, and a column named X holds X; `test_separation_columns.py` pins it. (§ A Column Named `separation_event` Held the ORDER Interval)
- Read line times as `COALESCE(ORA_FINEF, ORA_FINE)` (the F pair is what the form shows). A page that prefills a write form is a write path. (§ A Column With a Twin Was Read Raw on ONE Page)
- A value asked at the gather is passed to the processor, which asks nothing again; the handler makes one call for a multi-item selection. An item with 0 lines refuses at the gather. Find grid headers by label. (§ A Gather That Asks "Which Estimates" and a Processor That Asks It Agai)
- The daily cap is the rate Etere places at. With weekly counts, write one line per week (joined only when the cells match) with cap = that line's busiest day. Separate creatives are separate lines with the tag in the description. (§ A Line's Daily Cap Is Not a Ceiling the Scheduler Works Under; It Is t)

## Parsers (reading order documents)
Stories: `tasks/lessons/parsers.md`

- A function whose output depends on today's date takes `today=`; tests pin a fixed date and test the clock branch on its own. Weeks from first to last spot day = `days // 7 + 1`. (§ A Plan That Reads the Real Clock Has Tests That Expire)
- A day-grid cell is a count, not a mark. A line is (days, per-day count) with `max_daily_run` = the count; assert spots == count x days x weeks; the gather shows `N spots max K/day`. (§ A Day-Grid Cell Is a COUNT, Not a Mark)
- Read a labelled header one field at a time (label, value, stop at the next label or end of line). Grid readers walk every page that carries the grid header and check column x positions. A DMA on the document sets the market default. (§ One Regex Spanning Four Labelled Fields Breaks When the Agency Adds a)
- Gate the route on the client and the reader on the template, so a new client is a routing line. Every "the sheet always has X" (bonus footer, Monday columns) is optional, with the reconciliation adjusted. (§ A Template Reader Built for ONE Client Is Gated on That Client)
- Validate parsed dates against what they must be (Monday, ascending, inside the season); repair only when deterministic, and print the repair. Print years in summaries. Walk every table on a sheet; never stop at the first footer. (§ A Buyer's Date Cell Carries the Year It Was TYPED With)
- A value that decides where spots air (time, days, market) is never defaulted when unreadable: refuse and name the line. Match code shapes, not lists. Keep the dialect in the line description. (§ A Missing Time Defaulted to the Whole Broadcast Day)
- A proposal and the official IO are one order type: one dispatcher, two readers, and both parse call sites fixed. Never fix gross/net with a multiplier in the parser; the ANAGRAF commission nets it. The story lists the Brand Time Schedule traps (regimes, zero cells by x position, per-line flights, cost rows), the Production box rule, and per-range caps for a late start. (§ The PROPOSAL and the OFFICIAL IO Are Different Documents)
- Map columns by header label, read every week date from its own cell, never `except: rate = 0` on money, and reconcile per line and per order against the sheet's totals and raise. (§ An Agency Inserting ONE Column Silently Zeroed Every Rate)
- Admerasia grid digits can fuse to overlapping text: `extract_words(y_tolerance=0.5)`. Discriminate by geometry, not font. Regression-sweep every fixture. Trust the reconciliation guard. (§ A Grid Digit Can Be GLUED to Overlapping Text by `extract_words`)
- Read every PDF page; parse columnar grids by word x-coordinates, not text flow; reconcile against the order's grand total and raise. (§ Multi-Page PDFs: Read EVERY Page, and Parse Columnar Tables by Word Co)
- Format detectors key on content/layout, not an encoding trait (font, cid garble). Try text before OCR; check the more specific format first; bump `_SCAN_CACHE_VERSION`. Identify an order type by the client token Lee names, not the station or template. (§ Format Detectors Must Not Hinge on a Single Encoding Trait)
- Scan each table for its header row (pdfplumber can merge a banner into row 0). Reconcile against the PDF's total and raise. A parsed subtotal equal to one month's subtotal = a dropped table. (§ Table Headers Are Not Always Row 0)
- Cluster PDF words on raw coordinates with a tolerance between the jitter and the row pitch, never on `round()`. Regression-sweep all fixtures. (§ Never Cluster on `round(coordinate)`)
- A value the document states in a labelled field (Admerasia `DMA:`) is settled; do not question it because a file name differs. (§ An Admerasia IO's Market Is the `DMA:` Line)
- Every line range ends at min(end of its last counted week, flight end). When the header and the week grid disagree, the grid is the order. Previews show line dates beside the week columns. (§ A Line's Last Range Took the FLIGHT End, Not Its Last Week Column)
- A parser that reads month/day with no year uses `parsers/week_years.py` (`roll_years`, `roll_years_back`, `guess_year`); never one `year` for a whole grid, never a constant year. "Sweep every X" is done when the grep over every X is in the commit. (§ The December Sweep for a Single-Year Assumption Was Done on ONE Parser)
- Year-less week columns get their year from position (ascending, roll at New Year) and must fall inside the order's period; traffic dates use `traffic_dates.infer_year`. Each December, sweep order AND traffic parsers for a single-year assumption. (§ A Period Line Dates Only the FIRST Week Column)
- Lines are dated from the grid's own week columns; flight dates are only boundaries. Do not use `consolidate_weeks_from_flight` when the document prints week dates. (§ The Flight Dates Are Boundaries; the Week COLUMNS Are the Order)

## Traffic (creatives, traffic sheets, language windows)
Stories: `tasks/lessons/traffic.md`

- Every consumer of a language window table uses one bounds function (`_win_bounds`): start inclusive, end exclusive, "23:59" means 24:00. Signature: one unassigned spot in the day's last break. (§ A Window Table With ONE Classifier Had a SECOND Reader in SQL)
- Traffic/order PDF readers iterate every page; each page can be its own flight. Dedupe on (ISCI, from, to), emit `periods`, and refuse a page with ISCIs and no flight (or the reverse). (§ A Traffic PDF's Pages Are Separate FLIGHTS)
- Every creative write goes through `tpalinse_assign.assign_creative` (the full 7-column row), never `UPDATE TPALINSE SET ID_FILMATI` alone. When a scan flags N rows, count the same signature over the whole future. (§ A "Reapply" That Writes ONE Column of a Seven-Column Assignment Leaves)
- Identifier lookups (estimate, PO, code, ISCI) match whole tokens. A tool that writes picks a contract only when the match is unique; otherwise it lists candidates. "Said assigned, nothing changed" = it changed another contract. (§ A Substring Match on an Identifier Picks the NEIGHBOUR)
- A traffic row's flight dates belong on the row/spot; dedupe on (ISCI, from, to) and expose `periods`. When a lesson names a data shape, grep every parser in the family that day. (§ A Traffic File's Flight Dates Belong on the ROW)
- In wrapped HL traffic rows a bare ISCI line still starts a record. Resolve fields by adjacency (own line, above, below) with each line claimed once; search forward from the key; validate the dialect against the vocabulary. (§ A Wrapped Table Row Puts Its Metadata ABOVE the Key)
- On a colour-coded Admerasia IO the colour is the creative; the language comes from the spot's (weekday, time) through the day-aware `language_windows.classify_language`. Pass legends as dicts. A part-hand-trafficked contract is a regression oracle. (§ A Colour-Coded IO Identifies the CREATIVE, Not the ISCI)
- Point-in-time window matching is half-open [start, end) with no tolerance; "23:59" = 24:00 and < 06:00 = +24h are handled in the bounds. Test that no minute is in two languages. (§ A ±Tolerance Built for Interval CONTAINMENT Creates Overlaps When Reus)
- Multi-flight traffic PDFs carry dates per spot/ISCI. The route groups by (dialect, from, to), never `{dialect: filmati}`. Close blocks at end-of-table markers. (§ Multi-Flight Traffic PDFs: Track Dates Per-Spot, Never at the Instruct)
- Language-targeted traffic uses day/time window filters (`_CTV_LANG_WINDOWS` / `_DAL_LANG_WINDOWS`), never line-description matching. (§ Language-Targeted Traffic Instructions Must Use Day/Time Window Filter)
- Every traffic assignment registers the creative in the pool: `MaterialAddToAssetListC` + `CONTRATTIFILMATI` rows (PERCROTATION 0, DELETE+INSERT). The cleanup excludes the assigned lines. (§ Every Traffic Assignment Must Populate CONTRATTIFILMATI)
- Every parser ships with the real document as a fixture and a pinned row count. A sheet that parses to zero rows is an error item, not an empty card. Accept 2- and 4-digit years. (§ A Parser With No Test Parses a Changed Layout to ZERO Rows)

## Playout and scheduling (TPALINSE, Finish, Daily Programming, bindings, ghosts)
Stories: `tasks/lessons/playout-scheduling.md`

- When a 1205 fix lands on one statement, check every read the page runs before it: rankings, watermarks and inventory read `WITH (NOLOCK)`, and read-only endpoints retry 1205 too (`read_retrying`). (§ The Second Finish Victim Was a READ With No Retry)
- Before naming a deadlock partner, run `scripts/deadlock_report.py`. Reads that need only the session's own row use NOLOCK. Verify a contention fix on the next real runs. Time from the Bee, not from KL. (§ A Retry Was Wrapped Around a 1205 Whose Partner Was Never Looked Up)
- When a lesson says "every X must do Y", grep the tree for every X that day. Ghost predicates key on the row's role, not on having a creative. A by-hand pull is `/scripts/blacklist-spots`. (§ A Control Room Utility Named "Delete Spots" Deleted ONE Table)
- When the team changes how it operates, re-read every "never touch" guard. Split what you own from what you do not instead of freezing. A suppressed check must not display as a pass. (§ A Guard Written for One Workflow Freezes the Next One)
- Never `except: pass` around `nextset()` (use `_drain_results`; a 1205 arrives there). "One market succeeds, the rest fail the same way every run" = contention. Never hold a Python lock around an Etere SP while transactions are open. (§ A Swallowed `nextset()` Error Turns a Deadlock Into a "Deterministic")
- Before writing "Etere rewrites X", reproduce it in `BEGIN TRAN ... ROLLBACK` and grep our own writers of the column. A playout-facing value has one producer (`playout_binding.binding`). Convert clocks before reading LASTUPDATE. (§ "Etere Rewrote It" Was Our Own Second Write)
- Find a row you just inserted by an id watermark (`ID > before AND LIVELLO=0`), never by the values you passed in. Raise when nothing new is found. (§ A Row You Just Created Is Identified by "Did Not Exist Before")
- A "did X go wrong" query must be able to return every affected row (check what an inner join drops). Validate every term of a rule against aired rows. A `--fix` reads back its own write. (§ A Guard Whose Source Query Cannot See the Rows It Was Built For Report)
- A playlist row's block is its booking (`trafficPalinse.offset`), not its ORA or an anchor. "Placed" = every catalog piece is on the playlist. Verify that nothing the block owns sits behind its ID. (§ A Playlist Row Already Says Which Block It Belongs To)
- After any unschedule that is not the automation's own (Etere's Unscheduler, SE deletes, a hiatus edit), run `scripts/check_ghost_spots.py` before and after the scheduler refills. Readbacks count the playlist too. (§ Etere's Unscheduler Removes the CONTRACT Side Only)
- Do not calibrate a threshold on "the lowest legit value seen" without checking what that sample is. Judge a media piece against its siblings (< 75% of the sibling median). Health indicators need a transition log. (§ A Threshold Calibrated on "the Lowest Legit Value Seen" Was Calibrated)
- A row moved by XORDER gets its planned ORA written before the rebuild, in whole frames. A rule that budgets for items it will place measures only the core. Idempotency test = re-plan on the post-write rows. (§ A Row Moved by XORDER Alone Keeps Its ORA)
- When an F anchor exists at `hi`, XORDER decides: everything ahead of it belongs to this window. An over-full hour strips all PI/PSA/ID and refills; if program + paid still spill, strip and report. One remainder formula (`packed_remainder`). (§ A Spot Ahead of the F Anchor Is This Hour's)
- An EDL omit is one FINTERRUZIONI range row (MARKIN < MARKOUT), not two splits; GAP markers pair adjacently; DURATION nets the cut inclusively. Verify a marks writer by dry run on a hand-marked oracle. (§ An EDL "Omit" Is a Range Mark, Not Two Splits)
- `TPALINSE.SUPPORTO` = prefix + `FS_FILMATI.FILE_ID`. Every path that inserts or re-points a row calls `_bind_supporto` after `sch_UpdateSupportAndProperties`; run `scripts/check_bindings.py` after renames. Black on one market: compare the binding first. (§ A Row Binds to a FILE NAME, Not a Code)
- The yellow triangle has more than one cause (timecode outside the asset, stale checksum). When the user's screen disagrees with my validator, the screen is right. Diff the flagged row against the same asset in a clean market; a rule must score 100/0 on a truth set. (§ The Yellow Triangle Is NOT)
- Check a width or limit against the live schema and diff an aired sibling before truncating (`SUPPORTO` is varchar(42)). Search near where the schedule put the item, not its nominal offset. Keep verifies exact. (§ A Width/Limit Copied From a Prior Fix Is Still a Guess)
- When a vendor tool refuses, pull a known-good peer as a control and reproduce the error's numbers before believing them. Ask the user what varies. Bypass when the code is closed. The story lists the guards for writing Etere schedule tables. (§ When a Vendor Tool Refuses, Diff It Against a WORKING Peer Before Beli)
- Split a show's pieces into airings when the piece letter resets, not on a time gap. The rule lives on the client badge AND the server `_group_anchors`: fix both. (§ Grouping Program Pieces Into Airings: Split on the Piece LETTER Resett)
- A filler's `SUPPORTO` is built from FILE_ID (`_pi_filler_supporto`), never DESCRIZIO; a colon in SUPPORTO marks a row that will not air. After any insert, overwrite the SP's binding and delete the extra trafficPalinse row. (§ A PI/PSA Filler's Playout Binding)
- "Already placed?" checks key on identity (DATA + COD_USER + ID_FILMATI), never on position; ORA drifts with every rebuild. (§ Idempotency Checks Must Key on Identity, Never on Position)
- Unscheduling a placed spot deletes both the `trafficPalinse` row and its `TPALINSE` row. Re-attribution updates `trafficPalinse.ID_ContrattiRighe` only. `scripts/check_ghost_spots.py` finds ghosts. (§ Unscheduling a Placed Spot Means BOTH Tables)
- After Daily Programming inserts, clear NOOP fillers and conform the window's XORDER yourself (spots ordered by `trafficPalinse.offset`). Deadlock retries need jitter, then a solo second pass. (§ Daily Programming Placement: Never Trust Traffic_InsertEvent's XORDER)
- The broadcast day is 06:00 to 30:00 on one DATA: hours < 6 add 24h, and a window with `hi <= lo` adds 24h more. Use `_bcast_time_to_frames` / `_bcast_window_to_frames`. Zero rows only for the day's last show = this bug. (§ The Broadcast Day Runs 06:00→30:00)
- Blacklist accounting: N_PASSAGGI = trafficPalinse rows + TSL.PassageMiss. A blacklist deletes both tables and inserts/increments `Traffic_ScheduleList` with Date/ToDate set; never LIVELLO=666 alone. (§ Etere Blacklist)

## Backwrite and billing
Stories: `tasks/lessons/backwrite-billing.md`

- A reconciliation totals the way the artifact does (raw cells for Excel SUMs; quantized values only for matching). Reproduce the user's own check and get their pass/fail sentence before calling a cents difference a problem. (§ A Check That Rounds Each Row Before Adding Reports a Mismatch Excel Do)
- Derive a grouping key with one helper that enforces its definition (`_month_key` = first of month); EtereBridge `Month` holds the air date on Calendar contracts. Fixture a row from every producer. (§ A Column Named "Month" Held the AIR DATE on Half the Contracts)
- A parser with its own field names needs its own bridge normalizer (structural sweep test). A $0 IO detail is a normalizer miss. A bookend row bills half the line rate (`placed_row_rate`). Read the client name off the PDF. (§ A Parser's Line Fields Were Never Read by the Bridge, So the Backwrite)
- Billing type (Broadcast 316 / Calendar 317) comes from the contract's `CENTROMEDIA` in Etere, never from the operator. A Calendar contract backwritten as Broadcast drops its month-boundary spots. (§ A Calendar Contract Backwritten as Broadcast Silently Drops Its Month-)
- Commercial-log column Z is `Agency` / `Non-Agency` by whether an agency is attached (`AGENZIA > 0`), not by commission. `_canon_agency` is the one canonicalizer. (§ Commercial-Log "Agency" Column)
- Penny-accurate means exact: never round the gross rate. Net-rate parsers give the bridge the NET rate + `rates_are_net=True`; the estimate comes from CUSTOMERREF. Fix both generate paths (`backwrite.py` and `orders.py`). (§ "Penny-Accurate" Means EXACT)

## Web app, SQL and tests
Stories: `tasks/lessons/web-and-code.md`

- Never `strftime` with `%-d`/`%-m`/`%-H` (crashes on Windows); format from fields. "Unexpected token 'I' ... not valid JSON" = a 500: reproduce with the Windows checkout's Python. Test every openpyxl cell type. (§ A `%-H` in a Nested Formatter Reached the Windows Server)
- Decide "upcoming/future" for a market-local time after conversion to one clock (PT) in Python, never in SQL against `GETDATE()`. Clients that POST captures dedupe on ISCI + network + start minute. (§ A SQL Filter Compared a MARKET-LOCAL Time With the Server's PACIFIC Cl)
- A `%%` escape survives only the formatting pass it was written for: re-check escapes when SQL moves into a fragment, and test the rendered SQL text. For "won't assign", read the DB first. (§ A `%%` Escape Only Survives the Formatting Pass It Was Written For)
- A value that lives in two places (server table + JS mirror) gets a test that asserts equality the day the mirror is written. Grep every spelling of the keys before saying "fixed". (§ A Table Whose Comment Says "Mirrors X" Was Fixed Only at X)
- A bucket filled by two queries is re-derived at apply time with the same queries and parameters. A guard that skips 100% of the selection exits non-zero. Labels describe all rows; banners update after async steps. (§ A Bucket Fed by TWO Queries Must Be Re-Derived From BOTH at Apply Time)
- On `connect()` connections commit with `conn.commit()`, never SQL `COMMIT` (autocommit is off). Verify every production write from a fresh connection against the expected end state. (§ A "COMMITTED" Print on a Write That Never Persisted)
- Tests must not inherit `.env`: the conftest autouse fixture clears opt-in flags (add new ones there). A test that passes alone and fails in the suite = global state. (§ A Test Reading `os.environ` Inherits the Developer's `.env`)
- Site-wide script injection targets the LAST `</body>`; check templates that build HTML in JS. Compare the served page when a syntax error makes no sense. Grep a global's name before adding it site-wide. (§ Injecting a `<script>` Tag by String-Replacing `</body>` Must Target t)
- A reused CSS class carries its background assumption: `--text-*` tokens are for light backgrounds, text on dark uses `--nord4`. Add a small per-context override. (§ Reusing a CSS Class Means Inheriting Its Background Assumption)
- Never build an inline `onclick` from interpolated data; render `data-idx` and attach listeners. (§ Never Build an Inline `onclick` From Interpolated Data)
- "Like page X" means X's whole interaction pattern (how it loads, selects, expands). When unsure, ship the trial as a new card beside the old one. (§ "Like Page X" in a User Request Means Page X's Whole Interaction Patte)
- A new feature uses the page's existing verb and scope selector. Design for the common case; group lists by what the user means, not by DB identity. (§ New UI Features Extend the Page's Existing Interaction Pattern)
- Bump `?v=` on every static asset you change, not only app.js. `.hidden` works only where a component rule defines it. (§ Cache-Bust EVERY Static Asset You Change, Not Just app.js)
- Show a hidden `<tr>` with `display='table-row'`. (§ Showing/Hiding `<tr>` Elements in JavaScript Requires `display='table-)

## Infrastructure (network, recorder, PowerShell, deploy)
Stories: `tasks/lessons/infrastructure.md`

- Before naming a slow hop, list what differs between the slow path and the fast control, read the protocol direction (PORT/PASV), measure loss at the sender, and use two controls (another source, another destination host). (§ A Slow Path Was Blamed on the One Hop That Differed From the Fast Cont)
- Key a guard on the damage itself (the demuxer's "Packet corrupt" lines), not on the event that caused it last time. Place a loss in wall time before naming a cause; decode the stream-copied track, never a re-encoded one. (§ A Fix Keyed on the EVENT That Was Seen)
- `post_push.sh` verifies that each host's HEAD equals the pushed commit. If a host is behind, reset `.git/last-deployed` and rerun. If `git push` hangs, retry with ssh ConnectTimeout/ServerAlive options. (§ A Post-Push Deploy Hook Races GitHub Replication)
- Measure stream loss at the input of a copy/remux stage (SRT RCV-DROPPED, demuxer warnings), never in its output. An empty warning log at deploy proves nothing. Fallbacks log which path they took. SSM: plain-text scripts, no passwords. (§ A Recorder That Remuxes Erases the Evidence of Loss)
- A relay to a decoder we do not control passes bytes, not packets (hash-identical). Test a supervisor by killing its child. PowerShell names are case-insensitive (`test_video02_ps1_names.py`). (§ A Relay That "Copies" Through a Demuxer Is Not a Copy)
- "Closed/finished" is a structural fact (the next segment exists, the process exited), never the time since the last write. (§ A Liveness Rule Keyed on Elapsed Time Fires During the Very Gap It Sho)
- Verify a media fallback by the property the consumer needs (volumedetect, look at the picture), not by exit code. Log the path each hour took. Never name a PowerShell parameter `$args`. (§ A Fallback Track Was Verified by Exit Code, Never by LISTENING)
- Run native tools from PowerShell with `Start-Process -Wait -RedirectStandardError` and judge by exit code + output size. Give ffmpeg an explicit muxer for odd extensions. Avoid automatic variable names. (§ A PowerShell Wrapper Around a Native Command Is Tested on the REAL Str)
- A reconnect never lands inside a file: close the segment on relay exit and trim to the last keyframe. "Plays in VLC" is not clean: run a full decode with timestamps, then again with `-threads 1`. (§ A Stream Copy Carries the Source's Torn Join Into Every Container)
