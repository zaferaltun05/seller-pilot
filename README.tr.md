<p align="center"><img src="sellerpilot/web/logo.svg" alt="SellerPilot logosu" width="110" height="110" /></p>

# SellerPilot

Küçük çevrimiçi mağazalar için, kendi bilgisayarınızda çalışan kâr defteri. Siparişlerinizi CSV veya Excel dosyası olarak
getirin ya da elle yazın, maliyetlerinizi girin; komisyon, kargo, reklam, iade ve vergiden sonra gerçekten ne kaldığını görün.

[English](README.md) · [Kullanım kılavuzu (İngilizce)](docs/USER_GUIDE.md) · [Mimari](docs/ARCHITECTURE.md) · [Sınırlar](docs/KNOWN_LIMITATIONS.md)

![Aylık gelir ve net kâr ile genel bakış](docs/screenshots/overview-dark-tr.png)

**SellerPilot; Etsy, Shopify veya başka bir mağazaya bağlanmaz.** Giriş ve API yoktur. Resmî komisyon, vergi veya kur bilgisi de
içermez: her oran, tarihi ve kaynak notuyla sizin kaydınızdır.

## Neler yapar

- CSV ve Excel **içe aktarma**: Etsy sipariş kalemleri, Shopify siparişleri veya sütunlarını eşleştirdiğiniz herhangi bir tablo.
  Kaydetmeden önce sonucu görürsünüz. Zaten kayıtlı siparişler atlanır, bir aktarım tümüyle geri alınabilir.
- Çok satırlı **elle sipariş**; indirim, iade, stoğa dönen parça ve iptal.
- **Her sipariş için hesabıyla birlikte net kâr.** Maliyet, komisyon ve kurlar bir tarihten itibaren geçerlidir; yeni fiyat eski
  siparişleri değiştirmez.
- **Çoklu mağaza ve para birimi.** Farklı para birimleri, girdiğiniz bir kur olmadan toplanmaz. Kuru, maliyeti veya komisyonu
  olmayan siparişler sessizce yanlış hesaplanmaz, açıkça gösterilir.
- Başabaş fiyatı, istenen marj için fiyat, indirim, ücretsiz kargo ve desi için **hesaplayıcı**.
- Satış, iade ve iptali izleyen **stok**; azalınca uyarı.
- Dönem, ürün ve mağazaya göre **grafik ve raporlar**: PDF, sayıları gerçek sayı olan Excel ve CSV.
- Günde bir **otomatik yedek**, tek tıkla geri yükleme.
- Türkçe ve İngilizce, açık ve koyu tema.

![Mağaza ve oranlar](docs/screenshots/rates-light-tr.png)

Görüntülerde programla gelen uydurma örnek veri var.

## Başlatma

**İndirme:** Taşınabilir ZIP ve `SHA256SUMS.txt` dosyası [sürümler sayfasında](https://github.com/zaferaltun05/seller-pilot/releases/latest).

Yalnızca [Python 3.11 veya daha yenisi](https://www.python.org/downloads/) gerekir.

- **Windows:** ZIP dosyasını açın ve `start-sellerpilot.cmd` dosyasını çalıştırın.
- **Linux ve macOS:** `sh start-sellerpilot.sh`
- **Kaynak koddan:** `python -m sellerpilot`

Sayfa tarayıcınızda `http://127.0.0.1:47880/` adresinde açılır. Defter, programın yanındaki `data/sellerpilot.db` dosyasıdır.
Ortam değişkenleri ve geliştirme komutları [İngilizce README](README.md) içindedir.

## Nasıl geliştirildi?

SellerPilot, insan yönlendirmesiyle yapay zekâ kodlama ajanları (Claude Code ve Antigravity) kullanılarak geliştirildi. İnceleme notları: [docs/REVIEW.md](docs/REVIEW.md).

## Lisans

[MIT](LICENSE). SellerPilot'un Etsy veya Shopify ile bağlantısı yoktur; adlar sahiplerine aittir.
