# Changelog

Biçim: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Sürümleme: [SemVer](https://semver.org/).
Format: Keep a Changelog. Versioning: SemVer.

## [1.1.0] - 2026-12-25

### Eklendi / Added
- `draft --carry-over`: mevcut `HANDOFF.md` içindeki "Decisions" ve işaretlenmemiş "Open tasks" maddelerini yeni taslağa taşır. / Carries Decisions and unchecked Open tasks from the existing note into the new draft.
- `compact [--keep-done 10] [--dry-run] [--history-file]`: "Done" listesinde en yeni N maddeyi tutar, eskileri tarihli blok hâlinde geçmiş dosyasına arşivler; yedek alır, `--dry-run` yalnız önizler. / Keeps the newest N Done items, archives the rest to the history file with a dated block and backup; `--dry-run` previews without writing.
- Sürüm düzeltmesi: `handoff.py --version` → `1.1.0`, `SKILL.md` `metadata.version: "1.1.0"`, TR/EN README ve `AGENTS.md` güncellendi. / Version alignment across script, skill metadata and docs.
- Testler: 58/58 geçiyor. / 58/58 tests passing.

## [1.0.0] - 2026-12-10

İlk açık sürüm. / First public release.

### Eklendi / Added
- `handoff.py`: `init`, `read`, `backup`, `log`, `check`, `status`, `save`, `restore`; süreçler arası kilit, atomik yazım, `--base-sha` ile eski not koruması, sır denetimi. / Cross-process lock, atomic writes, `--base-sha` stale guard, secret scan.
- `draft`: git geçmişinden ve işlenmemiş dosyalardan not iskeleti (`--repo`, `--commits`, `--since`, `--out`); sır gibi görünen satırlar `(redacted)`. / Note skeleton from git history and the working tree.
- `init --template bugfix|feature|review|default`: iş türüne göre başlıklar. / Headings per kind of work.
- `diff`: not ile son yedek (ya da `--against` dosyası) arasındaki fark. / Diff against the last backup.
- Boyut bütçesi: `check --max-tokens` (varsayılan 3000, 0 kapatır) ve `status` içinde yaklaşık token sayısı. / Token budget.
- `check --json`, `status --json`: makine okur çıktı. / Machine-readable output.
- Hata hafızası: `add-error`, `find-error`, `used-error`; JSONL kayıt, eski `ERRORS.md` göçü. / Error memory.
- `kur.py --hedef claude|codex|gemini|opencode|cursor|copilot|antigravity|agents`; `/devam` ve `/devret` komut şablonları (Claude Code, Codex CLI, Gemini CLI, OpenCode); `hooks/pre-push.example`. / Installer, command templates, pre-push hook.
- `--version`. / Version flag.
