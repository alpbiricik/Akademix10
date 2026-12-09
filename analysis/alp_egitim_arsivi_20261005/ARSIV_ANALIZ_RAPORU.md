# “Alp’e Gönderilecek Dosyalar” Arşiv Analizi

## Sonuç

Arşiv, “Güven Oluşturan Liderlik” eğitimini insan gözüyle anlamak için yeterli; fakat programa tek seferde verilip güvenilir biçimde otomatik eğitim oluşturulması için henüz tek bir tutarlı kaynak haline gelmemiştir. İçerik üç Word dosyası ve bir akış görseli arasında tekrar ediyor; video 7’nin dallanması ile video 8 sırasında alınacak yanıt makine tarafından işlenebilecek kesinlikte tarif edilmiyor.

Gelecekte programa verilecek paket için önerilen yapı:

1. Tek bir yetkili eğitim kaynak dokümanı/PDF.
2. Normalize edilmiş dosya adlarına sahip `videos` klasörü.
3. Tercihen PDF içinde veya yanında, video kimliği–dosya adı eşleşmesini içeren açık medya manifestosu.

Mevcut arşivden bugün hiçbir video çıkarılmamalıdır. On beş videonun tamamı benzersizdir ve mevcut dallanmış akışta işlevi vardır.

## Arşiv envanteri

| Varlık | İşlev | Değerlendirme |
|---|---|---|
| `1-GÜVEN OLUŞTURAN LİDERLİK MODÜL METİNLERİ VE AKIŞ DUZENLEME.docx` | Ayrıntılı anlatım metinleri, AI soruları, örnek geri bildirimler ve akış | Şu anda gerekli; tek kaynak belgeye aktarılınca ayrı dosya olarak çıkarılabilir |
| `2-GÜVEN OLUŞTURAN LİDERLİK MODÜL AKIŞ 2409.docx` | Kısa akış özeti ve birkaç uygulama notu | Büyük ölçüde tekrar; dört özgün mekanik ana belgeye taşındıktan sonra gereksiz |
| `AkademX10_AI_Destekli_Egitim_Kaynak_Dokumani.docx` | Amaç, hedefler, video envanteri, AI yönergeleri ve rubrik taslağı | Tek yetkili kaynak belge için en iyi başlangıç; ciddi ölçüde genişletilmeli |
| `AKIŞ DİYAGRAM_2.modül.png` | İnsanların akışı hızlı görmesi | Program girdisi için gereksiz; isteğe bağlı insan inceleme eki olabilir |
| 15 MP4 | Eğitim ve dallanma videoları | Hepsi gerekli ve benzersiz |

## Belgelerin karşılaştırılması

### 1. Ayrıntılı metin ve akış belgesi

Bu belge gerçek eğitim içeriğinin en kapsamlı kaynağıdır. Video anlatımları, videolardan sonraki AI konuşmaları, Ece vakası, A/B/C/D dalları, örnek AI geri bildirimleri ve gelişim görevi burada bulunuyor.

Başlıca sorunlar:

- Katılımcıya adını soruyor; ürün kullanıcı profilinden adı bildiği için AI kişiyi adıyla karşılamalıdır.
- İçerikte düzenleme notları ve bazı numaralandırma tutarsızlıkları vardır.
- AI’a verilen örnek diyaloglar ile değişmez kurallar birbirinden ayrılmamıştır. Üretim sırasında AI’ın neyi aynen koruyacağı, neyi serbestçe yazacağı belli değildir.
- Video 10, tüm yanıtların kapsamlı değerlendirilmiş olduğu izlenimini veriyor. Mevcut mimaride kapsamlı rubrik değerlendirmesi yalnızca oturum finalize edilirken bir kez çalışır. Video 10’daki bölüm, “yansıtıcı koçluk özeti” olarak tanımlanmalı veya final değerlendirmesinden sonraya taşınmalıdır.

### 2. Kısa akış belgesi

Bu belgedeki 78 anlamlı satırın 74’ü ayrıntılı belgede de bulunuyor. Yalnızca şu dört mekanik bilgi özgün:

- Video 7 sırasında seçeneklerin gösterilmesi ve seçime göre dal videosunun oynatılması.
- Video 8 sırasında seçeneklerin gösterilmesi.
- Video 8’de seçilen cevabın videoyu kesmeden daha sonraki geri bildirim için kaydedilmesi.
- Video sonrası sorunun ayrıntılı belgeye referans vermesi.

Bu dört bilgi ana kaynak belgedeki yapılandırılmış akış tablosuna taşındığında kısa akış belgesine ihtiyaç kalmaz.

