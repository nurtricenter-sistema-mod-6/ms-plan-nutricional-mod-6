# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Qué es esto

`ms-plan-nutricional` — microservicio del BC2 (Planificación Nutricional) del sistema NUR-TRICENTER. FastAPI + SQLAlchemy async + PostgreSQL, Python >= 3.12, gestionado con **uv** (no pip, no poetry).

La documentación del proyecto está en español y los nombres de test también. Mantén ese idioma.

## Comandos

```bash
uv sync                                              # instalar (incluye grupo dev)

docker compose -f ms-plan-nutricional-docker-compose.yml up -d   # solo la BD
uv run fastapi dev main.py                           # API en el host → :8000, docs en /docs

uv run pytest -q                                     # suite completa
uv run pytest tests/unit -q                          # unitarias (no necesitan BD)
uv run pytest -m integration -v                      # integración (necesita BD)
uv run pytest tests/unit/domain/test_plan_nutricional.py::test_X -v   # un test
uv run pytest -k "duplicado" -v                      # filtrar por nombre
```

Cobertura — hay **dos** mediciones y no son intercambiables:

```bash
# OFICIAL (requisito del taller, >= 80 %): capa unitaria, sin BD. Da ~82 %.
uv run pytest tests/unit --cov --cov-report=term-missing \
    --cov-report=html:htmlcov-unit --cov-report=xml:coverage-unit.xml

# Suite completa con PostgreSQL levantado. Da ~89 %.
uv run pytest --cov --cov-report=term-missing --cov-report=html:htmlcov
```

No hay linter ni formateador configurados.

## Trampas del entorno

- **La BD escucha en el puerto 5434**, no en el 5432 — se eligió para no chocar con otros microservicios del diplomado. El default de `Settings.database_url` ya lo refleja.
- **La API está dockerizada** (`plan_nutricional_api`, puerto 8010, `AUTH_HABILITADA=true`) y necesita la red `nurtricenter_net`, que crea el compose de `../../ms-api-gateway` (Consul + RabbitMQ + gateway). En el host (`uv run fastapi dev main.py`) Consul y RabbitMQ quedan desactivados por defecto (los activan `CONSUL_URL` y `RABBITMQ_URL`), pero la **autenticación está activada por defecto** (REGLAS S2): apagarla exige `AUTH_HABILITADA=false`, solo en desarrollo. Con rol `paciente`, la pertenencia se comprueba con el claim `paciente_id` (S4).
- **Mensajería**: cada `guardar()` del repo de planes inserta en `outbox` los eventos del agregado (misma sesión). Una BD creada antes necesita `migraciones/001_mensajeria.sql` y `migraciones/002_auditoria.sql` una vez (ambos aditivos).
- **Dead letters**: la cola `ms-plan-nutricional.eventos` se declara con DLX `nurtricenter.events.dlx` y `.dlq`. Si ya existía sin argumentos, hay que borrarla una vez (PRECONDITION_FAILED).
- **FastAPI < 0.121**: el commit de `get_db_session` corre después de enviar la respuesta. Por eso los repositorios hacen `flush()` dentro de `guardar()`: así un error de la base es un 400/409 y no un 2xx falso.
- **Cobertura en 0 %** → falta la instalación editable: `uv sync`.
- **`fail_under = 80` aplica a cualquier invocación con `--cov`**, así que medir una subcarpeta suelta (`tests/unit/domain --cov`) falla aunque sus tests pasen: el denominador sigue siendo el paquete entero. La medición oficial es `tests/unit` completo.
- **`htmlcov-unit/` y `coverage-unit.xml` no se versionan** (el `.gitignore` de la raíz ignora `htmlcov*/` y `coverage*.xml`): se regeneran localmente con el comando de arriba.

## Arquitectura

Clean Architecture + DDD + CQRS ligero. Dependencias hacia adentro: `presentation → application → domain`. El dominio es Python puro, sin FastAPI ni SQLAlchemy.

