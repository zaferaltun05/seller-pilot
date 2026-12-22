# SellerPilot

<p align="center">
  <img src="assets/logo.svg" alt="SellerPilot Logosu" width="120" height="120" />
</p>

**SellerPilot**, harici çalışma zamanı bağımlılığı olmadan Python (**SQLite WAL** + kesin **Decimal** para aritmetiği) ile geliştirilmiş %100 çevrimdışı bir e-ticaret satıcı kâr defteridir. Ürün ve stok takibi, komisyon/kargo/reklam/vergi sonrası gerçek net kâr hesabı, indirim simülatörü ve **Etsy / Shopify** uyumlu CSV içe/dışa aktarma sunar.

- **İngilizce belge:** [README.md](README.md)
- **Kullanıcı Kılavuzu:** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Mimari:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Güvenlik Politikası:** [SECURITY.md](SECURITY.md)

## Dürüstlük Bildirimi (Canlı Mağaza API'si Yok)

> SellerPilot tamamen **çevrimdışı ve dosya tabanlı** çalışır. Canlı Etsy veya Shopify API'lerine bağlanmaz, mağaza parolası/OAuth istemez; komisyon kuralları kullanıcı tarafından düzenlenebilir şablonlardır.

## Ekran Görüntüleri

| Kâr Defteri (Açık · EN) | Kâr Defteri (Koyu · TR) |
|---|---|
| ![SellerPilot Açık EN](docs/screenshots/ledger-light-en.png) | ![SellerPilot Koyu TR](docs/screenshots/ledger-dark-tr.png) |

## Hızlı Başlangıç

Python 3.11+ ile ek paket kurmadan doğrudan çalışır:
```bash
python -m sellerpilot.server
```
Tarayıcınızda `http://127.0.0.1:47880` adresini açın.

## Lisans

MIT — bkz. [LICENSE](LICENSE) ve [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
