#!/usr/bin/env python3
"""Session handoff and error-solution memory (JSONL, COZUM_AGI_DIR aware). Standard library only."""
import argparse
import json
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


# --- Error memory: JSONL, one record per line (same shape as the "cozum agi" store) ---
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
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("".join(line + "\n" for line in rows), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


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
    """Convert an old ERRORS.md into records, keep it as ERRORS.md.bak-<time>, return the new rows."""
    old = legacy_file(folder, args)
    if not old:
        return rows
    current = list(rows)
    for symptom, cause, fix in legacy_entries(read_text(old)):
        record = new_record(current, symptom, cause, fix, etiket="migrated")
        current.append((dump(record), record))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(old, old.with_name(f"{old.name}.bak-{stamp}"))
    old.unlink()
    return current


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
    rows = migrate_legacy(folder, args, load_records(path))
    record = new_record(rows, belirti, kok, cozum, imza=imza)
    write_records(path, [line for line, _ in rows] + [dump(record)])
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
    rows = load_records(path)
    for index, (_, record) in enumerate(rows):
        if record and record.get("id") == args.id:
            record["isabet"] = int(record.get("isabet") or 0) + 1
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
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init").add_argument("--source", default="manual")
    sub.add_parser("read").add_argument("--lines", type=int, default=60)
    sub.add_parser("backup")
    sub.add_parser("log").add_argument("message")
    sub.add_parser("check")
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
