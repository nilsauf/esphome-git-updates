# Installed Git Sensors for ESPHome Git Updates

Status: ready-for-agent

## Problem Statement

I flashed my device outside Home Assistant. Its sensor reports v1.2 of a remote package, but my Configuration already names the latest Release, v1.4. When I add the integration, it assumes v1.4 is installed and shows no update. The same thing happens with a branch when my device is several commits behind the Latest Commit at setup.

The Linked Device already reports the Installed ESPHome Version. Its standard device information cannot identify the commit or version of each Git Source. Even after an Install, another manual flash can leave the Installed Record out of date. I need a way to say which of my device's sensors reports each Git Source.

## Solution

After I choose the Linked Device, setup offers one optional **Installed Git Sensor** per trackable Git Source. I can preview the reading, leave any picker blank and change my choices later under **Configure**.

A valid reading immediately supplies the Installed Commit or Installed Tag for the single **Firmware** update entity, its release notes and Install planning. The YAML and remote still determine what to follow and build. If the reading is unusable, the integration warns once and falls back to the Installed Record for that Git Source. If a valid reading reveals that the planned build would install an older Version Tag, the integration stops before writing any file.

## User Stories

### Setting up a Tracked Config

1. As a user adding a Tracked Config, I want to choose an Installed Git Sensor after selecting the Linked Device, so that the first update check can reflect what my device runs.
2. As a user with several Git Sources, I want one optional picker labelled with each repository and ref, so that I can tell a remote package from an external component even when their names are similar.
3. As a user whose Configuration includes other files, I want the same trackable Git Sources in setup and in the Firmware entity, so that I can select sensors for included Sources without seeing Pinned Refs or untrackable entries.
4. As a user with several ESPHome or MQTT devices, I want only enabled sensors from the Linked Device offered and accepted, so that a reading from another device cannot affect my updates.
5. As a user with several pickers, I want them initially blank and each selection reserved for one Git Source, so that I cannot accidentally apply one reading to unrelated Sources.
6. As a user whose firmware reports only some Git Sources, I want to leave any picker empty, so that the remaining Sources keep using the Installed Record.
7. As a user without a Linked Device, enabled sensors or trackable Git Sources, I want setup to skip the picker step, so that I can finish without an empty form.
8. As a user whose YAML cannot be read, I want to retry discovery or continue without sensors, so that a temporary Device Builder problem does not prevent setup.
9. As a user choosing between similarly named sensors, I want to preview the current reading and the expected format when known, so that I can check my choice before saving.
10. As a user setting up an offline device, I want to save an eligible sensor after seeing a warning about its unusable reading, so that I can finish setup before the device reconnects.

### Maintaining selections

11. As a user with an existing Tracked Config, I want to add, change or clear a selection under **Configure**, so that I keep my Firmware entity, its automations and the Installed Record.
12. As a user switching sensors, I want my change to take effect immediately without interrupting an Install, so that a previous selection cannot keep changing the displayed version.
13. As a user restarting Home Assistant or moving the Device Builder, I want my choices preserved, so that I do not have to repeat setup.
14. As a user renaming an entity, I want the selection to follow that sensor, so that a rename does not break update checks.
15. As a user replacing a sensor or moving it to another device, I want the old selection to stop supplying readings, so that an entity reusing the old name cannot take over.
16. As a user changing repositories or branches, I want to choose a sensor again, so that a reading for the previous Git Source cannot affect the new one.
17. As a user upgrading a Tag Ref, I want the selection to survive Version Tag changes in that repository, so that each Install leaves tracking intact.
18. As a user following an Unset Ref, I want to keep my selection when the repository starts publishing versions and the first Version Tag is written, so that I only need to change the sensor if its reading no longer fits.

### Reading installed firmware

