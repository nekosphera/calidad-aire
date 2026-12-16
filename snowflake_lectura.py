# Carga incremental de la calidad del aire de Andalucía (repo nekosphera/calidad-aire) en Snowflake.
# Crea el esquema AIRE (en la misma base de datos que el GIT REPOSITORY) con las tablas:
#   ESTACIONES, MEDICIONES, CAMS y BANDAS_ICA
# La primera vez carga todo; después solo vuelve a leer los últimos días (MERGE).
# Uso: CALL CARGAR_AIRE('<BD>.<ESQUEMA>.<REPO>');   (ver snowflake/instalar.sql)
import datetime as dt
import re

DIAS_REPASO = 5          # días que se vuelven a leer en cada carga (llegan datos con retraso)
CONT = ["NO2", "O3", "PM10", "PM25", "SO2"]


def _nombre_completo(session, repo):
    if repo.count(".") == 0:                     # nombre corto: base de datos y esquema actuales
        repo = f"{session.get_current_database()}.{session.get_current_schema()}.{repo}"
    return repo


def _fila(r):
    return {k.lower().strip('"'): v for k, v in r.as_dict().items()}


def _cargar_horario(session, esquema, stage, origen, carpeta, tabla):
    """Carga data/<carpeta>/AAAA/MM/DD.csv en la tabla <tabla> (una fila por estación y hora)."""
    cols = ", ".join(f"{c} FLOAT" for c in CONT)
    session.sql(f"""CREATE TABLE IF NOT EXISTS {esquema}.{tabla} (
                        FECHA_HORA TIMESTAMP_NTZ NOT NULL,
                        ESTACION   STRING NOT NULL,
                        {cols},
                        CONSTRAINT PK_{tabla} PRIMARY KEY (FECHA_HORA, ESTACION))""").collect()

    # Meses disponibles en el repositorio (data/<carpeta>/AAAA/MM/DD.csv)
    meses = set()
    for r in session.sql(f"LS {origen}/{carpeta}/").collect():
        m = re.search(carpeta + r"/(\d{4}/\d{2})/\d{2}[.]csv$", str(_fila(r)["name"]))
        if m:
            meses.add(m.group(1))
    if not meses:
        return f"{tabla}: no hay ficheros en el repositorio"

    # Primera vez: todos los meses. Después: solo desde unos días antes del último dato cargado
    ultimo = session.sql(f"SELECT MAX(FECHA_HORA) FROM {esquema}.{tabla}").collect()[0][0]
    filtro = ""
    if ultimo is not None:
        corte = (ultimo - dt.timedelta(days=DIAS_REPASO)).replace(hour=0, minute=0, second=0, microsecond=0)
        meses = {x for x in meses if x >= f"{corte:%Y/%m}"}
        filtro = f"WHERE FECHA_HORA >= '{corte:%Y-%m-%d %H:%M:%S}'::TIMESTAMP_NTZ"
    meses = sorted(meses)

    # Copiar del repositorio (solo lectura) a un stage interno, mes a mes
    for mes in meses:
        session.sql(f"COPY FILES INTO {stage}/{carpeta}/{mes}/ FROM {origen}/{carpeta}/{mes}/").collect()
    patron = r".*(" + "|".join(meses) + r")/[0-9]+[.]csv"

    sel = ", ".join(f"TRY_TO_DOUBLE(${i + 3}::STRING) AS {c}" for i, c in enumerate(CONT))
    upd = ", ".join(f"{c} = n.{c}" for c in CONT)
    ins = ", ".join(f"n.{c}" for c in CONT)
    res = session.sql(f"""
        MERGE INTO {esquema}.{tabla} t USING (
            SELECT * FROM (
                SELECT TO_TIMESTAMP_NTZ($1) AS FECHA_HORA, $2::STRING AS ESTACION, {sel}
                FROM {stage}/{carpeta}/ (FILE_FORMAT => '{esquema}.FF_CSV', PATTERN => '{patron}'))
            {filtro}
            QUALIFY ROW_NUMBER() OVER (PARTITION BY FECHA_HORA, ESTACION ORDER BY FECHA_HORA) = 1) n
        ON t.FECHA_HORA = n.FECHA_HORA AND t.ESTACION = n.ESTACION
        WHEN MATCHED THEN UPDATE SET {upd}
        WHEN NOT MATCHED THEN INSERT (FECHA_HORA, ESTACION, {", ".join(CONT)})
                              VALUES (n.FECHA_HORA, n.ESTACION, {ins})""").collect()
    total = session.sql(f"SELECT COUNT(*) FROM {esquema}.{tabla}").collect()[0][0]
    return f"{tabla}: {res[0][0]} filas nuevas, {res[0][1]} actualizadas, {total} en total"


def main(session, repo: str) -> str:
    repo = _nombre_completo(session, repo)
    bd = repo.split(".")[0]
    esquema = f"{bd}.AIRE"
    stage = f"@{esquema}.STG_AIRE"
    origen = f"@{repo}/branches/main/data"

    try:
        session.sql(f"ALTER GIT REPOSITORY {repo} FETCH").collect()      # equivale al "Pull"
    except Exception as e:
        print("Aviso: no se pudo hacer FETCH del repositorio:", e)
    session.sql(f"CREATE SCHEMA IF NOT EXISTS {esquema}").collect()
    session.sql(f"CREATE STAGE IF NOT EXISTS {esquema}.STG_AIRE").collect()
    session.sql(f"""CREATE FILE FORMAT IF NOT EXISTS {esquema}.FF_CSV
                    TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"'
                    ENCODING = 'UTF8'""").collect()

    # Tablas pequeñas: se reemplazan enteras en cada carga
    session.sql(f"""COPY FILES INTO {stage}/ FROM {origen}/
                    PATTERN = '.*(estaciones|bandas_ica)[.]csv'""").collect()
    session.sql(f"""
        CREATE OR REPLACE TABLE {esquema}.ESTACIONES AS
        SELECT $1::STRING AS ESTACION, $2::STRING AS NOMBRE, $3::STRING AS TIPO, $4::STRING AS AREA,
               $5::STRING AS MUNICIPIO, $6::STRING AS MUNICIPIO_INE, $7::STRING AS PROVINCIA,
               TRY_TO_DOUBLE($8::STRING) AS LATITUD, TRY_TO_DOUBLE($9::STRING) AS LONGITUD
        FROM {stage}/estaciones.csv (FILE_FORMAT => '{esquema}.FF_CSV')""").collect()
    session.sql(f"""
        CREATE OR REPLACE TABLE {esquema}.BANDAS_ICA AS
        SELECT $1::STRING AS CONTAMINANTE, $2::INT AS CATEGORIA_ID, $3::STRING AS CATEGORIA,
               $4::INT AS DESDE, $5::INT AS HASTA, $6::STRING AS COLOR
        FROM {stage}/bandas_ica.csv (FILE_FORMAT => '{esquema}.FF_CSV')""").collect()

    resumen = [_cargar_horario(session, esquema, stage, origen, "mediciones", "MEDICIONES"),
               _cargar_horario(session, esquema, stage, origen, "cams", "CAMS")]
    n_est = session.sql(f"SELECT COUNT(*) FROM {esquema}.ESTACIONES").collect()[0][0]
    return f"Esquema {esquema} actualizado\nESTACIONES: {n_est}\n" + "\n".join(resumen)
