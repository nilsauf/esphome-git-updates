---
status: accepted
---

# Prefer the Linked Device's Installed Git Sensor for each Git Source

The standard device information described in [ADR-0003](0003-integration-remembers-installed-commits.md) omits the commits and tags used in a build, but firmware can expose a sensor for each Git Source. A manual flash can leave the Installed Record out of date, so a valid reading from the selected Installed Git Sensor takes precedence for display, update checks, release notes and Install planning. Git Sources without a selected sensor keep the existing behavior.

## Choosing sensors

After the user chooses a Linked Device, setup offers one blank, optional picker per trackable Git Source. Setup skips this step if there is no Linked Device, no enabled sensor or no trackable Git Source. If setup cannot read the YAML, offer **Retry** or **Continue without sensors**. Users can add, change or clear selections later under **Configure** without losing the Tracked Config's Installed Record.

Each picker identifies the repository and ref and accepts only enabled sensors on that device. A sensor can describe only one Git Source in the Tracked Config. Preview the state and expected format when known. Warn about an unusable reading but allow saving so users can set up an offline device.

Keep the selection across sensor renames and Version Tag upgrades. When an Unset Ref starts following versions, keep the sensor and validate its reading as a version. The selection survives the Install that writes the first Version Tag.

A different repository, a different branch or a replacement sensor requires a new selection. A sensor moved to another device can no longer supply an installed value.

## Reading the installed value

The YAML and the remote still determine what the Git Source follows under [ADR-0007](0007-install-rewrites-tag-refs.md). Read the entire sensor state after trimming whitespace. Ignore attributes and reject combined strings such as `v1.4.0-3-ga1b2c3d`.

| What the Git Source follows | Expected state | Comparison |
| --- | --- | --- |
| Latest Commit, including a moving tag such as `stable` | 7–40 hexadecimal characters | An abbreviated hash matches the prefix of a full commit hash. |
| Releases or Version Tags | A Version Tag | Compare numerically. `1.4`, `1.4.0` and `v1.4.0` are equivalent. |

A valid reading counts for update checks even when the commit is uncertain. For commit details, prefer an exact tag name, then a unique equivalent match. If the commit cannot be identified, show the version change and any applicable Release text without a commit comparison.

Apply changes immediately. Sensor readings leave the Installed Record intact, and a successful Install still records what it built. If the device continues to report its old version during a reboot, the update can remain visible until the sensor catches up. This never triggers an automatic retry.

If a selected sensor is missing, unavailable, unknown or invalid for what the Source follows, use the Installed Record and log one warning per continuous problem. This keeps the combined update entity useful for the other Sources. Before the first successful Install, the record's initial estimate can temporarily hide an update.

## Planning an Install

The reading describes the installed firmware. Only the YAML and the remote can supply a build target. For example, if the device reports `v1.2` and both the YAML and the latest Release say `v1.4`, show the changes from `v1.2` to `v1.4` and build `v1.4` without rewriting the YAML.

[ADR-0007](0007-install-rewrites-tag-refs.md) rules out downgrades, but filtering the versions offered cannot protect a build triggered by a different Source. If a valid sensor reports `v1.5`, the latest Release is `v1.4` and the YAML would build `v1.3`, refuse the entire Install before writing any file. Identify the Git Source and both the reported and planned versions so the user can correct the YAML. This guard applies only when a valid sensor reading establishes that the planned Version Tag is older.
