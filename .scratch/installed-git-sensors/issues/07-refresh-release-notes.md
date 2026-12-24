# 07: Refresh release notes from the reported version

**What to build:** When a sensor changes, I can open Firmware’s release notes immediately and see what changed from the newly reported commit or version. If a version cannot be linked to a single commit, I still see the version change and any applicable Release text.

**Blocked by:** 05 Use Installed Tags and prevent downgrades

**Status:** resolved

- [x] After a sensor changes or falls back to the Installed Record, the displayed change, summary and release notes agree before another Git poll. For v1.2 reported with v1.4 in YAML and the latest Release at v1.4, show the changes since v1.2.
- [x] Use the reported Installed Commit for a changed Source following Latest Commit. Matching prefixes and equivalent Version Tags leave no stale comparison, count or release notes section.
- [x] Resolve a reported version to a commit by preferring an exact tag name, then an unambiguous numerically equivalent match. When equivalent names point to different commits with no exact match, or no commit is known, omit the commit count and list. Keep the Installed Tag, change summary and applicable Release text.
- [x] When either end of a comparison changes, discard obsolete details and use the new endpoints for the next comparison. A late response for the older change cannot put those details back.
- [x] Test exact, equivalent, ambiguous and missing tags and changed comparison endpoints through public Followed Sources queries with controlled GitHub answers. In Home Assistant, change one selected sensor among two Git Sources and check Firmware’s versions, state, summary and release notes together.
- [x] Document why a version change can have Release text without commit details.

## Comments

Merged into `installed-git-sensors` in `9d9c86c`. The [review fixes](../review.md) followed in `8067ffc`.
