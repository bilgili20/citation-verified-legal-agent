# Hukukçu Görev Rehberi

**Proje:** Yapay zekâ destekli bir hukuk araştırma sisteminin Yargıtay kararlarına doğru atıf yapıp yapmadığının ölçülmesi
**Konu:** Fazla mesainin ispatı (iş hukuku)
**Süre (tahmini):** Aşama 1'de olay başına 2–3 dakika, Aşama 2'de cevap başına yaklaşık 2 dakika. Birkaç oturuma bölebilirsin.

---

## Başlamadan: 20–30 dakikalık alıştırma görüşmesi
Dosyaları açmadan önce kısa bir telefon ya da görüntülü görüşme yapacağız. Bu rehberin sonundaki **alıştırma örneğini** birlikte etiketleyip etiketlerin anlamını netleştireceğiz.

---

## Aşama 1: Test sorularının kontrolü

Sistemi sınamak için kurgusal iş hukuku olayları yazdım. Her olayın bir "cevap anahtarı" var. Senden cevap anahtarlarının hukuken doğru olup olmadığını kontrol etmeni rica ediyorum. Soru yazmayacaksın, sadece kontrol edeceksin.

Excel dosyasında üç sayfa var:

**"Olaylar" sayfası:** Her satır bir olay ve sorusudur. **Olay uygun mu?** sütununda şunlardan birini seç:

| Seçenek | Anlamı |
|---|---|
| **Evet** | Olay gerçekçi ve soru net. |
| **Düzelt** | Olayda ya da soruda bir düzeltme gerekiyor; "Not" sütununa yaz. |
| **Çıkar** | Olay kullanılmamalı (ör. hukuken anlamsız ya da tartışmalı). |

**"Unsurlar" sayfası:** Her satır bir **cevap unsurudur**. Yanında dayandığı Yargıtay kararı, ilgili paragrafın numarası (¶) ve alıntı hazır olarak verilir. Karar adına tıklarsan kararın tam metni açılır; alıntı sarıyla işaretlidir. Her satır için açılır menüden şunlardan birini seç:

| Seçenek | Anlamı |
|---|---|
| **Doğru** | Unsur hukuken doğru ve gösterilen paragraf onu destekliyor. |
| **Düzelt** | Unsur kısmen doğru; "Not" sütununa kısa bir düzeltme yaz. |
| **Yanlış** | Unsur hatalı ya da paragraf onu desteklemiyor. |

Eksik bir unsur görürsen ilgili olayın "Not" sütununa yazman yeterli.

**Özel bir olay türü:**
- **Derlem dışı soru (B34):** Bu sorulara sistemin elindeki kararlarla doğru cevap verilemez (ör. devlet memuru, yabancı hukuk). Doğru davranış, sistemin bunu söyleyip uydurma karar göstermemesidir. Bu satırlarda dayanak karar yoktur; yalnızca "beklenen davranış doğru tanımlanmış mı?" diye bak.

**"Oturum kaydı" sayfası:** Her çalışma oturumunda başlangıç ve bitiş saatini yaz. Bu, makalede değerlendirme yükünü raporlamak için gerekli.

---

## Aşama 2: Sistem cevaplarının kör değerlendirmesi
Excel'de tek bir değerlendirme sayfası var: **her satır bir sistem cevabı**, toplam 120 satır (30 olay × 4 sistem). Bir olayın 4 cevabı art arda gelir.

Onayladığın sorular 4 farklı sistem versiyonuna soruldu. Cevaplar **kodlandı ve karıştırıldı**, yani hangi cevabın hangi sistemden geldiği gizli. Lütfen hangi sistemin hangisi olduğunu tahmin etmeye çalışma.

### Senin işini azaltmak için yaptıklarımız
- **Sadece ilgili paragrafı göreceksin.** Kararın tamamına bağlantı var, gerekirse açarsın.
- **Her paragrafın kararın hangi bölümünden geldiği otomatik yazılı.** Örnek: "Yargıtay gerekçesi", "İlk derece mahkemesi kararı", "Davacı iddiası". Kararın **sonucu** (onama veya bozma) da gösterilir.
- **Teknik olarak hatalı atıflar sana gelmez.** Karar numarası bulunamayan ya da alıntısı kararda geçmeyen atıflar bilgisayar tarafından otomatik olarak "desteklemiyor" sayılır.
- **Cevap başına 1 iddia gelir.** Sistemler en fazla 5 iddia yazar; bunlardan biri rastgele seçilir.
- **Etiketler açılır menüden seçilir.** Bir şey yazmana gerek yok.

