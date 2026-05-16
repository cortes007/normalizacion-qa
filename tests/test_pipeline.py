"""
=============================================================================
tests/test_pipeline.py  –  Pruebas Unitarias (pytest)
Taller Calidad de Software | Unisabaneta
=============================================================================
Ejecutar:
    pytest tests/ -v --tb=short

Cobertura:
    pytest tests/ --cov=main --cov-report=term-missing
=============================================================================
"""

import pytest
import hashlib
import sys
from pathlib import Path

# Permite importar main desde el directorio padre
sys.path.insert(0, str(Path(__file__).parent.parent))

from main import (
    limpiar_texto,
    normalizar_fecha,
    limpiar_cantidad,
    limpiar_correo,
    limpiar_estado,
    mask_correo,
)


# ─────────────────────────────────────────────────────────────────────────────
# limpiar_texto
# ─────────────────────────────────────────────────────────────────────────────

class TestLimpiarTexto:
    def test_espacios_extra(self):
        assert limpiar_texto("  gabriel  garcía   márquez  ") == "Gabriel García Márquez"

    def test_tabs(self):
        assert limpiar_texto("\tNovela\tClásica\t") == "Novela Clásica"

    def test_mayusculas_mixtas(self):
        assert limpiar_texto("CIEN AÑOS DE SOLEDAD") == "Cien Años De Soledad"

    def test_vacio_retorna_none(self):
        assert limpiar_texto("   ") is None

    def test_nan_retorna_none(self):
        assert limpiar_texto(float("nan")) is None

    def test_none_retorna_none(self):
        assert limpiar_texto(None) is None


# ─────────────────────────────────────────────────────────────────────────────
# normalizar_fecha
# ─────────────────────────────────────────────────────────────────────────────

class TestNormalizarFecha:
    def test_formato_dd_mm_yyyy(self):
        from datetime import date
        assert normalizar_fecha("15/06/2020") == date(2020, 6, 15)

    def test_formato_yyyy_mm_dd(self):
        from datetime import date
        assert normalizar_fecha("2020-06-15") == date(2020, 6, 15)

    def test_desconocida_retorna_none(self):
        assert normalizar_fecha("Desconocida") is None

    def test_na_retorna_none(self):
        assert normalizar_fecha("N/A") is None

    def test_sin_fecha_retorna_none(self):
        assert normalizar_fecha("Sin fecha") is None

    def test_vacio_retorna_none(self):
        assert normalizar_fecha("") is None

    def test_nan_retorna_none(self):
        assert normalizar_fecha(float("nan")) is None


# ─────────────────────────────────────────────────────────────────────────────
# limpiar_cantidad
# ─────────────────────────────────────────────────────────────────────────────

class TestLimpiarCantidad:
    def test_numero_valido(self):
        assert limpiar_cantidad("10") == 10

    def test_negativo_se_convierte_a_cero(self):
        assert limpiar_cantidad("-3") == 0

    def test_texto_diez(self):
        assert limpiar_cantidad("Diez") == 10

    def test_nulo_retorna_none(self):
        assert limpiar_cantidad(float("nan")) is None

    def test_float_se_trunca(self):
        assert limpiar_cantidad("7.9") == 7

    def test_texto_invalido_retorna_none(self):
        assert limpiar_cantidad("muchos") is None


# ─────────────────────────────────────────────────────────────────────────────
# limpiar_correo
# ─────────────────────────────────────────────────────────────────────────────

class TestLimpiarCorreo:
    def test_correo_valido(self):
        assert limpiar_correo("usuario@correo.com") == "usuario@correo.com"

    def test_corrige_at(self):
        assert limpiar_correo("usuario_at_correo.com") == "usuario@correo.com"

    def test_correo_invalido_retorna_none(self):
        assert limpiar_correo("no-es-un-correo") is None

    def test_nulo_retorna_none(self):
        assert limpiar_correo(float("nan")) is None

    def test_vacio_retorna_none(self):
        assert limpiar_correo("") is None

    def test_normaliza_a_minuscula(self):
        assert limpiar_correo("USUARIO@CORREO.COM") == "usuario@correo.com"


# ─────────────────────────────────────────────────────────────────────────────
# limpiar_estado
# ─────────────────────────────────────────────────────────────────────────────

class TestLimpiarEstado:
    def test_pendiente_valido(self):
        assert limpiar_estado("pendiente") == "pendiente"

    def test_devuelto_valido(self):
        assert limpiar_estado("devuelto") == "devuelto"

    def test_mayusculas_invalido(self):
        # La función no normaliza mayúsculas de estados inválidos → None
        assert limpiar_estado("DEVUELTO") is None

    def test_estado_raro_retorna_none(self):
        assert limpiar_estado("en_proceso") is None

    def test_nulo_retorna_none(self):
        assert limpiar_estado(float("nan")) is None


# ─────────────────────────────────────────────────────────────────────────────
# mask_correo (Data Masking)
# ─────────────────────────────────────────────────────────────────────────────

class TestMaskCorreo:
    def test_produce_sha256(self):
        correo = "usuario@correo.com"
        esperado = hashlib.sha256(correo.encode()).hexdigest()
        assert mask_correo(correo) == esperado

    def test_longitud_64_caracteres(self):
        resultado = mask_correo("test@test.com")
        assert len(resultado) == 64

    def test_nulo_retorna_none(self):
        assert mask_correo(None) is None

    def test_vacio_retorna_none(self):
        assert mask_correo("") is None

    def test_determinismo(self):
        """El mismo correo siempre produce el mismo hash."""
        assert mask_correo("a@b.com") == mask_correo("a@b.com")

    def test_correos_distintos_producen_hashes_distintos(self):
        assert mask_correo("a@b.com") != mask_correo("c@d.com")
