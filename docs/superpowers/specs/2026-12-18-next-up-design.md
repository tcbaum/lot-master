# Next up: one ordered job list for drivers and service (design, 18 Dec)

## Why
Jobs for the yard are spread across Move (requests, sold units to move, replacements, staged units) and pick-up times sit on
deals. Drivers (Jake, Rodolfo) want to open the app and see the one job to do now; service (Zach, Evan) wants its requests
worked in a sensible order. Success: a delivery due today never waits behind a routine move, and two drivers never go to
the same unit. Anti-goal: a list someone has to keep tidy by hand.

## Approaches (who sets the order)
- **Lot Master works it out, Service can bump a job to the top (picked by Taylor).** Right with no upkeep.
- Service orders it by hand (drag). Exact, but stale whenever nobody tends it.

## The list
Built in the app from what Lot Master already knows; same sheet (live or Sandbox) only. Each job is one move for one unit:
1. **Bumped** by Service: newest bump first.
2. **Pick-ups today**: the deal's next move toward delivery (Pulled → Service Bay, Service Bay → Wash Pad, Wash Pad →
   Walkthrough/Delivery), by pick-up time. Units already at Walkthrough/Delivery aren't a job.
3. **Requests** (from Sales and Service), oldest first.
4. **Deals with a pick-up in the next 3 days**: their next move, by pick-up time.
5. **Replacements to place**, oldest first.
6. **Sold units still to move with no pick-up date**: their next move, oldest deal first. *(Claude's call: otherwise these
   would vanish from the list entirely.)*
Not jobs: inbound units (arrival isn't a driver's move), routine units in the yard with no deal or request.
A unit appears once (its highest tier). A job leaves the list when its move is posted from Lot Master (it shows the
pending "Moving…" until the sheet confirms, and stays off the list meanwhile), when the request closes, or when the
sheet shows the deal moved on.
Each job shows why it's there: "Pick-up today 2:00 PM", "Requested by Zach · 2 h ago", "Pick-up Mon", "Replaces a sold unit".

## Claim
- **Claim** puts the driver's name on the job for everyone ("Jake has it"). Claimed jobs drop below unclaimed ones for
  everyone else; the claimer sees it at the top as "You have it" with **Let it go**.
- A claim ends when the job leaves the list, on Let it go, or after 2 hours.
- Service and Forklift can claim. Anyone can see who has what.

*(Claude's call)* An **Arrangement** request (straighten or swap, no sheet move) shows **Done** in place of Move it.

## Bump (Service only)
- **Bump to top** on any job in the list; **Unbump** on a bumped one. Several can be bumped; newest first.
- A bump ends when the job leaves the list.

## Where it shows
- **Move tab (Service and Forklift)**: opens on a **Next up** card under the greeting: the top job for me, with
  **Move it** (gold: opens the move sheet with the unit and move picked, stall picking as today) and **Claim**. Below it,
  the next 5 jobs with their reason and who has them; "See all N" opens the full list. Empty: "Nothing waiting. Nice."
  The board's Requests tile becomes "Next up N".
- **Service dashboard**: the same list (top 5) with Bump to top / Unbump and who has what.
- Sales: no list (Sales asks via Request, as today).
- Requests, Replacements and Sold units to move stay as their own sections below for now; Next up is an order over them.

## Storage
One new table `move_marks`: key (text: `req:<id>`, `deal:<id>:<move>`, `place:<stock>`), kind (claim | bump), stock,
by_id, by_name, at, sandbox; unique (key, kind, sandbox). RLS like move_requests (work users; sandbox header). On Realtime
so phones see claims and bumps within seconds. Nothing on the sheet, GroupMe or Lotso changes.

## Non-goals
Push notifications; drag-to-order; assigning a job to a named driver; timing how long jobs take; inbound arrivals in the list.

## Left to the builder
Exact wording of reason lines beyond the examples; card layout within the design system (one gold action, 44px targets);
how many rows the phone shows before "See all" (5 is the target).
