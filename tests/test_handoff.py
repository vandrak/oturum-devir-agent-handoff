import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "skills/oturum-devir-devam/scripts/handoff.py"


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "demo"

    def run_cli(self, *args, project="demo"):
        return subprocess.run([sys.executable, str(SCRIPT), "--root", self.tmp.name, "--project", project, *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_init_check_and_no_overwrite(self):
        self.assertEqual(self.run_cli("init").returncode, 0)
        self.assertEqual(self.run_cli("check").returncode, 0)
        (self.folder / "HANDOFF.md").write_text("mine", encoding="utf-8")
        self.run_cli("init")
        self.assertEqual((self.folder / "HANDOFF.md").read_text(encoding="utf-8"), "mine")

    def test_backup_keeps_older_copies(self):
        self.run_cli("init")
        for text in ("one", "two"):
            (self.folder / "HANDOFF.md").write_text(text, encoding="utf-8")
            self.assertEqual(self.run_cli("backup").returncode, 0)
        self.assertEqual((self.folder / "HANDOFF.prev.md").read_text(encoding="utf-8"), "two")
        self.assertEqual(len(list(self.folder.glob("HANDOFF.prev.*.md"))), 1)

    def test_secrets_are_refused_and_not_echoed(self):
        value = "gh" + "p_" + "a" * 36
        result = self.run_cli("log", f"used {value}")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(value, result.stdout + result.stderr)
        self.assertFalse((self.folder / "HISTORY.md").exists())

    def test_prefixed_and_json_secrets_are_refused(self):
        value = "hunter2" * 2
        for line in ("OPENAI_API_" + "KEY=" + value, "DB_PASS" + "WORD=" + value, '"pass' + 'word": "' + value + '"'):
            self.assertNotEqual(self.run_cli("log", line).returncode, 0, line.split(value)[0])
        self.assertEqual(self.run_cli("log", "tok" + "en = os.getenv('X')").returncode, 0)

    def test_error_memory(self):
        self.run_cli("add-error", "port busy", "old process", "stop by PID")
        self.assertIn("stop by PID", self.run_cli("find-error", "PORT busy").stdout)
        self.assertEqual(self.run_cli("find-error", "nothing").returncode, 1)

    def test_check_accepts_marked_up_fields_and_placeholders(self):
        self.folder.mkdir()
        note = ("**guncellendi:** 2026-01-01 · kaynak: x\n- Dogrulama: testler gecti\n"
                "settings." + "apiKey: {env:MY_KEY}\n")
        (self.folder / "HANDOFF.md").write_text(note, encoding="utf-8")
        result = self.run_cli("check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_custom_file_names_and_existing_sections(self):
        errors = Path(self.tmp.name) / "HATALAR.md"
        errors.write_text("# Notes\n\n## 1. Tile shift\n- Symptom: blocks\n- Fix: use tile 0\n", encoding="utf-8")
        base = [sys.executable, str(SCRIPT), "--root", self.tmp.name, "--project", "demo",
                "--errors-file", "HATALAR.md", "--history-file", "GECMIS.md"]

        def run(*args):
            return subprocess.run([*base, *args], capture_output=True, text=True, encoding="utf-8")

        self.assertIn("use tile 0", run("find-error", "tile blocks").stdout)
        run("add-error", "port busy", "old process", "stop by PID")
        found = run("find-error", "busy PID").stdout
        self.assertIn("stop by PID", found)
        self.assertNotIn("Tile shift", found)
        run("log", "done")
        self.assertTrue((self.folder / "GECMIS.md").exists())

    def test_project_cannot_escape_root(self):
        self.assertEqual(self.run_cli("init", project="..").returncode, 2)


if __name__ == "__main__":
    unittest.main()