19. As a user who flashed firmware manually, I want a valid sensor reading to override the Installed Record immediately, so that updates reflect what is on the device even between Git polls.
20. As a user following Latest Commit, I want to use a full or abbreviated commit hash, so that my firmware can report a short hash without causing a false update.
21. As a user following a moving tag such as stable, I want to compare commits, so that I see a change when the tag moves.
22. As a user following Releases or Version Tags, I want 1.4, 1.4.0 and v1.4.0 treated as equal, so that formatting differences do not trigger an Install.
23. As a user whose sensor includes surrounding whitespace, I want a plain value to work after trimming, so that incidental spaces do not invalidate a reading.
24. As a user whose sensor reports a mixed string or the wrong kind of value, I want the integration to ignore that reading, so that it cannot change what the Git Source follows.
25. As a user whose sensor is missing, unavailable, unknown or invalid, I want the existing Installed Record used for that Git Source, so that other Sources can still show updates.
26. As a user troubleshooting a bad reading, I want one warning per continuous problem and automatic recovery, so that I can identify the affected Git Source without repeated warnings on every poll.
27. As a user clearing a selection after a manual flash, I want the original record or initial estimate available again, so that a sensor reading cannot erase the history of successful Installs.
28. As a user with both Git and ESPHome updates, I want one Firmware entity and unchanged handling of the Installed ESPHome Version, so that my existing automations continue to work.

### Reviewing and installing updates

29. As a user reviewing an update, I want the installed version, update state, summary, release notes and Install plan to agree, so that I can tell what will change before I flash.
30. As a user reading release notes after a sensor changes, I want comparisons to start at the newly reported commit or version, so that I do not see changes from a previous reading.
31. As a user reporting a version that maps to several commits, I want the version change and applicable Release text even when commit details are uncertain, so that the notes stay useful and accurate.
32. As a user whose device reports v1.2 while the YAML already names the latest Release v1.4, I want to install v1.4 without an unnecessary rewrite, so that the device catches up to the Configuration.
33. As a user updating several Sources together, I want only the intended newer Version Tags written, so that a sensor reading cannot become a build target.
34. As a user installing an ESPHome update, I want the whole Install refused before any write if a valid sensor reveals a planned downgrade, so that updating one Source cannot silently roll back another.
35. As a user facing a refusal, I want the Git Source and both the reported and planned versions named, so that I know which YAML ref to correct.
36. As a user waiting for a reboot, I want the update to remain visible while the sensor still reports the older version, so that I can see what the device reports after upload without starting an automatic retry.
37. As a user whose sensor drops out after a successful Install, I want the newly recorded build used until the sensor recovers, so that I have a fallback even after Home Assistant restarts.
38. As a user whose Install failed after the YAML changed, I want the previous Installed Record preserved, so that I can retry the update when the sensor is unavailable.

## Implementation Decisions

### Setup and Configure

- Extend the existing setup flow after the optional Linked Device step. Skip sensor selection when there is no Linked Device or it has no enabled sensors. Otherwise discover Git Sources just as a poll would. Read the raw YAML, includes and local packages through the Device Builder. Offer **Retry** or **Continue without sensors** on a failed setup read. A successful read with no trackable Git Sources skips the step.
- Offer one blank, optional picker per distinct trackable Git Source. Identify it by repository and ref, showing an Unset Ref explicitly. Exclude Pinned Refs and untrackable entries. Preserve the existing treatment of a Source that can follow commits but cannot safely gain a ref.
- List enabled sensor entities belonging to the selected ESPHome or MQTT device. Validate eligibility and distinctness again on submission. Reject ineligible entities and duplicate choices. For an eligible sensor, show the reading and expected format when known and allow saving even when a warning indicates an unusable reading. In particular, discovery alone may not establish what an Unset Ref follows.
- Use the same choices under **Configure**, prefilled for existing selections. Adding, changing or clearing a selection updates the running entry immediately and leaves the other options, entity identity, Installed Record and any running Install intact. Preserve selections across reauthentication and Device Builder Location changes. An entry with no selections keeps its existing behavior.
- Keep labels, warnings and Install errors consistent in English and German. Explain selection, accepted states, fallback and the downgrade refusal in the setup, options and troubleshooting documentation. Keep repository credentials out of labels, logs and diagnostics.

