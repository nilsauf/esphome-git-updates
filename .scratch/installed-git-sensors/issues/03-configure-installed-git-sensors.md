# 03: Edit selections under Configure

**What to build:** I can add, switch or clear Installed Git Sensors for an existing Tracked Config under **Configure**. My Firmware entity, automations, other settings and any Install in progress stay intact.

**Blocked by:** 02 Use live Installed Commits on Firmware

**Status:** resolved

- [x] Show the same optional pickers as setup, prefilled from saved choices and blank for a Tracked Config with no selections. Use the same eligibility, distinctness, preview and warning rules. Allow clearing a selection whose sensor is no longer available.
- [x] Saving reads the new sensor’s current state and updates Firmware immediately without reloading the entry or waiting for a Git poll. Clearing a selection immediately restores the initial estimate or last successful Install.
- [x] Changing the old sensor after a switch or clear has no effect. Editing other options preserves the choices and editing choices preserves unrelated options, the entity ID and the Installed Record.
- [x] Saving while an Install runs leaves that Install and its plan intact. The change starts no new job.
- [x] Home Assistant flow and state tests show that selections still work after reload, reauthentication and a Device Builder Location change. Verify entries with no selections still work as before.
- [x] Provide English and German labels and warnings, update the Options documentation and check the documented labels against the flow.

## Comments

Merged into `installed-git-sensors` in `f3db9ce`. The [review fixes](../review.md) followed in `8067ffc`.
