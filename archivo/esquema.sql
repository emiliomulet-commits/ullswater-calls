CREATE TABLE IF NOT EXISTS ayuda (origen TEXT NOT NULL, id TEXT NOT NULL, titulo TEXT, convocatoria TEXT, programa TEXT, organismo TEXT, region TEXT, estado TEXT, apertura TEXT, cierre TEXT, presupuesto REAL, url TEXT, ficha TEXT, alta TEXT, revisado TEXT, PRIMARY KEY (origen, id));
CREATE TABLE IF NOT EXISTS evaluacion (id TEXT PRIMARY KEY, ambito TEXT, presentadas INTEGER, inadmisibles INTEGER, no_elegibles INTEGER, sobre_umbral INTEGER, reserva INTEGER, financiadas INTEGER, importe_solicitado REAL, importe_sobre_umbral REAL, importe_recomendado REAL, publicado TEXT, avisos TEXT, revisado TEXT);
CREATE TABLE IF NOT EXISTS concesion (id TEXT PRIMARY KEY, convocatoria TEXT NOT NULL, nif TEXT, entidad TEXT, fecha TEXT, importe REAL, equivalente REAL, instrumento TEXT, revisado TEXT);
CREATE TABLE IF NOT EXISTS concesion_total (convocatoria TEXT PRIMARY KEY, entidades INTEGER, importe_entidades REAL, personas INTEGER, importe_personas REAL, revisado TEXT);
CREATE TABLE IF NOT EXISTS ejecucion (fecha TEXT PRIMARY KEY, resumen TEXT);
CREATE INDEX IF NOT EXISTS ayuda_cierre ON ayuda (estado, cierre);
CREATE INDEX IF NOT EXISTS concesion_conv ON concesion (convocatoria);
CREATE INDEX IF NOT EXISTS concesion_nif ON concesion (nif);
