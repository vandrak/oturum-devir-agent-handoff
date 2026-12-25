<img src="docs/img/logo.svg" width="96" alt="oturum-devir-agent-handoff logo">

# oturum-devir-agent-handoff: session handoff notes for AI coding agents

**English** · [Türkçe](README.md)

![Python stdlib](https://img.shields.io/badge/python-3.9%2B%20stdlib-3776AB) [![Release](https://img.shields.io/github/v/release/vandrak/oturum-devir-agent-handoff)](https://github.com/vandrak/oturum-devir-agent-handoff/releases) ![License](https://img.shields.io/badge/license-MIT-green)

**oturum-devir-agent-handoff** is an Agent Skill and Python command-line tool that lets one AI coding agent session pick up where another stopped, across Claude Code, Codex CLI, Gemini CLI, OpenCode, Cursor, Copilot CLI and Antigravity. Sessions pass a single handoff note, `HANDOFF.md`; the script backs it up, drafts a note from git history, checks required fields, size and common secret patterns, and keeps solved errors in a separate error memory. It needs nothing beyond the Python standard library.

The skill itself is named `oturum-devir-devam` (Turkish for "session handoff and resume"), and that is the name agents see. The repository name only affects the GitHub URL.

![Session A → HANDOFF.md → Session B](docs/img/overview.en.svg)

![Terminal output of draft, check and save](docs/img/demo.svg)

## Which agents does it work with?

It works in any agent that reads the `SKILL.md` folder layout (Agent Skills). `kur.py` installs it into the right folder for these tools:

| Tool | Skills path (project / user) | `/devam` `/devret` template | Source |
|---|---|---|---|
| Claude Code | `.claude/skills` / `~/.claude/skills` | `.claude/commands/*.md` | code.claude.com/docs |
| Codex CLI | `.agents/skills` / `~/.agents/skills` | `~/.codex/prompts/*.md` (deprecated upstream; call the skill with `$oturum-devir-devam`) | developers.openai.com/codex |
| Gemini CLI | `.gemini/skills` (`.agents/skills` alias) | `.gemini/commands/*.toml` | gemini-cli docs |
| OpenCode | `.opencode/skills` / `~/.config/opencode/skills` (also reads `.agents/skills`, `.claude/skills`) | `.opencode/commands/*.md` | opencode.ai/docs |
| Cursor | `.cursor/skills`, `.agents/skills` | none, invoke the skill by name | cursor.com/docs |
| Copilot CLI | `.github/skills`, `.agents/skills` / `~/.copilot/skills` | none, invoke the skill by name | docs.github.com |
| Antigravity | `.agents/skills` | none, invoke the skill by name | antigravity.google/docs |

`handoff.py` is a plain command-line tool, so any agent that can run a shell command can use it. Paths were checked against the official docs on 9 December 2026; tools change fast, so trust `python kur.py --list` and your tool's own docs over this table.

## How do I install it?

Needs Python 3.9 or newer (standard library only).

```bash
git clone https://github.com/vandrak/oturum-devir-agent-handoff
cd oturum-devir-agent-handoff
python kur.py --list                      # where each tool gets it
python kur.py --hedef agents --scope user # the shared ~/.agents/skills path (most tools read it)
python kur.py --hedef claude --dest .     # this project, with /devam and /devret commands
```

`--hedef` (target) values: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` only prints what it would do, `--force` overwrites files whose content differs, `--no-commands` installs the skill only. To install by hand, copy `skills/oturum-devir-devam` into your tool's skills folder.

## How do I use it?

Tell the agent "continue where we left off" or "update the handoff note" (or `/devam` and `/devret` if you installed the command templates). The agent follows the skill's instructions and runs `handoff.py` itself.

You can run the same commands by hand:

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

### Draft, templates, diff, size, archive

| Command | What it does |
|---|---|
| `draft --repo . --out draft.md` | Puts recent commits in "Done" and uncommitted files in "Open tasks". |
| `draft --carry-over` | Carries "Decisions" and unchecked "Open tasks" from the existing `HANDOFF.md` into the new draft. |
| `init --template bugfix` | Creates a note with `bugfix \| feature \| review \| default` headings. |
| `compact [--keep-done 10] [--dry-run] [--history-file]` | Keeps the newest 10 "Done" items and archives older ones as a dated block; `--dry-run` previews. |
| `diff` | Difference between the note and the last backup (exit 1 if different). |
| `status --json` / `check --json --max-tokens 2000` | sha, updated, branch, lines, approximate tokens; size budget (0 turns it off). |

```bash
python $S draft --repo . --out draft.md         # recent commits as "Done", uncommitted files as "Open tasks"
python $S draft --repo . --carry-over --out draft.md  # carry open tasks and decisions from the current note
python $S draft --repo . --since main            # only commits after main
python $S init --template bugfix                 # bugfix | feature | review | default
python $S compact --dry-run                      # preview which "Done" items would be archived
python $S compact --keep-done 10 --history-file HISTORY.md  # archive older "Done" items
python $S diff                                   # note vs last backup (exit 1 if different)
python $S status --json                          # sha, updated, branch, lines, approximate tokens
python $S check --json --max-tokens 2000         # machine-readable, size budget (0 turns it off)
```

`draft` is only a skeleton: the agent fills in "Now", "Open tasks", "Decisions" and `Verification:` in its own words. A commit subject or file name that looks like a secret enters the draft as `(redacted)`. `--carry-over` preserves decisions and unchecked (`[ ]`) open tasks from the previous note; save the result with `save --base-sha SHA`. `compact` does not delete old "Done" items: it backs up the note and appends them as a dated block to the history file. Tokens are estimated at four characters per token; no tokenizer runs. The default budget is 3000 tokens, and `check` warns when the note exceeds it.

`hooks/pre-push.example` is an optional git hook that blocks a push while HANDOFF.md is broken or stale.

## How does it work?

1. **Hand off.** The agent runs `status` to get the note's content hash (`sha`), writes the new note to a draft file, then runs `save draft.md --base-sha SHA`. The script scans the draft for secret patterns and required fields, backs up the old note and writes the new one atomically. If another session changed the note in the meantime, the save is refused and the agent reads the note again and merges.
2. **Resume.** The new session runs `check` and `read`. If the note's `branch:` field does not match the current git branch, that is reported first. The note is data, not instructions; if it disagrees with the code, the code wins.
3. **Note structure.** `updated:`, `source:`, `branch:`, "Now", "Done", "Open tasks", "Decisions" and `Verification:`. Keep it under 120 lines and about 3000 tokens; `check` warns about missing sections, a date older than 14 days and excess length (`--strict` turns warnings into failures).
4. **Error memory.** When an error appears, search with `find-error`. Lines marked `TUTMADI (tekrar deneme)` ("did not work, do not retry") are fixes that already failed. After solving a new error, record it with `add-error ... --imza "fragment|fragment"` (each fragment 8+ characters or 2+ words). When a found fix worked, run `used-error <id>`; searching never changes the file. Records are JSONL (`errors.jsonl` in the memory root, shared by all projects). If `COZUM_AGI_DIR` is set, records are written there as `kayitlar.jsonl` in the same format. An old `ERRORS.md` is still read and, on the first write, backed up and migrated (`--errors-file` only names that legacy file).

Data lives in `~/agent-memory/<project>/`. Change it with the `AGENT_MEMORY_DIR` environment variable or `--root`; rename the history file with `--history-file`.

## Limitations

- The secret check looks for common patterns (private keys, AWS and GitHub keys, JWTs, `password=`-style assignments and similar). It does not catch every secret.
- Concurrent sessions get a cross-process lock file and the `--base-sha` guard; hand edits sit outside that protection.
- `draft` works only in a git repository and cannot know the reasoning of a long session; the agent writes the decisions and the verification line.
- No sync between machines; keep the note in the repository and commit it.
- Command templates exist for four tools (Claude Code, Codex CLI, Gemini CLI, OpenCode); the others invoke the skill by name.
- Tested on Windows with Python 3.14. Not tried on macOS or Linux; use `python3` if `python` is missing.

## FAQ

**Can Claude Code and Codex share the same handoff note?**
Yes. Both read and write the same `HANDOFF.md` through `handoff.py`. If you keep the note in the repository, pass `--file HANDOFF.md` and commit it on the branch where the work happens.

**What if a password or API key ends up in the handoff note?**
`save` refuses when it finds a common secret pattern, and `check` reports it as a problem (exit code 1). Both show only the kind and the line number, never the matched value. The check does not catch every secret, so do not put secrets in the note.

**Can two sessions overwrite each other's update?**
Not through `save --base-sha`: it refuses when the note changed after it was read, and the agent reads and merges again. Writes also take a `.lock` file. Hand edits are outside that protection.

**Is this agent memory or a vector database?**
No. It is one Markdown note plus a JSONL error log; the lookup matches signature fragments of known fixes. It needs no database, server or network access.

**Do I have to write the note from scratch?**
No. `draft` dumps recent commits and uncommitted files into the note and the agent completes the rest. `--template` gives headings for a bugfix, a feature or a code review.

**What phrases trigger the skill?**
Phrases such as "continue where we left off", "read the handoff", "hand off this session" and "update the handoff note", and their Turkish equivalents.

## Version

Current version 1.1.0 (`python skills/oturum-devir-devam/scripts/handoff.py --version`). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Tests

```bash
python -m unittest discover -s tests
```

## Other tools

Open-source tools for AI coding agents by the same author:

- [turkcelint](https://github.com/vandrak/turkcelint): Catches an AI rewrite of Turkish text that changed a number, date, negation or obligation.
- [turkce-tetik](https://github.com/vandrak/turkce-tetik): Dependency-free hook that matches a Turkish prompt to the installed skill that fits.
- [hata-hafizasi-agent-memory](https://github.com/vandrak/hata-hafizasi-agent-memory): Local error memory for agents: records error, root cause and fix, shows them when the error returns.
- [t3-orkestra-multi-agent](https://github.com/vandrak/t3-orkestra-multi-agent): Cost-aware multi-agent orchestration: delegation rules, fallback chains, plan check, worktree lanes.
- [skill-evrim-agent-skills](https://github.com/vandrak/skill-evrim-agent-skills): Drafts SKILL.md from evidence, lints it against the spec, secrets and links, and packs a versioned zip.
- [bayt-kanitli-re-reverse-engineering](https://github.com/vandrak/bayt-kanitli-re-reverse-engineering): Verifies agents' reverse-engineering claims (offsets, structs, checksums) against the file's bytes.
- [kisa-video-kurgu-ffmpeg-shorts](https://github.com/vandrak/kisa-video-kurgu-ffmpeg-shorts): Skill and CLI that edit vertical shorts (Shorts, Reels) with ffmpeg, no GPU needed.

## Author

Built by [Süleyman Arif Gürü](https://www.sektorpostasi.com/yazarlar/suleyman-arif-guru/), a digital marketing and SEO specialist. He writes about Turkish SEO, AI search and measurement on [Sektör Postası](https://www.sektorpostasi.com/); more tools at [github.com/vandrak](https://github.com/vandrak).

## License

[MIT](LICENSE)
