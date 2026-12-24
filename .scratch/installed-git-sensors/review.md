# Installed Git Sensors review

The review covers `55a41ed...a0cfd69`. Line numbers refer to the branch before review fixes.

**Resolved in `494d6b6`, merged as `8067ffc`.** The fixes preserve the confirmed ref across restarts, narrow cache reuse to the same ref, record the YAML target after a successful Install and keep a continuous sensor outage from logging repeatedly. A preview accepts both formats when the remote has yet to confirm which applies. The changes also introduce explicit sensor formats, a coordinator operation for changing selections and a shared test helper for private repositories.

Additional setup checks found malformed Git URLs could stop discovery and uppercase hexadecimal Pinned Refs could appear as choices. Discovery now skips these entries and keeps valid Git Sources.

The merged branch passed 588 tests, the coverage check for every module, strict mypy and Ruff. Six additional Home Assistant checks covered setup through Install and Configure in English and German, branch changes during an outage, fallback after a successful Install, numeric commit prefixes and a known downgrade after restart.

## Standards

The reviewers reproduced five conflicts with the documented decisions.

- `following.py` lines 618–623 and 383–390 conflict with ADR-0007 and ADR-0008. Switching from Tag Ref `v1.0` to branch `v1.2` during a Git outage reused the old sensor. Install planned to rewrite that branch to `v1.4`. Reuse cached versions only for a confirmed ref.
- `following.py` lines 391–401 conflict with ADR-0008's downgrade rule. With no remote answer after restart, a numeric commit `1234567` for branch `v1.2` caused a downgrade refusal. Preserve the prior confirmed follow mode to distinguish commits from versions.
- `following.py` lines 391–395 conflict with ADR-0008's successful Install rule. The check used the YAML tag but omitted it from `InstallPlan.tags`. A successful `v1.4` Install left `v1.0` as the fallback after remote recovery and sensor loss. Record confirmed YAML targets.
- `following.py` lines 630–632 conflict with ADR-0008's warning rule. Only Followed Sources retained their outage status. With an unreachable remote and an invalid reading, two consecutive Install attempts logged two sensor warnings. Keep that status for discovered Git Sources.
- `sensor_flow.py` lines 23–24 conflict with ADR-0008 and the README. Setup labelled `abcdef1` unusable on branch `v1.2` before the remote answered. Allow either format until confirmed.

The standards review also raised three design concerns.

- **Primitive Obsession.** In `sensor_flow.py`, `following.py` and `git_sources.py`, `versions: bool | None` spreads three-way format decisions across preview, identity and runtime. Name those modes explicitly.
- **Duplicated Code.** In `tests/test_git_updates.py`, the private repository Git configuration around `GIT_CONFIG_VALUE_0` appears twice. Extract a helper accepting the local URL.
- **Message Chains.** In `config_flow.py`, `entry.runtime_data.git_coordinator.sensors.async_select(...)` exposes internal sensor management. Give the coordinator an operation for changing selections.

## Spec

The review reproduced four problems through the public in-memory test helpers.

- **High.** A Git outage could allow Install to overwrite a branch. The spec says “A different repository or branch requires a new selection” (line 82). After switching from tag `v1.3` to branch `v1.5`, `following.py` lines 618–623 reused the previous tags and sensor. With `v1.2` reported, Install planned to replace the branch with tag `v1.4`.
- **Medium.** A successful Install could leave stale fallback data. “If the sensor becomes unavailable, use the newly recorded build” (line 103). After a restart with Git unreachable, `following.py` lines 391–395 checked the YAML target but omitted it from the plan's tags. After a successful `v1.4` flash and remote recovery, losing the reading showed `v1.2` and offered `v1.4` again.
- **Medium.** An abbreviated commit could block an Install. “Apply this refusal only when a valid reading establishes that the planned Version Tag is older” (line 102). When a version-named branch `v1.5` could not be resolved on the first poll, `following.py` lines 391–401 interpreted commit prefix `1234567` as a version and refused the Install.
- **Low.** Setup gave a false warning for version-named branches. “Leave the format open when discovery cannot establish what a Source follows” (issue 01, line 13). `sensor_flow.py` lines 21–27 labelled `abc1234` unusable for `v1.5` before the remote distinguished a branch from a tag.

The review found no material scope creep.

The standards review raised eight findings and the spec review raised four. Both identified rewriting an unconfirmed branch as the highest risk.