### 3. AI destekli eğitim kaynak dokümanı

Bu dosya gelecekteki tek PDF’nin çekirdeği olmaya en uygun belgedir. Eğitim özeti, hedef kitle, öğrenme hedefleri, konu kapsamı, video listesi, AI üslubu ve rubrik başlangıcı içeriyor.

Eksikleri:

- Belgede 11 mantıksal video bulunurken klasörde 15 fiziksel video vardır. Video 7’nin giriş ve A/B/C/D geri bildirim dosyaları ayrı varlıklar olarak eşleştirilmemiştir.
- Belgede yazılan dosya adları gerçek dosya adlarıyla birebir uyuşmuyor. Otomatik eşleştirme güvenilir olmaz.
- Yalnızca üç AI etkileşimi tarif ediliyor. Ayrıntılı belgede video 1–6 sonrası, video 8 sonrası, video 9 yansıtması ve video 10 gelişim diyaloğu dahil daha fazla AI state’i vardır.
- Dallanma koşulları, birleşme noktası, maksimum tur, saklanacak cevap alanları, tamamlanma ölçütü ve videonun etkileşim sırasında durup durmayacağı belirtilmemiştir.
- Kaynak listesinde kesin bağlantı, yayın başlığı, tarih/sayfa ve hangi iddiayı desteklediği bulunmuyor.
- “İlk 3 saniye gelecekteki davranışı kodlar” gibi güçlü iddialar için doğrudan kaynak yoktur; kesin kaynak eklenmeli veya ifade yumuşatılmalıdır.

### 4. Akış diyagramı

Diyagram; video 1–6 arasındaki AI etkileşimlerini, video 7’den A/B/C/D geri bildirim videolarına dallanmayı ve sonra video 8’e birleşmeyi anlaşılır gösteriyor. İnsan incelemesi için faydalıdır. Ancak bu mantık ana belgedeki state tablosunda açıkça kodlandığında programa ayrıca görsel vermek gerekmez.

## Eğitim akışının gerçek yapısı

- Video 1: Karşılama ve beklenti alma.
- Video 2–6: Kavram anlatımı ve ardından AI ile kısa yansıtma/uygulama konuşmaları.
- Video 7: Ece vakası, A/B/C/D seçimi ve seçime bağlı dört geri bildirim videosundan biri.
- Video 8: Vakanın devamı; video oynarken çoktan seçmeli yanıt kaydı, ardından açık uçlu AI etkileşimi.
- Video 9: Kısa öz değerlendirme; yanıt kaydediliyor, anlık kapsamlı puanlama yapılmıyor.
- Video 10: Gelişim planı ve koçluk diyaloğu.
- Video 11: Kapanış.

Bu akış doğrusal bir video listesi değildir. Otomatik eğitim üreticisinin en azından koşullu dal, tekrar birleşme noktası ve video oynarken cevap toplama davranışlarını desteklemesi gerekir.

## Video analizi

Arşivde 15 video vardır. SHA-256 değerlerine göre ikili kopya yoktur. Tüm dosyalar 1280×720, yaklaşık 29.97 fps, H.264 ve mono seslidir. Görsel olarak aynı sunucu ve nötr arka planla tutarlı bir seri oluştururlar.

| Video | Süre |
|---|---:|
| Video 1 | 00:16 |
| Video 2 | 00:48 |
| Video 3 | 04:06 |
| Video 4 | 01:40 |
| Video 5 | 03:15 |
| Video 6 | 04:00 |
| Video 7 giriş | 01:16 |
| Video 7 A geri bildirim | 00:46 |
| Video 7 B geri bildirim | 00:40 |
| Video 7 C geri bildirim | 00:44 |
| Video 7 D geri bildirim | 00:40 |
| Video 8 | 01:29 |
| Video 9 | 00:40 |
| Video 10 | 00:26 |
| Video 11 | 01:28 |

Tüm dosyaların toplamı yaklaşık 22:14’tür. Katılımcı A/B/C/D dallarından yalnızca birini izleyeceği için gerçek yolun video süresi yaklaşık 20:10 olur. AI etkileşimleriyle 35 dakikalık toplam eğitim tahmini makuldür.

Videolar statik konuşan kişi çekimine göre yaklaşık 8 Mbps ile yüksek bit hızlıdır. Orijinaller korunarak 720p H.264 yaklaşık 1.5–2.5 Mbps ve AAC yaklaşık 128 kbps kopyalar üretilip görsel/ses QA yapılabilir. Bu, depolama ve aktarımı belirgin ölçüde azaltabilir.

