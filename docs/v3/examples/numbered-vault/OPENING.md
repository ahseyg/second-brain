# Mevcut açık işler notundan oturum açılışı (deneysel)

İkinci bir liste tutmadan, sorgusuz açılışta mevcut bir notun seçili H2 bölümlerini gösterir. Varsayılan olarak kapalıdır. İki koşul gerekir:

1. Kasada `.beyin-parts.json` içinde `seed/companion` açıkça `off` olmalı. Bu, kendi başına kanca kurmaz. [Örnek kasanın](README.md) parça ayarları Claude ve Codex kancalarını ayrıca kapatır.
2. Yalnız kancayı çağıran alt sürece `BEYIN_V3_OPENING_THREADS_CONFIG` ile güvenilir, yerel bir JSON dosyasının mutlak yolunu verin. Genel ortam değişkeni yapmayın. Kasa otomatik taranmaz. Dosya en fazla 16 KiB olmalı; bağlantı veya junction üzerinden açılmaz.

Örnek not için JSON:

```json
{
  "source_directory": "01-system/continuity",
  "source_name": "Active Threads.md",
  "headings": ["Projeler"]
}
```

Dizin kasaya göreli ve `/` ayrımlıdır. Dosya adı `Threads.md` veya `Active Threads.md` olabilir. Bir ile sekiz arasında benzersiz H2 adı seçin. Örneğin notta ayrıca `## Sistem` varsa `["Sistem", "Projeler"]` ikisini bu sırayla getirir. Alt başlıklar seçime dahildir. Normal açılış bütçesi metni kısaltabilir.

Not eşitlenmiş olmalı. Dizinde bulunmayan, değişmiş, gizli, güvenilmeyen veya kaynak sınırında kırpılmış not atlanır. Tek bir başlık bile eksik ya da çiftse seçim tümden atlanır. Deneme açıkken bu iki dosya adı sorgusuz açılışın ilgili kaynak listesinden de çıkarılır; eksik seçim tam notla tamamlanmaz. Bu bir erişim kuralı değildir: normal soruların arama kapsamını değiştirmez.

`python tests/v3_opening_threads_test.py -v` geçici kasada kurulu kancaya örnek `SessionStart` olayları verir. Gerçek istemci kurulumu veya Desktop oturumu açmaz. Denemeyi geri almak için sonraki süreçte değişkeni vermeyin; standart açılış davranışı geri gelir.
