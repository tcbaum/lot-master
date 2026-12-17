# Bays, customer rigs, Arrived and VIN Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put West and South Bays (numbered stalls, each for service or delivery) back on the Sandbox map and into moves, let Service and Forklift mark stalls taken by a customer's rig, mark inbound units arrived, and find units by VIN.

**Architecture:** The sheet stays the source of truth for *where* a unit is; *what for* comes from the move and the deal (design approach A). Four pieces change in order: the `sync-lot-map` reader (stalls, customer rigs, deal rule), Lotso (writes stalls, customer rigs, arrivals), `post-move` plus the database (stall fields, new post kinds, VIN table), then `lot-master.html`. `sync-pricing` picks up VINs last.

**Tech Stack:** Supabase Edge Functions (Deno, plain JS with `// @ts-nocheck`), Postgres migrations, Google Apps Script (Lotso), single-file vanilla ES6 app, SheetJS. Tests: node (sync reader, Lotso via `mock.js`), Playwright harness (`/home/claude/work/study/kit.py`).

**Spec:** `docs/superpowers/specs/2026-12-17-bays-arrived-vin-design.md` (approved by Taylor 17 Dec; also the Claude doc "Bays, customer rigs, Arrived and VIN: design").

## Global Constraints
- Never break the live sheet: it still uses "Service Bays" and "Delivery Bays"; `readAreas` on the live workbook must return exactly what v31 returns.
- Nothing extra typed on the sheet to say what a unit is in a bay for.
- No VINs in `inventory.json` (public repo). `unit_vins` is readable by signed-in work accounts only (`public.is_work_user()`).
- Never delete units; deals only move forward.
- Lot Master's messages always name the stall: `#3242 REF 250ML pulled for walkthrough/delivery to West 3 (Taylor, via Lot Master)`, `#3359 TRAN 24BHX pulled for service to West 3 (…)`.
- Other new messages, verbatim shapes: `#3687 TRAN 131RDL arrived (Name, via Lot Master)`, `West 3 occupied by a customer (Name, via Lot Master: 5th wheel, brakes)`, `West 3 open (Name, via Lot Master)`.
- Lotso leaves a typed bay move with no stall alone and logs `skipped: no stall named`.
- Customer stall label on the sheet: `CUSTOMER – <note>` (en dash), or `CUSTOMER` with no note.
- Arrived writes `Arrived MM/DD/YY` (slashes) in place of `OTW` and its date; everything else in the label stays. Already-arrived units are left alone.
- Mark arrived and Occupy/Free: Service and Forklift only. Deal rule window: latest posted Lot Master move within 14 days.
- App rules from the project: targeted edits only; handlers on `window`; theme tokens; gold = one primary action, navy text; 44px targets; `.main` the only scroller; persist only via `state`/`saveState()`.
- Every deploy, migration, Lotso paste and push waits for Taylor's yes. Commits end with the Co-Authored-By and Claude-Session lines.

## Review Focus
1. **Live sheet unchanged.** `readAreas`/`readDealCallouts` on the live workbook must equal v31's output. Pinned in Task 1 (`live_unchanged`).
2. **A stall number cell missing or unreadable.** The stall is kept with `stall: null`, is never offered in the picker, and Lotso refuses `to West ?`. Pinned in Task 1 (`stall_numbers_complete`) and Task 4 (`picker_hides_unnumbered`).
3. **Customer notes that contain numbers** (`CUSTOMER – 2019 Jayco 3500`) must never read as a unit. Pinned in Task 1 (`customer_not_a_unit`) and Task 2 (`customer_label_not_unit`).
4. **The chosen stall got taken between pick and post.** Lotso writes nothing, logs `skipped: West 3 is taken (#3510)`, and the app shows that move as not on the map yet. Pinned in Task 2 (`taken_stall_refused`).
5. **Arrived on a duplicate-list unit (no spot)** and on a unit already marked Arrived. Pinned in Task 2 (`arrived_duplicate`, `arrived_twice_noop`).

---

### Task 1: sync-lot-map reads West/South stalls, customer rigs, and the stall deal rule

