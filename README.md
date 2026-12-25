# ESPHome Git Updates

A Home Assistant integration that offers firmware updates for ESPHome devices whose firmware pulls code from git. It watches one ESPHome Configuration per config entry and shows a single update entity for it. An update appears when the Device Builder would compile with a newer ESPHome version, when a Floating Ref (a branch) used by one of the Configuration's `external_components` or remote `packages:` gets a new commit, or when a Tag Ref or Unset Ref gets a newer Release or Version Tag. Pressing Install compiles and flashes the device over the air through the ESPHome Device Builder.

Terms used here (Tracked Config, Git Source, Floating Ref, Tag Ref, Unset Ref, Version Tag, …) are defined in [GLOSSARY.md](GLOSSARY.md).

## Requirements

- Home Assistant 2026.10.0 or newer.
- An ESPHome Device Builder: the ESPHome add-on or a standalone `esphome dashboard`.
- For the **ESPHome add-on (auto)** choice during setup: a Home Assistant install with Supervisor.

## Installation

### Marketplace (Home Assistant 2026.11 and later)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=nilsauf&repository=esphome-git-updates&category=integration)

From Home Assistant 2026.11, HACS is built into Home Assistant as the Marketplace. ESPHome Git Updates is available in the Marketplace catalog.

1. Open **Settings → Marketplace** and search for **ESPHome Git Updates**, or use the button above.
2. If this is your first time using the Marketplace, read and accept the notice.
3. Select **ESPHome Git Updates** and choose **Install**.
4. Set it up as described under [Setup](#setup).

If you installed ESPHome Git Updates through HACS before, Home Assistant moves it into the Marketplace when you upgrade to 2026.11; you do not need to reinstall.

### HACS (Home Assistant 2026.10)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nilsauf&repository=esphome-git-updates&category=integration)

ESPHome Git Updates is part of the HACS default repositories, so you do not need to add it as a custom repository.

1. Open **HACS** and search for **ESPHome Git Updates**, or use the button above.
2. Select **Download**.
3. Restart Home Assistant.
4. Set it up as described under [Setup](#setup).

If you added `https://github.com/nilsauf/esphome-git-updates` as a custom repository before, you can remove it from HACS's **Custom repositories**; the integration stays installed.

The Marketplace and HACS offer new versions of the integration itself as they are released.

### Manual

1. Copy `custom_components/esphome_git_updates` into your Home Assistant `config/custom_components` directory.
2. Restart Home Assistant.
3. Set it up as described under [Setup](#setup).

## Setup

Go to **Settings → Devices & services → Add integration** and pick **ESPHome Git Updates**. Each pass through setup adds one Tracked Config: one Configuration, with its own config entry and update entity. Add the integration again for each further Configuration.

### 1. Where the Device Builder runs

On a Home Assistant install with Supervisor, setup first asks where the Device Builder runs:

- **ESPHome add-on (auto)**: use the ESPHome add-on on this Home Assistant. The integration finds it through Supervisor and talks to it on its internal (ingress) port, so no login is needed. It asks for one field:
  - **Add-on slug** (required, default `5c53de3b_esphome`, the ESPHome add-on from the official ESPHome add-on repository). Change it only if your ESPHome add-on comes from another repository; its slug is the last part of the add-on page's address in Home Assistant (`/hassio/addon/<slug>`). If no add-on with this slug is found, setup refuses it; check the slug, or choose **Manual URL** instead.
- **Manual URL**: enter where the Device Builder runs. Use this for a standalone `esphome dashboard`, or a Device Builder on another machine.

Without Supervisor, setup goes straight to the **Manual URL** form:

- **URL** (required): the Device Builder's base URL, for example `http://192.168.1.10:6052`.
- **Username** and **Password** (optional): only needed if the Device Builder asks for a login. Leave both empty otherwise.

Setup then connects to the Device Builder and lists its Configurations. It shows an error and lets you correct the form if the Device Builder cannot be reached, refuses the username or password, or runs a version this integration does not support. It stops if the Device Builder has no Configurations.

### 2. The Configuration

Choose one **Configuration** to watch. The picker shows each friendly name (or name) alongside its YAML filename, so you can tell two devices named *Hall* apart. The entry uses the name without the filename.

The picker skips filenames that are already tracked, even if they come from another Device Builder. If all files are tracked, manage the existing entries under **Settings → Devices & services → ESPHome Git Updates**.

### 3. The Linked Device

- **Device** (optional): the device the Configuration already has in Home Assistant, from the ESPHome or MQTT integration. Only devices of those two integrations can be picked. When exactly one of them is named like the Configuration (its `esphome: name:` or friendly name), it is filled in for you.

With a Linked Device, the update entity is added to that device, the Installed ESPHome Version is the firmware version the device reports, and an Install is refused while every other entity of the device is unavailable (see [Install](#install)).

Even if the device has no sensors yet, you can link it now and [add commit sensors with ESPHome Git Tracker](#add-commit-sensors-with-esphome-git-tracker) later.

Leave **Device** empty to give the update entity a device of its own, named after the entry. The integration then assumes the device already runs the Device Builder's ESPHome version at setup, so it offers an ESPHome update only once that version changes. After that, the Installed ESPHome Version is what the last successful Install built. Installs are not checked for an offline device. To change the Linked Device later, remove the entry and add it again.

### 4. Installed Git Sensors

If your firmware reports which commits or versions it runs, choose the corresponding **Installed Git Sensors** on the Linked Device. Setup shows one optional picker for each distinct Git Source it can track, including those in local packages and included files. Each picker names the repository and ref. **Unset Ref** means the YAML leaves the ref out. Use each sensor only once.

If you're unsure, leave the field blank. The integration uses the last successful Install or an initial estimate for that Git Source. Leave every field blank to finish without a preview. You can add sensors later under **Configure**.

Setup skips this step if you have no Linked Device, no enabled sensors on it or no trackable Git Sources. If the Device Builder cannot read the YAML, choose **Retry** to read it again or **Continue without sensors** to keep the Linked Device and finish setup.

On **Check sensor readings**, verify that each sensor reports the installed value for the repository shown. A matching format alone cannot tell you that the sensor belongs to that Git Source. For example, a temperature of `21.5` also fits the version format.

Use a commit hash of 7–40 hexadecimal characters for Latest Commit, or a Version Tag such as `v1.4` or `1.4.0` for Releases and Version Tags. If the preview accepts either format, the first Git check determines which one applies.

Choose **Change selections** to correct a choice or **Save and finish setup** to start checking for updates. You can save even if the device is offline or the preview warns about an unusable reading. The integration uses the Installed Record until the sensor reports a valid value.

After setup, look for **Firmware** on the Linked Device or, if you left **Device** blank, on the new device under **ESPHome Git Updates**. Setup does not install firmware.

#### Add commit sensors with ESPHome Git Tracker

[ESPHome Git Tracker](https://github.com/nilsauf/esphome_git_tracker) is an optional ESPHome component. It adds diagnostic sensors that report the short commit hashes of the Git packages and external components used to build your firmware, including Git Tracker itself.

Add this to your device YAML in the Device Builder. If you already have an `external_components:` list, append the Git Tracker entry to it and keep `git_tracker:` at the top level.

```yaml
external_components:
  - source: github://nilsauf/esphome_git_tracker@main
    components: [git_tracker]
    refresh: always

git_tracker:
```

Git Tracker itself becomes a Git Source that follows `main`. Keep [`refresh: always`](#refresh-always) so the Device Builder fetches the latest commit before each build.

Compile and flash the firmware once. When the sensors appear on the Linked Device, open **Configure → Installed Git Sensors**. For each Git Source that follows Latest Commit, choose the matching sensor by repository and ref. For example, a package from the `main` branch of `user/heating` normally gets a sensor named **user⁄heating Git-Commit**.

For Git Sources that follow Releases or Version Tags, choose a sensor that reports the installed version or leave the field blank. Git Tracker reports a commit hash even for a tagged checkout.

## Options

Open the entry's options with **Configure** on **Settings → Devices & services → ESPHome Git Updates**. Changing an option does not reload the entry, so it never interrupts a running Install.

Choose **Installed Git Sensors** to edit the selections from [setup](#4-installed-git-sensors). The pickers show Git Sources from the last successful Git poll. On **Check sensor readings**, verify the value and format, then choose **Change selections** or **Save changes**. Firmware uses the new readings immediately.

Leave a picker blank to clear its selection and use the Installed Record again. Missing or disabled sensors appear blank. If no pickers are available, **Clear sensor selections** lets you remove all saved choices after confirmation.

Choose a sensor again under **Configure** after switching repositories or branches. A branch named `v1.2` still needs a commit hash. The selection survives Version Tag upgrades, including the first tag an Install writes for an Unset Ref. When an Unset Ref starts following Releases or Version Tags, the same sensor must start reporting a version.

Choose **Install, polling and release notes** for the settings below. These open directly when there are no sensors to choose or clear.

| Option | Default | What it does |
| --- | --- | --- |
| **Clean Build** | off | Before each compile, delete the build directory, on the Device Builder and on any remote build servers it uses. It does not fetch Git Sources again: that takes `refresh: always` in the YAML (see [`refresh: always`](#refresh-always)). Applies from the next Install. |
| **Git poll interval** | 30 minutes | How often, in whole minutes (at least 1), the YAML is read again and each Git Source's remote is asked for its latest commits and tags. Saving a new interval polls right away, then at the new interval. The ESPHome version is polled every 5 minutes regardless. |
| **Upload address** | `OTA` | Where an Install uploads the firmware. `OTA` (over the air) uploads over the network to the device's own address, the one ESPHome works out from the Configuration. Enter an IP address or hostname to upload there instead, for example when the device's name does not resolve on your network. Leaving it empty means `OTA`. Applies from the next Install. |
| **GitHub token** | none | Optional. A GitHub personal access token, used only to ask GitHub for Releases and for the commits listed in the release notes. Without it, GitHub allows 60 requests an hour from your IP address, shared by every Tracked Config; with it, the limit is much higher. A fine-grained token with no permissions is enough for public repositories. Clear the field to remove the token. Git remotes themselves are polled without it. |

## Reconfigure

When the Device Builder moves (a new address, new login, or a switch between the ESPHome add-on and a standalone Device Builder), change the entry's Device Builder Location instead of removing it: on **Settings → Devices & services → ESPHome Git Updates**, open the entry's ⋮ menu and choose **Reconfigure**.

- On a Home Assistant install with Supervisor, or when the entry uses the add-on, it first asks again for **ESPHome add-on (auto)** or **Manual URL**; otherwise it opens the **Manual URL** form directly. The form of the entry's current choice is filled in with its current values.
- The fields are the same as in [setup](#1-where-the-device-builder-runs), and are checked the same way. The Device Builder at the new location must also list the entry's Configuration; if it does not, reconfigure stops and nothing is changed.
- Switching between the add-on and a URL replaces the location entirely: switching to the add-on forgets the stored URL, username and password, and switching to a URL forgets the add-on slug.
- Everything else is kept: the Tracked Config, the entry's name, its Linked Device, its options, the update entity and its entity ID, and its Installed Record (what the last Install installed). To track a different Configuration, add the integration again.

Saving reloads the entry. That also ends a wait for new credentials (see [Troubleshooting](#waiting-for-credentials-reauthentication-and-reconfigure)).

**A running Install.** The Install runs on the Device Builder, so the reload does not stop it, but an `update.install` action still waiting for it fails with "was interrupted". After the reload the integration follows the Install again, at the new location:

- If the new location reaches the same Device Builder (for example under a new address), it still knows the Install, which is followed to the end with its progress and notification as usual.
- If it is a different Device Builder, it does not know the Install. The Install ends with the notification *\<title\>: Install outcome unknown* and nothing is recorded, so the update is still offered. The old Device Builder may still finish flashing the device. Install again once it has.

## Removal

To stop tracking one Configuration, remove its entry: on **Settings → Devices & services → ESPHome Git Updates**, open the entry's ⋮ menu and choose **Delete**. With the entry goes:

- its update entity, and its own device if it has no Linked Device (a Linked Device stays, as it belongs to the ESPHome or MQTT integration);
- its Installed Record: the Installed ESPHome Version, Installed Commits and Installed Tags, and any Install it was still following;
- its Repair issues.

Nothing outside Home Assistant is changed: the Configuration's YAML stays on the Device Builder as it is, including Tag Refs an Install rewrote, and the device keeps its firmware. An Install's last notification stays until you dismiss it. Adding the same Configuration again later starts a new entry with a new Installed Record.

To remove the integration itself:

1. Delete every ESPHome Git Updates entry as above.
2. Uninstall **ESPHome Git Updates** from **Settings → Marketplace** (or, on 2026.10, in HACS open its menu (⋮) and choose **Remove**). For a manual install, delete `custom_components/esphome_git_updates` from the configuration directory.
3. Restart Home Assistant.

## Requirements on the Configuration

### `ota:`

Installs are flashed over the air, so the Configuration needs an OTA platform:

```yaml
ota:
  - platform: esphome
```

(`platform: web_server` works too.) A device that has never had an `ota:` block must be flashed once over USB with it before this integration can update it.

### `refresh: always`

ESPHome reuses its cached clone of a Git Source until its Refresh Policy (`refresh`, default `1d`) runs out, so without it an Install can compile the old commit. Every Git Source that follows commits (a Floating Ref, or an Unset Ref following its Latest Commit) must set `refresh: always` (or `0s`); a Tag Ref, or an Unset Ref following versions, needs no Refresh Policy:

```yaml
external_components:
  - source:
      type: git
      url: https://github.com/example/components
      ref: main
    refresh: always

packages:
  remote:
    url: https://github.com/example/configs
    ref: main
    files: [base.yaml]
    refresh: always
```

Floating Refs follow their Latest Commit. These include all branches and moving tags such as `stable`. Pinned Refs name a commit and never produce an update. See [ADR-0004](docs/adr/0004-require-refresh-always.md) for why a Clean Build cannot replace `refresh: always`.

A Tag Ref such as `v1.2.3` follows the newest GitHub Release, ignoring drafts, prereleases and non-version tags. If the repository has no Releases or is hosted elsewhere, it follows the highest Version Tag on its remote.

An Unset Ref follows versions the same way, or the Latest Commit while there are no versions. The first version followed is an initial estimate of the Installed Tag. A valid Installed Git Sensor takes precedence. For example, if the first Release is `v1.5.0` and the sensor reports `v1.4.0`, Firmware offers `v1.5.0` immediately. Installing that update adds the first ref (`ref: v1.5.0` after `url:`, or `@v1.5.0` on the `github://` shorthand). An Unset Ref in a flow-style mapping (`{type: git, url: ...}`) keeps following its Latest Commit because no ref can be inserted there.

When Firmware offers a newer Version Tag and the YAML does not already name it, Install writes that tag through the Device Builder before compiling and uploading. Install updates every occurrence, including in an `!include`d or local-package file, the `@tag` of a `github://` shorthand or a substitution used only for that ref. It quotes versions YAML would read as numbers, such as `1.10`. The integration skips refs that cannot be rewritten safely and refuses the Install if a file changed since it was read (see [ADR-0007](docs/adr/0007-install-rewrites-tag-refs.md)).

## How data is updated

The integration polls the Device Builder and Git remotes. Home Assistant reports changes from the Linked Device as they happen.

- **ESPHome version, every 5 minutes.** The Device Builder is asked for its ESPHome version, the Available ESPHome Version. If the Device Builder cannot be reached, the update entity becomes unavailable until a poll reaches it again. If it cannot be reached when the integration is set up, Home Assistant retries the setup later.
- **Git Sources, every 30 minutes (the Git poll interval option, in minutes).** The integration reads the Configuration and every file it includes through the Device Builder, finds its Git Sources, and asks each Source's remote for its branches and tags. For a Tag Ref or Unset Ref on GitHub it also asks GitHub for the repository's Releases, and for each changed Source on GitHub it asks GitHub to compare the installed and latest commits, for the release notes. Changing the Git poll interval polls right away and then at the new interval. A failed poll keeps what the last good poll showed and logs why. During a Git outage the integration reuses the last answer for the same repository and ref, including a Version Tag that Install just wrote. If you change the ref yourself, Git must confirm what it follows. If GitHub cannot list Releases, the integration keeps its last answer. The update entity stays available.
- **GitHub's rate limit.** Without a token, GitHub allows 60 requests an hour from your IP address, shared by every Tracked Config. Set the GitHub token option to raise it; a fine-grained token with no permissions is enough for public repositories.
- **Release notes, when opened.** Opening the release notes asks GitHub again for any comparison still missing.
- **Install, when pressed.** An Install reads the YAML again and plans from that read (which commits and versions it installs, which Tag Refs it rewrites) before anything is compiled, so it never installs from a stale poll.

The Installed ESPHome Version comes from the Linked Device's reported firmware version, read whenever the device registry changes it, and otherwise from the last successful Install.

**Firmware** reads each selected Installed Git Sensor at startup and whenever its state changes. A valid reading immediately takes precedence over the Installed Record for that Git Source. Without a usable reading, Firmware uses the last successful Install or an initial estimate (see [ADR-0008](docs/adr/0008-prefer-installed-git-sensors.md)).

## Supported functionality

### The update entity

Each Tracked Config gets exactly one update entity, named **Firmware**, of device class firmware. It sits on the Tracked Config's Linked Device (the device from the ESPHome or MQTT integration) when there is one, else on a device of its own named after the entry (see [ADR-0005](docs/adr/0005-one-combined-entity-on-linked-device.md)). Its entity ID follows the device's name, for example `update.living_room_sensor_firmware`; on an ESPHome device, which has a Firmware update entity of its own, it may get a `_2` suffix. Check the entity ID under **Settings → Devices & services → Entities**.

The entity is `on` when any Source differs from what is installed: the ESPHome version, or any Git Source. "Differs" counts, not "newer": a Device Builder moved back to an older ESPHome also shows an update. Its attributes:

| Attribute | What it shows |
| --- | --- |
| `installed_version` | The Installed ESPHome Version, followed by each tracked Git Source's Installed Commit (shortened) or Installed Tag in parentheses, for example `2026.10.1 (components 1a2b3c4, marsrelay v1.4.0)`. Unknown while any part of it is unknown. A Configuration without tracked Git Sources shows only the ESPHome version. |
| `latest_version` | The Available ESPHome Version and each Git Source's Latest Commit or offered Version Tag. A Source following versions shows its Installed Tag until a strictly newer version is available. |
| `release_summary` | One `<source> <installed> → <latest>` part per changed Source, joined by `; `, with the commit count for a GitHub Source once GitHub has compared it, for example `components 1a2b3c4 → 5d6e7f8 (3 commits)`. Cut to 255 characters. |
| `in_progress` | `true` while an Install runs. |
| `update_percentage` | The Install's progress, 0 to 100, while it runs: compile up to 90 (a Clean Build takes the first 5), upload the rest. |

Sources are named after their repository, with `@<ref>` added when the same repository appears at two refs.

**Release notes** in the update dialog show a section for each changed Source. A GitHub Source lists each newer Release with its notes or, when it has no applicable Releases, links to the new commits if GitHub can compare them. Other Sources show the installed and latest commit or tag.

When an Installed Git Sensor reports a version, Firmware looks for an exact tag name first. If that fails, it can use equivalent tags such as `v1.2` and `1.2.0` only if they point to the same commit. If no tag matches or the matches point to different commits, the notes still show the version change and any applicable Release text. The commit count and list are omitted.

### Install

Install checks the YAML, the remotes and the current sensor readings again. The YAML and remote determine the build target. If the device reports `v1.2` and both the YAML and latest Release say `v1.4`, Firmware offers `v1.4` and builds it without rewriting the ref.

If a valid reading shows that a planned Version Tag is older than the Installed Tag, the whole Install stops before any file changes or jobs start. This also protects Git Sources when you install an ESPHome update. Once Git confirms a Tag Ref or the Device Builder accepts a Version Tag rewrite, this check still applies if Home Assistant restarts during a Git outage. A numeric reading such as `20261222` then counts as a version.

The entity supports **Install** (the `update.install` action, without `version` or `backup`) and **Skip**. An Install runs in three steps.

1. The integration reads the YAML again and checks it. Install stops if the device looks offline (every other entity of the Linked Device is unavailable), the YAML cannot be read or a check below fails.
2. The integration writes each newer Version Tag through the Device Builder if the YAML does not already name it.
3. The Device Builder runs a Clean Build if enabled, then compiles and uploads over the air to the **Upload address** (the device's own address by default). Firmware reports progress in `update_percentage`.

The action waits until the Install ends, and fails with the reason if the Install does not succeed. A failed Install, one the Device Builder deferred because the device is offline, and one that succeeded with ESPHome warnings each leave a persistent notification titled `<entry title>: <what happened>`, with the end of the build log for a failure.

If Home Assistant restarts during an Install, it resumes following the Device Builder's jobs. Sensor changes update **Firmware** without changing the running build. Once the upload succeeds, the integration records the build and finishes the Install without waiting for the device to reconnect.

### Repair issues

| Repair issue | Raised when | Clears when |
| --- | --- | --- |
| *\<title\> cannot be updated over the air* | The YAML has no `ota:` with platform `esphome` or `web_server`. Installs are refused. | The YAML has one and is read again. |
| *Git Sources of \<title\> may be built from a stale cached clone* | A Git Source that follows commits lacks `refresh: always`. Installs are refused. | Each sets `refresh: always` (or `0s`) and the YAML is read again. |
| *Unsupported Device Builder for \<title\>* | The Device Builder reports a version this integration does not support. Updates pause. | The Device Builder or the integration is updated. |
| *Unexpected answer from the Device Builder for \<title\>* | The Device Builder answers in a way this integration does not understand. Updates pause. | The Device Builder answers as expected again. |
| *Device Builder refused to read a file of \<title\>* | The Device Builder refuses to read a file the Configuration includes, so its Git Sources are no longer checked. | The file can be read again. |

The last three share one Repair issue per Tracked Config, which shows one problem at a time. While the Device Builder answers in a way this integration does not understand, the update entity is unavailable.

If a manually located Device Builder rejects the stored username and password, the integration stops connecting to it, the update entity becomes unavailable, and Home Assistant asks you to re-authenticate the entry.

## Use cases

- **A shared component repository that follows `main`.** Several devices pull `external_components` from your own repository at `ref: main` with `refresh: always`. Each push to `main` shows an update on each of those devices, with the new commits in the release notes; Install builds and flashes the commit that was latest when you pressed it.
- **A Configuration pinned to a release.** A device uses `external_components` at `ref: v1.4.0`, a Tag Ref. When the repository publishes Release `v1.5.0`, the entity offers it with its release notes, and Install rewrites the ref to `v1.5.0` in the YAML before building.
- **A fleet of devices built from one Configuration.** Several identical devices share one remote `packages:` repository. Add the integration once per device's Configuration; each device gets its own update entity, so you can install on one device first and on the rest once it works.
- **Keeping ESPHome itself current.** Even a Configuration with no Git Sources gets an update whenever the Device Builder's ESPHome version changes, with progress and a notification on failure, from the same entity as its Git Sources.

## Examples

Replace `update.living_room_sensor_firmware` with your entity's ID, and `notify.mobile_app_phone` with your own notify action.

Notify when an update is available:

```yaml
alias: Notify about ESPHome Git updates
triggers:
  - trigger: state
    entity_id: update.living_room_sensor_firmware
    from: "off"
    to: "on"
actions:
  - action: notify.mobile_app_phone
    data:
      title: Firmware update for the living room sensor
      message: >-
        {{ state_attr('update.living_room_sensor_firmware', 'release_summary')
           or state_attr('update.living_room_sensor_firmware', 'latest_version') }}
```

Install at night and report whether **Firmware** turns `off` within five minutes. The automation continues after an Install error. A slow reboot or a sensor still reporting the old version can also leave the update visible.

```yaml
alias: Install ESPHome Git updates at night
triggers:
  - trigger: time
    at: "03:00:00"
conditions:
  - condition: state
    entity_id: update.living_room_sensor_firmware
    state: "on"
actions:
  - action: update.install
    target:
      entity_id: update.living_room_sensor_firmware
    continue_on_error: true
  - wait_template: "{{ is_state('update.living_room_sensor_firmware', 'off') }}"
    timeout: "00:05:00"
    continue_on_timeout: true
  - action: notify.mobile_app_phone
    data:
      title: Living room sensor
      message: >-
        {% if wait.completed %}
          Firmware reports {{ state_attr('update.living_room_sensor_firmware', 'installed_version') }}.
        {% else %}
          The update may still be pending. Check Home Assistant notifications and the device readings.
        {% endif %}
```

Forward the integration's Install notifications (a failure, a device that was offline, an Install that succeeded with warnings) to your phone. This also covers Installs pressed by hand and Installs finished after a restart:

```yaml
alias: Forward ESPHome Git Updates install notifications
triggers:
  - trigger: persistent_notification
    update_type:
      - added
      - updated
conditions:
  - condition: template
    value_template: >-
      {{ trigger.notification.notification_id.startswith('esphome_git_updates_') }}
actions:
  - action: notify.mobile_app_phone
    data:
      title: "{{ trigger.notification.title }}"
      message: "{{ trigger.notification.message }}"
```

## Supported Configurations

The integration tracks Configurations: the device YAML files the Device Builder lists. A Configuration is supported when it meets all of these requirements (each is explained under [Requirements on the Configuration](#requirements-on-the-configuration)):

- **It has an OTA platform.** The YAML has an `ota:` entry with `platform: esphome` or `platform: web_server`, and the firmware running on the device was built with it. Without one, Installs are refused.
- **Every Git Source that follows commits sets `refresh: always`** (or `0s`). This applies to a Floating Ref, and to an Unset Ref while its repository has no Releases and no Version Tags. A Tag Ref, an Unset Ref following versions and a Pinned Ref need no Refresh Policy. Without it, Installs are refused.
- **Its Git Sources are `external_components` or remote `packages:`** that point at a git repository: a `source:` of `type: git`, a `github://` shorthand, or a remote package with `url:`. They may be written in the device YAML or in a file it pulls in with `!include` or local `packages:`.

A Configuration with no Git Sources is supported too: it gets updates when the Device Builder's ESPHome version changes.

Out of scope:

- **Devices whose firmware is not built from a Configuration the Device Builder lists**, such as firmware built with the ESPHome command line elsewhere, or a device whose YAML lives outside the Device Builder's configuration directory. Only Configurations the Device Builder lists can be picked during setup.
- **Firmware files read from disk.** The integration never uploads a prebuilt `.bin`; every Install compiles the Configuration through the Device Builder.
- **Dependencies that are not git**, such as `external_components` of `type: local`, PlatformIO `libraries:`, or ESPHome's own components. Only the ESPHome version stands for those: they update when the Device Builder's ESPHome version changes.

## Known limitations

- **One config entry per Configuration.** Each Tracked Config is its own entry with one update entity ([ADR-0001](docs/adr/0001-generic-per-config-integration.md)). Add the integration once per Configuration; adding the same Configuration twice is refused.
- **OTA is required.** Installs are only flashed over the air. A device whose running firmware has never had an `ota:` platform must be flashed once over USB (for example from the Device Builder) with one before this integration can update it.
- **`refresh: always` is required for a Git Source that follows commits** (a Floating Ref, or an Unset Ref following its Latest Commit). ESPHome would otherwise build its cached clone, up to a day old by default, and a Clean Build does not refetch Git Sources ([ADR-0004](docs/adr/0004-require-refresh-always.md)). A `github://` shorthand remote package cannot take `refresh:`; write it as a mapping with `url:`, `ref:`, `files:` and `refresh: always`.
- **Some refs cannot be tracked.** A Tag Ref is skipped, and logged as a warning (`a Git Source cannot be tracked: ...`), when its text cannot be rewritten without changing something else: a substitution that is used elsewhere or defined more than once, a ref that comes from an include's `vars:`, a ref built from several parts (such as `v${major}.${minor}`), or a repository referred to at two different refs. Write the ref as plain text, or in a substitution used only for that ref. A Git Source whose URL or ref depends on a `!secret`, and files pulled in with `!include_dir_*`, are skipped the same way. An Unset Ref written in a flow-style mapping (`{type: git, url: ...}`) or referred to in several places cannot follow versions, as no ref can be inserted safely; it follows its Latest Commit instead (and then needs `refresh: always`). Write it in block style, or give it a ref.
- **Git Sources inside a remote package are not seen.** The files of a remote `packages:` entry are not read, so only the package itself is tracked, not the `external_components` it declares ([ADR-0006](docs/adr/0006-parse-raw-yaml-not-resolved-config.md)). An `ota:` that only a remote package adds is not known either; then Installs are not refused for a missing OTA platform.
- **A Deferred Install is refused.** When the device is offline, the Device Builder would keep the firmware and flash it once the device comes back. The integration never lets it: the queued update is cleared, nothing is installed, and the Install fails with "device offline". Install again once the device is online.
- **An offline Linked Device is refused.** When every other entity of the Linked Device is unavailable, Install is refused before anything is compiled. A Linked Device with no other entities is never taken to be offline.
- **Only what the Device Builder lists is visible.** Setup offers only the Configurations the Device Builder lists, and every file is read through the Device Builder. If it refuses to read an included file, the Git Sources in it are no longer checked (see the *Device Builder refused to read a file* Repair issue below).
- **An Install can rewrite the YAML.** If the YAML needs a new Version Tag, Install writes it through the Device Builder before compiling, wherever the ref is written, including an `!include`d file or a substitution ([ADR-0007](docs/adr/0007-install-rewrites-tag-refs.md)). The first Install of a newer version for an Unset Ref adds a ref. If the file changed since it was read, the Install is refused rather than overwriting your edit.

## Troubleshooting

### An Installed Git Sensor has no usable reading

If the log names a Git Source whose sensor still shows a valid reading, check that the sensor is enabled and belongs to the Linked Device. Firmware resumes using it as soon as both conditions hold. Renaming a sensor preserves the selection. If you replace it, choose the new sensor under **Configure** even if it has the same entity ID.

For a branch or moving tag such as `stable`, check that the sensor state contains only a commit hash of 7–40 hexadecimal characters, such as `a1b2c3d`. Every digit must match the start of the Latest Commit for Firmware to consider it current. Surrounding whitespace and sensor attributes are ignored. Mixed values such as `v1.4.0-3-ga1b2c3d` are invalid.

For Releases or Version Tags, use one to four non-negative integers separated by dots, optionally prefixed with `v` or `V`. Firmware compares the numbers with missing parts set to zero. For example, `1.4`, `1.4.0` and `v1.4.0` are equal, and `v1.10` is newer than `v1.9`.

A missing, unavailable, unknown or invalid reading logs one warning for that Git Source until a valid reading arrives. Meanwhile Firmware uses the Installed Record. Before the first successful Install, the estimated Installed Commit is the Latest Commit seen at first discovery, which can hide an update after a manual flash.

The initial Installed Tag comes from the YAML or, for an Unset Ref, the first version followed.

### Install would downgrade a Git Source

If the device reports `v1.5`, the latest Release is `v1.4` and your YAML names `v1.3`, Firmware offers no Git update. Install would still build `v1.3`. Check the selected sensor under **Configure**. If the reading is correct, set the named Git Source's ref in the YAML to the installed version or a newer available tag, then retry.

### Firmware still shows an update after upload

Give the device time to reboot. **Firmware** can stay `on` while the Linked Device reports the old ESPHome version or an Installed Git Sensor reports an older commit or tag. The integration never retries automatically. If the sensor goes offline, Firmware uses the commit or tag from the last successful Install, even after a Home Assistant restart. A valid reading takes precedence again immediately.

### Compilation or upload failed after the YAML changed

The YAML keeps its new ref. The Installed Record still holds the previous successful build or the initial estimate. Check the failure notification, fix the problem and press **Install** again once the device is online. If the target is unchanged, the retry uses the updated YAML without rewriting it.

### Repair issues

Each Repair issue names the Tracked Config in its title. The pre-install checks are re-run on every Git poll (every 30 minutes by default) and at every Install, so an issue clears once the YAML is fixed and read again; to clear it sooner, change the Git poll interval option, which polls right away, or reload the entry.

- ***\<title\> cannot be updated over the air*** (missing OTA). The YAML has no `ota:` entry with platform `esphome` or `web_server`, and Installs are refused. Add one:

  ```yaml
  ota:
    - platform: esphome
  ```

  If the device has never run firmware with OTA, flash it once over USB (for example from the Device Builder).
- ***Git Sources of \<title\> may be built from a stale cached clone*** (Refresh Policy). The Git Sources it names follow commits but lack `refresh: always`, and Installs are refused. Add `refresh: always` (or `0s`) to each, next to its `source:` for `external_components` or inside the remote package's mapping. Turn a `github://` shorthand remote package into a mapping with `url:`, `ref:`, `files:` and `refresh: always`.
- ***Unsupported Device Builder for \<title\>***. The Device Builder reports a version this integration does not support, so updates for the Tracked Config pause and the update entity is unavailable. Update the ESPHome add-on or Device Builder, or update this integration. The issue clears on the next poll that the Device Builder answers as expected.
- ***Unexpected answer from the Device Builder for \<title\>***. The Device Builder sent something this integration does not understand, usually because its protocol changed; updates pause, and the issue shows the details. Update this integration or the Device Builder; if both are current, open an issue with the details and the diagnostics.
- ***Device Builder refused to read a file of \<title\>*** (refused include). The Configuration includes a file the Device Builder refused to read, so its Git Sources are no longer checked. If the file was removed or renamed, fix the `!include` or local package in the YAML. If it exists, the Device Builder probably restricts which files can be read; open an issue with the diagnostics.

The last three share one Repair issue per Tracked Config, which shows one problem at a time.

### Waiting for credentials, reauthentication and reconfigure

When a Device Builder reached by URL rejects the stored username or password, the integration logs a warning that it is asking for new credentials and pausing polls, stops connecting to the Device Builder (polls fail with `waiting for new Device Builder credentials`), makes the update entity unavailable, and Home Assistant shows **Re-authenticate** for the entry under **Settings → Devices & services**. Retrying would only get the Device Builder to answer with a rate limit, so nothing is tried until you act. An entry using the add-on has no credentials to re-enter: a rejected login is logged as an error and polling continues.

- **Reauthentication** asks only for the new username and password, checks them against the same Device Builder, saves them and reloads the entry. Use it when the Device Builder's login changed.
- **Reconfigure** (the entry's ⋮ menu → **Reconfigure**) changes the Device Builder Location itself: a new URL, new credentials, or a switch between the add-on and a URL. Saving reloads the entry, which also ends a wait for credentials. Use it when the Device Builder moved; see [Reconfigure](#reconfigure).

Both keep the Tracked Config, its entity and its Installed Record.

### The update entity is unavailable

The entity is unavailable while the Device Builder's ESPHome version cannot be polled (every 5 minutes):

- the Device Builder cannot be reached: it is stopped or restarting, its URL is wrong, or the add-on cannot be found;
- the entry is waiting for new credentials (see above);
- the Device Builder reports an unsupported version or sends an unexpected answer (see the Repair issues above).

It becomes available again with the next poll that succeeds. If the Device Builder cannot be reached when the integration is set up, Home Assistant retries the setup later. A Git poll that fails (an unreadable YAML, an unreachable git remote or GitHub) does not make the entity unavailable: it keeps what the last good poll showed and logs why. If the Device Builder moved, use [Reconfigure](#reconfigure).

### Diagnostics

To attach diagnostics to an issue, go to **Settings → Devices & services → ESPHome Git Updates**, open the entry's ⋮ menu and choose **Download diagnostics**. The download works while the Device Builder is unreachable. It contains:

- the entry's title, unique ID, data and options;
- the Device Builder Location: whether it is the add-on or a URL, and the add-on slug or the URL's scheme, host and port;
- the Available ESPHome Version and whether its last poll succeeded;
- whether the last Git poll succeeded, and each tracked Git Source with its installed and latest commit or tag and, for GitHub, the number of commits between them;
- the Installed Record: the Installed ESPHome Version, Installed Commits and Installed Tags, and the Install still running, if any;
- the Linked Device's device ID.

Redacted: the username, password and GitHub token; the Device Builder URL is cut to its scheme, host and port, and any username or password in a Git Source URL is removed. The YAML is not included.

## Releasing

One-time setup: give the GitHub repository a description, topics, and enabled issues. HACS validation fails without them.

1. Bump `version` in `custom_components/esphome_git_updates/manifest.json` and `pyproject.toml`, and commit.
2. Tag the commit `v<version>` (for example `v0.1.0`) and push the tag.

The release workflow runs the tests, hassfest and HACS validation, checks that the tag matches the manifest version, and creates the GitHub release that HACS installs from.
