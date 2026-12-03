-- Datos iniciales de prueba (Ficha del Proyecto 4: 3 equipos disponibles)
TRUNCATE TABLE bitacora_ordenes, ordenes, equipos RESTART IDENTITY CASCADE;

INSERT INTO equipos (codigo, nombre, sede, laboratorio, estado_actual) VALUES
('EQ-LAB1-01', 'Estación de trabajo Dell Precision 01', 'Sede Ingeniería', 'Lab-Redes-1', 'disponible'),
('EQ-LAB1-02', 'Estación de trabajo Dell Precision 02', 'Sede Ingeniería', 'Lab-Redes-1', 'disponible'),
('EQ-LAB1-03', 'Osciloscopio Digital Tektronix 03', 'Sede Ingeniería', 'Lab-Redes-1', 'disponible');