**Files:**
- Modify: `/home/claude/work/sync-lot-map.v31.ts` → save as `/home/claude/work/sync-lot-map.v32.ts`
- Create: `/home/claude/work/synctest/run.mjs` (loads the `.ts` through `npx esbuild --loader=ts`, evaluates it with `Deno.serve` stubbed, exposes `readAreas`, `readDealCallouts`, `planDealSync`)
- Create: `/home/claude/work/synctest/test_bays.mjs`
- Fixtures: `/home/claude/work/synctest/sbx-bays.xlsx` (fresh export of "Sandbox 2026 Lot Map", Drive `download_file_content` as xlsx), `/home/claude/work/synctest/live.xlsm` (copy of "2026 Lot Map.xlsm")
- Produces fixture: `/home/claude/work/sbx-bays.json` (the sandbox `lot_map_layout` built from the fresh export, for the app tests)

**Interfaces:**
- Produces: `layout.areas.west` and `layout.areas.south`: `{ name: 'West Bays'|'South Bays', bays: true, spots: [{ cell, stall: number|null, stock: string|null, model: string|null, customer: string|null, x, y, w, h, tall }], units, box }`. `customer` is the note (`''` when the label is just `CUSTOMER`); a customer stall has `stock: null`.
- Produces: `readDealCallouts(...).stalls = [{ stock, set: 'west'|'south', stall }]`.
- Produces: `planDealSync(call, active, layout, now, sandbox, ended, lastMoves)` where `lastMoves: Map<string, 'service'|'bay'>` (latest posted Lot Master move per stock, same env, ≤ 14 days, `move in ('service','bay')`).
- Consumes: v31 helpers as they are (`areaRegions`, `areaStops`, `AREA_DEFS`).

