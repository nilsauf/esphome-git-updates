"""The Followed Sources of one Tracked Config: what each Git Source follows, as last
seen on its remote, and what that means for the update entity and for an Install.

`FollowedSources` polls each Source's remote, and GitHub for the Releases of
those following versions, and decides anew on every poll what each follows: a
Tag Ref follows Releases, else Version Tags; an Unset Ref follows Releases,
else Version Tags, else its Latest Commit; a Floating Ref, or a Tag Ref that
turns out to be a branch, follows its Latest Commit. It seeds the installed
record with what new Sources start from, and forgets removed ones (ADR-0003).

Each poll's `Snapshot` also decides an Install of it: it plans which commits
and tags to install and which YAML to rewrite, or refuses when its pre-install
checks fail (no OTA platform, a Source following its Latest Commit without
Refresh Policy `always`, or a planned Version Tag below a sensor reading).

It also keeps GitHub's comparison of each changed Source, for release notes:
compared once while the change's two commits stay the same, asked again after a
failure, forgotten once the change is gone.

No Home Assistant imports: the remote and GitHub are ports handed in, and the
Installed Record handed in keeps its storage behind a port of its own.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import NamedTuple, Protocol

from .git_remote import GitRemoteError, RemoteRef, RemoteRefKind, RemoteTags
from .git_sources import (
    OTA_PLATFORMS,
    Discovery,
    GitSource,
    OtaStatus,
    RefKind,
    RefLocation,
    SensorFormat,
    discover_git_sources,
    is_commit_hash,
    rewritten,
    without_userinfo,
)
from .github import Comparison, GitHubError, Release
from .install import InstallPlan, YamlRewrite
from .installed_record import InstalledRecord, Seeds
from .version_tags import Version, is_version_tag
from .versions import ShownSource

_LOGGER = logging.getLogger(__name__)


class Remote(Protocol):
    """A Source's git remote."""

    async def resolve_ref(self, url: str, ref: str | None) -> RemoteRef:
        """What *ref* (None: the default branch) points to at *url*; raises
        GitRemoteError if the remote cannot be asked or has no such ref."""
        ...

    async def resolve_ref_and_tags(self, url: str, ref: str | None) -> RemoteTags:
        """What *ref* (None: the default branch) points to at *url*, if anything, with
        every tag the remote has; raises GitRemoteError if the remote cannot be asked."""
        ...


class GitHub(Protocol):
    """What GitHub knows of a Source's repository, asked by its url."""

    async def releases(self, url: str) -> tuple[Release, ...]:
        """The Releases of the repository at *url*: empty when it has none or is not on
        GitHub; raises GitHubError if GitHub cannot be asked."""
        ...

    async def compare(self, url: str, base: str, head: str) -> Comparison | None:
        """The commits of the repository at *url* after *base* up to *head*: None when it
        is not on GitHub; raises GitHubError if GitHub cannot be asked."""
        ...


@dataclass(frozen=True)
class _InstalledTag:
    """The Installed Tag and whether a sensor reports it (ADR-0008)."""

    value: str
    reported: bool

    def commit(self, tags: Mapping[str, str]) -> str | None:
        """A sensor may spell the version differently from its remote tag."""
        exact = tags.get(self.value)
        if exact is not None or not self.reported:
            return exact
        version = Version.key(self.value)
        matches = {commit for tag, commit in tags.items() if Version.key(tag) == version}
        return matches.pop() if len(matches) == 1 else None


