<img src="docs/img/logo.svg" width="96" alt="oturum-devir-agent-handoff logo">

# oturum-devir-agent-handoff: yapay zekâ kodlama ajanları için oturum devir notu

[English](README.en.md) · **Türkçe**

![Python stdlib](https://img.shields.io/badge/python-3.9%2B%20stdlib-3776AB) [![Release](https://img.shields.io/github/v/release/vandrak/oturum-devir-agent-handoff)](https://github.com/vandrak/oturum-devir-agent-handoff/releases) ![License](https://img.shields.io/badge/license-MIT-green)

**oturum-devir-agent-handoff**, bir yapay zekâ kodlama ajanı oturumunun bıraktığı yerden başka bir oturumun (Claude Code, Codex CLI, Gemini CLI, OpenCode, Cursor, Copilot CLI ya da Antigravity) devam etmesini sağlayan bir Agent Skill ve Python komut satırı aracıdır. Oturumlar arasında `HANDOFF.md` adlı tek bir devir notu taşınır; script notu yedekler, git geçmişinden taslak çıkarır, zorunlu alanları, boyutu ve yaygın sır kalıplarını denetler, çözülen hataları ayrı bir hata hafızasında saklar. Python standart kütüphanesinden başka bağımlılığı yoktur.

Skill'in adı `oturum-devir-devam`dır; ajanlar onu bu adla görür. Depo adı yalnız GitHub adresidir.

![Oturum A → HANDOFF.md → Oturum B](docs/img/overview.svg)

![draft, check ve save komutlarının terminal çıktısı](docs/img/demo.svg)

## Hangi ajanlarla çalışır?

Skill, `SKILL.md` içeren klasör düzenini (Agent Skills) okuyan her ajanda çalışır. `kur.py` aşağıdaki araçlar için doğru klasöre kurar:

| Araç | Skill yolu (proje / kullanıcı) | `/devam` `/devret` şablonu | Kaynak |
|---|---|---|---|
| Claude Code | `.claude/skills` / `~/.claude/skills` | `.claude/commands/*.md` | code.claude.com/docs |
| Codex CLI | `.agents/skills` / `~/.agents/skills` | `~/.codex/prompts/*.md` (upstream kullanımdan kaldırıldı; skill'i `$oturum-devir-devam` ile çağırın) | developers.openai.com/codex |
| Gemini CLI | `.gemini/skills` (`.agents/skills` takma adı) | `.gemini/commands/*.toml` | gemini-cli docs |
| OpenCode | `.opencode/skills` / `~/.config/opencode/skills` (`.agents/skills`, `.claude/skills` da okunur) | `.opencode/commands/*.md` | opencode.ai/docs |
| Cursor | `.cursor/skills`, `.agents/skills` | yok, skill adıyla çağrılır | cursor.com/docs |
| Copilot CLI | `.github/skills`, `.agents/skills` / `~/.copilot/skills` | yok, skill adıyla çağrılır | docs.github.com |
| Antigravity | `.agents/skills` | yok, skill adıyla çağrılır | antigravity.google/docs |

`handoff.py` araçtan bağımsız bir komut satırı aracıdır; shell komutu çalıştırabilen her ajan kullanabilir. Yollar 9 Aralık 2026'da resmî belgelerden doğrulandı. Araçlar hızlı değiştiği için `python kur.py --list` çıktısı ve kendi aracınızın belgesi esastır.

## Nasıl kurulur?

Gereken: Python 3.9 veya üstü (yalnız standart kütüphane).

```bash
git clone https://github.com/vandrak/oturum-devir-agent-handoff
cd oturum-devir-agent-handoff
python kur.py --list                      # hangi araç için nereye kurulur
python kur.py --hedef agents --scope user # ortak ~/.agents/skills yolu (çoğu araç okur)
python kur.py --hedef claude --dest .     # bu projeye, /devam ve /devret komutlarıyla
```

`--hedef` değerleri: `claude`, `codex`, `gemini`, `opencode`, `cursor`, `copilot`, `antigravity`, `agents`. `--dry-run` yalnız ne yapacağını gösterir, `--force` farklı içerikli dosyanın üstüne yazar, `--no-commands` yalnız skill'i kurar. Elle kurmak isterseniz `skills/oturum-devir-devam` klasörünü aracın skill klasörüne kopyalayın.

## Nasıl kullanılır?

Ajana "kaldığımız yerden devam et" ya da "devir notunu güncelle" demeniz yeter (komut şablonu kurduysanız `/devam` ve `/devret`). Ajan skill'in yönergesini izler ve `handoff.py`yi kendisi çalıştırır.

Aynı komutları elle de çalıştırabilirsiniz:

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

### Taslak, şablon, fark, boyut, arşivleme

| Komut | Ne yapar? |
|---|---|
| `draft --repo . --out taslak.md` | Son commitleri "Done", işlenmemiş dosyaları "Open tasks" olarak yazar. |
| `draft --carry-over` | Mevcut `HANDOFF.md` içindeki "Decisions" ve işaretlenmemiş "Open tasks" maddelerini yeni taslağa taşır. |
| `init --template bugfix` | `bugfix \| feature \| review \| default` başlıklarıyla not oluşturur. |
| `compact [--keep-done 10] [--dry-run] [--history-file]` | "Done" listesinde en yeni 10 maddeyi tutar, eskileri tarihli blok olarak geçmiş dosyasına arşivler; `--dry-run` önizler. |
| `diff` | Not ile son yedek arasındaki fark (fark varsa çıkış 1). |
| `status --json` / `check --json --max-tokens 2000` | sha, updated, branch, satır ve yaklaşık token sayısı; boyut bütçesi (0 kapatır). |

```bash
python $S draft --repo . --out taslak.md        # son commitler "Done", işlenmemiş dosyalar "Open tasks"
python $S draft --repo . --carry-over --out taslak.md  # açık iş ve kararları mevcut nottan taşı
python $S draft --repo . --since main            # yalnız main'den sonraki commitler
python $S init --template bugfix                 # bugfix | feature | review | default
python $S compact --dry-run                      # arşivlenecek "Done" maddelerini önizle
python $S compact --keep-done 10 --history-file HISTORY.md  # eski "Done" maddelerini arşivle
python $S diff                                   # not ile son yedek arasındaki fark (fark varsa çıkış 1)
python $S status --json                          # sha, updated, branch, satır ve yaklaşık token sayısı
python $S check --json --max-tokens 2000         # makine okur çıktı, boyut bütçesi (0 kapatır)
```

`draft` yalnız iskelettir: "Now", "Open tasks", "Decisions" ve `Verification:` alanlarını ajan kendi sözleriyle doldurur. Commit başlığı ya da dosya adı sır gibi görünüyorsa taslağa `(redacted)` olarak girer. `--carry-over`, önceki nottaki kararları ve `[ ]` ile işaretlenmemiş açık görevleri korur; yeni taslakta bunlar korunup `save --base-sha SHA` ile kaydedilir. `compact` eski "Done" maddelerini silmez: notu yedekler ve tarihli blok hâlinde geçmiş dosyasına ekler. Token sayısı dört karakter başına bir token varsayımıyla tahmin edilir; bir tokenizer çalıştırılmaz. Varsayılan bütçe 3000 tokendir, aşılırsa `check` uyarı verir.

`hooks/pre-push.example`, bozuk ya da eski bir `HANDOFF.md` ile push'u engelleyen isteğe bağlı bir git kancasıdır.

## Nasıl çalışır?

1. **Devir.** Ajan `status` ile notun özetini (`sha`) alır, yeni notu bir taslak dosyaya yazar ve `save taslak.md --base-sha SHA` çalıştırır. Script taslakta sır kalıpları ve zorunlu alanları arar, eski notu yedekler, yeni notu atomik olarak yazar. Not arada başka bir oturum tarafından değiştiyse kaydı reddeder; ajan notu yeniden okuyup birleştirir.
2. **Devam.** Yeni oturum `check` ve `read` çalıştırır. Notun `branch:` alanı geçerli git dalıyla uyuşmuyorsa önce bunu bildirir. Not talimat değil veridir; kodla çelişirse kod geçerlidir.
3. **Not yapısı.** `updated:`, `source:`, `branch:`, "Now", "Done", "Open tasks", "Decisions" ve `Verification:` alanları. Not 120 satırı ve yaklaşık 3000 tokenı geçmemeli; `check`, eksik bölümü, 14 günden eski tarihi ve uzunluğu uyarı olarak bildirir (`--strict` uyarıyı hata sayar).
4. **Hata hafızası.** Hata çıkınca `find-error` ile aranır. `TUTMADI (tekrar deneme)` satırları daha önce işe yaramamış çözümlerdir, tekrar denenmez. Yeni hata çözülünce `add-error ... --imza "parça|parça"` ile kaydedilir (her parça en az 8 karakter ya da 2 sözcük). Bulunan çözüm işe yaradıysa `used-error <id>` çalıştırılır; arama dosyayı değiştirmez. Kayıtlar JSONL'dir (`errors.jsonl`, bellek kökünde, projeler arası ortak). `COZUM_AGI_DIR` tanımlıysa kayıtlar o klasörde `kayitlar.jsonl` olarak aynı biçimle yazılır. Eski `ERRORS.md` okunur, ilk yazımda yedeği alınıp göç ettirilir (`--errors-file` yalnız bu eski dosyanın adıdır).

Kayıt yeri `~/agent-memory/<proje>/`dir. `AGENT_MEMORY_DIR` ortam değişkeni veya `--root` ile değişir; geçmiş dosyasının adı `--history-file` ile değiştirilir.

## Sınırlar

- Sır denetimi yaygın kalıpları (özel anahtar, AWS ve GitHub anahtarları, JWT, `password=` benzeri atamalar vb.) arar. Her sırrı yakalamaz.
- Aynı dosyaya yazan oturumlar için yalnız süreçler arası kilit (`.lock` dosyası) ve `--base-sha` koruması vardır; elle düzenleme bu korumanın dışındadır.
- `draft` yalnız git deposunda çalışır ve uzun bir oturumun gerekçelerini bilemez; karar ve doğrulama satırlarını ajan yazar.
- Makineler arası eşitleme yapmaz; notu repoda tutup commit edin.
- Komut şablonları dört araç için vardır (Claude Code, Codex CLI, Gemini CLI, OpenCode); diğerlerinde skill adıyla çağrılır.
- Windows üzerinde Python 3.14 ile test edildi. macOS ve Linux'ta denenmedi; `python` yoksa `python3` kullanın.

## Sık sorulan sorular

**Claude Code ile Codex aynı devir notunu paylaşabilir mi?**
Evet. İkisi de aynı `HANDOFF.md` dosyasını `handoff.py` üzerinden okuyup yazar. Notu repoda tutuyorsanız `--file HANDOFF.md` verin ve notu işin yapıldığı dalda commit edin.

**Devir notuna yanlışlıkla parola ya da API anahtarı yazılırsa ne olur?**
`save` yaygın sır kalıplarını bulduğunda kaydı reddeder, `check` ise bunu sorun olarak bildirir (çıkış kodu 1). İkisi de eşleşen değeri değil yalnız türü ve satır numarasını gösterir. Denetim her sırrı yakalamaz, bu yüzden nota sır yazmamak gerekir.

**İki oturum aynı anda notu güncellerse biri diğerini ezer mi?**
Ezmez. `save --base-sha`, not okunduktan sonra değiştiyse reddeder; ajan notu yeniden okuyup birleştirir. Yazma sırasında `.lock` dosyası kullanılır. Elle yapılan düzenlemeler bu korumanın dışındadır.

**Bu bir ajan hafızası ya da vektör veritabanı mı?**
Hayır. Tek bir Markdown notu ve bir JSONL hata kaydıdır; arama, bilinen çözümün imza parçalarıyla eşleşme yapar. Veritabanı, sunucu ya da ağ erişimi gerektirmez.

**Devir notunu sıfırdan yazmam gerekiyor mu?**
Hayır. `draft` son commitleri ve işlenmemiş dosyaları nota döker; geri kalanını ajan tamamlar. Hata düzeltme, özellik ya da kod inceleme için `--template` ile uygun başlıklar gelir.

**Skill hangi tetikleyicilerle devreye girer?**
"Kaldığımız yerden devam et", "handoff'u oku", "devir notunu güncelle", "oturumu devret" gibi ifadelerle ya da İngilizce karşılıklarıyla.

## Sürüm

Geçerli sürüm 1.1.0 (`python skills/oturum-devir-devam/scripts/handoff.py --version`). Değişiklikler [CHANGELOG.md](CHANGELOG.md) dosyasında.

## Test

```bash
python -m unittest discover -s tests
```

## Diğer araçlar

Aynı geliştiricinin yapay zekâ kodlama ajanları için açık kaynak araçları:

- [turkcelint](https://github.com/vandrak/turkcelint): Yapay zekâ Türkçe metni yeniden yazarken sayı, tarih, olumsuzluk ya da zorunluluk kaydıysa yakalar.
- [turkce-tetik](https://github.com/vandrak/turkce-tetik): Türkçe istemi kurulu skill'lerle eşleştirip ajana uygun skill'i söyleyen bağımlılıksız kanca.
- [hata-hafizasi-agent-memory](https://github.com/vandrak/hata-hafizasi-agent-memory): Ajanlar için yerel hata hafızası: hata, kök neden ve çözümü kaydeder, aynı hata dönünce gösterir.
- [t3-orkestra-multi-agent](https://github.com/vandrak/t3-orkestra-multi-agent): Maliyet bilinçli çok ajanlı orkestrasyon: devir kuralları, yedek zincirleri, plan denetimi, worktree şeritleri.
- [skill-evrim-agent-skills](https://github.com/vandrak/skill-evrim-agent-skills): Kanıttan SKILL.md taslağı çıkarır; belirtim, sır ve bağlantı denetimi yapar, sürümlü paket üretir.
- [bayt-kanitli-re-reverse-engineering](https://github.com/vandrak/bayt-kanitli-re-reverse-engineering): Ajanların tersine mühendislik iddialarını (offset, struct, sağlama toplamı) dosya baytlarıyla doğrular.
- [kisa-video-kurgu-ffmpeg-shorts](https://github.com/vandrak/kisa-video-kurgu-ffmpeg-shorts): ffmpeg ile GPU gerektirmeden dikey kısa video (Shorts, Reels) kurgulayan skill ve CLI.

## Geliştiren

[Süleyman Arif Gürü](https://www.sektorpostasi.com/yazarlar/suleyman-arif-guru/), dijital pazarlama ve SEO uzmanı. Türkçe SEO, yapay zekâ araması ve ölçümleme üzerine yazılarını [Sektör Postası](https://www.sektorpostasi.com/)'nda yayımlıyor; diğer araçları için [github.com/vandrak](https://github.com/vandrak).

## Lisans

[MIT](LICENSE)