- [ ] **Step 1: Export the two fixtures and build the runner** (with test helpers `eq`, `json`, `withCell(wb, a1, text)`, `callWith(parts)`, `deal(stock, stage)`, `L` = the layout from `sbx`, `T` = a fixed ISO time, and `readAreasV31`/`readDealCalloutsV31` loaded from the v31 file). Run `node synctest/run.mjs --dump synctest/sbx-bays.xlsx`. Expected: prints area keys `wash, power, staged` (v31 behaviour on the new sheet).
- [ ] **Step 2: Write the failing tests** in `test_bays.mjs`:
```js
test('west_south_found', () => { const a = readAreas(X, sbx); eq(Object.keys(a).sort(), ['power','south','staged','wash','west']); });
test('stall_numbers_complete', () => { const a = readAreas(X, sbx);
  eq(a.west.spots.map(s => s.stall).sort((p,q)=>p-q), [1,2,3,4,5,6]);
  eq(a.south.spots.map(s => s.stall).sort((p,q)=>p-q), [1,2,3,4,5,6,7,8,9,10]); });
test('stall_cells', () => { const a = readAreas(X, sbx);
  eq(a.west.spots.find(s => s.stall === 6).cell, 'I34'); eq(a.west.spots.find(s => s.stall === 1).cell, 'I44');
  eq(a.south.spots.find(s => s.stall === 1).cell, 'J52'); eq(a.south.spots.find(s => s.stall === 10).cell, 'AB52'); });
test('units_in_stalls', () => { const a = readAreas(X, sbx);
  eq(a.west.spots.find(s => s.stall === 6).stock, '3359'); eq(a.south.spots.find(s => s.stall === 6).stock, '3510'); eq(a.south.spots.find(s => s.stall === 4).stock, '3664'); });
test('customer_not_a_unit', () => { const a = readAreas(X, withCell(sbx, 'I40', 'CUSTOMER – 2019 Jayco 3500'));
  const s = a.west.spots.find(s => s.stall === 3); eq([s.stock, s.customer], [null, '2019 Jayco 3500']); });
test('live_unchanged', () => { eq(json(readAreas(X, live)), json(readAreasV31(X, live)));
  eq(json(readDealCallouts(X, live)), json(readDealCalloutsV31(X, live))); });
test('deal_rule_move_wins', () => { const p = planDealSync(callWith({stalls:[{stock:'3359',set:'west',stall:6}]}), [deal('3359','wash')], L, T, true, [], new Map([['3359','bay']]));
  eq(p.updates[0].patch.stage, 'bay'); });
test('deal_rule_inferred', () => {
  eq(planDealSync(callWith({stalls:[{stock:'1',set:'south',stall:2}]}), [deal('1','pulled')], L, T, true, [], new Map()).updates[0].patch.stage, 'service');
  eq(planDealSync(callWith({stalls:[{stock:'2',set:'west',stall:1}]}), [deal('2','wash')], L, T, true, [], new Map()).updates[0].patch.stage, 'bay'); });
test('never_backwards', () => { eq(planDealSync(callWith({stalls:[{stock:'3',set:'west',stall:1}]}), [deal('3','bay')], L, T, true, [], new Map([['3','service']])).updates.length, 0); });
test('stall_never_gone', () => { const p = planDealSync(callWith({stalls:[{stock:'4',set:'west',stall:2}]}), [deal('4','service')], L, T, true, [], new Map());
  eq(p.events.some(e => e.text === 'gone'), false); });
test('no_deal_no_create', () => { eq(planDealSync(callWith({stalls:[{stock:'5',set:'west',stall:3}]}), [], L, T, true, [], new Map()).creates.length, 0); });
```
- [ ] **Step 3: Run** `node synctest/test_bays.mjs`. Expected: FAIL on `west_south_found` (and the rest); `live_unchanged` passes.
- [ ] **Step 4: Implement in v32.**
  - `AREA_DEFS` gains `['west', /^west\s*bays?\b/i, 'West Bays']` and `['south', /^south\s*bays?\b/i, 'South Bays']`; `AREA_STOP` gains `west\s*bays?|south\s*bays?` (same change in `AREA_STOP`'s alternation).
  - `stallNumberOf(ws, merges, m)`: the integer (1–20) in the cell, or merged cell, directly left of the stall's top-left cell on the same row, else directly above it in the same column; `null` if neither holds one. Number cells are never spots (exclude 1-column merges whose value is a bare integer 1–20 from the area's spot list).
  - In `readAreas`, for `west`/`south` add `bays: true`, `stall`, `customer` (label matching `/^customer\b\s*[–-]?\s*(.*)$/i`; such a label is never passed to `unitOf`).
  - `readDealCallouts`: for `west`/`south` push `{stock, set, stall}` into `out.stalls` (not into `service`/`bay`).
  - `planDealSync`: for each stall unit with an active deal, `purpose = lastMoves.get(stock) || (DEAL_ORDER[d.stage] >= DEAL_ORDER.wash ? 'bay' : 'service')`, then the usual forward-only `put`; stall stocks join the "set aside, no flag" set.
  - `syncDeals`: fetch `lot_moves?sandbox=eq.<env>&posted=eq.true&move=in.(service,bay)&at=gte.<now-14d>&order=at.desc&select=stock,move` and build `lastMoves` (first per stock).
- [ ] **Step 5: Run** `node synctest/test_bays.mjs`. Expected: all PASS. Then `node synctest/run.mjs --layout synctest/sbx-bays.xlsx > /home/claude/work/sbx-bays.json`.
- [ ] **Step 6: Commit** v32, runner and tests in `/home/claude/work` (not the repo); note the version in `bays-arrived-vin` branch notes. **Deploy waits for Taylor** (after deploy: `?env=sandbox&force=1`, then check `lot_map_layout` id 2 has `west` 6 and `south` 10 spots).

### Task 2: Lotso writes stalls, customer rigs and arrivals