class InstalledVersions:
    """The live Installed Git Sensor readings and the Installed Record (ADR-0008)."""

    def __init__(
        self,
        record: InstalledRecord,
        read_sensor: Callable[[GitSource, SensorFormat], str | None],
        confirmed_tag: Callable[[GitSource], bool],
        outages: _Outages,
    ) -> None:
        self._record = record
        self._read_sensor = read_sensor
        self._confirmed_tag = confirmed_tag
        self._outages = outages

    def installed_commit(self, source: GitSource, latest: str) -> str | None:
        reading = self.reading(source, SensorFormat.COMMIT)
        if reading is None:
            return self._record.installed_commit(source.key)
        commit = reading.lower()
        return latest if latest.lower().startswith(commit) else commit

    def installed_tag(self, source: GitSource) -> _InstalledTag:
        reported = self.reading(source, SensorFormat.VERSION)
        tag = reported or self._record.installed_tag(source.url) or source.ref or ""
        return _InstalledTag(tag, reported is not None)

    def unresolved_format(self, source: GitSource) -> SensorFormat:
        """A confirmed Tag Ref can have an older commit from a same-named branch."""
        if self._confirmed_tag(source):
            return SensorFormat.VERSION
        if source.kind is RefKind.TAG and self._record.installed_commit(source.key) is not None:
            return SensorFormat.COMMIT
        return source.initial_sensor_format

    def reading(self, source: GitSource, expected: SensorFormat) -> str | None:
        """A usable Installed Git Sensor reading for what this Source follows."""
        state = self._read_sensor(source, expected)
        # A continuous outage can span the first tag written for an Unset Ref.
        warning = (
            source.url if expected is not SensorFormat.COMMIT or source.ref is None else source.key
        )
        value = state.strip() if state is not None else None
        if value is not None and not expected.accepts(value):
            self._outages.failed(
                warning,
                "Installed Git Sensor for %s has no usable reading, using the Installed Record",
                source.name,
            )
            return None
        self._outages.recovered(warning, "Installed Git Sensor warning for %s cleared", source.name)
        return value


class SourceChange(NamedTuple):
    """A Git Source whose Latest Commit differs from its Installed Commit."""

    key: str
    url: str
    installed: str
    latest: str


# A ref's location, and the tag to write there.
RefMove = tuple[RefLocation, str]


@dataclass(frozen=True)
class _CommitFollowingSource:
    """A Git Source following its Latest Commit (a Floating Ref, or an Unset Ref), with
    the Latest Commit last seen on its remote."""

    source: GitSource
    latest_commit: str

    @property
    def key(self) -> str:
        return self.source.key

    def shown(self, installed: InstalledVersions, comparisons: _ComparisonCache) -> ShownSource:
        commit = installed.installed_commit(self.source, self.latest_commit)
        return ShownSource(
            self.source.name,
            commit,
            self.latest_commit,
            comparisons.get(self.key, commit, self.latest_commit),
        )

    def change(self, installed: InstalledVersions) -> SourceChange | None:
        commit = installed.installed_commit(self.source, self.latest_commit)
        return _change(self, commit, self.latest_commit)

    def recorded_commits(self) -> Mapping[str, str]:
        """The commits an Install records: the Latest Commit seen (ADR-0003)."""
        return {self.key: self.latest_commit}


