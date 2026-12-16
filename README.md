# Calidad del aire en Andalucía (EEA · datos horarios)

Concentraciones **hora a hora** de los cinco contaminantes del Índice Nacional de Calidad del Aire
(NO2, O3, PM10, PM2,5 y SO2) en las ~80 estaciones de Andalucía, **desde el 1 de enero de 2026**.

Fuente: [API de descargas de calidad del aire de la Agencia Europea de Medio Ambiente (EEA)](https://eeadmz1-downloads-webapp.azurewebsites.net/).
Son los datos *up-to-date* (E2a) que España envía cada hora: **no están verificados** y pueden diferir
de los informes oficiales. GitHub comprueba **cada hora** (minuto 25) si hay datos nuevos y añade solo lo que falta.

## Contenido
| Ruta | Qué es |
|---|---|
| `data/mediciones/<año>/<mes>/<día>.csv` | Mediciones horarias: `fecha_hora, estacion, no2, o3, pm10, pm25, so2` (µg/m³; vacío = sin dato) |
| `data/cams/<año>/<mes>/<día>.csv` | Lo mismo según el modelo **CAMS de Copernicus** en cada estación (últimos 30 días; sin SO2) |
| `data/estaciones.csv` | Código, nombre, tipo (tráfico, industrial, fondo), área, municipio, provincia y coordenadas |
| `data/bandas_ica.csv` | Bandas del índice por contaminante (Resolución de 2 de septiembre de 2020, BOE-A-2020-10426) |
| `snowflake_lectura.py` | Código Python que carga todo en Snowflake (carga incremental) |
| `snowflake/instalar.sql` | Crea el procedimiento `CARGAR_AIRE` y lo ejecuta |
| `snowflake/tarea_horaria.sql` | (Opcional) recarga automática cada hora |
| `scripts/descargar_eea.py` | Descarga desde la EEA (lo ejecuta GitHub cada hora) |

Notas:
- `fecha_hora` es la **hora de inicio** del periodo de medición, en **UTC** (en España: +1 h en invierno, +2 h en verano).
- `estacion` es el código nacional de 8 cifras: provincia (2) + municipio INE (3) + estación (3).
- Los valores marcados como no válidos por la red ya están quitados.

## Uso en Snowflake
1. **Base de datos y repositorio** (una vez). En una hoja SQL, o desde *Catalog → + → Git repository*:
   ```sql
   CREATE DATABASE IF NOT EXISTS CALIDAD_AIRE;
   -- Si ya tienes una API integration para https://github.com/nekosphera (p. ej. la del repo de clima), úsala
   CREATE API INTEGRATION IF NOT EXISTS GITHUB_NEKOSPHERA
     API_PROVIDER = git_https_api
     API_ALLOWED_PREFIXES = ('https://github.com/nekosphera')
     ENABLED = TRUE;
   CREATE OR REPLACE GIT REPOSITORY CALIDAD_AIRE.PUBLIC.CALIDAD_AIRE
     API_INTEGRATION = GITHUB_NEKOSPHERA
     ORIGIN = 'https://github.com/nekosphera/calidad-aire.git';
   ```
2. **Cargar los datos:** en el repositorio pulsa **Fetch**, abre `snowflake/instalar.sql` y elige **··· → Execute immediate**.
   Se crea el esquema `CALIDAD_AIRE.AIRE` con `ESTACIONES`, `MEDICIONES`, `CAMS`, `BANDAS_ICA` y la vista `MEDICIONES_LARGO`.
3. Para actualizar: vuelve a ejecutar `instalar.sql` (solo añade lo nuevo) o programa `snowflake/tarea_horaria.sql`.
