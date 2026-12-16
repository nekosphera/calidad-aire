"""Exploración temporal (se borrará): metadatos de estaciones."""
import io, zipfile, json
import pandas as pd
import requests
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 60)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}

def probar(url, **kw):
    try:
        r = requests.get(url, timeout=300, headers=UA, **kw)
        print("GET", url[:140], r.status_code, len(r.content), r.headers.get("content-type"))
        return r
    except Exception as e:
        print("ERROR", url[:140], e)

r = probar("https://discomap.eea.europa.eu/App/AQViewer/download?fqn=Airquality_Dissem.b2g.measurements&f=csv")
if r is not None and r.status_code == 503: print(r.text[:1500])
F = "https://wmts.mapama.gob.es/sig-api/ogc/features/v1"
r = probar(F + "/collections", params={"f": "json"})
if r is not None and r.ok:
    for c in r.json().get("collections", []):
        if any(k in (c.get("id", "") + c.get("title", "")).lower() for k in ("estac", "aire", "calidad", "ca_")):
            print("COL", c.get("id"), "|", c.get("title"))
r = probar("https://www.mapama.gob.es/app/descargas/descargafichero.aspx?f=red-estaciones-ca.zip")
if r is not None and r.ok and r.content[:2] == b"PK":
    z = zipfile.ZipFile(io.BytesIO(r.content)); print(z.namelist())
    for n in z.namelist():
        if n.lower().endswith((".csv", ".txt")):
            print(z.read(n)[:2000].decode("latin-1"))
        if n.lower().endswith(".dbf"):
            open("/tmp/e.dbf", "wb").write(z.read(n))
            try:
                from dbfread import DBF
                d = pd.DataFrame(iter(DBF("/tmp/e.dbf", encoding="latin-1")))
                print(d.columns.tolist()); print(d.head(3).T)
                print(d[d.apply(lambda f: str(f.values).lower().find("málaga") >= 0 or str(f.values).lower().find("malaga") >= 0, axis=1)].head(10))
            except Exception as e:
                print("dbf", e)