@dataclass(frozen=True)
class _VersionFollowingSource:
    """A Git Source following versions (a Tag Ref, or an Unset Ref on a remote with
    Version Tags), with the Version Tags last seen on its remote and its
    repository's Releases."""

    source: GitSource
    # Each Version Tag on the remote, with the commit it points to.
    version_tags: Mapping[str, str]
    # Its Releases at GitHub's last answer: empty when it has none or is not on
    # GitHub, None while GitHub has never answered.
    releases: tuple[Release, ...] | None = ()

    @property
    def key(self) -> str:
        """Its repository, not its ref: an Install rewrites the ref (ADR-0007)."""
        return self.source.url

    def offered(self, installed: str) -> str:
        """The newest Release, or without Releases the newest Version Tag, if strictly
        newer than *installed*; else *installed*.

        Nothing newer is offered while GitHub has never answered, as it is not
        known yet which of the two the Source follows.
        """
        if self.releases is None:
            return installed
        followed = [release.tag for release in self.releases] or list(self.version_tags)
        newest = max(followed, key=Version.key, default=None)
        if newest is not None and Version.key(newest) > Version.key(installed):
            return newest
        return installed

    def seed(self) -> str | None:
        """The Installed Tag it starts from: the tag a Tag Ref names, or the version an
        Unset Ref follows, once GitHub has answered."""
        if self.source.ref is not None:
            return self.source.ref
        if self.releases is None:
            return None
        return self.offered("") or None

    def shown(self, installed: InstalledVersions, comparisons: _ComparisonCache) -> ShownSource:
        tag, offered = self._installed_and_offered(installed)
        return ShownSource(
            self.source.name,
            tag.value,
            offered,
            comparisons.get(
                self.key, tag.commit(self.version_tags), self.version_tags.get(offered)
            ),
            versions=True,
            releases=self._releases_between(tag.value, offered),
        )

    def change(self, installed: InstalledVersions) -> SourceChange | None:
        tag, offered = self._installed_and_offered(installed)
        return _change(self, tag.commit(self.version_tags), self.version_tags.get(offered))

    def recorded_commits(self) -> Mapping[str, str]:
        return {}

    def _installed_and_offered(self, installed: InstalledVersions) -> tuple[_InstalledTag, str]:
        """The Installed Tag and the one offered, with a live reading taking precedence."""
        tag = installed.installed_tag(self.source)
        return tag, self.offered(tag.value)

    def plan_tag(self, installed: _InstalledTag) -> tuple[str | None, tuple[RefLocation, ...]]:
        """The tag to record and where it needs writing (ADR-0007, ADR-0008)."""
        offered = self.offered(installed.value)
        if offered != installed.value and offered != self.source.ref:
            return offered, self.source.written_at
        if self.source.ref is not None:
            return self.source.ref, ()
        # An Unset Ref left alone builds the default branch. Preserve the old
        # estimate without ever recording a sensor reading as a build target.
        if installed.reported:
            return None, ()
        return installed.value or None, ()

    def _releases_between(self, installed: str, offered: str) -> tuple[Release, ...]:
        """The Releases newer than *installed*, up to *offered*, newest first."""
        return tuple(
            sorted(
                (
                    release
                    for release in self.releases or ()
                    if Version.key(installed) < Version.key(release.tag) <= Version.key(offered)
                ),
                key=lambda release: Version.key(release.tag),
                reverse=True,
            )
        )


type _FollowedSource = _CommitFollowingSource | _VersionFollowingSource


def _change(
    followed: _FollowedSource, installed: str | None, latest: str | None
) -> SourceChange | None:
    """The change between two commits of *followed*, if both are known and differ."""
    if installed is None or latest is None or installed == latest:
        return None
    return SourceChange(followed.key, followed.source.url, installed, latest)


@dataclass(frozen=True)
class Refusal:
    """Why an Install is refused: the translation key of the message the user is
    told, and its placeholders. The raise site adds the entry's title."""

    translation_key: str
    placeholders: Mapping[str, str]


@dataclass(frozen=True)
class PreInstallCheck:
    """What the YAML, as one poll read it, says about installing over the air."""

    ota: OtaStatus
    # The Sources following Latest Commit whose Refresh Policy is not `always` or
    # `0s`, so ESPHome may build a stale cached clone of them (ADR-0004).
    wrong_refresh_policy: tuple[GitSource, ...]

    @property
    def ota_missing(self) -> bool:
        """Whether OTA is known to be missing; a remote package may add it, so unknown is not."""
        return self.ota is OtaStatus.MISSING

    @property
    def wrong_refresh_policy_names(self) -> str:
        return ", ".join(source.name for source in self.wrong_refresh_policy)

    def refusal(self) -> Refusal | None:
        """Why an Install is refused, every failed check named; None if it may go ahead."""
        platforms = " or ".join(f"`{platform}`" for platform in OTA_PLATFORMS)
        if self.ota_missing and self.wrong_refresh_policy:
            return Refusal(
                "install_refused_missing_ota_and_refresh_policy",
                {"platforms": platforms, "sources": self.wrong_refresh_policy_names},
            )
        if self.ota_missing:
            return Refusal("install_refused_missing_ota", {"platforms": platforms})
        if self.wrong_refresh_policy:
            return Refusal(
                "install_refused_refresh_policy", {"sources": self.wrong_refresh_policy_names}
            )
        return None


