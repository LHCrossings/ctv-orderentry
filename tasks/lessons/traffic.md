# Lessons — Traffic (creatives, traffic sheets, language windows)

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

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

## Language-Targeted Traffic Instructions Must Use Day/Time Window Filters — Never Line Description Matching

**Session:** RPM Thunder Valley (2026-06-02)

**Rule:** Any traffic instruction format that assigns spots per language (Cantonese, Mandarin, Vietnamese, etc.) must use `_CTV_LANG_WINDOWS` (or `_DAL_LANG_WINDOWS` for The Asian Channel) time-window filters. Never attempt to detect language by matching against contract line descriptions.

**Why:** Line descriptions are free-text and change. Time windows are the ground truth: a spot that airs Monday 19:00–20:00 is Cantonese because that's what Crossings TV programs in that slot.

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

