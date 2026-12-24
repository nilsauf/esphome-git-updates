"""A real git repository on disk, to stand in for a Git Source's remote."""

from __future__ import annotations

import subprocess
from pathlib import Path


class GitRepo:
    """A repository reachable at `url`, with `main` as its default branch."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True)
        self._git("init", "--quiet", "--initial-branch=main")
        self._git("config", "user.email", "test@example.com")
        self._git("config", "user.name", "Test")
        self._git("config", "commit.gpgsign", "false")
        self.push()

    @property
    def url(self) -> str:
        return self.path.as_uri()

    def push(self, branch: str = "main", message: str | None = None) -> str:
        """Add a commit to *branch* (created from the current one if new); return its sha."""
        if branch != self._git("branch", "--show-current"):
            exists = self._git("branch", "--list", branch)
            self._git("checkout", "--quiet", *([] if exists else ["-b"]), branch)
        self._git("commit", "--quiet", "--allow-empty", "-m", message or f"commit on {branch}")
        return self.latest_commit(branch)

    def tag(self, name: str) -> str:
        """Tag the current commit *name*, moving the tag there if it already exists."""
        self._git("tag", "--force", name)
        return self.latest_commit("HEAD")

    def rename_branch(self, name: str) -> None:
        """Rename the current branch so its old name can become a Tag Ref."""
        self._git("branch", "-m", name)

    def latest_commit(self, ref: str = "main") -> str:
        return self._git("rev-parse", ref)

    def commits(self, base: str, head: str) -> list[tuple[str, str]]:
        """Each commit after *base* up to *head*, oldest first, with its full message."""
        log = self._git("log", "--reverse", "--format=%H%x00%B%x1e", f"{base}..{head}")
        entries = [entry.strip("\n") for entry in log.split("\x1e")]
        return [
            (sha, message.strip())
            for sha, _, message in (entry.partition("\x00") for entry in entries if entry)
        ]

    def _git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.path, check=True, capture_output=True, text=True
        ).stdout.strip()
