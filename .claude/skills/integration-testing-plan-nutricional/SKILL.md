---
name: integration-testing-plan-nutricional
description: Convenciones de pruebas de integración de ms-plan-nutricional — cliente httpx sobre la app FastAPI real, aislamiento por transacción reversible sobre PostgreSQL, mapeo de errores de dominio a HTTP y respuestas A5 (200 con JSON, camelCase). Úsala al escribir, revisar o depurar cualquier test de tests/integration/.
---

# Convenciones de pruebas de integración — ms-plan-nutricional

Complemento de la skill `testing-plan-nutricional`, que cubre las **unitarias**.
Aquí solo se trata `tests/integration/`.

## 1. Qué es una prueba de integración en este proyecto

Recorre el camino completo, **sin ningún doble de prueba**:

```
HTTP → router → caso de uso → repositorio SQLAlchemy → PostgreSQL → HTTP
```

|  | Unitaria (`tests/unit/`) | Integración (`tests/integration/`) |
|---|---|---|
| Dobles | `AsyncMock(spec=Puerto)` | **ninguno** |
| Base de datos | no se usa | PostgreSQL real |
| Entrada | el caso de uso, en Python | una petición HTTP |
| Qué demuestra | la **regla de negocio** es correcta | el **cableado** entre capas funciona |

**Regla para decidir dónde va un test:** si prueba una regla de negocio, va en
`tests/unit/` con mocks. Si prueba el cableado —que el ORM persiste bien, que un
error de dominio sale como 409, que el `rollback` funciona—, va aquí.

**Nunca repitas aquí una regla de negocio ya cubierta en unitarias.** Sería más
lenta y no aportaría nada. Estas pruebas existen para ver lo que un mock oculta:

1. El **mapeo dominio ↔ ORM** (`plan_repository_impl.py` guarda y reconstruye la
   jerarquía plan → día → tiempo de comida → receta).
2. La **traducción de errores** (`exception_handlers.py` → status HTTP + cuerpo
   `{codigo, mensaje}`, D2).
3. El **`commit` y el `rollback`** de `get_db_session`.
4. La **seguridad**: el cliente manda por defecto un token de `admin`
   (`emitir_token`/`cabecera` en `conftest.py`); la autenticación está activada.

El único doble admitido en la carpeta es el exchange falso de
`test_outbox_relay.py`: la suite no tiene broker propio.

## 2. El aislamiento — lo más importante de este módulo

**Se usa `db_plan_nutricional`, la misma base de desarrollo, y no se ensucia.**
No hay base de prueba aparte, no hay `TRUNCATE`, no hay `CREATE DATABASE`.

El problema: la app hace `commit()` al final de cada petición. Si ese commit
llegara a la base, cada test dejaría filas sueltas. La solución, en la fixture
`fabrica_sesion` de `tests/integration/conftest.py` (que `cliente` usa para la app):

```python
conexion = await motor_test.connect()
transaccion = await conexion.begin()               # 1. transacción externa

fabrica_sesion = async_sessionmaker(
    bind=conexion,
    join_transaction_mode="create_savepoint",      # 2. el commit() de la app
    expire_on_commit=False,                        #    solo libera un SAVEPOINT
)
...
await transaccion.rollback()                       # 3. se deshace todo
```

Un test que pide `fabrica_sesion` además de `cliente` lee la base dentro de la
misma transacción (por ejemplo, la tabla `outbox`) y ve lo que escribieron las
peticiones sin que nada se confirme.

Consecuencias que hay que tener presentes al escribir tests:

- Las peticiones **sí se ven entre sí** (comparten transacción). Por eso un flujo
  end-to-end de varias peticiones es realista.
- El `rollback()` de una petición fallida revierte solo hasta su SAVEPOINT, no lo
  anterior — igual que en producción. Por eso el flujo incorrecto puede comprobar
  que un error no borró lo que ya estaba guardado.
- **Ningún test puede asumir que la base está vacía.** Comprueba pertenencia
  (`plan_id in ids`), nunca igualdad de listados completos, y acota las consultas
  a un `paciente_id` generado con `uuid4()` dentro del propio test.

> **Prohibido:** añadir `TRUNCATE`, `DELETE`, `DROP` o cualquier escritura fuera
> de esa transacción; crear una base de datos aparte; o commitear con un motor
> distinto del de la fixture. Rompe la garantía de que la suite no ensucia nada.

## 3. Patrón de un test

Mismo AAA y mismo naming en español que las unitarias. Los archivos llevan
`pytestmark = pytest.mark.integration` y los tests reciben la fixture `cliente`
(un `httpx.AsyncClient` sobre la app FastAPI real vía `ASGITransport`).

**Crear un plan exige un ASESORAMIENTO (I-P8).** Sin él, `POST /planes` responde
400 `ASESORAMIENTO_NO_HABILITADO`. Todo test que crea un plan pide la fixture
`paciente_asesorado`: `await paciente_asesorado()` ejecuta el manejador real de
`servicio.contratado` en la transacción del test y devuelve el id (texto) de un
paciente habilitado; `await paciente_asesorado(paciente_id)` habilita uno concreto.

