<img src="docs/img/logo.svg" width="96" alt="oturum-devir-devam logo">

# oturum-devir-devam

**A skill and Python CLI that lets one agent session continue where another stopped.**

[Türkçe](README.md)

Claude Code, Codex or any other tool reads and updates the same `HANDOFF.md`. The script backs it up, appends a history line, checks required fields and common secret patterns, and keeps an error memory (JSONL).

![Session A → HANDOFF.md → Session B](docs/img/overview.en.svg)

## Install

```bash
git clone https://github.com/vandrak/oturum-devir-devam
cd oturum-devir-devam
python kur.py --list                      # where each tool gets it
python kur.py --hedef agents --scope user # the shared ~/.agents/skills path (most tools read it)
python kur.py --hedef claude --dest .     # this project, with /devam and /devret commands
```

`--hedef`: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` only prints, `--force` overwrites differing files, `--no-commands` installs the skill only. To install by hand, copy `skills/oturum-devir-devam` into your tool's skills folder.

### Tool compatibility

| Tool | Skills path (project / user) | `/devam` `/devret` template | Source |
|---|---|---|---|
| Claude Code | `.claude/skills` / `~/.claude/skills` | `.claude/commands/*.md` | code.claude.com/docs |
| Codex CLI | `.agents/skills` / `~/.agents/skills` | `~/.codex/prompts/*.md` (deprecated upstream; call the skill with `$oturum-devir-devam`) | developers.openai.com/codex |
| Gemini CLI | `.gemini/skills` (`.agents/skills` alias) | `.gemini/commands/*.toml` | gemini-cli docs |
| OpenCode | `.opencode/skills` / `~/.config/opencode/skills` (also reads `.agents/skills`, `.claude/skills`) | `.opencode/commands/*.md` | opencode.ai/docs |
| Cursor | `.cursor/skills`, `.agents/skills` | none, invoke the skill by name | cursor.com/docs |
| Copilot CLI | `.github/skills`, `.agents/skills` / `~/.copilot/skills` | none, invoke the skill by name | docs.github.com |
| Antigravity | `.agents/skills` | none, invoke the skill by name | antigravity.google/docs |

`handoff.py` is a plain command-line tool, so any agent that can run a shell command can use it. Paths were checked against the official docs on 2026-12-09; tools change fast, so trust `python kur.py --list` and your tool's own docs over this table.

Then say "continue where we left off" or "update the handoff note" (or `/devam`, `/devret`).

Needs: Python 3.8+ (standard library only).

## Command line

```bash
S=skills/oturum-devir-devam/scripts/handoff.py
python $S init                 # creates HANDOFF.md, never overwrites
python $S read
python $S backup               # before editing
python $S log "fixed the login bug"
python $S check                # 0 clean, 1 problems
python $S add-error "port busy" "old process" "stop it by PID"
python $S find-error "port"
```

Handoff workflow commands (`--file HANDOFF.md` uses a note kept in the repository):

```bash
python $S status                         # path, content hash (sha), updated, branch
python $S save draft.md --base-sha SHA   # secret + structure check, backup, atomic write; refuses if it changed meanwhile
python $S restore                        # put the last backup back, the replaced note is kept
python $S check --strict --repo .        # sections, date older than 14 days, 120-line limit, branch match
```

`hooks/pre-push.example` is an optional git hook that blocks a push while HANDOFF.md is broken or stale.

Data lives in `~/agent-memory/<project>/`. Change it with `AGENT_MEMORY_DIR` or `--root`. Rename the history file with `--history-file`.

Error memory: when an error appears, run `find-error` first. Lines marked `TUTMADI (tekrar deneme)` are fixes that already failed, so do not retry them. After solving a new error, record it with `add-error ... --imza "fragment|fragment"` (each fragment 8+ characters or 2+ words). When a found fix worked, run `used-error <id>`; searching never changes the file. Records are JSONL (`errors.jsonl` in the memory root, shared by all projects). If `COZUM_AGI_DIR` is set, they go to `kayitlar.jsonl` there and are shared with the cozum agi. An old `ERRORS.md` is still read and, on the first write, backed up and migrated (`--errors-file` only names that legacy file).

## Limits

- The secret check looks for common patterns. It does not catch every secret.
- Concurrent sessions get a cross-process lock file and the `--base-sha` guard; hand edits sit outside that protection.
- No sync between machines; keep the note in the repository and commit it.

## Tests

```bash
python -m unittest discover -s tests
```

Run on Windows with Python 3.14. Not tried on macOS or Linux; use `python3` if `python` is missing.

## License

MIT
