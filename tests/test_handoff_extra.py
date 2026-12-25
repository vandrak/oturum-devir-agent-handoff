import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "skills/oturum-devir-devam/scripts/handoff.py"
CLEAN = {k: v for k, v in os.environ.items() if k != "COZUM_AGI_DIR"}


def note(date=None, branch="main", sections=True, extra=""):
    date = date or f"{datetime.now():%Y-%m-%d %H:%M}"
    body = f"# HANDOFF: demo\nupdated: {date}\nsource: test\nbranch: {branch}\n"
    if sections:
        body += "\n## Now\n- x\n\n## Open tasks\n- [ ] [user] y\n\n## Decisions (do not reopen)\n- z\n"
    return body + extra + "\nVerification: ran tests, ok\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.folder = self.root / "demo"
        self.folder.mkdir()
        self.file = self.folder / "HANDOFF.md"

    def cli(self, *args, env=None):
        return subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root), "--project", "demo", *args],
                              capture_output=True, text=True, encoding="utf-8", env={**CLEAN, **(env or {})})

    def write(self, text):
        self.file.write_text(text, encoding="utf-8", newline="\n")


class CheckTest(Base):
    def test_fresh_full_note_is_ok(self):
        self.write(note())
        out = self.cli("check", "--strict")
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ok"))

    def test_missing_sections_warn_and_strict_fails(self):
        self.write(note(sections=False))
        default = self.cli("check")
        self.assertEqual(default.returncode, 0)
        self.assertIn("warn: missing section: Open tasks", default.stdout)
        self.assertEqual(self.cli("check", "--strict").returncode, 1)

    def test_stale_and_future_dates(self):
        old = f"{datetime.now() - timedelta(days=40):%Y-%m-%d}"
        self.write(note(date=old))
        self.assertIn("stale: updated 40 days ago", self.cli("check").stdout)
        self.assertNotIn("stale", self.cli("check", "--max-age-days", "60").stdout)
        self.write(note(date=f"{datetime.now() + timedelta(days=3):%Y-%m-%d}"))
        self.assertIn("in the future", self.cli("check").stdout)

    def test_too_long_note(self):
        self.write(note(extra="- line\n" * 130))
        self.assertIn("too long", self.cli("check").stdout)

    def test_branch_must_match_repo(self):
        repo = self.root / "repo"
        repo.mkdir()
        run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)
        run("init", "-q")
        run("checkout", "-q", "-b", "feature/x")
        self.write(note(branch="main"))
        bad = self.cli("check", "--repo", str(repo))
        self.assertEqual(bad.returncode, 1)
        self.assertIn("branch mismatch: note says main, repo is on feature/x", bad.stdout)
        self.write(note(branch="feature/x"))
        self.assertEqual(self.cli("check", "--repo", str(repo)).returncode, 0)

    def test_bold_markup_and_turkish_labels(self):
        self.write("**Son güncelleme:** 2099-01-01\nkaynak: x\nDoğrulama: testler\n")
        out = self.cli("check")
        self.assertNotIn("missing field", out.stdout)

    def test_secret_in_note_fails(self):
        self.write(note(extra="token: " + "x" * 12 + "abc\n"))
        self.assertEqual(self.cli("check").returncode, 1)

    def test_empty_note_fails_cleanly(self):
        self.write("")
        out = self.cli("check")
        self.assertEqual(out.returncode, 1)
        self.assertNotIn("Traceback", out.stderr)

    def test_invalid_utf8_does_not_crash(self):
        self.file.write_bytes(b"updated: 2026-01-01\nsource: x\nVerification: \xff\xfe ok\n")
        self.assertNotIn("Traceback", self.cli("check").stderr)


