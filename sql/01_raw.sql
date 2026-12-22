-- Capa RAW: guardamos el dato tal como llegó, sin limpiarlo.
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.calidad_aire (
    id          bigserial   PRIMARY KEY,
    ciudad      text        NOT NULL,
    hora_dato   timestamptz NOT NULL,               -- hora a la que corresponde el dato (UTC)
    payload     jsonb       NOT NULL,               -- respuesta de la API para esa hora
    ingestado   timestamptz NOT NULL DEFAULT now(), -- cuándo lo guardamos nosotros
    UNIQUE (ciudad, hora_dato)                      -- impide guardar dos veces la misma hora
);
