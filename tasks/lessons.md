# Lessons Learned — Active Rulebook

Core lessons that apply to all new parsers and ongoing work. Parser-specific quirks and historical bugs are in `lessons-archive.md`.

---

## Paid Money That Is Not Airtime and Not Production Is a HIDDEN LINE — the Shape Was in the Notes, and I Offered Four Other Options

**Session:** Lee, Vida WA Health Plan Finder REV2, "Interview segment (Mandarin) 4x airtime" $2,970.59 gross (2026-11-19)

**Rule:** REV2 added a paid row that is neither airtime nor production. I asked Lee to pick between
the Production box, a second CONTRATTISPESE row, leaving it out, and four airtime spots. He picked
the charge row and then corrected it: "the interview can't be labeled as production. And I don't
know when the interviews will air. They'll need their own line … hide from scheduler". That is
the services-line shape of 10/26 (CBM 2203, ACM 3211: 1 unit at the amount, 6:00a-6:01a, duration
1, `hide_from_scheduler=True`), and the notes already say CONTRATTISPESE counts as revenue nowhere.
The right option was in memory and was not on my list.

**How to apply:**
1. Before asking how to enter money with no air dates, grep the notes for the shape
   (`grep -rn hide_from_scheduler memory/ scripts/`); offer the precedent FIRST, as the
   recommendation.
2. In a parser, a paid non-airtime row other than Production is a named charge; in the automation
   it is its own hidden line on the header's money basis, and only `Production` goes in the
   Production box (`vida_automation.service_charges`, pinned by
   `test_production_box_no_longer_takes_every_charge`).
3. The hidden line's DATE decides the contract (phase) and the billing month and is on no sheet:
   the gather asks for it, default the answered start of flight 1.

## A Slow Path Was Blamed on the One Hop That Differed From the Fast Control — but the Slow Transfers Already Ran on the Fast Control's Hop; Name a Hop Only After a Test That Moves ONLY That Hop, and Measure Loss From the Sender Before Reading Throughput

**Session:** Lee, "FTP from the Datamover to ADSRV01 is slow again" (2026-11-09/10)

**Rule:** Pushes into the office through the BGW210 port forward ran 6-11 Mbit/s while an S3
download into the same box ran 290 Mbit/s, so I named the port-forward path. Lee pointed the
FTP client at ADSRV01's Tailscale IP: same speed. The discriminator had been in the FileZilla
log all along: the client is in ACTIVE mode (PORT), so every slow data channel was opened by
ADSRV01 OUTBOUND, exactly like the fast S3 download; the forward was never on the slow path.
The reading that fits every observation is one-direction packet loss between EC2 us-west-2 and
the AT&T circuit (sender `netstat -s` during a push: 0.8-0.95% retransmits vs 0.03% idle; TCP
at 29 ms and 1% loss is 5-10 Mbit/s), which S3 traffic does not cross. Same family as 9/15
("reproduce before naming the actor") and 8/7 ("pull a known-good peer as a control").

**How to apply:**
1. Before naming a hop, list every element on the slow path and the fast control and check
   which actually differ; a difference that is NOT on the slow path (the forward here) cannot
   be the cause. Read the protocol's direction (PORT vs PASV, who connects to whom) first.
2. A throughput number at a known RTT is a loss measurement in disguise: compute the loss
   that would produce it (`1.22*MSS/(RTT*sqrt(p))`) and then MEASURE it at the sender
   (`netstat -s -p tcp` deltas around the transfer, with an idle baseline), before and instead
   of more throughput runs.
3. When ICMP is blocked both ways (EC2 egress, BGW210), say the lossy hop cannot be located
   from here; do not pick one.
4. **Same night, second wrong actor:** the "carrier path" reading died the moment a second
   office host was used as the control: pushes into EDIT-04 over the same circuit, same minute,
   same tunnel ran 134-234 Mbit/s while ADSRV01 took 6 Mbit/s at 1% retransmits. Before naming
   anything upstream of a building, push into a SECOND host in that building. Two controls
   (a different source, a different destination) are the minimum before a path diagnosis.

---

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

## A Fix Keyed on the EVENT That Was Seen (a Reconnect) Misses the Same DAMAGE From Another Cause — Key the Split on the Damage Itself, and Measure the Position of a Loss Before Naming Its Source

**Session:** Lee, Jenna's "another file flashing black, the 7 AM file" (11/1 07:00) three days after the reconnect split (2026-11-02)

**Rule:** The 10/30 fix split a recording at every RELAY EXIT, because the 0800 join was the
only damage seen. 11/1 07:00 had no reconnect (no "relay exited" line 01:46-12:12) and zero
SRT drops (relay log 69 bytes), yet the recorder's ffmpeg log carried 16 "Packet corrupt
(stream = N, dts = D)" lines and the hour's AAC took the re-encode path; the decoder errors
sit at 174.4 s and 178.9 s of the file and the 0.5 s keyframe cadence has holes 174.6-181.1 s
= 07:02:54-07:03:00, the seconds the 0600 remux finished on the same single HDD. Same shape
as the join (GOPs referencing pictures not in the file), different trigger; the split never
fired. The recorder's log already named every such event with a source-clock dts; nobody
read it. Two wrong turns on the way: decoding the mp4's AUDIO to place the damage (the mp4's
AAC was re-encoded, so it is clean by construction; only the stream-copied video keeps the
damage), and `@($sec, $sec + $wrap, $sec - $wrap)` in PowerShell (the comma binds tighter
than + and -, so it is an array minus a number; the remote self-test caught it, the syntax
check did not).

