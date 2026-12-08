---
name: oturum-devir-devam
description: "Oturumlar arası devir. HANDOFF dosyasını okur, durumu özetler, kaldığı yerden devam eder; HANDOFF.prev.md kopyasını ve GECMIS.md satırını yönetir. TR tetik: kaldığımız yerden devam et, handoff'u oku, x-history handoff oku ve devam et, devir notunu güncelle, geçen sefer ne yaptık, oturumu devret."
---
# oturum-devir-devam

## Ne zaman
Kullanıcı bir projeye geri döndüğünde ("devam et", "kaldığımız yer") ya da oturum sonunda devir notu istediğinde.

## Adımlar
1. Oku: `~/AI-Hafiza/<proje>/HANDOFF.md` (ilk ~60 satır; büyükse Read offset/limit).
2. Özetle: "Şimdi", "Açık işler" ve "Kararlar (tekrar açma)" bölümleri. `[Kullanıcı]` etiketli işleri yapma, sadece listele.
3. Yazmadan önce yedek: `cp ~/AI-Hafiza/<proje>/HANDOFF.md ~/AI-Hafiza/<proje>/HANDOFF.prev.md` (önceki HANDOFF.prev.md varsa önce tarih ekli adla yeniden adlandır, silme).
4. Güncelle: "Son yapılan", "Açık işler", "Doğrulama:" ve `guncellendi: <tarih> · kaynak: <harness>` bloğu yaz.
5. `~/AI-Hafiza/<proje>/GECMIS.md` sonuna tek satır ekle (tarih + ne yapıldı). Dosya yoksa oluştur.
6. Geçmiş araması gerekirse: `C:/Users/arifg/Obsidian/Beyin/.claude/scripts/beyin_v3_cli.py veya node ~/.claude/hooks/gecmis-index.js ara "<konu>"`.

## Doğrulama
- `HANDOFF.prev.md` önceki HANDOFF ile aynı içerikte (`cmp` ile).
- `GECMIS.md` son satırı bugünün tarihini taşıyor.
- "Doğrulama:" satırında hangi komutun çalıştığı ve sonucu yazılı; çalıştırılmayan "doğrulanmadı" diye işaretli.

## Yapma
- `HANDOFF.md` veya prev'i silme; eski yedekleri ezme.
- "Kararlar" bölümündeki kullanıcı kararını değiştirme.
- Devralınan işi doğrulamadan "bitti" yazma.
- Sır değeri (token, parola) veya `.env` içeriği yazma.

Kaynak: AI-Hafiza pipelines HANDOFF (2026-10-31 blokları) ve hermes-claudesiz HANDOFF; oturum c78a6c46 (2026-10-11, "x-history/`HANDOFF.md` oku ve devam et"); aday #8 (adaylar-2026-11-05); devir kuralı (`CLAUDE.md`).
