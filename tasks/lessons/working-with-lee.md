# Lessons — Working with Lee (intent, go-aheads, shared files)

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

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

