# 02: Use live Installed Commits on Firmware

**What to build:** When a manual flash leaves a Git Source behind its Latest Commit, the single Firmware entity shows that update on the first check. Subsequent readings change the entity immediately, even between Git polls.

**Blocked by:** 01 Choose Installed Git Sensors during setup

**Status:** resolved

- [x] Read the selected sensor on entry startup and on state changes. Use the whole trimmed state and ignore attributes. An unloaded entry stops reacting to events.
- [x] For a Followed Source tracking Latest Commit, accept 7–40 hexadecimal characters and compare all supplied digits with the corresponding hash prefix. Cover a branch and a Floating Ref such as a moving tag named `stable`.
- [x] A matching prefix contributes the same value to both combined versions and creates no summary line. A mismatch shows the reported Installed Commit and the remote’s Latest Commit. An Install still builds the remote commit without rewriting the Floating Ref.
- [x] A missing, ineligible, unavailable, unknown, empty, mixed or wrong-format reading immediately restores this Source’s Installed Record, initially the Latest Commit at first discovery. Readings never overwrite that fallback.
- [x] Warn once for the affected Git Source throughout a continuous problem, even across polls and changes between unusable states. Recovery is immediate and a later outage can warn again. A Git Source without a selection uses its record silently.
- [x] Use public Followed Sources results to test prefix matches and mismatches, hash lengths of 6, 7, 40 and 41 characters, whitespace and malformed states. Exercise recovery and a second outage through Home Assistant state changes.
- [x] With two Git Sources and one selection, verify Firmware’s installed and latest versions, update state and summary before the next poll. The second Source and Installed ESPHome Version keep their existing behavior. Document accepted hashes and fallback in Troubleshooting. Keep credentials out of warnings and diagnostics.

## Comments

Merged into `installed-git-sensors` in `cd3da00`. The [review fixes](../review.md) followed in `8067ffc`.
