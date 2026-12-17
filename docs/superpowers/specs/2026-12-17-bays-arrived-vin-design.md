# Bays, customer rigs, Arrived and VIN: design

*17 Dec 2026. From the Service and Forklift demo feedback. Next up (a queue for each stall) gets its own design after this one.*

## Why
Service and the drivers now run their day in Lot Master. Four things stand between the app and how the yard really works:
1. **The bays changed.** The Sandbox sheet now has **West Bays** (6 stalls) and **South Bays** (10 stalls). Either set can hold a unit for **service** or for **delivery/walkthrough**. The old "Service Bays" and "Delivery Bays" are gone, so today the Sandbox map, the Bays board, deals and Lotso no longer see any bay at all.
2. **Outside customers use the bays too.** A stall can hold a customer's rig, so the Bays board has to count it as taken.
3. **Arrivals are slow to show.** The team wants to mark an inbound unit as arrived the moment it rolls in, so the Map is right in real time.
4. **Drivers think in VINs.** They often read a VIN off the unit, not a stock #.

What success looks like: a driver or service manager can see exactly which stalls are open, put a unit into a specific stall for service or delivery, mark an arrival on the spot, and find a unit by its VIN. The Map, the Bays board and the deals keep up on their own.

## Goals
- Moves to **Service** or **Walkthrough/Delivery** go to a bay set, then a stall: *Service → West → 3*.
- Each stall shows what it's for, using the stage icons already on unit cards: **Service**, **Delivery**, or **Customer**.
- Service can **occupy** a stall for an outside customer's rig (with a short note) and **free** it again.
- Service and Forklift can **mark an inbound unit arrived**, then send it on: **Stage it**, **a stall** (service), or **Power**.
- Find a unit by **VIN** (the last 6 or more characters) in Move and on the Map.

## Non-goals
- **Next up** (a line of units waiting for each stall). It builds on stalls and gets its own design next.
- Changing anything Aaron's Grok does on the live sheet. Grok keeps catching arrivals from shipment tracking; whichever comes first sticks.
- Push notifications, role locking.

## Anti-goals (a failure even if it works)
- Breaking the **live** sheet. It still uses the old "Service Bays" and "Delivery Bays" labels, and must keep reading exactly as today.
- Asking anyone to type extra letters or codes on the sheet to say what a unit is in a bay for.
- Putting VINs in `inventory.json`. The repo is public.
- Deleting units, or moving a deal backwards.

## Decisions made with Taylor
- **What a unit in a bay is for** comes from its status (the deal stage icon), not from the sheet (approach A below).
- **Arrived** offers Stage it, a stall, or Power next. Lot Master's "Arrived" sticks; if nobody marks it, Grok still catches the arrival.
- **VINs** come from the IDS stock-age report, which Taylor will update with a VIN column (first drop 18 Dec morning).
- Only **Service** and **Forklift** see Mark arrived.

## Approaches considered (bays)
- **A. The deal and the move say what it's for (chosen).** A move from Lot Master carries its purpose (Service or Delivery). For a move typed in GroupMe, the sync works it out from the deal: before Wash Pad means service, after Wash Pad means delivery. A unit with no deal is routine service. Nothing extra on the sheet.
- **B. A letter in the stall on the sheet (S or D).** The sheet would say it alone, but everyone typing moves would have to keep it up.
- **C. Lot Master keeps its own record of stalls.** Quick, but the sheet and the app could disagree; the sheet stops being the source of truth.

## The design

### 1. Reading the bays (sync-lot-map)
- Find **West Bays** and **South Bays** by their labels, like the other areas. Each stall's number comes from the number cell beside it: West numbers sit in the column to the left of each stall (H, 6 at the top down to 1), South numbers in the row above each stall (row 51, 1 to 10).
  - Sandbox today: West stalls I34:L35 (6) … I44:L45 (1); South stalls J52:K57 (1) … AB52:AC57 (10); Wash Pad H32:L32 and H33:L33; Power T59…AB59.
