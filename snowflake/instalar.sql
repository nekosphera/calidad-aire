-- Crea el procedimiento CARGAR_AIRE con el código Python del repositorio (snowflake_lectura.py) y lo ejecuta.
-- Carga las tablas ESTACIONES, MEDICIONES, CAMS y BANDAS_ICA en el esquema CALIDAD_AIRE.AIRE
-- y crea las vistas del índice (ICA_HORARIO, ICA_DIARIO, CATEGORIAS_ICA) y MEDICIONES_LARGO.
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

-- ===== Vistas del Índice Nacional de Calidad del Aire (Resolución de 2/9/2020) =====
-- 1) Concentración que usa el índice cada hora (formato largo: una fila por estación, hora y contaminante)
--    NO2 y SO2: valor de la última hora · O3: media móvil de 8 h · PM10 y PM2,5: media móvil de 24 h
--    Criterio de suficiencia (decisión de diseño): al menos el 75 % de las horas (6 de 8, 18 de 24)
--    Los valores por encima del máximo de "Extremadamente desfavorable" se descartan (erróneos)
CREATE OR REPLACE VIEW CALIDAD_AIRE.AIRE.ICA_HORARIO AS
WITH largo AS (
    SELECT ESTACION, FECHA_HORA, CONTAMINANTE, VALOR
    FROM CALIDAD_AIRE.AIRE.MEDICIONES
    UNPIVOT (VALOR FOR CONTAMINANTE IN (NO2, O3, PM10, PM25, SO2))
),
validos AS (
    SELECT l.*
    FROM largo l
    JOIN (SELECT CONTAMINANTE, MAX(HASTA) AS MAXIMO FROM CALIDAD_AIRE.AIRE.BANDAS_ICA GROUP BY CONTAMINANTE) b
      ON b.CONTAMINANTE = l.CONTAMINANTE
    WHERE l.VALOR <= b.MAXIMO
),
medias AS (
    SELECT ESTACION, FECHA_HORA, CONTAMINANTE, VALOR,
           AVG(VALOR)   OVER (PARTITION BY ESTACION, CONTAMINANTE ORDER BY FECHA_HORA
                              RANGE BETWEEN INTERVAL '7 hours' PRECEDING AND CURRENT ROW)  AS MEDIA_8H,
           COUNT(VALOR) OVER (PARTITION BY ESTACION, CONTAMINANTE ORDER BY FECHA_HORA
                              RANGE BETWEEN INTERVAL '7 hours' PRECEDING AND CURRENT ROW)  AS N_8H,
           AVG(VALOR)   OVER (PARTITION BY ESTACION, CONTAMINANTE ORDER BY FECHA_HORA
                              RANGE BETWEEN INTERVAL '23 hours' PRECEDING AND CURRENT ROW) AS MEDIA_24H,
           COUNT(VALOR) OVER (PARTITION BY ESTACION, CONTAMINANTE ORDER BY FECHA_HORA
                              RANGE BETWEEN INTERVAL '23 hours' PRECEDING AND CURRENT ROW) AS N_24H
    FROM validos
)
SELECT ESTACION,
       FECHA_HORA                                              AS FECHA_HORA_UTC,
       CONVERT_TIMEZONE('UTC', 'Europe/Madrid', FECHA_HORA)    AS FECHA_HORA_LOCAL,
       TO_DATE(CONVERT_TIMEZONE('UTC', 'Europe/Madrid', FECHA_HORA)) AS FECHA,
       CONTAMINANTE,
       VALOR,
       CASE WHEN CONTAMINANTE IN ('NO2', 'SO2')                  THEN VALOR
            WHEN CONTAMINANTE = 'O3'            AND N_8H  >= 6  THEN MEDIA_8H
            WHEN CONTAMINANTE IN ('PM10', 'PM25') AND N_24H >= 18 THEN MEDIA_24H
       END AS VALOR_ICA
FROM medias;

-- 2) Concentración para el índice DIARIO (día en hora local)
--    PM10 y PM2,5: media diaria · O3: mayor media octohoraria entre las 8 y las 24 h · NO2 y SO2: mayor valor horario
--    (la media de 8 h que termina a las 8:00 es la de la hora que empieza a las 7:00, por eso HOUR >= 7)
CREATE OR REPLACE VIEW CALIDAD_AIRE.AIRE.ICA_DIARIO AS
SELECT ESTACION, FECHA, CONTAMINANTE,
       CASE WHEN CONTAMINANTE IN ('NO2', 'SO2')   THEN MAX(VALOR)
            WHEN CONTAMINANTE IN ('PM10', 'PM25') THEN IFF(COUNT(VALOR) >= 18, AVG(VALOR), NULL)
            WHEN CONTAMINANTE = 'O3'              THEN MAX(IFF(HOUR(FECHA_HORA_LOCAL) >= 7, VALOR_ICA, NULL))
       END AS VALOR_ICA
FROM CALIDAD_AIRE.AIRE.ICA_HORARIO
GROUP BY ESTACION, FECHA, CONTAMINANTE;

-- Categorías (dimensión para Power BI)
CREATE OR REPLACE VIEW CALIDAD_AIRE.AIRE.CATEGORIAS_ICA AS
SELECT DISTINCT CATEGORIA_ID, CATEGORIA, COLOR FROM CALIDAD_AIRE.AIRE.BANDAS_ICA;
