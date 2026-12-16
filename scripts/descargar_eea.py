"""Descarga de la API de la Agencia Europea de Medio Ambiente (EEA) las
concentraciones horarias de las estaciones de calidad del aire de Andalucía.

- Mediciones (dataset E2a, datos "up-to-date" NO verificados que envía España
  cada hora):  data/mediciones/<año>/<mes>/<día>.csv
- Modelo CAMS de Copernicus reescalado a cada estación (dataset 4):
             data/cams/<año>/<mes>/<día>.csv
- Estaciones: data/estaciones.csv

Columnas de los CSV diarios:
  fecha_hora, estacion, no2, o3, pm10, pm25, so2   (µg/m³, valores horarios)
  fecha_hora = hora de inicio del periodo, en UTC

Es incremental: cada ejecución vuelve a pedir los últimos DIAS_REPASO días
(llegan datos con retraso) y añade los nuevos. La primera vez descarga desde
INICIO, mes a mes.
"""
import glob
import io
import os
import sys
import time
import zipfile

import subprocess

import pandas as pd
import requests

API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/"
META = "https://discomap.eea.europa.eu/App/AQViewer/download?fqn=Airquality_Dissem.b2g.measurements&f=csv"
INICIO = pd.Timestamp("2026-01-01")   # antes de 2026 la EEA solo tiene las estaciones de Sevilla capital
DIAS_REPASO = 4
DIAS_CAMS = 30          # historial del modelo CAMS que se guarda (es un complemento)
# Código INE de provincia = 2 primeras cifras del código nacional de estación
PROVINCIAS = {"04": "Almería", "11": "Cádiz", "14": "Córdoba", "18": "Granada",
              "21": "Huelva", "23": "Jaén", "29": "Málaga", "41": "Sevilla"}
# Código EEA del contaminante -> columna
CONTAMINANTES = {8: "no2", 7: "o3", 5: "pm10", 6001: "pm25", 1: "so2"}
COLUMNAS = ["fecha_hora", "estacion"] + list(CONTAMINANTES.values())
UA = {"User-Agent": "calidad-aire-practicas/1.0 (+https://github.com/nekosphera/calidad-aire)"}


def pedir(dataset, desde, hasta, intentos=4):
    """Devuelve un DataFrame con las filas horarias de España entre desde y hasta."""
    body = {"countries": ["ES"], "cities": [], "pollutants": ["NO2", "O3", "PM10", "PM2.5", "SO2"],
            "dataset": dataset, "aggregationType": "hour", "source": "API",
            "dateTimeStart": desde.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "dateTimeEnd": hasta.strftime("%Y-%m-%dT%H:%M:%SZ")}
    for i in range(intentos):
        try:
            r = requests.post(API + "ParquetFile", json=body, headers=UA, timeout=1800)
            if r.status_code in (200, 206) and r.content[:2] == b"PK":
                if r.status_code == 206:
                    print("  Aviso: respuesta parcial (límite de 600 MB)")
                z = zipfile.ZipFile(io.BytesIO(r.content))
                partes = [pd.read_parquet(io.BytesIO(z.read(n))) for n in z.namelist() if n.endswith(".parquet")]
                return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
            print(f"  HTTP {r.status_code}: {r.text[:200]}")
        except Exception as e:  # red, timeout...
            print("  Error:", str(e)[:200])
        time.sleep(30 * (i + 1))
    raise RuntimeError(f"No se pudo descargar el dataset {dataset} ({desde} - {hasta})")


def a_ancho(df):
    """Filtra Andalucía y pasa a una fila por estación y hora, una columna por contaminante."""
    if df.empty:
        return pd.DataFrame(columns=COLUMNAS)
    df = df.copy()
    df["estacion"] = df["Samplingpoint"].str.extract(r"SP_(\d{8})_")[0]
    df = df[df["estacion"].str[:2].isin(PROVINCIAS.keys()) & df["Pollutant"].isin(CONTAMINANTES.keys())]
    if "Validity" in df:
        df = df[df["Validity"] >= 1]                      # -1 y 0 = dato no válido
    df["valor"] = pd.to_numeric(df["Value"], errors="coerce")
    df = df[df["valor"] >= 0]                             # -999 = sin dato
    df["contaminante"] = df["Pollutant"].map(CONTAMINANTES)
    df["fecha_hora"] = pd.to_datetime(df["Start"])
    ancho = (df.pivot_table(index=["fecha_hora", "estacion"], columns="contaminante",
                            values="valor", aggfunc="mean")   # varios equipos -> media
               .reindex(columns=list(CONTAMINANTES.values())).reset_index())
    ancho.columns.name = None
    return ancho[COLUMNAS]


