import io, zipfile, requests, pandas as pd
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/"
body = {"countries": ["ES"], "cities": ["Madrid"], "pollutants": ["NO2"], "dataset": 1, "aggregationType": "hour",
        "dateTimeStart": "2026-12-16T00:00:00Z", "dateTimeEnd": "2026-12-17T12:00:00Z"}
r = requests.post(API + "ParquetFile", json=body, timeout=600); z = zipfile.ZipFile(io.BytesIO(r.content))
df = pd.concat([pd.read_parquet(io.BytesIO(z.read(n))) for n in z.namelist()])
e = df[df.Samplingpoint.str.contains("SP_28079004_8_")].sort_values("Start")
print("EEA 28079004 NO2"); print(e[["Start", "End", "Value"]].tail(40).to_string())
for url in ["https://datos.madrid.es/egob/catalogo/212531-10515086-calidad-aire-tiempo-real.csv",
            "https://datos.madrid.es/egob/catalogo/212531-7916318-calidad-aire-tiempo-real.txt"]:
    try:
        t = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
        print("\n", url, t.status_code, len(t.content))
        m = pd.read_csv(io.BytesIO(t.content), sep=";", dtype=str)
        m = m[(m.ESTACION.astype(int) == 4) & (m.MAGNITUD.astype(int) == 8)]
        print(m.T.to_string()); break
    except Exception as ex:
        print("fallo", url, ex)
