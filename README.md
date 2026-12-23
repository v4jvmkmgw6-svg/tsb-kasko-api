# TSB Kasko Değer API'si

Türkiye Sigorta Birliği (TSB) Kasko Değer Listesi'ni Excel indirmeden,
yapay zekâ kullanmadan sorgulayan tek dosyalık REST API.
Python 3 standart kütüphanesiyle çalışır, ek paket kurulumu gerekmez.

TSB, toplu Excel paylaşımını 1 Ocak 2027 itibarıyla durduruyor;
sorgulama tekli sorgulama ekranından yapılabilecek. Bu API, o ekranın
arkasındaki girişsiz JSON uçlarını temiz bir arayüzle sunar. Değer her
sorguda TSB'den anlık çekilir; liste güncellenince API de güncel değeri döner.

## Çalıştırma

```bash
python3 api.py            # http://127.0.0.1:8000
PORT=9000 python3 api.py  # farklı port
HOST=0.0.0.0 python3 api.py   # ağa açmak için (kurum içi sunucu vb.)
```

## Uçlar

| Uç | Açıklama |
|---|---|
| `GET /health` | Sağlık kontrolü |
| `GET /api/years` | Kapsanan model yılları |
| `GET /api/brands?year=2021` | O yılın markaları (`brandId`, `name`) |
| `GET /api/models?year=2021&brandId=...` | Markanın tipleri (`modelId`, `name`) |
| `GET /api/value?year=2021&modelId=...` | Kasko bedeli ve araç kodu |
| `GET /api/lookup?year=2021&q=corolla 1.5 dream` | Serbest metinle arama + bedel |
| `GET /api/lookup?year=2021&q=corolla&brand=toyota&limit=10` | Markayla sınırlı arama |

Örnek:

```bash
curl "http://127.0.0.1:8000/api/lookup?year=2021&q=corolla%201.5%20dream"
```

```json
{
  "year": 2021,
  "results": [
    {
      "brand": "TOYOTA",
      "model": "COROLLA 1.5 DREAM ...",
      "modelYear": 2021,
      "modelId": 12345,
      "vehicleCode": "144-1330",
      "amount": 1298083.0,
      "currency": "TRY"
    }
  ]
}
```

## Notlar

- Marka/model listeleri 6 saat önbellekte tutulur; bedel her zaman canlı çekilir.
- `vehicleCode`, poliçede kullanılan marka kodu–model kodu ikilisidir.
  Marka listesindeki kod alanı TSB tarafında her zaman 0 geldiği için
  gerçek kod yalnızca bedel cevabından alınır.
- TSB resmî bir API sözleşmesi yayımlamıyor; uçlar sitenin ön yüzünün
  kullandığı adreslerdir (`/InsuranceData/...`). TSB adres değiştirirse
  `api.py` içindeki `TSB_PATHS` sözlüğü güncellenir.
- Kurum içi kullanımda API'yi kendi sunucunuzda çalıştırıp uygulamalarınızın
  bu API'yi çağırması önerilir; böylece TSB'ye giden istek tek noktadan yönetilir.
- Bu proje TSB ile bağlantılı değildir; resmî kaynak her zaman tsb.org.tr'dir.

## Kaynak

Aynı uçları kullanan açık kaynak proje (Python, MIT):
https://github.com/the-up/tsb-kasko-mcp
Bu API, o projedeki MCP/yapay zekâ katmanı olmadan, yalnızca sorgulama
çekirdeğini kurum içi kullanıma uygun sade bir servise çevirir.
