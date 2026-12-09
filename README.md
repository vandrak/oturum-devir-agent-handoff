<img src="docs/img/logo.svg" width="96" alt="oturum-devir-devam logo">

# oturum-devir-devam

**Bir ajan oturumunun bıraktığı yerden diğerinin devam etmesini sağlayan skill ve Python CLI.**

[English](README.en.md)

Claude Code, Codex veya başka bir araç aynı `HANDOFF.md` dosyasını okur ve günceller. Script yedek alır, geçmiş satırı ekler, eksik alanı ve yaygın sır kalıplarını denetler, çözülen hataları saklar.

![Oturum A → HANDOFF.md → Oturum B](docs/img/overview.svg)

## Kurulum

`skills/oturum-devir-devam` klasörünü aracınızın skill klasörüne kopyalayın:

```bash
git clone https://github.com/vandrak/oturum-devir-devam
mkdir -p ~/.claude/skills ~/.agents/skills
cp -r oturum-devir-devam/skills/oturum-devir-devam ~/.claude/skills/    # Claude Code
cp -r oturum-devir-devam/skills/oturum-devir-devam ~/.agents/skills/    # ~/.agents/skills okuyan araçlar (ör. Codex)
```

Windows PowerShell:

```powershell
git clone https://github.com/vandrak/oturum-devir-devam
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse oturum-devir-devam\skills\oturum-devir-devam "$HOME\.claude\skills\"
```

Sonra "kaldığımız yerden devam et" veya "devir notunu güncelle" deyin.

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

Kayıt yeri `~/agent-memory/<proje>/`. `AGENT_MEMORY_DIR` veya `--root` ile değişir. Geçmiş dosyasının adı `--history-file` ile değişir.

Hata hafızası: hata çıkınca önce `find-error` ile ara. `TUTMADI (tekrar deneme)` satırları daha önce işe yaramamış çözümlerdir, tekrar deneme. Yeni hatayı çözünce `add-error ... --imza "parça|parça"` ile kaydet (her parça en az 8 karakter ya da 2 sözcük). Bulunan çözüm işe yaradıysa `used-error <id>` çalıştır; arama dosyayı değiştirmez. Kayıtlar JSONL'dir (`errors.jsonl`, bellek kökünde, projeler arası ortak). `COZUM_AGI_DIR` tanımlıysa kayıtlar `kayitlar.jsonl` olarak oraya yazılır ve çözüm ağıyla paylaşılır. Eski `ERRORS.md` okunur, ilk yazımda yedeği alınıp göç ettirilir (`--errors-file` yalnız bu eski dosyanın adıdır).

## Sınırlar

- Sır denetimi yaygın kalıpları arar. Her sırrı yakalamaz.
- Eşzamanlı iki yazan için kilit yoktur.
- Makineler arası eşitleme yapmaz.

## Test

```bash
python -m unittest discover -s tests
```

Windows üzerinde Python 3.14 ile çalıştırıldı. macOS ve Linux'ta denenmedi; `python` yoksa `python3` kullanın.

## Lisans

MIT