- A stall holds a unit (stock # in its label), a **customer rig** (label starting with `CUSTOMER`), or nothing.
- Save them in the layout as two areas, `west` and `south`, each with numbered stalls. The old `service` and `bay` areas keep being read when the sheet has "Service Bays" or "Delivery Bays" (the live sheet), so both sheets work.
- **Deals:** a deal unit sitting in a West or South stall moves to **Service Bay** or **Delivery Bay**:
  1. the latest posted Lot Master move for that stock, in the same sheet (live or sandbox) and within the last 14 days, says which (Service or Delivery);
  2. if there's none (typed in GroupMe), the deal's stage decides: Sold, Pulled or Service Bay → Service Bay; Wash Pad or later → Delivery Bay.
  Deals only move forward, as today. A unit in a stall is never flagged "gone".

### 2. Moving into a stall (app and post-move)
- In the Move sheet, picking **Service Bay** or **Walkthrough/Delivery** opens two more small steps: **West or South**, then **the stall**. Stalls show as numbered tiles: open ones tappable; taken ones greyed with what's in them (a stock #, or "Customer"); the unit's current stall marked.
- The message names the stall: `#3359 TRAN 24BHX pulled for service to West 3 (Name, via Lot Master)` and `#3242 REF 250ML pulled for walkthrough/delivery to West 3 (…)`. Typed bay moves without a stall are left for the team to catch up in Lot Master (see Lotso).
- `lot_moves` records the bay set and stall.
- The Bays board shows **West n/6** and **South n/10** (customer rigs count as taken), plus Wash Pad and Power. Tapping a set opens it on the Map.
- On the Map's yard panel and stall cards, each stall shows its unit with a **Service**, **Delivery** or **Customer** chip (the existing stage icons; Customer gets a simple person icon).
- Requests for Service Bay or Walkthrough/Delivery stay as they are (any stall). Asking for a specific stall comes with Next up.

### 3. Customer rigs (Service and Forklift)
- On a free stall (its card on the Map, or the stall list that opens from the Bays board), Service or a driver taps **Occupy for a customer** and types a short note ("5th wheel, brakes").
- It posts `West 3 occupied by a customer (Name, via Lot Master: 5th wheel, brakes)`. Lotso writes `CUSTOMER – 5th wheel, brakes` into the stall.
- On an occupied stall, **Free this stall** posts `West 3 open (Name, via Lot Master)` and Lotso clears it.

### 4. Lotso (sandbox sheet)
- Knows West and South Bays and their numbered stalls.
- `… pulled for service to West 3` or `… for walkthrough/delivery to South 5`: puts the unit's label in that stall (pulling it off its spot first, as today). If that stall is taken, it says so in the log and leaves the unit where it was.
- Typed in GroupMe without a stall (`pulled for service`): Lotso leaves it alone for now and logs it; the team catches it up in Lot Master. Lot Master's own messages always name the stall, e.g. `#3242 REF 250ML pulled for walkthrough/delivery to West 3 (Taylor, via Lot Master)`.
- `West 3 occupied …` and `West 3 open …`: write or clear the customer label.
- `#3687 … arrived`: in the unit's note, replace `OTW` and its date with `Arrived MM/DD/YY` and leave the rest. A unit already marked Arrived is left alone.
- Old "Service Bays" / "Delivery Bays" labels keep working if they ever reappear.

### 5. Mark arrived (Service and Forklift)
- **Where:** on an inbound unit's Map spot card; in Move search results (where inbound units are greyed today with "can't move yet"); and a new **Expected** list in the Move tab (inbound units on spots and in Duplicates, oldest OTW date first).
- **What happens:** **Mark arrived** posts `#3687 TRAN 131RDL arrived (Name, via Lot Master)`. The next sync shows the unit as **Arrived** on the Map.
- **Then:** the sheet asks "Where's it going?" with **Stage it**, **Service bay** (picks West/South and a stall), **Power**, or **Not now**. Any choice posts that move right after.

### 6. VIN
- sync-pricing reads a **VIN** column from the IDS stock-age report (headers like "VIN", "VIN #", "VIN Number") and saves `stock → VIN` to a new table `unit_vins`, readable by signed-in work accounts only. Never into `inventory.json`.
- The app loads VINs after sign-in. Move search, the Map's search and Browse search match the last 6 or more characters (or the whole VIN), any case.
- Results and unit cards show `VIN …` with the last 8 characters, for checking against the unit.

## Order of work and rollout
1. **sync-lot-map**: read West/South stalls and customer rigs, keep the old labels; deal rule. This alone puts the bays back on the Sandbox map.
2. **Lotso**: stalls, typed fallbacks, occupy/free, arrived. Taylor pastes it.
3. **post-move and the database**: stall fields on `lot_moves`; accept `arrived`, `occupy` and `free` posts; `unit_vins` table.
4. **App**: stall picker, Bays board, yard panel chips, occupy/free, Mark arrived with Expected list and the next-step sheet, VIN search. Then the Move guide refresh.
5. **sync-pricing**: VIN column, once Taylor's report has it.
Each step is tested before it ships, and each deploy or push waits for Taylor's yes.

## Left to the builder
- Exact tile sizes and layout of the stall picker (phone, Duo, desktop), within the design system.
- Icon for Customer.
- How the yard panel lays out 16 stalls on a phone.
- Database column names and checks.

## Open questions
None. Approved by Taylor 17 Dec.