```python
async def test_agregar_tiempo_comida_duplicado_devuelve_409_y_no_lo_persiste(cliente, paciente_asesorado):
    # Arrange — el plan nace con sus 15 días (I-P)
    plan_id = (await cliente.post("/planes", json=cuerpo_plan(await paciente_asesorado()))).json()["id"]
    await cliente.post(f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "DESAYUNO"})

    # Act
    respuesta = await cliente.post(f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "DESAYUNO"})

    # Assert
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "TIEMPO_COMIDA_DUPLICADO"

    # El equivalente integrado de `guardar.assert_not_awaited()`
    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert len(plan["dias"][0]["tiemposComida"]) == 1
```

Dos reglas propias de esta carpeta:

1. **Verifica siempre el `codigo`, no solo el status.** Es el contrato que
   documenta el README y lo que produce `exception_handlers.py`. Un test que solo
   mira el 409 no distingue `TIEMPO_COMIDA_DUPLICADO` de `PLAN_NO_MODIFICABLE`.
2. **Todo camino de error termina releyendo el recurso** para comprobar que no se
   escribió nada. Es lo que en unitarias hace
   `plan_repo_mock.guardar.assert_not_awaited()`, pero aquí prueba de verdad que
   el `rollback` funciona.

Todo éxito es **200 con cuerpo JSON** (A5, nunca 201 ni 204): las creaciones y
las escrituras devuelven el agregado padre (plan, receta de catálogo o plantilla)
igual que su GET, y `test_respuestas_api.py` lo compara. Aun así, el estado
resultante se verifica con un `GET` posterior: obliga a comprobar lo que quedó en
la base, no solo lo que devolvió el handler.

Los cuerpos HTTP van en **camelCase** de entrada y de salida (`pacienteId`,
`fechaInicio`, `tiemposComida`, `recetaCatalogoId`…). Un cuerpo en snake_case se
rechaza con 400 `SOLICITUD_INVALIDA`. Los parámetros de ruta y de query no cambian.

## 4. Dónde va cada cosa

| Archivo | Contenido |
|---|---|
| `tests/integration/conftest.py` | `url_bd`, `comprobar_bd`, `motor_test`, `fabrica_sesion`, `cliente`, `paciente_asesorado`; helpers `emitir_token`, `cabecera` |
| `tests/integration/test_planes_api_flujo_correcto.py` | camino feliz + helper `cuerpo_plan(paciente_id)` |
| `tests/integration/test_planes_api_flujo_incorrecto.py` | 400 / 409 (incluido I-P8) + helper `_crear_plan(cliente, paciente_asesorado)` |
| `tests/integration/test_errores_y_seguridad.py` | D2 (ningún 500), 401/403, pertenencia, 503 y `/health` |
| `tests/integration/test_respuestas_api.py` | A5: cada escritura responde 200 con el recurso igual que su GET |
| `tests/integration/test_auditoria_api.py` | D8: fechas de auditoría con `-04:00` |
| `tests/integration/test_correlacion_api.py` | H3: `X-Correlation-Id` en respuestas, errores y outbox |
| `tests/integration/test_consumidor_inbox.py` | M5: inbox y efecto en una sola transacción (define su propia `fabrica_sesion`) |
| `tests/integration/test_outbox_planes.py` | M4: el plan y su fila de outbox en la misma transacción |
| `tests/integration/test_outbox_relay.py` | Relay del outbox con exchange falso: tope de intentos, broker caído |
| `tests/integration/test_migraciones.py` | Alembic sobre esquemas temporales en una transacción revertida |
| `tests/integration/test_convenciones_del_entorno.py` | guardián automático de estas reglas |

Las fixtures de `tests/conftest.py` (builders de dominio y `AsyncMock`) **no se
usan aquí**: son mundos separados. Si `cuerpo_plan()` te sirve, impórtalo desde
`tests.integration.test_planes_api_flujo_correcto`.

## 5. Mapa de errores del dominio a HTTP

Lo produce `presentation/api/exception_handlers.py`. Al escribir un test de
camino incorrecto, este es el contrato a verificar:

Todo cuerpo de error es `{"codigo": "...", "mensaje": "..."}` (D2). No hay 422.

