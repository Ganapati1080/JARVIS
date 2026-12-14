"""Safe Git-based updater for J.A.R.V.I.S. source installations.

Updates are only applied from the current branch's configured upstream and
only when tracked working-tree files are clean. The updater never force-resets
or overwrites local tracked edits.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _git(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        shell=False,
    )


def _tracked_changes() -> str:
    result = _git("status", "--porcelain", "--untracked-files=no")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Could not inspect Git status.")
    return result.stdout.strip()


def _upstream() -> str:
    result = _git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(
            "This checkout has no upstream branch configured. Set its Git "
            "upstream before using in-app updates."
        )
    return result.stdout.strip()


def _fetch() -> None:
    result = _git("fetch", "--quiet", timeout=180)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Git could not fetch updates.")


def _behind_count(upstream: str) -> int:
    result = _git("rev-list", "--count", f"HEAD..{upstream}")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Could not compare Git revisions.")
    return int(result.stdout.strip() or "0")


def check_for_updates() -> dict:
    """Fetch the configured upstream and report whether it is ahead."""
    try:
        changes = _tracked_changes()
        _upstream()
        _fetch()
        upstream = _upstream()
        behind = _behind_count(upstream)
        if changes:
            return {
                "success": False,
                "available": behind > 0,
                "message": (
                    "Updates were checked, but installation is blocked because "
                    "tracked files have local modifications. Commit or stash "
                    "those changes before updating."
                ),
            }
        if behind:
            return {
                "success": True,
                "available": True,
                "message": f"{behind} update commit(s) are available from {upstream}.",
            }
        return {
            "success": True,
            "available": False,
            "message": f"J.A.R.V.I.S. is up to date with {upstream}.",
        }
    except (OSError, subprocess.TimeoutExpired, ValueError, RuntimeError) as exc:
        return {"success": False, "available": False, "message": str(exc)}


def install_updates() -> dict:
    """Fast-forward from the configured upstream, then refresh dependencies."""
    try:
        if _tracked_changes():
            raise RuntimeError(
                "Update cancelled: tracked files have local modifications. "
                "Commit or stash them first."
            )
        _upstream()
        _fetch()
        upstream = _upstream()
        behind = _behind_count(upstream)
        if behind == 0:
            return {
                "success": True,
                "available": False,
                "message": "J.A.R.V.I.S. is already up to date.",
            }

        pull = _git("pull", "--ff-only", timeout=300)
        if pull.returncode != 0:
            raise RuntimeError(
                pull.stderr.strip() or "Git could not fast-forward this checkout."
            )

        install = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=1800,
            check=False,
            shell=False,
        )
        if install.returncode != 0:
            detail = (install.stderr or install.stdout).strip()
            raise RuntimeError(
                "The source update was installed, but dependency installation "
                f"failed. Review this output and rerun pip install -r requirements.txt:\\n{detail[-3000:]}"
            )
        summary = pull.stdout.strip() or f"Updated from {upstream}."
        return {"success": True, "available": True, "message": summary}
    except (OSError, subprocess.TimeoutExpired, ValueError, RuntimeError) as exc:
        return {"success": False, "available": False, "message": str(exc)}
