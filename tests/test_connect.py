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

    def test_moved_app_counts_as_not_connected(self):
        connect.connect_ai("claude_desktop")
        with patch.object(connect, "mcp_command", return_value=["python3", "/new/place/mcp_server.py"]):
            self.assertFalse(connect._in_json(self.config))

    def test_restart_is_needed_until_the_app_has_our_server(self):
        app = "/Claude.app/Contents/MacOS/Claude"
        claude = "10 1 /Applications/Claude.app/Contents/MacOS/Claude\n"
        server = "python3 -B /Applications/DietDrop.app/Contents/Resources/python/dietdrop/mcp_server.py\n"
        self.assertFalse(connect.needs_restart("", app))
        self.assertTrue(connect.needs_restart(claude + "30 99 " + server, app))
        self.assertFalse(connect.needs_restart(claude + "20 10 helper\n30 20 " + server, app))

    def test_ask_ai_encodes_the_prompt_and_falls_back(self):
        calls = []

        def fake_run(command, **_):
            calls.append(command)
            return type("R", (), {"returncode": 0 if len(calls) == 2 else 1})()

        with patch.object(connect.subprocess, "run", fake_run):
            self.assertTrue(connect.ask_ai("claude_code", "讀 A&B?")["opened"])
        self.assertEqual(calls[1][1], "claude://code/new?q=%E8%AE%80%20A%26B%3F")
        with patch.object(connect.subprocess, "run", return_value=type("R", (), {"returncode": 1})()):
            self.assertFalse(connect.ask_ai("codex", "x")["opened"])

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
