# 05: Use Installed Tags and prevent downgrades

**What to build:** When the device reports v1.2 and both my Configuration and the latest Release say v1.4, Firmware offers v1.4 and Install builds it without rewriting the ref. If a valid sensor reading shows that a planned Version Tag is older than the Installed Tag, the entire Install stops before changing a file or starting a job.

**Blocked by:** 02 Use live Installed Commits on Firmware

**Status:** resolved

- [x] For a Followed Source tracking Releases or Version Tags, accept a whole trimmed Version Tag with an optional `v` or `V` and one to four dot-separated non-negative integers. Ignore attributes. Compare numerically, treating missing parts as zero.
- [x] Only a strictly newer version is offered. With v1.4 in the YAML and on the remote, readings of `1.4`, `1.4.0` and `v1.4.0` cause no update, difference in the combined versions or summary line. Cover numeric ordering such as v1.10 after v1.9.
- [x] A missing or unusable state, including a mixed string such as `v1.4.0-3-ga1b2c3d`, restores the Installed Record with one warning per continuous problem. Before the first Install, an unavailable reading falls back to the YAML tag v1.4. A subsequent v1.2 reading immediately shows the update.
- [x] Use the same Installed Tag for the Firmware versions, state, summary, change and Install decision. Refresh the Configuration and remotes before Install and use the current reading. Only the YAML and remote supply build targets under ADR-0007. Write only intended newer Version Tags and skip a rewrite when the YAML already names the target.
- [x] Check every planned Version Tag against its valid reading. With v1.5 reported, v1.3 in YAML and v1.4 the latest Release, offer no downgrade and refuse even an ESPHome-triggered Install. The English and German errors identify the Git Source, v1.5 reported and v1.3 planned without revealing credentials.
- [x] Press Install with a second Source that would rewrite another file. Verify the fake Device Builder receives zero writes and starts no Clean Build, compile or upload. With the downgrade resolved, only the intended changes are written.
- [x] Apply this refusal only for a known, strictly older Version Tag and a valid reading. Cover unavailable readings, unselected Sources, commits and unknown targets. Existing offline, OTA, Refresh Policy and concurrent edit protections still apply.
- [x] Exercise all four cases in the spec’s decision table through public Followed Sources and Snapshot results. In Home Assistant, verify both the successful v1.2 to v1.4 Install with zero writes and the visible downgrade refusal. Document accepted versions and how readings affect Install. Explain how to correct a planned downgrade in Troubleshooting.

## Comments

Merged into `installed-git-sensors` in `9888e80`. The [review fixes](../review.md) followed in `8067ffc`.