| Situación | Status | `codigo` |
|---|---|---|
| `*NoEncontrado*` / `*NoEncontrada*` (D2: un id que no existe es 400) | 400 | `PLAN_NO_ENCONTRADO`, `DIA_NO_ENCONTRADO`, … |
| UUID mal formado en ruta o query · `paciente_id` en ceros | 400 | `ID_INVALIDO` |
| `PlanNoModificableError` | 409 | `PLAN_NO_MODIFICABLE` |
| `TransicionEstadoInvalidaError` | 409 | `TRANSICION_ESTADO_INVALIDA` |
| `*Duplicado*` / `*Duplicada*` | 409 | `TIEMPO_COMIDA_DUPLICADO`, `RECETA_DUPLICADA`, `RECETA_CATALOGO_DUPLICADA`, `PLANTILLA_DUPLICADA` |
| `RecetaCatalogoInactivaError` | 409 | `RECETA_CATALOGO_INACTIVA` |
| `*FueraDeDuracion*` · fecha de inicio fuera de rango | 400 | `DIA_FUERA_DE_DURACION`, `PLANTILLA_DIA_FUERA_DE_DURACION`, `FECHA_INICIO_FUERA_DE_RANGO` |
| Paciente sin ASESORAMIENTO activo al crear un plan (I-P8) | 400 | `ASESORAMIENTO_NO_HABILITADO` |
| Cualquier otro `ValueError` de dominio | 400 | `VALOR_INVALIDO` (mensaje fijo) |
| Cuerpo o parámetro inválido (Pydantic) | 400 | `SOLICITUD_INVALIDA` |
| Valor que la base rechaza (SQLSTATE 22, p. ej. carácter NUL) | 400 | `DATO_FUERA_DE_RANGO` |
| Sin token / rol o recurso ajeno | 401 / 403 | `NO_AUTENTICADO` / `ACCESO_DENEGADO` (mensaje fijo) |
| Path inexistente (también con barra final) | 404 | `RECURSO_NO_ENCONTRADO` |
| Cuerpo > 1 MiB / cuerpo que no es JSON | 413 / 415 | `SOLICITUD_DEMASIADO_GRANDE` / `TIPO_DE_CONTENIDO_NO_SOPORTADO` |
| Violación de integridad | 409 | `CONFLICTO_DE_DATOS` |

Los mensajes genéricos son los de `presentation/api/errores_genericos.py` (D2.1).
El mensaje de un 400 de validación nombra el campo **en camelCase** y nunca
incluye el texto de Pydantic, así que se comprueba así:

```python
assert respuesta.json() == {
    "codigo": "SOLICITUD_INVALIDA",
    "mensaje": "El campo 'pacienteId' no tiene un valor válido.",
}
```

## 6. Comandos

```powershell
# Levantar y migrar la base (una vez)
docker compose -f ms-plan-nutricional-docker-compose.yml up -d plan_nutricional_db
uv run alembic upgrade head

# Solo integración
uv run pytest tests/integration -v

# Por marcador, desde cualquier ruta
uv run pytest -m integration

# Toda la suite
uv run pytest
```

Sin PostgreSQL levantado (o sin migrar), `comprobar_bd` hace `pytest.skip` y la
suite reporta las de integración como `skipped`. **Nunca hagas que una prueba de integración rompa la
suite de quien no tiene Docker arriba.**

### El guardián del entorno

`tests/integration/test_convenciones_del_entorno.py` comprueba automáticamente
las reglas de esta skill: que no haya mocks, que nadie borre datos, que el
`conftest` conserve el aislamiento transaccional, que los nombres sean
descriptivos.

```powershell
uv run pytest tests/integration/test_convenciones_del_entorno.py -v
```

No lleva el marcador `integration` y no toca la base: es análisis estático, así
que protege el repositorio incluso sin Docker. **Nunca lo relajes para que pase
un test tuyo**: si te estorba, es que estás rompiendo una regla.

### Verificar que la suite no ensucia la base

Es la comprobación que valida todo el montaje. Debe dar el mismo número antes y
después:

```powershell
docker exec plan_nutricional_db psql -U postgres -d db_plan_nutricional -t -c "SELECT count(*) FROM planes_nutricionales;"
uv run pytest tests/integration -q
docker exec plan_nutricional_db psql -U postgres -d db_plan_nutricional -t -c "SELECT count(*) FROM planes_nutricionales;"
```

## 7. Postman

El servicio no tiene colección propia. El flujo contra el sistema levantado lo
cubre la colección común `NUR-TRICENTER-Defensa` del repositorio `ms-api-gateway`,
a través del gateway; queda fuera del alcance de esta skill.

## 8. Errores frecuentes

- **Meter un mock** → si aparece un `AsyncMock`, no es una prueba de integración.
  Cámbiala de carpeta o quita el mock.
- **Asumir la base vacía** (`assert respuesta.json() == []` sobre `GET /planes`)
  → falla en cuanto alguien tenga datos de desarrollo. Acota por `paciente_id`.
- **Añadir `TRUNCATE` "para limpiar"** → rompe la garantía del entorno y borra
  datos reales del compañero. El rollback ya limpia.
- **Verificar solo el status** y no el `codigo` → deja pasar el error
  equivocado con el mismo status.
- **Esperar 201 o 204** → todo `POST`/`PATCH`/`DELETE` exitoso responde 200 con
  el recurso como su GET; compruébalo y verifica además con un `GET`.
- **Mandar el cuerpo en snake_case** → responde 400 `SOLICITUD_INVALIDA`; los
  cuerpos HTTP van en camelCase.
- **Reutilizar el `engine` de `database.py`** → es el de la app, con su propio
  pool. Usa la fixture `motor_test`.
- **`TestClient` síncrono** → el proyecto es async: `httpx.AsyncClient` con
  `ASGITransport`.