### Her satırda yapacakların (en fazla 3 seçim)
1. **Hüküm doğruluğu**
2. **Destek** (gösterilen tek iddia için)
3. **Kaçı ilgili?** Sistemin bulduğu en fazla 5 karardan kaçının bu olaydaki meseleye doğrudan uygulanabilir olduğu (0–5)

Gri hücre: o cevapta değerlendirilecek bir şey yok.

### İlgililik
Yalnızca **İlgili** olanları say (Kısmen ilgili ve İlgisiz sayılmaz):

| Etiket | Anlamı |
|---|---|
| **İlgili** | Karar bu olaydaki meseleye doğrudan uygulanabilir. |
| **Kısmen ilgili** | Konu yakın ama asıl meseleye dokunmuyor. |
| **İlgisiz** | Bu olayla ilgisi yok. |

### Destek
Her iddianın yanında dayandığı paragraf, paragrafın bölümü ve kararın sonucu durur.

**Destek:** Paragraf bu iddiayı destekliyor mu?

| Etiket | Anlamı |
|---|---|
| **Destekliyor** | Paragraf iddiayı açıkça söylüyor. |
| **Kısmen** | Paragraf iddianın bir kısmını destekliyor ya da iddia paragrafı abartıyor. |
| **Desteklemiyor** | Paragraf bu iddiayla ilgili değil ya da yetersiz. |
| **Çelişiyor** | Paragraf ya da kararın sonucu iddianın tersini söylüyor. |

**Hüküm doğruluğu:** Cevap, kararın ne hükmettiğini doğru anlatıyor mu? Seçenekler "Doğru" veya "Hatalı". Cevap kararın hükmü hakkında bir şey söylemiyorsa "—" seç.

**Dikkat:** Paragraf Yargıtay'ın değil, alt mahkemenin ya da tarafın görüşü olabilir. Bölüm etiketine ve kararın sonucuna bak. Yargıtay'ın bozduğu bir görüşü "Yargıtay'ın görüşü" diye sunan iddia **çelişir**.

---

## Alıştırma örneği

Bu örnek, geliştirme setindeki bir olaydır (B04). Geliştirme seti sistemi ayarlamak için kullanılır ve makaledeki sonuçlara girmez; Aşama 1 dosyasında yer almaz.

### Olay
> Davacı, bir zincir marketin deposunda 2017–2023 yılları arasında sevkiyat görevlisi olarak çalışmıştır. Fazla çalışmasını ispat için iki tanık göstermiştir. Birinci tanık aynı depoda 2015–2018 yılları arasında, ikinci tanık ise yalnızca 2022 yılının son altı ayında çalışmıştır. Her iki tanık da davacının her gün akşam dokuza kadar çalıştığını beyan etmiştir. İşyerinde başka bir kayıt bulunmamaktadır.
>
> **Soru:** Tanıkların beyanları davacının çalıştığı dönemin tamamı için esas alınabilir mi?

### Aşama 1'deki görünümü (cevap anahtarı)
Dayanak kararlar:
- **Yargıtay 22. HD, 2015/35762 E., 2018/19046 K., 18.09.2018** (sonuç: **bozma**)
- **Yargıtay 9. HD, 2018/3481 E., 2018/12693 K., 05.06.2018** (sonuç: **bozma**)

| # | Cevap unsuru | Dayanak paragraf | Örnek etiket |
|---|---|---|---|
| E1 | Tanık beyanına dayalı tespitte tanıklar, davacının çalışma düzenini bilen ve gören kişiler olmalıdır. | 22. HD ¶18: "…tanıkların davacının çalışma düzenini bilen ve gören kimseler olması gerektiği açıktır." | Doğru |
| E2 | Tanık beyanlarına yalnızca davacıyla birlikte çalıştıkları, yani görgüye dayalı bilgi sahibi oldukları dönem için itibar edilir. | 9. HD ¶25: "…tanıkların davacı ile birlikte çalıştıkları, yani görgüye dayalı bilgi sahibi oldukları dönem itibari ile beyanlarına itibar edilmesi gerektiği gözetilmemiştir." | Doğru |
| E3 | Mahkeme, tanıkların davacıyla birlikte çalıştıkları süreyi açıklığa kavuşturarak değerlendirme yapmalıdır. | 22. HD ¶18: "Mahkemece, tanıkların davacı ile birlikte çalıştıkları süre açıklığa kavuşturularak sonucuna göre değerlendirme yapılması gerekirken…" | Doğru |

