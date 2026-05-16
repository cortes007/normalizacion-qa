"""
=============================================================================
main.py  –  Orquestador del pipeline ETL  (50% COMPLETADO)
Taller Calidad de Software | Unisabaneta
=============================================================================
PIPELINE:
  Fase 0 │ Leer y limpiar el Excel sucio             [COMPLETADO]
  Fase A │ Crear esquema 3FN e insertar en PostgreSQL [COMPLETADO]
  Fase B │ Validar calidad con config_calidad.json    [PARA EL ALUMNO ★]
  Fase C │ Fuzzy Matching (deduplicación)             [COMPLETADO]
  Fase D │ Migrar a MongoDB con Data Masking           [PARA EL ALUMNO ★]
  Fase E │ Exportar Excel normalizado + reporte final [PARA EL ALUMNO ★]

INSTRUCCIONES PARA EL ALUMNO:
  Busca los bloques marcados con TODO y escribe el código faltante.
  Lee config/config_calidad.json y config/mapping_mongo.json como guía.

USO:
  # Local (requiere .env o variables de entorno configuradas):
  python main.py

  # Con Docker (recomendado):
  docker compose up --build
=============================================================================
"""

import json
import re
import logging
import hashlib
from pathlib import Path
from datetime import datetime, date
from collections import defaultdict

import pandas as pd
from thefuzz import fuzz

from db_manager import connect_postgres, connect_mongo

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN
# ─────────────────────────────────────────────────────────────────────────────

# El Excel debe estar en el mismo directorio que este script.
# En Docker, el Dockerfile lo copia a /app/
EXCEL_PATH = Path(__file__).parent / "Gestion_Biblioteca_Datos_Sucios_Para_Limpiar.xlsx"

CONFIG_PATH  = Path(__file__).parent / "config" / "config_calidad.json"
MAPPING_PATH = Path(__file__).parent / "config" / "mapping_mongo.json"

FUZZY_THRESHOLD = 85   # umbral de similitud para Fuzzy Matching (%)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("pipeline_reporte.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# FASE 0 ▸ LIMPIEZA DEL EXCEL  [COMPLETADO]
# ─────────────────────────────────────────────────────────────────────────────

def limpiar_texto(val):
    """Quita espacios/tabs extra y normaliza a Title Case. Retorna None si vacío."""
    if pd.isna(val) or str(val).strip() in ("", "nan"):
        return None
    return re.sub(r"\s+", " ", str(val).strip()).title()


def normalizar_fecha(val):
    """Convierte cualquier formato de fecha a date de Python, o None."""
    if pd.isna(val) or str(val).strip().lower() in ("", "nan", "n/a", "desconocida", "sin fecha", "sin_fecha"):
        return None
    s = str(val).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    try:
        return pd.to_datetime(s, dayfirst=True).date()
    except Exception:
        return None


