"""A git vault for the acceptance test: a bare remote, a "mac" clone (the daemon's vault) and a
"phone" clone where the owner commits. Same shape as core's ``tests/gitrepo.py``, which is not
packaged, so it is copied here.
"""

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def git(repo: Path, *args: str) -> str:
    """Run git in ``repo`` and return stdout without trailing whitespace."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout.rstrip()


@dataclass(frozen=True)
class Vaults:
    remote: Path
    mac: Path
    phone: Path


def make_vaults(root: Path, monkeypatch: pytest.MonkeyPatch) -> Vaults:
    """Seed a bare remote with the ``Agent/`` layout and clone it twice."""
    # Isolate from the user's git config (signing, hooks, pull.rebase, ...).
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for var in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(var, raising=False)

    remote = root / "remote.git"
    git(root, "init", "-q", "--bare", "-b", "main", str(remote))
    seed = root / "seed"
    git(root, "init", "-q", "-b", "main", str(seed))
    _identify(seed)
    (seed / "Agent" / "Tasks").mkdir(parents=True)
    (seed / "Agent" / "Tasks" / ".gitkeep").write_text("")
    (seed / "README.md").write_text("vault\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "seed")
    git(seed, "push", "-q", str(remote), "main")

    clones = []
    for name in ("mac", "phone"):
        clone = root / name
        git(root, "clone", "-q", str(remote), str(clone))
        _identify(clone)
        clones.append(clone)
    return Vaults(remote=remote, mac=clones[0], phone=clones[1])


def _identify(repo: Path) -> None:
    git(repo, "config", "user.name", "owner")
    git(repo, "config", "user.email", "owner@example.com")


def phone_push(vaults: Vaults, rel: str, text: str) -> None:
    """The owner writes ``rel`` on the phone, commits and pushes."""
    git(vaults.phone, "pull", "-q", "--rebase")
    path = vaults.phone / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(vaults.phone, "add", "--", rel)
    git(vaults.phone, "commit", "-q", "-m", f"owner: {rel}")
    git(vaults.phone, "push", "-q")


def phone_read(vaults: Vaults, rel: str) -> str:
    """Pull on the phone and read ``rel``."""
    git(vaults.phone, "pull", "-q", "--rebase")
    return (vaults.phone / rel).read_text()
