# 08: Preserve fallback through Install and reboot

**What to build:** After upload, Firmware keeps showing what my device reports while it reboots. If the sensor drops out, I see the last successful build. A failed Install leaves the earlier fallback available for a retry.

**Blocked by:** 05 Use Installed Tags and prevent downgrades

**Status:** resolved

- [x] Changing a sensor during an Install updates what Firmware shows without changing the running plan, starting another job or delaying completion for a confirming reading.
- [x] After a successful Install, an older valid reading can keep the update visible. No automatic retry occurs. Losing the reading immediately reveals the newly recorded build and a fresh valid reading takes precedence again.
- [x] After Home Assistant restarts, the successful build still supplies the fallback. An Install resumed after restart records the commits and Version Tags it actually built on success, even if the sensor reports something else.
- [x] If compilation or upload fails after a rewrite, the YAML keeps its new ref. With the sensor unavailable, the previous Installed Record or initial estimate still shows the pending update. A retry can build the intended version without repeating the rewrite.
- [x] Verify the visible Firmware state, Device Builder files and jobs through successful, resumed and failed Installs. Cover both Installed Commit and Installed Tag fallback without inspecting serialized history.
- [x] Explain in Troubleshooting why an update may remain visible during reboot, which value appears if the sensor goes offline and how to retry a failed Install.

## Comments

Merged into `installed-git-sensors` in `13c010a`. The [review fixes](../review.md) followed in `8067ffc`.
