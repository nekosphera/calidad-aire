"""Exploración temporal de la API de la EEA (se borrará)."""
import io, zipfile, time
import pandas as pd
import requests

API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/"
META = "https://discomap.eea.europa.eu/App/AQViewer/download?fqn=Airquality_Dissem.b2g.measurements&f=csv"
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)

def probar(url, **kw):
    try:
        r = requests.get(url, timeout=300, **kw)
        print("GET", url[:120], r.status_code, len(r.content), r.headers.get("content-type"))
        return r
    except Exception as e:
        print("ERROR", url[:120], e)

ARC = "https://air.discomap.eea.europa.eu/arcgis/rest/services/AirQuality/AirQualityDownloadServiceEUMonitoringStations/MapServer"
r = probar(ARC + "?f=pjson")
if r is not None and r.ok: print(r.text[:3000])
r = probar(ARC + "/0?f=pjson")
if r is not None and r.ok: print(r.text[:4000])
r = probar(ARC + "/0/query", params={"where": "1=1", "outFields": "*", "f": "json", "resultRecordCount": 3})
if r is not None and r.ok: print(r.text[:3000])
for u in (META, "https://discomap.eea.europa.eu/map/fme/metadata/PanEuropean_metadata.csv"):
    r = probar(u)
    if r is not None and r.ok and r.content[:20].find(b"<") < 0:
        raw = r.content
        if raw[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(raw)); raw = z.read(z.namelist()[0])
        txt = raw[:3000].decode("utf-8", "replace"); print(txt)
        sep = "\t" if txt.count("\t") > txt.count(",") else ","
        m = pd.read_csv(io.BytesIO(raw), sep=sep, low_memory=False)
        print(m.columns.tolist())
        es = m[m.apply(lambda f: "ES" == str(f.iloc[0])[:2] or "Spain" in str(f.iloc[0]), axis=1)]
        print("filas España", len(es))
        an = es[es.apply(lambda f: "andaluc" in " ".join(map(str, f.values)).lower(), axis=1)]
        print("filas con andaluc", len(an)); print(an.head(3).T)
        for c in m.columns:
            if any(k in c.lower() for k in ("network", "type", "area")):
                print("==", c); print(es[c].value_counts().head(40))

for ds in (1, 4, 5):
    body = {"countries": ["ES"], "cities": [], "pollutants": ["NO2", "O3", "PM10", "PM2.5", "SO2"],
            "dataset": ds, "dateTimeStart": "2026-12-14T00:00:00Z", "dateTimeEnd": "2026-12-15T00:00:00Z",
            "aggregationType": "hour", "source": "API"}
    t = time.time()
    r = requests.post(API + "ParquetFile", json=body, timeout=900)
    print("DATASET", ds, r.status_code, len(r.content), "bytes", round(time.time() - t), "s", r.headers.get("content-type"))
    if r.status_code not in (200, 206):
        print(r.text[:500]); continue
    z = zipfile.ZipFile(io.BytesIO(r.content))
    nombres = z.namelist(); print(len(nombres), "ficheros", nombres[:5])
    df = pd.concat([pd.read_parquet(io.BytesIO(z.read(n))) for n in nombres[:400]], ignore_index=True)
    print(df.dtypes); print(df.head(5))
    print(df.Pollutant.value_counts().head(10))
    print("Start min/max", df.Start.min(), df.Start.max())
    for c in ("Validity", "Verification", "Unit", "AggType"):
        if c in df: print(df[c].value_counts().head(10))

r = requests.get(API + "Property", timeout=60); print("Property", r.status_code, r.text[:1500])
