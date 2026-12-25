# Keep ESPHome Git Tracker in its own repository

[ESPHome Git Tracker](https://github.com/nilsauf/esphome_git_tracker) stays in its own repository so it can evolve independently and existing device configurations keep working. ESPHome Git Updates follows the commit of the whole repository, so sharing `main` would offer firmware updates even for changes to Home Assistant translations. The two projects work together through the optional [Installed Git Sensors](0008-prefer-installed-git-sensors.md) that report commits.
