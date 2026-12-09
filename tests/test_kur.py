import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
KUR = ROOT / "kur.py"
SKILL = "oturum-devir-devam"


class KurTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proj = Path(self.tmp.name) / "proj"
        self.home = Path(self.tmp.name) / "home"
        self.proj.mkdir()
        self.home.mkdir()

    def kur(self, *args):
        env = {**os.environ, "KUR_HOME": str(self.home)}
        return subprocess.run([sys.executable, str(KUR), *args], capture_output=True, text=True, encoding="utf-8",
                              env=env)

    def test_project_paths_per_target(self):
        expected = {"claude": ".claude/skills", "codex": ".agents/skills", "gemini": ".gemini/skills",
                    "opencode": ".opencode/skills", "cursor": ".cursor/skills", "copilot": ".github/skills",
                    "antigravity": ".agents/skills", "agents": ".agents/skills"}
        for target, rel in expected.items():
            with self.subTest(target=target):
                dest = self.proj / target
                dest.mkdir()
                out = self.kur("--hedef", target, "--dest", str(dest))
                self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
                self.assertTrue((dest / rel / SKILL / "SKILL.md").exists())
                self.assertTrue((dest / rel / SKILL / "scripts" / "handoff.py").exists())
                self.assertEqual(list((dest / rel).rglob("__pycache__")), [])

    def test_user_scope_uses_home(self):
        self.assertEqual(self.kur("--hedef", "agents", "--scope", "user").returncode, 0)
        self.assertTrue((self.home / ".agents/skills" / SKILL / "SKILL.md").exists())
        self.assertNotEqual(self.kur("--hedef", "antigravity", "--scope", "user").returncode, 0)

    def test_command_templates_and_placeholder(self):
        self.kur("--hedef", "claude", "--dest", str(self.proj))
        text = (self.proj / ".claude/commands/devam.md").read_text(encoding="utf-8")
        self.assertNotIn("@@SKILL_DIR@@", text)
        self.assertIn(".claude/skills/oturum-devir-devam/scripts/handoff.py", text)
        self.assertTrue((self.proj / ".claude/commands/devret.md").exists())
        self.kur("--hedef", "gemini", "--dest", str(self.proj))
        toml = (self.proj / ".gemini/commands/devam.toml").read_text(encoding="utf-8")
        self.assertIn("{{args}}", toml)
        self.assertTrue((self.proj / ".gemini/commands/devret.toml").exists())
        self.kur("--hedef", "opencode", "--dest", str(self.proj))
        self.assertTrue((self.proj / ".opencode/commands/devam.md").exists())

    def test_codex_prompts_user_only(self):
        out = self.kur("--hedef", "codex", "--dest", str(self.proj))
        self.assertIn("no project-scope command path", out.stdout)
        self.assertFalse((self.proj / ".codex").exists())
        self.kur("--hedef", "codex", "--scope", "user")
        self.assertTrue((self.home / ".codex/prompts/devam.md").exists())
        self.assertIn("/.agents/skills/", (self.home / ".codex/prompts/devam.md").read_text(encoding="utf-8")
                      .replace("\\", "/"))

    def test_rerun_is_idempotent_and_differing_needs_force(self):
        self.kur("--hedef", "agents", "--dest", str(self.proj))
        again = self.kur("--hedef", "agents", "--dest", str(self.proj))
        self.assertEqual(again.returncode, 0)
        self.assertIn("unchanged", again.stdout)
        skill_md = self.proj / ".agents/skills" / SKILL / "SKILL.md"
        skill_md.write_text("local edit", encoding="utf-8")
        refused = self.kur("--hedef", "agents", "--dest", str(self.proj))
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(skill_md.read_text(encoding="utf-8"), "local edit")
        self.assertEqual(self.kur("--hedef", "agents", "--dest", str(self.proj), "--force").returncode, 0)
        self.assertNotEqual(skill_md.read_text(encoding="utf-8"), "local edit")

    def test_dry_run_writes_nothing_and_list_works(self):
        self.kur("--hedef", "claude", "--dest", str(self.proj), "--dry-run")
        self.assertEqual(list(self.proj.iterdir()), [])
        listing = self.kur("--list").stdout
        self.assertIn("gemini", listing)
        self.assertIn(".agents/skills", listing.replace("\\", "/"))


class CommandTemplateTest(unittest.TestCase):
    def test_every_tool_has_both_commands_with_the_placeholder(self):
        for tool, ext in (("claude", "md"), ("codex", "md"), ("opencode", "md"), ("gemini", "toml")):
            for name in ("devam", "devret"):
                text = (ROOT / "commands" / tool / f"{name}.{ext}").read_text(encoding="utf-8")
                self.assertIn("@@SKILL_DIR@@/scripts/handoff.py", text, f"{tool}/{name}")

    def test_gemini_toml_parses(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib needs Python 3.11+")
        for name in ("devam", "devret"):
            data = tomllib.loads((ROOT / "commands/gemini" / f"{name}.toml").read_text(encoding="utf-8"))
            self.assertEqual(set(data), {"description", "prompt"})
            self.assertIn("{{args}}", data["prompt"])

    def test_commands_only_use_existing_subcommands(self):
        help_text = subprocess.run([sys.executable, str(ROOT / "skills/oturum-devir-devam/scripts/handoff.py"), "-h"],
                                   capture_output=True, text=True, encoding="utf-8").stdout
        for command in ("status", "save", "restore", "check", "log", "find-error", "add-error"):
            self.assertIn(command, help_text)

    def test_hook_example_calls_check_strict(self):
        hook = (ROOT / "hooks/pre-push.example").read_text(encoding="utf-8")
        self.assertIn("check --repo . --strict", hook)

    def test_agents_md_exists(self):
        self.assertTrue((ROOT / "AGENTS.md").read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    unittest.main()
