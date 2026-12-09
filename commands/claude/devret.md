---
description: Hand the session off - update the note, verify, log
---
Hand off this session using the oturum-devir-devam skill. Script: `python @@SKILL_DIR@@/scripts/handoff.py`.

1. `status` and keep the `sha`. Write the new note to a draft file (same template: updated, source, branch, Now, Done newest first, Open tasks with an owner tag, Decisions, Verification). Never put secrets in it.
2. `Verification:` lists the command you ran and its result; anything not run is "not verified".
3. `save <draft> --base-sha <sha>`. If it refuses because the note changed, read it again and merge instead of overwriting.
4. `log "what changed"`, then `check --strict` (add `--repo .` inside a git repository) and fix every problem.
5. New errors you solved: `add-error`. Show `git status`; do not commit or push unless the user asks.

$ARGUMENTS
