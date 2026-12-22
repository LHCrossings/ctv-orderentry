# Lessons — Web app, SQL and tests

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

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

