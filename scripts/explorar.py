"""Exploración temporal (se borrará)."""
import requests
API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/"
for u in ("swagger/v1/swagger.json", "swagger/v2/swagger.json", "swagger/swagger.json"):
    r = requests.get(API + u, timeout=60); print("###", u, r.status_code)
    if r.ok:
        for p, d in r.json().get("paths", {}).items(): print(p, list(d))
        break
r = requests.get("https://wmts.mapama.gob.es/sig-api/ogc/features/v1/collections", params={"f": "json"}, timeout=120)
for c in r.json().get("collections", []):
    print("COL", c.get("id"), "|", c.get("title"))
