import json
import os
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

    def run_cli(self, *args, project="demo", env=None):
        full = {k: v for k, v in os.environ.items() if k != "COZUM_AGI_DIR"}
        full.update(env or {})
        return subprocess.run([sys.executable, str(SCRIPT), "--root", self.tmp.name, "--project", project, *args],
                              capture_output=True, text=True, encoding="utf-8", env=full)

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

    def records(self, path):
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_new_format_fields_and_ids(self):
        self.assertEqual(self.run_cli("add-error", "port busy", "old process", "stop by PID",
                                      "--imza", "EADDRINUSE|port 8080").stdout.strip(), "C001")
        self.assertEqual(self.run_cli("add-error", "second", "c", "f").stdout.strip(), "C002")
        first, second = self.records(Path(self.tmp.name) / "errors.jsonl")
        self.assertEqual(sorted(first), sorted(["id", "tarih", "alan", "belirti", "imza", "kok", "cozum",
                                                "dogrulama", "etiket", "basarisiz", "isabet"]))
        self.assertEqual((first["imza"], first["basarisiz"], first["isabet"]), ("EADDRINUSE|port 8080", [], 0))
        self.assertEqual(second["id"], "C002")

    def test_find_by_signature_does_not_touch_file_and_used_error_counts(self):
        path = Path(self.tmp.name) / "errors.jsonl"
        self.run_cli("add-error", "server will not start", "old process", "stop by PID", "--imza", "listen EADDRINUSE")
        before = path.read_bytes()
        found = self.run_cli("find-error", "Error: listen EADDRINUSE :::8080")
        self.assertEqual(found.returncode, 0)
        self.assertIn("stop by PID", found.stdout)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.run_cli("used-error", "C001").returncode, 0)
        self.assertEqual(self.records(path)[0]["isabet"], 1)
        self.assertEqual(self.run_cli("used-error", "C999").returncode, 1)

    def test_short_signature_refused(self):
        result = self.run_cli("add-error", "x", "c", "f", "--imza", "oops|listen EADDRINUSE")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((Path(self.tmp.name) / "errors.jsonl").exists())

    def test_signature_word_boundary_and_turkish_folding(self):
        self.run_cli("add-error", "slow", "c", "f", "--imza", "cache hit")
        self.assertEqual(self.run_cli("find-error", "got a cachehit in log").returncode, 1)
        self.assertEqual(self.run_cli("find-error", "log: cache hit again").returncode, 0)
        self.run_cli("add-error", "tr", "c", "f", "--imza", "bağlantı reddedildi")
        self.assertEqual(self.run_cli("find-error", "BAGLANTI REDDEDILDI hatasi").returncode, 0)

    def test_unknown_fields_and_list_tags_survive(self):
        path = Path(self.tmp.name) / "errors.jsonl"
        rec = {"id": "C001", "tarih": "2026-12-09", "alan": "", "belirti": "odd", "imza": "", "kok": "k",
               "cozum": "z", "dogrulama": "", "etiket": ["alpha", "beta"], "basarisiz": [], "isabet": 0,
               "eski_imza": "old sig"}
        path.write_text(json.dumps(rec) + "\n", encoding="utf-8")
        self.assertEqual(self.run_cli("find-error", "beta").returncode, 0)
        self.run_cli("used-error", "C001")
        self.run_cli("add-error", "next", "c", "f")
        first = self.records(path)[0]
        self.assertEqual((first["eski_imza"], first["etiket"], first["isabet"]), ("old sig", ["alpha", "beta"], 1))

    def test_failed_attempts_are_shown_as_tutmadi(self):
        path = Path(self.tmp.name) / "errors.jsonl"
        record = {"id": "C007", "tarih": "2026-12-09T10:00:00", "alan": "web", "belirti": "build fails",
                  "imza": "ELIFECYCLE", "kok": "cache", "cozum": "clear cache", "dogrulama": "", "etiket": "build",
                  "basarisiz": [{"tarih": "2026-12-09", "not": "reinstall did nothing"}], "isabet": 2}
        path.write_text(json.dumps(record) + "\nnot json\n", encoding="utf-8")
        out = self.run_cli("find-error", "build fails").stdout
        self.assertIn("TUTMADI (tekrar deneme): reinstall did nothing", out)
        self.assertIn("clear cache", out)
        self.assertIn("not json", path.read_text(encoding="utf-8"))
        self.run_cli("add-error", "next", "c", "f")
        self.assertEqual(self.records_ids(path), ["C007", "C008"])

    def records_ids(self, path):
        return [json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines()
                if line.startswith("{")]

    def test_env_dir_is_used(self):
        shared = Path(self.tmp.name) / "ag"
        env = {"COZUM_AGI_DIR": str(shared)}
        self.run_cli("add-error", "disk full", "logs", "rotate", env=env)
        self.assertEqual(self.records(shared / "kayitlar.jsonl")[0]["belirti"], "disk full")
        self.assertFalse((Path(self.tmp.name) / "errors.jsonl").exists())
        self.assertIn("rotate", self.run_cli("find-error", "disk", env=env).stdout)

    def test_legacy_markdown_is_read_then_migrated_with_backup(self):
        legacy = Path(self.tmp.name) / "ERRORS.md"
        legacy.write_text("\n## port busy\n- Cause: old process\n- Fix: stop by PID\n", encoding="utf-8")
        self.assertIn("stop by PID", self.run_cli("find-error", "port").stdout)
        self.assertTrue(legacy.exists())
        self.run_cli("add-error", "new one", "c", "f")
        self.assertFalse(legacy.exists())
        self.assertEqual(len(list(Path(self.tmp.name).glob("ERRORS.md.bak-*"))), 1)
        old, new = self.records(Path(self.tmp.name) / "errors.jsonl")
        self.assertEqual((old["belirti"], old["cozum"], new["id"]), ("port busy", "stop by PID", "C002"))
        self.assertIn("stop by PID", self.run_cli("find-error", "port").stdout)

    def test_error_secrets_are_refused(self):
        value = "gh" + "p_" + "a" * 36
        self.assertNotEqual(self.run_cli("add-error", "x", value, "y").returncode, 0)
        self.assertFalse((Path(self.tmp.name) / "errors.jsonl").exists())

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
        clean = {k: v for k, v in os.environ.items() if k != "COZUM_AGI_DIR"}

        def run(*args):
            return subprocess.run([*base, *args], capture_output=True, text=True, encoding="utf-8", env=clean)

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