class SaveRestoreTest(Base):
    def draft(self, text):
        path = self.root / "draft.md"
        path.write_text(text, encoding="utf-8", newline="\n")
        return str(path)

    def test_init_writes_lf_and_branch_line(self):
        self.assertEqual(self.cli("init").returncode, 0)
        raw = self.file.read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertIn(b"branch:", raw)
        self.assertEqual(self.cli("check", "--strict").returncode, 0)

    def test_save_backs_up_and_swaps(self):
        self.write(note(extra="- old\n"))
        out = self.cli("save", self.draft(note(extra="- new\n")))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("- new", self.file.read_text(encoding="utf-8"))
        self.assertIn("- old", (self.folder / "HANDOFF.prev.md").read_text(encoding="utf-8"))
        self.assertEqual(list(self.folder.glob(".*.tmp")), [])
        self.assertEqual(list(self.folder.glob(".*.lock")), [])

    def test_save_refuses_secret_empty_and_broken_draft(self):
        self.write(note())
        before = self.file.read_bytes()
        secret = note(extra="key: gh" + "p_" + "a" * 36 + "\n")
        for text in (secret, "", "just text\n"):
            self.assertNotEqual(self.cli("save", self.draft(text)).returncode, 0)
        self.assertEqual(self.file.read_bytes(), before)

    def test_save_stale_guard(self):
        self.write(note(extra="- v1\n"))
        sha = next(l.split(": ")[1] for l in self.cli("status").stdout.splitlines() if l.startswith("sha"))
        self.write(note(extra="- written by another session\n"))
        out = self.cli("save", self.draft(note(extra="- mine\n")), "--base-sha", sha)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("changed since you read it", out.stderr)
        self.assertIn("another session", self.file.read_text(encoding="utf-8"))

    def test_restore_keeps_replaced_note(self):
        self.write(note(extra="- first\n"))
        self.cli("save", self.draft(note(extra="- second\n")))
        out = self.cli("restore")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("- first", self.file.read_text(encoding="utf-8"))
        replaced = list(self.folder.glob("HANDOFF.replaced-*.md"))
        self.assertEqual(len(replaced), 1)
        self.assertIn("- second", replaced[0].read_text(encoding="utf-8"))

    def test_restore_without_backup_fails(self):
        self.write(note())
        self.assertNotEqual(self.cli("restore").returncode, 0)

    def test_explicit_file_option_for_repo_notes(self):
        repo_note = self.root / "repo" / "HANDOFF.md"
        repo_note.parent.mkdir()
        repo_note.write_text(note(), encoding="utf-8")
        self.assertEqual(self.cli("--file", str(repo_note), "check", "--strict").returncode, 0)
        self.cli("--file", str(repo_note), "backup")
        self.assertTrue((repo_note.parent / "HANDOFF.prev.md").exists())
        self.assertFalse((self.folder / "HANDOFF.prev.md").exists())


