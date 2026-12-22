# 01: Choose Installed Git Sensors during setup

**What to build:** After choosing a Linked Device, I can see which Git Sources the integration can track, preview what each sensor reports and save any subset of the choices. I can finish setup even if my device is offline or the Device Builder cannot read my Configuration.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] With no Linked Device or no enabled sensors on it, setup skips sensor discovery. A successful read with no trackable Git Sources also skips the pickers.
- [x] Setup discovers the same distinct Git Sources as a poll does, using the Device Builder’s raw YAML, substitutions, includes and local packages (ADR-0006). Exclude Pinned Refs and untrackable entries. Keep an Unset Ref that can follow Latest Commit but cannot safely gain a ref.
- [x] Show one blank, optional picker per distinct trackable Git Source. Name the repository and ref, explicitly identifying an Unset Ref. Any or all pickers may stay blank.
- [x] Offer only enabled sensors on the selected ESPHome or MQTT device. Recheck eligibility on submission and reject duplicate choices, disabled entities, non-sensors and sensors from other devices.
- [x] Preview the current state and the expected format when known. Leave the format open when discovery cannot establish what a Source follows. Warn about an unusable reading and allow saving an eligible sensor anyway.
- [x] On a failed read, **Retry** repeats discovery and **Continue without sensors** completes setup with no selections.
- [x] Save each association for this Tracked Config under a stable Home Assistant registry identity, separately from the Installed Record. Repository credentials stay out of labels, logs and diagnostics.
- [x] Exercise these setup outcomes with the Home Assistant registries and fake Device Builder. Provide English and German labels and warnings, document the choices and preview in Setup, and include the new labels in documentation checks.

## Comments

Merged into `installed-git-sensors` in `cb442c1`. The [review fixes](../review.md) followed in `8067ffc`.
