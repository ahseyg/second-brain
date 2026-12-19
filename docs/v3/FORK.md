# Fork güncellemesi: önce karşılaştır, sonra prova yap

Bu araçlar fork bakımına yönelik. Python 3.11+, Git 2.38+ ve tam Git geçmişi gerekir. Kurulu bir kasaya yazmaz, dal taşımaz, commit veya push yapmaz. Ürün güncelleyicisindeki varsayılan indirme kanalı hâlâ resmî Avenox sürümüdür. Bildirimleri kapatmak kanal koruması değildir. Fork kurulumunda kaynağı belirsiz bir `update` çalıştırmayın.

## 1. Son kararlı sürümü karşılaştır

`integration` dalında, depo kökünden:

```sh
python scripts/fork_update.py
```

GitHub'ın `releases/latest` kaydını, resmî Git etiketini ve `VERSION` dosyasını karşılaştırır. Gerekirse commit nesnelerini getirir. Dalı veya yerel etiketleri güncellemez. `head` eski fork commit'i, `upstream` alınacak tam SHA'dır. `dirty` çalışma kopyasının ayrı değişiklikleri olduğunu belirtir; rapor yalnız commit'leri karşılaştırır.

- `included`: Bu commit zaten geçmişte var. Canlı kurulumun sürümünü göstermez.
- `review`: Git deneme birleşimi temiz. `commits`, `incoming_paths` ve `shared_paths` üzerinden aynı işi başka dosyada yapan kodu, varsayılan değişikliklerini, kancaları ve güncelleme kanalını da inceleyin. Metin çakışması olmaması yeterli değil. Her yerel fark için koru, uyarla veya kaldır kararı verin. Yerel farkı ancak belgelenmiş upstream davranışı aynı denemeyi yamasız geçerse kaldırın.
- `conflict` (çıkış 1): Otomatik hazırlama yok. `error` (çıkış 2): kaynak veya Git denetimi tamamlanmadı.

## 2. İncelenen commit'i ayrı kopyada hazırla

Aşağıdaki değişkenler önceki rapordaki **tam** SHA'ları ve kullanıcı kasalarıyla ilgisi olmayan, henüz var olmayan mutlak bir geliştirme dizinini temsil eder. `--local` ağdan sürüm seçmez ve commit'in resmî olduğunu doğrulamaz. Yalnız güvendiğiniz kaynaklar için kullanın.

```sh
python scripts/fork_update.py --local "$UPSTREAM_SHA" --prepare "$NEW_WORKTREE"
```

`prepared` ise yeni çalışma ağacında HEAD eski fork commit'idir; birleşim henüz commit edilmemiştir. Adayın Git indeks ağacı deneme birleşimiyle eşleşir. Hazırlama yarıda kalırsa hedef dizini inceleyin; araç otomatik temizlemez. Orijinal dalda bekleyen işi veya gerçek notları bu dizine taşımayın.

## 3. Aynı örnek kasada güncelle ve geri dön

Yeni çalışma ağacında `git diff --cached` ile gerçek birleşimi denetleyin. Test, seçilen **eski commit ve staged adaydan kod çalıştırır**. İki kaynağı da incelemeden başlatmayın. Yeni ama stage edilmemiş dosyalar provaya girmez.

```sh
python -B tests/v3_fork_rehearsal.py "$OLD_FORK_SHA"
python -B tests/v3_numbered_vault_test.py -v
python -B tests/v3_context_section_test.py -v
```

Prova eski sürümü kurar, [numaralı örnek kasada](examples/numbered-vault/README.md) yeni yerel paketin planını denetler, günceller ve `rollback` çalıştırır. Sürüm numarası artmalıdır. Her aşamada görünür Markdown, parça ayarları, soru profili, ham dizin dışlaması ve güncel/geçmiş sorguları korunmalı; dönüşte eski çekirdek dosyası bayt bazında aynı olmalı. Paket ve deneme kasası geçicidir. Çıktıdaki `tree` ile `git write-tree` eşleşmezse yeniden deneyin.

Bu kontrol dağıtım onayı değildir. Özel yayın kanalı, lisanslar, paket kaynağı, gerçek istemcide tek ve güncel bağlam ile geri dönüş ayrı kontrollerdir. Bunlar bitmeden canlı kasayı değiştirmeyin.
