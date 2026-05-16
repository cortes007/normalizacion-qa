# Taller Evaluativo – Calidad de Software
**Unisabaneta | Manolo Pajaro Borras**

Pipeline ETL completo: limpieza de datos sucios → PostgreSQL (3FN) → MongoDB.

---

## Estructura del Proyecto

```
Taller_Calidad/
├── main.py                  ← Orquestador del pipeline (50% completado)
├── db_manager.py            ← Gestión de conexiones (Completado)
├── requirements.txt         ← Dependencias Python
├── Dockerfile               ← Imagen Docker del pipeline
├── docker-compose.yml       ← Orquestación de servicios
├── .env.example             ← Plantilla de variables de entorno
├── .gitignore
│
├── config/
│   ├── config_calidad.json  ← Reglas de validación (Completado)
│   └── mapping_mongo.json   ← Mapeo para migración a MongoDB (Guía)
│
├── sql/
│   └── schema_sucio.sql     ← Tablas legacy con anomalías intencionales
│
└── tests/
    └── test_pipeline.py     ← Pruebas unitarias (pytest)
```

---

## Fases del Pipeline

| Fase | Descripción | Estado |
|------|-------------|--------|
| **0** | Leer y limpiar el Excel sucio | ✅ Completado |
| **A** | Crear esquema 3FN e insertar en PostgreSQL | ✅ Completado |
| **B** | Validar calidad con `config_calidad.json` | ⭐ **Para el alumno** |
| **C** | Fuzzy Matching para detectar duplicados | ✅ Completado |
| **D** | Migrar a MongoDB con Data Masking (SHA-256) | ⭐ **Para el alumno** |
| **E** | Exportar Excel normalizado + reporte final | ⭐ **Para el alumno** |

---

## Ejecución con Docker (recomendado)

```bash
# 1. Copiar variables de entorno
cp .env.example .env

# 2. Copiar el Excel al directorio del proyecto
cp /ruta/al/Gestion_Biblioteca_Datos_Sucios_Para_Limpiar.xlsx .

# 3. Levantar todo
docker compose up --build
```

---

## Ejecución Local

```bash
# 1. Instalar dependencias
pip install -r requirements.txt

# 2. Configurar variables de entorno (o editar PG_CONFIG en main.py)
cp .env.example .env

# 3. Ejecutar pipeline
python main.py
```

---

## Pruebas Unitarias

```bash
# Ejecutar tests
pytest tests/ -v

# Con reporte de cobertura (objetivo: ≥ 80%)
pytest tests/ --cov=main --cov-report=term-missing

# Análisis estático de código
pylint main.py db_manager.py
flake8 main.py db_manager.py
```

---

## Lo que deben completar los alumnos

### Fase B – Validación de Calidad (`main.py → validar_calidad`)
- Leer `config/config_calidad.json`.
- Validar correos con expresión regular.
- Validar rangos numéricos (calificaciones 1-5).
- Detectar valores prohibidos en comentarios.

### Fase D – Migración a MongoDB (`main.py → migrar_a_mongodb`)
- Leer `config/mapping_mongo.json`.
- Construir documentos con datos embebidos (libros, sedes, préstamos).
- Aplicar `mask_correo()` (SHA-256) antes de insertar en MongoDB.

### Fase E – Excel Normalizado (`main.py → exportar_excel_normalizado`)
- Usar `pd.read_sql()` para leer cada tabla de PostgreSQL.
- Generar `datos_normalizados.xlsx` con una hoja por tabla usando `pd.ExcelWriter`.

---

## Entregables (Git)

- [ ] Código fuente completo con las fases B, D y E implementadas.
- [ ] `pipeline_reporte.log` con la ejecución exitosa.
- [ ] `datos_normalizados.xlsx` con la data limpia.
- [ ] Reporte/informe del proceso realizado.
- [ ] Capturas de los datos en PostgreSQL y MongoDB.
# normalizacion-qa
