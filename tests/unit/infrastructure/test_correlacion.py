"""Contexto de correlación (H3): validación del id, contexto por tarea y filtro de logging."""

import logging

import pytest

from plan_nutricional.infrastructure.correlacion import (
    FiltroDeCorrelacion,
    actual,
    configurar_logging,
    es_valido,
    establecer,
    nuevo,
    valido_o_nuevo,
)


@pytest.mark.parametrize(
    "valor", ["abc", "A.b_c-9", "x" * 64, "0f8fad5bd9cb469fa16570867728950e"]
)
def test_es_valido_acepta_letras_digitos_punto_guion_y_guion_bajo_hasta_64(valor):
    # Act / Assert
    assert es_valido(valor) is True


@pytest.mark.parametrize(
    "valor", [None, "", "con espacio", "x" * 65, "abc\n", "ñandú", "a/b", 123]
)
def test_es_valido_rechaza_vacio_largo_espacios_y_otros_caracteres(valor):
    # Act / Assert
    assert es_valido(valor) is False


def test_nuevo_genera_un_uuid4_en_hexadecimal_valido():
    # Act
    identificador = nuevo()

    # Assert
    assert len(identificador) == 32
    assert es_valido(identificador)
    assert identificador != nuevo()


def test_valido_o_nuevo_conserva_un_id_valido():
    # Act / Assert
    assert valido_o_nuevo("pedido-42") == "pedido-42"


def test_valido_o_nuevo_reemplaza_un_id_invalido_por_uno_nuevo():
    # Act
    identificador = valido_o_nuevo("no vale")

    # Assert
    assert identificador != "no vale"
    assert es_valido(identificador)


def test_sin_contexto_actual_es_none():
    # Act / Assert
    assert actual() is None


def test_establecer_fija_el_id_dentro_del_bloque():
    # Act
    with establecer("dentro"):
        dentro = actual()

    # Assert
    assert dentro == "dentro"


def test_establecer_restaura_el_valor_anterior_al_salir():
    # Arrange
    with establecer("externo"):
        # Act
        with establecer("interno"):
            pass

        # Assert
        assert actual() == "externo"
    assert actual() is None


def test_establecer_restaura_el_valor_anterior_aunque_el_bloque_falle():
    # Act
    with pytest.raises(RuntimeError), establecer("falla"):
        raise RuntimeError("x")

    # Assert
    assert actual() is None


def _registro() -> logging.LogRecord:
    return logging.LogRecord("prueba", logging.INFO, __file__, 1, "mensaje", None, None)


def test_filtro_pone_el_id_del_contexto_en_el_registro():
    # Arrange
    registro = _registro()

    # Act
    with establecer("id-del-log"):
        conservar = FiltroDeCorrelacion().filter(registro)

    # Assert
    assert conservar is True
    assert registro.correlation_id == "id-del-log"


def test_filtro_sin_contexto_pone_un_guion():
    # Arrange
    registro = _registro()

    # Act
    FiltroDeCorrelacion().filter(registro)

    # Assert
    assert registro.correlation_id == "-"


def test_configurar_logging_instala_el_filtro_en_los_handlers_del_logger_raiz():
    # Arrange
    raiz = logging.getLogger()
    handler = logging.StreamHandler()
    raiz.addHandler(handler)
    try:
        # Act
        configurar_logging("INFO")

        # Assert
        assert any(
            isinstance(filtro, FiltroDeCorrelacion) for filtro in handler.filters
        )
    finally:
        raiz.removeHandler(handler)