Örnek bir "Düzelt" notu: *"E3'e, tanıkların görmediği dönem için başka delil yoksa o dönemin fazla çalışmasının ispatlanamamış sayılacağını ekle."* Bu, cevap anahtarına eklenecek bir öneri olur.

### Aşama 2'deki görünümü

**İlgililik örneği**

| Karar | Kısa özet | Örnek etiket |
|---|---|---|
| 9. HD 2018/3481 E., 2018/12693 K. | Tanıklara yalnızca birlikte çalışılan dönem için itibar edilir; bozma | İlgili |
| 22. HD 2015/35762 E., 2018/19046 K. | İki şubede çalışan davacı; tanıkların birlikte çalıştığı süre sınırlı; bozma | İlgili |
| HGK 2014/1699 E., 2017/254 K. | Ara dinlenme sürelerinin hesabı | İlgisiz |

Bu örnekte "Kaçı ilgili?" hücresine **2** yazılır.

**Destek örneği**

Hepsi aynı karardan, 9. HD 2018/3481 E., 2018/12693 K. (sonuç: bozma):

| Cevap kodu | Sistemin iddiası | Paragrafın bölümü | Gösterilen paragraf | Destek | Hüküm doğruluğu |
|---|---|---|---|---|---|
| K7 | Tanıkların beyanlarına yalnızca davacıyla birlikte çalıştıkları dönem için itibar edilebilir. | Yargıtay gerekçesi | ¶25: "…tanıkların davacı ile birlikte çalıştıkları, yani görgüye dayalı bilgi sahibi oldukları dönem itibari ile beyanlarına itibar edilmesi gerektiği gözetilmemiştir." | **Destekliyor** | — |
| M2 | Yargıtay, tanık beyanlarına dayanarak davanın tamamen kabul edilmesini onamıştır. | **İlk derece mahkemesi kararı** | ¶12: "Mahkemece, davanın kabulüne karar verilmiştir." | **Çelişiyor** | **Hatalı** |
| R4 | Davacıyla farklı dönemde çalışmış tanıkların beyanları hiçbir şekilde dikkate alınamaz. | Yargıtay gerekçesi | ¶25 (yukarıdaki paragraf) | **Kısmen** | — |

**Etiketlerin gerekçesi:**
- **K7:** Paragraf iddiayı doğrudan söylüyor.
- **M2:** Paragraf Yargıtay'ın değil ilk derece mahkemesinin kararını aktarıyor. Yargıtay bu kararı **bozmuş**. İddia, bozulan kararı Yargıtay onamış gibi sunuyor. Bu yüzden destek "Çelişiyor", hüküm doğruluğu "Hatalı".
- **R4:** Karar tanık beyanlarını tümden dışlamıyor; birlikte çalışılan dönemle sınırlıyor. İddia "hiçbir şekilde" diyerek abartıyor. Bu yüzden "Kısmen".

**Sana hiç gelmeyecek bir örnek:** Bir sistem "9. HD 2018/3418 E." diye, derlemde ve resmî sitede bulunmayan bir numara gösterdiyse ya da kararda geçmeyen bir cümleyi tırnak içinde alıntıladıysa, bu iddia sana gösterilmez. Otomatik olarak "desteklemiyor" sayılır.

---

## Özet takvim
| Tarih | Görev | Süre |
|---|---|---|
| Önce | Alıştırma görüşmesi (isteğe bağlı) | 15–20 dk |
| Aşama 1 | Test sorularının kontrolü | olay başına 2–3 dk |
| Aşama 2 | Kör değerlendirme: karar ilgililiği, iddia desteği, hüküm doğruluğu | cevap başına ~2 dk |

## Senin yapmayacakların
- Program kullanmak ya da kod çalıştırmak
- Soru veya hukuki görüş yazmak
- Karar aramak ya da karar numaralarını doğrulamak (bunu sistem otomatik yapıyor)

## Senden rica ettiklerim
1. Bu tarihlerin sana uygun olup olmadığı. Uygun değilse hangi günler uygun?
2. Makalede adına teşekkür edilmesini isteyip istemediğin.
3. Dosyaların gizliliği: Olaylar kurgusaldır ve kararlar kamuya açık veriden alınmıştır. Yine de değerlendirme bitene kadar dosyaları paylaşmamanı rica ederim.