**How to apply:**
1. A guard against a damage shape keys on the DAMAGE (here: the demuxer's own "Packet
   corrupt" lines), not on the one event that produced it last time. `Read-LossEvents`
   collects every dropped packet's dts each loop; `Remux-Closed` cuts the segment into
   pieces around each burst (`tests/unit/test_video02_recorder_instream_loss.py`).
2. Place a loss in TIME before naming its cause: position in the file (showinfo pts before
   the first "corrupt decoded frame", the keyframe-cadence holes) + the segment's start = a
   wall time to put next to the logs of everything else that ran (remux end 07:02:59). One
   data point at a 5%-of-the-hour position is a lead, not a verdict: the new loss line logs
   the wall time and the last remux window so the next incidents decide it.
3. To place damage, decode the track that was stream-COPIED; a re-encoded track has no
   errors left to find. Kill the long full decode before starting a cheaper probe, or they
   share one HDD and both crawl (the classifier refused the kill; 40 min lost).
4. A piece cut from a `.ts` with `-noaccurate_seek -ss` opens on the IDR; the same cut from
   an mp4 keeps discard-flagged pre-roll in front of it. Repair through a `.ts`, as the
   recorder does.
5. SRT latency is not a lever here: it is 8 s and the relay reports zero drops; a loss that
   never entered SRT (or happened after it) cannot be recovered by waiting longer.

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

## A `%-H` in a Nested Formatter Reached the Windows Server — Checklist Rule 12 Was Pinned Nowhere, and the Crash Waited for the First Cell of the OTHER Type

**Session:** Lee, "Unexpected token 'I', "Internal S"... is not valid JSON" opening the SFO log for 11/2 (2026-11-02)

**Rule:** The log viewer's `_fmt_t` formatted a `timedelta` by hand and everything else with
`strftime("%-H:%M:%S")`. Checklist rule 12 (6/11) says `%-d`/`%-m` are glibc-only and crash on
Windows, where every server runs; it was prose, so a nested helper written later kept the
directive. It never fired because every log cell is `[h]:mm:ss` (openpyxl → `timedelta`). SFO
11/2 Monday had two program rows pasted in as `h:mm:ss` (→ `datetime.time`), the first such cell
raised `ValueError: Invalid format string`, FastAPI answered 500 "Internal Server Error", and the
page's `JSON.parse` printed the first bytes of that body. Same family as 10/14 ("a comment is
not a constraint") and the `$args` PowerShell trap: a rule that exists only in a checklist is
re-broken by the next helper.

**How to apply:**
1. Format times from fields (`f"{h}:{m:02d}:{s:02d}"`), never `strftime` with `%-`;
   `tests/unit/test_log_time_format_windows_safe.py` greps src/browser_automation/scripts for
   the directive and pins every openpyxl cell shape (`timedelta`, `time`, `datetime`, str).
2. "Unexpected token 'I' … not valid JSON" from any page = a 500 whose body the client tried
   to parse. Reproduce the endpoint's `_run` with the WINDOWS checkout's Python
   (`/mnt/c/Users/scrib/windev/ctv-orderentry/.venv/Scripts/python.exe`, K: is not mounted in
   WSL); a Linux reproduction cannot see a platform-only crash.
3. A per-cell formatter is exercised by the cell TYPES the sheet can carry, not the ones the
   usual sheet carries: list openpyxl's return types for each number format the column can
   have and test each one.

---

## A Window Table With ONE Classifier Had a SECOND Reader in SQL — `ORA <= "23:59"` Dropped Every Spot After 23:59:00, and an Inclusive End Let One Minute Belong to Two Languages

**Session:** Lee, Toyota 13938 — "assigned traffic to all spots, except one spot that airs in CVC at 1159 on 11/4" … "it should apply Cantonese through 23:59:59" (2026-11-02)

**Rule:** The 8/7 point-in-time lesson gave `language_windows._win_bounds` the three rules
(start inclusive, end EXCLUSIVE, "23:59" means 24:00, <06:00 is the tail) and the
invariant test. The traffic-assign SQL in `_build_spot_filter` rendered the SAME table
by itself: `tp.ORA >= frames(from) AND tp.ORA <= frames(to)`, so the Wednesday Cantonese
23:30-23:59 block ended at 23:59:00 and the 23:59:10 bonus spot in the last break matched
no language (unassigned, invisible among 100+ assigned siblings), while 20:00:00 Monday
satisfied Cantonese 19-20 and Mandarin 20-23:30 both. A second string-comparison reader
(`_get_language_for_time`, `w_from <= "HH:MM" < w_to`) had the same 23:59 hole. Same
family as the 10/14 MARKET_TZ mirror and the 7/29 client/server grouping: a rule fixed
in the classifier is not fixed in the SQL that renders the same table.

**How to apply:**
1. Every consumer of a window table goes through ONE bounds function (`_lang_window_frames`
   → `_win_bounds`); `tests/unit/test_spot_filter_language_windows.py` renders the filter
   and asserts no `tp.ORA <=`, 23:59:59 inside, 20:00:00 in one language only.
2. Diagnostic signature: one unassigned spot in the day's LAST break (23:59:xx) on an
   otherwise fully assigned contract; the ORA sits past the table's "23:59".
3. Verify by rendering the filter against the real contract (3027, 11/4: spot 15512984
   now selected) before deploying; the re-run of the HL card assigns it.

---

## A Traffic PDF's Pages Are Separate FLIGHTS — Reading `pages[0]` Applied One Rotation and Left Two Days Blank (third appearance of "flight dates belong on the row")

**Session:** Lee, Tatari Lectric eBikes week of 11/2 — "These instructions are multiple pages, but not all pages are being applied" (2026-11-02)

**Rule:** `parse_tatari_traffic_pdf` read `pdf.pages[0]`. Tatari prints one flight per PAGE:
page 1 = 11/04-11/08 Wed-Sun with three ISCIs (10/45/45), page 2 = 11/02-11/03 Mon-Tue with
a different three (45/45/10), one ISCI on both. The card showed page 1, the Assign loop ran
page 1's window, and contract 3134 ended with 150 unassigned spots on Mon-Tue beside a
correctly rotated Wed-Sun. The 9/7 Direct Donor lesson said "grep every parser in the family
for the same shape the day the lesson is written" and then listed Tatari among the
"single-window formats" that `tatariPeriods()` wraps unchanged — the sweep took the parser's
word for its own shape instead of looking at a multi-page file. SAGENT 7/22, IW CCA 10/28,
and now Tatari: "read every page" has been written three times.

**How to apply:**
1. Every page-oriented traffic/order reader iterates `pdf.pages`; a page's own tables
   belong to that page (`build_instruction(pages, year)` takes `(text, tables)` per page).
   A page with ISCI rows and no Flight row, or a Flight row with no ISCI rows, REFUSES by
   page number; a blank page is skipped. Never let one page's window stand in for another's.
2. Dedupe a spot on `(ISCI, from, to)`, never on ISCI alone — the same creative legitimately
   sits on two flights at different weights (the Direct Donor rule, applied here).
3. The card emits `periods` whenever a format CAN carry more than one window; the single-
   window case is `periods == [one]`, so the page needs no format branch.
4. Diagnostic signature: a contract whose first days of a week are `(unassigned)` while the
   rest carry a rotation (`trafficPalinse → TPALINSE.ID_FILMATI` grouped by DATA); one query
   named the two days before the code was read.
5. Same treatment the same day (Lee: "Same treatment"): `ma_traffic_parser` reads every
   page and keeps EVERY date segment as a period (it had kept the one segment with the
   most ISCIs as "the primary rotation" and dropped the rest); no MA traffic PDF is on
   hand (the seven "MA" files in incoming/Used are WorldLink IOs for MA clients), so the
   shape is pinned on hand-built row text. The Admerasia traffic readers (grid geometry,
   cell colours, text and vision legends) are page-1 by design and all 16 IOs on hand are
   one page, so `resolve_traffic` REFUSES a multi-page IO by name instead of matching
   page 1 silently; the ISCI key is read from every page.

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

## A "Reapply" That Writes ONE Column of a Seven-Column Assignment Leaves a Row That Says Two Things — Every Creative Writer Goes Through One Full-Row Function, and a Two-Day Scan Shows Only the First Slice

**Session:** Lee, Broadcast Health "6 playlist rows bound to a missing file" after the WorldLink room (2026-10-31)

**Rule:** The WorldLink room's restore step lets Etere re-place the blacklisted spots (COMS, no
creative, no binding), then "reapply filmati" ran `UPDATE TPALINSE SET ID_FILMATI = …` alone on
the new rows. A row that carries a creative is seven columns (COD_PROGRA, TITLE, ID_FILMATI,
NEWTYPE, SUPPORTO, ASPECT, DURATION_P — what the traffic assign route writes), so 78 CVC rows
for 11/2-11/29 said "creative 146733" and at the same time COMS, `(Line 27) M-Su 7p-11p`, no
duration, EMPTY SUPPORTO: the CIB would FINDCLIP forever and the slot airs black. The six
COTE15E02 rows in the same batch were fine only because Etere had picked the copy from the
line's pool itself. The scan's `--days 2` window showed six of the 78; the rest would have
surfaced one day at a time. Same family as 10/9 ("a copy diff is SELECT * minus the fields you
intend to change") and 9/14 ("a guard applied to one path is not applied").

**How to apply:**
1. One writer: `tpalinse_assign.assign_creative(cur, tp_id, filmati_id)` — code and title
   from FILMATI, NEWTYPE from the line's booking code, SUPPORTO from `playout_binding.binding`,
   aspect/duration from the copy the binding rule picks; writes nothing when the asset has no
   sized copy. `tests/unit/test_tpalinse_assign_full_row.py` pins its column set to the assign
   route's and refuses any `UPDATE TPALINSE SET ID_FILMATI = … WHERE` in orders.py.
2. When a scan flags N rows, ask what the same signature counts over the WHOLE future, not
   the scan window (`RTRIM(SUPPORTO) = '' AND ID_FILMATI > 0 AND NEWTYPE = 'COMS'`): 6 → 78.
3. A one-second LASTUPDATE batch across many dates is a tool's write, not the scheduler's;
   ask the operator which tool before reading code (Lee named the room in one line).
4. Repair = `scripts/repair_worldlink_room_half_rows.py` (dry run / --apply): full assignment
   per row, in-txn verify (signature gone, scan predicate empty, each asset equals a bound
   sibling column for column except NEWTYPE), restore .sql in logs/, fresh-connection
   readback. From KL every statement is ~0.4 s RTT, so 78 rows take ~3 minutes — a "hang"
   under a 100 s timeout was the network (8/27 lesson, again).

---

## An Order Whose Flight Is Not on the Document Normalizes to ONE Month in the Bridge — the Gathered Answers Must Reach the Backwrite's View of the IO, and the One-Click Backwrite Is Rehearsed Before the Parser Ships

**Session:** Lee, Harrah's Northern California 3231 — "can you see why maybe it isn't back writing" (2026-10-30)

**Rule:** Charmaine's Monthly Estimate sheet carries a MONTHLY spot count per row and no dates;
the start Monday and month count are answered at the gather. The entry walked `order_plan`
(54 lines, 708 spots, $15,360) and was right. The backwrite manifest's `io_detail` came from
the generic `_normalize_order`, which read each row once: 66 paid spots, $2,560, no flight
dates. The one-click reconcile then compared that one month against Etere's six and held the
order in Awaiting. The 10/20 Imprenta sweep test could not see it: the line class HAS `rate`
and `total_spots`, they just mean "per month". The answers that date the order were already
in the manifest (`user_inputs[0]`: `start_date_override`, `months`); nothing handed them to
the bridge. I rehearsed the dry run and the detection, never the manifest → reconcile step.

**How to apply:**
1. When a parser's flight (dates, month count, start) is a GATHER answer rather than a document
   field, the bridge normalizer takes the gathered dict (`get_order_detail(..., user_inputs=)`)
   and walks the automation's own planner, so the IO detail is exactly what entry wrote. The
   manifest writer passes `orders[0].order_input`; the refresh path passes the manifest's
   `user_inputs[0]`; the preview (no answers) uses the gather's defaults and SAYS so in a
   warning.
2. A line whose count is "per month" / "per week" with no dates is a per-month shape, not a
   total: a detail with lines but no date anywhere (`_io_detail_is_undated`) is re-derived on
   retry, the way a $0 detail is.
3. Rehearsal for a new parser includes the backwrite: `get_order_detail` on the fixture with the
   gathered answers must match the dry run's line count, paid spots and money
   (`test_bridge_detail_is_the_entered_plan_when_the_gather_answers_are_known`), before the
   first live entry, not after the AE's popup.
4. The legacy `/backwrite` page reconciles Etere against itself (no IO detail), so it "validates
   fine" on the same order; that is a weaker check, not a contradiction.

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

## A SQL Filter Compared a MARKET-LOCAL Time With the Server's PACIFIC Clock — "Upcoming" Must Be Decided After the Timezone Conversion, in One Clock; and an Agent Handed a Past Start Records NOW

**Session:** Lee, Admerasia McD 3189 WDC — "go to add the two spots again, the recorder just instantly starts recording. The spots aren't airing so why?" (2026-10-27)

**Rule:** `_fetch_etere_spots`'s upcoming filter was `tp.DATA + ORA >= GETDATE() + 10 min` in SQL.
`TPALINSE.ORA` is the market's own broadcast clock (a WDC spot at 21:08 is 21:08 Eastern = 18:08 PT)
while `GETDATE()` is Pacific, so every Eastern spot stayed "upcoming" for three hours after it aired
and Central ones for two. At 19:15 PT Lee pulled 3189 to re-book a cut-off capture, the page listed
the 21:08 ET spot that had aired at 18:08 PT, Schedule All posted its capture_start (18:07:44 PT,
converted correctly, already past), and the Datamover agent treats a past start as "start now":
65 s of whatever WDC was airing at 19:17 PT, filed as the spot. Three clicks also booked the next
day's spot three times — the page's Schedule All had no dedupe (the server's auto path did). The
PT conversion already existed five lines below the SQL; the filter just ran before it.

**How to apply:**
1. A "future / upcoming / expired" predicate on a column whose clock is per-row (market, user,
   device) is applied AFTER the conversion to one common clock, never in SQL against `GETDATE()`.
   SQL keeps only a date prefilter (`DATA >= yesterday`); the cut-off and the "first upcoming
   airing" pick live in Python in PT, with `now_pt` injectable for tests
   (`test_airchecks_upcoming_filter_sql.py`: a WDC 21:08 ET row at 19:15 PT is NOT upcoming).
2. "First airing" means first UPCOMING airing: rank after the filter, not before it.
3. Any client that POSTs captures dedupes against the agent's queue with the same key as the
   server (`ISCI | network | start-to-minute`); a second click reports "already queued".
4. Diagnostic signature: a capture whose `created_at` is later than its `start_time`, or a
   "complete" capture seconds after it was created. The agent list shows it in one read.
5. A cut-off recording cannot be re-done; book the ISCI's NEXT airing (here 10/29 21:18 ET,
   capture 9ee7d527) — once the filter is right, `schedule_airchecks_for_contract` does
   exactly that and skips the one already queued.

---

## The Market a Non-Airtime Contract's Money Lands In Is the Operator's Call Every Time — Ask, Never Infer It From the Client

**Session:** Lee, ACM services contract 3211 (2026-10-26) — "it's good to ask which market should the money be applied to, since any client can be for any market"

**Rule:** I entered six hidden production/services lines on NYC because nothing in the email named
a market and NYC is the master station; Lee had to ask for a move to LAX ("it's a California
client"), and I then wrote LAX into the script as the default — a second inference. A station is
where revenue is reported; for money with no airtime nothing in the document decides it, and the
client's home does not either (any client can buy any market). Same family as the 9/28 "naming
convention is the user's call" and 10/12 "billing type at entry is a choice" lessons.

**How to apply:**
1. Any entry whose market is not stated BY THE DOCUMENT (services, production, make-goods moved
   between stations, $0 event contracts) prompts `Which market should this money be applied to?
   [<precedent>]` before the dry run; the bracket default is the last answer, never a derivation.
2. Do not silently fall back to the master market (NYC) for a line's station — the header's
   station is NYC by convention, the lines' station is a decision.
3. When the user corrects a value, do not bake the corrected value in as the new default without
   asking whether it is a rule; here it was a one-off.

## A Prompt Default Described From the Flow I Tested Is Not the Default of the Flow the User Chose — Run the Gather the Way the User Said They Would Use It Before Describing What It Offers

**Session:** Lee, California Black Media 3208 — "This isn't what was offered me" (2026-10-26)

**Rule:** Lee chose "proposal only" for the CBM parser; I built the IO as an optional companion
and then described the description default ("offered as `CA Black Media - SOS Vote Education C3
2611`") from dry runs where BOTH files sat in the fixture folder. He dropped the proposal alone
(as he had said he would), the companion search found nothing, and the gather offered
`CA Black Media - SOS 2611`, ref `SOS`, end 11/8 — three values he had to type from memory of my
summary. The manifest's `io_detail.description` (`... - SOS 10/26-11/08`) was the one-query
proof of which flow ran. Fixed by asking for the campaign name whenever the IO is absent.

**How to apply:**
1. When a value's default depends on an optional input (a companion file, a DB row, an env
   flag), state the default for EACH branch, or test the branch the user named. "Offered as X"
   is a claim about the user's screen; run the gather on the exact input shape they will use.
2. A default that needs information the chosen input cannot carry (the campaign name is only on
   the IO) is a PROMPT, not a derivation — ask, with the sheet's tag as the fallback.
3. To learn what an entry actually saw, read its manifest (`io_detail` is the parser's view of
   the dropped file; `user_inputs` are the answers) before asking the user to recall a prompt.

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

## A `%%` Escape Only Survives the Formatting Pass It Was Written For — Move It Into a Fragment Interpolated as a VALUE and It Reaches SQL Server Verbatim

**Session:** Lee, "why won't traffic assign?" on 3189/3190 (2026-10-23)

**Rule:** The aircheck spot query is a Python `%`-formatted template executed with NO params. On
10/16 the `upcoming_only` filter (with `tp.ORA %% 86400000`) was moved out of the template into a
fragment passed through `%s`; values are not re-formatted, so the doubled percent reached SQL
Server and every auto-aircheck since reported `Incorrect syntax near '86400000'`. The traffic
assign itself succeeded; only the capture booking was skipped, and the page's green "Assigned"
plus an amber warning read as "traffic won't assign". No test rendered the SQL.

**How to apply:**
1. When refactoring a string into a fragment, re-check every escape in it against the pass it will
   now go through (`%%` → `%` only once, and only in the template, never in a value).
2. A query built by string formatting gets a test that renders it and asserts the exact text
   (`test_airchecks_upcoming_filter_sql.py`: no `%%`, a single modulo, the contract id in place).
3. Diagnose "won't assign" by reading the DB first: `TPALINSE.ID_FILMATI` on the contract's
   placements and `CONTRATTIFILMATI` were already right; the warning named the actual failing step.
4. After the fix, run `schedule_airchecks_for_contract(id)` by hand for the contracts that
   were assigned while it was broken (dedup makes it safe); 3189 and 3190 booked 2 each.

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

## A Renamed Parameter Was Fixed at ONE Handler — Every Handler→Automation Call Is Pinned by One Signature Sweep, Not by the Next Operator's Crash

**Session:** Lee, opAD NYSDOH 3180 — "process_opad_order() got an unexpected keyword argument 'user_input'" (2026-10-15)

**Rule:** The direct-DB conversion renamed the automations' `user_input` to `pre_gathered_inputs`;
the 6/26 Impact lesson fixed the one handler that crashed and noted the AST sweep that found it.
opAD and Intertrend kept passing `user_input=` for four months, so Lee answered every gather
prompt (customer 44, code, description, separation) and entry died on a TypeError with nothing
written. Same family as "a lesson applied to one parser is not applied" and "a gather that
succeeds is not evidence the handler agrees" (Crispin 8/10). The same run showed two more
list-not-shape defects: the client regex ran to end of line ("NYS Department of Health
Estimate: 3180", so customers.db never matched and the default code was "opAD NY Department of
Hea 3180"), and the day regex was the list of patterns seen so far, so the IO's "M-Tu" rows
parsed as "M" (four lines would have aired Monday only).

**How to apply:**
1. `tests/unit/test_handler_kwargs_match_automations.py` reads every `_process_*_order` call
   site against `inspect.signature` of the imported automation; it fails on any keyword the
   callee lacks (self-tested on the `user_input=` shape). A parameter rename is done when that
   test is green, not when the one crashing handler is patched.
2. A field regex ends at the NEXT label on the line (`Estimate:`, `Media:`) or end of line —
   never at `\n` alone; a token regex matches the SHAPE (`token(-token)?`), never a list.
3. Naming defaults come from the customer's OWN prior contracts in Etere (`_precedent`: short
   name of the latest code, the description prefix most prior descriptions share, the three
   latest pairs printed above the prompt) and the PDF's own Description line is printed so a
   campaign tag is one edit, never a guess. Fixture: `tests/fixtures/opad/nysdoh_nysoh_3180.pdf`.

## A Table Whose Comment Says "Mirrors X" Was Fixed Only at X — Pin Every Mirror With a Test the Day the First One Is Written

**Session:** Lee, "I just set up a recording for 2359 MMT time, and it was an hour early … I thought we fixed that" (2026-10-14)

**Rule:** The 10/6 fix moved MMT to Central in `airchecks.py` `MARKET_TZ` (the auto-schedule
path) and nothing else. The manual form on `/airchecks` converts the typed market-local time
with its own JavaScript `MARKET_TZS`, whose comment says it mirrors the server table; it stayed
on Eastern, so Lee's 23:59 MMT ShopLC capture booked at 20:59 PT and had already run as
"complete" by the time he reported it (rebooked by hand at 21:59 PT, capture 8d723a78). The
8/13 memory note named both tables in one sentence; the 10/6 commit touched one.

**How to apply:**
1. When a value lives in two places and one is labelled a mirror, the fix is a test that reads
   both and asserts equality (`test_airchecks_market_tz_mirror.py` regexes the template's
   table against `MARKET_TZ`), written the day the first mirror exists. A comment is not a
   constraint. Same family as the DP client/server airing grouping (7/29) and the
   `language_windows` two-mirror drift.
2. Before saying "fixed" for a table change, grep the repo for every other spelling of the
   table's keys (`grep -rn "America/New_York"` here listed the template in one line).
3. A capture the agent has already run cannot be edited (400 "only scheduled or pending");
   rebook a new one at the right instant, and re-create rather than PATCH when the note
   is wrong, because the subfolder is derived from the note at creation only.

---

## The Second Finish Victim Was a READ With No Retry — a Guard Added to the Write Path Is Not Added to the Page That Loads Before It

**Session:** Maija forwarded a 1205 on the Fill & Finish WDC 10/13 day list (2026-10-14)

**Rule:** The 10/8 retry covered `apply_window`; the 10/13 NOLOCK covered `_insert_event`'s
watermark reads. The day list (`/finish/day` → `list_programs` → `plan_window` →
`load_inventory`) had neither, and the graph for spid 132 (07:51:27 PT, the Bee) shows it as
victim: the PI/PSA inventory scan held S on FILMATI row 115084 (Ship of Mercy) while its
last-aired subquery seeked `TPALINSE#ID_FILMATI2` into a Daily Programming thread's
uncommitted fill rows for the same PI, and that thread's `_apply_filmati_sync` UPDATE FILMATI
wanted X on the row. Same cycle three times in fifteen minutes (07:46, 07:51, 08:01) while
someone ran DP for 10/13 from the Bee at 07:44. The watermark fix held — zero
`SELECT MAX(id_tpalinse)` victims on 10/13 against ~20/day before — and the SP-vs-SP
residue (150 on 10/13, 122 on 10/7, 190 on 10/9) is the retries' job, not new.

**How to apply:**
1. When a 1205 lesson lands on one statement, list every other read the same page runs
   BEFORE the user can click (`grep -n "cur.execute" finish_plan.py finish_service.py`) and
   ask of each: does it need other sessions' uncommitted rows? A ranking, a watermark, an
   inventory never does → `WITH (NOLOCK)`; a window read that the write will act on does.
2. A read-only endpoint retries a 1205 the same as a write (`read_retrying` in
   `routes/finish.py`, applied to day + plan); the only state is the request itself.
3. The graph query is `scripts/deadlock_report.py --since <day>`; to pin a screenshot, grep
   the raw XML for the Process ID the error names (`spid="132"`) — the inputbuf is the
   exact statement, COD_USER and date included, so it is the incident, not a lookalike.
4. Verify on the next DP morning: `deadlock_report.py --since <deploy day>` should list no
   `SELECT f.ID_FILMATI` victims.

---

## A Retry Was Wrapped Around a 1205 Whose Partner Was Never Looked Up — SQL Server Keeps Every Deadlock Graph; Read It Before Naming the Actor (98% Were Our Own Watermark SELECT)

**Session:** Maija, "wait time seems longer … Ashe got this new error after the long wait" (2026-10-13)

**Rule:** The 10/8 Finish fix retried a 1205 three times on the assumption that the partner was
"the scheduler, Exec Editor or another Finish". Nobody had read a deadlock graph. The
`system_health` extended-event ring (readable after `GRANT VIEW SERVER STATE TO [etere_app]`,
granted by Lee 10/13; `scripts/deadlock_report.py`) held 16,286 graphs since 7/10: 98% were
`_insert_event`'s two watermark SELECTs (9/14 identity fix) — the identity read seeks
`TPALINSE#ID_FILMATI2 (ID_FILMATI, DATA, LIVELLO, COD_USER)`, walks the keys the sibling market
threads just inserted for the same asset, waits on their X locks, and two threads waiting on
each other's uncommitted row is the cycle. A Daily Programming run deadlocked 200-500 times
with itself (each one a full-market rollback and retry; runs of 10-27 minutes), and any Finish
that ran during one was drawn in: Ashe's SEA 10/11 Finish from the Bee was the victim seven
times in 70 s on Saturday 06:26 PT while the Jumpbox ran DP for 10/13-10/14 East/Central —
two shows, three attempts each, exactly the screenshot. The retry's 1-3 s delays cannot
outlast a storm we generate ourselves. Lee's "one show, one market at a time, never an issue"
is the control: with one writer there is nothing to cycle with. The zone buttons (10/7) made
two-host, two-zone concurrent DP the normal workflow, so the storm got louder the same week
the retry shipped.

**How to apply:**
1. Before writing "X deadlocks with Y", run `scripts/deadlock_report.py --grep <stmt>`; the
   graph names the partner's statement, host, program and wait. A retry built without it is
   a guess with a sleep in it (same family as 9/15 "Etere rewrote it" and 8/27 "probe before
   stating").
2. A read that wants only its OWN session's row (identity after insert, a watermark that
   only has to be older than the insert) reads `WITH (NOLOCK)`; the shared index path is
   where sibling transactions' uncommitted keys live. Pinned by
   `test_watermark_reads_never_wait_on_other_markets_uncommitted_rows`.
3. Verify a contention fix on the next REAL runs, not a harness: `deadlock_report.py
   --since <deploy date>` — a DP run should show near zero graphs (the 94 SP-vs-SP cycles
   since July are the residue the retries still cover). The classifier refused a 5-thread
   rolled-back reproduction on production; the graphs were the better evidence anyway.
4. Timing a Finish from Lee's laptop (KL → Oregon RTT) measures the network, not the tool:
   110 s with the session idle at every sample. Measure from the Bee/Jumpbox.
5. Etere's own `EtereSch.exe` opens `begin tran schedulechange; update tpalinse … set
   type=type where data=… and cod_user=…` — an X lock on every live row of a market-day —
   for seconds at a time; 46 graphs since July had it as a party, and our Finish mostly WON
   those (the scheduler was the victim). Not the cause here, but it is why a Finish can
   block for a few seconds with nothing of ours running.

---

## A Production Write Ran After a Failed Edit — Every Step Before a Live Write Is Chained, and a Heredoc Is Not a Chain Link

**Session:** Lee, Vida / Puget Sound Energy first entry — "why are you putting it on Calendar billing?" (2026-10-12)

**Rule:** The entry command was one Bash call: a Python heredoc that patched the automation
(add `media_center_id=317`), then `ruff && pytest && git commit && push && deploy`, then the LIVE
entry. The patch's `assert old in s` failed because `ruff format` had rewrapped the line a step
earlier; the heredoc's exit status did not stop the chain (the `&&` chain started on the NEXT
line), `git commit` found nothing to commit and the `&&` chain died there — but the entry was a
separate statement after an `echo`, so it ran anyway, with the unpatched code. Three contracts
entered with a value I had just said I would change. Second defect in the same minute: the value
itself was an inference (two 2024 PSE contracts were Calendar; the flights are calendar months)
that I had put into the plan as settled; Lee wanted Broadcast and asked why.

**How to apply:**
1. A live write is the LAST statement of a chain whose every link is `&&`, including the edit
   step: run the patch as `python3 script.py && ...`, never as a heredoc followed by a newline.
   Better: never bundle an edit with a production write at all — edit, test, commit in one call,
   read the result, THEN write in a separate call.
2. An `assert old in s` edit right after `ruff format` is a known trap: format first, then read
   the exact text, then edit (or use the Edit tool on the current file).
3. Billing type (CENTROMEDIA Broadcast/Calendar) at ENTRY is a choice the operator makes per
   client, not a derivation from the flight shape or a prior contract. Offer it as an option with
   the precedent named, like the code/description previews — the 9/28 "naming convention is the
   user's call" lesson, applied to billing. The 9/3 lesson ("billing type comes from Etere, not
   the operator") is about BACKWRITE reading the contract, not about entry choosing it.
4. Readback after the live write (fresh connection: headers, line counts/spots/money, separation
   frames, CONTRATTISPESE, blocks per line) caught nothing wrong — because the wrong value was
   the one I had verified against. A readback checks the write, not the decision.

---

## A "Copy of the Source Line" Copied Its SCHEDULED Status — ROWSTATUS 1 Means "Done", and the Scheduler Skips It; Read the Notes Before Diffing Columns

**Session:** Lee, Lexus make-good — "I see the new MG lines for 208 and 210, but nothing for estimate 202" … "we have gone over what the different status numbers mean before. It should be in notes" (2026-10-09)

**Rule:** The make-good script built each MG line as a column-for-column copy of its source and
passed the source's `ROWSTATUS` through. The 2740 (NYC) sources were fully placed, so they sat at
1 = Scheduled; the SFO sources were 0. The five NYC copies and the moved NYC line inherited 1 and
the traffic engine skipped them — invisible in Lee's scheduler while the SFO ones showed. The
lifecycle (0 Ready / 1 Scheduled / 2 Change Data / 15 locked) was already in memory
(`project_direct_client_status`, source-confirmed 5/22) and the archive; I profiled the column
from scratch instead of reading it, and reported "1 is normal" from a distribution that was
dominated by lines that are done. Second copy defect in the same diff: `add_contract_line`
stamps the client's default Nielsen target (0001 Gambling - Casinos), so the NYC copies lost
the source's 0013 Auto - Import Autos; my column diff listed only the columns I thought of.

**How to apply:**
1. A line's `ROWSTATUS` is a STATE, not a property: a line that must still place is 0, full
   stop. Any script that creates, moves, re-dates or re-counts a line sets 0 explicitly and
   asserts it on readback (the make-good script now does; the WL revision already did).
2. When a value has a documented lifecycle, grep the notes (`grep -rn ROWSTATUS memory/ tasks/`)
   BEFORE profiling the database — a distribution tells you what is common, not what it means.
3. A "copy" diff is `SELECT *` minus the fields you intend to change, never a hand-picked list;
   the hand-picked list is exactly where the forgotten column hides (Nielsen here, SUPPORTO 9/1).
4. Repair done 10/9: ROWSTATUS 0 + source Nielsen on 76413, 85676-85680; a line-level query
   "N_PASSAGGI > placed AND ROWSTATUS = 1" across the three contracts returns 0.
5. Same afternoon, third copy defect (Lee: "can you refresh the program blocks for those new
   lines?"): a MOVED line keeps the `contrattifasce` rows the SP loaded for its ORIGINAL dates —
   a Fri-only 10/9-10/11 window had loaded the Friday block id only, so after the move to
   10/12-10/18 the Vt Variety 11:30 line and the 2:1 bonus line on 2747 were missing the four
   Mon-Thu block ids (the SFO Vietnamese noon shows are a different block per weekday). Any
   re-date of a line is followed by `assign_blocks_for_existing_line` AND a diff of attached vs
   expected (Etere's loadBlock query over the NEW dates/days/window); "fasce > 0" is not a check.
   The make-good script now does both; refreshed 85111 (1 -> 5) and 85135 (8 -> 12) by hand.

---

## A Control Room Utility Named "Delete Spots" Deleted ONE Table — and the Ghost Guard Could Not See the Rows It Left (third appearance of the 7/14 lesson)

**Session:** Lee, Lexus 2740/2742/2747 weekend pull — "I used the delete spots utility … I see that it made orphaned records" (2026-10-09)

**Rule:** `/scripts/delete-spots` (`scripts/delete_scheduled_spots.py`, 2026-06) deletes
`trafficPalinse` only. It predates the 7/14 ghost lesson and was never swept when that lesson
was written, so Lee's by-hand pull of 28 Lexus spots left 28 Idle `COMS` rows in the NYC/SFO
playlists for 10/9-10/11, the first due to air at 11:09. `check_ghost_spots.py` then reported
"Playlist clean" because `GHOST_WHERE` required `NEWTYPE = 'COM' AND ID_FILMATI > 0` — the
Lexus rows had no copy yet (`COMS`, `ID_FILMATI = -1`). Two guards, both blind to the same rows:
the tool that made them and the scan that was supposed to catch them. Found only because Lee
looked at the contract himself.

**How to apply:**
1. When a lesson says "every X must do Y" (7/14: every unschedule removes BOTH tables), grep the
   whole tree for every X the day the lesson is written — `grep -rn "DELETE FROM trafficPalinse"`
   would have listed this script in June. A lesson applied to the path that broke is not applied.
2. A ghost predicate keys on the row's ROLE (contract spot types COM/COMS/BNS/AV, LIVELLO 0, no
   trafficPalinse), never on an attribute the row may legitimately lack (a creative). Validate
   the predicate against the live profile: today every future contract-type row is backed, so
   the wider predicate flags nothing extra and would have flagged all 28.
3. The by-hand pull Lee actually wanted is a BLACKLIST (off both tables + `Traffic_ScheduleList`
   PassageMiss, so ordered = placed + blacklisted). That is now `/scripts/blacklist-spots`
   (`scripts/blacklist_scheduled_spots.py`: preview, refuses aired spots, backup .sql of every
   row, one transaction, in-txn verify, fresh-connection accounting readback, `--rehearse`).
   delete-spots itself now removes both tables too (Lee: "Let's fix it"), with the same backup,
   aired refusal and in-txn verify; the two cards differ only in the blacklist accounting.
4. Cleanup recipe (same as 9/9): pin the exact ids, assert each matches the ghost signature
   (LIVELLO 0, STATUS I, no copy, no trafficPalinse), back up as INSERTs with IDENTITY_INSERT,
   DELETE, re-count from a fresh connection. `logs/lexus-2610-ghosts-restore-20261009.sql`.
5. Make-good convention (Lee): a line that is MOVED or ADDED for a make-good gets `MG ` in front
   of its description; a line that is only trimmed keeps its description. Script pattern:
   `scripts/repair_lexus_2610_weekend_makegood.py` (move whole-weekend lines; trim spanning
   lines + add an MG copy via `add_contract_line` on one `autocommit=False` connection; rebuild
   day revenue; assert the MG copy equals its source column-for-column, separation compared in
   minutes because the old web form wrote 44956 frames where we write 44955).

---

## A Guard Written for One Workflow Freezes the Next One — When the Operating Pattern Changes, Re-Read Every "Never Touch" Rule Against It

**Session:** Lee, Maija/Ashe "Fill & Finish doesn't move the spot in the final break" (2026-10-08)

**Rule:** The 8/12 Break Optimization guard froze any break holding spots booked for a later
window ("never optimize another show's commercials into this show"). It was right for the
August workflow, where programming was placed for the whole day before Optimize ran. The team
now runs Finish show by show, so the next show is usually NOT placed and EE has pulled its
spots up behind this show's final break — every final break trips the guard, this show's own
misordered spots are never fixed, and Optimize reports "0 need reordering" because the checks
were switched off, not because they passed. Ashe moved the spots by hand for weeks. The data
needed for the right split was already on every row (`trafficPalinse.offset`, the booked
break): own = booked inside the window or unbooked fill, foreign = booked at/after the end.

**How to apply:**
1. A guard that says "do nothing to X" encodes an assumption about what else is true when X
   occurs. When the team changes HOW they operate (whole day → show by show), grep the
   guards (`programming_missing`, `unplaced`, "suspended") and ask which assumption moved.
2. Prefer splitting over freezing: act on the part you own (order this show's spots, keep
   total length so the tail does not move), leave the part you do not (identity, never
   written), and show both on the page. Freeze only the case you cannot split safely (a
   foreign spot interleaved among ours).
3. A suppressed check must not display as a pass. "0 need reordering" with checks suspended
   is the same lie as the 10/1 "nothing to do" on a 100% skip.
4. Artifact filters come in pairs: excluding the tail from separation was half the fix; the
   same compacted positions exist PAST the window end (SEA 12:58 vs 13:07), so the cutoff
   must apply to the comparison set too. Validate on the live day across all markets
   (`scratchpad bo_scan.py` pattern), not on the one screenshot.

---

## A Bucket Fed by TWO Queries Must Be Re-Derived From BOTH at Apply Time — and a Guard That Skips 100% of the Selection Is a Failure, Not a Green "Done"

**Session:** Maija, S3 Cleanup "Expired in Etere, no file in S3 … says not expired … remove did nothing" (2026-10-01)

**Rule:** The scan filled the "dangling" category from two sweeps: the expired query AND, when an
old-programming range was set, `categorize_aged`'s leftovers (not-yet-expired shows whose S3 object
is gone). The apply's safety re-derivation ("act only on ids still in the category") re-ran the
EXPIRED query only, so all 1,178 selected ids were "skipped (changed since the scan)", the run
logged `[DONE] nothing to do`, exited 0, and the page showed a green ✔ Done. Three defects in one:
the label lied ("Expired in Etere" over rows marked "not expired"), the apply and the scan drew
from different sources, and a 100%-skip was reported as success. Separately, "Done. Rescanning…"
never changed because the rescan re-rendered the list but nobody updated the banner.

**How to apply:**
1. When a category/bucket is filled from more than one query, the apply-time re-derivation must
   run the SAME set of queries with the SAME parameters the scan used (here: pass the aged range
   through). Grep every `cats[k].extend(...)` for a second producer before trusting a single
   re-fetch.
2. A skip guard that drops EVERY selected item is a disagreement between page and server, not a
   clean no-op: exit non-zero with a `[WARN]` that names the count, so the banner turns amber.
   "Nothing to do" is only a success when nothing was asked for.
3. A section label must describe the rows' shared property, not the first producer's. If a row
   can carry "not expired" under a heading that says "Expired", the heading is wrong.
4. A status banner set BEFORE an async follow-up ("Rescanning…") needs a second write AFTER it
   resolves; otherwise the UI reports a state that ended minutes ago.

---

## Deleting a Line Inside the Contract in the Etere App Is the Safe By-Hand Trim — Ghost Spots Come From OUR Code, Not From the App's Line Delete

**Session:** Lee, Lexus R4 revisions on 2742/2747 (2026-09-30)

**Rule:** I told Lee that deleting the placed October lines by hand would strand playlist rows
and that only a script could avoid ghosts. Lee: "When I do that in Etere app, all safeguards are
performed, everything is unscheduled and it is impossible to have ghost spots. Ghost spots only
occur when we run the code you and I developed together." He is right: every ghost incident
(WL `_unschedule_spots` 7/14, the 9/3 hiatus done with the bulk Unscheduler utility) came from
a path that touched one table. The app's contract-line delete is Etere's own full unschedule.
I generalised the 9/9 Unscheduler-utility lesson onto a different operation.

**How to apply:**
1. For a by-hand trim of unaired lines, the recommendation is "delete the lines in the contract
   in the Etere app", not a repair script. Scripts are for what the app cannot do (re-attribute
   placements, partial-week trims, bulk work across many contracts).
2. Do not extend a lesson about tool X ("the Unscheduler utility leaves TPALINSE rows") to
   tool Y ("any delete in Etere") without a reproduction on Y. Name the exact operation a
   lesson covers when writing it.
3. The ghost check stays mandatory after OUR write paths; after the operator's app delete it is
   a courtesy check, and saying otherwise costs credibility.

---

## A Contract Line Has TWO Date Pairs — DATESTART/DATEEND Is What the Form Shows and the Scheduler Honours; a Hand Edit of DATA_INIZIO/DATA_FINE Alone Changes Nothing Visible

**Session:** Lee, "the actual dates on the lines still don't look trimmed" (2026-09-30)

**Rule:** My two trim scripts updated `CONTRATTIRIGHE.DATA_INIZIO/DATA_FINE`, verified them from
a fresh connection, and reported "trimmed". The line form reads `DATESTART/DATEEND`. In 9,384
recent lines the pairs are equal 98.5% of the time; where they differ (3068, trimmed by hand in
the web form) DATESTART/DATEEND is the NARROWER pair and every placement sits inside IT, so it is
the effective window and DATA_* is the original/week-boundary pair. The header has the same
shape: `DATA_ACQUISIZIONE` tracks `DATA_INIZIO` (181 of 202). My readback verified the column I
wrote, not the value the user sees — the 9/23 "read back what you meant to write" rule needs
"…in the place the user reads it".

**How to apply:**
1. Before hand-editing an Etere column, list the table's columns of that type
   (`INFORMATION_SCHEMA.COLUMNS … DATA_TYPE LIKE '%date%'`) and diff a row Etere itself edited
   (here: any line whose form dates differ from its week dates) to learn which twin the UI uses.
2. Line dates by hand = `DATA_INIZIO, DATESTART, DATA_FINE, DATEEND` together; header =
   `DATA_INIZIO, DATA_TERMINE, DATA_ACQUISIZIONE`. All three scripts now do this.
3. The verify for a UI-visible edit is the value in the column the UI reads, plus one look at
   the page — "the DB says X" is not "Lee sees X".

---

## An Added-Value Line Spans the PAID Days, Not the IO Flight — a Bonus Derived From an Untrimmed Window Airs Before the Order Is Allowed To

**Session:** Lee, H/L Toyota SFO 4Q26 (3137-3139) — "we aren't allowed to air until 10/1" (2026-09-30)

**Rule:** The H/L Added Value line took `flight_start`/`flight_end` from the IO header and booked
one spot per calendar day across it. October's IO opened Mon 9/28 with only a Sa-Su paid line
that week (first paid airing Sat 10/3); December's opened 11/30 with no paid line until 12/7. The
AV lines therefore placed 9/30, 10/1, 10/2 and 11/30-12/6 — days on which the traffic
instructions forbid airing and no paid spot could have run. Lee: "I don't want any added value
to place before the first paid spot can place, and none to place after the last paid spot can
place." Fixed with `added_value.paid_span(ranges)` — first/last date inside the entered paid
lines' windows whose weekday the line's pattern includes — fed by the ranges the automation
actually wrote (`_add_bdr_line(entered=...)`, the hl_automation loop). Trims applied live:
3137 AV 10/3-11/1 (30), 3138 11/3-12/6 (34), 3139 12/7-1/3 (28); header 3139 start 11/30 → 12/7.

**How to apply:**
1. A derived line (AV, bonus, billboard) takes its dates from the PAID lines as entered, never
   from the order header — the header is the buyer's calendar, the lines are the airtime.
2. "First day" is a weekday-aware walk: a Sa-Su line dated from Monday first airs Saturday; an
   M-F line ending Sunday last airs Friday. Test the rule on the real contracts' line sets, ALL
   of them — my first fixture listed two of 3137's four lines and got the wrong last day.
3. Shrinking a placed line by hand = unschedule BOTH tables for the days outside the new window
   (plus extras over max/day), then set DATA_INIZIO/DATA_FINE/N_PASSAGGI so placed == N, refresh
   the header dates from MIN/MAX of the lines, run `check_ghost_spots`. Script:
   `scripts/repair_hl_toyota_sfo_av_windows.py` (dry run / --apply, JSON backup in logs/).
4. When the operator says "move them to 10/1" but states a rule that lands on 10/3, implement
   the rule and show the resulting dates before writing — the rule is the durable instruction.

---

## A Substring Match on an Identifier Picks the NEIGHBOUR — an Estimate/PO/Code Lookup Is Whole-Token, and a Tool Never Auto-Picks a Contract It Is Not Sure Of

**Session:** Lee, Daviselen Toyota Oct traffic, estimate 1500 "says assigned, but did not" (2026-09-30)

**Rule:** The Daviselen traffic card found its contract with `LIKE '%1500%' ORDER BY DATA_INIZIO
DESC` and took `contracts[0]`. "IG Pechanga 31500" (starts 10/01) sorted ahead of "Daviselen
Toyota 1500" (starts 9/28), the card printed the Pechanga code in green, said "assigned", and
both runs wrote the Mandarin Toyota creative onto all 39 Pechanga Filipino spots for 10/01-10/25
(and 148842 into Pechanga's four line pools) while Toyota 3077 stayed unassigned. Estimates
1501-1503 worked only because no other code happened to contain those digits. One digit of
overlap between two unrelated advertisers was the whole failure.

**How to apply:**
1. An identifier lookup (estimate, PO, contract code, ISCI) matches as a WHOLE TOKEN:
   `(?<!\d)1500(?!\d)` (`estimate_matches`), never a bare substring. A substring LIKE is at most
   a prefilter for the token test.
2. A tool that WRITES against a contract names that contract only when the match is unique
   (`pick_contract`: one token match, or one token match under the expected agency). Anything
   else is "pick by hand" with the candidates listed — never `[0]` of an ordered list. The
   Lexus/HL/RPM cards already made the operator tick a checkbox; Daviselen had drifted into
   auto-pick because its early sheets had unique numbers.
3. "It said assigned but nothing changed on my contract" means it changed on SOMEONE ELSE'S:
   before re-running, query the target creative's placements by contract
   (`TPALINSE.ID_FILMATI = <creative> GROUP BY contract`) — the wrong contract shows up in one
   query, and the re-run doubles the damage otherwise.
4. Repair state comes from the damaged lines' own evidence: the line description names the
   creative (`[TM0701]`, Lee: "the description tells you what spot to run") and the untouched
   sibling spots outside the assigned window carry the exact column values (COD_PROGRA, TITLE,
   NEWTYPE, SUPPORTO, ASPECT, DURATION_P) to copy back. Script:
   `scripts/repair_pechanga_3133_traffic.py` (dry run / `--apply`, fresh-connection verify).
5. Fixture the real sheet the day the bug is found (`tests/fixtures/daviselen_traffic/`) — the
   parser had no test, so its contract choice had never been pinned.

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

## A Hand-Built Oracle Shows WHAT Was Done, Not WHICH Parts Are Policy — Ask Before Promoting a One-Off to a Default; and Two Lookups Over One Store Must Share One Key

**Session:** Lee, Crispin/MMI production EDI invoice 2608-020 (2026-09-24)

**Rule:** Lee's May BVK production upload (2605-011) was the only oracle for a production-only
EDI. I copied every detail of it into code as the rule: estimate `4807PRD`, R32 `EST 4807
PRODUCTION`, the 15th at 06:11. Three corrections followed in ten minutes: the PRD suffix was a
one-time choice ("this time I would not"), the R32 comment is where HE types a label by hand, and
the date/time defaults he actually wanted were the 20th at 12:00. The file faithfully recorded his
choices; it could not tell me which of them were conventions. Same day, second defect: the
template row list globbed `data/edi_templates/*.json` while validate/export opened
`<slug(name)>.json` — my file was named by hand, so the row matched on the page and then failed
with `call_letters: '' must be exactly 4 characters`. Four older templates had the same latent
mismatch and would have failed the next time anyone validated them.

**How to apply:**
1. When one hand-made artifact is the whole spec, split its fields into "structural" (record
   types, which field carries the gross) and "chosen values" (suffixes, comments, dates, times)
   and ASK about the chosen ones before hardcoding — one question, listed, beats three
   corrections. Anything an operator types per invoice (R32 here) is prefilled with NOTHING.
2. When a store is read by more than one path (glob vs slug file name), the paths must agree on
   the key or one must fall back to the other; write the test that iterates the listing and
   asserts the by-key lookup returns each item (`test_every_listed_template_is_found_by_name`).
   That test found the four older drifts the moment it existed.
3. A validator complaining about a field the template plainly has (`call_letters: ''` on a
   template that says CRTV) means the validator got a DIFFERENT object than the one on screen —
   look for the second lookup path before looking at the data.
4. **Recurrence next day (Agency XML Export, 2026-09-25):** the agency-ingested BAAQMD XML
   named the buyer "Allison Worldwide" while the proposal sheet's Agency cell said "Crispin
   LLC". I treated the hand-made file as authoritative for the buyer and built a per-ADVERTISER
   memory that would have carried "Allison" onto the next sheet reading "CRISPIN". Lee: the
   agency for BAAQMD had CHANGED; the sheet's Agency cell IS the buyer. A hand-made artifact
   records one moment; a field that names a PARTY (agency, customer, contact) must come from
   the live source document every time, and any "remembered" value is keyed by that party and
   supplies only its spelling/codes, never its identity. Put the value on the confirmation
   page (Lee: "a field the AE sees before export") so a stale default is visible, not silent.
5. **Recurrence (SacRT 2945 separation, 2026-10-09):** Lee set paid 25 / Hmong paid 15 /
   bonus 15 on one shortened flight and remarked "I kind of usually do that anyway." I saved
   it to memory as a standing rule; one minute later: "Let's not make that bonus rule
   concrete just yet. That's just mentally what I do if normal customer separation doesn't
   allow all spots to fit." A remark that a choice is HABITUAL is still a chosen value, not
   policy — record it as the fallback he reaches for under a named condition (spots do not
   fit), and ask before promoting it to a default the tooling applies unasked.
6. **Recurrence (Lexus spot names, 2026-11-06):** October's twelve rows all carried `-NY`/`-SF`,
   so I rendered "suffix always" into the first proposal, then "suffix when the same name
   exists under another tag" after Lee's first correction, and both were wrong. His rule took
   three messages to surface: a suffix only when ONE serial has a different ISCI per market
   ("277 has exactly the same title but a different ISCI for SEA and for SFO, keep 277 and add
   SE or SF"). October showed the suffixes, not the condition that produced them. When a
   naming convention is read off a batch, ask for the CONDITION ("when do you add this?")
   before the first proposal, and render the rule as a test with a counter-example
   (`test_one_serial_with_a_cut_per_market_gets_se_and_sf`), not as a default.
7. **Recurrence (BVK production invoice 2609-012, 2026-10-05):** `is_production` was keyed
   on the ONE sentence the May oracle carried ("charges are for production only"). The
   September BVK affidavit said only "Production Charges", so the page showed an airtime
   invoice with 0 spots and $0 gross. A detector built from a single hand-made oracle must
   key on the document's STRUCTURAL markers (the `PRODUCTION CHARGES EST <n>` Estimate field,
   the lone `PRD` row), not on boilerplate prose that the author may drop next time; and the
   estimate those markers carry beats the contract's CUSTOMERREF (the affidavit named
   contract 2738 / ref 4807 while billing estimate 4828). Fixture: `tests/fixtures/edi/2609-012_affidavit.pdf`.

---

## A "COMMITTED" Print on a Write That Never Persisted — pymssql Runs Autocommit OFF, So a SQL-Level COMMIT Commits Nothing; Verify Every Write From a FRESH Connection

**Session:** Lee, unplace Maija's Korean specials 9/23–9/24 (2026-09-23)

**Rule:** An ad-hoc script issued `BEGIN TRAN` … `COMMIT` as SQL statements on
`etere_direct_client.connect()`, printed `COMMITTED` for 18 market-days, and wrote a 204-line
restore file — and the database was unchanged. pymssql opens the connection with autocommit
OFF, so it already holds an implicit transaction; the explicit `BEGIN TRAN` nested inside it
(`@@TRANCOUNT` 2), the SQL `COMMIT` only decremented the count, and `conn.close()` rolled the
outer transaction back. Every existing tool (Finish, Daily Programming) commits with
`conn.commit()` for exactly this reason. Caught only because the post-write check ran on a NEW
connection and counted 90 live pieces where 0 were expected.

**How to apply:**
1. On `connect()` connections, transaction control is `conn.commit()` / `conn.rollback()`,
   never `cur.execute("COMMIT")`. A dry run is `conn.rollback()`.
2. A script's own success print is not evidence. After ANY production write, re-read the
   target from a fresh connection and compare against the expected end state (here: pieces by
   LIVELLO, trafficPalinse count, anchors, asset count). This is the fourth appearance of
   "read back the value you meant to write" (`REBOUND 4 rows`, deploy `Already up to date`,
   Finish/DAL SUPPORTO).
3. A restore file generated by a run that did not persist is a trap for the next reader —
   delete it and regenerate on the real run.
4. Unplace recipe that worked (mirrors Finish/DP conventions): 666 the PGM pieces + Finish's
   PI/PSA/ID fill (`is_fill`: ID, or PER/PSA with contract line NULL/-1) + the hour's NOOPs,
   DELETE their trafficPalinse rows, `_rebuild` (shiftup=0) from the first live row so Etere
   re-lays the NOOP holes, verify spots unmoved / 09:00 F anchor / no NEW overlaps (a :30 break
   already overrunning the anchor by 6 frames is the spot scheduler's, not yours). Script:
   session scratchpad `unplace_korean_specials.py`; restore `logs/korean-specials-unplace-restore-20260923.sql`.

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

## A Per-Line "Apply? [y/n]" Reads as "Continue or Back Out" — Say What "n" Does and Offer Abort

**Session:** Lee, WL 216153 Framebridge revision — "I said no thinking it would back me out" (2026-09-21)

**Rule:** The revision flow asked `Apply? [y/n]` for the line 9 CHANGE. Lee answered "n"
expecting the revision to stop; the code skipped that ONE line and went on to enter the
line 12 ADD, so the week of 9/21 was booked at 18 spots instead of 12 and the header read
$876 for an $846 order. The fix was the automation's own re-attribution run by hand
(`_apply_reattribution` → line 9 to 9/20 / 6 spots, its 9/21–9/23 placements re-pointed to
line 12, header refreshed; restore in `logs/wl-216153-line9-restore-20260922.sql`).

**How to apply:**
1. A yes/no prompt inside a multi-step write must state the consequence of BOTH answers
   in the prompt text, and any flow that has already decided to write something must offer
   a third answer that writes nothing (`_ask_apply` → `[y/n/abort]`, `RevisionAborted`
   rolls the whole revision back before the generic `except`).
2. A skipped CHANGE whose rebook ADD is still entered is a double-booking, not a no-op —
   when an operator skips a CHANGE, the rebook ADD that depends on it should be flagged.
3. Diagnosing the aftermath: line total N_PASSAGGI is the FLIGHT total, not per week
   (12 = 2 wks × 6). Check per-week placement counts before concluding a line ran hot.

---

## A Swallowed `nextset()` Error Turns a Deadlock Into a "Deterministic" Failure — and a Python Lock Over Open SQL Transactions Hangs the Run

**Session:** Lee, Korean News 9/18 "I've tried 3 times" — NYC/HOU/SEA/WDC failed every run, one market placed each time (2026-09-18)

**Rule:** Every run reported `Traffic_InsertEvent left no new live row for asset 149398 at ORA
863136` — the 9/14 watermark guard — in four markets while a fifth placed cleanly. The
single-market reproduction succeeded in every market; firing the SP in four markets at once
(rolled back) made three of them SQL Server 1205 deadlock victims and one the winner. That
1205 never reached `run_market`'s retry: `_insert_event` drained the SP's result sets with
`try: while cur.nextset(): pass / except Exception: pass`, and pymssql raises a server error
that occurs after the first result set from `nextset()`, not `execute()`. So the deadlock was
eaten, the guard fired, the failure was tagged non-retryable, and the solo second pass never
ran. The pattern was deterministic because the parallel fan-out re-collided the same way on
every run. First cure tried — a process-wide lock around the SP call — HUNG the four-market
test: the SP blocks on locks held by another market's OPEN transaction, whose thread is
waiting for the Python lock.

**How to apply:**
1. Never `except Exception: pass` around `nextset()`. Drain via `_drain_results`: a 1205 is
   re-raised so the retry path sees it; any other late error is carried into the guard's
   message. A guard that fires with no cause text is hiding the cause.
2. "One market succeeds, the rest fail identically, every run" is the contention signature,
   not a data defect — reproduce with N concurrent rolled-back transactions before reading
   the data. The sequential repro passing is itself the discriminator.
3. A lost insert under contention (`InsertLeftNoRow`) is retryable (`_is_retryable`), so
   the jittered retry and the one-market-at-a-time rerun cover the case where the SP
   swallows the deadlock internally and returns nothing.
4. Do not serialize an Etere SP with a Python lock while the callers hold transactions
   open — Python lock + SQL row locks form a cycle SQL Server cannot see. Retry, or run the
   markets sequentially; the harness `scratchpad/diag4-6` pattern (barrier, per-thread
   connection, ROLLBACK, NOLOCK final count) is the safe way to test either.

---

## "Etere Rewrote It" Was Our Own Second Write — Reproduce the Rewrite Before Naming the Actor, and Give a Value ONE Producer

**Session:** Lee, `check_bindings.py` 142 rows for 9/17, "figure out why this keeps happening" (2026-09-15)

**Rule:** Since 9/2 every note said "Etere rewrites SUPPORTO from COD_PROGRA when it refreshes a
renamed asset's rows" — an inference from the shape of the damage, never reproduced. The
rewriter was Daily Programming's own `_apply_filmati_sync` (2ef37da, the July yellow-triangle
fix): after `_bind_supporto` bound the NEW row to the file, the checksum sync ran over EVERY
row of the asset and wrote `supporto = f"0ETX      {prog_code}"` — the code — as an
"Explode-mimicking cosmetic". Etere's own `sch_UpdateSupportAndProperties` left both an
S3-only and a CIB-copy asset file-bound in a rolled-back test. The nightly aligner repairs the
rows once the file reaches a CIB, so only S3-only assets ever showed (the "S3-only" and
"random per market" signatures of 9/2 and 9/14 were the repair, not the damage). Three
guards were built around the wrong actor before anyone ran the suspect code in a transaction.

**How to apply:**
1. Before writing "X rewrites Y", reproduce it: call the suspect (SP or our function) on a
   real row inside `BEGIN TRAN … ROLLBACK` and read the column back. Here that took one
   query per suspect and settled it in a minute.
2. Grep OUR code for every writer of the column before blaming the vendor:
   `grep -n SUPPORTO` across services found the f-string in the same file as the fix.
3. A value the playout server depends on gets ONE producer function (`playout_binding.binding`)
   and every writer calls it; a structural test greps the writers for hand-built literals.
   "Cosmetic" is not a category for a column the AU opens a file by.
4. A timestamp that matches your own fix to the second is your fix: the DB clock is Pacific,
   `LASTUPDATE` triggers stamp every UPDATE, and I nearly reported my own `--fix` as Etere's
   08:12:50 sweep. Convert clocks first.
5. Discriminate with a CONTROL: the five unwalked markets held 1,265 renamed rows all correct,
   the five placed today broke exactly their S3-only shows — that ruled out "market-scoped
   operator action" and pointed at "asset-scoped, after placement, undone by the aligner".

---

## A Row You Just Created Is Identified by "Did Not Exist Before" — Never by the Values You Asked For

**Session:** Ashe, Fill & Finish DAL 9/12 25:30 "content still sits behind the Station ID" (2026-09-14)

**Rule:** `_insert_event` (every Daily Programming and Finish insert) found the row
`Traffic_InsertEvent` had just created by `(market, date, asset, ORA, PART=0)` — no
LIVELLO filter, no ordering. Refill had just soft-deleted a hand-placed 60 s PI (LIVELLO=666,
ORA kept) and the planner re-drew the same file at the same ORA (the fill ahead of it had the
same length as before), so the lookup could return the DEAD twin: Finish seated the ghost,
the real new row stayed where Etere's XORDER put it — behind the ID — and the post-write
verify rolled the hour back. SQL Server returns the twin in undefined order, which is why it
"only happened in DAL, once". Ashe's cure (delete the PIs by hand first) changed the chain so
the ORAs no longer coincided. Reproduced against the real SP in a rolled-back transaction:
two rows at one (asset, ORA), one dead.

**How to apply:**
1. Identify a freshly inserted row by an id watermark (`MAX(ID) before` → `ID > before AND
   LIVELLO=0`), never by the attributes you passed in — those are exactly what a stale or
   deleted twin shares. Raise when nothing new is found; a silent wrong id is the worst case.
2. When a write path soft-deletes and re-inserts in one pass, assume the same identity CAN
   recur at the same position; the 7/10 lesson ("Traffic_InsertEvent inherits stale xorders
   from 666 rows") was the same family seen from the XORDER side.
3. Reconstruct an operator's failed hour from the soft-deleted rows (LIVELLO=666 keep ORA,
   asset, LASTUPDATE) and work backwards from the error's numbers: the ID's reported position
   and the tail end pinned the break contents to the frame before any code was read.
4. The verify that fired is the success story — keep it exact; fix the write.

---

## A Guard Whose Source Query Cannot See the Rows It Was Built For Reports "Clean" — Validate the Rule Against What AIRED, Not Against the Cases You Have

**Session:** Lee ran `check_bindings.py --days 2 --fix` after the PTNews scan (2026-09-14)

**Rule:** Both playout-binding guards (the rename tool's rebind and `check_bindings.py`) took
the FILE_ID from "the newest NON-S3 copy". A CIB copy only exists after the aligner restores
the file the night before air, so every row more than a day out had NO candidate and dropped
out of the CROSS APPLY — the guard printed 4 rows while 264 were wrong (Teresa Teng 12/13,
Beauty Tycoon 23, all ten markets). Same query, second defect: a stale size-0 CIB record
`PI-LF-0011: Ellipse Deluxe` sorted first and `--fix` WROTE a colon binding that can never
load. The 9/2 fix had been verified only on the 98 rows it was written for — all restored,
all due within a day — so the blind spot never showed.

**How to apply:**
1. A "did X go wrong" query must be able to return every row X can affect. Ask what makes a
   row DISAPPEAR from the result (an inner join / CROSS APPLY with no match) and whether that
   condition correlates with the failure (here: "not restored yet" == "more than a day out").
2. Validate a rule against the AIRED oracle, not the incident sample: prefix + rule(FILE_ID)
   vs SUPPORTO over last week's Q/D rows — 36,285 rows, 0 differences settled S3-first, sized,
   colon-free in one query. A rule that fits only the rows you were handed is a guess.
3. One rule, one module (`services/playout_binding.py`), every consumer imports it — the two
   guards had drifted into the same bug independently. A test asserts no consumer keeps the
   old predicate.
4. Etere rewrites SUPPORTO from COD_PROGRA whenever it refreshes a renamed asset's rows
   (Explode signature on exactly the renamed shows, hours after our correct placement), so
   rebinding at rename time is necessary but not sufficient: the nightly Broadcast Health
   scan now reports mismatches (amber dot) so the rewrite is caught before air.
5. A `--fix` that writes must read back its own value against the aired oracle for that asset
   before it counts as done; `REBOUND 4 row(s)` was a success message on a wrong write.
6. **Same day, the other direction (Lee, 01:40 nightly scan): the new guard flagged 49 rows as
   "would air black" because their prefix was `1ETX      ` (CIB1's LEGACY_BASESUPP, written by the
   traffic-assign builder, which had no ORDER BY) instead of `0ETX      `.** Nineteen `1ETX` rows
   had aired Q on all ten markets since June: the CIB resolves the FILE part, not the device prefix.
   Validate a rule's EVERY term against the aired oracle — I had checked the FILE_ID term over
   36k rows and inherited the prefix term from a constant. Prefix-agnostic rule: 440,929 aired
   rows, 0 mismatches. A guard that cries wolf on its first night teaches the team to ignore it.

---

## A Playlist Row Already Says Which Block It Belongs To — Read the Booking, Never Infer Membership From the Clock or an Anchor

**Session:** Maija's Fill & Finish test report (2026-09-10): spots after the ID, DAL blocks
"disappearing", To the Point / Vietnamese Past & Present "programming not placed", Korean Drama over

**Rule:** `window_from_day` decided which rows a Finish window owned from ORA and the F
anchors — a paid row past `hi` with no anchor was "the next hour's", a PI past `hi` was
"our fill". Both were guesses, and both were wrong on the same day: DAL 17:30 DART :15
booked in the 17:30 block sat at 18:00:14 (nothing placed at 18:00) and was cut, so Finish
seated the ID ahead of it; the PIs hand-booked into DAL's EMPTY 21:30 block sat behind the
20:00 show's last piece, were read as this window's fill, and auto-refill stripped them
(the block vanished from EE). Every row Etere books carries `trafficPalinse.offset` — the
nominal frame-of-day of the break it was booked into, the block column EE shows. That IS
the membership; the walk only needs to decide the UNBOOKED rows (Finish's own fill, NOOPs).
Second guess in the same file: "> 5 min open ⇒ programming not placed". To the Point runs
46:00 in a 60:00 slot; "placed" means every catalog piece letter is on the playlist
(`missing_pieces`), not a remainder size — MC hand-filled 11 PIs into each of five markets.

**How to apply:**
1. When a row could belong to either of two neighbours, look for the column Etere already
   wrote about it (booking offset, block id, contract line) before writing a positional
   heuristic. If the UI shows it (EE's block column), the DB has it.
2. A rule that keys on "past `hi`" or "after the anchor" must state which rows it is FOR;
   here it is only for rows with no booking. Grep the old rule's tests: every fixture was
   unbooked, so the tests could not see the defect.
3. A precondition ("all programming placed") is a property of the data (catalog vs
   playlist), not a threshold on a derived number. Keep the threshold only as a labelled
   backstop (`UNPLACED_SECONDS` 20 min) and name the reason in the state text.
4. Seat every planned row in plan order (`_seat` is a no-op when already there) and verify
   the invariant "nothing this block owns sits behind its ID" after the write — the
   screenshot symptom becomes a rollback, never a broadcast.
5. Overrun + a language filler piece = swap the filler for the longest same-pool filler that
   fits (`filler_swaps`), planned on Explode's length (POS_FIN−POS_INI+1) and written with
   Daily Programming's replace recipe inside the same transaction.

---

## Etere's Unscheduler Removes the CONTRACT Side Only — Every By-Hand Unschedule Must Be Followed by the Ghost Check (second appearance of the 7/14 lesson)

**Session:** Maija, 4imprint spots "not attached to an order" in Exec Editor (2026-09-09)

**Rule:** For the 9/3 WL 215721 hiatus I asked Lee to clear the 9/7+ spots with Etere's
unscheduler and then edited the order. The utility deleted the trafficPalinse rows and left
all 783 TPALINSE rows in the playlist; the scheduler then placed the new lines 12-15 beside
them, so every 4imprint :30 slot aired TWICE from 9/7 (51 ghosts aired free before Maija saw
one). My readback compared ordered vs placed on the CONTRACT side and was blind to playlist-only
rows. The 7/14 lesson said "manual EE/SE ops cause ghosts too" and gave the watchdog the WL
automation runs — the by-hand path had no watchdog, so the lesson was not applied to it.

**How to apply:**
1. After ANY unschedule that is not the automation's own (`_unschedule_spots`) — Etere's
   unscheduler, SE deletes, a hiatus edit — run `scripts/check_ghost_spots.py` before the
   scheduler refills, and again after. Zero future ghosts is the only acceptable output.
2. A revision readback must count the PLAYLIST too: TPALINSE COM rows for the advertiser's
   creatives in the window vs trafficPalinse rows — they must match.
3. Cleanup = backup INSERTs to `logs/`, DELETE the Idle rows from the cut-over date on
   (Lee 9/9: keep 9/9 and earlier, he had hand-set half the shows), verify linked count
   unchanged and zero ghosts left, one transaction. `logs/4imprint-ghosts-restore-20260909.sql`.
4. The ghost check belongs in the nightly Broadcast Health scan next to the media check, so a
   ghost shows as amber on the dot instead of on master control's screen.

---

## A Threshold Calibrated on "the Lowest Legit Value Seen" Was Calibrated on the Defect — Compare a Piece to Its SIBLINGS, Not to a Constant

**Session:** Maija, V-TOPNEWS090826 froze in NYC/WDC/CMP/HOU/MMT 9/8; "did the dot turn yellow and we missed it?" (2026-09-09)

**Rule:** The nightly media-size check shipped 9/8 with `truncated < 12,000 B/frame`, chosen
to sit under "the lowest legit value seen, 22,396". That 22,396 B/frame asset WAS
`TOPNEWS090826A` — 241.7 MB where a full 6:00 export is 415.8 MB (58%, cut at about 3:29) —
sitting in the calibration sample the night before it froze five markets. The 03:00 scan
covered it (333 assets, STATUS I, S3 copy present) and reported 0 findings; the header dot
never went amber, and the Jumpbox's cached scan result proves it. TheOne was caught only
because it was 2% of size; a partial truncation looks "legit" to any absolute constant.
Etere offers no other signal: `FS_FILMATI.DUR`, `FILMATI.DUR_FISICA`, `POS_FIN` all mirror
the declared DURATA, `BITRATE`/`CLIP_SIZE` are 0. Second finding: the dot keeps no history
(5 s in-memory cache; the Stirlitz box has `navigationEnabledOptions=["monitor"]`, no alarm
history), so "did it turn red/yellow and we missed it" is unanswerable after the fact.

**How to apply:**
1. When calibrating a threshold from live data, look at every sample near the cutoff and
   ask what it IS before calling it legit — the tail of the distribution is where the
   defects live. A house export at fixed bitrate cannot legitimately be 58% of its siblings.
2. Judge a piece RELATIVE to its siblings: same show batch (code minus piece letter) or the
   same show's prior weeks. `B/frame < 75% × sibling median` over 8/10–9/8 flags exactly
   THEONE090726B, TOPNEWS090826A, and one debatable PH-EVENINGEXP090126D (68%); 99% of
   pieces sit at ratio 1.00. Keep the absolute floor as a backstop for single-piece assets.
3. A health indicator that can be missed needs a transition log (offair/media on→off with
   timestamps) and a "recent events" view; without it every "did we miss it" is a guess.
4. Verify a guard on the NEXT real incident, not the one it was built from: the oracle for
   9/8 was `today=2026-09-08` against the pre-air rows — run it whenever MC reports a freeze.

---

## A Row Moved by XORDER Alone Keeps Its ORA — Etere's Rebuild Fills the Hole With a NOOP, Never Pulls Up; and a Reserve That Stands In for Items You Then Place Is Not Idempotent

**Session:** Maija's Fill & Finish feedback (2026-09-07) — "programming lines don't gray out after Finished" (7 shows), "adds an ID instead of moving the FCC one", "no XORDER room"

**Rule:** Every Finish plan that contained a MOVE rolled back with "rebuild left a live NOOP".
`_seat` re-pointed the moved PI's XORDER into the interior break but left its ORA at the old
final-break time; `sch_rebuildStartTimeSchedule @shiftup=1` then wrote a 29-minute NOOP ahead
of it and a 60 s NOOP where it used to sit — the SP honours a row's ORA and fills gaps, it does
not pull rows up. Verified on four of Maija's seven shows with a rolled-back dry run; the
error was invisible to her because the page just failed to gray out. Second defect in the same
shows: the "final break ≤ 2:30" rule added a 40 s reserve for PSA + ID and counted the PSA it
had itself placed, so a finished hour re-read as "final break 15 s too long → move a PI" (LAX
MBuhay). Third: on the OTA markets the daily FCC ID is the hour's ID in the pre-midnight hour
(Lee: "FCC ID requirements take precedence over that final hour regular station ID") — Finish
deleted it (DAL 07:00) or added a generic one behind it (SFO 23:30, sweep ran after Finish).

**How to apply:**
1. Any row you re-order gets its planned ORA/ORA_P written BEFORE the rebuild (what Break
   Optimization does); chain the plan in whole FRAMES — a float chain rounded per row lands a
   piece one frame late and the SP fills even a 1-frame hole with a NOOP (SFO 9/3 dry run).
2. A rule that budgets for items it will place later must measure the CORE it applies to
   (PI + paid), not the items that later satisfy the budget — `final_eff()` excludes PSA/ID.
   Idempotency test = re-run `plan_window` on the post-write rows inside the transaction
   and require `finished`.
3. Seat in PLANNED order (a moved row may follow a PSA inserted in the same pass). When two
   XORDER neighbours are 1 apart, shift every later row of the day by +1000 instead of raising.
4. "Doesn't gray out" from an operator = "the write failed or the re-read disagrees": dry-run
   the exact page window (`apply_window(..., apply=False)`), never the CLI hour.

---

## `tasks/todo.md` Is a SHARED File — Append a Section, Never `cat >` It; Stage-Only Work Can Be Swept Into a Sibling Session's Commit

**Session:** Admerasia SMG client (2026-09-04)

**Rule:** I wrote my plan with `cat > tasks/todo.md`, erasing 185 lines of another live
session's monitor-wall/EDL/Finish plan. Minutes later that session committed with a sweep
(`git commit -a` style), so my nine staged files — and the clobbered todo — landed under ITS
message ("tasks: monitor wall + finish follow-ups ticked") and were pushed before my own
`git commit` ran ("nothing added to commit"). Two sessions share one working tree.

**How to apply:**
1. Plans go into `tasks/todo.md` as a NEW `## <task> (date)` section (`>>` / edit), never a
   whole-file write. Read the file first; if it holds another active section, keep it.
2. Stage and commit in ONE command, immediately — never leave work staged across a tool call
   when another session may be committing in the same checkout.
3. If a sibling commit swallowed your change, do not amend a pushed commit: add a follow-up
   commit whose message names the hash that actually carries the code (`5edb21b` → `d5fc0fb`).

---

## A Traffic File's Flight Dates Belong on the ROW — Deduping on ISCI Alone Drops Every Later Flight (Direct Donor, second appearance of the HL lesson)

**Session:** TRAFFIC-AATV-SHC-SEPT 3Q26.xls — Lee: "It only saw the first line and stopped" (2026-09-07)

**Rule:** The Direct Donor parser read VALID FLIGHT DATES from the first data row only and
deduped rows on ISCI. Shriners September has TWO flights: 8/31–9/06 = SHCMS at 100%, then
9/07–9/27 = SHCMS/SHCJM/SHCPG at 33/33/34. The repeated SHCMS row was skipped as a duplicate,
the three ISCIs were assigned as one rotation across 8/31–9/06, and weeks 2–4 got nothing.
The HL multi-flight lesson (2026-06-26) said "track dates per spot, never at the instruction
level" — it was applied to HL and RPM, not to the sibling that had the same shape.

**How to apply:**
1. Any traffic parser row that carries its own date range puts it on the SPOT; the
   instruction-level range is the min/max union, for contract search only. Dedupe on
   `(ISCI, from, to)` — the same creative legitimately repeats once per flight at a
   different weight.
2. Expose `periods` (grouped by window, file order) and make the page's Assign loop walk
   them with each period's `date_from/date_to`, the way the Lexus card already did.
   `tatariPeriods(r)` wraps single-window formats (Tatari/MA/IMD) so they are unchanged.
3. When a lesson names a data shape ("a file carries several flights"), grep every
   parser in the family for the same shape the day the lesson is written — a lesson
   applied to one parser is not applied (same family as the `_bind_supporto` rule).
4. Regression oracle: the single-flight May FAM file parses byte-identical old vs new;
   the September file is committed as `tests/fixtures/directdonor/`.

---

## A Spot Ahead of the F Anchor Is This Hour's — and an Over-Full Hour Strips ALL Its Fill, Then Refills (Lee)

**Session:** Finish NYC 9/4 08:00 "packed end changed after break optimization" (2026-09-04)

**Rule:** NEWSTODAY ran 50:47 and Daily Programming had placed four long breaks, so the hour
was 33 s over before Finish touched it. Two defects compounded: (1) `window_from_day`'s
"a paid spot at/past `hi` belongs to the next hour" heuristic — written for the case where
the next show is NOT placed — fired even though a 09:00 F anchor existed, so a Redfin :15
sitting at 09:00:12 behind a 4imprint :30 (both intended for the 08:59 break, XORDER ahead
of the anchor) vanished from the window; Finish seated the ID ahead of it and Break
Optimization then correctly moved the ID last, changing the packed end. (2) Lee's actual
rule for an over-full hour: "remove all PI and PSA spots to allow for programs and
commercials to be aired, then fill back in" — not the fewest-edits FIX phase, and not a
"programming problem" refusal. `plan_window` now auto-refills when the packed remainder
with existing fill kept is < 5 s, and judges `overrun` on program + paid only.

Lee's follow-up the same afternoon: when program + paid ALONE still spill, do not refuse — strip
every PI/PSA/ID anyway (`strip_only`, page button "Strip fill"), write it, and report the
remaining overage; which paid spot moves is the programming call. A refusal that leaves the
fill in place only makes the spill worse.

**How to apply:**
1. When an F anchor exists at `hi`, playlist order (XORDER) is the truth: everything ahead
   of the anchor airs before the next show and is this window's, spilled paid spots
   included. The past-`hi` heuristics are ONLY for the no-anchor case. A guard written for
   one precondition must check that precondition before firing.
2. Overage ⇒ Refill, automatically; `overrun` = program + paid alone exceed the slot. The
   note names it: "overage -0:32.73: 8 existing PI/PSA/ID rows removed …".
3. `packed_remainder(evs, hi)` is the ONE remainder formula (planner, state, note); `mmss`
   handles negatives (it printed -17.7 s as "-1:42.28", which sent me chasing a phantom
   minute).
4. A post-write verify that fires after a second subsystem ran (BO after Finish) usually
   means the two disagree about membership, not that BO is wrong — diff the window each
   one saw. `scripts/finish_apply.py --market --date --hour` (no `--apply`) reproduces any
   Finish failure with a rollback.

---

## An EDL "Omit" Is a Range Mark, Not Two Splits — and Etere Nets the Cut From DURATION Inclusively

**Session:** NEWSTODAY GAP markers, MBC.csv → asset 148268 (2026-09-04)

**Rule:** The EDIUS importer had only ever written pure splits (MARKIN=MARKOUT). Master control
sometimes drops an internal section of a show and exports it as two ADJACENT point markers
commented `GAP`. Fed to the splits-only importer, those two markers became two more splits: the
cut-out section would have aired as its own part and DURATION would have overstated the show
by the cut. Etere's own shape for the cut (oracle NEWSTODAY040926, 135045, plus ~4,100
hand-entered siblings) is ONE FINTERRUZIONI row with MARKIN<MARKOUT, BULK_VIDEO=1,
INSERTION_POINT=0, FLAG=''. Explode keeps MARKIN and resumes at MARKOUT+1, but the header
DURATION/DURATA is `EOM+1 − Σ(MARKOUT−MARKIN+1)` — Etere counts the omit inclusively, so it
is `EOM − Σ(MARKOUT−MARKIN)` (89940 on the oracle). Mimic the stored value, not the arithmetic
you would derive from the explode plan; the two differ by one frame per gap.

**How to apply:**
1. `parse_edius_csv` returns `(splits, eom, omits)`; GAP markers must pair adjacently (a plain
   split between them, a lone GAP, or a GAP as the last marker all raise). The Comment column
   is the machine-readable signal — never infer a gap from marker spacing.
2. `expected_parts(splits, eom, omits)` is what the explode self-check compares against; a
   splits-only expectation would have "validated" the wrong 6-part write.
3. Verify a marks writer by DRY-RUNNING it on a hand-marked oracle (write in a txn, snapshot,
   rollback) and requiring the VERSION-0 header and the explode plan to match byte-for-byte.
   Only the 50/60 fps VERSION rows may differ, by rounding.
4. The one-click importer is the right place for the live write; when the classifier blocks
   a direct production write from the CLI, hand the click to Lee rather than routing around it.

---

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

## A Row Binds to a FILE NAME, Not a Code — Every Placement Path Must Rebind From FILE_ID (NYC aired black)

**Session:** NYC 9/2/2026 06:00 Phoenix Evening Express black for 18 minutes; DAL rebound with
minutes to spare; 98 future rows across all markets carried the same bad binding

**Rule:** `TPALINSE.SUPPORTO` must equal `prefix + FS_FILMATI.FILE_ID` — that is what the CIB
opens. Etere's `sch_UpdateSupportAndProperties` builds it from `COD_PROGRA`. The two are
identical until our **rename-programming** tool gives an asset its schedule code
(`CD-TeresaTeng03-0119A` → `CD-TERESATENG03-090226A`, `PH-EVENINGEXP090226A` → `…090126A`);
from then on every Daily Programming placement of that asset points at a file that does not
exist. The nightly aligner rewrites some rows before air (CMP/HOU/MMT/SFO/SEA/LAX played) and
not others (NYC/WDC/CVC/DAL), so the failure looks random and market-specific. It is neither.
The 7/22 PI lesson and the 8/28 Finish lesson had already said "bind from FILE_ID" — Finish
got the guard, Daily Programming (10 SP call sites) did not. **A lesson applied to one
placement path is not applied.** `_bind_supporto()` now follows every SP call in
`daily_programming_run.py`; the rename tool rebinds the asset's unaired rows;
`scripts/check_bindings.py [--fix]` reports/rebinds mismatches for the days ahead.

**How to apply:**
1. Any code that inserts or re-points a TPALINSE row calls `_bind_supporto(cur, id, filmati)`
   right after `sch_UpdateSupportAndProperties`. Grep for the SP name when adding a path.
2. Diagnosing "black on air / red X" on one market while the same file plays elsewhere:
   compare `RTRIM(SUPPORTO)` with `'0ETX      ' + FILE_ID` for the row BEFORE looking at
   files, checksums or servers. The as-run log (`au64…asrun.log`, status X) prints the
   binding the AU actually tried.
3. Run `scripts/check_bindings.py` after any rename-programming batch and before a Daily
   Programming day is published; zero rows is the only acceptable output.
4. Where the AU logs live on a CIB: `C:\Users\usrcib<N>\AppData\Local\Etere\Log\user.<channel>\`
   (channel 001 = NYC and 008 = WDC both on CIB1). `Program Files (x86)\Etere\Logs` is dead.

---

## The Yellow Triangle Is NOT (Only) the Checksum — Diff the Flagged Row Against the SAME Asset in a Clean Market

**Session:** Finish on CVC 9/2 left triangles everywhere — Lee: "I don't think your findings are entirely correct" (2026-09-01)

**Rule:** For two months every triangle note said "stored SCHEDULE_CHECKSUM != live". Finish
refreshed checksums, the DB said 70 of 71 rows in the window matched, and I told Lee twice
that EE just needed a reload. He reloaded: triangles on half the day, only in CVC. The
checksum test was a *sufficient* cause I had once confirmed with Profiler and then treated as
the *only* cause. The actual discriminator took one query: the same asset's TPALINSE row in a
market MC had exploded. CVC rows carried `TIMECODE_O = POS_FIN + 1` (the scheduler writes the
nominal length; a short asset overruns by 2-3 frames); exploded rows carry
`TIMECODE_I/O = POS_INI/POS_FIN, DURATION = POS_FIN-POS_INI+1`. EE flags an event whose
in/out lies OUTSIDE its asset — 100% of the flagged commercials in four screenshots, 0% of
the clean ones, and program PARTs (sub-ranges inside one file) correctly unflagged. Stale
checksum is the *other* trigger (programs in the never-exploded hours). Explode fixes both;
`_refresh_checksums` fixed one. Out-of-bounds rows do air (27 A / 121 Q, 0 E since 8/20).

**How to apply:**
1. When a validator I wrote says "clean" and the user's screen says "flagged", the user's
   screen is the ground truth and my model is incomplete — stop defending it after ONE
   reload check. Do not say "EE needs a reload" twice.
2. **The oracle for a per-row flag is the same asset's row in a market where the flag is
   absent**, diffed column by column (`CVC vs others`: TIMECODE_O, VISIONATO, CRAWL_DESC
   popped out in one query). Diffing flagged-vs-clean *assets* within the broken market
   found nothing for an hour — the property was per ROW, not per asset.
3. Take a *truth set* from the screenshots (which rows are flagged, which are not) and
   require a candidate rule to score 100/0 on it before building on it. The checksum rule
   scored 0/… on the 06-09 rows and I built on it anyway.
4. A mass condition that is "only in market X" (196 rows CVC vs 5 elsewhere) is almost never
   a per-asset property (assets are shared) — look for what a per-market OPERATOR action
   (MC's Explode) would have written.
5. **A verify tolerance must be derived from what the write legitimately changes.** My
   first `_id_only` guard rejected any hour-end shift > 0.2s — but conforming 20 spots by
   1-3 frames each legitimately moves the end ~1s, so every real hour "failed" with
   "explode moved the hour's end" and nothing was written (Lee, CVC 10:00/14:00). Assert
   the INVARIANT (ID still airs ≥ 5s, no content spills), not a magic delta.
6. **"Fix it or finish it" has a limit — offer Refill.** Lee's manual cure (delete the
   PIs/PSA/ID, click Finish) is now `refill=True`: strip every `is_fill` row, plan from
   scratch; the page offers "Refill" on a filled show that still carries triangles.
7. **A window whose next show is not placed has no F anchor at `hi`** — the F→F walk
   swallowed the next hour's scheduler spots ("runs 25:55 past its slot", CVC 17:00).
   Assume the next show starts at the grid's `hi` (Lee): stop the walk at the first PAID
   row past `hi`, treat `hi` as fixed when no PGM sits there.
8. `finish_service._explode_window` now mimics Explode for the whole window (timecodes +
   DURATION + checksum, PART=0, LIVE_ID NULL, before `plan_window` since the planner reads
   DURATION; `_id_only` path re-times and asserts the hour end held). "Finish a show" means
   zero triangles in it, not zero triangles on the rows Finish inserted.

---

## A Width/Limit Copied From a Prior Fix Is Still a Guess — Read the Schema and Diff an Aired Sibling

**Session:** Maija's first Fill & Finish team test (2026-09-01) — most blocks errored

**Rule:** Two independent Finish failures, one shared shape: a constant carried forward
without checking what it constrains. (1) `_supporto()` truncated the playout binding
`[:30]` — inherited from the 7/22 PI-binding fix — but `TPALINSE.SUPPORTO` is
**varchar(42)**, and DAL's station ID binding is 31 chars: every DAL Finish wrote a
clipped binding and rolled back on its own verify. One `INFORMATION_SCHEMA` query plus
one look at an aired sibling row (which carried all 31 chars, STATUS='A') settled it.
(2) The break→COMS-segment search used ±120s around the actual break position — but the
grid's COMS segments sit at NOMINAL offsets (:14/:25:30/:29) while breaks land wherever
the pieces end (19:07:23), so most CTV blocks found nothing. The window the constant
implied ("breaks are near their nominal segments") was never true of DP-placed content.

**How to apply:**
1. Before truncating/bounding to a literal, verify it against the live schema
   (`CHARACTER_MAXIMUM_LENGTH`) — and when a "convention" constant exists in a sibling
   helper, suspect it was sized for that helper's data, not yours.
2. **An aired row is the oracle for any playout-facing value.** Diff what you write
   against what Etere/hand placement wrote for the same asset and did air. (Third
   appearance of this rule: sch_UpdateSupportAndProperties, PI fillers, now width.)
3. A transaction verify that fires on your own write is a SUCCESS — the DAL rollbacks
   meant zero corrupted rows reached playout. Fix the write, keep the verify, and make
   it exact (readback == written value; a `LIKE '%x%'` containment test cannot see a
   truncation of x).
4. When a proximity search fails "sometimes, per market": check whether you're
   searching near where the item nominally SHOULD be (grid offset) instead of where
   the schedule actually put it. If the association is bookkeeping (playout order is
   ORA/XORDER), nearest-in-window beats nearest-to-nominal.

---

## "I Don't Have Access" and "It Works Like X" Are Claims — Probe Before Stating Them

**Session:** SpotOps address book + CIB transfer path (2026-08-27)

**Rule:** Three times today I stated something about the environment that a one-minute
read-only probe would have settled: (1) "no access to portal.sales" — it resolved over
Tailscale and served JSON with no login; (2) the ETXServer log glob (`Etere.ETXServer*`)
— the files are PREFIXED `au64.etereau64.NNN.<host>.`, so the first fleet scan returned
FILES=0 on every box; (3) "the Datamover pushes over SMB" — inferred from file arrivals
until Lee challenged it, then confirmed live (258 open files on `\\CIB01\etxdb`).
Each was cheap to verify and each cost a round-trip with Lee when stated unverified.

**How to apply:**
1. Before saying a resource is unreachable or a capability is missing, try it:
   `getent hosts`, a `urllib` GET, an `ssm send-command` with `hostname`. Report what
   the probe returned, not what the config suggests.
2. Before scanning a fleet with a filename pattern, list the directory on ONE box first
   and build the glob from real names.
3. Label inferences as inferences ("I believe X because Y") until a probe upgrades
   them; when the user pushes back, the correct move is the probe, not the argument.
4. Corollary that worked well: when a user's mental model and mine differ, both are
   usually partly right — the Restore.log histogram showed "files move all day" AND
   "half of them move at 06:00". Measure the split instead of picking a side.

---

## "When We Do It" Is a Statement of FUTURE Intent — Not a Go-Ahead for Production Writes

**Session:** Shop LC Saturday fix, 2026-08-12 — Lee: "I didn't really intend to do all of this right now"

**Rule:** Lee asked to be *reminded* of the NYC Shop LC issue ("maybe we together can
fix it") and later noted "it's a safe and easy swap **when we do it**." I took the
safety remark as authorization and executed verified production writes across 7
markets. The writes were correct, guarded, and undoable — and still premature: the
phrasing framed a future working session, not a green light. "Safe to do" and "do it
now" are different statements.

**How to apply:**
1. Before any production write, the go-ahead must be **explicit and present-tense**
   ("go ahead", "do it", "fix it now"). Phrases like "when we do it", "we could",
   "maybe we can fix it together" scope a FUTURE task — respond with diagnosis + a
   written plan, then stop.
2. "We together" is itself a signal: the user wants to be in the loop per step, not
   handed a completed change.
3. Diagnosis/read-only research is always fine — the line is the first UPDATE.
4. If the line is crossed and the user pulls back: stop immediately, state exactly
   what was written, point at the undo, and let them choose keep vs revert. Never
   argue the change was correct as a reason it should stand.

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

## A Wrapped Table Row Puts Its Metadata ABOVE the Key — and "Last Match in Block" Steals the Neighbour's Language

**Session:** Maija's HL traffic parse, Toyota August ACM #13935 R1 (2026-08-10)

**Rule:** HL prints traffic rows ISCI-first (`TYRN41271H <title> :30 ACM TV (Cantonese)
:30 100% 8/4/26 8/11/26`), but when the title fills the line the row **wraps**: the dates
print on the line **ABOVE** the ISCI, and the ISCI line keeps only `(Dialect)` — or the
ISCI sits **alone** with the dialect on the line below. Maija saw "Hindi doesn't show the
date, Cantonese 8/12–8/31 missing." Both were one layout, and it hid a third, worse bug.

**The three defects, all from the same cause:**
1. `_ISCI_RE` required `\s+(.*)` after the code, so a **bare ISCI line never started a
   block** — `TYRN43031H` (Mandarin) was swallowed as body text of the ISCI above it and
   **vanished from the parse**.
2. Because that block never closed, it absorbed the next row's `(Mandarin)`, and dialect
   was "the **last** `(Word)` in the block" → `TYRN43021H`, the **Cantonese** cut, was
   tagged **Mandarin**. 34 Mandarin spots would have aired the wrong-language commercial.
   **Nothing on screen looked wrong** — the dialect column just read Mandarin. Same family
   as the Admerasia colour→ISCI collapse: the language must stay tied to its own creative.
3. The last row's block ran past the table into `Link to spots:` (the end marker only knew
   `Link to new spots`), so `TYRN43051H` got **no dates** — and the route falls back to the
   instruction-level window when a spot has none, so the 8/12 Hindi creative would have
   been assigned across the entire 8/4–8/31 flight, colliding with the 8/4 creative.

**How to apply:**
1. A key that can appear **alone on its line** must still anchor a record: `\s*(.*)`, never
   `\s+(.*)`. One missing character deleted a whole creative.
2. When a row can wrap, resolve each field by **adjacency, in priority order** — own line,
   then the line ABOVE, then the lines below — and mark each metadata line **claimed by
   exactly one key**. Claiming is what makes it correct rather than lucky: every ISCI
   resolves from the line above it, leaving the line below free for the next one. Without
   it, this PDF only "worked" because all four dialects shared one window; a per-dialect
   flight would have silently given every spot its neighbour's dates.
3. **Search a record's attributes FORWARD from its key, never backward, and never past the
   next key.** "Last match in the block" is only safe if block boundaries are perfect —
   and they were not.
4. **Validate a parsed enum against a known vocabulary.** A parenthesised word only counts
   as the dialect if it IS a dialect, so a title like `(Non Offer)` can never become a
   language. Detect by content, not by position.
5. **Sweep every traffic PDF on hand old-vs-new and require the diff to be exactly the
   file you meant to fix** — 10 files swept, only #13935 changed, the June #13933
   ISCI-first instruction byte-identical.
6. **Diagnostic signature:** one row missing its date while its siblings have theirs, plus
   a dialect that appears twice across flights while another is absent. A missing date is
   the *cheap* symptom; the duplicated dialect is the one that misairs copy — when a
   dialect count looks wrong, check the ISCI against the PDF before assigning.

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

## When a Vendor Tool Refuses, Diff It Against a WORKING Peer Before Believing the Message

**Session:** Etere refused the WDC/MMT program-grid copy, ">24 hours" (2026-08-07)

**Rule:** Etere's Weekly Schedule refused to copy WDC and MMT with *"there are some days
with a duration greater than 24 hours"* listing 12/28/2026–1/3/2027. **The claim was
false.** Every one of those days measured exactly 24:00:00 three independent ways (raw
`traffic_block` durations + offsets, Etere's own `trf_getDayStructureList()`, and the
`Traffic_DayStructure` view), and WDC's week was **block-for-block identical** to CVC's,
which copied happily. The validation lives in the desktop binary; nothing in the
database distinguished a station that worked from one that didn't.

**How to apply:**
1. **Pull a known-good peer as a control immediately.** CVC was the single most valuable
   query of the session: it turned "is this data corrupt?" into "this data is identical
   to data that works," which killed four hypotheses at once. Diff broken-vs-working
   before diffing broken-vs-your-mental-model.
2. **Trust an error's numbers only after reproducing them.** I found 20 orphan schedules
   named for exactly those 7 dates whose block totals summed to 30–67 hours — a
   seductive match to the error. Clearing them changed nothing. A number that matches
   the symptom is a hypothesis, not a diagnosis.
3. **The user's observations are the cheapest discriminators.** "It fails for *any*
   source week" and "it still fails with a different destination" each eliminated a
   whole theory in one message — faster than any query I ran. Ask what varies.
4. **Know when to stop root-causing.** After per-date overrides, `hourprev/durprev`,
   `Users.RolloverFrame`, gaps/overlaps, cross-station blocks and duplicate calendar
   rows all came back clean, further digging had no path — the code was encrypted/
   compiled. Reproducing the operation in SQL took ~1s per market and verified clean.
   Bypass beat root-cause here; say so plainly rather than pretending to a diagnosis.

**Writing to Etere's schedule tables safely** (full detail:
`tasks/weekly-schedule-control-room.md`, spec for moving this into Control Room):
grid = `Traffic_Calendar` → `traffic_schedule` → `traffic_scheduleblock` →
`traffic_block` → `traffic_segment`; blocks/segments are **shared station assets** so a
copy re-points at the same `ID_TrafficBlock` and never duplicates them;
`Traffic_DayStructure*` are all **VIEWS** (no cache to rebuild); schedule `Name` is a
meaningless inherited label (live CVC days read `Schedule of 11/29/2021 usrdvr`) — never
key on it. Guards that made a 357-day production write safe: targets empty, **zero
placed spots in range** (`TPALINSE` + `trafficPalinse`), per-day `(block, offset)` diff
against the source **both directions**, day start 647352 / span 2589408, **assert the
weekday pattern varies** (this is what catches Etere's own "one day copied to all
seven"), one transaction verified before commit, and a restore `.sql` written first.

---

## Confirmation Prompts Need a GUESS From Every Source the Parser Already Has

**Session:** Admerasia contract 3009 — six "[?]" language prompts (2026-08-07)

**Rule:** `_catalog_line_languages` guessed each line's language by scanning the line
DESCRIPTION. Admerasia line descriptions are pure dayparts (`W 11:30a-12:00p`), so all
six prompts showed `[?]` and Lee typed `V` six times — while the parsed order carried
`language = "Vietnamese"` the whole time. A confirmation prompt whose guess is empty
is barely better than no automation: the human does the work AND the review.

**How to apply:**
1. Layer the guess, most-specific source first: line description → order-level language
   from the parser (`_order_language_name` reads `order_input['order'].language`, then
   `order_input['language']`). `guess_language(desc) or order_guess`. The order hint may
   NEVER override a line that names its own language — a Chinese IO has per-line
   Mandarin/Cantonese that must not be flattened to the header's "Chinese".
2. `order_groups[i]` ↔ `results[i]` in lock-step is the existing contract that
   `_write_backwrite_manifests` already relies on — reuse it to reach the parsed order
   rather than inventing a new channel.
3. **Suppress a guess you know is probably wrong.** `guess_language("Chinese")` returns
   the combined-block code `M/C`, but a Chinese IO's individual dayparts are Mandarin
   OR Cantonese (the daypart decides — see the language-window lessons). A wrong guess
   that **Enter accepts** is worse than `[?]`, which at least forces a decision. The
   pass prints why it is staying quiet.
4. When a confirmation prompt shows `[?]`, treat it as a bug report about the guess, not
   as normal. Ask what the parser already knows that the prompt isn't being told.

---

## A Prompt Phrased as a Question Gets Answered "y" — Never `resp if resp else default`

**Session:** DART died on `int('y')` after the whole gather was answered (2026-08-07)

**Rule:** `Use stored customer ID '426'? [Enter=yes / type new ID]:` invites `y`, and
`customer_id = resp if resp else stored_id` stored the literal string **"y"**. It
survived the entire gather, the separation confirm, and the Admerasia order ahead of
it, then died on `int(customer_id)` inside `_create_dart_contract_direct` — after
Lee had answered every other question. **DART and Polaris both had it**, a
copy-paste family; lesson #6 (the date-override `y`/`yes` rule) had been applied to
Polaris's date prompts but never to either customer-ID prompt.

**How to apply:**
1. Use the shared **`customer_defaults.prompt_customer_id(default)`** — bracket-default
   phrasing (`Customer ID [426]:`, lesson #9), Enter/`y`/`yes`/`Y` all accept the
   default, and it **validates numeric and re-prompts**, so a bad ID fails at gather
   instead of mid-entry. Never re-implement it per parser.
2. A prompt whose answer feeds `int()`/`Decimal()`/`strptime()` must validate at the
   prompt. "Fail where the human is standing" — a gather-time re-prompt costs one
   keystroke; a processing-time crash costs the whole batch's worth of answers.
3. **Phrase prompts so the default is a value, not a yes/no.** `[426]:` cannot be
   answered "y" meaningfully; `Use 426?` invites it.
4. When you fix a prompt like this, `grep -rn "Enter=yes"` for the siblings — that's
   how both files were found in one pass.

**Also fixed here:** DART's new-customer branch prompted for a description prefix and
**discarded it** (`desc_name` assigned, never used — ruff had been flagging it). It
now reaches `description_name` in customers.db, so the next order defaults correctly
instead of re-asking. An "ask the user then throw it away" bug is invisible until
someone reads the lint.

---

## A Parser Sidecar Left in `incoming/` Renders as a PENDING Order Forever

**Session:** "the jsons still show up as pending after processing" (2026-08-07)

**Rule:** Entry moves the IO to `Entered/` but `_move_io_to_entered` moved **only the
IO**, stranding `<io>.adm.json` (Admerasia vision cache) in incoming. The orders
queue deliberately gives every unclassifiable file a row so the badge can't inflate
invisibly — and its filter listed only `.manifest.json` and `.ai.json`. So the
orphaned cache rendered as a pending **"Unrecognized file"** that outlived its order
and could only be cleared by hand. Worse, once the IO has moved, **nothing else keys
on its name**, so no sweep would ever reclaim it.

**How to apply:**
1. **`backwrite_manifest.SIDECAR_SUFFIXES` is the single list** (`.manifest.json`,
   `.adm.json`, `.adm-legend.json`, `.ai.json`, `.wl.json`, `.overrides.json`). The
   move and the queue's stray-row filter both read it, so they cannot drift. **Add a
   new sidecar suffix there, not at the use sites** — the hand-listed subset is
   exactly what caused this.
2. `move_sidecars()` travels with the IO on entry, and `_sweep_entered_strays()` runs
   it **unconditionally** (not only when the IO is still stray) so already-orphaned
   sidecars self-heal on the next queue load.
3. **A file-producing feature owes the cleanup path too.** Any new `<file>.x.json`
   cache must be registered in `SIDECAR_SUFFIXES` in the same change, or it becomes a
   permanent phantom pending order.

**Same family, found alongside:** `OrderScanner._cache_file()` stored
`.scan_cache.json` in the scanned directory's **parent** to keep it out of the
listing — but the web UI also scans `incoming/Entered` and `incoming/Used`, whose
parent IS `incoming`. So those scans dropped a cache into the incoming root (visible
in `[SCAN] Files found`) and, sharing one path, **clobbered each other's cache every
queue load**, re-OCR'ing already-classified files. Verified live: incoming's cache
held entries for files in `Used/`. Now stored **inside** the scanned directory, with
dotfiles skipped when building the file list. **A "put it in the parent" trick breaks
the moment the parent is itself a scanned directory.**

---

## A Test Reading `os.environ` Inherits the Developer's `.env` — Clear Opt-In Flags in conftest

**Session:** `test_scan_ignores_non_pdf_files` failed in a full run, passed alone (2026-08-07)

**Rule:** `order_scanner._ai_fallback_enabled()` reads `CTV_AI_FALLBACK` from
`os.environ` **at call time**. Lee's `.env` has it ON, and anything calling
`load_dotenv()` — importing `etere_direct_client`, or
`tests/integration/test_customer_repository.py` — leaks it into the whole pytest
process. `tests/integration` sorts before `tests/unit`, so a full run silently
turned the AI fallback on underneath the scanner test (an unidentifiable
`image.jpg` became an AI_FALLBACK order instead of being skipped) while
`pytest tests/unit` alone passed. **A test that passes alone and fails in the suite
is almost never about the test — look for global state, usually env or a module
singleton, set by whatever ran before it.**

**How to apply:**
1. `tests/conftest.py` has an **autouse** fixture clearing every opt-in routing flag
   (`CTV_AI_FALLBACK`, `CTV_CHARMAINE_AI`) via `monkeypatch.delenv(..., raising=False)`.
   Tests must exercise documented DEFAULT behavior, never the developer's `.env`.
   Because it's monkeypatch, the undo also stops a test that calls `load_dotenv()`
   mid-run from leaking into its successors. **Add any new env-gated flag here.**
2. A test wanting the flag ON sets it explicitly (`monkeypatch.setenv`) — and pin
   the behavior on BOTH sides of the flag, which is what the accidental version was
   testing all along without saying so.
3. Beware a stale test NAME masking the real contract: "ignores non-PDF files" was
   never true — the scanner deliberately accepts `.xml`/`.jpg`/`.png`/`.xlsx`/`.xlsm`.
   `.txt`/`.csv` are never candidates; a `.jpg` IS a candidate and is skipped only
   because nothing identifies its order type. Two different rules, one assertion.
4. Verify an ordering fix by running the failing pair in **both** orders, and the
   suite with the flags **pre-set in the ambient env** — not just `pytest tests`.

---

## A Validation Table Keyed to ONE Channel Must Take the Market — DAL Programs Different Dayparts

**Session:** DART Aug/Sept flagged 3 correct lines; Admerasia Seattle unreadable (2026-08-07)

**Rule:** `check_language_window()` validated every order against `CTV_LANG_WINDOWS`
with no market argument. The Asian Channel (DAL) programs **completely different**
dayparts — DAL Cantonese airs 17:00-18:00 where CTV Cantonese airs 19:00-20:00 — so
a perfectly correct DART order had **every paid line flagged** and Lee declined it at
the prompt. The check is universal (runs for all parsers) but the table it consulted
was not.

**How to apply:**
1. `check_language_window(lang, from, to, market=...)`. `find_language_window_issues`
   resolves the market per line (`ln['market']`), falling back to the order's
   `markets` when they're all DAL, then to `_DAL_ORDER_TYPES = {DART, WORLDLINK}`
   (DART's normalized lines carry no per-line market). The message names the channel.
2. **The day-less envelope is now DERIVED, not mirrored.** `_envelope()` unions each
   language's day-aware windows across all days — verified to reproduce all 10 old
   hand-written CTV entries exactly, so the mirror was pure drift risk (the very risk
   the old docstring warned about). Add a language window in ONE place now.
3. Ordered ranges go through `_win_bounds` too, so a DAL post-midnight daypart and a
   wrapping range (`20:00-02:00`) no longer silently fail to match anything.
4. **Sanity check when a validator fires on an order you believe is correct: confirm
   it is validating against the right channel/market before assuming the IO is messy.**
   A validator that flags *every* line is almost always looking at the wrong table.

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

## `Contract.contract_number` Is the CODE — an Etere DB ID There Silently Kills Every etere_id Post-Pass

**Session:** two orders entered, only one language prompt (2026-08-07)

**Rule:** Lee entered an H&L and an Admerasia contract in one batch and was asked to
verify line languages for **only the H&L**. `_enrich_results()` resolves
`Contract.etere_id` by looking the `contract_number` up in `COD_CONTRATTO`; the
Admerasia handler put the **DB id** ("3008") there, no code matched, `etere_id` stayed
`None`, and `_catalog_line_languages` — which filters `for c in r.contracts if
c.etere_id` — skipped the contract **without a word**. DART had the identical bug. The
new-parser checklist already says "use gathered code, not DB ID"; the cost of breaking
it is not just a cosmetic summary line, it's every etere_id-keyed post-pass.

**How to apply:**
1. `contract_number` = the code the user confirmed at gather (`_gathered_code()` reads
   `contract_code`/`code`/`order_code`). If the automation returns the DB id, pass it
   as `etere_id=` — the enricher skips contracts that already have one.
2. **Defensive net in `_enrich_results`:** an all-digits `contract_number` that matches
   no `COD_CONTRATTO` is looked up as an `ID_CONTRATTITESTATA`, so a future handler
   regressing this degrades to a wrong summary label instead of a silently skipped
   language catalog. Fix the handler too — the net is not the fix.
3. **Diagnostic signature:** the batch summary prints one contract with `(ID: NNNN)`
   and another as a bare number with no ID. That bare number *is* the ID, and that
   contract has silently skipped every etere_id-keyed pass.
4. A post-pass that iterates `if c.etere_id` is an **invisible** dependency on the
   enricher succeeding. When adding one, decide what it should do when the id is
   missing — printing a warning beats silence.

---

## Injecting a `<script>` Tag by String-Replacing `</body>` Must Target the LAST Match

**Session:** date/time helper consolidation — Make Goods found dead (2026-08-06)

**Rule:** `src/web/app.py` injects site-wide `<script>` tags by byte-replacing the
closing tag (there is no shared base template). It replaced the **first** `</body>`.
`make_goods.html` builds its PDF export as a **JS template literal containing a whole
`</body></html>`** — so the tag was injected **inside that string**. The HTML parser
ends an inline script at the first literal `</script>` regardless of JS context, so
the block was truncated mid-literal and **every function on the Make Goods page was
dead** (date fields, `render`, `exportPDF`). Entirely silent — the page rendered, the
buttons just did nothing. It had been broken since the broadcast-health injection
shipped, and was only found because a consolidation sweep started checking each page's
console.

**How to apply:**
1. Inject at the **last** `</body>` (`html.rfind`), never the first. `</head>` is safe
   as a first match — the document head always precedes body script content.
2. Any new site-wide injection must be checked against templates that build HTML
   strings in JS: `for f in ...; do [ $(grep -c "</body>" $f) -gt 1 ] && echo $f; done`.
   make_goods.html is currently the only one.
3. **Diagnostic signature:** a page's entire JS inert with one
   `Uncaught SyntaxError: Unexpected end of input` pointing inside a template literal,
   while `node --check` on the extracted `<script>` body **passes**. That contradiction
   means the served bytes ≠ the template — something was injected into a string. Always
   compare the *served* page, not the template, when a syntax error makes no sense.

**Related:** a global injected into every page can also collide by name. The shared
`date-input.js` deliberately omits `formatDate` because `billing/monthly_logs.html`
defines its own `formatDate(iso)` display helper — and head-injection loads first, so
the shared one would have won and broken every date on that page. Grep for the name
before adding anything to a site-wide file.

---

## A Colour-Coded IO Identifies the CREATIVE, Not the ISCI — Language Comes From the Airtime

**Session:** Admerasia Chinese IO (Beverages August Window, contract 2999) — Lee 2026-08-03

**Rule:** An Admerasia **Chinese** IO carries **two ISCI legend blocks** (Mandarin +
Cantonese) that reuse the **byte-identical swatch colours** — 4 colours ↔ 8 ISCIs, one
colour per *creative title*, both languages sharing it. `_assign_clusters()` mapped one
colour → one ISCI via an RGB-distance permutation, so it silently picked whichever
language sorted first (**all Mandarin**) and every Cantonese spot got the Mandarin cut.
Nothing in the pipeline modelled language at all.

**How to apply:**
1. Colour identifies the **creative** (title + length). The **language** comes from the
   spot's own `(weekday, TPALINSE.ORA)` via the **day-aware** window table —
   `language_windows.classify_language()`. ISCI = `legend[(colour, language)]`.
2. **Only the day-aware table can do this.** The day-less `_WINDOWS_HHMM` mirror has
   Mandarin `20:00-23:59` *containing* Cantonese `23:30-23:59` — ambiguous by
   construction. Day-aware works because Cantonese is **weekday-only** while Mandarin
   owns the weekend `20:00-23:59`, so a Saturday 22:30 spot is unambiguously Mandarin.
   The day-aware `_CTV_LANG_WINDOWS`/`_DAL_LANG_WINDOWS` now live in
   `browser_automation/language_windows.py`; `orders.py` imports and aliases them, so
   the long-standing two-mirror drift risk is gone — **do not re-declare them.**
3. Keep a single-entry colour map **language-agnostic** so single-language IOs and the
   vision-legend fallback (which cannot report language) behave exactly as before.
   Verified: all 6 VT/FT fixtures produce identical cluster maps, SFO 06 still 69/69.
4. Derive a grid row's duration from the **legend's own :15/:30**, never from FILMATI —
   otherwise a not-yet-ingested creative makes the row duration-less and its spots fail
   with a useless "matched 0 grid rows" instead of "no FILMATI for ISCI X".
5. Pass the legend around as **dicts, not tuples** — this shape grew twice (language,
   then title) and positional unpacking at the consumer breaks silently each time.

**Oracle technique worth reusing:** a partially hand-trafficked contract is a free
regression oracle. Contract 2999 had 8 of 11 spots already assigned by a human; the new
logic had to reproduce all 8 exactly (it did, 0 mismatches) and its 3 failures had to be
exactly the 3 the human also couldn't do (Joy Ride, not yet ingested).

**Also:** Admerasia sometimes prints ISCIs with letter **O for digit 0**
(`MCIMO46526VH`), and can give two creatives the same code (Beverages Launch: Yap
Session and Macro Strawberry Watermelon both `…O47526VH`). Normalise the numeric body
and warn on a duplicate `(language, ISCI)`; never silently traffic it.

---

## A ±Tolerance Built for Interval CONTAINMENT Creates Overlaps When Reused for POINT-IN-TIME Classification

**Session:** same session — caught by an invariant test, not by a failing order

**Rule:** `check_language_window()` compares a whole ordered daypart against a window
and uses `_TOL_MIN = 1` to absorb 23:59-vs-24:00 rounding. Reusing that same `+ _TOL_MIN`
for a *single instant* lookup made **20:00 Monday match both** Cantonese (19:00-**20:00**)
and Mandarin (**20:00**-23:30) — adjacent windows both claiming their shared minute,
which collapses the entire Chinese disambiguation.

**How to apply:** point-in-time window matching is strictly half-open `[start, end)` with
**no tolerance**. Handle the two broadcast-day quirks in the bounds instead
(`language_windows._win_bounds`): an end written `"23:59"` MEANS `24:00` (so 23:59 is
inside), and an hour `< 06:00` is the post-midnight tail (`+24h`) — with the `hi <= lo`
wrap bump, i.e. the same rule pair as `_bcast_window_to_frames`. Assert the invariant in
a test (`for every (day, minute): not {Mandarin, Cantonese} <= classify(...)`) — a
boundary bug like this shows up on exactly one minute per day and no order will ever
reveal it.

---

## Grouping Program Pieces Into Airings: Split on the Piece LETTER Resetting, Not a Time Gap

**Session:** Daily Programming — Vietnamese Drama 10:00 + 12:00 both 0/9 vs 9/9 (Maija, 2026-07-21)

**Rule:** The Daily Programming placement badge groups a market's PGM pieces into
airings (`stampGroupAnchors`) and anchors each group to its first ora, so a show's
drifted last piece still counts as that show (the 7/18 Namaste E fix). The original
split rule was a **>3h time gap** — but the SAME show can air **twice in one day only
~1–2h apart**, reusing the identical piece codes (`VD-SCENTOFGRASS15-0721A..F` at both
10:00 and 12:00). A gap-only rule merged the two airings into one group anchored at
10:00, so the 12:00 window showed **0/9 placed** while 10:00 showed 9/9 — even though
Etere clearly had the 12:00 pieces.

**How to apply:** detect a new airing by the **piece letter not advancing** (`…F → A`),
not by elapsed time. A single airing's letters ascend A→B→…→F and stay one group no
matter how long a break stretches the tail (preserves the drift fix); a repeat restarts
at A and splits. `newAiring = !prev || letter <= prev.letter || gap > 3h` (keep the big
gap only as a backstop for letterless codes). Verify any change to piece→airing grouping
against a day that has the SAME show airing twice, and reconcile per-window market counts
against Etere. The grouping lives in **TWO** mirrored places that must stay in
sync — `daily_programming.html` (`stampGroupAnchors`/`pieceBase`/`pieceLetter`,
the placement badge + replace-modal) **and** `daily_programming_run.py`
(`_group_anchors`/`_piece_base`/`_piece_letter`, which backs the server's
`_is_placed` skip decision for BOTH `_place_once` and `_place_weekend_drama_once`).

**Recurrence (Ashe, 2026-07-29):** the 7/21 fix landed ONLY on the client badge;
the server `_group_anchors` kept the gap-only rule. So the badge showed the second
airing correctly, but the actual "skip if already placed" check still merged the two
airings — when Ashe ran all markets over Pacific markets she'd filled the day before,
`_is_placed` saw the second window as empty and **re-inserted `VD-SCENTOFGRASS21-…`,
duplicating it in every already-filled Pacific market**. Fixed by porting the
letter-reset rule to the server. **Lesson within the lesson:** when a placement/dedupe
rule is fixed on one side (client OR server), grep for the sibling implementation and
fix both in the same change — a client-only fix to a *display* count silently leaves
the *write* path broken.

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

## Validate Paid-Line Language vs Daypart Before Entry — Catch Messy IOs

**Session:** SAGENT Stormwater Fall 2026 — language/time mismatch (2026-07-22)

**Rule:** A client can order a line in a language that doesn't match its daypart
(this IO booked Filipino & Vietnamese lines at 7p-12a — the Chinese evening slot).
The totals still foot, so a reconciliation check can't catch it; only a
language↔airtime check can. `browser_automation/language_windows.py`
(`check_language_window(language, from, to)`) validates a PAID line's daypart
against the language's actual Crossings airing window (Vietnamese 10a-1p, Filipino
4p-7p, Chinese 6-8a + 7p-12a, South Asian 1p-4p, Korean 8-10a, Hmong 6-8p WE).
**This is UNIVERSAL, not per-parser:** the orchestrator runs it for EVERY order
before gather (`Orchestrator._confirm_language_windows` →
`parser_bridge.find_language_window_issues`), which parses via the shared
normalizer, derives language from the normalized line (description keyword scan),
normalizes the daypart to HH:MM, and lists any mismatches with a continue/abort
prompt. **ROS/bonus lines are exempt** (they run across the whole window). It's
best-effort — never blocks entry on a validation/parse error.

**Keep in sync:** `language_windows.py` MIRRORS `_CTV_LANG_WINDOWS` in
`src/web/routes/orders.py` (the traffic-assignment source of truth) — update both
if programming windows change. (Japanese has no CTV window there, so it's not
validated.)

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

## Agency Commission Comes From the ANAGRAF Link — Never Clobber a Legitimate 0% With a 15% Default

**Session:** Crispin / Bay Area AQMD parser (2026-07-22)

**Rule:** `create_contract_header(lookup_customer_defaults=True)` pulls the agency
commission from ANAGRAF via `get_client_defaults` = `ISNULL(agency.Commissione, 0)`
— exactly what Etere's client-select auto-populate does. The header must use that
linked value verbatim. The old code did `agency_pct = (defaults.get("agency_pct")
or 15.0) if agency_id else 0.0`, and `0.0 or 15.0` = 15.0 — so a client whose
agency genuinely has **0% commission** (Crispin LLC / BAAQMD, agency 446) got a
**15% commission forced onto the contract**. Lee: "just use the commission that
is linked to the client/agency. I don't want to automatically override that part."

**Fix:** `agency_pct = float(defaults.get("agency_pct") or 0.0) if agency_id else
0.0` — trust the ANAGRAF value (already ISNULL→0). Blast radius is nil for the
other agency parsers: every agency in `AGENCY_IDS` except Crispin has
Commissione=15 in ANAGRAF, so only a true-0 agency changes (which is the point).

**How to apply:** never `x or DEFAULT` on a numeric that has a meaningful 0 (same
family as the iGraphix net-rate and the day-bits "0 or default" traps). For
commission specifically, ANAGRAF is the source of truth; if a value looks wrong,
fix it in ANAGRAF/Etere, don't special-case it in a parser. See [[pi-supporto-binding]]-style
"identity/value, not a default" discipline.

---

## A PI/PSA Filler's Playout Binding (TPALINSE.SUPPORTO) Is the FILE_ID — Never the DESCRIZIO

**Session:** WDC PIs airing in some blocks but not others — Maija (2026-07-22)

**Recurrence via Etere's OWN SP (Fill & Finish first live row, LAX 2026-08-28):**
`sch_UpdateSupportAndProperties` — the call our FCC daily-ID job makes after
`Traffic_InsertEvent` — writes SUPPORTO as prefix + **COD_PROGRA**
(`0ETX      STATIONID_NEW_GENERIC`), while every one of the ~1,300 Station IDs
that aired the prior week carries prefix + **FILE_ID** (`0ETX      ID - NEW -
GENERIC`). For any asset whose COD_PROGRA ≠ FILE_ID the SP's binding is wrong.
Rule: after ANY insert path, overwrite SUPPORTO from FS_FILMATI.FILE_ID yourself
(`finish_apply._supporto`) and verify the first live row against an AIRED
sibling's SUPPORTO before calling a write path done. Also: `Traffic_InsertEvent`
adds a `trafficPalinse` row (ID_ContrattiRighe=0) that hand-placed IDs/PSAs never
have (24 of 1,898 ID rows) — delete it to match the convention.

**Rule:** `TPALINSE.SUPPORTO` is the playout clip binding: `<prefix> + FILE_ID`
(e.g. `0ETX      PI-493-030`), where `prefix` = `FS_METADEVICE.LEGACY_BASESUPP`
and `FILE_ID` = `FS_FILMATI.FILE_ID`. It is what the CIB uses to find the media
file. Two break-optimization sites in `orders.py` built it as
`("0ETX      " + DESCRIZIO)[:30]` instead — the filler INSERT (missing-materials
blacklist+replace) and `_bo_apply_pi_replacement` (PI/PSA creative swap). For a
PI the description overruns the field (`0ETX      PI-493-030: Ship of `), the
playout server can't resolve it, and the event goes **STATUS='E'** (red-X in Exec
Editor, yellow triangle) and **never airs** — while the identical PI airs fine in
every block whose binding was built correctly. It looks market-specific (WDC had
the most) but it's really per-placement and spans all markets (~1-4 filler
rows/day). The checksum is a **red herring** here: stored==live on all these
rows; the failure is the binding string, not the checksum.

**How to apply:**
1. Any code inserting/updating a filler TPALINSE row must build SUPPORTO from
   `FS_FILMATI.FILE_ID` (helper `_pi_filler_supporto(cur, filmati_id, desc)` in
   `orders.py`), mirroring the auto-assign convention — never from DESCRIZIO/TITLE.
   FILE_ID for a PI equals the `PI-nnn-nnn` code = DESCRIZIO before the first `:`.
2. Diagnostic signature for "spot won't air but file is fine": query
   `SUPPORTO LIKE '%[:]%'` (a colon should never appear in a valid binding) — every
   such row is STATUS='E' or not-yet-aired, none ever air.
3. Remediate live corrupted rows by recomputing `prefix + FILE_ID` for
   `LIVELLO=0 AND DATA >= today`; ORA/XORDER/checksum untouched.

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

## Reusing a CSS Class Means Inheriting Its Background Assumption — Check Contrast Against the Target Row

**Session:** Break Opt log-style refresh button (2026-07-20)

**Rule:** "Reuse existing classes" (the standing styling rule) is about not
inventing parallel styles — it does NOT mean a class is safe in every context.
`.expand-btn` uses `--text-muted`, tuned for the light `.log-meta` bar; dropped
onto the dark `--nord2` `.prg-header` it was unreadable. Every color token in
this codebase encodes an assumed background.

**How to apply:** when placing a reused class on a differently-colored surface,
compare its color tokens against what its new siblings use (here: `.prg-stat`
and `.prg-chevron` both use `--nord4`) and add a small per-context override
(`.prg-refresh { color: var(--nord4); }`) rather than a new button class.

**Same trap with the semantic TEXT tokens (2026-07-21, multiviewer toolbar):**
`--text-primary` (=`--nord0`), `--text-secondary`/`--text-muted` (=`--nord3`) are
all dark Polar-Night colors tuned for the app's LIGHT card backgrounds
(`--bg-primary`=`--nord6`). On any DARK surface — the header, or a `--nord0/1/2`
toolbar — they're dark-on-dark and vanish. On dark surfaces use **`--nord4`**
(what the header/`.agent-status` use), optionally at reduced opacity for a muted
look. Rule of thumb: `--text-*` tokens ⇒ light backgrounds only; `--nord4` ⇒ text
on dark.

---

## Never Build an Inline `onclick` From Interpolated Data — HTML-Escaping It Still Breaks the JS

**Session:** As-run contract dropdown, Admerasia (2026-07-20)

**Rule:** `onclick="fn('${esc(value)}')"` is broken for any `value` containing
`'` even WITH an HTML-escaper. Browser order is: HTML-decode the attribute
first, THEN parse as JS. So `esc`'s `&#39;` decodes back to a literal `'`
before the JS engine sees it, terminating the string → syntax error → the
handler silently does nothing. It only "works" until the first apostrophe:
BVFL contracts opened, Admerasia ("McDonald's …") didn't. HTML-escaping (for
text nodes) and JS-string-escaping (for code) are different jobs; an attribute
that is JS needs the latter, and inline handlers make that nearly impossible to
get right.

**How to apply:** render items with a `data-idx` (or data-id) only, then
`el.addEventListener('click', () => fn(rows[+el.dataset.idx]))` — pass the
value straight from the JS array, never embed it in markup. Grep the codebase
for `onclick="[^"]*\$\{` to find siblings (there's a latent one in this page's
spot-search — spot codes just never contain apostrophes yet).

---

## Idempotency Checks Must Key on Identity, Never on Position — Schedule Rows Drift

**Session:** FCC ID duplicates in SFO/CVC (2026-07-20, Maija report)

**Rule:** A "did I already place this?" check must match on immutable identity
(DATA + COD_USER + ID_FILMATI), never on where the row currently sits.
TPALINSE.ORA is recomputed by every start-time rebuild: a programming gap ahead
of the end-of-day FCC ID pushed the tail past midnight (ORA 24h+, same DATA),
the `ORA<24:00` dedupe stopped seeing the placed ID, and each daily sweep of the
date (today→+2 = up to 3 passes) inserted another copy. Position bounds belong
on the PLACEMENT target (which break to insert into), not on the dedupe.

**How to apply:** any sweep/retry loop that inserts schedule rows checks
existence by identity columns alone. If a position filter seems needed to
disambiguate, the asset is doing double duty — split the assets instead.

---

## "Like Page X" in a User Request Means Page X's Whole Interaction Pattern, Not the One Widget Named

**Session:** Break Optimization log-style redo (2026-07-16)

**Rule:** When a team email asks for something "similar to <existing page>", the
reference page's complete interaction model is the spec — its layout, its
expand/collapse verbs, AND its zero-click loading — even if the email names a
specific widget. The 7/15 email said "show/block selection similar to Edit
Logs, where we can use a dropdown selection" — we took "dropdown" literally and
bolted a dropdown onto the classic page (e0a1e49). What they meant was: make
the page WORK like Edit Logs (log-style show list, click to expand, auto-load
on pill/date, no Load button).

**How to apply:**
1. Before building from a "like X" request, open page X and list its
   interaction verbs (how it loads, selects, expands). The request almost
   certainly wants all of them, not just the named control.
2. When the interpretation is ambiguous, ship the trial as a NEW card next to
   the existing one (as done here) so the team can compare and choose —
   cheaper than guessing wrong twice on a live page.
3. Related: "New UI Features Extend the Page's Existing Interaction Pattern"
   below — same principle from the opposite direction.

---

## New UI Features Extend the Page's Existing Interaction Pattern — Never Add a Parallel One

**Session:** Daily Programming replace-piece (2026-07-16)

**Rule:** When adding a capability to an existing page, express it through the
interaction the team already knows, scoped by the page's existing selections.
Lee's verdict on v1 ("way too overcomplicated") came from three parallel
concepts: a separate card, its own Load button, and per-action market
checkboxes — when the page already had row→modal as its verb and network/market
pills as its scope. v2 (row hint '↻ replace piece' → same modal → pick piece →
pick file) was ~30 lines SMALLER and instantly accepted.

**How to apply:**
1. Before designing, name the page's existing verb (here: "click a line, the
   modal opens") and its existing scope selector (market pills). The feature
   must reuse both; new selectors need justification.
2. Design for the common case; drop edge-case affordances (partial-market
   checkboxes) when the existing scope selector already covers them.
3. **Group lists by what the USER means, not by DB identity.** v2's modal
   listed one row per (air time, file) — but air times drift minutes between
   markets, so one piece rendered 8 times. The user's mental object was "piece
   B of this show" = the FILE within the show's window; per Lee the operation
   is "find this file, swap with this file, in the chosen markets, only in the
   time period of the show in question."

---

## Unscheduling a Placed Spot Means BOTH Tables — a trafficPalinse-Only Delete Creates a Ghost Spot

**Session:** WL 2919 Coterie revision (2026-07-14)

**Rule:** A placed spot is `trafficPalinse` (contract side, what SE shows) + `TPALINSE`
(playlist side, what EE airs). Deleting only `trafficPalinse` makes the spot vanish
from SE while it still AIRS from EE — an unbilled ghost that also violates separation.
`_unschedule_spots` in `worldlink_automation.py` did exactly this; 45 live ghosts were
found (and deleted) on 2026-07-14, and historical ones trace back to 2022 (~2,900 —
manual EE/SE ops cause them too; leave aired ones alone, they're the as-run record).

**How to apply:** any delete of a scheduled spot must remove the `trafficPalinse` row
AND its `TPALINSE` row (collect `id_tpalinse` first). Detection: `scripts/check_ghost_spots.py`
lists future COM rows with no trafficPalinse backing; the WL automation runs the same
check as a watchdog after every commit. Re-attributing a spot to another line is the
opposite operation: update `trafficPalinse.ID_ContrattiRighe` only (TPALINSE carries
no line reference) — see `_apply_reattribution` for the revision rebook flow.

---

## Daily Programming Placement: Never Trust Traffic_InsertEvent's XORDER — Conform the Window Yourself

**Session:** Korean News 7/10 five-market failure (2026-07-10)

**Rule:** `Traffic_InsertEvent` derives a new row's XORDER from its ORA-neighbors **including soft-deleted (LIVELLO=666) rows with stale xorders**. Three interacting hazards break placement into an hour that has sat unplaced for a while:
1. **NOOP gap-fillers:** Etere's playlist generation drops a `NEWTYPE='NOOP'` filler (~50 min) into any unfilled program hole. A live NOOP in the window corrupts the rebuild — every 7/10 market with an active 8:10a NOOP failed, every market without one placed clean. `_clear_noop_fillers()` now soft-deletes (666, Etere's own pattern) overlapping NOOPs inside the placement transaction before inserting parts.
2. **BO-packed spots:** running Break Optimization on a program-less hour collapses ALL the hour's break spots into one contiguous pod at the top (the whole hour is one non-fixed block). TPALINSE.ORA then no longer reflects break membership — but **`trafficPalinse.offset` still holds each spot's true break position** (BO never touches it). Use it as the sort key to put spots back with their breaks.
3. **Stale-xorder inheritance:** parts inserted over dead NOOPs literally copy the dead row's years-stale xorder → parts interleave wrongly with the pod → `sch_rebuildStartTimeSchedule` chains a nonsense order → "verify failed: overlap at element N".

**Fix (in `daily_programming_run.py`):** after inserting parts + bumpers, `_conform_window_xorder()` reassigns the window's active rows the SAME multiset of xorders they already hold, ordered: open bumper, part1, break-1 spots (by trafficPalinse.offset), part2, …, close bumper after last part. Same-multiset reassignment can't collide with anything outside the window. The rebuild then produces the HOU-style interleaved layout.

**Deadlocks (1205) across market threads:** identical fixed retry delays re-collide in lockstep — four markets all slept exactly 1s and exhausted 3 attempts together. Retries need **jitter** (`_DEADLOCK_RETRY_SECONDS * attempt + random.uniform(0.1, 1.5)`, 5 attempts) and the rebuild SP (the most lock-hungry statement) is serialized process-wide via `_REBUILD_LOCK`. For manual remediation runs, just go sequential — one market at a time never deadlocks. Even jittered retries can exhaust under heavy contention (2026-07-13: HOU+SFO lost 5/5 while 7 sibling threads ran — `_REBUILD_LOCK` only serializes rebuild-vs-rebuild, not one market's rebuild vs another's inserts), so the run route now does an automatic **solo second pass**: `run_market` re-tags exhausted results `_deadlock: True`, and the route reruns those pairs one at a time after all threads finish.

---

## The Broadcast Day Runs 06:00→30:00 — Post-Midnight Is 24:00–29:59 on the SAME Date

**Session:** Daily Programming late-night / DAL midnight feedback (2026-07-06)

**Rule:** Etere stores traffic block/segment offsets (`traffic_scheduleblock.offset + traffic_segment.Offset`) and `TPALINSE.ORA` as **frame-of-day at 29.97fps**, but the broadcast day spans **06:00 → 30:00**. So the post-midnight tail (00:00–05:59) is stored at **24:00–29:59** frames, on the **same `DATA`** as the 06:00 start (NOT on the next calendar date, and NEVER at 0–6h — nothing lives there). Verified live: min block offset = 647352 (=6.000h) for both CTV and DAL; placed post-midnight rows carry ORA up to ~29.9h on the 06:00-start DATA.

**The bug it caused:** naive `(H*3600+M*60)*fps` conversion put a 01:00 block at ~1h (where no segments exist → "0 breaks / too many pieces", silent refusal) and a block ending at midnight got `end="00:00"` → `hi=0 < lo` → empty window → silent no-placement (CTV 11:30p; weekend 10:30p final show).

**How to apply — any time you convert an HH:MM to frame-of-day for an Etere schedule query:**
1. If `hour < 6`, add 24h (post-midnight tail). `_frames()` in `daily_programming_run.py` does this.
2. For a [start,end) **window**, after the shift, if `hi <= lo` add a further 24h — that's the day's final block ending at 06:00 next morning (30:00). See `_window()`.
3. Keep `DATA` = the 06:00-start date; do NOT roll it to the next calendar day for post-midnight content.
4. This lives in several places (keep them in sync): Daily Programming run engine (`_frames`/`_window` in `daily_programming_run.py`), the `program-pieces` preflight (imports `_window`), the client-side badge math in `daily_programming.html` (`hhmmToFrames`/`hhmmWindow`), and the shared `_bcast_time_to_frames(t, fps)` in `orders.py` that all TPALINSE.ORA converters now route through.

**Audited + fixed (2026-07-06, commit see git):** the traffic-assign filters (`_hhmm_to_frames`), the DAL language windows in `_build_spot_filter` (which literally contain post-midnight ranges — Mandarin `00:00–01:00`/`02:00–05:30`, Cantonese `01:00–02:00`/`05:30–05:59`), the program-spot fill (`_time_to_frames`), and the break optimizer (`_bo_time_to_frames`) were ALL affected — they now delegate to `_bcast_time_to_frames`. This had been silently dropping every DAL post-midnight spot from language-window assignment (verified: Mandarin 00:00–01:00 matched 0 → 140 spots/week; 02:00–05:30 matched 0 → 436). CTV windows are all ≥06:00 so were unaffected either way.

**Note:** the inverse display converters (`_bo_frames_to_hhmm`, `_frames_to_ampm`) render a post-midnight ORA as "27:00"/"3:00 AM" style broadcast time — that's cosmetic, not a matching bug; leave unless a display looks wrong.

**Recurrence (Ashe, 2026-08-02) — rule 1 without rule 2 is HALF a fix.** The 7/06
sweep routed every converter through `_bcast_time_to_frames` (the per-time <6h shift)
but converted **window pairs as two independent times**, so rule 2 (the `hi <= lo`
bump) was never applied outside Daily Programming. Break Optimization (Log Version)
showed **"0 breaks / No commercial breaks in this show"** for DAL's final program of
every day — 7/27 `5:30–6:00` Phoenix News Express P2, 8/01 `4:30–6:00` The Music
Project S2 — because start `05:30`→29:30 while end `06:00` stayed at 6:00, so
`ORA >= 29:30 AND ORA < 6:03` matched nothing. It looked DAL-only purely because
CTV's logs have no show ending at 06:00. Only the day's LAST show is affected;
`4:00–5:30` (both post-midnight, no wrap) worked fine all along, which is why it
went unnoticed.

**How to apply:** a start/end pair from a program/grid row must go through the
shared **`_bcast_window_to_frames(t_from, t_to, fps)`** in `orders.py` (mirrors
`_window()` in `daily_programming_run.py`) — never two `_bcast_time_to_frames`
calls. Fixed at both consumers of a log program window: the BO endpoints
(`/break-optimization/load` + `/bulk-apply`, via `_bo_window_to_frames`) and the
log spot-time fill (`_mc_fill_program_spots`). Ad-hoc user filters
(`_build_spot_filter`) and the pre-split language-window tables are per-time by
design and stay on `_bcast_time_to_frames`. **Diagnostic signature:** a time-window
feature returning exactly zero rows, with no error, only for the day's last show.

---

## Multi-Flight Traffic PDFs: Track Dates Per-Spot, Never at the Instruction Level

**Session:** HL traffic parser — Toyota June 2026 ACM #13933 R1 (2026-06-26)

**Rule:** A single traffic-instruction PDF often carries **several flights** (e.g. 6/2–6/8, 6/9–6/30, 6/30–7/6), each with its **own ISCI per dialect** (the same dialect gets a different creative each flight). The flight dates therefore belong on the **spot/ISCI**, not on the instruction. Two failure modes if you store one date range for the whole PDF:
1. Every spot inherits the header's full-flight range, so each creative is matched against the entire flight instead of its own window.
2. Downstream code that keys a `dialect → filmati` map collapses the flights — the last creative for a dialect overwrites the earlier two, and the right spots get the wrong creative.

**How to apply (traffic parsers + the `/traffic/assign-assets` route):**
1. Put `date_from_sql/date_to_sql/start_date/end_date` on the **spot** dataclass (`HLTrafficSpot`), parsed from that spot's own row. Keep instruction-level dates only for display (use the header EXACT FLIGHT DATES = full flight).
2. In the route, group found spots by `(system_dialect, date_from, date_to)` → one `dialect_assignment` per group, and put that group's **own** date range into `filters` (`date_from`/`date_to`). `_build_spot_filter` then counts/assigns only spots inside that window. Never reduce to `{dialect: filmati}`.
3. Many HL rows are **single-line** (ISCI, title, `(Dialect)`, dur, rotation, dates all on one line) — scan the **whole block** (line 1 + following) for the date pair, and take the **first** pair (a trailing `@ 12 NOON`/`@ 1201p` annotation must not shift the window).
4. **Multi-page bleed:** block-grouping that appends every non-ISCI line to the current block lets the last ISCI on a page absorb the *next* page's header (incl. its `EXACT FLIGHT DATES`). Close the open block on end-of-table markers (`Link to new spots`, `Page N of`).
5. The same collapse pattern exists in the **RPM** branch (`format == 'rpm'`) of the route — fix it the same way if a multi-flight RPM PDF appears.

**Verify:** parse → assert N distinct date windows; then run the real per-group COUNT query against the matched contracts and confirm the same dialect routes *different* spot counts to *different* windows.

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

## New Parser Checklist for Direct DB (All Future Parsers Are Direct DB)

**Session:** Pink-pill testing sweep (2026-06-09)

**Rule:** We no longer write Selenium order-entry parsers. Every new parser is direct DB. When building one, apply ALL of the following from the start — these were all discovered as bugs during the 2026-06 testing sweep:

### 1. Duration: always pass `str(seconds)`, never `f":{sec:02d}"`
`_duration_str_to_seconds()` in `etere_direct_client.py` splits on `:` — a leading colon (e.g. `":30"`) produces `['', '30']` and `int('')` crashes. Pass bare integer strings: `str(spot_duration)` (e.g. `"30"`, `"45"`).

### 2. `contracts` list must be populated on success; use gathered code, not DB ID
`ProcessingResult.contracts` must contain at least one `Contract(contract_number=order_code, order_type=OrderType.X)` when `success=True`. Never return `contracts=[]` on success — the final summary will show "0 contracts created" even if Etere has the data.

Use the **gathered contract code** (from `user_input.get('contract_code')`), not the Etere DB integer ID. Pattern:
```python
inp = order.order_input
label = (inp.get('contract_code') if isinstance(inp, dict) else None) or str(contract_id)
contracts = [Contract(contract_number=label, order_type=OrderType.X)] if success else []
```

**Do NOT set `etere_id` yourself** (2026-06-25). `OrderProcessingService._enrich_results()` runs once per batch and auto-resolves the Etere DB contract ID from each contract's code (`CONTRATTITESTATA.COD_CONTRATTO`), so every parser's pre-close and final summaries print `Contract <code> (ID: NNNN)` like WorldLink — for free. Just keep returning the gathered code as `contract_number`; the ID appears automatically. (WorldLink still sets `etere_id` itself; it's skipped by the enricher, which only fills `etere_id is None`.)

**Multi-contract parsers: each contract's code/description must carry its OWN
identifier, by SUBSTITUTION not suffix** (2026-08-24, HL ACM Q4 Toyota 3026-3028).
The gather suggests a code built from the FIRST estimate (`HL Toyota 13937 CV` —
number embedded by `resolve_defaults`); gluing ` Est N` onto that gave estimates
2-3 the wrong number plus a redundant suffix (`HL Toyota 13937 CV Est 13938`).
Use the shared `customer_defaults.per_estimate_text(text, first_est, est)` —
it swaps the first identifier for each contract's own and falls back to a
suffix only when the typed code lacks the number (keeps codes unique). Apply it
to code AND description, and print a gather-time preview of every contract's
code so the user confirms what will actually be written (the BDR automation's
pattern — it had this right first; HL drifted).

**Multi-contract parsers (one PDF → many contracts): the automation must RETURN the codes** (2026-06-26). A `bool` return throws away which contracts were created, so the handler can only report `contracts=[]` → "0 contract(s)" even on success. For any parser that loops creating >1 contract (Impact = per-quarter, H&L = per-estimate, Charmaine = per-order), change `process_X_order()` to return `list[str]` of created codes (append the code right after each header is created). Empty list = failure — **truthiness is preserved**, so existing `success = process_X_order(...)` callers keep working. Handler then does `contracts = [Contract(contract_number=c, order_type=OrderType.X) for c in codes]`. For autocommit parsers (Charmaine, H&L) return the codes actually created (reflects DB reality even on partial failure); for single-transaction parsers (Impact) the list is all-or-nothing. If the automation already returns the code (e.g. DART returns the contract number), just **use it** instead of discarding it.

**Audit technique** (2026-06-26): to find this bug across all handlers, AST-walk `_process_*_order` methods and flag any `ProcessingResult(...)` return where `success` is not literal `False` but `contracts` is `[]` / never appended-to. This sweep found 5 affected parsers (HL, Impact, RPM, DART, Charmaine) after the iGraphix report. (It also surfaced that the Impact handler was passing a non-existent `user_input=` kwarg to `process_impact_order` — a latent `TypeError` — now `pre_gathered_inputs=`.)

### 3. `booking_code` must always be explicit — never rely on `is_bonus`
Pass `booking_code=10 if is_bonus else 2` to every `add_contract_line()` call. `is_bonus=True` only sets the scheduling type; it does NOT set the booking code.

### 4. Customer ID must be resolved in `gather_*_inputs()`, not during processing
All user-interactive prompts (customer ID, order code, description) belong in the upfront gather function registered in `_INPUT_GATHERERS`. If `_resolve_customer_id()` or any `input()` call fires during processing, move it to gather.

### 5. `gather_*_inputs` must return a dict; service uses `user_input.get('key')`
Service methods check `isinstance(inp, dict)` and use `.get('order_code')` / `.get('contract_code')`. The gathered dict must use the correct key so the contracts-list builder can find it.

### 6. Yes/Enter at a date-override prompt must keep the original date
Pattern: `actual = raw if raw and raw.lower() not in ('y', 'yes') else original`. Never do `actual = raw if raw else original` — typing "yes" stores the string "yes" as the date.

### 7. Service/bridge registration — 3 files, all at once
**Updated 2026-06-10:** All new parsers are direct DB. Add to ALL THREE simultaneously:
1. `_DIRECT_DB_ORDER_TYPES` in `order_processing_service.py`
2. `_DIRECT_DB_KEYS` in `parser_bridge.py`
3. `_DIRECT_DB_TESTED_KEYS` in `parser_bridge.py`
Missing step 1 causes a browser session to be opened. Missing steps 2–3 hides the parser from the web UI entirely.

### 8. `gather_*_inputs` must prompt for contract code and description
Every gather function must ask the user for the contract code and description before processing starts. Never let the processing function prompt for these or auto-generate them silently.

### 9. All gather prompts must use the bracket-default pattern
Every user-facing prompt in a `gather_*_inputs` function must use this pattern:
```python
raw = input(f"  Contract code [{default_code}]: ").strip()
contract_code = raw or default_code
```

**Never** use the two-step "Use default? (y/n)" / "Enter X:" pattern — it doubles the keystrokes and is inconsistent across parsers.

### 10. Do not inline-prompt for separation in `gather_*_inputs`
The orchestrator calls `_confirm_separation(inputs)` after every `gather_*_inputs` call. Any parser that also prompts for separation inside `gather_*_inputs` causes a **double prompt**.

Just set `inputs['separation'] = separation` from the customer DB defaults and return it — the orchestrator handles the user-facing confirmation.

### 11. CustomerRepository API — always use the entity pattern, never dict-style upsert

**Session:** ACM parser (2026-06-11)

The `CustomerRepository` class requires these exact call patterns:

**Lookup:**
```python
import os
from src.data_access.repositories.customer_repository import CustomerRepository
from src.domain.enums import OrderType

if not os.path.exists(CUSTOMER_DB_PATH):
    return None
repo = CustomerRepository(CUSTOMER_DB_PATH)
cust = repo.find_by_name(client_name, OrderType.X) or repo.find_by_name_any_type(client_name)
```

**Reading fields (attributes, NOT dict `.get()`):**
```python
customer_id = cust.customer_id
separation  = (cust.separation_customer, cust.separation_event, cust.separation_order)
code_name   = cust.code_name or 'DEFAULT'
billing_type = cust.billing_type or 'direct'
```

**Save (requires a `Customer` entity):**
```python
from src.domain.entities import Customer
repo.save(Customer(
    customer_id=str(customer_id),
    customer_name=client_name,
    order_type=OrderType.X,
    billing_type='agency',
    separation_customer=separation[0],
    separation_event=separation[1],
    separation_order=separation[2],
))
```

### 12. Never use `%-m` / `%-d` in strftime — Linux-only, crashes on Windows

**Session:** ACM parser (2026-06-11)

The `%-m` and `%-d` strftime directives are **Linux/macOS only**. On Windows they raise `ValueError`.

**Wrong:** `f"{d.strftime('%-m/%-d/%y')}"`
**Correct:** `f"{d.month}/{d.day}/{d.strftime('%y')}"`

Use `.month`, `.day`, `.year` integer attributes directly.

### 13. `billing_type` must be read from the customer DB record, never hardcoded

**Session:** ACM parser (2026-06-11)

The customer DB record stores `cust.billing_type` (`"agency"` or `"direct"`). **Never hardcode** it in a gather or automation function — the customer record is the source of truth.

**Pattern in gather:**
```python
billing_type = cust.billing_type or 'direct'   # read from DB
```

### 14. Confirm the start date when the order starts tomorrow or earlier

**Session:** Start-date sanity check (2026-06-15)

Every new parser must check the order's flight start date during `gather_*_inputs()`. If the earliest start date is **tomorrow or earlier**, prompt the user to confirm before processing continues. An order that starts today/past usually means late IO, mis-parsed date, or backfill that needs special handling.

**How to apply:**
```python
from datetime import date, timedelta

if earliest_start <= date.today() + timedelta(days=1):
    print(f"  ⚠ This order starts {earliest_start.month}/{earliest_start.day}/{earliest_start.strftime('%y')} "
          f"(today is {date.today().month}/{date.today().day}/{date.today().strftime('%y')}).")
    raw = input(f"  Confirm start date [{earliest_start.month}/{earliest_start.day}/{earliest_start.strftime('%y')}]: ").strip()
    if raw and raw.lower() not in ('y', 'yes'):
        earliest_start = _parse_user_date(raw)
```

**Critical:** The override must reach the LINE dates, not just the contract header. Keep the original parsed start, and shift any range that begins on the original earliest start to the overridden date:
```python
date_from = _parse_date(rng['start_date'])
if original_start and override_start and override_start != original_start and date_from == original_start:
    date_from = override_start
```

### 15. Agency parsers: agency ≠ customer — hardcode the agency, look up the customer, let ANAGRAF win

**Session:** Brentan Media Services parser (2026-06-15)

For an **agency parser** (one media agency placing orders for many different advertisers), the **agency** and the **customer/advertiser** are two distinct ANAGRAF records.

- **Customer / advertiser** = who the campaign is for (ANAGRAF customer ID)
- **Agency** = the buyer placing the order (hardcoded in `AGENCY_IDS` in `etere_direct_client.py`)

**The rule:** *Always query ANAGRAF for the client, and if ANAGRAF returns an agency for that client, use it.* The hardcoded agency ID is only a fallback for rare clients with no agency linked.

**How to apply:**
```python
client.create_contract_header(
    code=..., description=..., customer_id=int(customer_id),
    agency_id=AGENCY_IDS["BRENTAN"],   # fallback only
    lookup_customer_defaults=True,     # always query ANAGRAF for the client
    contract_date=..., contract_end_date=..., billing_type=billing_type, allow_rename=True,
)
```

The gather function looks up / prompts for the **customer name only**, never the agency.

### 16. The advertiser/client name may live in the FILENAME, not the workbook

**Session:** Brentan Media Services parser (2026-06-15)

Some proposal workbooks carry only the **agency** in their cells; the **advertiser** appears only in the file name, e.g. `Crossings TV CA Conservation Corps_Brentan Media_2026.xlsx`. Extract it from the filename and let the user confirm/override it in `gather_*_inputs()`:

```python
m = re.search(r'crossings\s+tv\s+(.+?)\s*_\s*brentan', Path(path).stem, re.IGNORECASE)
client = m.group(1).strip() if m else ""
# in gather: raw = input(f"  Customer / advertiser name [{client}]: ").strip(); client = raw or client
```

### 17. Stop grid parsing at the totals/"Summary" section — don't rely on a market-name skip-set

**Session:** Brentan Media Services parser (2026-06-15)

Multi-market proposal grids end with a **"Summary of investment"** block. These rows can look like data rows but are totals/added-value notes.

**Rule:** `break` out of the row loop when you hit the summary header (`cell.lower() == 'summary of investment'`). Everything below it is never airtime lines. Always verify parsed totals reconcile against the order's own summary footer before shipping.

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

## `parse_day_bits` (DirectDB) and `_select_days` (Selenium) Must Stay in Sync

**Session:** Admerasia DirectDB conversion (2026-06-08)

**Rule:** Two day-parsing implementations must stay in sync:
- `EtereClient._select_days()` — Selenium path (etere_client.py). The **original** reference.
- `parse_day_bits()` — DirectDB path (etere_direct_client.py). Must support **all the same aliases**.

**How to apply:**
1. Any time you add a day alias to `_select_days`, also add it to `_TOKEN_MAP` and `_TOKEN_TO_INDEX` in `etere_direct_client.py`.
2. When you convert a parser to DirectDB, print the `days` string each line will pass to `add_contract_line` and confirm `parse_day_bits` produces at least one `True` flag. A line where all flags are False will silently enter but never schedule.
3. The canonical full alias set is in `_select_days` — treat it as the source of truth.

**Known full single-char set:** M=Monday, T=Tuesday, W=Wednesday, R=Thursday, F=Friday, S=Saturday, U=Sunday.

### `parse_day_bits` comma branch must expand range segments, not just single tokens

**Session:** WorldLink contract 2899 — "M-F,Su" entered Sunday only (2026-06-25)

**Bug:** A mixed pattern like `"M-F,Su"` failed the whole-string range `fullmatch` (the comma breaks it), fell into the comma-list branch, split into `["M-F", "SU"]`, and ran `_TOKEN_MAP.get("M-F")` → `None`. Only `SU` survived → Sunday-only line. Block auto-load then loaded only Sunday blocks, so the M–F airtime silently never scheduled.

**Fix:** Treat each comma segment uniformly — it may itself be a range *or* a single token. `parse_day_bits` now splits on commas and runs `_apply_day_segment()` (range-aware) on each piece. Handles `"M-F,Su"`, `"M-F,Sa-Su"`, pure ranges, and pure token lists with one code path.

**Why not delegate to `day_utils.tokenize`?** Tempting (it's the richer parser the Selenium path uses), but `day_utils` is **case-sensitive** and relies on mixed case to tokenize concatenated forms (`"MTuWThF"` → `M,Tu,W,Th,F`). `parse_day_bits` uppercases its input, and uppercase `"TU"` would greedily tokenize as `T`+`U` = Tuesday+**Sunday**. The two parsers have incompatible case contracts — keep `parse_day_bits` self-contained with its uppercase `_TOKEN_MAP`.

---

## Language-Targeted Traffic Instructions Must Use Day/Time Window Filters — Never Line Description Matching

**Session:** RPM Thunder Valley (2026-06-02)

**Rule:** Any traffic instruction format that assigns spots per language (Cantonese, Mandarin, Vietnamese, etc.) must use `_CTV_LANG_WINDOWS` (or `_DAL_LANG_WINDOWS` for The Asian Channel) time-window filters. Never attempt to detect language by matching against contract line descriptions.

**Why:** Line descriptions are free-text and change. Time windows are the ground truth: a spot that airs Monday 19:00–20:00 is Cantonese because that's what Crossings TV programs in that slot.

---

## Cache-Bust EVERY Static Asset You Change, Not Just app.js — and `.hidden` Only Works Where a Rule Defines It

**Session:** Backwrite Phase 4 contact modal (2026-07-13)

**Rule:** `index.html` versions its assets with `?v=YYYYMMDD` query strings so the browser refetches after a deploy (Lee runs on the Jumpbox behind pull+restart; without the bump the browser serves stale files). It's easy to bump **only `app.js`** and forget the CSS/other links. Symptom seen live: a modal whose *box* was styled (old cached `.detail-*` rules present) but whose *new fields* were completely unstyled — because `app.css` had no `?v=` and the browser never loaded the new `.bwc-*` rules. Looked like "the CSS is broken" for two rounds; it was pure caching.

**How to apply:**
1. When you edit `app.css` (or any linked static asset), bump its `?v=` in `index.html` in the SAME change as the JS bump. Keep the version tag consistent across the assets you touched.
2. If new markup renders with browser-default styling but the surrounding chrome is fine, suspect a stale cached stylesheet before suspecting your CSS.

**Related gotcha (same session):** there is **no global `.hidden { display:none }`** in `app.css` — `.hidden` is defined per-component (`.detail-overlay.hidden`, `.detail-error.hidden`, …). A new element given `class="... hidden"` will NOT hide unless you add its own `#id.hidden { display:none }` rule. The Phase 4 form stayed visible in the error path for exactly this reason until `.bwc-form.hidden` was added.

---

## Showing/Hiding `<tr>` Elements in JavaScript Requires `display='table-row'`

**Session:** Make Goods (2026-05-29)

**Rule:** To show a `<tr>` that has `display: none` in CSS, set `element.style.display = 'table-row'` explicitly. Setting it to `''` only works if the element has no CSS rule hiding it.

```js
// Wrong — reverts to CSS display:none
row.style.display = '';

// Correct
row.style.display = 'table-row';
```

For `<div>`, use `'block'` or `'flex'`.

---

## Etere Blacklist — Complete Reference

**Sessions:** Missing Materials blacklist button (2026-05-29) + Make Goods reconciliation (2026-05-29)

### The Accounting Formula

For any contract line, at all times:

```
N_PASSAGGI  =  trafficPalinse rows  +  TSL.PassageMiss
(ordered)       (placed/aired)          (blacklisted)
```

If `trafficPalinse + TSL.PassageMiss < N_PASSAGGI`, there are **orphaned deletions** — spots that were removed from the schedule but whose blacklist count was never written.

**Source of truth:** `trafficPalinse` (not TPALINSE, not N_PASSAGGI).

### How to Blacklist a Spot (one spot per call)

```sql
-- Step 1: delete from schedule
DELETE FROM trafficPalinse WHERE id_tpalinse = %s
DELETE FROM TPALINSE        WHERE ID_TPALINSE = %s

-- Step 2a: first blacklist on this line → INSERT
INSERT INTO Traffic_ScheduleList (
    ID_ContrattiRighe, BlackList, PassageMiss,
    ID_TRAFFICPALINSE, Date, ToDate,
    Notes, Operator,
    ID_FILMATI, ID_FILMATI_TAIL, ID_FILMATI_MIDDLE,
    ID_FATTURAEMITTENTE, Split
) VALUES (%s, 1, 1, %s, %s, %s, %s, %s, -1, -1, -1, 0, 0)

-- Step 2b: subsequent blacklist on same line → INCREMENT (never skip)
UPDATE Traffic_ScheduleList
SET PassageMiss = PassageMiss + 1
WHERE ID_ContrattiRighe = %s AND BlackList > 0
```

**Critical rules:**
- `ID_TRAFFICPALINSE` = `trafficPalinse.id_trafficPalinse` of the deleted row
- `Date` / `ToDate` = **always** `CONTRATTIRIGHE.DATA_INIZIO` / `DATA_FINE` — **never leave NULL**
- INSERT on first occurrence; `PassageMiss + 1` on every subsequent spot for that line (never skip)
- If `Date`/`ToDate` are NULL, that blacklisted spot is invisible in every date-range query

### What NOT to Do

- ❌ `LIVELLO=666` alone — Etere counts 666 rows AND TSL separately → doubles blacklist count
- ❌ TSL-only (leaving LIVELLO=0) → trafficPalinse count stays high, placed + blacklisted > N_PASSAGGI
- ❌ Skipping TSL write if entry already exists → orphaned deletions
- ❌ Leaving TSL Date/ToDate NULL → spot disappears from all date range reports

---

## Every Traffic Assignment Must Populate CONTRATTIFILMATI (the "Rotate with the following assets" pool)

**Session:** Tatari/MA Woof/Pholicious fix (2026-05-28)

**Rule:** Any code that assigns traffic (via `auto-assign`, `assign`, or `assign-spots`) **must** ensure `CONTRATTIFILMATI` is populated for every assigned line. Two requirements:

1. **`MaterialAddToAssetListC`** — the Etere HTTP call that registers filmati in the contract pool. Must be called for each filmati not yet in the pool for the specific lines being assigned. Endpoint: `POST /Sales/MaterialAddToAssetListC` with `{"idFilmatiList": [fid], "idct": contract_id}`.

2. **`CONTRATTIFILMATI` rows** — one row per `(ID_CONTRATTIRIGHE, ID_FILMATI)` with `PERCROTATION = 0`. Use DELETE+INSERT (not UPDATE+INSERT-if-rowcount) so new lines still get their rows. **Do NOT calculate or set PERCROTATION** — actual rotation percentages are set separately. The pool rows just need to exist.

3. **Cleanup DELETE must EXCLUDE assigned lines.** The cleanup that removes rows for non-assigned lines MUST include `AND ID_CONTRATTIRIGHE NOT IN ({assigned_line_ids})` — otherwise it deletes the rows just inserted.

**Mandatory checklist:** Before shipping any new traffic instruction format, verify:
1. The assignment path calls `MaterialAddToAssetListC` for each filmati being registered.
2. `CONTRATTIFILMATI` rows are written for every `(ID_CONTRATTIRIGHE, ID_FILMATI)` pair on assigned lines.

---

## Direct DB Entry Must Always Pass `booking_code` Explicitly

**Session:** iGraphix + WorldLink BNS fix (2026-05-28)

**Rule:** Any direct DB automation call to `add_contract_line()` must always pass `booking_code` explicitly:
```python
booking_code=10 if is_bonus else 2
```

Never rely on `is_bonus=True` to set the booking code automatically.

---

## Bonus / Added-Value Is ALWAYS Rotation — Even When a Caller Passes `scheduling_type`

**Session:** WorldLink AATV BNS-as-Priority fix (2026-06-25)

**Rule:** A BNS (bonus) or AV line must schedule as **Rotation (PRENOTAZIONE=1)**, never Priority — unless it's position-locked (bookend/billboard/bottom). This is enforced centrally in `add_contract_line()` and **overrides any explicit `scheduling_type` the caller passes.**

**What happened:** `worldlink_automation.py` passes `scheduling_type=0` (Priority) on *every* line. `add_contract_line` used to honor an explicit `scheduling_type` verbatim (`if scheduling_type is not None: prenotazione = scheduling_type`), which **bypassed** the bonus→Rotation rule — so all 69 bonus lines across 11 contracts entered as Priority and couldn't be scheduled as intended.

**How to apply:**
1. In `add_contract_line`, the bonus/AV rule is checked **before** the caller's `scheduling_type`:
   ```python
   _is_position_locked = is_bookend or is_billboard or is_bottom
   if (is_bonus or is_added_value) and not _is_position_locked:
       prenotazione = 1            # system rule — wins over scheduling_type
   elif scheduling_type is not None:
       prenotazione = scheduling_type
   ...
   ```
2. Paid lines still honor the caller's `scheduling_type` (WorldLink paid stays Priority).
3. To repair already-entered bonus lines: `UPDATE CONTRATTIRIGHE SET PRENOTAZIONE=1 WHERE ID_BOOKINGCODE=10 AND CONTROLLACAPOFILA=0 AND CONTROLLAFINEFILA=0 AND PRENOTAZIONE<>1` (scoped to the affected contracts). capofila/finefila already 0 and priorita 500, so flipping PRENOTAZIONE alone is the complete Priority→Rotation transition.

---

## EtereDirectClient SP Calls Must Use `self._ph`, Not Hardcoded `?`

**Session:** Trade entry direct DB write (2026-05-21)

**Rule:** Any SQL string in `etere_direct_client.py` that contains `?` placeholders must be executed as `cursor.execute(sql.replace('?', self._ph), params)`. Never hardcode `?` and call `.execute(sql, params)` directly — it will break on pymssql connections (which require `%s`).

**Applies to:** Both SP calls in `etere_direct_client.py` (header + line inserts), and any future SP calls added to the file.

---

## Month-Only Orders Must Use Rotation Scheduling; Week-Column Orders Stay Default

**Session:** Universal rule (2026-05-14)

**Rule:** Scheduling type is determined by how the IO/order is structured:

- **Week columns present** (order lists spots per week) → leave scheduling type at default (Priority, type 0). Pass `spots_per_week > 0` to `add_contract_line()`.
- **Month column only** (no weekly breakdown, just a total per month) → **Rotation** (type 1). Pass `spots_per_week=0` with the full-month date range.

`EtereClient.add_contract_line()` enforces this automatically: any line where `spots_per_week == 0` AND the flight is longer than 7 days is flagged `_is_monthly = True` and Rotation is selected. **No extra flag needed from the automation.**

---

## All Parsers Must Set `rates_are_net` on Their Order Object

**Session:** Backwrite gross-up automation (2026-04-17)

**Rule:** Every parser's order dataclass must carry a `rates_are_net: bool` field.

- `False` (default) — rates in the IO are Gross; no gross-up needed
- `True` — rates in the IO are Net; backwrite will auto-gross-up by dividing by `(1 - agency_fee)`

**How to apply:** When writing a new parser, add `rates_are_net: bool = False` to the order dataclass. If the format is always net, set it `True`. If it depends on a column header, detect it: `bool(re.search(r'\bNet\b', header) and not re.search(r'\bGross\b', header))`.

---

## Master Market Is Always NYC — Never Override It in Agency Automations

**Session:** SCWA implementation (2026-03-26)

**Rule:** Master market is set ONCE by `EtereSession` before any automation runs. Agency automation files must NEVER call `etere.set_master_market()` — doing so fires a second market-selection and can set the wrong market.

**Universal defaults:**
- Master market = **NYC** for ALL orders — Crossings TV and any other agency
- Master market = **DAL** only for WorldLink / The Asian Channel

When writing a new agency automation, do NOT include a `set_master_market` call. The session handles it. The line-level `market` argument to `add_contract_line()` is separate and correct to set per line.

---

## "Sloppy" Is the User's Judgment, Not a Rule Specification — Ask What They Saw

**Session:** Fill & Finish, MMT 14:00 (2026-08-28) — Lee: "let's not assume that's what I was referring to"

**Rule:** Lee said MC "sometimes does a sloppy job" on a show; I inferred the defect
(same PI file twice in the hour) from what *I* found in the data and proposed a rule
for it. Lee's actual rule was different and narrower: the same file twice in a show is
FINE; only a :30 and :60 of one campaign in the SAME BREAK is wrong. Had I built the
inferred rule, Finish would have "fixed" behaviour he wants (scarce :30s recycling).

**How to apply:** when a user calls something wrong without naming the defect, list what
you see and ask which item they mean before proposing a rule — never promote your own
diagnosis to their intent. Related: [[fill-and-finish]] rotation rules.

---

## WorldLink Lines Are ALWAYS Rotation — Priority First-Fit Stacks Them Into the First Eligible Show

**Session:** Lee, 2026-09-07 ("change Worldlink from here on out. All lines are rotation")

**Rule:** `worldlink_automation.py` passed `scheduling_type=0` (Priority) on every line at three
call sites. Etere's Priority scheduler is first-fit: at the start of a month/week every WL spot
landed in the first eligible show, the show filled with wide-window (M-Su, 6a-12m) spots that
could air anywhere, and later orders for that show did not place until master control moved
them by hand. `add_contract_line`'s own default already picks Rotation for any window >2h; the
explicit 0 was the only thing suppressing it. Now `WL_SCHEDULING_TYPE = 1` at all three sites,
paid and bonus, CTV and DAL — a deliberate exception to the "week columns → Priority" default.

**How to apply:**
1. New WL orders only: flipping PRENOTAZIONE on an entered line does not move placed spots.
   Clogged shows stay clogged until something reschedules them (the Spot Relocator plan,
   `tasks/spot-relocator.md`).
2. `tests/unit/test_worldlink_scheduling_type.py` pins every WL `add_contract_line` call to
   `scheduling_type=1` and asserts no `scheduling_type=0` remains in the module.
3. Check the effect on the next WL month: compare per-show fill of WL spots against the prior
   month (bonus lines have been Rotation since 6/25, so they are the before/after control).

---

## A Post-Push Deploy Hook Races GitHub Replication — Verify the Pulled HEAD IS the Pushed Commit

**Session:** WorldLink Rotation deploy (2026-09-07)

**Rule:** `post_push.sh` fired the instant `git push` returned; the Windows pull and the Jumpbox
pull both answered "Already up to date" at the OLD commit (GitHub had not yet served the new
one), the script saw two clean exits and stamped the new commit as deployed. The next manual
run said "already deployed" while nothing had moved. "The pull exited 0" is not "the host has
the code" — same family as the Finish/DAL rule: a verify must read back the value it meant to
write (here: `rev-parse HEAD == pushed head`), not a proxy for it.

**How to apply:**
1. `post_push.sh` now waits (≤30 s) until `git ls-remote origin main` shows the pushed commit,
   then requires the Windows checkout's HEAD and the Jumpbox `--- after:` line to equal it,
   retrying the Windows pull; a mismatch exits 2 and the state file does not advance.
2. If a deploy looks done but a host is behind: `echo <previous-hash> > .git/last-deployed`
   and rerun `scripts/deploy/post_push.sh`.
3. When `git push` itself hangs: probe with `/dev/tcp/github.com/22`; if open, retry with
   `GIT_SSH_COMMAND="ssh -o ConnectTimeout=20 -o ServerAliveInterval=10"` — that is what
   got the WL push through after four plain attempts timed out.

---

## A Naming Convention Is the User's Call — Offer the Options, Don't Plan One In

**Session:** Lee, Polaris / Affordable Santa Clara reader (2026-09-28)

**Rule:** I put "code `<prefix> <yymmdd>`, description `<prefix> <dates>`" into the plan as a
settled item because six Prop C contracts had that shape. Lee: "No, let's figure something
else for default code and description." Asked with three concrete previews (house agency
convention / weekly start date / stored template) he picked one in a single reply — and it was
the shape I had inferred. The inference was fine; presenting it as decided was the mistake.

**How to apply:** anything an operator TYPES per contract (code, description, R32 comment) is
a preference, not a derivation — same family as the 9/24 "chosen values vs structural" lesson.
List the candidates with a rendered example of each and let the user pick before it enters a
plan; one question with previews costs less than one "no".

---

## A Parser With No Test Parses a Changed Layout to ZERO Rows — and Zero Rows Rendered as a Card Is a Silent Failure

**Session:** Lee, Lexus September traffic on the 2610 contracts — "the parser assigned 0 spots per contract" (2026-09-28)

**Rule:** IW Group's traffic sheets switched from `8/5/26` to `09/11/2026`. `lexus_traffic_parser`
had no fixture and no test; its date regex silently rejected every ISCI row, the parse route
returned `periods: []`, the card rendered with a contract search and an Assign button, and the
toast said "Done — 0 periods assigned". Lee assigned 21 spots by hand and asked three days
later why. I first read the batch-identical LASTUPDATEs as the tool's work and explained the
per-flight design; he corrected me: the tool did nothing.

**How to apply:**
1. Every parser gets the real document as a fixture the day it ships, with the row count
   pinned — a regex that matches nothing is indistinguishable from an empty document.
2. A traffic sheet that parses to zero rows is an ERROR item (`items.append({... "error"})`),
   never an empty card; the page already alerts on `i.error`.
3. Dates accept 2- and 4-digit years (`_DATE`); a vendor can flip formats between months.
4. Before explaining a "0 assigned" report as design, run the parser on the exact file and
   count rows. The DB timestamps told me WHEN, not WHO — Etere's line-level assign also writes
   a whole line's spots in one statement.
5. Same day, same sheets: IW Group's file names and row labels disagree (`SFO_HINGLISH.pdf`
   rows say "Vietnamese", `_ENG_`/`_VT_` in the title is the truth); the card routes by the
   contract the user picks, so no misassignment, but tell the agency.

---

## A Column Named `separation_event` Held the ORDER Interval — a Tuple Convention Inherited From a Vendor Bug Outlives the Bug; Make Columns Literal and Pin It Structurally

**Session:** Lee, IW CCA separation 10/15/0 (2026-10-06)

**Rule:** Twenty-six gathers read the customer row as `(separation_customer, separation_event,
separation_order)` and every writer stored `separation_event=sep[1]`, while `add_contract_line`,
the orchestrator prompt, the Customers page, WorldLink, Admerasia and Polaris all treat the tuple
as `(customer, ORDER, event)`. The two conventions cancelled inside one gather, so lines entered
correctly for a year — but the Customers page showed Covered CA as 10/0/15 for an order interval
of 15, and the one row I wrote by hand that morning was swapped. Lee: the old Etere web line form
had Order and Event swapped; the (customer, event, order) tuple was built to match that bug, Etere
fixed the form, and we now bypass it entirely — the columns must mean what they say.

**How to apply:**
1. One tuple order everywhere: `(customer, order, event)`; a column named X holds X. The
   `Customer.get_separation_intervals()` docstring and `tests/unit/test_separation_columns.py`
   (regex over every `*_automation.py` for a swapped reader/writer, plus a self-test that the
   regexes catch the old shape) pin it; the test found a trailing-comma site my sweep missed.
2. Before flipping a column's meaning, use the customer's own Etere lines as the oracle
   (`INTERVALLO` = order, `INTERV_CONTRATTO` = event, 17982 frames = 10 min) to decide which rows
   were written by the swapped path. Here: only Covered CA 386 needed swapping; the WorldLink,
   Admerasia and opAD rows were already literal; RPM Muckleshoot's table (order 15) disagrees with
   its placed lines (event 15) and was left for Lee to call.
3. A mechanical sweep over N files is verified by the structural test, not by the diff summary —
   `uniq -c` on the changed lines showed 31 clean swaps and still hid the 32nd.

---

## A Rule Stated in Prose Has More Than One Rendering — Ask the User to Rewrite the Example List, Not to Confirm Mine

**Session:** Lee, Lexus spot renaming (2026-10-13)

**Rule:** Lee described his serial rule in a paragraph ("same name in the title gets the same
number … add -NY or -SF"). I rendered it twice, each time as "one serial per title across
markets", and asked him to confirm three edge cases. He instead rewrote the twelve lines
himself, and the rule was "one serial per title AND agency tag" (LEA-4 vs LWA-5 differ, the
:15/:30/V cuts under one tag share). Every September row in the pool already followed that
rule; I had read July's odd batch as the precedent.

**How to apply:**
1. When a user states a naming or grouping rule in prose, hand back the concrete list and
   invite them to EDIT it, rather than asking yes/no questions about my paraphrase — their
   edits encode the rule exactly, in one round.
2. Before calling a pattern "the precedent", test it against EVERY prior batch; the rule
   that fits all of them (Sept and SSE here) beats the one that fits the first batch seen.
3. Record the final rendering (the user's own list) in memory, not my reading of it.

## "Replace X With Y" Means X Leaves — Do Not Design Y Around Keeping X Alive, and Let the User Free a Shared Resource Their Own Way

**Session:** Lee, Phoenix TV SRT recorder on VIDEO-02 (2026-10-14)

**Rule:** Lee asked to record Phoenix's SRT feed with ffmpeg "instead of" the Datavideo -> SDI ->
Etere Memory chain. From my first reply I kept the old chain in the plan as the backup, and when
Phoenix's listener turned out to accept one caller I designed VIDEO-02 to relay the stream back to
the Datavideo so Memory could keep running. Lee: "no no no … I don't want the datavideo in play
anymore." A replacement is a replacement; preserving the old path was my assumption, never his
request, and it cost a round of design he had to veto. Second defect the same hour: my "pause the
Datavideo" test was a 3-minute retry loop that depended on Lee unplugging a cable at the same
moment; he was reading my other request and never did, so the loop proved nothing. His own method
(point the Datavideo at our NYC Haivision feed) freed the slot cleanly and VIDEO-02 connected on
the first try.

**How to apply:**
1. When the user says "do it with Y instead", ask in one line whether X stays as a fallback
   BEFORE building anything that keeps X fed. Default to X leaving.
2. A test that needs the user to act at the same instant as a timed command is a coordination
   bug, not a test. Either make the user's step the whole gate ("tell me when it is off, then I
   run") or find a way to put the resource in a known state that does not need timing.
3. "Connection refused in 3 s from the same public IP as the working client, no passphrase" is
   the single-caller signature for an SRT listener; the discriminator is to move the existing
   client off and retry, not to try more source addresses (two egress lines, 30 attempts, all
   wasted).

## A Recorder That Remuxes Erases the Evidence of Loss — Measure Packet Loss Where It Happens (the SRT log), Not in the File It Produced; and a 0-Byte Warning Log at Deploy Time Proves Nothing

**Session:** Lee, "why on video02 are the files still showing as .ts" (2026-10-15)

**Rule:** Every hour since 03:00 stayed `.ts` because the mp4 muxer refused the AAC track (damaged ADTS
frames). I spent three runs testing remux flags on the file, then counted transport-stream continuity
errors in the `.ts` and got ZERO for three damaged hours — the recorder is `-c copy` mpegts -> mpegts,
so it writes fresh continuity counters and the lost packets leave no trace in its output. The loss was
in the relay's own stderr all along (`SRT ... RCV-DROPPED n packet(s) ... ++SUPPRESSED: k`, 269 packets
in three episodes), a log I had looked at once when it was 0 bytes at 05:28 and then treated as "no
errors". The v3 remux was verified at 02:33 on an hour recorded before the loss began (03:53); the
verification was honest and still told nothing about the failure mode that arrived ninety minutes later.
Lee's observation ("Memory's recordings off the relay all stutter") pointed at the relay, not the remux,
and arrived before I had the data.

**How to apply:**
1. When a file produced by a copy/remux stage looks damaged, measure at the INPUT of that stage: the
   receiver's own counters (SRT RCV-DROPPED, the demuxer's `Packet corrupt` warnings), never a scan of
   the output file — a remux normalises exactly the fields a loss would show in.
2. A warning-level log that is empty at deploy time is "nothing has gone wrong YET". Re-read every
   process's stderr when the first symptom appears, before testing fixes on the symptom.
3. The user's symptom from a SECOND consumer of the same stream (the Datavideo stuttering) is the
   discriminator between "my remux is wrong" and "the input is damaged" — ask for / use it first.
4. A transport fix (SRT latency 2 s -> 8 s) and a tolerance fix (AAC copy -> AC-3 fallback, hourly
   retry instead of every-minute) ship together, in one restart; the fallback must LOG which path it
   took (`audio: ac3 copy`) so the transport problem stays visible after the files look fine.
5. The auto-mode classifier refuses to pass a password through SSM, and refuses a base64 script blob
   as a secret: send scripts as plain-text here-strings, and design the integration without a stored
   credential (a task in the user's session) when the user offers one in chat; document the
   credential route for the user to run by hand.

## A Relay That "Copies" Through a Demuxer Is Not a Copy — Pass Bytes, Not Packets, to a Decoder You Do Not Control; and Exercise the RESTART Path Before Calling a Supervisor Done

**Session:** Lee, Phoenix SRT relay to the Datavideo — black, then frozen, then black (2026-10-15)

**Rule:** `ffmpeg -c copy` from SRT to UDP still demuxes and remuxes: the h264 parser split each
interlaced frame into two field packets and invented a PTS for the second (Phoenix sends it with
none), and the Datavideo's Pi hardware decoder froze on it while every desktop decoder shrugged.
Two more remux variants (`+noparse+nofillin`) only changed the failure mode. The fix that worked
first time was to stop interpreting the stream at all: read the SRT payload as opaque 1316-byte
blocks (`-f rawvideo -video_size 1316x1`) and write them verbatim (MD5-identical on a 93 MB file).
Second defect in the same script, caught only by reading status.json: PowerShell variables are
case-insensitive, so `$relay = Start-Relay` overwrote `$Relay` (the URL) and the first automatic
relay restart would have launched ffmpeg with a Process object as its UDP target. First start was
fine; the supervisor's whole purpose is the second start.

**How to apply:**
1. When a downstream device decoded the ORIGINAL stream fine, the relay must deliver the original
   bytes; prove it with a hash of a pass-through, not with "ffprobe says it's valid". Offline tests
   on files that already went through the suspect remux prove nothing (my "noparse" test did).
2. A supervisor script is tested by killing its child and watching it come back, in a scratch run,
   before it goes live. In PowerShell never reuse a name across cases (`$Relay`/`$relay`).
3. When the user says "picture is black" → "frozen" → "black", stop iterating muxer flags: three
   different failure shapes from one decoder is the signature of "the stream is wrong for it", and
   the byte-exact path is one experiment, not ten.
4. **Recurrence (thumb.ps1, 2026-10-18):** `$Meta` (the live.json path) and `$script:meta` (the
   status hashtable) were ONE variable, so every status write since 10/15 landed in
   `C:\Windows\System32\System.Collections.Hashtable`; nobody noticed because the HTTP side
   serves the in-memory copy. Found only because the audio-meter deploy printed "live.json" and
   got nothing. The 10/15 lesson was written the same night the file was; a rule in prose did
   not reach it. Now pinned: `tests/unit/test_video02_ps1_names.py` reads every recorder
   script and fails on two spellings of one name (case-folded), and on an automatic variable
   used as a parameter. Second trap the same deploy: PowerShell 5.1's
   `ConvertTo-Json -InputObject @($list)` fails with "Argument types do not match"; pass the
   List itself (`-InputObject $list`), which also keeps a one-element list a JSON array.

## A Column With a Twin Was Read Raw on ONE Page — `ORA_FINE` Can Hold the Start Again; the Form Shows `ORA_FINEF`

**Session:** Lee, Make Goods "times showing 19:00 - 19:00, that's not how the lines are in the contract" (2026-10-16)

**Rule:** `CONTRATTIRIGHE` has two time pairs, like the DATESTART/DATEEND twin of 9/30:
`ORA_INIZIOF/ORA_FINEF` is what the line form shows and `loadBlock()` uses; `ORA_FINE` holds
the start again on ~5% of lines (292 of 5,544 recent; 3179 lines 86100/86104/86105). The
direct client had the note since the block loader was written, and every other consumer
(traffic filters, backwrite, line catalog) reads `COALESCE(ORA_FINEF, ORA_FINE)`. The Make Goods
query alone read raw `ORA_FINE`, so the page showed a zero-width window AND prefilled the Apply
form with it; no MG line had been written that way yet (zero-window lines since id 70000: 0).

**How to apply:**
1. When a table has a `<col>` / `<col>F` (or `DATA_*` / `DATE*`) twin, grep every reader of the
   raw name the day the twin is learned: `grep -n "cr\.ORA_FINE\b" src/ | grep -v COALESCE`
   listed this page in one line. A note in the client is not applied to its consumers.
2. A page that PREFILLS a write form from a read is a write path: the display bug is one
   click from a wrong line. Check what the Apply/Save body carries before calling it cosmetic.
3. `tests/unit/test_make_goods_time_columns.py` pins the COALESCE on the F pair and refuses a
   raw `cr.ORA_FINE` in the select list.

## A Liveness Rule Keyed on Elapsed Time Fires During the Very Gap It Should Survive — "Closed" Is a Structural Fact (Next Segment Exists / Process Dead), Never a Timestamp Age

**Session:** Lee, Phoenix SRT team feedback (2026-10-16); found while probing the NAS for day folders

**Rule:** `record.ps1` treated a `.ts` "not written to for 90 s" as a closed hour and remuxed it.
The relay dropped seven times on 10/15; each reconnect paused writes for more than 90 s, so the
live hour was remuxed at 38 and 40 minutes, copied to the NAS under the full hour's name, and
replaced an hour later by the real remux (the log shows `Phoenix_20261015_1600.mp4` archived three
times at 1,410 / 1,457 / 2,219 MB). An editor pulling the file in between got a partial hour that
looked complete. Nobody reported it; it was in plain sight in a log I read for another reason.

**How to apply:**
1. A "finished / closed / done" test keys on a fact that cannot be true while the thing is still
   live: the muxer opened the NEXT file (clock-named, so the newest name is the live one), or the
   writing process has exited. Elapsed time since the last write is a stall signal, not a close
   signal; the stall guard already owns it.
2. When a vendor connection reconnects, every rule that keys on "quiet for N seconds" fires at
   once; grep the loop for `AddSeconds(-` / `AddMinutes(-` after any reconnect incident.
3. Read the archive/copy log for the same name appearing twice at different sizes; that is the
   signature of a partial that was later replaced, and the window between the two lines is
   when a consumer could have taken the bad copy.
4. Verify the fix on the restart you have to do anyway: after the swap the old hour's segment
   must remux within one loop and the new segment must stay untouched (2100 -> mp4 in 69 s,
   2120.ts live), which exercises both branches of the new rule.

## A Fallback Track Was Verified by Exit Code, Never by LISTENING — the AC-3 "Backup" Was Digital Silence, and 15 Hours Shipped Mute

**Session:** Lee / Maija, "no audio on most of the recordings from Phoenix TV" (2026-10-17)

**Rule:** On 10/15 the mp4 remux fell back to copying the stream's AC-3 track whenever the AAC
had a damaged frame, on the strength of "the AC-3 copied clean" (ffmpeg exit 0, full duration).
Nobody measured it. The AC-3 is -91 dB end to end (three whole hours and the live stream),
so every hour that took the fallback was silent: 14 of 24 on 10/16, every other hour on
10/17. The damage itself had moved: zero SRT packet loss since 8 s latency, but each of
Phoenix's ~10 reconnects a day joins the stream mid-frame, one torn ADTS frame makes mp4
refuse the whole AAC track, and the "ac3 copy" path took over. Same family as 9/14 ("validate
a rule against the AIRED oracle") and 10/15 ("a 0-byte warning log proves nothing"): a
success message on a write is not the thing the consumer needs. The source .ts for those 15
hours was deleted after the remux, so the audio is unrecoverable.

**How to apply:**
1. A media fallback is verified by the PROPERTY the consumer needs: run `volumedetect` (or
   look at the picture) on the fallback's output before calling it a fallback. "Copies clean"
   and "full duration" are container facts; silence satisfies both.
2. When a fix keeps a damaged primary and a fallback, log which path each hour took AND keep
   the fallback's output distinguishable at a glance (the `audio:` label in the recorder log
   was the only thing that made the 10/17 diagnosis a one-query job). Better: re-derive the
   good track (decode the damaged AAC with errors ignored, re-encode) rather than switch to
   a track whose content was never checked.
3. Reproduce the damage before testing a repair: a .ts spliced at two 188-byte boundaries
   reproduced "aac copy refuses the hour" exactly, and showed the re-encode keeps sound
   across the join, in one SSM command. Testing remux flags on undamaged files proves nothing.
4. Never name a PowerShell function parameter `$args` (third time: thumb.ps1 10/16, the
   damaged-sample test harness 10/17 ran every ffmpeg with an empty argument list).

## A PowerShell Wrapper Around a Native Command Is Tested on the REAL Stream — `&` + `2>&1` Turns Harmless stderr Into "Failure", and `$args` Is Not Yours to Name

**Session:** Lee / Maija, Phoenix confidence monitor first frame (2026-10-16)

**Rule:** `thumb.ps1` called ffmpeg with the call operator and `2>&1 | Out-String`; ffmpeg's
harmless mid-GOP "no frame!" lines came back as PowerShell error records, the one-line reason
regex matched the "+ $err = & $FFmpeg -loglevel error ..." position line, and every grab was
reported failed for twenty minutes while the tap was fine (and the output name `live.jpg.part`
gave ffmpeg no format to guess). My test harness then used `$args` as a parameter name, which
PowerShell reserves, so three tests ran with an empty argument list and printed "exit after
0 s". Same family as the 10/15 `$Relay`/`$relay` case-insensitivity trap.

**How to apply:**
1. Run a native tool from PowerShell with `Start-Process -PassThru -Wait -RedirectStandardError
   <file>` and judge by `$p.ExitCode` + the output file's size; read the stderr file for the
   reason. Never parse `2>&1` of a tool that writes warnings to stderr.
2. Give ffmpeg an explicit muxer (`-f image2 -update 1`) whenever the output name does not end
   in a media extension (temp `.part` files).
3. Never name a PowerShell parameter or variable `$args`, `$input`, `$error`, `$matches`, or
   any other automatic variable; a wrong name here fails silently with "0 s" runs.
4. The grab could only be tested once the tap existed; stage the service early, but the
   first REAL frame is the acceptance test. Look at the picture.

## A Stream Copy Carries the Source's Torn Join Into Every Container — and a Decoder Poisoned at a Join Fails for the REST of the File, So Compare Decoders by Thread Count, Not by Eye

**Session:** Maija/Jake via Lee, Phoenix_20261030_0800 "random black flashes in EDIUS from the middle to the end, VLC fine, HandBrake fixes it" (2026-10-30)

**Rule:** The hour had one Phoenix reconnect (08:12). The recorder kept writing the same .ts across
it, so the file carried a field cut off at slice 11 of 28, two P-fields of the NEW session that
reference pictures not in the file, then the first IDR; the remux (`-c copy`) wrote the same three
fields into the mp4 with their timestamps squashed. ffmpeg's decoder with frame threads then
reported "corrupt decoded frame" on every THIRD frame for the remaining 47 minutes (28,299 lines);
with `-threads 1` the only errors were at the join. The post-join stream is clean; the damage is
decoder STATE poisoned by the join, carried by whichever thread/context decoded the junk — which is
exactly what an editor's decoder showing black "from the middle onward" looks like. VLC conceals,
HandBrake decodes with libav error concealment and writes new frames, so both "fix" it. Lee's
proposed .ts backup would hold the same bytes. Established by: packet timeline (one +1/+1/+530
anomaly), odd field count, SPS/PPS identical, slice-header walk at the join, full decode with
per-frame timestamps, then the 1-vs-6-thread control.

**How to apply:**
1. A reconnect/restart never lands INSIDE a file: close the segment on relay exit, let a fresh
   recorder open the next file on its first keyframe (copy mode drops leading non-keyframes), and
   trim the cut segment to its last keyframe at remux (`Mark-CutTail`, `Last-KeyframeSeconds`,
   `-to`; `tests/unit/test_video02_recorder_reconnect_split.py`). One reconnect = one extra file.
2. "Plays fine in VLC" is not "the stream is fine": run a full decode with `showinfo` so every
   error has a timestamp, and when errors are periodic, rerun the window with `-threads 1`; a
   count that drops to the join alone is a poisoned-state signature, not stream damage.
3. `-ss` on an mp4 lands on the keyframe BEFORE the target when reordering is in play and keeps
   the skipped samples as discard-flagged pre-roll (still decoded by every player); verify the
   first packet's SIZE/flags against the packet list, and use `-noaccurate_seek -ss <a bit later>`
   to start exactly on the intended IDR. `-to`/`-t` on a stream copy compare DTS, not PTS.
4. The ffmpeg CLI's `trace_headers` at `-loglevel trace` on a 2 GB mp4 runs for 20+ minutes
   because the mov demuxer logs its whole index; cut a few seconds to annexb and parse the slice
   headers (first_mb, frame_num, field/bottom, idr_pic_id, poc) yourself — 28 slices per field,
   a truncated field shows as fewer.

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

## A Gather That Asks "Which Estimates" and a Processor That Asks It Again Are Two Owners of One Answer — the Handler Makes ONE Call With the Gathered Dict, and an Estimate With 0 Lines Refuses at the Gather

**Session:** Lee, TCAA Toyota Asian Cable 2027, 12 estimates — "I say yes, then it asks me the same set of questions for the next estimate" (2026-12-10)

**Rule:** `gather_tcaa_inputs` collected the selection, code prefix, description and separation;
`_process_tcaa_order` then called `process_tcaa_order` once PER estimate with that estimate's
code, and the automation (written for the pre-gather CLI) offered "process ALL estimates
together?" inside every call. A yes entered all twelve under the first estimate's code
(`TCAA Toyota 10111`, `...*` to eleven asterisks, contracts 3302-3313), asked separation a
second time (the gathered 10/0/0 was never passed), and the loop then started over for
estimate 2. Worse, the gather had printed `0 line(s)` for all twelve estimates and went on:
twelve empty contracts. Same family as 10/15 ("a renamed parameter was fixed at one handler")
and 10/26 ("run the gather the way the user will use it").

**How to apply:**
1. A value asked at the gather is passed to the processor (`pre_gathered_inputs`), and the
   processor asks nothing the dict answers (`tests/unit/test_tcaa_one_pass_gathered.py` makes
   `input()` raise). A handler never loops over a multi-item selection around a function that
   can itself process the whole selection.
2. A parse that yields an item with 0 lines is a parser miss: the gather refuses and names the
   item, and the processor refuses again. `0 line(s)` on a summary is a stop, not a row.
3. A question with nothing to decide (0 bonus lines, 0 South Asian lines) is not asked.
4. **Same order, the 0 lines:** the 2027 annual added an `Affil` column and put the show's
   name on the data row (`CRTV Chinese`). The grid header test was the literal
   `'Station Day DP Time Program'`, so every page returned `[]` with no error (the 8/7 DART
   "map columns by header label" and 6/24 "detect by content" lessons, seen in TCAA). The
   reader now finds the header by its labels, reads each row from the RIGHT (weeks, total,
   rate), raises on a row it cannot read, and reconciles every page against its own
   `Station Total` row (`tests/unit/test_tcaa_parser_layouts.py`; both layouts are fixtures,
   the 2026 parse is unchanged). The automation reads languages with `language_utils`, not the
   parser's copy of the function: a spelling fix ("Filopino") goes in the one the writer uses.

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

## A Line's Daily Cap Is Not a Ceiling the Scheduler Works Under; It Is the Rate It Places At — One Line Over a Flight at the Flight's Busiest Day Runs Dry Before the Order Ends

**Session:** Lee, Saeshe / Cache Creek 3326 — "max per day of 4 ... on the IO there is no line that ever orders 4 spots in a day" (2026-12-10)

**Rule:** The Saeshe planner wrote one paid line per daypart for the whole flight (M-F, 98 spots,
nine weeks) with max/day = the busiest single day anywhere (4, which was 2 + 2 from two creative
sections on one Thursday). Lee: "Etere scheduler is stupid. It will always schedule max per day
every single day until the line is fulfilled." Such a line is spent weeks before the flight ends,
and the IO's weekly counts (8 to 14) are held by nothing. Totals and money matched, so no
reconciliation saw it; the dry run printed `98 spots max 4/day` and I did not read it as a defect.

**How to apply:**
1. When an IO gives counts per week (or per day), the line unit is the WEEK: one line per week,
   joined with the next only when the cells are the same; cap = that line's own busiest day
   (`saeshe_automation.line_plan`, `test_every_week_holds_the_spots_the_io_orders_for_it`).
2. Check every planned line with `total / (cap x active days per week)`: when that is well under
   the line's weeks, the line runs dry early. `cap x days >= spots` proves a line CAN place, not
   that it places where the order wants.
3. Rows that are separate creatives are separate lines with the creative tag (C1, C2 ...) in the
   description: a sum of two creatives is where a cap nobody ordered comes from, and the tag is
   what the traffic step keys on.
