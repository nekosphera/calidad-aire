"""Exploración temporal (se borrará): metadatos de estaciones."""
import re
import requests
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}

def probar(url, n=1500, **kw):
    try:
        r = requests.get(url, timeout=300, headers=UA, **kw)
        print("\n### GET", r.url[:200], r.status_code, len(r.content), r.headers.get("content-type"))
        if "html" not in str(r.headers.get("content-type")):
            print(r.text[:n])
        return r
    except Exception as e:
        print("\n### ERROR", url[:200], str(e)[:300])

W = "https://wms.mapama.gob.es/sig/EvaluacionAmbiental/CalidadAire/RedEstacionesCa"
probar(W, 4000, params={"service": "WFS", "request": "GetCapabilities"})
r = probar(W, 300, params={"service": "WMS", "request": "GetCapabilities"})
if r is not None and r.ok:
    print(re.findall(r"<Name>([^<]+)</Name>", r.text)[:30])
    print(re.findall(r"<Title>([^<]+)</Title>", r.text)[:30])
r = probar("https://www.mapama.gob.es/ide/inspire/atom/downloadservice.xml", 200)
r = probar("https://wmts.mapama.gob.es/sig-api/ogc/features/v1/collections", 100, params={"f": "json"})
if r is not None and r.ok:
    for c in r.json().get("collections", []):
        t = (c.get("id", "") + " " + c.get("title", "")).lower()
        if any(k in t for k in ("estacion", "aire", "atmosf", "evaluacionambiental", "calidad_aire", "calidadaire")):
            print("COL", c.get("id"), "|", c.get("title"))
probar("https://discomap.eea.europa.eu/App/AQViewer/download?fqn=Airquality_Dissem.b2g.measurements&f=csv", 300)
