# MEM-PC güvenlik ve kalite incelemesi (22 Aralık 2026)

**Yöntem:** satır satır kod incelemesi, otomatik taramalar (pyflakes, bandit), bağımlılık taraması (pip-audit), GitHub repolarında
(MEM.pc ve jarvisTel, tüm geçmiş) gizli bilgi taraması, 39 yeni güvenlik testi ve önceki tüm test setlerinin yeniden çalıştırılması.

**Sonuç:** 18 sorun bulundu, 18'i düzeltildi. Aşağıda düzeltilemeyen sınırlar ayrıca listelendi.

## Yüksek
| # | Sorun | Düzeltme |
|---|-------|----------|
| 1 | Yedekten geri yükleme dosyadaki her ayarı kör alıyordu. Kötü niyetli bir "yedek", PC'yi saldırganın koduyla eşleştirip uzaktan yönetimi ve ajanı açabilirdi. | Yalnızca zararsız tercihler geri yüklenir (beyaz liste), tür ve uzunluk denetlenir, kabuk karakterli program yolları reddedilir. Anahtar, telefon kodu, uzaktan yönetim ve ajan izinleri yedekle taşınmaz. |
| 2 | Groq anahtarı ve telefon eşleştirme kodu `settings.json` içinde düz metindi (yedeğe de giriyordu). | Windows DPAPI ile şifrelenir (yalnızca aynı Windows kullanıcısı çözer). Eski düz metin ayarlar ilk açılışta otomatik şifreli biçime taşınır. Yedek dosyası artık anahtar içermez. |
| 3 | Program açma `shell=True` kullanıyordu (komut enjeksiyonu sınıfı). | `os.startfile` ile açılır, kabuk yok. Uyku komutu da kabuksuz. |
| 4 | "Son indirilen dosyayı aç" ve "1. aç" komutları .exe, .bat, .ps1, .lnk, .js, .hta, .msi gibi dosyaları çalıştırabiliyordu. | Kullanıcı tercihi olarak ayar yapıldı: Ayarlar > Windows > "Dosya açarken programları da çalıştır". Varsayılan AÇIK (eski davranış, kısıtsız akış). Kapatınca bu türler açılmaz, yalnızca klasörde gösterilir. Ayar yedekten geri yüklenmez. |
| 5 | Bağımlılıklar sabit değildi (her derlemede "son sürüm"), pyinstaller sürümsüzdü, GitHub Actions etiketle çağrılıyordu. | Tüm paketler sabitlendi (yayımlanalı en az 14 gün olanlar), eylemler commit SHA'sına sabitlendi, işin izni minimuma indirildi, yayına SHA256 sağlama toplamı eklendi. |

