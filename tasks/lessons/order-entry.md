# Lessons — Order entry (gathers, handlers, contract lines, scheduling types)

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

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