## Tek kaynak PDF’de bulunması gereken alanlar

Her state için bir satır veya kart olmalı:

- Kalıcı state kimliği ve sıra numarası.
- State türü: video, AI konuşması, seçim, bilgi, değerlendirme veya kapanış.
- Kullanılacak video varlık kimliği ve tam dosya adı.
- Katılımcıya gösterilecek amaç/kısa açıklama.
- AI’ın bu state’teki amacı ve kullanacağı bilgi kapsamı.
- Açılış davranışı; kullanıcının adı profil alanından alınmalı.
- Sorulması gereken ana konu; sabit metin yalnızca gerçekten sabitse yazılmalı.
- AI’ın serbestçe üretebileceği alanlar ve kesinlikle yapmaması gerekenler.
- Minimum/maksimum tur ve kapanış kuralı.
- Kaydedilecek cevap/değişken kimliği.
- Tamamlanma koşulu ve sonraki state.
- Seçenek bazlı dallanma ve tekrar birleşme noktası.
- Etkileşim videoyu durduracak mı, video sürerken mi alınacak.
- Final rubriğine hangi cevabın kanıt sağlayacağı.
- Bu state’in koçluk mu, final değerlendirme mi olduğu.

Bu yapı sayesinde AI eğitim oluşturulurken state taslaklarını, soru çerçevelerini ve konuşma yönergelerini bir kez üretir. Çalışan eğitimde her oturum için state yapısı yeniden üretilmez; yalnızca kullanıcının yanıtına göre o state’in canlı konuşması sürdürülür.

## Gelecekte gönderilecek temiz paket

```text
Guven_Olusturan_Liderlik/
  Guven_Olusturan_Liderlik_Kaynak.pdf
  videos/
    M02_V01_OPENING.mp4
    M02_V02_TRUST_INTRO.mp4
    M02_V03_....mp4
    M02_V07_CASE_INTRO.mp4
    M02_V07_A_FEEDBACK.mp4
    M02_V07_B_FEEDBACK.mp4
    M02_V07_C_FEEDBACK.mp4
    M02_V07_D_FEEDBACK.mp4
    M02_V08_CASE_CONTINUE.mp4
    M02_V09_REFLECTION.mp4
    M02_V10_DEVELOPMENT.mp4
    M02_V11_CLOSING.mp4
```

PDF içindeki video envanterinde bu dosya adları harfiyen kullanılmalıdır. Daha güvenli yükleme için her dosyaya sabit bir `asset_id` verilmesi de önerilir.

## Bundan sonraki paketlerden çıkarılabilecekler

### Birleştirme tamamlandıktan sonra çıkarılabilir

- `2-GÜVEN OLUŞTURAN LİDERLİK MODÜL AKIŞ 2409.docx`: Dört özgün uygulama notu ana PDF’ye taşınınca.
- `AKIŞ DİYAGRAM_2.modül.png`: Akış ana PDF’de yapılandırılmış şekilde yer alınca; yalnızca insan onayı için opsiyonel tutulabilir.
- Ayrıntılı metin belgesi: Bütün özgün video metinleri, AI amaçları, örnek geri bildirimler ve kurallar ana PDF’ye eksiksiz taşındıktan sonra.

### Çıkarılmamalı

- On beş videodan hiçbiri. Video 7’nin giriş ve dört seçenek videosunun her biri farklı işleve sahiptir.
- Ana kaynak belgenin dallanma, rubrik, AI davranışı ve medya eşleşmesi bölümleri.

## İçerik kaynaklarının doğrulanması

Belgelerde anılan Gallup 2026, Edelman 2026 Trust Barometer, McKinsey Organizational Health Index ve Great Place To Work kaynaklarının resmî karşılıkları vardır. Bununla birlikte kaynakların var olması, belgedeki her özel iddiayı otomatik olarak doğrulamaz. Nihai PDF’de her güçlü sayısal veya davranışsal iddia belirli bir kaynak ve bağlantıyla eşleştirilmelidir.

## Uygulamayla uyumluluk açısından kritik boşluk

Mevcut medya state yapısı tek bir videoyu ve doğrusal sonraki adımı temsil ediyor. Bu eğitim ise video 7’de seçime göre dört videodan birini açmayı ve video 8 sırasında videoyu durdurmadan yanıt kaydetmeyi gerektiriyor. Otomatik üretim uygulanmadan önce state sözleşmesine eklemeli şekilde dallanma ve video içi etkileşim tanımı kazandırılması gerekir. Mevcut DTO’lar ve yayımlanmış eğitimler korunmalıdır.
