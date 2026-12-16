import io, zipfile, requests, pandas as pd
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/"
body = {"countries": ["ES"], "cities": ["Madrid"], "pollutants": ["NO2"], "dataset": 1, "aggregationType": "hour",
        "dateTimeStart": "2026-12-15T18:00:00Z", "dateTimeEnd": "2026-12-16T14:00:00Z"}
r = requests.post(API + "ParquetFile", json=body, timeout=600); z = zipfile.ZipFile(io.BytesIO(r.content))
df = pd.concat([pd.read_parquet(io.BytesIO(z.read(n))) for n in z.namelist()])
e = df[df.Samplingpoint.str.contains("SP_28079004_8_")].sort_values("Start")
print(e[["Samplingpoint", "Start", "Value", "ResultTime"]].tail(30).to_string())