**Files:**
- Modify: `/home/claude/work/lotso/Lotso.gs`
- Modify: `/home/claude/work/lotso/mock.js` (load `SHEET` env file; no other change expected)
- Create: `/home/claude/work/lotso/btest.js`
- Fixture: `/home/claude/work/lotso/sbx3.xlsx` (copy of Task 1's `sbx-bays.xlsx`)

**Interfaces:**
- Consumes: the message shapes in Global Constraints.
- Produces: `parseMove_(text)` returns `{kind, stock, codes, hints, set: 'west'|'south'|null, stall: number|null, note: string|null}`; kinds add `arrived`, `occupy`, `free`. `findAreas_` returns `west`/`south` with `spots: [{r, c, stall}]`.
- Log results (exact): `moved #3359 to West 3 (I40)`, `skipped: no stall named`, `skipped: West 3 is taken (#3510)`, `skipped: no West stall 9`, `customer in West 3`, `West 3 open`, `arrived: #3687`, `already arrived: #3687`.

- [ ] **Step 1: Write the failing tests** in `btest.js` (style of `ftest.js`, `process.env.SHEET='sbx3.xlsx'`):
```js
say('#3242 REF 250ML pulled for walkthrough/delivery to West 3 (Taylor, via Lot Master)');
ok(/^#3242\b/.test(A('I40')) && log() === 'moved #3242 to West 3 (I40)', 'delivery to a named stall');
say('#3474 TRACER 190RBSLE pulled for service to South 2 (Taylor, via Lot Master)');
ok(/^#3474\b/.test(A('L52')), 'service to South 2');
say('#3661 pulled for service');                              ok(log() === 'skipped: no stall named', 'typed without a stall');
say('#3661 ROCKWOOD 2109S pulled for service to South 6 (T, via Lot Master)');   // #3510 sits in South 6
ok(log() === 'skipped: South 6 is taken (#3510)' && /^#3661\b/.test(A('S42')), 'taken_stall_refused, unit stays put');
say('West 1 occupied by a customer (Zach Bollinger, via Lot Master: 2019 Jayco 3500, brakes)');
ok(A('I44') === 'CUSTOMER – 2019 Jayco 3500, brakes', 'customer label written');
ok(!units()['3500'] && !units()['2019'], 'customer_label_not_unit');
say('West 1 open (Zach Bollinger, via Lot Master)');          ok(A('I44') === '', 'stall freed');
say('#3687 TRAN 131RDL arrived (Jake English, via Lot Master)');
ok(/^#3687 TRAN 131RDL Arrived \d\d\/\d\d\/\d\d -AS$/.test(A('K71')), 'arrived_duplicate: OTW and date replaced, -AS kept');
say('#3687 TRAN 131RDL arrived (Jake English, via Lot Master)'); ok(log() === 'already arrived: #3687', 'arrived_twice_noop');
say('#3592 TRAN 24BHX on lot');                               ok(/back on its spot|placed in its spot/.test(log()), 'old moves still work');
```
- [ ] **Step 2: Run** `node btest.js`. Expected: FAIL from the first line (`no West stall`/`not a move`).
- [ ] **Step 3: Implement in `Lotso.gs`.**
  - `AREAS`/`STOP` gain West Bays and South Bays exactly as Task 1. `findAreas_` adds `stall` per spot with the same left-then-above rule (`stallNumber_(data, merges, r, c)`), and never counts number cells as spots.
  - `parseMove_`: before the kind list, match `/\b(west|south)\s*(\d{1,2})\b/` on the text *outside* parentheses → `set`, `stall`; kinds add `['arrived', /\barrived\b/]` (checked first), `['occupy', /\boccupied\b/]`, `['free', /^\s*(west|south)\s*\d{1,2}\s+open\b/]`; for occupy, `note` = text after `: ` inside the parentheses (trimmed, ≤ 60 chars).
  - `applyMove_`: `service`/`bay` on a sheet that has `west`/`south` → need `set`+`stall` (else `skipped: no stall named`); target spot by `stall`; taken (unit or `CUSTOMER`) → skip with the occupant; else as today (pull off spot, clear other areas, write label with `st`). A sheet without west/south keeps today's first-free-spot behaviour.
  - `occupy`/`free`: write or clear the stall's label (`CUSTOMER – note` with `styleOf_` default font). `occupy` on a stall holding a unit → `skipped: West 3 is taken (#…)`.
  - `arrived`: find the unit's label (`findUnits_`, and the Duplicates list rows by `#stock` at the start of a cell); if it contains `/\bOTW\b\s*[\d\/]*/i` replace that match with `Arrived MM/dd/yy` (script time zone, `/` separators); if it already contains `Arrived` → `already arrived`; otherwise `skipped: #… is not inbound`.
- [ ] **Step 4: Run** `node btest.js && node qtest.js && node ftest.js && node dtest.js`. Expected: `all passed` four times.
- [ ] **Step 5: Copy** to `/mnt/user-data/outputs/Lotso.gs` and send as an attachment (it holds the key). **Paste waits for Taylor.**

### Task 3: post-move and the database

**Files:**
- Migration `lot_moves_stalls_and_posts`: `lot_moves` add `area text null check (area in ('west','south'))`, `stall int null check (stall between 1 and 20)`; widen the `move` check to the six moves plus `arrived`, `occupy`, `free`; `stock` may be null only when `move in ('occupy','free')`.
- Migration `unit_vins`: `create table public.unit_vins (stock text primary key check (stock ~ '^[0-9]{3,6}$'), vin text not null check (char_length(vin) between 11 and 17), updated_at timestamptz not null default now())`; RLS on; one `select` policy `using (public.is_work_user())`; no client writes.
- Modify: `/home/claude/work/post-move.v14.ts` → `/home/claude/work/post-move.v15.ts`
- Create: `/home/claude/work/pmtest/test_text.mjs` (unit test of the exported `messageFor(body, who)`)

**Interfaces:**
- Produces: request body `{ stock?, model?, move, area?, stall?, note?, name?, sandbox }`. `move` ∈ `lot service wash bay power staged arrived occupy free`. `area`/`stall` required for `occupy`/`free`, optional for `service`/`bay` (the live sheet has no stalls).
- Produces: `messageFor(b, who) -> string` (pure, exported for the test).

- [ ] **Step 1: Write the failing test** `test_text.mjs`:
```js
eq(messageFor({stock:'3242',model:'REF 250ML',move:'bay',area:'west',stall:3}, 'Taylor'), '#3242 REF 250ML pulled for walkthrough/delivery to West 3 (Taylor, via Lot Master)');
eq(messageFor({stock:'3359',model:'TRAN 24BHX',move:'service',area:'south',stall:10,note:'PDI'}, 'Zach'), '#3359 TRAN 24BHX pulled for service to South 10 (Zach, via Lot Master: PDI)');
eq(messageFor({stock:'3687',model:'TRAN 131RDL',move:'arrived'}, 'Jake English'), '#3687 TRAN 131RDL arrived (Jake English, via Lot Master)');
eq(messageFor({move:'occupy',area:'west',stall:3,note:'5th wheel, brakes'}, 'Zach'), 'West 3 occupied by a customer (Zach, via Lot Master: 5th wheel, brakes)');
eq(messageFor({move:'free',area:'west',stall:3}, 'Zach'), 'West 3 open (Zach, via Lot Master)');
eq(messageFor({stock:'3592',model:'TRAN 24BHX',move:'lot'}, 'T'), '#3592 TRAN 24BHX on lot (T, via Lot Master)');
```
- [ ] **Step 2: Run** `node pmtest/test_text.mjs`. Expected: FAIL (`messageFor` not exported).
- [ ] **Step 3: Implement** `messageFor` in v15 and use it in `Deno.serve`; validate: `area` ∈ west/south, `stall` integer 1–20, `occupy`/`free` need both and no stock; `arrived` needs a stock. Insert `area`, `stall` into `lot_moves`. The Lotso direct line sends the same text.
- [ ] **Step 4: Run** the test. Expected: PASS. Deploy waits for Taylor; migrations go first, then v15 (diff the deployed code against the file after deploy).

### Task 4: App: stall picker, stall messages and the Bays board

**Files:**
- Modify: `/home/claude/lot-master/lot-master.html`
- Create: `/home/claude/work/study/test_stalls.py` (harness: `harness.LAYOUT = json.load(open('/home/claude/work/sbx-bays.json'))`, roles via `setup(..., role)`, stubs as in `test_svreq.py`)

**Interfaces:**
- Consumes: Task 1 `layout.areas.west|south` shape; Task 3 body fields.
- Produces: `lotStallSets() -> [{key:'west'|'south', name, stalls:[{stall, cell, stock, model, customer}]}]` (only sets present in the layout; stalls with `stall:null` left out); `lotStallOf(stock) -> {set, stall}|null`; `stallPurpose(stock) -> 'service'|'bay'` (deal stage ≥ wash → `'bay'`, else `'service'`; overridden by the newest of `state` moves for that stock within 14 days); state vars `mvSet`, `mvStall` (reset in `mvOpen`/`mvClose`).
- `mvUnits()` units in a stall get `where:'west'|'south'`, `stall`, and `purpose` from `stallPurpose`.

- [ ] **Step 1: Write the failing tests:**
```python
async def test_stalls_picker_steps():      # Service picks Service Bay on #3437 → set step → stall step
    # assert '#mvSets button' count == 2 (West Bays, South Bays); pick South → 10 tiles; South 6 disabled with text '#3510'
async def test_stalls_review_text():        # mvMove='bay', mvSet='west', mvStall=3 → '#mvq'… confirm bubble text ==
    # '#3437 2027 22RBX pulled for walkthrough/delivery to West 3 (…, via Lot Master)' prefix up to '(' and post body has area 'west', stall 3
async def test_stalls_review_needs_stall(): # 'Review the message' disabled until a stall is picked when the layout has stalls
async def test_picker_hides_unnumbered():   # a layout copy with one stall:null → that tile not shown
async def test_bays_board_counts():         # opsBaysHtml text contains 'West' and '/6' and 'South' and '/10'; a customer stall counts as taken
async def test_live_layout_unchanged():      # with the old sbx1217.json layout: Service Bay move goes straight to review (no set/stall steps), message as today
async def test_stall_unit_where_text():      # #3359 in West 6, deal stage 'bay' → mvWhereText == 'West Bays · stall 6 · Delivery'
```
- [ ] **Step 2: Run** `python3 test_stalls.py`. Expected: FAIL (`lotStallSets` not defined).
- [ ] **Step 3: Implement.** In the move sheet, when `mvMove` is `service` or `bay` and `lotStallSets().length`, show two steps inside the pick step: set buttons (with "n open"), then a stall grid (tiles 64px min, `role=radiogroup`, number + occupant; taken tiles `disabled`; current stall marked "Current Location"). The post body adds `area`, `stall`. `opsBaysHtml` lists `west`/`south` (`n/6`, `n/10`, customer counts as taken) before Wash Pad and Power when present; tapping a set opens the yard. Strings: set buttons "West Bays · 3 open"; empty-state "No open stalls in South Bays".
- [ ] **Step 4: Run** `python3 test_stalls.py`, then `test_svreq.py`, `test_ops_guides.py`, `test_guides.py`, `smoke.py`. Expected: all pass; smoke as before (service dashboard False is the known harness gap).
- [ ] **Step 5: Look** at the move sheet (phone 390×844 light and dark, Duo 867×669, desktop 1280×800) and fix what's off. Commit on `bays-arrived-vin`.

### Task 5: App: stall chips on the Map, and Occupy / Free

**Files:** Modify `lot-master.html`; Create `/home/claude/work/study/test_occupy.py`

**Interfaces:**
- Consumes: Task 4 `lotStallSets`, `stallPurpose`; Task 3 `occupy`/`free` posts.
- Produces: `stallOpen(set, stall)` (opens the stall card sheet), `stallOccupy(set, stall)` / `stallFree(set, stall)` (post via the same `post-move` call as `mvPost`; error and offline handling identical to `mvPost`); icon `I.customer` (24px grid, stroke 2: a person).

- [ ] **Step 1: Write the failing tests:**
```python
async def test_occupy_service_and_forklift(): # both roles see 'Occupy for a customer' on a free stall card; sales does not
async def test_occupy_posts():   # note 'Trailer, brakes' → post body {move:'occupy', area:'west', stall:2, note:'Trailer, brakes', stock: absent}
async def test_free_posts():     # on a CUSTOMER stall the card shows the note and 'Free this stall' → body {move:'free', area, stall}
async def test_yard_chips():     # yard panel rows: '#3359 … Delivery' (deal bay), routine unit '… Service', customer 'Customer · Trailer, brakes'
async def test_occupied_stall_greyed_in_picker():
```
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** (chips use `stIcon('service')`, `stIcon('bay')`, `I.customer`; occupy note input `maxlength=60`, required). **Step 4: Run** the new and existing suites. **Step 5: Look** at phone/Duo/desktop, light and dark; commit.

### Task 6: App: Mark arrived

**Files:** Modify `lot-master.html`; Create `/home/claude/work/study/test_arrived.py`

**Interfaces:**
- Consumes: Task 3 `arrived` post; Task 4 stall picker (reused for "Service bay").
- Produces: `mvArrive(stock)` (posts `arrived`, then opens the next-step sheet), `mvArrivedNext(stock)` (sheet "Where's it going?" with **Stage it** → `staged`, **Service bay** → move sheet with `mvMove='service'` at the set step, **Power** → `power`, **Not now**); `mvExpected() -> units with where 'spotw' or 'dupotw'`, oldest OTW date first.

- [ ] **Step 1: Write the failing tests:**
```python
async def test_arrived_where():      # forklift: Map spot card of an OTW unit, Move search result of #3687, and the Move tab 'Expected' list each show 'Mark arrived'
async def test_arrived_roles():      # sales: no 'Mark arrived' anywhere
async def test_arrived_posts_then_asks(): # click → body {move:'arrived', stock:'3687'}; then sheet title "Where's it going?" with four choices
async def test_arrived_next_service(): # 'Service bay' → move sheet open on #3687 at the set step with mvMove 'service'
async def test_expected_order():     # Expected list oldest OTW date first; empty state 'Nothing expected right now'
```
- [ ] **Step 2–5:** Run (FAIL) → implement → run all suites → look at phone/Duo/desktop both themes → commit.

### Task 7: VIN

**Files:**
- Modify: `lot-master.html`; Create `/home/claude/work/study/test_vin.py`
- Modify: sync-pricing (fetch deployed code first; save as `/home/claude/work/sync-pricing.v41.ts`); Create `/home/claude/work/sptest/test_vin.mjs`

**Interfaces:**
- Produces (sync-pricing): `vinsFromAnchor(csvText) -> Map<stock, vin>` using headers `VIN`, `VIN #`, `VIN Number`, `Vin` (case-insensitive; VIN uppercased, spaces removed, kept only if 11–17 chars of `[A-HJ-NPR-Z0-9]`); upsert into `unit_vins` (`Prefer: resolution=merge-duplicates`). Logs `VINs: N saved`. No VIN ever written to `inventory.json`.
- Produces (app): `state.vins` is NOT persisted to IndexedDB; in-memory `lmVins: Map<stock, vin>` loaded after sign-in (`select stock,vin from unit_vins`); `vinMatch(query, stock) -> boolean` (query of 6+ chars after removing spaces, case-insensitive, matches the VIN's end or the whole VIN); `vinTail(stock) -> '…' + last 8` or `''`.

- [ ] **Step 1: Write the failing tests:**
```js
// sptest/test_vin.mjs
eq([...vinsFromAnchor('Stock #,VIN #\n3687,1gd 5yhe 7 pn123456\n3688,BAD\n').entries()], [['3687','1GD5YHE7PN123456']]);
```
```python
async def test_vin_search_move():    # lmVins {'3687':'1GD5YHE7PN123456'}; Move search '123456' finds #3687; 'pn123456' too; '12345' (5 chars) does not
async def test_vin_search_map_browse(): # the Map search box and Browse search find #3687 by '7PN123456'
async def test_vin_shown():          # result row and unit card show 'VIN …7PN123456'
async def test_vin_not_persisted():  # after saveState(), the IndexedDB copy of state has no VIN text
```
- [ ] **Step 2–4:** Run (FAIL) → implement → run. **Step 5:** sync-pricing deploy waits for Taylor's report having the VIN column; then check `select count(*) from unit_vins`.

### Task 8: Guides, brief, release

**Files:** `lot-master.html` (Move guide step 3 text and `v:2` with `whatsNew:'Bays now go by stall, and you can mark arrivals.'`), `/home/claude/work/gcap/ops.py` (recapture `move-3` with the stall step), `guides/move-3.webp`, project doc `Lot-Master-brief.md`.

- [ ] **Step 1:** Recapture with `python3 ops.py move`; check the image. **Step 2:** Run every suite once more and `node --check`. **Step 3:** Update the brief (sync v32, post-move v15, Lotso, new tables, app). **Step 4:** Ask Taylor for the push.

## Rollout order (each waits for Taylor's yes)
1. Deploy sync-lot-map v32 → Sandbox bays reappear (stall numbers, customer rigs) and deals follow the stall rule.
2. Taylor pastes Lotso (Task 2).
3. Migrations, then post-move v15.
4. Push the app (Tasks 4–6, 8).
5. VIN: migration ships with step 3; sync-pricing after Taylor's report has the column; the app part ships with step 4 and shows nothing until VINs exist.