def guardar(ancho, carpeta):
    """Guarda (o actualiza) un CSV por día. Devuelve los días escritos."""
    dias = 0
    for dia, grupo in ancho.groupby(ancho["fecha_hora"].dt.date):
        ruta = f"data/{carpeta}/{dia:%Y}/{dia:%m}/{dia:%d}.csv"
        if os.path.exists(ruta):
            viejo = pd.read_csv(ruta, dtype={"estacion": str}, parse_dates=["fecha_hora"])
            grupo = pd.concat([viejo, grupo]).drop_duplicates(["fecha_hora", "estacion"], keep="last")
        grupo = grupo.sort_values(["fecha_hora", "estacion"])
        nuevo = grupo.to_csv(index=False, float_format="%.1f", date_format="%Y-%m-%d %H:%M:%S")
        if not os.path.exists(ruta) or open(ruta).read() != nuevo:
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            open(ruta, "w").write(nuevo)
            dias += 1
    return dias


def ultimo_dia(carpeta):
    fs = sorted(glob.glob(f"data/{carpeta}/*/*/*.csv"))
    if not fs:
        return None
    a, m, d = fs[-1].replace(".csv", "").split(os.sep)[-3:]
    return pd.Timestamp(f"{a}-{m}-{d}")


def tramos(desde, hasta, dias=None):
    """Tramos de un mes (o de `dias` días) como máximo, para no pedir demasiado de golpe."""
    while desde < hasta:
        fin = min(desde + (pd.Timedelta(days=dias) if dias else pd.offsets.MonthBegin(1)), hasta)
        yield desde, fin
        desde = fin


