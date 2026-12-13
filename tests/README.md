# Pruebas — ms-plan-nutricional

Suite de pruebas del BC2 – Planificación Nutricional, en tres capas:

- **Unitarias** → `tests/unit/`, sin base de datos.
- **Integración** → `tests/integration/`, contra la API y PostgreSQL reales
  (ver [sección 8](#8-pruebas-de-integración)).
- **Contrato (Pact)** → `tests/contract/`, este servicio como provider de `app-paciente`
  (ver [sección 9](#9-contract-testing-con-pact)).

Los conteos vigentes los da `uv run pytest --collect-only -q` (y `-m integration` / `-m contract` por capa).
Las convenciones para escribir tests viven en las skills de `.claude/skills/`: `testing-plan-nutricional`
(unitarias), `integration-testing-plan-nutricional` y `contract-testing-plan-nutricional`. Este documento
explica cómo está montada la suite y remite a ellas para los patrones.

---

## 1. Qué se prueba y qué no

| Capa | Pruebas unitarias | Pruebas de integración |
|---|---|---|
| `domain/` | **Sí**, con objetos reales | Indirectamente, a través de la API |
| `application/use_cases/` | **Sí**, con los puertos doblados (`AsyncMock(spec=...)`) | Indirectamente, a través de la API |
| `infrastructure/` sin I/O: consumidor (M2/M3), manejadores, relay, reloj, auditoría, Consul, mapeo ORM, settings | **Sí**, sin red ni base | Inbox + efecto en una transacción (`test_consumidor_inbox.py`); outbox en la misma transacción que el plan (`test_outbox_planes.py`); relay con tope de intentos (`test_outbox_relay.py`); migraciones (`test_migraciones.py`) |
| `infrastructure/` — repositorios | No — requiere PostgreSQL | **Sí** — mapeo ORM ↔ dominio y `commit`/`rollback` |
| `presentation/` sin I/O: mappers, pipeline de errores, seguridad, límites, correlación, composición, lifespan | **Sí**, sin HTTP ni base | — |
| `presentation/` — cuerpos de endpoint | No — es la frontera HTTP | **Sí** — routers, `Depends` y errores en petición real |

**Cada capa se prueba con la herramienta que le corresponde.** Las reglas de negocio se verifican una sola
vez, en las unitarias; las de integración no las repiten, sino que comprueban el *cableado* entre capas, que
es justo lo que un mock oculta. Lo que decide la frontera no es la capa sino el **I/O**: un mapper es una
función pura y se prueba como tal aunque viva en `presentation/`; el cuerpo de un endpoint necesita una
petición real y una sesión, y por eso es integración.

---

## 2. Cómo ejecutar

```bash
uv sync                                                 # dependencias, incluido el grupo dev

uv run pytest -q                                        # toda la suite
uv run pytest tests/unit -q                             # solo unitarias
uv run pytest -m integration -v                         # solo integración
uv run pytest -m contract -v                            # solo contrato
uv run pytest tests/unit/domain/test_plan_nutricional.py -v   # un archivo
uv run pytest -k "duplicado" -v                         # filtrar por nombre
```

- **Las unitarias no necesitan PostgreSQL.** Si `uv run pytest tests/unit` pasa con la base apagada, los
  dobles aíslan bien el dominio de la infraestructura.
- **Las de integración necesitan la base migrada** (`uv run alembic upgrade head`), pero no rompen la suite
  si falta: con la base apagada o sin esquema se marcan `skipped`. `TEST_DATABASE_URL` tiene prioridad sobre
  `settings.database_url` para apuntar a otro servidor.
- Los tests no necesitan `.env`: fijan su propio secreto JWT en `tests/conftest.py`.

### Cobertura

```bash
# Medición OFICIAL: la capa unitaria, sin base de datos (umbral fail_under = 80)
uv run pytest tests/unit --cov --cov-report=term-missing \
    --cov-report=html:htmlcov-unit --cov-report=xml:coverage-unit.xml

# Suite completa (requiere PostgreSQL levantado)
uv run pytest --cov --cov-report=term-missing --cov-report=html:htmlcov
```

El HTML queda en `htmlcov-unit/index.html` (`open` en macOS, `xdg-open` en Linux, `Start-Process` en
Windows). Ver [sección 6](#6-cobertura).

---

## 3. Estructura

`tests/unit/` espeja `src/plan_nutricional/`: para cada módulo de producción hay un archivo de test en la
misma posición relativa. `tests/integration/` se organiza por flujo y `tests/contract/` por rol.

```
tests/
├── conftest.py                          # fixtures de las unitarias: builders y dobles de los puertos
├── unit/
│   ├── domain/
│   │   ├── test_eventos_plan_nutricional.py
│   │   ├── test_plan_dia.py
│   │   ├── test_plan_nutricional.py
│   │   ├── test_plantilla_plan.py
│   │   ├── test_receta.py
│   │   ├── test_receta_catalogo.py
│   │   ├── test_tiempo_comida.py
│   │   └── test_value_objects.py
│   ├── application/                     # uno por caso de uso + los de consultas
│   │   ├── test_actualizar_receta_catalogo.py
│   │   ├── test_agregar_plantilla_dia.py
│   │   ├── test_agregar_plantilla_receta.py
│   │   ├── test_agregar_plantilla_tiempo_comida.py
│   │   ├── test_agregar_receta.py
│   │   ├── test_agregar_receta_desde_catalogo.py
│   │   ├── test_agregar_tiempo_comida.py
│   │   ├── test_cambiar_estado_plan.py
│   │   ├── test_cambiar_estado_receta_catalogo.py
│   │   ├── test_catalogo_queries.py
│   │   ├── test_crear_plan.py
│   │   ├── test_crear_plan_desde_plantilla.py
│   │   ├── test_crear_plantilla.py
│   │   ├── test_crear_receta_catalogo.py
│   │   ├── test_eliminar_plantilla_dia.py
│   │   ├── test_eliminar_plantilla_receta.py
│   │   ├── test_eliminar_plantilla_tiempo_comida.py
│   │   ├── test_eliminar_receta.py
│   │   ├── test_eliminar_tiempo_comida.py
│   │   ├── test_modificar_recomendacion.py
│   │   ├── test_plantilla_queries.py
│   │   ├── test_queries.py
│   │   └── test_vaciar_dia.py
│   ├── infrastructure/                  # sin red ni base
│   │   ├── test_auditoria.py
│   │   ├── test_consumidor.py
│   │   ├── test_correlacion.py
│   │   ├── test_eventos_integracion.py
│   │   ├── test_manejadores.py
│   │   ├── test_mapeo_orm.py
│   │   ├── test_outbox_relay.py
│   │   ├── test_registro_consul.py
│   │   ├── test_reloj.py
│   │   └── test_settings.py
│   └── presentation/                    # solo lo que no hace I/O
│       ├── test_composicion_de_la_app.py    # routers, OpenAPI, inyección por puerto, engine
│       ├── test_correlacion_middleware.py
│       ├── test_documentacion.py
│       ├── test_exception_handlers.py       # excepción de dominio → (status, codigo); ninguna sin manejador
│       ├── test_lifespan.py
│       ├── test_limites.py
│       ├── test_mappers.py                  # funciones puras dominio → Pydantic
│       └── test_security.py
├── integration/                         # por flujo, no por capa (sección 8)
│   ├── conftest.py                      # motor, transacción reversible, cliente HTTP y paciente_asesorado
│   ├── datos/                           # esquema_volumen_2026_10.sql, esquema_volumen_2026_12.sql (test_migraciones)
│   ├── test_auditoria_api.py
│   ├── test_consumidor_inbox.py
│   ├── test_convenciones_del_entorno.py # guardián de las reglas (sección 7)
│   ├── test_correlacion_api.py
│   ├── test_errores_y_seguridad.py
│   ├── test_migraciones.py
│   ├── test_outbox_planes.py
│   ├── test_outbox_relay.py
│   ├── test_planes_api_flujo_correcto.py
│   ├── test_planes_api_flujo_incorrecto.py
│   └── test_respuestas_api.py
└── contract/                            # por rol (sección 9)
    ├── conftest.py                      # carpeta pacts/, contrato_limpio, mock_server
    ├── consumer/
    │   ├── cliente_planes.py            # cliente de "app-paciente"
    │   └── test_app_paciente_consume_planes.py
    ├── provider/
    │   ├── app_provider.py              # app real + provider states
    │   └── test_verificar_planes_provider.py
    └── test_convenciones_contrato.py    # guardián de las reglas (sección 9)
```

Fixtures de `tests/conftest.py` (unitarias):

- **Builders de dominio**: `construir_plan()` (por defecto 15 días, `ACTIVO`; admite `dias_duracion` y
  `estado`), `construir_plantilla()`, `necesidad`, `receta_catalogo`, `reloj_fijo`.
- **Dobles de los puertos**: `plan_repo_mock`, `catalogo_repo_mock`, `plantilla_repo_mock` y
  `asesoramiento_repo_mock` (por defecto el paciente tiene el asesoramiento habilitado, I-P8).

Las fixtures de integración están en la [sección 8.2](#82-cómo-se-montan-testsintegrationconftestpy).

---

## 4. Dobles de prueba

Los casos de uso reciben sus puertos por inyección (`CrearPlanUseCase(repo, asesoramientos)`,
`CrearPlanDesdePlantillaUseCase(plan_repo, plantilla_repo, catalogo_repo, asesoramientos)`…). En las unitarias
se doblan **siempre** con `AsyncMock(spec=<PuertoABC>)`: `spec=` hace que un método mal escrito falle en vez
de devolver otro mock. Se verifica con `assert_awaited_once_with` (nunca `assert_called_once_with`) y todo
camino de error cierra con `repo.guardar.assert_not_awaited()`: demuestra que falla *limpiamente*.

Patrón completo, cheatsheet y ejemplos de referencia: skill `testing-plan-nutricional` (§3 y §4).

---

## 5. Patrón AAA y nombres

`# Arrange` / `# Act` / `# Assert` (fusionados en `# Act / Assert` dentro de un `pytest.raises`), un
comportamiento por test y nombres en español `test_<accion>_<condicion>_<resultado_esperado>`, para que la
salida de pytest se lea como una especificación. Las variantes del mismo comportamiento se agrupan con
`@pytest.mark.parametrize`. Fechas fijas, nunca la fecha actual. Detalle: skill `testing-plan-nutricional` §2.

---

## 6. Cobertura

El umbral pide que **la capa unitaria** cubra al menos el 80 %. Hay dos mediciones y no son intercambiables:

- **Oficial: `tests/unit`**, sin base de datos (comando de la [sección 2](#cobertura)).
- **Suite completa**, con PostgreSQL: da más porque las pruebas de integración recorren los cuerpos de los
  repositorios y de los endpoints.

**Cableado frente a comportamiento.** La suite unitaria importa `presentation.api.main`, y ese import arrastra
routers, repositorios, ORM y esquemas: sus líneas de módulo (declaraciones de ruta, columnas, campos Pydantic)
se ejecutan al importar y cuentan como cubiertas. Eso es **cobertura de cableado**: prueba que el servicio se
ensambla (`test_composicion_de_la_app.py` lo afirma explícitamente), no que los repositorios guarden bien. Lo
que la capa unitaria no puede cubrir por definición —SQL de los repositorios, cuerpos de endpoint,
`get_db_session`, el `lifespan` con el servidor arrancado— solo lo prueban las de integración. Subir la
cobertura unitaria ahí exigiría doblar `AsyncSession` o levantar un cliente HTTP en `tests/unit/`, que las
convenciones prohíben.

**Umbral.** `pyproject.toml` fija `fail_under = 80` en `[tool.coverage.report]` y se aplica a cualquier
invocación con `--cov`: medir una subcarpeta suelta (`tests/unit/domain --cov`) falla aunque sus tests pasen,
porque el denominador sigue siendo el paquete entero. `infrastructure/` y `presentation/` no están excluidas.
`.coverage`, `htmlcov*/` y `coverage*.xml` no se versionan.

---

## 7. Cuando un test revela un bug

No se toca `src/` para hacerlo pasar: primero se fija el comportamiento actual con un test de caracterización
y se aplica el protocolo de incoherencias de `CLAUDE.md`. Cuando el usuario decide, el test se reescribe con
el comportamiento esperado, se ve en rojo y recién entonces se corrige el código.

### Entorno de pruebas para IA

| Capa | Subagente (*quién*) | Skill (*cómo*) | Guardián automático |
|---|---|---|---|
| Unitarias | `.claude/agents/test-writer.md` | `testing-plan-nutricional` | — |
| Integración | `.claude/agents/integration-test-writer.md` | `integration-testing-plan-nutricional` | `tests/integration/test_convenciones_del_entorno.py` |
| Contrato | `.claude/agents/pact-writer.md` | `contract-testing-plan-nutricional` | `tests/contract/test_convenciones_contrato.py` |

Cada agente consulta su skill, así el conocimiento vive en un solo sitio. Los alcances no se solapan: el
`test-writer` no toca `tests/integration/`, el `integration-test-writer` no toca `tests/unit/` ni
`tests/conftest.py`, y el `pact-writer` solo `tests/contract/` y `pacts/`.

El entorno está *validado*, no solo documentado, en tres niveles:

1. **El flujo del agente le obliga a demostrar su trabajo**: ejecutar la suite y reportar la salida real; el
   de integración y el de Pact además comparan el conteo de filas de la base antes y después.
2. **Prohibiciones explícitas**: ninguno modifica `src/` para hacer pasar un test, añade `# pragma: no cover`
   ni relaja un guardián; el de integración no toca la fixture `cliente`.
3. **Guardianes automáticos** por análisis estático, sin marcador `integration` ni base: protegen el
   repositorio aunque no haya Docker. `test_convenciones_del_entorno.py` comprueba que no haya dobles en
   integración, que nadie haga `TRUNCATE`/`DROP`/`CREATE DATABASE`, que el `conftest` conserve las piezas del
   aislamiento transaccional, que cada archivo lleve `pytestmark`, que los nombres describan el resultado
   esperado y que no se dependa de la fecha actual. Analiza **código, no prosa**: `codigo_efectivo()` quita
   docstrings y comentarios pero conserva las cadenas, porque un `TRUNCATE` dentro de `text("...")` sí se
   ejecuta.

---

## 8. Pruebas de integración

Recorren `HTTP → router → caso de uso → repositorio SQLAlchemy → PostgreSQL → HTTP` **sin dobles**. Ven lo
que un mock oculta: el mapeo dominio ↔ ORM, la traducción de excepciones a status y `codigo`
(`exception_handlers.py`) y el `commit`/`rollback` real. El único doble de la carpeta es el exchange falso de
`test_outbox_relay.py`, porque la suite no tiene broker propio.

### 8.1 Qué cubre cada archivo

| Archivo | Qué cubre |
|---|---|
| `test_planes_api_flujo_correcto.py` | Ciclo de vida completo del plan en un solo test largo (el estado sobrevive de una petición a otra), vaciar día, listados y aislamiento |
| `test_planes_api_flujo_incorrecto.py` | Cada regla violada da su status y `codigo` y no deja escritura; incluye I-P8: sin réplica, contrato cancelado, cancelación llegada antes que el contrato y desde plantilla |
| `test_errores_y_seguridad.py` | D2 (ninguna entrada da 500), 401/403, pertenencia (S4), 503 y `/health` (H2) |
| `test_respuestas_api.py` | A5: cada escritura responde 200 con el recurso igual que su GET |
| `test_auditoria_api.py` | D8: `fecha_creacion`/`fecha_modificacion` con `-04:00`; un hijo mueve la fecha de su raíz |
| `test_correlacion_api.py` | H3: `X-Correlation-Id` en respuestas y errores, y en la fila de outbox |
| `test_consumidor_inbox.py` | M3/M5: inbox y efecto en una sola transacción; contrato inválido directo a la DLQ |
| `test_outbox_planes.py` | M4: `POST /planes` deja el plan y una fila `plan_nutricional.creado` pendiente; un rechazo no deja fila |
| `test_outbox_relay.py` | Relay contra PostgreSQL: tope de intentos, broker caído y fallo único |
| `test_migraciones.py` | Alembic desde base vacía y desde volúmenes anteriores, en esquemas temporales dentro de una transacción revertida |

La regla del camino de error, versión integrada: en vez de `guardar.assert_not_awaited()`, un `GET` posterior
comprueba que el recurso quedó intacto, y eso sí prueba que el `rollback` funciona.

### 8.2 Cómo se montan (`tests/integration/conftest.py`)

**1. Una sola base, y no se ensucia.** Se usa `db_plan_nutricional`, la del docker-compose; no hay base de
prueba aparte. La app hace `commit()` al final de cada petición, así que el aislamiento se arma en dos fixtures:

- `fabrica_sesion` abre **una** conexión con una transacción externa y crea las sesiones con
  `join_transaction_mode="create_savepoint"`: el `commit()` de cada petición solo libera un SAVEPOINT. Al
  terminar el test hace `rollback()` de la transacción externa. Un test que la pide lee la base dentro de la
  misma transacción (por ejemplo, la tabla `outbox`).
- `cliente` es un `httpx.AsyncClient` con `ASGITransport` sobre la app real (sin uvicorn), autenticación
  activada y token de `admin` por defecto (`emitir_token`/`cabecera`).

Consecuencias: las peticiones de un test **se ven entre sí** (flujo end-to-end realista), y el `rollback()` de
una petición fallida revierte solo hasta su SAVEPOINT, como en producción. Como la base puede tener datos
previos, **ningún test asume que está vacía**: se comprueba pertenencia (`plan_id in ids`) y las consultas se
acotan a un `paciente_id` generado en el propio test. Los tests `test_aislamiento_paso_1_*` y
`test_aislamiento_paso_2_*` demuestran que nada sobrevive a un test.

**2. Un solo punto de inyección.** Cada router define su propio `_get_repo`, pero todos dependen de
`get_db_session`: `app.dependency_overrides[get_db_session] = _sesion_de_test` redirige toda la app a la
conexión de prueba. La sesión de test replica el contrato de producción (`commit` al salir, `rollback` ante
excepción).

**3. La precondición de I-P8.** Crear un plan exige un ASESORAMIENTO en la réplica `asesoramientos_habilitados`.
La fixture `paciente_asesorado` es una fábrica: `await paciente_asesorado()` ejecuta el manejador real de
`servicio.contratado` sobre `fabrica_sesion` (se revierte con el test) y devuelve el id de un paciente
habilitado; `await paciente_asesorado(paciente_id)` habilita uno concreto. Todo test que crea un plan la pide.

### 8.3 Cómo ejecutarlas

```bash
docker compose -f ms-plan-nutricional-docker-compose.yml up -d plan_nutricional_db
uv run alembic upgrade head
uv run pytest -m integration -v
```

Sin la base no falla nada: `comprobar_bd` hace `pytest.skip` y el guardián sigue corriendo.

**Comprobar que no ensucian la base** (el conteo es idéntico antes y después):

```bash
docker exec plan_nutricional_db psql -U postgres -d db_plan_nutricional -t -c "SELECT count(*) FROM planes_nutricionales;"
uv run pytest tests/integration -q
docker exec plan_nutricional_db psql -U postgres -d db_plan_nutricional -t -c "SELECT count(*) FROM planes_nutricionales;"
```

Patrón de un test, mapa de errores a HTTP y errores frecuentes: skill `integration-testing-plan-nutricional`.

### 8.4 Postman

El servicio no tiene colección propia. El flujo de plan nutricional contra el sistema levantado lo prueba la
colección común `NUR-TRICENTER-Defensa` del repositorio `ms-api-gateway`, a través del gateway.

---

## 9. Contract testing con Pact

Con [pact-python](https://github.com/pact-foundation/pact-python) v3. Una prueba de contrato comprueba que
**dos servicios siguen entendiéndose** (rutas, campos, tipos) sin desplegarlos juntos: el consumer escribe el
pact y el provider lo reproduce contra su API real.

```
app-paciente ────────────▶ ms-plan-nutricional     pacts/app-paciente-ms-plan-nutricional.json (verificado aquí)
  GET /planes/{id}            → 200 (plan con días, tiempos y recetas)
  GET /planes/paciente/{id}   → 200 (lista de planes)
  GET /planes/{id}            → 400 {codigo: PLAN_NO_ENCONTRADO, mensaje}
```

- `app-paciente` es un consumer simulado (la app del paciente, HU-18); su cliente es `ClientePlanes`
  (`tests/contract/consumer/cliente_planes.py`). Los cuerpos van en camelCase, como la API (A5).
- Este servicio no consume endpoints de otros: A4 prohíbe el HTTP síncrono entre servicios.

**Provider sin ensuciar la base.** `tests/contract/provider/app_provider.py` monta la app real dentro de una
app de verificación con una transacción externa sobre `db_plan_nutricional` (revertida al apagar uvicorn) y
la ruta `POST /_pact/provider-states`, que abre un SAVEPOINT y crea el plan con el repositorio real antes de
cada interacción y lo revierte después. La ruta de estados nunca aparece en `src/`.

```bash
docker compose -f ms-plan-nutricional-docker-compose.yml up -d plan_nutricional_db
uv run pytest tests/contract/consumer -v                       # 1. genera pacts/
uv run pytest tests/contract/provider -v                       # 2. verifica el contrato
uv run pytest tests/contract/test_convenciones_contrato.py -v  # 3. guardián (sin Docker)
```

**Prueba negativa.** Si el consumer pasa a esperar `estado_plan` en vez de `estado`, la verificación falla con
`$.estado_plan -> Actual map is missing the following keys: estado_plan`: es lo que el contract testing debe
detectar.

El guardián `test_convenciones_contrato.py` comprueba que cada pact tenga al menos 2 interacciones, que todas
tengan provider state y matchers, que los tests consumer usen el cliente real, que cada estado tenga handler,
que la app del provider solo aísle por rollback y que la ruta de estados no esté en `src/`.

Plantillas, matchers y problemas conocidos (`Missing request` en Windows, `match.date` con formato strftime,
`Decimal` como cadena): skill `contract-testing-plan-nutricional`.
