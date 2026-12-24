# Undo a posted move, and the VIN check on arrivals — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Undo button on Lot Master posts that Lotso reverses exactly, and a last-4 VIN check (with a reasoned bypass) before Mark arrived posts.

**Architecture:** post-move gains an `undo` kind (validated against the original lot_moves row) and a `vin_check` field. Lotso diffs the sheet around every move it applies, keeps the before/after of changed cells per unit or stall for 48 h, and restores them on "Undo: …". The app adds the VIN step to Mark arrived and Undo/Undone to Move's change log.

**Tech Stack:** Supabase (Postgres, Deno edge function), Google Apps Script (Lotso), vanilla ES6 single-file app; node tests (post-move, Lotso mock), Playwright harness (app).

**Spec:** `docs/superpowers/specs/2026-12-18-undo-vin-check-design.md`

## Global Constraints
- Undo message: `Undo: <original message without its "(…, via Lot Master…)" tail> (<Name>, via Lot Master)`.
- Undo offered only when: the post is the latest Lot Master post for its unit (or, for occupy/free, its stall), `posted`, `sandbox`, under 24 h old, not itself an undo, not already undone; Service and Forklift roles; Sandbox on.
- Lotso keeps snapshots 48 h, latest per key (stock #, or e.g. `West 3`); restores only if every saved cell still holds what Lotso wrote; logs `undone: #3673` / `can't undo: #3673 changed since` / `nothing to undo: #3673`.
- VIN copy: prompt "Type the last 4 of the VIN from the unit"; mismatch "That doesn't match #S's VIN. Check the plate, or post without a match." Never show any VIN digits in this step.
- Bypass reasons and `vin_check` values: `hard_to_read` "VIN plate hard to read", `no_vin` "No VIN on file", `other` "Other" (note required, ≤ 60 chars); a match is `match`. Message note on bypass: `VIN not checked, plate hard to read` / `VIN not checked, no VIN on file` / `VIN not checked, <note>`.
- Undo never moves deals; nothing on the live sheet; no deploy, migration or push without Taylor's yes.
- App rules: targeted edits, handlers on `window`, theme tokens, one gold action, 44px targets, focus-trapped sheets.

## Review Focus
- Undo pressed twice fast → second must be refused by post-move (original already undone) — Task 2 test `undo_twice_refused`.
- A unit moved again after the post (by hand or a typed message) → Lotso refuses, sheet untouched — Task 3 test `changed_since_refused`.
- Lower-case / spaced VIN input ("8 077") → normalised before matching — Task 4 test `vin_input_normalised`.
- Unit with no VIN on file → straight to reasons with No VIN on file picked — Task 4 test `no_vin_on_file`.
- Undo of a stall post (customer rig) keyed by stall, not stock — Task 3 test `undo_customer_rig`, Task 5 test `undo_on_stall_post`.

---

### Task 1: Migration file
**Files:** Create `/home/claude/work/migrations-1218b.sql` (outside the repo; applied only with Taylor's yes).
- [ ] Write SQL: `move` check adds `'undo'`; `alter table lot_moves add column undo_of uuid references lot_moves(id)`, `add column vin_check text check (vin_check in ('match','hard_to_read','no_vin','other'))`; unique partial index `lot_moves_undo_once on lot_moves(undo_of) where undo_of is not null and posted`. `lot_moves_stock_needed` unchanged (undo of a stall post has no stock: extend to `move in ('occupy','free','undo')`).
- [ ] Check: `psql`-free review — every existing row satisfies the new checks (no existing `undo`/`vin_check` values). Record in ledger.

### Task 2: post-move v16
**Files:** Copy `/home/claude/work/post-move.v15.ts` → `post-move.v16.ts`; Test `/home/claude/work/pmtest/test_undo.mjs` (same loader as `test_text.mjs`, pointed at v16).
**Interfaces — Produces:** `export function undoBlock(orig, latestId, nowMs): string|null` (null = allowed; else the error text); `export function undoText(orig, who): string`; `checkBody` accepts `move:'undo'` with `undo_of` (uuid string) and no other fields required, and `vin_check` only on `arrived`; `messageFor` adds the bypass note for arrived.
- [ ] Tests (RED first): `undoText({text:'#3673 P-DIGM 395DS arrived (Taylor, via Lot Master)'},'Jake')==='Undo: #3673 P-DIGM 395DS arrived (Jake, via Lot Master)'`; same for `'West 3 occupied by a customer (Zach, via Lot Master: brakes)'` → `'Undo: West 3 occupied by a customer (Jake, via Lot Master)'`; `undoBlock` returns `'That move was already undone.'` when `orig.undone`, `'Only the latest move can be undone.'` when `latestId!==orig.id`, `'Too old to undo (24 hours).'` past 24 h, `"Undo works in the Sandbox only."` when `!orig.sandbox`, `"That post didn't go out."` when `!orig.posted`, `"An undo can't be undone."` when `orig.move==='undo'`, else null (test `undo_twice_refused` = the `undone` case); `checkBody({move:'undo',undo_of:'x'})==='Pick a move to undo.'` for a non-uuid; arrived with `vin_check:'hard_to_read'` → message `#3673 P-DIGM 395DS arrived (Jake, via Lot Master: VIN not checked, plate hard to read)`; `vin_check:'other', note:'scratched'` → `…: VIN not checked, scratched)`; `vin_check:'match'` → no note change; `vin_check` on a non-arrived move → `'VIN check is for arrivals only.'`; bad value → `'Pick a VIN reason.'`.
- [ ] In the handler: for undo, load the original row (`lot_moves?id=eq.<undo_of>`), the latest row for the same key (same `stock`, or same `area`+`stall` when stock is null; same `sandbox`; `posted`; excluding `move=undo`), and whether an undo row already exists for it (`undone`); apply `undoBlock`; text = `undoText`; insert with `undo_of`, copying stock/model/area/stall. Insert `vin_check` on arrived.
- [ ] Run `node pmtest/test_undo.mjs` and `node pmtest/test_text.mjs` (pointed at v16): all pass. Ledger.

### Task 3: Lotso snapshots and Undo
**Files:** Modify `/home/claude/work/lotso/Lotso.gs` (backup `Lotso.v6.gs` = current); Test `/home/claude/work/lotso/utest.js` (pattern of `btest.js`, `sbx3.xlsx`); extend `mock.js` only if PropertiesService/getBackgrounds are missing.
**Interfaces — Produces:** `undoKey_(move): string` (stock, or `West 3`), `snapshot_(sh): string[][]` (display values of the data range), `saveUndo_(key, text, before, after, bgBefore)`, `undo_(move): string` (log result); `parseMove_` returns `{kind:'undo', inner:<parsed move>}` for `/^undo:\s*/i`.
- [ ] Tests (RED first), using `say`/`A`/`log()`: arrive #3687 then `say('Undo: #3687 TRAN 131RDL arrived (T, via Lot Master)')` → `A('K71')` back to its OTW label, `log()==='undone: #3687'`; move #3474 to West 3 then undo → I40 empty and S39 back to `#3474 …`, P/beside cells restored; `changed_since_refused`: move to wash, then hand-edit the wash cell, then undo → `log()==="can't undo: #3474 changed since"` and nothing changed; `undo_customer_rig`: occupy West 1, undo → I44 empty, `log()==='undone: West 1'`; `say('Undo: #3500 … arrived (…)')` with no snapshot → `"nothing to undo: #3500"`; a second undo of the same → `nothing to undo`; snapshot older than 48 h (fake `at`) → `nothing to undo`; a pull that adds to the sold list (red background) is undone → value and background restored.
- [ ] Implement: in `handle_`, for non-undo moves take `snapshot_` (and backgrounds) before `applyMove_`, again after `SpreadsheetApp.flush()`; diff → changed cells; if any, `saveUndo_` under `undoKey_(move)` in script properties (`undo:<key>` = JSON `{at,text,cells:[[a1,before,after,bg]]}`, overwriting). Typed messages are snapshotted too (they're moves Lotso made). `undo_` restores only if every cell's current display value === `after`; then deletes the property.
- [ ] Run `node utest.js && node btest.js && node qtest.js && node ftest.js && node dtest.js`: all pass. Ledger.

### Task 4: App — VIN check on Mark arrived
**Files:** Modify `lot-master.html`; Test `/home/claude/work/study/test_vincheck.py` (header from `test_arrived.py`).
**Interfaces — Produces:** `vinCheck(stock, input): 'match'|'nomatch'|'novin'` (input normalised: upper-case, spaces/hyphens removed, must be 4 chars); `vinStepOpen(stock, from)` replaces the direct post in `mvArrive` (all three entry points go through `mvArrive`); `mvArrive(stock, vin_check, note)` posts with `vin_check` and `note`.
- [ ] Tests (RED first): with `lmVins` set to `{'3687':'1AAAA1111A1118077'}`: entering `8077` posts body `{move:'arrived', vin_check:'match'}`; `vin_input_normalised`: ` 8 0 7 7` → match; `1234` → text "That doesn't match #3687's VIN. Check the plate, or post without a match." visible, nothing posted, and the page shows no substring of the VIN; "Post without a match" → reasons; picking hard to read posts `vin_check:'hard_to_read'`; Other requires a note (Post disabled until typed) and posts `{vin_check:'other', note:'…'}`; `no_vin_on_file`: a stock absent from `lmVins` opens straight to reasons with "No VIN on file" selected; after posting, the existing "Where's it going?" step still appears; the change log row for a bypassed arrival shows "VIN not checked". Focus lands on the VIN field; Escape closes; 44px targets.
- [ ] Implement; run `test_vincheck.py`, `test_arrived.py`, `test_vin.py`: all pass. Commit.

### Task 5: App — Undo in the change log
**Files:** Modify `lot-master.html`; Test `/home/claude/work/study/test_undo.py`.
**Interfaces — Consumes:** post-move `{move:'undo', undo_of}` (Task 2). **Produces:** `mvCanUndo(m, moves, nowMs): boolean` (same rules as `undoBlock` + role/sandbox), `mvUndoAsk(id)` (confirm sheet), `mvUndoGo(id)`; `mvPostLabel` handles `undo` ("Undo · " + original label); rows whose id is some row's `undo_of` show an "Undone" chip and no button.
- [ ] Tests (RED first) with `window.__posts` stub and a seeded move list: latest arrived post under 24 h shows Undo; an older post of the same unit doesn't; a 25 h-old post doesn't; live (sandbox off) shows none; Sales role shows none; tapping Undo opens the confirm with "Undo '#3687 TRAN 131RDL arrived'? Lotso puts the sheet back the way it was." and Undo / Keep it; Undo posts `{move:'undo', undo_of:<id>, sandbox:true}`; after the reply the original row shows "Undone" and the new row reads "Undo · Arrived"; `undo_on_stall_post`: a West 3 customer post offers Undo; an undo row offers none; a failed post shows the inline error with Try again (existing pattern).
- [ ] Move guide: `v` 3, whatsNew "Undo a move from the change log, and check the VIN when marking arrived." (no new screenshots).
- [ ] Implement; run `test_undo.py`, `test_movelog.py`, the rest of the suite and `smoke.py`, `node --check`: all pass. Commit.

### Final
- [ ] Full suite (app tests, smoke, `node --check`, Lotso tests, pmtest), self-review of the branch diff, ledger.
- [ ] Rollout, each with Taylor's yes: apply `migrations-1218b.sql` → deploy post-move v16 (diff after) → send Lotso.gs to paste → push branch `undo-vin-check` → update the brief.