### Identity and changes

- Persist the association between each Git Source and the selected sensor for its Tracked Config, separately from the Installed Record. Use a stable Home Assistant registry identity for the sensor so renaming it preserves the selection. Reusing an entity name does not transfer a selection to a replacement sensor. Recheck device membership and eligibility when the registry changes.
- A different repository or branch requires a new selection. Keep the choice when a Version Tag advances in the same repository, when an Unset Ref starts following versions, and when its first Version Tag is written. Re-evaluate the expected format when the Followed Source changes. For example, a hash that was valid yesterday can become unusable when the first Release appears.
- Read the current state when the entry starts or a selection changes. React to state changes and registry changes without waiting for the Git poll interval. Stop listening to replaced or cleared selections and clean up on unload. Remote polling continues to decide what each Git Source follows.

### Interpreting a reading

Use the whole trimmed sensor state. Ignore attributes. Choose the interpretation from the Followed Source, never from a guess about the value.

| What the Git Source follows | Accepted state | Effect |
| --- | --- | --- |
| Latest Commit, including a Floating Ref such as stable | 7–40 hexadecimal characters | Compare the supplied digits with the corresponding prefix of the full hash. A match means current. |
| Releases or Version Tags | A Version Tag with an optional leading v or V and one to four dot-separated non-negative integers | Compare numerically with missing parts treated as zero. Only a strictly newer version is an update. |

- A selected sensor that is missing, ineligible, unavailable, unknown, empty or invalid for the current Followed Source falls back to the Installed Record. This includes mixed strings such as v1.4.0-3-ga1b2c3d. Log one warning for that Git Source while the problem persists. A valid reading ends the problem immediately. A later failure can warn again. A Git Source with no selection uses the record without a sensor warning.
- Preserve the existing estimates until an Install succeeds. Use the Latest Commit at first discovery for commit tracking, the YAML tag for a Tag Ref, or the first version followed for an Unset Ref following versions. Keep recording successful Installs, including those resumed after a restart. Neither a sensor reading nor a failed Install overwrites this history.
- Use one consistent Installed Commit or Installed Tag throughout the Followed Sources queries, Firmware entity, comparisons and Install planning. Retain the single update entity and existing Installed ESPHome Version rules. Matching hash prefixes and equivalent Version Tags must leave the combined version and release summary free of false updates.
- Discard stale comparison details when their starting or ending commit changes. For a reported version, prefer the exact tag name, then an unambiguous equivalent match. If the commit cannot be determined reliably, omit the commit count and list. Keep the reading, the change summary and any applicable Release text.

### Planning and completing an Install

- Use the existing pre-install refresh of the Configuration and remotes together with the current readings. Plan the build from the YAML and the remote under ADR-0007. A reading describes the installed firmware and never supplies text for a YAML rewrite. Preserve all existing offline, OTA, Refresh Policy and concurrent edit checks.
- Before any YAML write, Clean Build, compile or upload, check every planned Version Tag against that Git Source's valid sensor reading. If any planned tag is older, refuse the entire Install with the Git Source, reported version and planned version. This also applies when a different Source triggered the Install. Apply this refusal only when a valid reading establishes that the planned Version Tag is older.
- Apply current readings throughout a reboot. A sensor still reporting the previous version can keep an update visible after a successful Install. If the sensor becomes unavailable, use the newly recorded build. A fresh valid reading takes precedence immediately. No sensor event starts an Install or changes an Install already underway.

## Testing Decisions

Test observable outcomes through the existing public interfaces. Exercise each rule at the highest boundary that isolates it without duplicating the full set of cases. Avoid assertions about private helpers, listener counts, cache layout or the serialized Installed Record.

### Home Assistant integration

