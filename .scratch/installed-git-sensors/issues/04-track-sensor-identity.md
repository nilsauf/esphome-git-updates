# 04: Follow sensor renames and reject replacements

**What to build:** Renaming my Installed Git Sensor keeps it connected to the same Git Source. If it disappears or leaves the Linked Device, Firmware falls back immediately and another entity cannot take over by reusing its name.

**Blocked by:** 02 Use live Installed Commits on Firmware

**Status:** resolved

- [x] After a registry rename, the chosen sensor’s current and future readings still supply the Installed Commit, including after reload. Changes under its old entity ID have no effect.
- [x] Recheck membership and eligibility on registry changes. Removing, disabling or reassigning the sensor to another device immediately restores the Installed Record even if a valid state is still present.
- [x] Reusing a removed sensor’s entity ID on the Linked Device leaves the replacement unselected. It cannot affect Firmware without an explicit new choice.
- [x] A continuous loss of eligibility produces one warning for the affected Git Source. The same sensor becoming eligible again with a valid reading restores its value immediately.
- [x] Use actual Home Assistant registry and state changes to verify these outcomes before another poll, across reload and after unload. Document how to recognize a lost selection and when to choose a replacement.

## Comments

Merged into `installed-git-sensors` in `0867900`. The [review fixes](../review.md) followed in `8067ffc`.
