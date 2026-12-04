-- Datos para la prueba de escalamiento: 40 equipos en un laboratorio separado (Lab-Carga),
-- para que los técnicos simulados no alteren los 3 equipos de la ficha (Lab-Redes-1).
-- Se ejecuta después de 002_seed.sql (que reinicia todas las tablas).
INSERT INTO equipos (codigo, nombre, sede, laboratorio, estado_actual)
SELECT format('EQ-CARGA-%s', lpad(g::text, 2, '0')),
       format('Equipo de carga %s', g),
       'Sede Ingeniería', 'Lab-Carga', 'disponible'
FROM generate_series(1, 40) AS g
ON CONFLICT (codigo) DO NOTHING;