- Follow the existing config flow, options, Linked Device and reconfiguration tests. Use the actual Home Assistant device and entity registries and state changes. Cover ESPHome and MQTT, picker scope and labels, empty choices, duplicate and cross-device submissions, offline preview, retry and continue, and changing selections on an existing entry.
- Use the existing Tracked Config helpers, local Git repositories, fake Device Builder and fake GitHub from the Git update, release note and Install tests. Exercise the Firmware entity for a Configuration with two Git Sources, only one of which has an Installed Git Sensor. Verify the state, installed and latest versions, summary and release notes before the next Git poll.
- Exercise sensor renames, replacement, device reassignment, clearing, saved choices after reload and a Device Builder Location change. Verify the emitted warning and recovery, including a second outage. Show that changing the former sensor has no effect after a selection changes.
- Follow the existing Tag Ref rewrite and pre-install refusal tests. Press Install and check the visible error, the files held by the Device Builder and whether any job started. Include a second Git Source that would otherwise rewrite a different file to prove the downgrade refusal precedes every write. Cover a successful flash with a delayed sensor report, loss of a reading after success and a failed Install after a rewrite.
- Keep the existing documentation checks for setup and options labels in sync with the flow.

### Followed Sources and Snapshot

- Follow the existing in-memory Tracked Config tests with controlled Git remotes, GitHub answers and Installed Record. Exercise the public results for displayed Sources, changes, comparisons and Install plans or refusals. Use these tests for the combinations of values that do not require Home Assistant.
- Cover the hash length boundaries, matching and mismatching prefixes, surrounding whitespace, mixed strings, numeric version equivalence and ordering, wrong formats, a moving tag and an Unset Ref switching to versions. Verify that a valid reading overrides a seed or successful Install while an unusable reading restores that fallback.
- Exercise exact tag resolution, unique equivalent tags, ambiguous commits and changes to a previous comparison. Check that applicable Release text remains when commit details are omitted. Test the decision table below, including how the result changes when a reading becomes unavailable. Confirm existing behavior for a Git Source without a selected sensor.

## Out of Scope

- Creating sensors in ESPHome firmware, reading sensor attributes, extracting hashes from mixed strings or deriving Git information from the Installed ESPHome Version.
- Using another device's sensors, using one sensor for several Git Sources, automatically choosing sensors or switching the Linked Device.
- Changing which Releases, Version Tags or commits a Git Source follows, offering updates for Pinned Refs, adding per-Source update entities or allowing sensor values to choose a build target.
- Retaining a separate history of sensor readings, waiting for confirmation after upload, starting automatic retries or changing the existing behavior for Git Sources without a sensor.
- A general downgrade policy for Git Sources without a valid sensor reading, commits or builds whose target Version Tag is unknown.

## Further Notes

ADR-0008 records the accepted decision. It extends ADR-0003 on the Installed Record and ADR-0007 on Version Tag rewrites. ADR-0005 keeps one update entity per Tracked Config and ADR-0006 governs Git Source discovery.

The following cases distinguish the version the device reports from the version an Install would build.

| Device reading | YAML | Latest Release | Expected behavior |
| --- | --- | --- | --- |
| v1.2 | v1.4 | v1.4 | Offer v1.4, show the changes since v1.2 and build without rewriting the ref. |
| 1.4.0 | v1.4 | v1.4 | Treat the versions as equal. This Git Source offers no update. |
| v1.5 | v1.3 | v1.4 | Offer no Git downgrade. Refuse even an ESPHome-triggered Install that would build v1.3, before any file changes. |
| Unavailable before the first Install | v1.4 | v1.4 | Warn once and use the initial v1.4 estimate. If the device later reports v1.2, show the update immediately. |

An initial estimate can temporarily hide a real update. A syntactically valid reading can also be misleading if the user picks the wrong sensor. For example, a temperature of 21.5 fits the Version Tag format. This is why setup previews the reading and leaves the choice to the user.
