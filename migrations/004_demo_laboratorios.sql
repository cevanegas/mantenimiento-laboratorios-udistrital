-- Laboratorios de demostración (sedes y equipos variados) para poblar órdenes con scripts/poblar_demo.py.
-- No toca Lab-Redes-1 (caso de la ficha) ni Lab-Carga (prueba de escalamiento). Idempotente.
INSERT INTO equipos (codigo, nombre, sede, laboratorio, estado_actual) VALUES
('EQ-ELEC-01', 'Osciloscopio Rigol DS1054Z',        'Sede Tecnológica', 'Lab-Electronica-2', 'disponible'),
('EQ-ELEC-02', 'Osciloscopio Rigol DS1054Z',        'Sede Tecnológica', 'Lab-Electronica-2', 'disponible'),
('EQ-ELEC-03', 'Fuente DC regulable 30V/5A',        'Sede Tecnológica', 'Lab-Electronica-2', 'disponible'),
('EQ-ELEC-04', 'Generador de señales Siglent',      'Sede Tecnológica', 'Lab-Electronica-2', 'disponible'),
('EQ-ELEC-05', 'Multímetro de banco Fluke 8845A',   'Sede Tecnológica', 'Lab-Electronica-2', 'disponible'),
('EQ-ELEC-06', 'Estación de soldadura Hakko',       'Sede Tecnológica', 'Lab-Electronica-2', 'disponible'),
('EQ-SIS-01',  'PC Lenovo ThinkCentre i7',          'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-SIS-02',  'PC Lenovo ThinkCentre i7',          'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-SIS-03',  'PC Lenovo ThinkCentre i7',          'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-SIS-04',  'PC Lenovo ThinkCentre i7',          'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-SIS-05',  'PC Lenovo ThinkCentre i7',          'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-SIS-06',  'PC Lenovo ThinkCentre i7',          'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-SIS-07',  'Videoproyector Epson',              'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-SIS-08',  'Switch Cisco Catalyst 2960',        'Sede Macarena',    'Lab-Sistemas-3',    'disponible'),
('EQ-FIS-01',  'Kit de sensores PASCO',             'Sede Ingeniería',  'Lab-Fisica-1',      'disponible'),
('EQ-FIS-02',  'Kit de sensores PASCO',             'Sede Ingeniería',  'Lab-Fisica-1',      'disponible'),
('EQ-FIS-03',  'Riel de aire con fotocompuertas',   'Sede Ingeniería',  'Lab-Fisica-1',      'disponible'),
('EQ-FIS-04',  'Balanza analítica Ohaus',           'Sede Ingeniería',  'Lab-Fisica-1',      'disponible'),
('EQ-FIS-05',  'Interfaz de adquisición 850',       'Sede Ingeniería',  'Lab-Fisica-1',      'disponible')
ON CONFLICT (codigo) DO NOTHING;