class ConcurrencyTest(Base):
    def test_parallel_add_error_gets_unique_ids_and_loses_nothing(self):
        procs = [subprocess.Popen([sys.executable, str(SCRIPT), "--root", str(self.root), "--project", "demo",
                                   "add-error", f"symptom {i}", "cause", "fix"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=CLEAN)
                 for i in range(8)]
        for proc in procs:
            proc.communicate()
            self.assertEqual(proc.returncode, 0)
        rows = [json.loads(l) for l in (self.root / "errors.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sorted(r["id"] for r in rows), [f"C{n:03d}" for n in range(1, 9)])
        self.assertEqual(list(self.root.glob(".*.tmp")) + list(self.root.glob(".*.lock")), [])

    def test_stale_lock_is_taken_over(self):
        lock = self.root / ".errors.jsonl.lock"
        lock.write_text("", encoding="utf-8")
        old = datetime.now().timestamp() - 3600
        os.utime(lock, (old, old))
        self.assertEqual(self.cli("add-error", "after crash", "c", "f").returncode, 0)

    def test_parallel_log_lines_all_land(self):
        procs = [subprocess.Popen([sys.executable, str(SCRIPT), "--root", str(self.root), "--project", "demo",
                                   "log", f"entry {i}"], env=CLEAN) for i in range(6)]
        for proc in procs:
            proc.wait()
        lines = (self.folder / "HISTORY.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 6)

    def test_legacy_file_survives_until_records_are_written(self):
        legacy = self.root / "ERRORS.md"
        legacy.write_text("\n## port busy\n- Cause: c\n- Fix: f\n", encoding="utf-8")
        self.assertEqual(self.cli("add-error", "n", "c", "f").returncode, 0)
        self.assertFalse(legacy.exists())
        self.assertEqual(len(list(self.root.glob("ERRORS.md.bak-*"))), 1)

    def test_corrupt_isabet_does_not_crash(self):
        (self.root / "errors.jsonl").write_text(json.dumps({"id": "C001", "belirti": "x", "isabet": "many"}) + "\n",
                                                encoding="utf-8")
        self.assertEqual(self.cli("used-error", "C001").returncode, 0)


if __name__ == "__main__":
    unittest.main()


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


class NewFeaturesTest(Base):
    def test_init_templates(self):
        for kind, marker in (("bugfix", "Root cause"), ("feature", "Acceptance criteria"), ("review", "Findings")):
            self.file.unlink(missing_ok=True)
            self.assertEqual(self.cli("init", "--template", kind).returncode, 0)
            self.assertIn(marker, self.file.read_text(encoding="utf-8"))
        self.assertEqual(self.cli("init", "--template", "nope").returncode, 2)

    def test_check_json_and_token_budget(self):
        self.write(note(extra="- " + "word " * 200 + "\n"))
        out = self.cli("check", "--json", "--max-tokens", "50")
        data = json.loads(out.stdout)
        self.assertTrue(data["ok"])
        self.assertTrue(any("large:" in w for w in data["warnings"]))
        self.assertEqual(self.cli("check", "--strict", "--max-tokens", "50").returncode, 1)
        self.assertEqual(self.cli("check", "--strict", "--max-tokens", "0").returncode, 0)

    def test_status_json_has_tokens(self):
        self.write(note())
        data = json.loads(self.cli("status", "--json").stdout)
        self.assertEqual(set(data), {"file", "sha", "updated", "branch", "lines", "tokens"})
        self.assertGreater(data["tokens"], 0)

    def test_diff_against_backup(self):
        self.write(note())
        self.assertIn("missing", self.cli("diff").stderr)
        self.cli("backup")
        self.assertEqual(self.cli("diff").stdout.strip(), "no differences")
        self.write(note(extra="- added line\n"))
        out = self.cli("diff")
        self.assertEqual(out.returncode, 1)
        self.assertIn("+- added line", out.stdout)

    def test_draft_from_git(self):
        repo = self.root / "work"
        repo.mkdir()
        git(repo, "init", "-b", "feat-x")
        (repo / "a.txt").write_text("1\n")
        git(repo, "add", "a.txt")
        git(repo, "commit", "-m", "first change")
        (repo / "a.txt").write_text("2\n")
        git(repo, "commit", "-am", "second change")
        (repo / "b.txt").write_text("new\n")
        out = self.cli("draft", "--repo", str(repo))
        self.assertEqual(out.returncode, 0, out.stderr)
        text = out.stdout
        self.assertIn("branch: feat-x", text)
        self.assertLess(text.index("second change"), text.index("first change"))
        self.assertIn("uncommitted: ?? b.txt", text)
        draft = self.root / "d.md"
        self.assertEqual(self.cli("draft", "--repo", str(repo), "--out", str(draft)).returncode, 0)
        self.assertEqual(self.cli("--file", str(draft), "check", "--repo", str(repo)).returncode, 0)

    def test_draft_redacts_secret_like_subject(self):
        repo = self.root / "work"
        repo.mkdir()
        git(repo, "init", "-b", "main")
        (repo / "a.txt").write_text("1\n")
        git(repo, "add", "a.txt")
        fake = "gh" + "p_" + "A1b2C3d4" * 5
        git(repo, "commit", "-m", f"oops {fake}")
        out = self.cli("draft", "--repo", str(repo)).stdout
        self.assertNotIn(fake, out)
        self.assertIn("redacted", out)

    def test_draft_outside_git_fails(self):
        out = self.cli("draft", "--repo", str(self.root))
        self.assertNotEqual(out.returncode, 0)

    def test_draft_carry_over_keeps_decisions_and_open_tasks(self):
        repo = self.root / "work"
        repo.mkdir()
        git(repo, "init", "-b", "main")
        (repo / "a.txt").write_text("1\n")
        git(repo, "add", "a.txt")
        git(repo, "commit", "-m", "new commit")
        secret = "gh" + "p_" + "A1b2C3d4" * 5
        text = (f"# HANDOFF: work\nupdated: {datetime.now():%Y-%m-%d %H:%M}\n"
                f"source: test\nbranch: main\n\n## Now\n- current\n\n"
                "## Done\n- older commit\n\n## Open tasks\n"
                "- [ ] [agent] keep this task\n- [x] [agent] finished task\n"
                f"- [ ] [agent] token: {secret}\n\n"
                "## Decisions (do not reopen)\n- decision one\n- decision two\n\n"
                "Verification: ok\n")
        self.write(text)
        out = self.cli("draft", "--repo", str(repo), "--carry-over")
        self.assertEqual(out.returncode, 0, out.stderr)
        draft = out.stdout
        self.assertIn("- decision one", draft)
        self.assertIn("- decision two", draft)
        self.assertIn("- [ ] [agent] keep this task", draft)
        self.assertNotIn("finished task", draft)
        self.assertNotIn(secret, draft)
        self.assertIn("redacted", draft)
        self.assertIn("new commit", draft)
        self.assertNotIn("older commit", draft)
        path = self.root / "carry.md"
        path.write_text(draft, encoding="utf-8", newline="\n")
        self.assertEqual(self.cli("--file", str(path), "check", "--strict", "--repo", str(repo)).returncode, 0)

    def test_compact_archives_old_done_and_keeps_valid_note(self):
        items = "\n".join(f"- done item {i:02d}" for i in range(1, 26))
        text = note(extra="\n" * 130 + "\n## Done\n" + items + "\n")
        self.write(text)
        self.assertIn("too long", self.cli("check").stdout)
        dry = self.cli("compact", "--keep-done", "10", "--dry-run", "--history-file", "GECMIS.md")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("archive 15", dry.stdout)
        self.assertEqual(self.file.read_text(encoding="utf-8"), text)
        self.assertFalse((self.folder / "GECMIS.md").exists())
        out = self.cli("compact", "--keep-done", "10", "--history-file", "GECMIS.md")
        self.assertEqual(out.returncode, 0, out.stderr)
        current = self.file.read_text(encoding="utf-8")
        body = section_body(current, r"(?mi)^#+\s+done\b")
        kept = [line for line in body.splitlines() if line.strip().startswith("- done item")]
        self.assertEqual(len(kept), 10)
        self.assertEqual(kept, [f"- done item {i:02d}" for i in range(1, 11)])
        history = (self.folder / "GECMIS.md").read_text(encoding="utf-8")
        self.assertIn(f"{datetime.now():%Y-%m-%d}", history)
        for i in range(11, 26):
            self.assertIn(f"- done item {i:02d}", history)
        self.assertIn("- done item 01", (self.folder / "HANDOFF.prev.md").read_text(encoding="utf-8"))
        self.assertNotIn("\n\n\n", current)
        strict = self.cli("check", "--strict")
        self.assertEqual((strict.returncode, strict.stdout.strip()), (0, "ok"))
        self.assertEqual(self.cli("compact", "--keep-done", "10", "--history-file", "GECMIS.md").returncode, 0)
        self.assertEqual(self.file.read_text(encoding="utf-8"), current)


def section_body(text, pattern):
    import re
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if re.match(r"(?m)^#+\s+\S", line)]
    for index, start in enumerate(starts):
        if re.search(pattern, lines[start], re.I):
            end = starts[index + 1] if index + 1 < len(starts) else len(lines)
            return "\n".join(lines[start + 1:end])
    return ""
