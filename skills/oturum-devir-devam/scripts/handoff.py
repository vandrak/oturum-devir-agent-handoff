#!/usr/bin/env python3
"""Session handoff and error-solution memory (JSONL, COZUM_AGI_DIR aware). Standard library only."""
import argparse
import contextlib
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

__version__ = "1.0.0"

TEMPLATE = """# HANDOFF: {project}
updated: {now}
source: {source}
branch: {branch}

## Now
{now_body}

## Done (newest first, max 10)
{done}

## Open tasks
{tasks}

## Decisions (do not reopen)
-

Verification: not verified
"""


def render_note(project, source, branch, kind="default", done="-", now_body=None, tasks=None):
    default_now, default_tasks = KINDS[kind]
    return TEMPLATE.format(project=project, now=f"{datetime.now():%Y-%m-%d %H:%M}", source=source, branch=branch,
                           now_body=now_body or default_now, done=done, tasks=tasks or default_tasks)

# Template kinds for `init --template`: same required fields, different prompts in "Now" and "Open tasks".
KINDS = {
    "default": ("-", "- [ ] [agent|user] task: why it waits"),
    "bugfix": ("- Symptom:\n- Reproduction:\n- Root cause (known or suspected):\n- Fix state:",
               "- [ ] [agent] add a regression test: why it waits\n- [ ] [user] confirm the fix in the real environment"),
    "feature": ("- Goal:\n- Acceptance criteria:\n- Slice in progress:",
                "- [ ] [agent] next slice: depends on what\n- [ ] [user] decision needed: which option"),
    "review": ("- Change under review:\n- Scope read so far:\n- Findings (file:line, severity):",
               "- [ ] [agent] files not yet read: list them\n- [ ] [user] questions for the author"),
}
DEFAULT_MAX_TOKENS = 3000

SECTIONS = {
    "Now": r"(?mi)^#+\s+(now|şimdi|simdi)\b",
    "Open tasks": r"(?mi)^#+\s+(open tasks|açık işler|acik isler)\b",
    "Decisions": r"(?mi)^#+\s+(decisions|kararlar)\b",
}
DONE_SECTION = re.compile(r"(?mi)^#+\s+(done|tamamlanan|tamamlananlar|bitti)\b[^\n]*")
MAX_LINES = 120
DATE_FIELD = re.compile(r"(?mi)^[\s>*_-]*(?:updated|guncellendi|güncellendi|son güncelleme)[*_]*:\s*(\d{4}-\d{2}-\d{2})")
BRANCH_FIELD = re.compile(r"(?mi)^[\s>*_-]*(?:branch|dal)[*_]*:\s*`?([^\s`·|]+)")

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
    "updated:": r"(?mi)^[\s>*_-]*(updated|guncellendi|güncellendi|son güncelleme|son guncelleme)[*_]*:",
    "source:": r"(?mi)\b(source|kaynak)[*_]*:\s*\S",
    "Verification:": r"(?mi)^[\s>*_-]*(verification|doğrulama|dogrulama)[*_]*:|^#+\s+(verification|doğrulama|dogrulama)",
}


def approx_tokens(text):
    """Rough size estimate (about 4 characters per token); no tokenizer needed."""
    return (len(text) + 3) // 4


def find_secrets(text):
    """Return (line number, kind) pairs. Never return the matched value."""
    return [(number, kind)
            for number, line in enumerate(text.splitlines(), 1)
            for kind, pattern in SECRET_PATTERNS.items()
            if re.search(pattern, line)]


def read_text(path):
    return path.read_text(encoding="utf-8-sig", errors="replace") if path.exists() else ""


def append(path, text):
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