## Orta
| # | Sorun | Düzeltme |
|---|-------|----------|
| 6 | Telefondan "komut istemi/PowerShell" açılabiliyordu. | Uzaktan açma listesinden komut satırı ve sistem araçları engellendi. |
| 7 | Tekrar oynatma koruması yalnızca bellekteydi (uygulama yeniden başlayınca sıfırlanıyordu), PC saati denetlenmiyordu. | İşlenen komut kimlikleri kalıcı saklanır, PC saatinden 10 dk'dan fazla sapan komut reddedilir ve nedeni gösterilir. |
| 8 | Uzaktan komutlara hız sınırı ve denetim kaydı yoktu. | Dakikada en fazla 30 komut. Çalışan her komut `remote.log` dosyasına yazılır (gizli veri yok). |
| 9 | Aktarım adresi doğrulanmıyordu (örn. http://kötü-site). | https zorunlu (yalnızca yerel/özel ağ adreslerinde http). |
| 10 | Ayar dosyası atomik yazılmıyordu. Çökme, elektrik kesilmesi ya da iki iş parçacığının aynı anda yazması dosyayı bozup ayarları (Groq anahtarı dahil) sessizce sıfırlayabilirdi. | Atomik yazma (geçici dosya + değiştirme), her yazımdan önce `.bak` yedeği, bozulursa otomatik kurtarma. |
| 11 | SSL doğrulamasını kapatmak sessizdi (anahtarlar ağdan çalınabilir). | Kırmızı uyarı metni ve kapatırken onay penceresi. |
| 12 | Birden fazla MEM-PC kopyası (otomatik başlama + elle açma) aynı komutu iki kez çalıştırabilir, kısayollar çakışır. | Tek kopya kilidi. İkinci açılış uyarı verip kapanır. |
| 13 | Ajan, odaktaki şifre kutusuna kimliksiz yazmayı denetlemiyordu. Tarama verisini silme gibi tuşlar onaysızdı. | Odaktaki kutu şifre alanıysa yazma reddedilir. Ctrl+Shift+Delete, Shift+Delete, Alt+F4 onay ister. |

## Düşük
| # | Sorun | Düzeltme |
|---|-------|----------|
| 14 | Harcama notu `=` `+` `-` `@` ile başlarsa Excel'de formül olarak çalışabilirdi (CSV enjeksiyonu). | Not başına `'` eklenir, satır sonları temizlenir. |
| 15 | Kötü niyetli .docx (zip bombası) bellek tüketebilirdi. | 30 MB üstü belge okunmaz. |
| 16 | `crash.log` sınırsız büyüyordu. | 512 KB'ı aşınca döndürülür. |
| 17 | Sohbet geçmişi diske düz metin yazılıyordu, kapatma seçeneği yoktu. | Ayarlar'a "Sohbet geçmişini bu bilgisayara kaydet" anahtarı eklendi. |
| 18 | Kullanılmayan kod ve küçük temizlikler. | Temizlendi. pyflakes temiz, bandit'te yüksek/orta bulgu kalmadı (yalnızca düşük: bilinçli try/except). |

## Düzeltilemeyen ya da kullanıcı kararı gerektiren sınırlar
- **"Hep dinle" modu:** ortamdaki konuşmalar, uyandırma kelimesine bakılmadan tanıma için Groq'a gider. Yerel uyandırma kelimesi tespiti büyük bir iş. Uyarı eklendi; gizlilik için varsayılan "kısayol" modu önerilir.
- **Offhand (ekran ajanı):** ekrandaki öğe adları (görsel modda ekran görüntüsü) Groq'a gider. Web sayfalarındaki gizli talimatlar (prompt injection) tamamen önlenemez; kod denetimleri riski azaltır.
- **Telefon kodu = anahtar:** kodu bilen, izinli komutları çalıştırabilir. Parola gibi sakla; şüphede PC'den "Yeni kod üret".
- **ntfy.sh üçüncü taraf:** içerik şifreli, ama "ne zaman komut gönderildi" üst verisi görünür. Kendi ntfy sunucunu kurup Ayarlar'dan adresini verebilirsin.
- **İmzasız exe:** Windows SmartScreen uyarısı verir. Çözüm ücretli kod imzalama sertifikası. İndirdiğin dosyanın `MEM-PC.exe.sha256` ile eşleştiğini kontrol edebilirsin.
- **Pillow 13.0.0:** bilinen bir açık var (ImageMath), düzeltmesi yok. Uygulama ImageMath kullanmıyor, etkilenmiyor.
- **Eylemlerin ana sürümü:** SHA'ya sabitlenen sürümler eski ana sürümler (checkout v4, setup-python v5, gh-release v2). Yenileri (v7, v7, v3) çıkmış; geçiş ayrıca denenmeli.
- **pypdf:** son sürüm (7.4.2) 3 gün önce çıktığı için bilerek atlandı, 7.3.0 sabitlendi.
- **`keyboard` kütüphanesi:** genel klavye kancası kurar; bazı antivirüsler uyarı verebilir.
- **Gerçek Windows'ta denenmedi:** DPAPI çağrıları, tek kopya kilidi, UI Automation, fare ve klavye. Mantık testlerle doğrulandı. İlk çalıştırma kontrol listesi aşağıda.

## İlk çalıştırmada kontrol listesi
1. Uygulama açılıyor mu? (`%APPDATA%\MEM-PC\settings.json` içinde `groq_key` değeri `dpapi:` ile başlamalı.)
2. Uygulamayı ikinci kez açınca "zaten çalışıyor" uyarısı çıkıyor mu?
3. Ayarlar > Yedekle ile kaydedilen dosyada `groq_key` olmamalı.
4. Telefondan "Bağlantıyı dene" çalışıyor mu? `%APPDATA%\MEM-PC\remote.log` dosyasında komut satırı görünmeli.
5. Bir hata olursa `%APPDATA%\MEM-PC\crash.log` dosyasını gönder.
