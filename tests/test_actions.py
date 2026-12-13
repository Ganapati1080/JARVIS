"""Platform-independent tests for desktop-action routing."""
import unittest
from unittest.mock import patch

import actions


class ActionRoutingTests(unittest.TestCase):
    def test_unknown_command_is_not_handled(self):
        self.assertEqual(actions.handle_action("tell me a joke"), {"handled": False})

    def test_lock_requires_confirmation(self):
        result = actions.handle_action("lock my computer")
        self.assertTrue(result["handled"])
        self.assertTrue(result["confirmation_required"])
        self.assertEqual(result["action"], "lock_computer")

    def test_confirm_lock_uses_selected_backend(self):
        with patch.object(actions, "_backend") as backend:
            backend.return_value.lock_computer.return_value = "locked"
            self.assertEqual(actions.confirm_action("lock_computer"), "locked")
            backend.return_value.lock_computer.assert_called_once_with()

    def test_media_uses_selected_backend(self):
        with patch.object(actions, "_backend") as backend:
            backend.return_value.toggle_media.return_value = "media toggled"
            result = actions.handle_action("pause the music")
            self.assertEqual(result["response"], "media toggled")
            backend.return_value.toggle_media.assert_called_once_with()

    def test_alias_routes_to_backend(self):
        with patch.object(actions, "_backend") as backend:
            backend.return_value.open_app.return_value = "opened"
            result = actions.handle_action("open visual studio code")
            self.assertEqual(result["response"], "opened")
            backend.return_value.open_app.assert_called_once_with("vscode")


if __actions__ == "__main__":
    unittest.main()
