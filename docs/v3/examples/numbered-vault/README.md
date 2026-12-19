# Numaralı Obsidian kasası / Numbered vault

Bu fork için isteğe bağlı, kurgusal örnek. `vault/` altında `00HomePage.md`, `00-raw/` (ham girdi), `01-system/continuity/` (açık konu bağlantıları), `02-library/`, `03-projects/`, `04-wiki/` ve `05-outputs/` var. Asıl karar proje notunda; açık konular dosyası yalnız ona yönlendirir. Mevcut kasanızdaki notları yeniden adlandırmanız gerekmez.

## Yerel deneme

Depo kökünden `python -B tests/v3_numbered_vault_test.py -v` çalıştırın. Test, yalnız geçici bir kullanıcı dizini, kasa kopyası ve ayrı indeks kullanır. Kurulum planı ve kurulumdan sonra üç eşitleme yapar. Örneği teslim edilen bir sürüm paketi veya mevcut kasanızı taşıyan bir komut olarak kullanmayın.

Aynı deneyi elle yapmak için **boş bir geçici ortamda** çalışın:

1. `vault/` içeriğini yeni bir deneme kasasına kopyalayın. Yanındaki `parts.json` dosyasını bu kopyanın köküne `.beyin-parts.json` adıyla koyun. Var olan parça ayarlarının üzerine yazmayın. `questions.json` kopyasını kasa ve kaynak deposu dışında tutun.
2. Aşağıdaki POSIX örneğinde `VAULT`, `STATE` ve `QUESTIONS` birbirinden ayrı mutlak yolları belirtir. `STATE` yeni, kasanın dışında bir dizin olmalı. Önce `--plan` çıktısındaki hedefleri kontrol edin. Kurulum gizli araç dizinleri ve çalıştırıcılar ekler. Varsayılan kurulum değişmez.

```sh
python scripts/install_v3.py --vault "$VAULT" --state "$STATE" --exclude-component agents_block --exclude-component harnesses/antigravity --index-exclude-dir 00-raw --plan
# Yalnız hedefler doğruysa aynı komutu --plan olmadan çalıştırın. Ardından:
cd "$VAULT"
python beyin.py sync
BEYIN_V3_CONTEXT_PROFILE="$QUESTIONS" python beyin.py context 'Amber nerede kalmıştık?' --json
BEYIN_V3_CONTEXT_PROFILE="$QUESTIONS" python beyin.py context 'Amber eskiden nasıldı?' --json
BEYIN_V3_CONTEXT_PROFILE="$QUESTIONS" python beyin.py context 'Amber hangi projeler açık?' --json
```

İlk soru 06:00 ile açık işi, ikinci soru 03:40’ı, üçüncü soru `Active Threads.md` içindeki `Projeler` bölümünü getirir. `--no-profile` ile karşılaştırın. Uygun başlık yoksa veya birden çok başlık eşleşiyorsa o not atlanır. Bir rol tüm klasörün yetkisini ya da bir kararın doğruluğunu belirlemez.

`00-raw` adındaki dizinler bu kurulumda indeks dışında kalır. Diğer dizinler, `05-outputs` dahil, sırf adlarına bakılarak özel veya yayımlanabilir sayılmaz. Gerçek veriyle çalışmadan önce erişim ve indeks kapsamını ayrıca belirleyin. Örnek varsayılan companion notlarını oluşturmaz ve `Active Threads.md` dosyasını otomatik oturum açılışına **bağlamaz**. [Soru profili](../../MARKDOWN.md#optional-local-question-routing) yalnız açık `context` komutu içindir; Jev, kancalar ve `--list` için geçerli değildir. [Parça ayarları](../../PARTS.md) ve indeks kapsamı ayrıdır.
