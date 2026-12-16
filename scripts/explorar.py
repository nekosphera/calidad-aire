import io, zipfile, requests, pandas as pd
API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/"
body = {"countries": ["ES"], "cities": [], "pollutants": ["NO2"], "dataset": 1, "aggregationType": "hour",
        "dateTimeStart": "2026-12-15T00:00:00Z", "dateTimeEnd": "2026-12-15T02:00:00Z"}
r = requests.post(API + "ParquetFile", json=body, timeout=600); z = zipfile.ZipFile(io.BytesIO(r.content))
df = pd.concat([pd.read_parquet(io.BytesIO(z.read(n))) for n in z.namelist()])
sp = df.Samplingpoint.drop_duplicates()
print(len(sp)); print(sp.str.replace(r"\d", "9", regex=True).str[:16].value_counts().head(20))
print(sp.str.extract(r"SP_(\d\d)")[0].value_counts().sort_index().to_string())
print(sp[~sp.str.match(r"ES/SP_\d{8}_")].tolist()[:80])
r = requests.post(API + "City/GetCountryCitySpos", json={"countries": ["ES"]}, timeout=300)
print("CITYSPOS", r.status_code, r.text[:1500])
r = requests.post(API + "City", json=["ES"], timeout=300); print("CITY", r.status_code, r.text[:3000])
