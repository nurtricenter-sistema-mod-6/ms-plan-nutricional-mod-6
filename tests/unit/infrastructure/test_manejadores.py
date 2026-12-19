"""Reglas de los manejadores que no necesitan persistencia.

Los casos que violan el contrato (D6/M3) se prueban sin sesión: el manejador debe
rechazar el payload con `ValueError` antes de tocar la base, y el consumidor lo manda a la DLQ.
"""

import pytest

from plan_nutricional.infrastructure.messaging.consumidor import uuid_requerido
from plan_nutricional.infrastructure.messaging.manejadores import (
    MANEJADORES,
    contrato_cancelado,
    servicio_contratado,
)

_NIL = "00000000-0000-0000-0000-000000000000"
_CONTRATO = "8a7c1f2e-3b4d-4e5f-9a0b-1c2d3e4f5a6b"
_PACIENTE = "1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5e"


def _servicio_contratado(**cambios) -> dict:
    payload = {
        "contratoId": _CONTRATO,
        "pacienteId": _PACIENTE,
        "tipoServicio": "ASESORAMIENTO",
        "fechaInicio": "2026-01-01",
    }
    payload.update(cambios)
    return {clave: valor for clave, valor in payload.items() if valor is not None}


def test_el_servicio_escucha_los_eventos_de_contratos_acordados_por_el_grupo():
    # Act / Assert
    assert set(MANEJADORES) == {"servicio.contratado", "contrato.cancelado"}


async def test_servicio_contratado_que_no_es_asesoramiento_se_ignora():
    # Arrange — sin sesión: si intentara persistir, el test fallaría
    payload = {"contratoId": "c1", "pacienteId": "p1", "tipoServicio": "CATERING"}

    # Act / Assert
    await servicio_contratado(None, payload)


async def test_servicio_contratado_con_contrato_id_en_ceros_lanza_error_de_contrato():
    # Arrange
    payload = _servicio_contratado(contratoId=_NIL)

    # Act / Assert
    with pytest.raises(ValueError, match="contratoId"):
        await servicio_contratado(None, payload)


async def test_servicio_contratado_con_paciente_id_en_ceros_lanza_error_de_contrato():
    # Arrange
    payload = _servicio_contratado(pacienteId=_NIL)

    # Act / Assert
    with pytest.raises(ValueError, match="pacienteId"):
        await servicio_contratado(None, payload)


async def test_servicio_contratado_sin_fecha_inicio_lanza_error_de_contrato():
    # Arrange
    payload = _servicio_contratado(fechaInicio=None)

    # Act / Assert
    with pytest.raises(ValueError, match="fechaInicio"):
        await servicio_contratado(None, payload)


async def test_servicio_contratado_con_fecha_inicio_vacia_lanza_error_de_contrato():
    # Arrange
    payload = _servicio_contratado(fechaInicio="")

    # Act / Assert
    with pytest.raises(ValueError, match="fechaInicio"):
        await servicio_contratado(None, payload)


async def test_servicio_contratado_en_snake_case_con_contrato_id_en_ceros_lanza_error_de_contrato():
    # Arrange — M7: el productor Python publicaría snake_case
    payload = {
        "contrato_id": _NIL,
        "paciente_id": _PACIENTE,
        "tipo_servicio": "ASESORAMIENTO",
        "fecha_inicio": "2026-01-01",
    }

    # Act / Assert
    with pytest.raises(ValueError, match="contratoId"):
        await servicio_contratado(None, payload)


async def test_contrato_cancelado_con_contrato_id_en_ceros_lanza_error_de_contrato():
    # Arrange
    payload = {"contratoId": _NIL, "pacienteId": _PACIENTE}

    # Act / Assert
    with pytest.raises(ValueError, match="contratoId"):
        await contrato_cancelado(None, payload)


async def test_contrato_cancelado_de_asesoramiento_con_paciente_id_en_ceros_lanza_error_de_contrato():
    # Arrange — la cancelación de un ASESORAMIENTO puede dejar una marca: necesita el paciente (D6)
    payload = {
        "contratoId": _PACIENTE,
        "pacienteId": _NIL,
        "tipoServicio": "ASESORAMIENTO",
    }

    # Act / Assert
    with pytest.raises(ValueError, match="pacienteId"):
        await contrato_cancelado(None, payload)


async def test_contrato_cancelado_en_snake_case_con_contrato_id_en_ceros_lanza_error_de_contrato():
    # Arrange
    payload = {"contrato_id": _NIL, "paciente_id": _PACIENTE}

    # Act / Assert
    with pytest.raises(ValueError, match="contratoId"):
        await contrato_cancelado(None, payload)


def test_uuid_requerido_lee_camel_case_y_snake_case():
    # Act
    desde_camel = uuid_requerido({"contratoId": _CONTRATO}, "contratoId", "contrato_id")
    desde_snake = uuid_requerido(
        {"contrato_id": _CONTRATO}, "contratoId", "contrato_id"
    )

    # Assert
    assert str(desde_camel) == _CONTRATO
    assert desde_snake == desde_camel


@pytest.mark.parametrize("valor", [None, "", "no-es-un-uuid", 123, _NIL])
def test_uuid_requerido_con_valor_ausente_mal_formado_o_en_ceros_lanza_value_error(
    valor,
):
    # Arrange
    payload = {} if valor is None else {"contratoId": valor}

    # Act / Assert
    with pytest.raises(ValueError, match="contratoId"):
        uuid_requerido(payload, "contratoId", "contrato_id")
