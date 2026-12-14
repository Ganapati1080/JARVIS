"""Tests for the Git-based updater."""
import subprocess
import unittest
from unittest.mock import patch

import updater


class UpdaterTests(unittest.TestCase):
    @patch("updater._behind_count", return_value=2)
    @patch("updater._fetch")
    @patch("updater._upstream", return_value="origin/main")
    @patch("updater._tracked_changes", return_value="")
    def test_check_reports_available_updates(self, *_mocks):
        result = updater.check_for_updates()
        self.assertTrue(result["success"])
        self.assertTrue(result["available"])
        self.assertIn("2 update commit", result["message"])

    @patch("updater._behind_count", return_value=1)
    @patch("updater._fetch")
    @patch("updater._upstream", return_value="origin/main")
    @patch("updater._tracked_changes", return_value=" M jarvis_gui.py")
    def test_check_blocks_dirty_worktree(self, *_mocks):
        result = updater.check_for_updates()
        self.assertFalse(result["success"])
        self.assertTrue(result["available"])
        self.assertIn("local modifications", result["message"])

    @patch("updater._tracked_changes", return_value="")
    @patch("updater._upstream", return_value="origin/main")
    @patch("updater._fetch")
    @patch("updater._behind_count", return_value=0)
    def test_install_is_noop_when_current(self, *_mocks):
        result = updater.install_updates()
        self.assertTrue(result["success"])
        self.assertFalse(result["available"])

    @patch("updater.subprocess.run")
    @patch("updater._git")
    @patch("updater._behind_count", return_value=1)
    @patch("updater._fetch")
    @patch("updater._upstream", return_value="origin/main")
    @patch("updater._tracked_changes", return_value="")
    def test_install_uses_fast_forward_and_current_python(
        self, _changes, _upstream, _fetch, _behind, git, run
    ):
        git.return_value = subprocess.CompletedProcess(
            ["git", "pull"], 0, stdout="Already updated", stderr=""
        )
        run.return_value = subprocess.CompletedProcess(
            ["python", "-m", "pip"], 0, stdout="Installed", stderr=""
        )
        result = updater.install_updates()
        self.assertTrue(result["success"])
        git.assert_called_once_with("pull", "--ff-only", timeout=300)
        self.assertIn("-m", run.call_args.args[0])
        self.assertIn("pip", run.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
