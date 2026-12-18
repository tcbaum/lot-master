# Undo a posted move, and the VIN check on arrivals (design, 18 Dec)

## Why
Taylor marked #3673 arrived to test it; it wasn't here. Lotso overwrote "OTW 12/15/26 -AS" with "Arrived 12/18/26 -AS"
and kept nothing, so the sheet could only be fixed by hand. Two fixes: stop most wrong arrivals before they post (VIN
check), and make any Lot Master post reversible from the change log (undo).

## Approaches (undo)
- **A. Lotso remembers and puts it back (picked by Taylor).** Lotso saves each cell's old text before writing; an
  "Undo" message restores exactly those cells. Brings back notes and dates. Works only where Lotso writes (sandbox).
- B. Post the opposite move. Works with any bot, but loses notes/dates/customer labels; an arrival has no opposite.
- C. Lot Master edits the sheet directly. Bypasses GroupMe (no record in the group) and adds a second writer.

## Undo
- **Where:** Move → Change log. An **Undo** button on a Lot Master post (any kind: move, stall move, arrived, customer
  rig, stall open) when it is that unit's (or that stall's) latest post, it posted, it is under 24 hours old, and the
  app is in Sandbox. Service and Forklift, anyone (not only the poster). Live: hidden until live posting has an
  undo the live bot understands.
- **Confirm:** a small sheet: "Undo '#3673 P-DIGM 395DS arrived'? Lotso puts the sheet back the way it was."
  Undo / Keep it.
- **Message:** `Undo: #3673 P-DIGM 395DS arrived (Taylor, via Lot Master)`; stall posts: `Undo: West 3 occupied by a
  customer (…)`. Logged in lot_moves as move `undo` with `undo_of` = the original row; the original row shows
  "Undone" in the log and loses its Undo button.
- **Lotso:** before each write for a message, saves `[cell, before, after]` for every cell it changes, under the
  unit's stock (or the stall), latest only, kept 48 hours. On "Undo: …" it restores those cells only if each still
  holds what Lotso wrote; otherwise it changes nothing and logs "can't undo: #3673 changed since" (the app shows
  the post as sent; the Lotso log has the reason). Nothing saved → "nothing to undo". An undo can't itself be undone
  (post the move again instead).
- **Deals:** undo never moves a deal backward (the sync only moves deals forward). A deal moved by mistake is fixed
  in Deals, as today.

## VIN check on Mark arrived
- After tapping Mark arrived: "Check the VIN: type the last 4 from the unit" (one field, capitals, 4 characters).
  Match against the VIN on file → posts as today.
- No match: shows no part of the right VIN, so the check can't be read off the screen:
  "That doesn't match #3673's VIN. Check the plate, or post without a match."
- **Bypass:** "Post without a match" → reason: VIN plate hard to read / No VIN on file / Other (note required).
  A unit with no VIN on file opens straight to the reasons with "No VIN on file" picked.
- The reason rides in the message note: `#3673 P-DIGM 395DS arrived (Jake, via Lot Master: VIN not checked,
  plate hard to read)`, and in lot_moves `vin_check` = match | hard_to_read | no_vin | other. The change log shows
  "VIN not checked" on bypassed arrivals.
- Same check wherever Mark arrived starts (Map card, move sheet, Expected list).

## Changes
- lot_moves: `move` allows `undo`; columns `undo_of` (lot_moves id) and `vin_check` (text, the four values).
- post-move: accepts `undo` (with `undo_of`: must be a posted, sandbox, latest-for-that-unit/stall row under 24 h)
  and `vin_check` on arrived; builds the messages above.
- Lotso: snapshots and the Undo message.
- App: change-log Undo and Undone, confirm sheet, VIN step and bypass reasons.

## Non-goals
Undo on the live sheet; undoing typed GroupMe messages; undoing deal stages; showing VIN digits.
