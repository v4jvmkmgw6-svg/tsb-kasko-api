#!/usr/bin/env python3
"""
TSB Kasko Deger Listesi API'si (yapay zekasiz, tek dosya, bagimliliksiz)

TSB'nin sorgulama ekraninin kullandigi, giris gerektirmeyen uclari
temiz bir REST API olarak sunar. Excel indirme yok; deger her sorguda
TSB'den anlik cekilir.

Calistirma:
    python3 api.py            # http://127.0.0.1:8000
    PORT=9000 python3 api.py  # farkli port

Uclar:
    GET /health
    GET /api/years
    GET /api/brands?year=2021
    GET /api/models?year=2021&brandId=123
    GET /api/value?year=2021&modelId=456
    GET /api/lookup?year=2021&q=corolla%201.5%20dream
    GET /api/lookup?year=2021&q=corolla&brand=toyota&limit=10

Not: TSB resmi bir API sozlesmesi yayimlamiyor; uclar sitenin on
yuzunun kullandigi adreslerdir. TSB adres degistirirse TSB_PATHS
sozlugunden guncellenir.
"""

import json
import os
import re
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TSB_BASE = os.environ.get("TSB_BASE_URL", "https://www.tsb.org.tr")
TSB_PATHS = {
    "years": "/InsuranceData/GetVehicleYearList",
    "brands": "/InsuranceData/GetVehicleBrandList",    # ?VehicleYear=
    "models": "/InsuranceData/GetVehicleModelList",    # ?vehicleYear=&VehicleBrandId=
    "value": "/InsuranceData/GetInsuranceDatas",       # ?VehicleYear=&VehicleModelId=
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; tsb-kasko-api/1.0)",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "tr-TR,tr;q=0.9",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": TSB_BASE + "/tr/kasko-deger-listesi",
}
CACHE_TTL = 6 * 60 * 60  # marka/model listeleri 6 saat onbellekte
_cache = {}


def tsb_get(path, params=None):
    url = TSB_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if isinstance(payload, dict) and "Result" in payload:
        if payload.get("HasError"):
            raise RuntimeError(payload.get("Message") or "TSB hata dondu")
        return payload["Result"]
    return payload


def cached(key, loader):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    value = loader()
    _cache[key] = (now, value)
    return value


def fold(text):
    table = str.maketrans({
        "İ": "i", "I": "i", "ı": "i", "Ç": "c", "ç": "c", "Ğ": "g",
        "ğ": "g", "Ö": "o", "ö": "o", "Ş": "s", "ş": "s", "Ü": "u", "ü": "u",
    })
    return str(text).translate(table).lower().strip()


def parse_amount(raw):
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw)
    text = re.sub(r"[^\d.,-]", "", str(raw))
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif "." in text:
        groups = text.split(".")
        if len(groups) > 2 or len(groups[-1]) == 3:
            text = text.replace(".", "")
    try:
        return float(text)
    except ValueError:
        return 0.0


def get_years():
    result = cached("years", lambda: tsb_get(TSB_PATHS["years"])) or []
    years = sorted({int(y) for y in result if str(y).isdigit()}, reverse=True)
    return years


def get_brands(year):
    def load():
        result = tsb_get(TSB_PATHS["brands"], {"VehicleYear": year}) or []
        brands = [
            {"brandId": int(i["VehicleBrandId"]), "name": str(i["Name"]).strip()}
            for i in result
            if isinstance(i, dict) and i.get("VehicleBrandId") is not None
        ]
        return sorted(brands, key=lambda b: fold(b["name"]))
    return cached(f"brands:{year}", load)


def get_models(year, brand_id):
    def load():
        result = tsb_get(
            TSB_PATHS["models"],
            {"vehicleYear": year, "VehicleBrandId": brand_id},
        ) or []
        models = [
            {"modelId": int(i["VehicleModelId"]), "name": str(i["Name"]).strip()}
            for i in result
            if isinstance(i, dict) and i.get("VehicleModelId") is not None
        ]
        return sorted(models, key=lambda m: fold(m["name"]))
    return cached(f"models:{year}:{brand_id}", load)


def get_value(year, model_id):
    result = tsb_get(
        TSB_PATHS["value"],
        {"VehicleYear": year, "VehicleModelId": model_id},
    )
    if not isinstance(result, dict):
        return None
    brand_code = result.get("VehicleBrandCode")
    model_code = result.get("VehicleModelCode")
    vehicle_code = None
    if brand_code not in (None, 0) and model_code not in (None, 0):
        vehicle_code = f"{int(brand_code)}-{int(model_code)}"
    return {
        "modelYear": year,
        "modelId": model_id,
        "vehicleCode": vehicle_code,
        "amount": parse_amount(result.get("Amount")),
        "currency": "TRY",
    }


def lookup(year, query, brand_name=None, limit=10):
    terms = fold(query).split()
    brands = get_brands(year)
    if brand_name:
        needle = fold(brand_name)
        brands = [b for b in brands if needle in fold(b["name"])]
    matches = []
    for brand in brands:
        brand_terms_match = all(t in fold(brand["name"]) for t in terms)
        for model in get_models(year, brand["brandId"]):
            haystack = fold(brand["name"] + " " + model["name"])
            if all(t in haystack for t in terms):
                value = get_value(year, model["modelId"])
                if value:
                    matches.append({
                        "brand": brand["name"],
                        "model": model["name"],
                        **value,
                    })
                    if len(matches) >= limit:
                        return matches
        # marka adi sorgunun tamamina uyuyorsa diger markalara bakma
        if brand_name and brand_terms_match and matches:
            break
    return matches


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        q = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
        # Vercel yonlendirmesinde asil uc "route" parametresiyle gelir
        if "route" in q:
            route = q.pop("route").strip("/")
            path = "/health" if route == "health" else "/api/" + route
        try:
            if path == "/health":
                return self.send_json({"status": "ok"})
            if path == "/api/years":
                return self.send_json({"years": get_years()})
            if path == "/api/brands":
                year = int(q["year"])
                return self.send_json({"year": year, "brands": get_brands(year)})
            if path == "/api/models":
                year, brand_id = int(q["year"]), int(q["brandId"])
                return self.send_json({
                    "year": year, "brandId": brand_id,
                    "models": get_models(year, brand_id),
                })
            if path == "/api/value":
                year, model_id = int(q["year"]), int(q["modelId"])
                value = get_value(year, model_id)
                if value is None:
                    return self.send_json({"error": "deger bulunamadi"}, 404)
                return self.send_json(value)
            if path == "/api/lookup":
                year = int(q["year"])
                results = lookup(
                    year, q.get("q", ""),
                    brand_name=q.get("brand"),
                    limit=int(q.get("limit", 10)),
                )
                return self.send_json({"year": year, "results": results})
            return self.send_json({"error": "bilinmeyen uc", "path": path}, 404)
        except KeyError as e:
            return self.send_json({"error": f"eksik parametre: {e.args[0]}"}, 400)
        except ValueError:
            return self.send_json({"error": "parametre sayi olmali"}, 400)
        except Exception as e:  # TSB erisilemezse vb.
            return self.send_json({"error": str(e)}, 502)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"TSB Kasko API: http://{host}:{port}  (orn. /api/lookup?year=2021&q=corolla)")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