@contextlib.contextmanager
def locked(path, timeout=15.0, stale=60.0):
    """Cross-process lock for read-modify-write on `path` (O_EXCL lock file; a stale lock is taken over)."""
    lock = path.with_name(f".{path.name}.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > stale:
                    lock.unlink()
                    continue
            except OSError:
                continue
            if time.monotonic() > deadline:
                sys.exit(f"busy: another session holds {lock.name}; retry in a moment")
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


def replace_file(tmp, target):
    """os.replace with retries: on Windows a reader holding the file open makes it fail briefly."""
    for attempt in range(40):
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    replace_file(tmp, path)


def sha8(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def git_branch(repo):
    try:
        out = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "--short", "-q", "HEAD"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    name = out.stdout.strip()
    return name if out.returncode == 0 and name else None


def reject_secrets(text):
    found = find_secrets(text)
    if found:
        sys.exit("refused: possible " + ", ".join(sorted({kind for _, kind in found})))


def handoff_file(folder, args=None):
    explicit = getattr(args, "file", None)
    target = Path(explicit).expanduser() if explicit else folder / "HANDOFF.md"
    if not target.exists():
        sys.exit(f"missing: {target} (run: init)")
    return target


def cmd_init(folder, args):
    explicit = getattr(args, "file", None)
    target = Path(explicit).expanduser() if explicit else folder / "HANDOFF.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    branch = git_branch(target.parent) or "unknown"
    text = render_note(target.parent.name if explicit else folder.name, args.source, branch, args.template)
    try:
        with target.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except FileExistsError:
        print(f"exists: {target}")
        return 0
    print(f"created: {target}")
    return 0


def cmd_read(folder, args):
    print("\n".join(read_text(handoff_file(folder, args)).splitlines()[:max(args.lines, 1)]))
    return 0


def make_backup(target):
    """Copy target to HANDOFF.prev.md; an older prev is kept under a timestamped name. Never deletes."""
    previous = target.with_name(f"{target.stem}.prev{target.suffix}")
    with locked(previous):
        if previous.exists():
            previous.rename(target.with_name(f"{target.stem}.prev.{datetime.now():%Y%m%d-%H%M%S-%f}{target.suffix}"))
        shutil.copyfile(target, previous)
    return previous


def cmd_backup(folder, args):
    print(f"backup: {make_backup(handoff_file(folder, args))}")
    return 0


def cmd_log(folder, args):
    line = " ".join(args.message.split())
    reject_secrets(line)
    history = folder / args.history_file
    with locked(history):
        append(history, f"- {datetime.now():%Y-%m-%d %H:%M} {line}\n")
    return 0


def check_text(text, repo=None, max_age_days=14, max_tokens=DEFAULT_MAX_TOKENS):
    """Return (problems, warnings). Problems always fail; warnings fail only with --strict."""
    problems = [f"missing field: {name}" for name, pattern in REQUIRED.items() if not re.search(pattern, text)]
    problems += [f"line {number}: possible {kind}" for number, kind in find_secrets(text)]
    warnings = [f"missing section: {name}" for name, pattern in SECTIONS.items() if not re.search(pattern, text)]
    count = len(text.splitlines())
    if count > MAX_LINES:
        warnings.append(f"too long: {count} lines (max {MAX_LINES}); move detail to a history file")
    size = approx_tokens(text)
    if max_tokens and size > max_tokens:
        warnings.append(f"large: about {size} tokens (budget {max_tokens}); summarize old Done items")
    date = DATE_FIELD.search(text)
    if date:
        try:
            age = (datetime.now().date() - datetime.strptime(date.group(1), "%Y-%m-%d").date()).days
        except ValueError:
            age = None
            warnings.append(f"unreadable updated date: {date.group(1)}")
        if age is not None and age < 0:
            warnings.append(f"updated date is in the future: {date.group(1)}")
        elif age is not None and age > max_age_days:
            warnings.append(f"stale: updated {age} days ago (limit {max_age_days})")
    if repo is not None:
        wanted, field = git_branch(repo), BRANCH_FIELD.search(text)
        if wanted and not field:
            warnings.append("missing field: branch (repo is on " + wanted + ")")
        elif wanted and field and field.group(1) != wanted:
            problems.append(f"branch mismatch: note says {field.group(1)}, repo is on {wanted}")
    return problems, warnings


def cmd_check(folder, args):
    text = read_text(handoff_file(folder, args))
    repo = Path(args.repo).expanduser() if args.repo else None
    problems, warnings = check_text(text, repo, args.max_age_days, args.max_tokens)
    if args.strict:
        problems, warnings = problems + warnings, []
    if args.json:
        print(json.dumps({"ok": not problems, "problems": problems, "warnings": warnings}, ensure_ascii=False))
    else:
        print("\n".join(problems + [f"warn: {item}" for item in warnings]) or "ok")
    return 1 if problems else 0


def cmd_status(folder, args):
    target = handoff_file(folder, args)
    text = read_text(target)
    date, branch = DATE_FIELD.search(text), BRANCH_FIELD.search(text)
    info = {"file": str(target), "sha": sha8(text), "updated": date.group(1) if date else "-",
            "branch": branch.group(1) if branch else "-", "lines": len(text.splitlines()),
            "tokens": approx_tokens(text)}
    if args.json:
        print(json.dumps(info, ensure_ascii=False))
    else:
        print("\n".join(f"{key}: {value}" for key, value in info.items()))
    return 0


def cmd_save(folder, args):
    """Replace HANDOFF.md from a draft file: secret scan, structure check, backup, atomic swap, optional stale guard."""
    new_text = read_text(Path(args.draft).expanduser())
    if not new_text.strip():
        sys.exit("refused: draft is empty")
    reject_secrets(new_text)
    problems, _ = check_text(new_text)
    if problems:
        sys.exit("refused: " + "; ".join(problems))
    explicit = getattr(args, "file", None)
    target = Path(explicit).expanduser() if explicit else folder / "HANDOFF.md"
    with locked(target):
        if target.exists():
            current = read_text(target)
            if args.base_sha and sha8(current) != args.base_sha:
                sys.exit(f"refused: {target.name} changed since you read it (sha {sha8(current)}, expected "
                         f"{args.base_sha}); read it again and merge")
            make_backup(target)
        atomic_write(target, new_text.replace("\r\n", "\n"))
    print(f"saved: {target} sha={sha8(read_text(target))}")
    return 0


def git_lines(repo, *git_args):
    try:
        out = subprocess.run(["git", "-C", str(repo), *git_args], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    return out.stdout.splitlines() if out.returncode == 0 else []


def safe_line(line):
    """Commit subjects and file names go into a note: never let a secret-looking one through."""
    line = " ".join(line.split())
    return "(redacted: looks like a secret)" if find_secrets(line) else line


HEADING = re.compile(r"^#+\s+\S|^(?:Verification|Doğrulama|Dogrulama)\s*:")


def boundaries(lines):
    return [i for i, line in enumerate(lines) if HEADING.match(line)]


def split_sections(text):
    """Split a note into (header, [(heading, body), ...]) preserving order."""
    lines = text.splitlines()
    starts = boundaries(lines)
    header = "\n".join(lines[:starts[0]]) if starts else "\n".join(lines)
    sections = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(lines)
        sections.append((lines[start], "\n".join(lines[start + 1:end])))
    return header, sections


def section_body(text, pattern):
    """Return the body of the first section whose heading matches pattern."""
    _, sections = split_sections(text)
    for heading, body in sections:
        if re.search(pattern, heading, re.I):
            return body
    return ""


def section_items(body):
    """Return non-empty bullet/list lines of a section body, stripped."""
    return [line.strip() for line in body.splitlines()
            if line.strip() and not line.strip().startswith("#")]


def section_pattern(name):
    return SECTIONS[name] if name in SECTIONS else DONE_SECTION.pattern


def replace_section(text, name, body):
    """Replace the body of a section (matched by heading pattern) with `body`."""
    pattern = section_pattern(name)
    lines = text.splitlines()
    starts = boundaries(lines)
    for index, start in enumerate(starts):
        if not re.search(pattern, lines[start], re.I):
            continue
        end = starts[index + 1] if index + 1 < len(starts) else len(lines)
        new_lines = [lines[start]] + ([""] if body.strip() else []) + body.strip().splitlines()
        if end < len(lines):
            new_lines.append("")
        return "\n".join(lines[:start] + new_lines + lines[end:]) + "\n"
    return text


def tidy_blank_lines(text):
    """Collapse runs of 3+ blank lines to one blank line."""
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def carry_over_items(body, open_tasks=False):
    """Return sanitized bullets; in Open tasks, drop checked [x] items."""
    kept = []
    for item in section_items(body):
        if not re.match(r"^[-*]\s+\S", item):
            continue
        if open_tasks and re.match(r"^[-*]\s*\[[xX]\]", item):
            continue
        kept.append(safe_line(item))
    return kept


def cmd_draft(folder, args):
    """Print a note skeleton filled from git: recent commits as Done, uncommitted files as open tasks."""
    repo = Path(args.repo).expanduser()
    branch = git_branch(repo)
    if not branch:
        sys.exit(f"not a git repository (or detached HEAD): {repo}")
    revs = f"{args.since}..HEAD" if args.since else f"-{max(args.commits, 1)}"
    commits = git_lines(repo, "log", "--format=%h %s", revs)[:10]
    status = git_lines(repo, "status", "--short")
    stat = git_lines(repo, "diff", "--shortstat", "HEAD")
    done = "\n".join(f"- {safe_line(line)}" for line in commits) or "-"
    tasks = "\n".join(f"- [ ] [agent] uncommitted: {safe_line(line)}" for line in status[:15])
    if len(status) > 15:
        tasks += f"\n- [ ] [agent] uncommitted: {len(status) - 15} more files"
    base = KINDS[args.template]
    now = base[0] + (f"\n- Working tree: {safe_line(stat[0])}" if stat else "")
    text = render_note(repo.resolve().name, "draft from git", branch, args.template, done=done,
                       now_body=now, tasks=tasks or base[1])
    if args.carry_over:
        explicit = getattr(args, "file", None)
        existing = Path(explicit).expanduser() if explicit else folder / "HANDOFF.md"
        old = read_text(existing)
        decisions = carry_over_items(section_body(old, SECTIONS["Decisions"]))
        tasks = carry_over_items(section_body(old, SECTIONS["Open tasks"]), open_tasks=True)
        carried_tasks = [item for item in tasks
                         if re.match(r"^[-*]\s+\[\s\]", item) or item.startswith("(redacted:")]
        if decisions:
            text = replace_section(text, "Decisions", "\n".join(decisions))
        if carried_tasks:
            generated_tasks = section_body(text, SECTIONS["Open tasks"])
            extra = [item for item in section_items(generated_tasks)
                     if "uncommitted:" not in item]
            text = replace_section(text, "Open tasks", "\n".join(carried_tasks + extra))
    if args.out:
        atomic_write(Path(args.out).expanduser(), text)
        print(f"draft: {args.out} (fill in Now, Open tasks, Decisions and Verification, then `save`)")
    else:
        print(text, end="")
    return 0


def cmd_compact(folder, args):
    """Keep the first N Done items, archive the rest to the history file with a dated block."""
    target = handoff_file(folder, args)
    keep = max(args.keep_done, 0)
    with locked(target):
        text = read_text(target)
        items = section_items(section_body(text, DONE_SECTION.pattern))
        done = [item for item in items if re.match(r"^[-*]\s+\S", item)]
        archived = done[keep:]
        if not archived:
            if not args.dry_run:
                print("compact: nothing to archive")
            return 0
        kept = "\n".join(done[:keep]) if done[:keep] else "-"
        updated = replace_section(text, "Done", kept)
        updated = tidy_blank_lines(updated)
        history = folder / (getattr(args, "compact_history_file", None) or args.history_file)
        block = (f"\n## {datetime.now():%Y-%m-%d %H:%M} — archived Done items\n"
                 + "\n".join(archived) + "\n")
        if args.dry_run:
            print(f"dry-run: keep {len(done) - len(archived)}, archive {len(archived)} to {history.name}")
            return 0
        make_backup(target)
        with locked(history):
            append(history, block)
        atomic_write(target, updated)
    print(f"compact: kept {len(done) - len(archived)}, archived {len(archived)} to {history.name}")
    return 0


def cmd_diff(folder, args):
    """Show what changed between the note and its last backup (or another file), as a unified diff."""
    target = handoff_file(folder, args)
    other = Path(args.against).expanduser() if args.against else target.with_name(f"{target.stem}.prev{target.suffix}")
    if not other.exists():
        sys.exit(f"missing: {other} (nothing to compare with)")
    old, new = read_text(other).splitlines(), read_text(target).splitlines()
    lines = list(difflib.unified_diff(old, new, other.name, target.name, lineterm="", n=1))
    print("\n".join(lines) or "no differences")
    return 0 if not lines else 1


def cmd_restore(folder, args):
    """Put HANDOFF.prev.md back. The note being replaced is kept as HANDOFF.replaced-<time>.md."""
    target = folder / "HANDOFF.md" if not getattr(args, "file", None) else Path(args.file).expanduser()
    previous = target.with_name(f"{target.stem}.prev{target.suffix}")
    if not previous.exists():
        sys.exit(f"missing: {previous} (no backup to restore)")
    with locked(target):
        if target.exists():
            target.rename(target.with_name(f"{target.stem}.replaced-{datetime.now():%Y%m%d-%H%M%S-%f}{target.suffix}"))
        shutil.copyfile(previous, target)
    print(f"restored: {target}")
    return 0


# --- Error memory: JSONL, one record per line (a plain, shareable record shape) ---
RECORD_FIELDS = ("id", "tarih", "alan", "belirti", "imza", "kok", "cozum", "dogrulama", "etiket", "basarisiz", "isabet")


def errors_path(folder):
    """COZUM_AGI_DIR/kayitlar.jsonl when the env var is set, else <root>/errors.jsonl (shared by all projects)."""
    shared = os.environ.get("COZUM_AGI_DIR")
    return Path(shared).expanduser() / "kayitlar.jsonl" if shared else folder.parent / "errors.jsonl"


def load_records(path):
    """Return a list of (raw line, record or None); unparseable lines are kept untouched."""
    rows = []
    for line in read_text(path).splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            record = None
        rows.append((line, record if isinstance(record, dict) else None))
    return rows


def write_records(path, rows):
    atomic_write(path, "".join(line + "\n" for line in rows))


def dump(record):
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def next_id(rows):
    numbers = [int(m.group(1)) for _, r in rows if r for m in [re.fullmatch(r"C(\d+)", str(r.get("id", "")))] if m]
    return f"C{max(numbers, default=0) + 1:03d}"


def new_record(rows, belirti, kok, cozum, imza="", alan="", dogrulama="", etiket=""):
    return {"id": next_id(rows), "tarih": datetime.now().isoformat(timespec="seconds"), "alan": alan,
            "belirti": belirti, "imza": imza, "kok": kok, "cozum": cozum, "dogrulama": dogrulama,
            "etiket": etiket, "basarisiz": [], "isabet": 0}


def legacy_entries(text):
    """Old ERRORS.md: "## symptom" + "- Cause:" + "- Fix:" sections. Returns (symptom, cause, fix) tuples."""
    head, *sections = re.split(r"(?m)^(?=## )", text)
    entries = [(line.strip("- ").strip(), "", "") for line in head.splitlines()
               if line.strip() and not line.startswith("#")]
    for section in sections:
        lines = section.strip().splitlines()
        title = re.sub(r"^##\s*(\d+\.\s*)?", "", lines[0]).strip()
        fields = {}
        for line in lines[1:]:
            match = re.match(r"\s*[-*]\s*([^:]+):\s*(.*)", line)
            if match:
                fields[match.group(1).strip().casefold()] = match.group(2).strip()
        cause = fields.get("cause") or fields.get("root cause") or fields.get("kök") or ""
        fix = fields.get("fix") or fields.get("çözüm") or ""
        symptom = title if not fields.get("symptom") else f"{title}: {fields['symptom']}"
        entries.append((symptom, cause, fix or " ".join(lines[1:])))
    return entries


def legacy_file(folder, args):
    path = folder.parent / args.errors_file
    return path if path.exists() else None


def migrate_legacy(folder, args, rows):
    """Convert an old ERRORS.md into records. Returns (rows, old file or None); the caller removes the old
    file only after the new records are on disk, so a failed write never loses it."""
    old = legacy_file(folder, args)
    if not old:
        return rows, None
    current = list(rows)
    for symptom, cause, fix in legacy_entries(read_text(old)):
        record = new_record(current, symptom, cause, fix, etiket="migrated")
        current.append((dump(record), record))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(old, old.with_name(f"{old.name}.bak-{stamp}"))
    return current, old


def cmd_add_error(folder, args):
    belirti, kok, cozum = (" ".join(value.split()) for value in (args.symptom, args.cause, args.fix))
    parts = [part.strip() for part in args.imza.split("|") if part.strip()]
    short = [part for part in parts if not usable_signature(part)]
    if short:
        print("refused: signature too short (need 8+ characters or 2+ words): " + ", ".join(short), file=sys.stderr)
        return 2
    imza = "|".join(parts)
    reject_secrets("\n".join((belirti, kok, cozum, imza)))
    path = errors_path(folder)
    with locked(path):
        rows, old = migrate_legacy(folder, args, load_records(path))
        record = new_record(rows, belirti, kok, cozum, imza=imza)
        write_records(path, [line for line, _ in rows] + [dump(record)])
        if old:
            old.unlink()
    print(record["id"])
    return 0


_TR = str.maketrans("çğıöşü", "cgiosu")


def norm(text):
    """Lower-case with Turkish letters folded to ASCII (İ/I handled before lower())."""
    return str(text).replace("İ", "i").replace("I", "ı").lower().translate(_TR)


def usable_signature(part):
    return len(part.strip()) >= 8 or len(part.split()) >= 2


def tag_text(value):
    return " ".join(str(v) for v in value) if isinstance(value, list) else str(value or "")


def matches(record, query):
    words = norm(query).split()
    fields = [record.get(k, "") for k in ("belirti", "imza", "kok", "cozum", "alan")] + [tag_text(record.get("etiket"))]
    haystack = norm(" ".join(str(f) for f in fields))
    if words and all(word in haystack for word in words):
        return True
    text = norm(query)
    for part in str(record.get("imza", "")).split("|"):
        part = norm(part).strip()
        if part and usable_signature(part) and re.search(r"(?<!\w)" + re.escape(part) + r"(?!\w)", text):
            return True
    return False


def render(record):
    out = [f"{record.get('id', '?')} [{record.get('alan') or '-'}] {record.get('belirti', '')}"]
    for label, key in (("kok", "kok"), ("cozum", "cozum"), ("dogrulama", "dogrulama")):
        if record.get(key):
            out.append(f"  {label}: {record[key]}")
    for item in record.get("basarisiz") or []:
        note = item.get("not", "") if isinstance(item, dict) else str(item)
        when = item.get("tarih", "") if isinstance(item, dict) else ""
        out.append(f"  TUTMADI (tekrar deneme): {note} {when}".rstrip())
    return "\n".join(out)


def cmd_used_error(folder, args):
    """Mark a record as "the fix worked": isabet + 1. Only this command changes isabet."""
    path = errors_path(folder)
    with locked(path):
        rows = load_records(path)
        for index, (_, record) in enumerate(rows):
            if record and record.get("id") == args.id:
                try:
                    record["isabet"] = int(record.get("isabet") or 0) + 1
                except (TypeError, ValueError):
                    record["isabet"] = 1
                rows[index] = (dump(record), record)
                write_records(path, [line for line, _ in rows])
                print(f"{args.id} isabet={record['isabet']}")
                return 0
    print("no such id", file=sys.stderr)
    return 1


def cmd_find_error(folder, args):
    """Print records matching every query word, or any "|" signature part found in the query."""
    rows = load_records(errors_path(folder))
    old = legacy_file(folder, args)
    hits = [render(record) for _, record in rows if record and matches(record, args.query)]
    if old:
        words = args.query.casefold().split()
        for symptom, cause, fix in legacy_entries(read_text(old)):
            if all(word in f"{symptom} {cause} {fix}".casefold() for word in words):
                hits.append(render({"id": "legacy", "belirti": symptom, "kok": cause, "cozum": fix}))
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
    parser.add_argument("--errors-file", default=os.environ.get("AGENT_ERRORS_FILE", "ERRORS.md"),
                        help="legacy Markdown error file, read once and migrated to JSONL")
    parser.add_argument("--version", action="version", version=f"handoff.py {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    parser.add_argument("--file", default=os.environ.get("AGENT_HANDOFF_FILE"),
                        help="use this file instead of <root>/<project>/HANDOFF.md (e.g. a repo's HANDOFF.md)")
    init = sub.add_parser("init")
    init.add_argument("--source", default="manual")
    init.add_argument("--template", choices=sorted(KINDS), default="default", help="prompts for a kind of work")
    sub.add_parser("read").add_argument("--lines", type=int, default=60)
    sub.add_parser("backup")
    sub.add_parser("log").add_argument("message")
    check = sub.add_parser("check", help="required fields, secrets, sections, age, branch; --strict fails on warnings")
    check.add_argument("--strict", action="store_true")
    check.add_argument("--repo", default=None, help="git folder; the note's branch: must match its current branch")
    check.add_argument("--max-age-days", type=int, default=14)
    check.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS, help="size budget, 0 turns it off")
    check.add_argument("--json", action="store_true", help="machine-readable result")
    status = sub.add_parser("status", help="print path, content hash (for save --base-sha), updated, branch, size")
    status.add_argument("--json", action="store_true")
    draft = sub.add_parser("draft", help="print a note skeleton filled from git history and working tree")
    draft.add_argument("--repo", default=".")
    draft.add_argument("--commits", type=int, default=8, help="how many recent commits (default 8)")
    draft.add_argument("--since", default=None, help="git ref; commits after it instead of --commits")
    draft.add_argument("--template", choices=sorted(KINDS), default="default")
    draft.add_argument("--carry-over", action="store_true",
                       help="carry Decisions and unchecked Open tasks from the existing HANDOFF.md")
    draft.add_argument("--out", default=None, help="write to this file instead of stdout")
    compact = sub.add_parser("compact", help="archive old Done items to the history file with backup")
    compact.add_argument("--keep-done", type=int, default=10, help="how many Done items to keep (default 10)")
    compact.add_argument("--dry-run", action="store_true", help="report what would be archived without writing")
    compact.add_argument("--history-file", dest="compact_history_file", default=None,
                         help="history file inside the note folder (default: global --history-file)")
    diff = sub.add_parser("diff", help="unified diff of the note against its last backup (exit 1 if different)")
    diff.add_argument("--against", default=None, help="compare with this file instead of HANDOFF.prev.md")
    save = sub.add_parser("save", help="replace the note from a draft file: scan, check, backup, atomic swap")
    save.add_argument("draft")
    save.add_argument("--base-sha", default=None, help="hash from `status`; refuse if the note changed since")
    sub.add_parser("restore", help="put the last backup back (the replaced note is kept)")
    error = sub.add_parser("add-error")
    for name in ("symptom", "cause", "fix"):
        error.add_argument(name)
    error.add_argument("--imza", default="", help='distinctive error fragments separated by "|"')
    sub.add_parser("used-error", help="the fix of record <id> worked: isabet + 1").add_argument("id")
    sub.add_parser("find-error").add_argument("query")
    args = parser.parse_args(argv)
    if args.project in ("", ".", "..") or Path(args.project).name != args.project:
        parser.error("--project must be a plain folder name")
    folder = Path(args.root).expanduser() / args.project
    return globals()["cmd_" + args.command.replace("-", "_")](folder, args)


if __name__ == "__main__":
    sys.exit(main())
