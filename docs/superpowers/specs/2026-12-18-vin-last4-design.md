# VIN last 4 on Move's lists and the Map (design, 18 Dec)
- **Why:** Service and drivers tell units apart and find them by the VIN plate.
- **What (Taylor, 18 Dec):** Next up (card and rows), Requests, Replacements, Staged and Sold units to move show the unit's
  model and "VIN ••8077". The Map's hover label and tap card show it for Service and Forklift (hover is desktop-only; on a
  phone the card carries it). Sales' Map is unchanged. Search unchanged (VIN search stays 6+ characters; Taylor withdrew
  the VIN filter).
- **Rule:** an inbound unit not yet marked arrived shows "VIN after arrival" in place of digits, so Mark arrived's VIN check
  still has to be read off the plate (Taylor: "perfect suggestion"). A pending arrival on this phone shows the digits.
- **Approaches:** one way (`vin4(stock)` used wherever a unit line is drawn); no new data.
