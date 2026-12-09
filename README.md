<img src="docs/img/logo.svg" width="96" alt="oturum-devir-devam logo">

# oturum-devir-devam

**Bir ajan oturumunun bıraktığı yerden diğerinin devam etmesini sağlayan skill ve Python CLI.**

[English](README.en.md)

Claude Code, Codex veya başka bir araç aynı `HANDOFF.md` dosyasını okur ve günceller. Script yedek alır, geçmiş satırı ekler, eksik alanı ve yaygın sır kalıplarını denetler, çözülen hataları saklar.

![Oturum A → HANDOFF.md → Oturum B](docs/img/overview.svg)

## Kurulum

```bash
git clone https://github.com/vandrak/oturum-devir-devam
cd oturum-devir-devam
python kur.py --list                      # hangi araç için nereye kurulur
python kur.py --hedef agents --scope user # ortak ~/.agents/skills yolu (çoğu araç okur)
python kur.py --hedef claude --dest .     # bu projeye, /devam ve /devret komutlarıyla
```

`--hedef`: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` yalnız gösterir, `--force` farklı dosyanın üstüne yazar, `--no-commands` yalnız skill kurar. Elle kurmak isterseniz `skills/oturum-devir-devam` klasörünü aracın skill klasörüne kopyalayın.

### Araç uyumu

| Araç | Skill yolu (proje / kullanıcı) | `/devam` `/devret` şablonu | Kaynak |
|---|---|---|---|
| Claude Code | `.claude/skills` / `~/.claude/skills` | `.claude/commands/*.md` | code.claude.com/docs |
| Codex CLI | `.agents/skills` / `~/.agents/skills` | `~/.codex/prompts/*.md` (upstream kullanımdan kaldırıldı; skill'i `$oturum-devir-devam` ile çağırın) | developers.openai.com/codex |
| Gemini CLI | `.gemini/skills` (`.agents/skills` takma adı) | `.gemini/commands/*.toml` | gemini-cli docs |
| OpenCode | `.opencode/skills` / `~/.config/opencode/skills` (`.agents/skills`, `.claude/skills` da okunur) | `.opencode/commands/*.md` | opencode.ai/docs |
| Cursor | `.cursor/skills`, `.agents/skills` | yok, skill adıyla çağrılır | cursor.com/docs |
| Copilot CLI | `.github/skills`, `.agents/skills` / `~/.copilot/skills` | yok, skill adıyla çağrılır | docs.github.com |
| Antigravity | `.agents/skills` | yok, skill adıyla çağrılır | antigravity.google/docs |

`handoff.py` araçtan bağımsız bir komut satırı aracıdır; shell komutu çalıştırabilen her ajan kullanır. Yolları 09.12.2026'da resmî belgelerden doğruladım; araçlar hızlı değiştiği için `python kur.py --list` ve kendi aracınızın belgesi esastır.

Sonra "kaldığımız yerden devam et" veya "devir notunu güncelle" deyin (ya da `/devam`, `/devret`).

Gereken: Python 3.8+ (yalnız standart kütüphane).

## Komut satırı

```bash
S=skills/oturum-devir-devam/scripts/handoff.py
python $S init                 # HANDOFF.md oluşturur, varsa dokunmaz
python $S read
python $S backup               # düzenlemeden önce
python $S log "login hatası giderildi"
python $S check                # 0 temiz, 1 sorun var
python $S add-error "port meşgul" "eski süreç" "PID ile durdur"
python $S find-error "port"
```

Devir akışı komutları (`--file HANDOFF.md` ile repodaki notu kullanabilirsiniz):

```bash
python $S status                         # yol, içerik özeti (sha), updated, branch
python $S save taslak.md --base-sha SHA  # sır + yapı denetimi, yedek, atomik yazım; arada değiştiyse reddeder
python $S restore                        # son yedeği geri koyar, ezilen not saklanır
python $S check --strict --repo .        # bölümler, 14 günden eski tarih, 120 satır sınırı, dal uyumu
```

`hooks/pre-push.example` bozuk ya da eski bir HANDOFF.md ile push'u engelleyen isteğe bağlı git kancasıdır.

Kayıt yeri `~/agent-memory/<proje>/`. `AGENT_MEMORY_DIR` veya `--root` ile değişir. Geçmiş dosyasının adı `--history-file` ile değişir.

Hata hafızası: hata çıkınca önce `find-error` ile ara. `TUTMADI (tekrar deneme)` satırları daha önce işe yaramamış çözümlerdir, tekrar deneme. Yeni hatayı çözünce `add-error ... --imza "parça|parça"` ile kaydet (her parça en az 8 karakter ya da 2 sözcük). Bulunan çözüm işe yaradıysa `used-error <id>` çalıştır; arama dosyayı değiştirmez. Kayıtlar JSONL'dir (`errors.jsonl`, bellek kökünde, projeler arası ortak). `COZUM_AGI_DIR` tanımlıysa kayıtlar `kayitlar.jsonl` olarak oraya yazılır ve çözüm ağıyla paylaşılır. Eski `ERRORS.md` okunur, ilk yazımda yedeği alınıp göç ettirilir (`--errors-file` yalnız bu eski dosyanın adıdır).

## Sınırlar

- Sır denetimi yaygın kalıpları arar. Her sırrı yakalamaz.
- Aynı dosyaya yazan oturumlar için yalnız süreçler arası kilit (`.lock` dosyası) ve `--base-sha` koruması vardır; elle düzenleme bu korumanın dışındadır.
- Makineler arası eşitleme yapmaz; notu repoda tutup commit edin.

## Test

```bash
python -m unittest discover -s tests
```

Windows üzerinde Python 3.14 ile çalıştırıldı. macOS ve Linux'ta denenmedi; `python` yoksa `python3` kullanın.

## Lisans

MIT
