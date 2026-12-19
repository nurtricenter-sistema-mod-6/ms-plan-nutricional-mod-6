"""Cliente HTTP de `app-paciente`, el consumer simulado de ms-plan-nutricional.

Representa la app móvil del paciente (HU-18: "consultar mi plan actual"). En un
sistema real viviría en el repositorio de la app; aquí se incluye para que el
contrato se genere a partir de **código cliente real**, no de una petición
escrita a mano en el test.
"""

from uuid import UUID

import httpx


class PlanNoEncontrado(Exception):
    """ms-plan-nutricional respondió 400 `PLAN_NO_ENCONTRADO` (D2: el 404 es solo para un path)."""


def _no_encontrado(respuesta: httpx.Response) -> bool:
    return (
        respuesta.status_code == 400
        and respuesta.json().get("codigo") == "PLAN_NO_ENCONTRADO"
    )


class ClientePlanes:
    def __init__(self, base_url: str, token: str) -> None:
        self._base_url = str(base_url).rstrip("/")
        # S2: ms-plan-nutricional exige el JWT del api-gateway en todos los endpoints.
        self._cabeceras = {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
        }

    async def obtener_plan(self, plan_id: UUID) -> dict:
        async with httpx.AsyncClient(base_url=self._base_url) as client:
            respuesta = await client.get(f"/planes/{plan_id}", headers=self._cabeceras)
        if _no_encontrado(respuesta):
            raise PlanNoEncontrado(str(plan_id))
        respuesta.raise_for_status()
        return respuesta.json()

    async def obtener_planes_paciente(self, paciente_id: UUID) -> list[dict]:
        async with httpx.AsyncClient(base_url=self._base_url) as client:
            respuesta = await client.get(
                f"/planes/paciente/{paciente_id}", headers=self._cabeceras
            )
        respuesta.raise_for_status()
        return respuesta.json()
