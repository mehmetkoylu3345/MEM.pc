# MEM-PC

MEM Personal Assistant'ın Windows sürümü. Groq ile çalışır.

## Kurulum (telefondan)
1. GitHub'da yeni repo aç (ör. MEM-PC).
2. `main.py`, `requirements.txt`, `README.md` dosyalarını yükle.
3. "Create new file" ile `.github/workflows/build.yml` adlı dosya oluştur, `build.yml` içeriğini yapıştır.
4. Actions bitince Releases sayfasından `MEM-PC.exe` dosyasını indir.

## Bilgisayarda
- İlk açılışta Ayarlar'dan Groq anahtarını gir.
- Varsayılan kısayol: Ctrl+Alt+M (başlat/durdur).
- Türkçe sesli okuma için Windows'a Türkçe ses ekle: Ayarlar > Zaman ve dil > Konuşma.
- Ayarlar ve sohbet: %APPDATA%\MEM-PC

## Yeni özellikler
- **Dikte:** "dikte başlat" de, konuştuklarını açık pencereye yazar. "yeni satır", "geri al", "dikte bitir". Tek seferlik: "yaz: merhaba". En rahatı Ayarlar'da "hep dinle" modu.
- **Hatırlatıcı:** "10 dakika sonra su içmemi hatırlat", "saat 15:30'da toplantıyı hatırlat", "5 dakika zamanlayıcı kur", "alarm kur saat 7:00", "pomodoro başlat", "hatırlatıcıları göster / iptal et". Uygulama kapalıyken dolanlar açılınca bildirilir.
- **Program kapatma:** "Chrome'u kapat" (nazikçe), "Not defterini zorla kapat". Ayrıca "masaüstünü göster", "tüm pencereleri küçült", "pencereyi kapat". Listede olmayan programı Ayarlar > Programlarım'a `isim=komut` olarak ekle.
- **Sistem bilgisi:** "pil kaç", "ram kullanımı", "işlemci", "disk durumu", "ip adresim", "sistem bilgisi".
- **Dosya bulma:** "masaüstünde fatura dosyasını bul", sonra "1. aç", "1. özetle", "dosyanın klasörünü aç". "son indirilen dosyayı aç".
- **Dosya özetleme:** "Dosya özetle" düğmesi ya da "dosyayı özetle" komutu. txt, pdf, docx ve metin dosyaları. Uzun dosyalarda ilk 12.000 karakter özetlenir.

## Ek özellikler
- **Medya:** "müziği duraklat", "sonraki şarkı", "önceki şarkı".
- **Hava durumu:** Ayarlar'dan şehri seç. "hava nasıl", "yarın hava nasıl olacak", "Ankara hava durumu". Anahtar gerekmez (Open-Meteo).
- **Günlük:** "günlüğe yaz: ...", "günlüğü oku". Dosya: Belgeler\MEM\gunluk.txt
- **Harcama defteri:** "harcama: 150 market", "market için 85,50 lira harcadım", "bugün ne kadar harcadım", "bu ay harcamalarım", "son harcamayı sil". Dosya: Belgeler\MEM\harcamalar.csv (Excel'de açılır).
- **Namaz vakitleri:** Ayarlar'dan şehir ve ülke seç. "namaz vakitleri", "akşam ezanı ne zaman". İstersen "Namaz vakti uyarıları"nı aç (Diyanet takvimi, aladhan.com).

## Telefondan bilgisayarı yönetme
1. PC: Ayarlar > Telefon bağlantısı > "Telefondan yönetime izin ver" anahtarını aç ve Kaydet. Ekrandaki 25 karakterlik kodu not al.
2. Telefon: ⚙ Ayarlar > BİLGİSAYAR > Bilgisayarım > kodu gir > "Bağla ve dene".
3. Sesle de çalışır: "bilgisayarı kilitle", "bilgisayarda müziği duraklat", "bilgisayarı kapat" (telefon onay sorar).

Güvenlik:
- Komutlar kodtan türetilen anahtarla AES-GCM ile şifrelenir. Aktarım sunucusu (varsayılan ntfy.sh) yalnızca şifreli metin görür.
- Kodu şifre gibi sakla. Yeni kod üretirsen eski telefon bağlantısı çalışmaz.
- Yalnızca izinli komutlar çalışır (kilitle, ses, medya, program aç/kapat, adres aç, mesaj, pano, dosya ara, durum). Rastgele komut ya da tuş yazdırma yoktur.
- Kapat / yeniden başlat / uyut PC'de varsayılan olarak KAPALI. Ayarlar'dan ayrıca açman gerekir.
- Telefonun saati doğru olmalı (±5 dk), yoksa komutlar reddedilir.

## Ekran ajanı (deneysel)
Fareyi ve klavyeyi kendisi kullanarak görev yapar. Windows arayüz öğelerinin adlarını okur, yapay zekâ her adımda tek hareket seçer.
- Aç: Ayarlar > Ekran ajanı > "Ekran ajanını aç". Telefondan kullanmak için "Telefondan görev verilebilsin" de aç.
- PC'de: "ajan: Chrome'da yarınki hava durumuna bak". Telefonda: ⚙ Ayarlar > BİLGİSAYAR > Bilgisayarım > "Bilgisayarda görev yaptır…" ya da sesle "bilgisayarda Chrome'u açıp hava durumuna bak".
- Durdurma: fareyi sol üst köşeye götür, Ctrl+Alt+X, "ajanı durdur" ya da telefonda "Ajanı durdur".
- Güvenlik: şifre/kart alanlarına yazmaz, terminal/PowerShell/Çalıştır kullanmaz. Gönder/sil/öde gibi adımlarda PC'de onay sorar. Telefondan başlatılan görevlerde bu adımlarda durur.
- Ekrandaki öğe adları Groq'a gider. "Görsel mod" açılırsa ekran görüntüsü de gider; model adı Ayarlar'dan değiştirilebilir.
- Arayüz öğeleri okunamazsa (bazı uygulamalar, oyunlar) görsel modu aç.

## Güvenlik özeti
- Groq anahtarı ve telefon kodu Windows DPAPI ile şifreli saklanır. Yedek dosyası bunları içermez.
- Ayarlar atomik yazılır; bozulursa `.bak` yedeğinden kurtarılır.
- Uzaktan komutlar: şifreli, tekrar oynatmaya karşı korumalı, dakikada 30 komut sınırlı, `remote.log` ile kayıt altında.
- Dosya açarken programları (.exe, .bat, .lnk ...) çalıştırma Ayarlar'dan seçilir (varsayılan açık). Kapatırsan bu türler yalnızca klasörde gösterilir.
- Bağımlılıklar ve GitHub eylemleri sabitlendi. Her yayında `MEM-PC.exe.sha256` dosyası vardır.
- Ayrıntılar ve bilinen sınırlar: GUVENLIK_RAPORU.md
