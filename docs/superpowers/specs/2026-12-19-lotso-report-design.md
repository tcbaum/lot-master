# Lotso reports back (design, 19 Dec)

## Why
Taylor's goal: the Sandbox sheet becomes an efficient source of truth that knows as much as Grok, and Lot Master knows what
happened on it within seconds. Today Lot Master learns a move's outcome only when the next whole-sheet read comes through,
and a refused move just times out as "Not on the map yet".

## Picked (Taylor, 19 Dec)
1. **Lotso reports each result** to Lot Master: the same line it writes to its log ("moved #3474 to West 3 (I40)",
   "skipped: South 6 is taken (#3510)", "can't undo: #3474 changed since"), attached to the Lot Master move it belongs to.
2. **Health signal**: how many messages are waiting and how old the oldest is; Lotso checks in every run (every minute).
Not now: logging typed GroupMe moves (the aim is to move drivers off typing); turning unplaceable typed moves into tasks
(Taylor thinking); sending changed cells to the Map.

## Design
- **Lotso:** `drainQueue` collects `{text, who, result, ok, at}` for every message it handles and, once per run, posts
  `{results, health:{queued, oldest_at}}` to the Supabase function `lotso-report` with header `x-lotso-key` (a new shared
  secret `LOTSO_REPORT_KEY`; the value lives only in Lotso.gs and Supabase). One call per run, also when nothing was handled
  (the heartbeat). `ok` is false for results starting skipped / can't / nothing to undo / not a move / not inbound /
  ERROR / gave up.
- **Bug fix:** the sync ping after a run now fires for every successful result (arrivals, undos, customer rigs and stall
  opens were missed and waited for the 5-minute schedule).
- **`lotso-report` (new edge function, no JWT; the key checks the caller):** each result is matched to the newest Sandbox
  `lot_moves` row with the same message text from the last 30 minutes that has no result yet, and stamps
  `lotso_result`, `lotso_ok`, `lotso_at`. Results with no matching row (typed messages) are ignored. Health upserts the one
  row of `lotso_health` (queued, oldest_at, seen_at).
- **Database:** `lot_moves` + `lotso_result text`, `lotso_ok boolean`, `lotso_at timestamptz`. New `lotso_health` (id = 1
  only; work accounts read; server writes; on Realtime). `lot_moves` is already on Realtime, so a stamped result reaches
  every screen in seconds.
- **App (Sandbox):**
  - Change log status: Lotso refused → "Lotso couldn't: South 6 is taken (#3510)" (clay); Lotso wrote it but the
    sheet read hasn't come through → "Written to the sheet" (mint); undo → "Undone on the sheet" or "Lotso couldn't: …".
    The sheet confirming still wins ("On the map").
  - A refused move clears its pending "Moving…" at once.
  - Health note on Move and the Map: 2+ waiting for over a minute → "The Lot Map is running behind: N moves waiting on
    Google Sheets."; no check-in for 3+ minutes while a move is waiting → "Lotso hasn't checked in for N min. Moves will
    land when it's back."

## Rollout
Migration → set `LOTSO_REPORT_KEY` → deploy `lotso-report` → Taylor pastes Lotso.gs → push the app.