def limpiar_cantidad(val):
    """Convierte a int >= 0. Palabras → número. Negativos → 0. Nulo → None."""
    palabras = {"diez": 10, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4,
                "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "veinte": 20}
    if pd.isna(val):
        return None
    s = str(val).strip().lower()
    if s in palabras:
        return palabras[s]
    try:
        return max(int(float(s)), 0)
    except (ValueError, TypeError):
        return None


def limpiar_correo(val):
    """Corrige '_at_' → '@' y valida formato. Retorna None si inválido."""
    if pd.isna(val) or str(val).strip() in ("", "nan"):
        return None
    correo = str(val).strip().lower().replace("_at_", "@")
    patron = r"^[a-zA-Z0-9+_.\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
    return correo if re.match(patron, correo) else None


def limpiar_estado(val):
    """Normaliza el estado del préstamo. Retorna None si no es válido."""
    validos = {"pendiente", "devuelto", "atrasado"}
    if pd.isna(val):
        return None
    return str(val).strip().lower() if str(val).strip().lower() in validos else None


def cargar_y_limpiar_excel():
    log.info("=" * 60)
    log.info("FASE 0 ▸ Cargando y limpiando el Excel")
    log.info("=" * 60)

    # ── Biblioteca_Data ───────────────────────────────────────────
    df_bib = pd.read_excel(EXCEL_PATH, sheet_name="Biblioteca_Data", dtype=str)
    df_bib.columns = [c.strip().lower() for c in df_bib.columns]

    orig = len(df_bib)
    df_bib.drop_duplicates(inplace=True)
    log.info("[Biblioteca_Data] %d filas originales → %d tras deduplicación exacta", orig, len(df_bib))

    df_bib["titulo_libro"]   = df_bib["titulo_libro"].apply(limpiar_texto)
    df_bib["autor_nombre"]   = df_bib["autor_nombre"].apply(limpiar_texto)
    df_bib["editorial_info"] = df_bib["editorial_info"].apply(limpiar_texto)
    df_bib["fecha_publicacion"] = df_bib["fecha_publicacion"].apply(normalizar_fecha)

    # Separar "Ficción; Novela Clásica" → genero + subgenero
    def split_cat(val):
        if pd.isna(val) or not str(val).strip():
            return None, None
        partes = [p.strip().title() for p in re.split(r"[;,]", str(val)) if p.strip()]
        return (partes[0] if partes else None, partes[1] if len(partes) > 1 else None)

    df_bib[["genero", "subgenero"]] = pd.DataFrame(
        df_bib["categoria_y_descripcion"].apply(split_cat).tolist(), index=df_bib.index
    )

    # Separar "Alfaguara (Madrid)" → editorial + ciudad_editorial
    def split_editorial(val):
        if not val:
            return None, None
        m = re.match(r"^(.+?)\s*\((.+?)\)$", val)
        return (m.group(1).strip().title(), m.group(2).strip().title()) if m else (val, None)

    df_bib[["editorial", "ciudad_editorial"]] = pd.DataFrame(
        df_bib["editorial_info"].apply(split_editorial).tolist(), index=df_bib.index
    )

    df_bib["id_registro"] = pd.to_numeric(df_bib["id_registro"], errors="coerce")
    df_bib.reset_index(drop=True, inplace=True)
    df_bib["id_libro"] = df_bib.index + 1   # clave surrogate única

    # ── Prestamos_Crudos ──────────────────────────────────────────
    df_prest = pd.read_excel(EXCEL_PATH, sheet_name="Prestamos_Crudos", dtype=str)
    df_prest.columns = [c.strip().lower() for c in df_prest.columns]

    df_prest.drop_duplicates(inplace=True)
    df_prest["nombre_usuario"]  = df_prest["nombre_usuario"].apply(limpiar_texto)
    df_prest["correo_usuario"]  = df_prest["correo_usuario"].apply(limpiar_correo)
    df_prest["fecha_salida"]    = df_prest["fecha_salida"].apply(normalizar_fecha)
    df_prest["estado_prestamo"] = df_prest["estado_prestamo"].apply(limpiar_estado)

    df_prest["id_prestamo"] = pd.to_numeric(df_prest["id_prestamo"], errors="coerce")
    df_prest.drop_duplicates(subset=["id_prestamo", "correo_usuario", "libros_prestados"], inplace=True)
    df_prest.reset_index(drop=True, inplace=True)
    df_prest["id_prestamo"] = df_prest.index + 1

    # Explotar libros_prestados (viola 1FN) → una fila por libro
    df_prest_exp = df_prest.copy()
    df_prest_exp["libros_prestados"] = df_prest_exp["libros_prestados"].str.split(",")
    df_prest_exp = df_prest_exp.explode("libros_prestados")
    df_prest_exp["libros_prestados"] = df_prest_exp["libros_prestados"].str.strip().str.title()
    df_prest_exp = df_prest_exp[df_prest_exp["libros_prestados"].notna() &
                                (df_prest_exp["libros_prestados"] != "")]

    log.info("[Prestamos_Crudos] %d préstamos únicos | %d líneas de detalle",
             len(df_prest), len(df_prest_exp))

    # ── Inventario_Sedes ──────────────────────────────────────────
    df_inv = pd.read_excel(EXCEL_PATH, sheet_name="Inventario_Sedes", dtype=str)
    df_inv.columns = [c.strip().lower() for c in df_inv.columns]

    df_inv.drop_duplicates(inplace=True)
    df_inv["sede_nombre"]    = df_inv["sede_nombre"].apply(limpiar_texto)
    df_inv["ubicacion_sede"] = df_inv["ubicacion_sede"].apply(limpiar_texto)
    if "libro_asociado" in df_inv.columns:
        df_inv["libro_asociado"] = df_inv["libro_asociado"].str.strip().str.title()
    df_inv["cantidad_total"] = df_inv["cantidad_total"].apply(limpiar_cantidad)
    df_inv.dropna(subset=["sede_nombre", "libro_asociado"], inplace=True)

    log.info("[Inventario_Sedes] %d registros limpios", len(df_inv))
    return df_bib, df_prest, df_prest_exp, df_inv


# ─────────────────────────────────────────────────────────────────────────────
# FASE C ▸ FUZZY MATCHING  [COMPLETADO]
# ─────────────────────────────────────────────────────────────────────────────

def detectar_duplicados_fuzzy(df_bib):
    log.info("=" * 60)
    log.info("FASE C ▸ Fuzzy Matching para detectar libros duplicados (umbral=%d%%)", FUZZY_THRESHOLD)
    log.info("=" * 60)

    titulos   = df_bib["titulo_libro"].dropna().unique().tolist()
    grupos    = []
    visitados = set()

    for i, t1 in enumerate(titulos):
        if t1 in visitados:
            continue
        grupo = [t1]
        for j, t2 in enumerate(titulos):
            if i == j or t2 in visitados:
                continue
            if fuzz.token_sort_ratio(t1, t2) >= FUZZY_THRESHOLD:
                grupo.append(t2)
                visitados.add(t2)
        if len(grupo) > 1:
            grupos.append(grupo)
        visitados.add(t1)

    if grupos:
        log.warning("Se encontraron %d grupos de posibles duplicados fuzzy:", len(grupos))
        for g in grupos:
            log.warning("  → %s", g)
    else:
        log.info("No se detectaron duplicados fuzzy significativos.")

    return grupos


# ─────────────────────────────────────────────────────────────────────────────
# FASE A ▸ POSTGRESQL  [COMPLETADO]
# ─────────────────────────────────────────────────────────────────────────────

SCHEMA_SQL = """
DROP TABLE IF EXISTS detalle_prestamo  CASCADE;
DROP TABLE IF EXISTS prestamos         CASCADE;
DROP TABLE IF EXISTS usuarios          CASCADE;
DROP TABLE IF EXISTS inventario_sedes  CASCADE;
DROP TABLE IF EXISTS sedes             CASCADE;
DROP TABLE IF EXISTS libros            CASCADE;
DROP TABLE IF EXISTS autores           CASCADE;
DROP TABLE IF EXISTS editoriales       CASCADE;
DROP TABLE IF EXISTS generos           CASCADE;

CREATE TABLE generos (
    id_genero SERIAL PRIMARY KEY,
    nombre    VARCHAR(120) NOT NULL UNIQUE,
    subgenero VARCHAR(120)
);
CREATE TABLE autores (
    id_autor SERIAL PRIMARY KEY,
    nombre   VARCHAR(200) NOT NULL UNIQUE
);
CREATE TABLE editoriales (
    id_editorial SERIAL PRIMARY KEY,
    nombre       VARCHAR(200) NOT NULL,
    ciudad       VARCHAR(100),
    UNIQUE(nombre, ciudad)
);
CREATE TABLE libros (
    id_libro          SERIAL PRIMARY KEY,
    id_registro_orig  INT,
    titulo            VARCHAR(500) NOT NULL,
    id_autor          INT REFERENCES autores(id_autor)       ON DELETE SET NULL,
    id_editorial      INT REFERENCES editoriales(id_editorial) ON DELETE SET NULL,
    id_genero         INT REFERENCES generos(id_genero)      ON DELETE SET NULL,
    fecha_publicacion DATE
);
CREATE TABLE sedes (
    id_sede   SERIAL PRIMARY KEY,
    nombre    VARCHAR(200) NOT NULL UNIQUE,
    ubicacion VARCHAR(300)
);
CREATE TABLE inventario_sedes (
    id_inventario SERIAL PRIMARY KEY,
    id_sede       INT NOT NULL REFERENCES sedes(id_sede)  ON DELETE CASCADE,
    id_libro      INT REFERENCES libros(id_libro)         ON DELETE SET NULL,
    titulo_libro  VARCHAR(500),
    cantidad      INT CHECK (cantidad >= 0) DEFAULT 0
);
CREATE TABLE usuarios (
    id_usuario SERIAL PRIMARY KEY,
    nombre     VARCHAR(200),
    correo     VARCHAR(300) UNIQUE
);
CREATE TABLE prestamos (
    id_prestamo  SERIAL PRIMARY KEY,
    id_usuario   INT REFERENCES usuarios(id_usuario) ON DELETE SET NULL,
    fecha_salida DATE,
    estado       VARCHAR(50) CHECK (estado IN ('pendiente','devuelto','atrasado'))
);
CREATE TABLE detalle_prestamo (
    id_detalle   SERIAL PRIMARY KEY,
    id_prestamo  INT NOT NULL REFERENCES prestamos(id_prestamo) ON DELETE CASCADE,
    id_libro     INT REFERENCES libros(id_libro) ON DELETE SET NULL,
    titulo_libro VARCHAR(500)
);
"""


def crear_schema_postgres(conn):
    log.info("=" * 60)
    log.info("FASE A ▸ Creando esquema normalizado 3FN en PostgreSQL")
    log.info("=" * 60)
    with conn.cursor() as cur:
        cur.execute(SCHEMA_SQL)
    conn.commit()
    log.info("Schema creado correctamente.")


def insertar_datos_postgres(conn, df_bib, df_prest, df_prest_exp, df_inv):
    log.info("FASE A ▸ Insertando datos en PostgreSQL...")
    cur = conn.cursor()

    # Géneros
    generos_map = {}
    for _, row in df_bib[["genero", "subgenero"]].drop_duplicates().iterrows():
        if not row["genero"]:
            continue
        cur.execute(
            "INSERT INTO generos(nombre,subgenero) VALUES (%s,%s) ON CONFLICT(nombre) DO NOTHING RETURNING id_genero",
            (row["genero"], row["subgenero"])
        )
        r = cur.fetchone()
        if r:
            generos_map[row["genero"]] = r[0]
    cur.execute("SELECT id_genero, nombre FROM generos")
    for gid, gnom in cur.fetchall():
        generos_map.setdefault(gnom, gid)

    # Autores
    autores_map = {}
    for nombre in df_bib["autor_nombre"].dropna().unique():
        cur.execute(
            "INSERT INTO autores(nombre) VALUES (%s) ON CONFLICT(nombre) DO NOTHING RETURNING id_autor",
            (nombre,)
        )
        r = cur.fetchone()
        if r:
            autores_map[nombre] = r[0]
    cur.execute("SELECT id_autor, nombre FROM autores")
    for aid, anom in cur.fetchall():
        autores_map.setdefault(anom, aid)

    # Editoriales
    editoriales_map = {}
    for _, row in df_bib[["editorial", "ciudad_editorial"]].drop_duplicates().iterrows():
        if not row["editorial"]:
            continue
        cur.execute(
            "INSERT INTO editoriales(nombre,ciudad) VALUES (%s,%s) ON CONFLICT(nombre,ciudad) DO NOTHING RETURNING id_editorial",
            (row["editorial"], row["ciudad_editorial"])
        )
        r = cur.fetchone()
        if r:
            editoriales_map[(row["editorial"], row["ciudad_editorial"])] = r[0]
    cur.execute("SELECT id_editorial, nombre, ciudad FROM editoriales")
    for eid, enom, ecit in cur.fetchall():
        editoriales_map.setdefault((enom, ecit), eid)

    # Libros
    libros_titulo_map = {}
    for _, row in df_bib.iterrows():
        if not row["titulo_libro"]:
            continue
        id_a = autores_map.get(row["autor_nombre"])
        id_e = editoriales_map.get((row["editorial"], row["ciudad_editorial"]))
        id_g = generos_map.get(row["genero"])
        fech = row["fecha_publicacion"]
        cur.execute(
            """INSERT INTO libros(id_registro_orig,titulo,id_autor,id_editorial,id_genero,fecha_publicacion)
               VALUES (%s,%s,%s,%s,%s,%s) RETURNING id_libro""",
            (row.get("id_registro"), row["titulo_libro"], id_a, id_e, id_g, fech)
        )
        lid = cur.fetchone()[0]
        libros_titulo_map[row["titulo_libro"].lower()] = lid
    log.info("  Libros insertados: %d", len(libros_titulo_map))

    # Sedes
    sedes_map = {}
    for _, row in df_inv[["sede_nombre", "ubicacion_sede"]].drop_duplicates().iterrows():
        if not row["sede_nombre"]:
            continue
        cur.execute(
            "INSERT INTO sedes(nombre,ubicacion) VALUES (%s,%s) ON CONFLICT(nombre) DO NOTHING RETURNING id_sede",
            (row["sede_nombre"], row["ubicacion_sede"])
        )
        r = cur.fetchone()
        if r:
            sedes_map[row["sede_nombre"]] = r[0]
    cur.execute("SELECT id_sede, nombre FROM sedes")
    for sid, snom in cur.fetchall():
        sedes_map.setdefault(snom, sid)

    # Inventario
    for _, row in df_inv.iterrows():
        id_sede = sedes_map.get(row["sede_nombre"])
        titulo  = str(row["libro_asociado"]).title() if row.get("libro_asociado") else None
        id_lib  = libros_titulo_map.get(titulo.lower()) if titulo else None
        cant    = row["cantidad_total"] if pd.notna(row.get("cantidad_total")) else 0
        cur.execute(
            "INSERT INTO inventario_sedes(id_sede,id_libro,titulo_libro,cantidad) VALUES (%s,%s,%s,%s)",
            (id_sede, id_lib, titulo, cant)
        )

    # Usuarios
    usuarios_map = {}
    for _, row in df_prest[["nombre_usuario", "correo_usuario"]].drop_duplicates(subset=["correo_usuario"]).iterrows():
        if not row["correo_usuario"] and not row["nombre_usuario"]:
            continue
        cur.execute(
            "INSERT INTO usuarios(nombre,correo) VALUES (%s,%s) ON CONFLICT(correo) DO NOTHING RETURNING id_usuario",
            (row["nombre_usuario"], row["correo_usuario"])
        )
        r = cur.fetchone()
        if r:
            usuarios_map[row["correo_usuario"]] = r[0]
    cur.execute("SELECT id_usuario, correo FROM usuarios")
    for uid, ucor in cur.fetchall():
        usuarios_map.setdefault(ucor, uid)

    # Préstamos + Detalle
    for _, row in df_prest.iterrows():
        id_usr = usuarios_map.get(row["correo_usuario"])
        cur.execute(
            "INSERT INTO prestamos(id_usuario,fecha_salida,estado) VALUES (%s,%s,%s) RETURNING id_prestamo",
            (id_usr, row["fecha_salida"], row["estado_prestamo"])
        )
        id_prest = cur.fetchone()[0]
        for lb in str(row.get("libros_prestados", "") or "").split(","):
            titulo_lb = lb.strip().title()
            if not titulo_lb:
                continue
            id_lib = libros_titulo_map.get(titulo_lb.lower())
            cur.execute(
                "INSERT INTO detalle_prestamo(id_prestamo,id_libro,titulo_libro) VALUES (%s,%s,%s)",
                (id_prest, id_lib, titulo_lb)
            )

    conn.commit()
    cur.close()
    log.info("Datos insertados correctamente en PostgreSQL.")
    return libros_titulo_map, usuarios_map


# ─────────────────────────────────────────────────────────────────────────────
# FASE B ▸ VALIDACIÓN DE CALIDAD  [★ PARA EL ALUMNO]
# ─────────────────────────────────────────────────────────────────────────────

def validar_calidad(conn) -> dict:
    """
    Lee las reglas de config/config_calidad.json y valida los datos ya
    insertados en PostgreSQL.

    Reglas implementadas por el alumno:
      - correo_usuario: debe coincidir con el patrón regex definido.
      - inventario: cantidad no puede ser negativa ni nula.
      - libros: título no puede ser nulo ni vacío.

    Retorna un dict {categoria: [lista de errores]}.
    """
    log.info("=" * 60)
    log.info("FASE B ▸ Validación de calidad en PostgreSQL")
    log.info("=" * 60)

    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = json.load(f)

    errores = defaultdict(list)
    cur = conn.cursor()

    # ── TODO: Alumno implementa aquí ─────────────────────────────
    # Ejemplo de estructura esperada:
    #
    # Regla 1 – correos de usuarios
    # patron = config["reglas"]["Prestamos_Crudos"][0]["pattern"]
    # cur.execute("SELECT id_usuario, correo FROM usuarios")
    # for uid, correo in cur.fetchall():
    #     if correo is None or not re.match(patron, correo):
    #         errores["usuarios_correo_invalido"].append({"id": uid, "correo": correo})
    #
    # Regla 2 – cantidades en inventario
    # cur.execute("SELECT id_inventario, cantidad FROM inventario_sedes")
    # for inv_id, cant in cur.fetchall():
    #     if cant is None or cant < 0:
    #         errores["inventario_cantidad_invalida"].append({"id": inv_id, "cantidad": cant})
    #
    # Regla 3 – títulos nulos en libros
    # cur.execute("SELECT id_libro FROM libros WHERE titulo IS NULL OR titulo = ''")
    # for (lid,) in cur.fetchall():
    #     errores["libros_sin_titulo"].append({"id_libro": lid})
    #
    # PISTA: Revisa config/config_calidad.json para más reglas.
    # ─────────────────────────────────────────────────────────────

    cur.close()
    total = sum(len(v) for v in errores.values())
    if total:
        log.warning("Validación encontró %d errores:", total)
        for k, v in errores.items():
            log.warning("  [%s]: %d registros", k, len(v))
    else:
        log.info("Validación finalizada. Sin errores de calidad.")
    return errores


# ─────────────────────────────────────────────────────────────────────────────
# DATA MASKING (auxiliar)
# ─────────────────────────────────────────────────────────────────────────────

def mask_correo(correo: str | None) -> str | None:
    """Aplica SHA-256 al correo para anonimizarlo."""
    if not correo:
        return None
    return hashlib.sha256(correo.encode()).hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
# FASE D ▸ MIGRACIÓN A MONGODB  [★ PARA EL ALUMNO]
# ─────────────────────────────────────────────────────────────────────────────

def migrar_a_mongodb(conn, mg_db):
    """
    Lee los datos normalizados de PostgreSQL y los inserta en MongoDB
    siguiendo el mapeo definido en config/mapping_mongo.json.

    Colecciones a crear:
      - libros      (autor, editorial y género embebidos)
      - sedes       (inventario embebido como array)
      - prestamos   (correo hasheado con SHA-256, libros como array)

    TODO: Alumno implementa aquí usando la función mask_correo() para
    anonimizar correos antes de insertar en MongoDB.
    Usa mg_db.<coleccion>.drop() antes de insert_many() para evitar duplicados.

    Ejemplo de referencia en config/mapping_mongo.json.
    """
    log.info("=" * 60)
    log.info("FASE D ▸ Migración a MongoDB (con Data Masking)")
    log.info("=" * 60)

    with open(MAPPING_PATH, encoding="utf-8") as f:
        mapping = json.load(f)
    log.info("Mapping cargado: %d colecciones definidas", len(mapping.get("colecciones", {})))

    cur = conn.cursor()

    # ── TODO: Alumno implementa aquí ─────────────────────────────
    # 1. Consultar tablas de PostgreSQL con JOINs.
    # 2. Construir documentos según mapping_mongo.json.
    # 3. Aplicar mask_correo() en colección 'prestamos'.
    # 4. Insertar con mg_db.<col>.insert_many(docs).
    #
    # Pista para libros:
    # cur.execute("""
    #     SELECT l.id_libro, l.titulo, l.fecha_publicacion,
    #            a.nombre, e.nombre, e.ciudad, g.nombre, g.subgenero
    #     FROM libros l
    #     LEFT JOIN autores     a ON a.id_autor     = l.id_autor
    #     LEFT JOIN editoriales e ON e.id_editorial = l.id_editorial
    #     LEFT JOIN generos     g ON g.id_genero    = l.id_genero
    # """)
    # ─────────────────────────────────────────────────────────────

    cur.close()
    log.info("Migración a MongoDB completada.")


# ─────────────────────────────────────────────────────────────────────────────
# FASE E ▸ EXPORTAR EXCEL NORMALIZADO  [★ PARA EL ALUMNO]
# ─────────────────────────────────────────────────────────────────────────────

def exportar_excel_normalizado(conn):
    """
    Lee las tablas normalizadas de PostgreSQL y las exporta como hojas
    en un único archivo Excel: datos_normalizados.xlsx

    TODO: Alumno usa pd.read_sql() para cada tabla y pd.ExcelWriter
    para generar el archivo con múltiples hojas.

    Tablas sugeridas: libros, autores, editoriales, generos, sedes,
    inventario_sedes, usuarios, prestamos, detalle_prestamo.
    """
    log.info("=" * 60)
    log.info("FASE E ▸ Exportando datos normalizados a Excel")
    log.info("=" * 60)

    # ── TODO: Alumno implementa aquí ─────────────────────────────
    # Ejemplo:
    # output_path = Path(__file__).parent / "datos_normalizados.xlsx"
    # tablas = ["libros", "autores", "editoriales", "generos",
    #           "sedes", "inventario_sedes", "usuarios", "prestamos", "detalle_prestamo"]
    # with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
    #     for tabla in tablas:
    #         df = pd.read_sql(f"SELECT * FROM {tabla}", conn)
    #         df.to_excel(writer, sheet_name=tabla, index=False)
    # log.info("Excel exportado: %s", output_path)
    # ─────────────────────────────────────────────────────────────
    pass


# ─────────────────────────────────────────────────────────────────────────────
# REPORTE FINAL
# ─────────────────────────────────────────────────────────────────────────────

def generar_reporte(conn, mg_db, errores_calidad, grupos_fuzzy):
    log.info("=" * 60)
    log.info("FASE E ▸ Reporte Final")
    log.info("=" * 60)
    cur = conn.cursor()

    print("\n" + "=" * 60)
    print("  REPORTE FINAL DEL PIPELINE")
    print("=" * 60)

    print("\n── PostgreSQL ──────────────────────────────────────────")
    for t in ["libros", "autores", "editoriales", "generos",
              "sedes", "inventario_sedes", "usuarios", "prestamos", "detalle_prestamo"]:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t:<25}: {cur.fetchone()[0]:>5} registros")

    print("\n── MongoDB ─────────────────────────────────────────────")
    for col in ["libros", "sedes", "prestamos"]:
        try:
            n = mg_db[col].count_documents({})
        except Exception:
            n = 0
        print(f"  {col:<25}: {n:>5} documentos")

    print("\n── Calidad ─────────────────────────────────────────────")
    total_err = sum(len(v) for v in errores_calidad.values())
    print(f"  Errores detectados: {total_err}")
    for k, v in errores_calidad.items():
        print(f"    • {k}: {len(v)}")

    print("\n── Fuzzy Matching ───────────────────────────────────────")
    print(f"  Grupos de duplicados detectados: {len(grupos_fuzzy)}")
    for g in grupos_fuzzy[:5]:
        print(f"    • {g}")

    print("\n── Data Masking ─────────────────────────────────────────")
    print("  ✓ Correos anonimizados con SHA-256 en colección 'prestamos'")
    print(f"\n  Log completo: pipeline_reporte.log\n")
    cur.close()


