-- Migración inicial: Mantenimiento de Laboratorios Universitarios

CREATE TABLE IF NOT EXISTS equipos (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(30) UNIQUE NOT NULL,
    nombre VARCHAR(100) NOT NULL,
    sede VARCHAR(60) NOT NULL,
    laboratorio VARCHAR(60) NOT NULL,
    estado_actual VARCHAR(30) NOT NULL DEFAULT 'disponible'
        CHECK (estado_actual IN ('disponible', 'falla_reportada', 'en_reparacion'))
);

CREATE TABLE IF NOT EXISTS ordenes (
    id SERIAL PRIMARY KEY,
    equipo_id INT NOT NULL REFERENCES equipos(id),
    tipo_falla VARCHAR(120) NOT NULL,
    prioridad VARCHAR(20) NOT NULL
        CHECK (prioridad IN ('baja', 'media', 'alta', 'critica')),
    estado VARCHAR(20) NOT NULL DEFAULT 'abierta'
        CHECK (estado IN ('abierta', 'asignada', 'en_reparacion', 'cerrada')),
    tecnico_asignado VARCHAR(80),
    trabajo_realizado TEXT,
    hora_reporte TIMESTAMP NOT NULL,
    hora_asignacion TIMESTAMP,
    hora_inicio_reparacion TIMESTAMP,
    hora_cierre TIMESTAMP,
    version INT NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bitacora_ordenes (
    id SERIAL PRIMARY KEY,
    orden_id INT NOT NULL REFERENCES ordenes(id),
    equipo_id INT NOT NULL REFERENCES equipos(id),
    estado VARCHAR(30) NOT NULL
        CHECK (estado IN ('abierta', 'reporte_vinculado', 'asignada', 'en_reparacion', 'cerrada')),
    responsable VARCHAR(80) NOT NULL,
    detalle TEXT,
    fecha_hora TIMESTAMP NOT NULL
);

-- Índices para consultas rápidas por laboratorio, fecha/hora y prioridad
CREATE INDEX IF NOT EXISTS idx_equipos_lab ON equipos (laboratorio);
CREATE INDEX IF NOT EXISTS idx_ordenes_equipo_estado ON ordenes (equipo_id, estado);
CREATE INDEX IF NOT EXISTS idx_bitacora_equipo_fecha ON bitacora_ordenes (equipo_id, fecha_hora);
CREATE INDEX IF NOT EXISTS idx_bitacora_orden ON bitacora_ordenes (orden_id);

-- Garantía a nivel de motor de BD: una sola anotación de cierre por orden (idempotencia)
CREATE UNIQUE INDEX IF NOT EXISTS uq_bitacora_cierre_unico
    ON bitacora_ordenes (orden_id)
    WHERE estado = 'cerrada';
