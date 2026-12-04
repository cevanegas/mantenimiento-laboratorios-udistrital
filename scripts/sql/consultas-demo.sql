-- Consultas de apoyo para Navicat / psql durante la demostración (solo lectura).
-- Conexión: base "mantenimiento", usuario "curso", a través del túnel SSH a la EC2.

-- 1. Equipos por laboratorio y estado guardado en la ficha
SELECT laboratorio, estado_actual, count(*) AS equipos
FROM equipos GROUP BY laboratorio, estado_actual ORDER BY laboratorio, estado_actual;

-- 2. Historial (bitácora) de una orden: mismo identificador en reporte, asignación, reparación y cierre
SELECT b.id, b.orden_id, e.codigo, b.estado, b.responsable, b.detalle, b.fecha_hora
FROM bitacora_ordenes b JOIN equipos e ON e.id = b.equipo_id
WHERE b.orden_id = 1                       -- cambiar por la orden a revisar
ORDER BY b.fecha_hora, b.id;

-- 3. Tiempo de reparación vs. tiempo fuera de servicio por orden cerrada (ficha: 90 y 150 min)
SELECT o.id, e.codigo, o.hora_reporte, o.hora_inicio_reparacion, o.hora_cierre,
       round(EXTRACT(EPOCH FROM (o.hora_cierre - o.hora_inicio_reparacion)) / 60, 1) AS min_reparacion,
       round(EXTRACT(EPOCH FROM (o.hora_cierre - o.hora_reporte)) / 60, 1)          AS min_fuera_servicio
FROM ordenes o JOIN equipos e ON e.id = o.equipo_id
WHERE o.estado = 'cerrada' ORDER BY o.id;

-- 4. MTTR por laboratorio (solo reparaciones terminadas)
SELECT e.laboratorio, count(*) AS reparaciones,
       round(avg(EXTRACT(EPOCH FROM (o.hora_cierre - o.hora_inicio_reparacion)) / 60)::numeric, 2) AS mttr_min
FROM ordenes o JOIN equipos e ON e.id = o.equipo_id
WHERE o.estado = 'cerrada' AND o.hora_inicio_reparacion IS NOT NULL
GROUP BY e.laboratorio;

-- 5. Órdenes pendientes por prioridad (consulta de coordinación)
SELECT o.id, e.laboratorio, e.codigo, o.prioridad, o.estado, o.tecnico_asignado, o.hora_reporte
FROM ordenes o JOIN equipos e ON e.id = o.equipo_id
WHERE o.estado <> 'cerrada'
ORDER BY CASE o.prioridad WHEN 'critica' THEN 1 WHEN 'alta' THEN 2 WHEN 'media' THEN 3 ELSE 4 END, o.hora_reporte;

-- 6. Ficha vs. historial: estado guardado contra el calculado desde la bitácora (debe dar 0 filas)
WITH ultimo AS (
  SELECT DISTINCT ON (equipo_id) equipo_id, estado
  FROM bitacora_ordenes WHERE estado <> 'reporte_vinculado'
  ORDER BY equipo_id, fecha_hora DESC, id DESC
)
SELECT e.id, e.codigo, e.laboratorio, e.estado_actual AS ficha,
       CASE WHEN u.estado IS NULL OR u.estado = 'cerrada' THEN 'disponible'
            WHEN u.estado = 'en_reparacion' THEN 'en_reparacion'
            ELSE 'falla_reportada' END AS segun_bitacora
FROM equipos e LEFT JOIN ultimo u ON u.equipo_id = e.id
WHERE e.estado_actual <> CASE WHEN u.estado IS NULL OR u.estado = 'cerrada' THEN 'disponible'
                              WHEN u.estado = 'en_reparacion' THEN 'en_reparacion'
                              ELSE 'falla_reportada' END;

-- 7. Idempotencia: órdenes con más de una anotación de cierre (debe dar 0 filas)
SELECT orden_id, count(*) FROM bitacora_ordenes WHERE estado = 'cerrada'
GROUP BY orden_id HAVING count(*) > 1;
