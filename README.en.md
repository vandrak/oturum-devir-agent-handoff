<img src="docs/img/logo.svg" width="96" alt="oturum-devir-devam logo">

# oturum-devir-devam

**A skill and Python CLI that lets one agent session continue where another stopped.**

[Türkçe](README.md)

Claude Code, Codex or any other tool reads and updates the same `HANDOFF.md`. The script backs it up, appends a history line, checks required fields and common secret patterns, and stores solved errors.

![Session A → HANDOFF.md → Session B](docs/img/overview.en.svg)

## Install

Copy `skills/oturum-devir-devam` into your agent's skill folder:

```bash
git clone https://github.com/vandrak/oturum-devir-devam
mkdir -p ~/.claude/skills ~/.agents/skills
cp -r oturum-devir-devam/skills/oturum-devir-devam ~/.claude/skills/    # Claude Code
cp -r oturum-devir-devam/skills/oturum-devir-devam ~/.agents/skills/    # agents reading ~/.agents/skills (e.g. Codex)
```

Windows PowerShell:

```powershell
git clone https://github.com/vandrak/oturum-devir-devam
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse oturum-devir-devam\skills\oturum-devir-devam "$HOME\.claude\skills\"
```

Then say "continue where we left off" or "update the handoff".

Requirements: Python 3.8+ (standard library only).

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

Data lives in `~/agent-memory/<project>/`. Change it with `AGENT_MEMORY_DIR` or `--root`. Rename files with `--history-file` and `--errors-file`.

## Limits

- The secret check looks for common patterns. It does not catch every secret.
- No locking for two concurrent writers.
- No syncing between machines.

## Tests

```bash
python -m unittest discover -s tests
```

Run on Windows with Python 3.14. Not tried on macOS or Linux; use `python3` if `python` is missing.

## License

MIT
