# 06: Keep selections through ref changes

**What to build:** I can keep the same Installed Git Sensor as a repository starts publishing versions and as Install advances its Version Tag. Switching to another branch or repository requires a fresh choice.

**Blocked by:** 05 Use Installed Tags and prevent downgrades

**Status:** ready-for-agent

- [ ] After a Version Tag advances in the same repository, the original selection still supplies the Installed Tag on the next poll and after reload.
- [ ] When an Unset Ref starts following Releases or Version Tags, retain the selection and re-evaluate the state in the new format. A previously valid hash that is invalid as a version falls back to the first version followed and warns once. A valid version takes effect immediately.
- [ ] An Install that writes the first Version Tag for that Unset Ref preserves the selection. A subsequent reading for the same sensor affects the resulting Tag Ref.
- [ ] Changing the repository or branch breaks the association. State changes from the previous sensor cannot affect the new Git Source, even if its display name is the same.
- [ ] The remote and YAML continue to determine what is followed. An Unset Ref that cannot safely gain a ref continues following Latest Commit, and a version-shaped branch still uses commits.
- [ ] Exercise the mode change and fallback through public Followed Sources results. Use Home Assistant with a controlled remote and fake Device Builder to verify the first rewrite, reload and subsequent state changes. Explain in the documentation when a new choice is needed.
