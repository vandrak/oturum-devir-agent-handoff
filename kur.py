#!/usr/bin/env python3
"""Install the skills (and slash-command templates) of this repo for a coding-agent CLI. Standard library only.

  python kur.py --hedef claude            # project scope, current folder
  python kur.py --hedef agents --scope user
  python kur.py --list

Targets share the Agent Skills layout (<dir>/<skill>/SKILL.md). `agents` is the common `.agents/skills` path that
Codex CLI, Gemini CLI, OpenCode, Cursor, Copilot CLI and Antigravity all read, so it is the one to pick when unsure.
"""
import argparse
import filecmp
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLACEHOLDER = "@@SKILL_DIR@@"

# target -> (project skills dir, user skills dir, project commands dir, user commands dir); None = not supported
TARGETS = {
    "claude": (".claude/skills", ".claude/skills", ".claude/commands", ".claude/commands"),
    "codex": (".agents/skills", ".agents/skills", None, ".codex/prompts"),
    "gemini": (".gemini/skills", ".gemini/skills", ".gemini/commands", ".gemini/commands"),
    "opencode": (".opencode/skills", ".config/opencode/skills", ".opencode/commands", ".config/opencode/commands"),
    "cursor": (".cursor/skills", ".cursor/skills", None, None),
    "copilot": (".github/skills", ".copilot/skills", None, None),
    "antigravity": (".agents/skills", None, None, None),
    "agents": (".agents/skills", ".agents/skills", None, None),
}
COMMAND_TOOL = {"claude": "claude", "codex": "codex", "gemini": "gemini", "opencode": "opencode"}


def home():
    return Path(os.environ.get("KUR_HOME") or Path.home())


def skills():
    base = ROOT / "skills"
    return sorted(p for p in base.iterdir() if (p / "SKILL.md").exists()) if base.exists() else []


def plan(target, scope, dest):
    project_skills, user_skills, project_cmds, user_cmds = TARGETS[target]
    base = Path(dest) if scope == "project" else home()
    skill_rel = project_skills if scope == "project" else user_skills
    cmd_rel = project_cmds if scope == "project" else user_cmds
    return (base / skill_rel if skill_rel else None), (base / cmd_rel if cmd_rel else None), base


def same_tree(a, b):
    cmp = filecmp.dircmp(a, b)
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return False
    return all(same_tree(a / d, b / d) for d in cmp.common_dirs)


def ignore(_, names):
    return [n for n in names if n in ("__pycache__", ".pytest_cache") or n.endswith(".pyc")]


def install(args):
    skills_dir, cmds_dir, base = plan(args.hedef, args.scope, args.dest)
    if skills_dir is None:
        sys.exit(f"{args.hedef} has no {args.scope}-scope skills path in this installer; use --scope project "
                 f"or --hedef agents")
    status = 0
    for skill in skills():
        target = skills_dir / skill.name
        if target.exists() and same_tree(skill, target):
            print(f"unchanged: {target}")
            continue
        if target.exists() and not args.force:
            print(f"exists and differs: {target} (use --force to overwrite)")
            status = 1
            continue
        print(f"{'would copy' if args.dry_run else 'copy'}: {skill} -> {target}")
        if not args.dry_run:
            shutil.copytree(skill, target, dirs_exist_ok=True, ignore=ignore)
    source = ROOT / "commands" / COMMAND_TOOL.get(args.hedef, "-")
    if args.no_commands or not source.exists():
        return status
    if cmds_dir is None:
        print(f"note: {args.hedef} has no {args.scope}-scope command path; use the skill by name instead")
        return status
    installed_skill = (skills_dir / skills()[0].name) if skills() else skills_dir
    shown = installed_skill.as_posix() if args.scope == "user" else installed_skill.relative_to(base).as_posix()
    for template in sorted(p for p in source.iterdir() if p.is_file()):
        out = cmds_dir / template.name
        text = template.read_text(encoding="utf-8").replace(PLACEHOLDER, shown)
        if out.exists() and out.read_text(encoding="utf-8") == text:
            print(f"unchanged: {out}")
        elif out.exists() and not args.force:
            print(f"exists and differs: {out} (use --force to overwrite)")
            status = 1
        else:
            print(f"{'would write' if args.dry_run else 'write'}: {out}")
            if not args.dry_run:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(text, encoding="utf-8", newline="\n")
    if args.hedef == "codex":
        print("note: Codex custom prompts are deprecated upstream; the skill itself works via $<skill-name> or /skills")
    return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hedef", "--target", dest="hedef", choices=sorted(TARGETS))
    parser.add_argument("--scope", choices=("project", "user"), default="project")
    parser.add_argument("--dest", default=".", help="project folder for --scope project (default: current folder)")
    parser.add_argument("--no-commands", action="store_true", help="install the skills only")
    parser.add_argument("--force", action="store_true", help="overwrite files that differ")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--list", action="store_true", help="print where each target would be installed")
    args = parser.parse_args(argv)
    if args.list:
        for name in sorted(TARGETS):
            for scope in ("project", "user"):
                skills_dir, cmds_dir, _ = plan(name, scope, args.dest)
                print(f"{name:12} {scope:8} skills={skills_dir or '-'} commands={cmds_dir or '-'}")
        return 0
    if not args.hedef:
        parser.error("--hedef is required (or use --list)")
    return install(args)


if __name__ == "__main__":
    sys.exit(main())
