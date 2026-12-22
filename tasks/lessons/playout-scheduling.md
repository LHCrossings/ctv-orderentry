# Lessons — Playout and scheduling (TPALINSE, Finish, Daily Programming, bindings, ghosts)

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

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

