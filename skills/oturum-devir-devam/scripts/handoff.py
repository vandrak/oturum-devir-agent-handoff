#!/usr/bin/env python3
"""Session handoff and error-solution memory. Standard library only."""
import argparse
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

TEMPLATE = """# HANDOFF: {project}
updated: {now}
source: {source}

## Now
-

## Open tasks
- [ ]

## Decisions (do not reopen)
-

Verification: not verified
"""

SECRET_PATTERNS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "GitHub token": r"\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b",
    "API key": r"\bsk-[A-Za-z0-9_-]{20,}\b|\bAIza[0-9A-Za-z_-]{35}\b",
    "JWT": r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b",
    "assigned secret": r"(?i)(password|passwd|parola|api[_-]?key|token|secret)[\"']?\s*[:=]\s*[\"']?(?!\*\*\*|<|\$|\{|none\b|null\b|[A-Za-z_][\w.]*[(\[])[^\s\"',;]{8,}",
}

# Fields may sit behind list or bold markers, e.g. "- Dogrulama:" or "**Verification:**".
REQUIRED = {
    "updated:": r"(?mi)^[\s>*_-]*(updated|guncellendi|güncellendi)[*_]*:",
    "source:": r"(?mi)\b(source|kaynak)[*_]*:\s*\S",
    "Verification:": r"(?mi)^[\s>*_-]*(verification|doğrulama|dogrulama)[*_]*:|^#+\s+(verification|doğrulama|dogrulama)",
}


def find_secrets(text):
    """Return (line number, kind) pairs. Never return the matched value."""
    return [(number, kind)
            for number, line in enumerate(text.splitlines(), 1)
            for kind, pattern in SECRET_PATTERNS.items()
            if re.search(pattern, line)]


def read_text(path):
    return path.read_text(encoding="utf-8-sig", errors="replace") if path.exists() else ""


def append(path, text):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)


def reject_secrets(text):
    found = find_secrets(text)
    if found:
        sys.exit("refused: possible " + ", ".join(sorted({kind for _, kind in found})))


def handoff_file(folder):
    target = folder / "HANDOFF.md"
    if not target.exists():
        sys.exit(f"missing: {target} (run: init)")
    return target


def cmd_init(folder, args):
    target = folder / "HANDOFF.md"
    if target.exists():
        print(f"exists: {target}")
        return 0
    folder.mkdir(parents=True, exist_ok=True)
    now = f"{datetime.now():%Y-%m-%d %H:%M}"
    target.write_text(TEMPLATE.format(project=folder.name, now=now, source=args.source), encoding="utf-8")
    print(f"created: {target}")
    return 0


def cmd_read(folder, args):
    print("\n".join(read_text(handoff_file(folder)).splitlines()[:args.lines]))
    return 0


def cmd_backup(folder, args):
    target, previous = handoff_file(folder), folder / "HANDOFF.prev.md"
    if previous.exists():
        previous.rename(folder / f"HANDOFF.prev.{datetime.now():%Y%m%d-%H%M%S-%f}.md")
    shutil.copyfile(target, previous)
    print(f"backup: {previous}")
    return 0


def cmd_log(folder, args):
    line = " ".join(args.message.split())
    reject_secrets(line)
    folder.mkdir(parents=True, exist_ok=True)
    append(folder / args.history_file, f"- {datetime.now():%Y-%m-%d %H:%M} {line}\n")
    return 0


def cmd_check(folder, args):
    text = read_text(handoff_file(folder))
    problems = [f"missing field: {name}" for name, pattern in REQUIRED.items() if not re.search(pattern, text)]
    problems += [f"line {number}: possible {kind}" for number, kind in find_secrets(text)]
    print("\n".join(problems) or "ok")
    return 1 if problems else 0


def cmd_add_error(folder, args):
    symptom, cause, fix = (" ".join(value.split()) for value in (args.symptom, args.cause, args.fix))
    reject_secrets("\n".join((symptom, cause, fix)))
    folder.parent.mkdir(parents=True, exist_ok=True)
    append(folder.parent / args.errors_file, f"\n## {symptom}\n- Cause: {cause}\n- Fix: {fix}\n")
    return 0


def cmd_find_error(folder, args):
    """Print whole "## " entries (or single lines before the first one) that contain every word."""
    text = read_text(folder.parent / args.errors_file)
    head, *sections = re.split(r"(?m)^(?=## )", text)
    words = args.query.casefold().split()
    hits = [entry.strip() for entry in head.splitlines() + sections
            if entry.strip() and all(word in entry.casefold() for word in words)]
    print("\n\n".join(hits) or "no match")
    return 0 if hits else 1


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=os.environ.get("AGENT_MEMORY_DIR", "~/agent-memory"),
                        help="memory root (env AGENT_MEMORY_DIR, default ~/agent-memory)")
    parser.add_argument("--project", default=Path.cwd().name, help="default: current folder name")
    parser.add_argument("--history-file", default=os.environ.get("AGENT_HISTORY_FILE", "HISTORY.md"))
    parser.add_argument("--errors-file", default=os.environ.get("AGENT_ERRORS_FILE", "ERRORS.md"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init").add_argument("--source", default="manual")
    sub.add_parser("read").add_argument("--lines", type=int, default=60)
    sub.add_parser("backup")
    sub.add_parser("log").add_argument("message")
    sub.add_parser("check")
    error = sub.add_parser("add-error")
    for name in ("symptom", "cause", "fix"):
        error.add_argument(name)
    sub.add_parser("find-error").add_argument("query")
    args = parser.parse_args(argv)
    if args.project in ("", ".", "..") or Path(args.project).name != args.project:
        parser.error("--project must be a plain folder name")
    folder = Path(args.root).expanduser() / args.project
    return globals()["cmd_" + args.command.replace("-", "_")](folder, args)


if __name__ == "__main__":
    sys.exit(main())