```
src/plan_nutricional/
├── domain/          model/ (3 Aggregate Roots + entidades + VOs + enums), exceptions/, repositories/ (puertos ABC)
├── application/     commands/ y queries/ (dataclasses frozen), use_cases/ (una clase por caso de uso)
├── infrastructure/  persistence/ (ORM + impl. de los 3 repos), config/settings.py (sin puerto hacia ms-pacientes, A4)
└── presentation/    api/routers/ (3), api/schemas/ (Pydantic + mappers), exception_handlers.py, main.py
```

Tres Aggregate Roots: `PlanNutricional` (el principal, con ciclo de vida), `RecetaCatalogo` y `PlantillaPlan`. Las invariantes se protegen **dentro** del agregado, nunca en el caso de uso. La única excepción es la que cruza dos agregados: I-C2 (receta de catálogo inactiva) la comprueban los casos de uso que leen el catálogo, porque `PlanNutricional` no conoce `RecetaCatalogo` (`docs/DESIGN.md` §6, INC-22).

**Forma canónica de un caso de uso** — casi todos son idénticos:

```python
plan = await self._repo.obtener_por_id(cmd.plan_id)
if plan is None:
    raise PlanNoEncontradoError(cmd.plan_id)
plan.metodo_de_dominio(...)          # aquí se lanzan las excepciones de negocio
await self._repo.guardar(plan)
```

**No hay contenedor de DI.** Cada router define sus propias funciones `_get_repo` / `_get_catalogo_repo` / `_get_plantilla_repo` con `Depends(get_db_session)`. Esas funciones **anotan el puerto ABC del dominio, no la implementación** — es lo que sostiene la inversión de dependencias, y hay un test unitario que lo vigila. Los tres routers comparten una única hoja: `get_db_session`, que es también el punto donde las pruebas de integración inyectan su sesión.

**Unidad de trabajo por request**: `get_db_session` hace `commit` al salir y `rollback` si hay excepción.

**Errores → HTTP (S19, S27)**: `register_exception_handlers(app)` instala el pipeline común del sistema (mismo patrón que ms-catering): todo error responde `{"codigo": "...", "mensaje": "..."}`, y los códigos y mensajes genéricos salen del catálogo común D2.1 (`presentation/api/errores_genericos.py`). Cada excepción de dominio declara su `codigo` y `STATUS_POR_CODIGO` decide el status: 409 para `*Duplicado*` / `PlanNoModificable` / `TransicionEstadoInvalida` / `RecetaCatalogoInactiva`, y **400** para todo lo demás, incluido el **recurso inexistente** `*NoEncontrado*` (D2: el 404 queda solo para un path que no existe, `RECURSO_NO_ENCONTRADO`, también con barra final). UUID mal formado en la ruta o la query, o `paciente_id` en ceros → 400 `ID_INVALIDO`; cuerpo o parámetro inválido → 400 `SOLICITUD_INVALIDA` nombrando el campo en camelCase (nunca el texto de Pydantic); `ValueError` de un VO → 400 `VALOR_INVALIDO` con mensaje fijo; valor que la base rechaza → 400 `DATO_FUERA_DE_RANGO`; 413/415 (`limites.py`); integridad → 409 `CONFLICTO_DE_DATOS`. 401 `NO_AUTENTICADO` y 403 `ACCESO_DENEGADO` llevan siempre el mensaje fijo del catálogo. **No se usa 422** (D2). Base inalcanzable → 503 `SERVICIO_NO_DISPONIBLE`; bug → 500 `ERROR_INTERNO` con mensaje fijo. **Todo éxito es 200 con JSON** (nunca 201 ni 204): las escrituras devuelven el agregado padre como su GET. **HTTP en camelCase**; los eventos de integración siguen en snake_case (M7). Si añades una excepción de dominio, dale un `codigo` y exportala en `domain/exceptions/__init__.py`: hay un test que exige su manejador.

## Invariantes de negocio que conviene saber de memoria

