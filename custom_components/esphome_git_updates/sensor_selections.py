"""Installed Git Sensor choices for one Tracked Config (ADR-0008)."""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from .git_sources import GitSource, RefKind, SensorFormat


def _digest(value: str) -> str:
    """Keep the repository URL, which may contain credentials, out of options."""
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class _Selection:
    """Where to save a choice and where it was found before a possible ref change."""

    preferred: str
    saved: str


class SensorSelections:
    """Resolve saved registry IDs as Git Sources change refs and follow modes."""

    def __init__(self, saved: Mapping[str, str]) -> None:
        self._saved = saved
        self._confirmed = {key.partition("@")[0]: key for key in saved if "@" in key}

    @property
    def registry_ids(self) -> Collection[str]:
        """All selected sensors, including any that cannot currently be read."""
        return self._saved.values()

    def registry_id(self, source: GitSource, expected: SensorFormat) -> str | None:
        """The sensor to read or preselect for this Git Source."""
        return self._saved.get(self._selection(source, expected).saved)

    def confirmed_tag(self, source: GitSource) -> bool:
        """Whether the saved choice confirms this exact ref follows versions."""
        return source.kind is RefKind.TAG and self._tag_key(source) in self._saved

    def options_for(
        self,
        picked: Mapping[GitSource, str],
        formats: Mapping[GitSource, SensorFormat] | None = None,
    ) -> dict[str, str]:
        """Save setup choices, or replace them using the last poll's formats."""
        if formats is None:
            formats = {source: source.initial_sensor_format for source in picked}
        return {
            self._selection(source, formats[source]).saved: registry_id
            for source, registry_id in picked.items()
        }

    def after_poll(self, formats: Mapping[GitSource, SensorFormat]) -> dict[str, str]:
        """Remember the exact Tag Ref until a branch takes its name."""
        updated = dict(self._saved)
        for source, expected in formats.items():
            if expected is SensorFormat.VERSION:
                choice = self._selection(source, expected)
                if choice.saved != choice.preferred and choice.saved in updated:
                    updated[choice.preferred] = updated.pop(choice.saved)
            elif expected is SensorFormat.COMMIT and self.confirmed_tag(source):
                del updated[self._tag_key(source)]
        return updated

    @staticmethod
    def _tag_key(source: GitSource) -> str:
        return f"{_digest(source.url)}@{source.ref}"

    def _selection(self, source: GitSource, expected: SensorFormat) -> _Selection:
        exact = _digest(f"{source.url}\0{source.ref or ''}")
        if source.kind is not RefKind.TAG or expected is SensorFormat.COMMIT:
            return _Selection(exact, exact)

        repository = _digest(source.url)
        confirmed = self._tag_key(source)
        keys: tuple[str, ...]
        if expected is SensorFormat.EITHER:
            # A version-shaped branch must never inherit a different ref's choice.
            keys = (exact, confirmed)
        else:
            # A Tag Ref can inherit a previous tag's choice, or the Unset Ref
            # that gained its first tag. Older entries can use just the digest.
            previous = self._confirmed.get(repository, repository)
            keys = (confirmed, previous, exact, _digest(f"{source.url}\0"))
        preferred = keys[0]
        return _Selection(preferred, next((key for key in keys if key in self._saved), preferred))