@dataclass(frozen=True)
class Snapshot:
    """What one poll saw, which decides an Install of it on its own.

    Compare two to tell whether anything changed: the installed record is not
    part of the comparison.
    """

    # Each Followed Source by key: `url@ref` following Latest Commit, `url`
    # following versions (an Install rewrites the ref, ADR-0007).
    followed: Mapping[str, _FollowedSource]
    # The text of each file read, by path, which an Install rewrites.
    files: Mapping[str, str]
    # What the YAML read says about installing over the air.
    check: PreInstallCheck
    # The Installed Record and sensor readings, read when asked.
    record: InstalledVersions = field(compare=False, repr=False)
    # All trackable Git Sources, even before a remote first answers.
    sources: tuple[GitSource, ...] = ()

    def sensor_formats(self) -> Mapping[GitSource, SensorFormat]:
        """Each Git Source's expected reading, including unresolved refs."""
        formats = {source: self.record.unresolved_format(source) for source in self.sources}
        for each in self.followed.values():
            formats[each.source] = (
                SensorFormat.VERSION
                if isinstance(each, _VersionFollowingSource)
                else SensorFormat.COMMIT
            )
        return formats

    def install(self, port: str, clean_build: bool) -> InstallPlan | Refusal:
        """An Install as this poll showed it, or why it is refused.

        Plan from this poll's files and remotes (ADR-0007), checking every
        known Version Tag against the current reading (ADR-0008).
        """
        if (refusal := self.check.refusal()) is not None:
            return refusal
        tags: dict[str, str] = {}
        moves: dict[str, list[RefMove]] = {}
        for source, expected in self.sensor_formats().items():
            if expected is SensorFormat.COMMIT:
                continue
            followed = self.followed.get(source.url)
            if isinstance(followed, _VersionFollowingSource):
                installed = self.record.installed_tag(source)
                reported = installed.value if installed.reported else None
                planned, locations = followed.plan_tag(installed)
                if planned is None:
                    continue
                for location in locations:
                    moves.setdefault(location.file, []).append((location, planned))
            elif source.ref is not None:
                # A numeric commit prefix can look like a version until the
                # remote has confirmed what this exact ref follows.
                reported = self.record.reading(source, expected)
                if expected is SensorFormat.EITHER and reported and is_commit_hash(reported):
                    continue
                planned = source.ref
            else:
                continue
            tags[source.url] = planned
            if reported and Version.key(planned) < Version.key(reported):
                return Refusal(
                    "install_refused_downgrade",
                    {"source": source.name, "reported": reported, "planned": planned},
                )
        rewrites = tuple(
            YamlRewrite(file, rewritten(self.files[file], edits), self.files[file])
            for file, edits in moves.items()
        )
        return InstallPlan(
            _latest_commits(self.followed.values()), port, clean_build, tags=tags, rewrites=rewrites
        )


@dataclass
class _Compared:
    """One change, kept only while its two commits stay the same."""

    change: SourceChange
    comparison: Comparison | None = None


class _ComparisonCache:
    """GitHub's comparison of each change, by the key of its Source."""

    def __init__(self) -> None:
        self._compared: dict[str, _Compared] = {}

    def get(self, key: str, installed: str | None, latest: str | None) -> Comparison | None:
        """The commits from *installed* to *latest* of the Source with *key*, if GitHub
        listed them."""
        compared = self._compared.get(key)
        if compared is None:
            return None
        change = compared.change
        if change.installed != installed or change.latest != latest:
            del self._compared[key]
            return None
        return compared.comparison

    def track(self, changes: Iterable[SourceChange]) -> dict[SourceChange, _Compared]:
        """Retain pending and completed comparisons only for unchanged Sources."""
        current = {}
        for change in changes:
            previous = self._compared.get(change.key)
            current[change] = (
                previous if previous and previous.change == change else _Compared(change)
            )
        self._compared = {change.key: entry for change, entry in current.items()}
        return current


# The key GitHub's compare failures are warned about under: one for the Tracked Config.
_COMPARE = "compare"