- `DuracionPlan` solo admite **15 o 30 días**.
- **I-P1 / I-P2 (S26)**: `crear()` rechaza un `paciente_id` en ceros (`ID_INVALIDO` con el campo `pacienteId`, 400; D2.1) y una `fecha_inicio` fuera de 2000-01-01..2099-12-31 (`FECHA_INICIO_FUERA_DE_RANGO`, 400; mismo rango que ms-catering). Se valida antes del `timedelta`: una fecha extrema nunca llega a 500.
- **I-P (S18)**: el plan nace con exactamente los días `1..N`; no se agregan ni se borran (`DELETE /dias/{n}` vacía el día). Fuera de `1..N` → `DiaFueraDeDuracionError` (400).
- Las recetas del plan son **copias** de las del catálogo (decisión D5).
- La fecha de negocio sale de un `Reloj` en America/La_Paz (S21); nunca `date.today()` en el dominio.
- `fecha_creacion`/`fecha_modificacion` las fija `infrastructure/persistence/auditoria.py` (S23), nunca un handler.
- Transiciones de estado: `ACTIVO → {FINALIZADO, CANCELADO}`; ambos son terminales.
- Un plan que no está `ACTIVO` rechaza cualquier modificación con `PlanNoModificableError`.
- `PlantillaPlan` **no** tiene ciclo de vida: siempre es editable.
- Recetas duplicadas se detectan **ignorando mayúsculas**.
- `plan.dias`, `dia.tiempos_comida` y `tiempo.recetas` devuelven **copias defensivas**.
- La factoría `crear()` valida; el constructor `__init__` (rehidratación desde el repositorio) **no**. Es deliberado.

## Testing

Antes de escribir cualquier test, carga la skill correspondiente: `testing-plan-nutricional` (unitarias) o `integration-testing-plan-nutricional` (integración). Definen las convenciones exactas; esto es solo el resumen.

- **AAA** con comentarios `# Arrange` / `# Act` / `# Assert`. Se fusionan en `# Act / Assert` cuando coinciden en la línea del `pytest.raises`.
- Nombres en español: `test_<accion>_<condicion>_<resultado_esperado>`.
- `asyncio_mode = "auto"`: los tests `async def` **no** llevan decorador.
- Dobles: **siempre** `AsyncMock(spec=<PuertoABC>)`. Sin `spec`, un método mal escrito devuelve otro mock y el test pasa en verde.
- Usa `assert_awaited_once_with`, nunca `assert_called_once_with`.
- Cada rama de error cierra con `repo.guardar.assert_not_awaited()`.
- Fechas fijas (`date(2026, 1, 1)`), nunca `date.today()`.
- Reutiliza las fixtures de `tests/conftest.py`: `construir_plan`, `construir_plantilla`, `necesidad`, `receta_catalogo`, `plan_repo_mock`, `catalogo_repo_mock`, `plantilla_repo_mock`.

**Dónde va cada test** — lo decide el **I/O**, no la capa:

| Qué | Dónde |
|---|---|
| Dominio, casos de uso | `tests/unit/domain/`, `tests/unit/application/` |
| Mappers, tabla excepción→HTTP, composición de la app | `tests/unit/presentation/` |
| Cuerpos de endpoint, SQL de repositorios | `tests/integration/` |

Prohibido en `tests/unit/`: doblar `AsyncSession`, simular resultados de SQLAlchemy, levantar un cliente HTTP.

**Reglas duras de `tests/integration/`**: cero mocks; ningún test asume BD vacía; nada de `TRUNCATE`/`DELETE`/`DROP`; el aislamiento es una transacción reversible con `join_transaction_mode="create_savepoint"` sobre la fixture `cliente`. `tests/integration/test_convenciones_del_entorno.py` es un **guardián** de 10 tests que verifica todo esto por análisis estático — nunca lo relajes para que pase un test tuyo.

Si cambias un endpoint, actualiza el contrato Pact si lo consume otro servicio y las peticiones de plan nutricional de `ms-api-gateway/pruebas/postman/NUR-TRICENTER-Defensa.postman_collection.json` (la colección propia del servicio se retiró, decisión L59).

## Restricciones

- **No modifiques `src/` para hacer pasar un test.** Si un test revela un bug o una asimetría, escribe un test que documente el comportamiento actual y dilo.
- No uses `# pragma: no cover` para esquivar cobertura, ni bajes `fail_under`.
- Los subagentes `test-writer` e `integration-test-writer` tienen alcances que no se solapan; respétalos.