def subir(mensaje):
    """En GitHub Actions guarda en el repo lo descargado hasta ahora (la primera carga es larga)."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    subprocess.run(["git", "add", "data"], check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode != 0:
        subprocess.run(["git", "commit", "-qm", mensaje], check=True)
        subprocess.run(["git", "pull", "--rebase", "-q"])
        subprocess.run(["git", "push", "-q"], check=True)


def actualizar(dataset, carpeta, inicio=INICIO, dias=None):
    ahora = pd.Timestamp.utcnow().tz_localize(None).floor("h") + pd.Timedelta(hours=1)
    ult = ultimo_dia(carpeta)
    desde = inicio if ult is None else max(inicio, ult - pd.Timedelta(days=DIAS_REPASO))
    total = 0
    for a, b in tramos(desde, ahora, dias):
        print(f"{carpeta}: {a:%Y-%m-%d} → {b:%Y-%m-%d}", flush=True)
        ancho = a_ancho(pedir(dataset, a, b))
        n = guardar(ancho, carpeta)
        print(f"  {len(ancho)} filas, {ancho['estacion'].nunique()} estaciones, {n} días actualizados", flush=True)
        total += n
        if b - a >= pd.Timedelta(days=7):
            subir(f"Calidad del aire ({carpeta}) {a:%Y-%m}")
    return total


def estaciones():
    """data/estaciones.csv: código, nombre, tipo, área, municipio, provincia y coordenadas.

    Las coordenadas salen de los datos CAMS. El nombre, tipo y área salen del catálogo
    de metadatos de la EEA; si no responde, se conservan los que ya hubiera."""
    ruta = "data/estaciones.csv"
    previo = (pd.read_csv(ruta, dtype={"estacion": str, "municipio_ine": str})
              if os.path.exists(ruta) else pd.DataFrame(columns=["estacion"]))
    codigos = set(previo["estacion"])
    coords = {}
    for f in sorted(glob.glob("data/mediciones/*/*/*.csv"))[-60:]:
        codigos |= set(pd.read_csv(f, usecols=["estacion"], dtype=str)["estacion"])
    # coordenadas: del dataset CAMS (trae latitud y longitud de cada punto de muestreo)
    try:
        hoy = pd.Timestamp.utcnow().tz_localize(None).floor("D")
        c = pedir(4, hoy - pd.Timedelta(days=1), hoy, intentos=2)
        c["estacion"] = c["Samplingpoint"].str.extract(r"SP_(\d{8})_")[0]
        coords = c.dropna(subset=["estacion"]).groupby("estacion")[["Latitude", "Longitude"]].first()
        coords = coords.to_dict("index")
    except Exception as e:
        print("Aviso: sin coordenadas CAMS:", e)

    meta = {}
    try:
        r = requests.get(META, headers=UA, timeout=600)
        if r.ok and not r.content.lstrip().startswith(b"<"):
            raw = r.content
            if raw[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(raw))
                raw = z.read(z.namelist()[0])
            m = pd.read_csv(io.BytesIO(raw), low_memory=False, dtype=str)
            col = lambda *k: next((c for c in m.columns if all(x in c.lower() for x in k)), None)
            sp, nom, tipo, area, mun = (col("sampling", "point"), col("station", "name"),
                                        col("station", "type"), col("station", "area"), col("municipality"))
            lat, lon = col("latitude"), col("longitude")
            m["estacion"] = m[sp].str.extract(r"SP_(\d{8})_")[0]
            m = m.dropna(subset=["estacion"]).drop_duplicates("estacion")
            for _, f in m.iterrows():
                meta[f["estacion"]] = {"nombre": f.get(nom), "tipo": f.get(tipo), "area": f.get(area),
                                       "municipio": f.get(mun), "lat": f.get(lat), "lon": f.get(lon)}
            print(f"Metadatos EEA: {len(meta)} estaciones")
        else:
            print(f"Aviso: catálogo de metadatos de la EEA no disponible (HTTP {r.status_code})")
    except Exception as e:
        print("Aviso: catálogo de metadatos de la EEA no disponible:", str(e)[:200])

    TIPOS = {"traffic": "Tráfico", "industrial": "Industrial", "background": "Fondo"}
    AREAS = {"urban": "Urbana", "suburban": "Suburbana"}
    filas = []
    prev = previo.set_index("estacion").to_dict("index") if len(previo) else {}
    for e in sorted(x for x in codigos if isinstance(x, str) and x[:2] in PROVINCIAS):
        p, md = prev.get(e, {}), meta.get(e, {})
        tipo = str(md.get("tipo") or "").strip().lower()
        area = str(md.get("area") or "").strip().lower()
        filas.append({
            "estacion": e,
            "nombre": md.get("nombre") or p.get("nombre"),
            "tipo": TIPOS.get(tipo) or p.get("tipo"),
            "area": AREAS.get(area, "Rural" if area.startswith("rural") else None) or p.get("area"),
            "municipio": md.get("municipio") or p.get("municipio"),
            "municipio_ine": e[:5],
            "provincia": PROVINCIAS[e[:2]],
            "latitud": coords.get(e, {}).get("Latitude") or md.get("lat") or p.get("latitud"),
            "longitud": coords.get(e, {}).get("Longitude") or md.get("lon") or p.get("longitud"),
        })
    df = pd.DataFrame(filas)
    df.to_csv(ruta, index=False, float_format="%.5f")
    print(f"estaciones.csv: {len(df)} estaciones, {df['nombre'].notna().sum()} con nombre")


def falta_info_estaciones():
    """True si no hay fichero de estaciones, falta algún nombre/coordenada o hay estaciones nuevas."""
    if not os.path.exists("data/estaciones.csv"):
        return True
    e = pd.read_csv("data/estaciones.csv", dtype={"estacion": str})
    if e["nombre"].isna().any() or e["latitud"].isna().any():
        return True
    fs = sorted(glob.glob("data/mediciones/*/*/*.csv"))[-1:]
    hoy = set(pd.read_csv(fs[0], usecols=["estacion"], dtype=str)["estacion"]) if fs else set()
    return bool(hoy - set(e["estacion"]))


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/..")
    n1 = actualizar(1, "mediciones")
    try:
        hoy = pd.Timestamp.utcnow().tz_localize(None).floor("D")
        n2 = actualizar(4, "cams", inicio=hoy - pd.Timedelta(days=DIAS_CAMS), dias=3)
    except Exception as e:       # el modelo CAMS es un extra: si falla, seguimos
        print("Aviso: CAMS no disponible:", e)
        n2 = 0
    if "--estaciones" in sys.argv or falta_info_estaciones():
        estaciones()
    print(f"Listo: {n1} días de mediciones y {n2} días CAMS actualizados")
