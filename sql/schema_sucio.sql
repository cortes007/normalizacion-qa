-- =============================================================================
-- SCHEMA SUCIO (Legacy) - Taller Calidad de Software | Unisabaneta
-- Este script crea las tablas "legacy" con anomalías intencionales.
-- El pipeline ETL de Python lee el Excel, limpia los datos y los migra
-- a un esquema normalizado en 3FN (ver normalizar_migrar.py).
-- =============================================================================

-- ── Tabla 1: Biblioteca_Data ──────────────────────────────────────────────────
-- Anomalías: filas duplicadas, id_registro duplicados, ruido en texto,
--            fechas en formatos mixtos, valores nulos, categoría compuesta
--            (viola 2FN: categoria_y_descripcion depende solo del título).
CREATE TABLE IF NOT EXISTS "Biblioteca_Data" (
    id_registro          TEXT,          -- INT pero llega como texto con duplicados
    titulo_libro         TEXT,
    autor_nombre         TEXT,
    categoria_y_descripcion TEXT,       -- "Ficción; Novela Clásica" (campo multivaluado)
    editorial_info       TEXT,          -- "Alfaguara (Madrid)" (campo compuesto)
    fecha_publicacion    TEXT           -- mezcla: DD/MM/YYYY, YYYY-MM-DD, "Desconocida"
);

-- ── Tabla 2: Prestamos_Crudos ─────────────────────────────────────────────────
-- Anomalías: libros_prestados con múltiples valores separados por comas (viola 1FN),
--            correos inválidos, fechas mixtas, filas duplicadas.
CREATE TABLE IF NOT EXISTS "Prestamos_Crudos" (
    id_prestamo      TEXT,              -- duplicados para el mismo préstamo
    nombre_usuario   TEXT,
    correo_usuario   TEXT,             -- "usuario_at_email.com" o nulo
    libros_prestados TEXT,             -- "Cien años de soledad, El Quijote" (viola 1FN)
    fecha_salida     TEXT,             -- "2024-01-15", "15/01/2024", "Sin fecha"
    estado_prestamo  TEXT              -- "pendiente", "DEVUELTO", valores raros
);

-- ── Tabla 3: Inventario_Sedes ─────────────────────────────────────────────────
-- Anomalías: cantidad_total con negativos, nulos y texto ("Diez"),
--            nombres de sede con ruido tipográfico.
CREATE TABLE IF NOT EXISTS "Inventario_Sedes" (
    id_inventario  TEXT,
    sede_nombre    TEXT,               -- "  Sede Norte " (espacios extra)
    ubicacion_sede TEXT,
    libro_asociado TEXT,
    cantidad_total TEXT                -- "10", "-3", "Diez", NULL
);

-- ── Tabla 4: Reseñas_Usuarios ─────────────────────────────────────────────────
-- Anomalías: usuario_id mezcla enteros, nulos y "Usuario_Desconocido",
--            calificacion con "5/5", "Cinco", "10/5", etc.
CREATE TABLE IF NOT EXISTS "Reseñas_Usuarios" (
    id_resena      SERIAL PRIMARY KEY,
    usuario_id     TEXT,               -- "42", NULL, "Usuario_Desconocido"
    libro_titulo   TEXT,
    comentario     TEXT,               -- "Nulo", "Sin comentario", texto libre
    calificacion   TEXT                -- "5/5", "3", "Cinco", "2-5", "10/5"
);
