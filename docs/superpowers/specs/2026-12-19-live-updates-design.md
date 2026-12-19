# Live updates: requests, moves, claims and deals reach every screen in seconds (design, 19 Dec)

## Why
Evan (desktop) put in a Sandbox request; it didn't appear on Taylor's phone or refresh on Evan's own screen until Taylor
tapped "Read the sandbox sheet now" and Evan reloaded. With Roles going live, requests, claims and deal edits must show
everywhere within seconds.

## What we found
- Changes reach other screens through Supabase Realtime, which checks each change against the table's security rules
  before sending it. The Sandbox rule (`lm_sandbox_request()`) reads an `x-lm-sandbox: 1` header that the app adds to its
  ordinary requests. Realtime has no request headers, so the rule reads "not Sandbox" and every Sandbox change is dropped.
  Live rows pass, so live requests should already arrive in seconds. Affected tables: deals, lot_moves, move_requests,
  move_marks.
- The 2-minute backup check reloads deals only, not requests, moves or claims. A phone whose live connection dropped
  (asleep, weak signal) stays stale until the app is reloaded. This affects live too.

## Approaches (Sandbox over Realtime)
- **The Sandbox switch is also kept on the person's account (picked by Taylor).** `profiles.sandbox`; the rule reads the
  header when there is one (ordinary requests) and the account's switch otherwise (Realtime). Separation stays on the
  server; no data-loading code changes.
- Everyone signed in may read live and Sandbox rows; the app filters. Simpler rule, but every fetch and subscription needs
  the filter, and a missed one mixes Sandbox rows into live screens.

## Design
1. **Account switch.** Add `profiles.sandbox boolean not null default false`. `lm_sandbox_request()` becomes: the header
   when present, else the caller's `profiles.sandbox` (security definer, `search_path ''`, stable). Every existing policy
   keeps calling the same function, so no policy changes.
2. **Turning Sandbox on or off** (`setSandbox`) saves `profiles.sandbox` first, then switches the screen and reloads as
   today. If the save fails (offline), the switch still works on this device and a quiet note says live updates may lag
   until it can save; the app retries on the next sign-in or reload.
3. **Safety net.** While the app is visible, every 30 seconds and whenever it comes back to the foreground: reload deals,
   moves, requests and Next up marks (one small query each). Replaces the deals-only 2-minute check.
4. **Check before launch.** Two devices side by side, live and Sandbox: a request, a claim and a deal edit on one appear on
   the other within 5 seconds. Added to "Validate before shipping".

## Limits and non-goals
- One person signed in on two devices in different modes: the device that doesn't match the account's switch gets
  updates through the 30-second safety net only.
- Sheet moves still take as long as Lotso and Google (pending moves cover the poster's phone). No push notifications.

## Changes
Migration (profiles column, function), `setSandbox`, the refresh timer and foreground reload in `dealsStart`, tests
(harness: setSandbox saves the switch, safety net reloads all four; SQL: the rule with no header follows the account).
