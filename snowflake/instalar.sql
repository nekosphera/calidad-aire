-- Crea el procedimiento CARGAR_AIRE con el código Python del repositorio (snowflake_lectura.py) y lo ejecuta.
-- Carga las tablas ESTACIONES, MEDICIONES, CAMS y BANDAS_ICA en el esquema CALIDAD_AIRE.AIRE
-- y crea la vista MEDICIONES_LARGO.
-- Uso: pulsa Fetch en el repositorio y luego, en este archivo, ··· » Execute immediate.
-- Requisito: base de datos CALIDAD_AIRE con el GIT REPOSITORY CALIDAD_AIRE.PUBLIC.CALIDAD_AIRE
-- (si lo has llamado de otra forma, cambia ese nombre en las 3 líneas donde aparece).
USE WAREHOUSE COMPUTE_WH;

CREATE OR REPLACE PROCEDURE CALIDAD_AIRE.PUBLIC.CARGAR_AIRE(REPO STRING)
  RETURNS STRING
  LANGUAGE PYTHON
  RUNTIME_VERSION = '3.11'
  PACKAGES = ('snowflake-snowpark-python')
  IMPORTS = ('@CALIDAD_AIRE.PUBLIC.CALIDAD_AIRE/branches/main/snowflake_lectura.py')
  HANDLER = 'snowflake_lectura.main'
  EXECUTE AS CALLER;

CALL CALIDAD_AIRE.PUBLIC.CARGAR_AIRE('CALIDAD_AIRE.PUBLIC.CALIDAD_AIRE');

-- Formato "largo" (una fila por estación, hora y contaminante): útil en Power BI
CREATE OR REPLACE VIEW CALIDAD_AIRE.AIRE.MEDICIONES_LARGO AS
SELECT FECHA_HORA, ESTACION, CONTAMINANTE, VALOR
FROM CALIDAD_AIRE.AIRE.MEDICIONES
UNPIVOT (VALOR FOR CONTAMINANTE IN (NO2, O3, PM10, PM25, SO2));
