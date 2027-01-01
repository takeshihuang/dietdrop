import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dietdrop import connect


class ConnectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        patcher = patch("pathlib.Path.home", return_value=self.home)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = self.home / "Library/Application Support/Claude/claude_desktop_config.json"
        self.config.parent.mkdir(parents=True)

    def test_json_config_keeps_other_servers_and_makes_a_backup(self):
        original = {"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}
        self.config.write_text(json.dumps(original), encoding="utf-8")
        connect.connect_ai("claude_desktop")
        saved = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(saved["theme"], "dark")
        self.assertEqual(saved["mcpServers"]["other"], {"command": "x"})
        self.assertTrue(saved["mcpServers"]["dietdrop"]["args"][-1].endswith("mcp_server.py"))
        backup = self.config.with_name(self.config.name + ".dietdrop-backup")
        self.assertEqual(json.loads(backup.read_text(encoding="utf-8")), original)
        status = {tool["id"]: tool for tool in connect.ai_tools()["tools"]}
        self.assertTrue(status["claude_desktop"]["connected"])

    def test_antigravity_works_without_an_existing_config(self):
        connect.connect_ai("antigravity")
        config = self.home / ".gemini/config/mcp_config.json"
        self.assertIn("dietdrop", json.loads(config.read_text(encoding="utf-8"))["mcpServers"])
        status = {tool["id"]: tool for tool in connect.ai_tools()["tools"]}
        self.assertTrue(status["antigravity"]["connected"])

    def test_broken_config_is_left_alone(self):
        self.config.write_text("{broken", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            connect.connect_ai("claude_desktop")
        self.assertEqual(self.config.read_text(encoding="utf-8"), "{broken")

    def test_refuses_while_app_runs_from_a_temporary_place(self):
        with patch.object(connect, "mcp_config", return_value={"stable_path": False}):
            with self.assertRaisesRegex(RuntimeError, "MOVE_APP_FIRST"):
                connect.connect_ai("claude_desktop")
        self.assertFalse(self.config.exists())


if __name__ == "__main__":
    unittest.main()