class _Outages:
    """What cannot be asked, by key: warned about once, and logged when it can be again."""

    def __init__(self, title: Callable[[], str]) -> None:
        self._title = title
        self._failing: set[str] = set()

    def failed(self, key: str, message: str, *args: object) -> None:
        """Warn *message* (after the title) unless *key* is already failing."""
        if key not in self._failing:
            _LOGGER.warning("%s: " + message, self._title(), *args)
        self._failing.add(key)

    def recovered(self, key: str, message: str, *args: object) -> None:
        """Log *message* (after the title) if *key* was failing."""
        if key in self._failing:
            _LOGGER.info("%s: " + message, self._title(), *args)
        self._failing.discard(key)

    def keep_only(self, keys: Iterable[str]) -> None:
        """Forget every key not in *keys*."""
        self._failing &= set(keys)


def _nothing_polled(record: InstalledVersions) -> Snapshot:
    """The Snapshot before any poll: nothing followed, no file read, nothing checked."""
    return Snapshot(
        MappingProxyType({}),
        MappingProxyType({}),
        PreInstallCheck(OtaStatus.UNKNOWN, ()),
        record,
    )


class FollowedSources:
    """The Followed Sources of one Tracked Config, polled from their remotes and GitHub.

    A remote that cannot be asked keeps what was last known of it, and GitHub
    that cannot be asked keeps its last answer, so a Source does not flip
    between following Releases and Version Tags (ADR-0007). Each query combines
    the last poll with the current sensor readings and Installed Record.

    *title* gives the Tracked Config's title as it is when a message is logged.
    *read_sensor* gives the raw state, an empty string for a missing sensor, or
    None when no sensor is selected for that Source.
    """

    def __init__(
        self,
        remote: Remote,
        github: GitHub,
        record: InstalledRecord,
        title: Callable[[], str],
        read_sensor: Callable[[GitSource, SensorFormat], str | None],
        confirmed_tag: Callable[[GitSource], bool] = lambda source: False,
    ) -> None:
        self._remote = remote
        self._github = github
        self._record = record
        self._sensor_outages = _Outages(title)
        self._installed = InstalledVersions(
            record, read_sensor, confirmed_tag, self._sensor_outages
        )
        self._last = _nothing_polled(self._installed)
        # Each repository's Releases at GitHub's last answer, by url.
        self._answers: dict[str, tuple[Release, ...]] = {}
        self._comparisons = _ComparisonCache()
        # The keys of Sources whose remote fails, the urls GitHub cannot list the
        # Releases of, and whether GitHub cannot compare.
        self._remote_outages = _Outages(title)
        self._releases_outages = _Outages(title)
        self._compare_outages = _Outages(title)

    @asynccontextmanager
    async def async_poll(
        self, discovery: Discovery, files: Mapping[str, str]
    ) -> AsyncIterator[Snapshot]:
        """Ask the remote of each Source *discovery* found, and GitHub for the Releases of
        each following versions; seed new Sources and forget removed ones (ADR-0003);
        then ask GitHub to compare each change not compared yet.

        *files* is the text of each file *discovery* was read from, by path.
        Within the block, queries answer from this poll. If the block raises,
        the poll is dropped: queries, and the next poll, go back to the last
        one (the seeds and GitHub's answers stay). GitHub that cannot compare
        neither fails nor drops the poll.
        """
        previous = self._last
        self._last = await self._poll(discovery, files)
        try:
            await self.async_compare_missing()
            yield self._last
        except BaseException:
            self._last = previous
            raise

    async def async_compare_missing(self) -> bool:
        """Ask GitHub to compare each change still without a comparison; return whether
        any arrived. Only the comparisons of the changes are kept, so a change is
        compared once, and one that failed is asked for again next time."""
        wanted = {
            change: entry
            for change, entry in self._current_changes().items()
            if entry.comparison is None
        }
        results = await asyncio.gather(
            *(
                self._github.compare(change.url, change.installed, change.latest)
                for change in wanted
            ),
            return_exceptions=True,
        )
        failure: GitHubError | None = None
        arrived = False
        current = self._current_changes()
        for change, result in zip(wanted, results, strict=True):
            # A change can disappear and return while GitHub is answering.
            entry = wanted[change]
            if current.get(change) is not entry or entry.comparison is not None:
                continue
            if isinstance(result, GitHubError):
                failure = failure or result
            elif isinstance(result, BaseException):
                raise result
            elif result is not None:
                entry.comparison = result
                arrived = True
        if failure is not None:
            self._compare_outages.failed(
                _COMPARE,
                "release notes show only commit changes while GitHub cannot be asked: %s",
                failure,
            )
        elif arrived:
            # None is the adapter's answer for a url not on GitHub: GitHub was not asked.
            self._compare_outages.recovered(_COMPARE, "GitHub answers again")
        return arrived

    async def async_yaml_written(
        self, configuration: str, written: tuple[YamlRewrite, ...]
    ) -> Snapshot:
        """Carry the last poll's answers forward to the exact tags an Install wrote.

        Rediscover from the text in memory so ref locations also reflect insertions
        and length changes. Only acknowledged writes can move a Source without Git.
        """
        files = dict(self._last.files)
        for rewrite in written:
            if files.get(rewrite.file) == rewrite.expected:
                files[rewrite.file] = rewrite.content

        async def read(path: str) -> str:
            return files[path]

        discovery = await discover_git_sources(configuration, read)
        previous = self._last.followed
        followed = {}
        for source in discovery.sources:
            known = previous.get(source.key) or previous.get(source.url)
            if known is not None:
                followed[known.key] = replace(known, source=source)
        self._last = replace(
            self._last,
            sources=discovery.sources,
            files=MappingProxyType(files),
            followed=MappingProxyType(followed),
        )
        return self._last

    def shown(self) -> tuple[ShownSource, ...]:
        """Each Followed Source, installed against latest, as the entity shows it, with
        the commits GitHub listed for its change."""
        return tuple(
            followed.shown(self._installed, self._comparisons)
            for followed in self._last.followed.values()
        )

    def changes(self) -> list[SourceChange]:
        """The Followed Sources with an update whose two commits are known."""
        return list(self._current_changes())

    def _current_changes(self) -> dict[SourceChange, _Compared]:
        return self._comparisons.track(
            change
            for followed in self._last.followed.values()
            if (change := followed.change(self._installed))
        )

    async def _poll(self, discovery: Discovery, files: Mapping[str, str]) -> Snapshot:
        previous = self._last.followed
        results = await asyncio.gather(
            *(self._ask_remote(source) for source in discovery.sources),
            return_exceptions=True,
        )
        followed: dict[str, _FollowedSource] = {}
        unresolved: set[str] = set()
        for source, result in zip(discovery.sources, results, strict=True):
            if isinstance(result, GitRemoteError):
                # A changed ref could name a branch, even if it looks like a version.
                kept = previous.get(source.key)
                if kept is None and source.written_at:
                    versions = previous.get(source.url)
                    if versions is not None and versions.source.ref == source.ref:
                        kept = versions
                    else:
                        unresolved.add(source.url)
                self._remote_outages.failed(source.key, _remote_failure(kept), source.name, result)
                if kept is not None:
                    followed[kept.key] = replace(kept, source=source)
                continue
            if isinstance(result, BaseException):
                raise result
            self._remote_outages.recovered(source.key, "%s is reachable again", source.name)
            followed[result.key] = result
        self._remote_outages.keep_only(source.key for source in discovery.sources)
        self._sensor_outages.keep_only(
            key for source in discovery.sources for key in (source.url, source.key)
        )
        followed = await self._with_releases(followed, unresolved)
        await self._seed(discovery, followed)
        # Only a Source following Latest Commit can be built stale: a Pinned Ref
        # never moves, and a changed tag is a new `url@ref` in ESPHome's clone
        # cache (ADR-0004).
        following_commits = _latest_commits(followed.values())
        check = PreInstallCheck(
            discovery.ota,
            tuple(
                source
                for source in discovery.wrong_refresh_policy
                if source.key in following_commits
            ),
        )
        return Snapshot(
            MappingProxyType(followed),
            MappingProxyType(dict(files)),
            check,
            self._installed,
            discovery.sources,
        )

    async def _ask_remote(self, source: GitSource) -> _FollowedSource:
        """What *source*'s remote holds of what the Source follows.

        A Tag Ref follows the remote's Version Tags; but only the remote can tell
        a branch from a tag, and a Tag Ref that is a branch follows its Latest
        Commit, as a Floating Ref does. An Unset Ref follows versions while its
        remote has a Version Tag (a Release's tag is one) and an Install can
        insert its ref; else its Latest Commit.
        """
        if source.kind is RefKind.UNSET and source.written_at:
            remote = await self._remote.resolve_ref_and_tags(source.url, None)
            versions = _version_tags(remote.tags)
            if not versions and remote.ref is not None:
                return _CommitFollowingSource(source, remote.ref.commit)
            return _VersionFollowingSource(source, versions)
        if source.kind is not RefKind.TAG or source.ref is None:
            found = await self._remote.resolve_ref(source.url, source.ref)
            return _CommitFollowingSource(source, found.commit)
        remote = await self._remote.resolve_ref_and_tags(source.url, source.ref)
        if remote.ref is not None and remote.ref.kind is RemoteRefKind.BRANCH:
            return _CommitFollowingSource(source, remote.ref.commit)
        return _VersionFollowingSource(source, _version_tags(remote.tags))

    async def _with_releases(
        self, followed: dict[str, _FollowedSource], unresolved: set[str]
    ) -> dict[str, _FollowedSource]:
        """Keep the last answer while a changed ref awaits Git, but only use it
        for a Source known to follow versions."""
        urls = [each.key for each in _following_versions(followed.values())]
        results = await asyncio.gather(
            *(self._github.releases(url) for url in urls), return_exceptions=True
        )
        keep = unresolved.union(urls)
        answers = {url: self._answers[url] for url in keep if url in self._answers}
        for url, result in zip(urls, results, strict=True):
            if isinstance(result, GitHubError):
                self._releases_outages.failed(
                    url,
                    "cannot ask GitHub for the Releases of %s, keeping the last answer: %s",
                    without_userinfo(url),
                    result,
                )
            elif isinstance(result, BaseException):
                raise result
            else:
                self._releases_outages.recovered(
                    url, "GitHub lists the Releases of %s again", without_userinfo(url)
                )
                answers[url] = result
        self._answers = answers
        self._releases_outages.keep_only(keep)
        return {
            key: (
                replace(each, releases=answers.get(each.key))
                if isinstance(each, _VersionFollowingSource)
                else each
            )
            for key, each in followed.items()
        }

    async def _seed(self, discovery: Discovery, followed: Mapping[str, _FollowedSource]) -> None:
        """Seed new Sources and forget removed ones (ADR-0003).

        A Source following Latest Commit starts from the one seen; a Tag Ref from
        the tag the YAML names, kept while its remote cannot be asked; an Unset
        Ref following versions from the version it follows.
        """
        versioned = _following_versions(followed.values())
        await self._record.async_seed(
            Seeds(_latest_commits(followed.values()), {source.key for source in discovery.sources}),
            Seeds(
                {each.key: seed for each in versioned if (seed := each.seed())},
                {each.key for each in versioned}
                | {source.url for source in discovery.sources if source.kind is RefKind.TAG},
            ),
        )


def _remote_failure(kept: _FollowedSource | None) -> str:
    """The warning that a Source's remote cannot be asked, saying what is *kept*."""
    if isinstance(kept, _VersionFollowingSource):
        return "cannot get the Version Tags of %s, keeping the last ones known: %s"
    if kept is not None:
        return "cannot get the Latest Commit of %s, keeping the last one known: %s"
    return "cannot ask the remote of %s, nothing is known of it yet: %s"


def _version_tags(tags: Mapping[str, str]) -> dict[str, str]:
    return {tag: commit for tag, commit in tags.items() if is_version_tag(tag)}


def _latest_commits(followed: Iterable[_FollowedSource]) -> dict[str, str]:
    """The Latest Commit of each Source following one, by key."""
    commits: dict[str, str] = {}
    for each in followed:
        commits.update(each.recorded_commits())
    return commits


def _following_versions(followed: Iterable[_FollowedSource]) -> list[_VersionFollowingSource]:
    return [each for each in followed if isinstance(each, _VersionFollowingSource)]