# ─────────────────────────────────────────────────────────────────────────────
# PUNTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def main():
    log.info("PIPELINE ETL - BIBLIOTECA | Inicio")

    # Fase 0: Limpiar Excel
    df_bib, df_prest, df_prest_exp, df_inv = cargar_y_limpiar_excel()

    # Fase C: Fuzzy Matching (antes de insertar para registrar en log)
    grupos_fuzzy = detectar_duplicados_fuzzy(df_bib)

    # Conexiones
    conn = connect_postgres()
    mg_client, mg_db = connect_mongo()

    try:
        # Fase A: PostgreSQL
        crear_schema_postgres(conn)
        insertar_datos_postgres(conn, df_bib, df_prest, df_prest_exp, df_inv)

        # Fase B: Validación  [★ alumno completa]
        errores_calidad = validar_calidad(conn)

        # Fase D: MongoDB  [★ alumno completa]
        migrar_a_mongodb(conn, mg_db)

        # Fase E: Excel normalizado  [★ alumno completa]
        exportar_excel_normalizado(conn)

        # Reporte
        generar_reporte(conn, mg_db, errores_calidad, grupos_fuzzy)

    except Exception as exc:
        conn.rollback()
        log.error("Error en el pipeline: %s", exc, exc_info=True)
        raise
    finally:
        conn.close()
        mg_client.close()

    log.info("PIPELINE ETL - Finalizado exitosamente.")


if __name__ == "__main__":
    main()
