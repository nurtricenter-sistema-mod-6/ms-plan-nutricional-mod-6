# CLAUDE.md

Guía para Claude Code en este repositorio. Es autosuficiente: las reglas comunes del sistema que aplican
aquí están resumidas abajo.

## Qué es esto

`ms-plan-nutricional`: microservicio del **BC2 Plan nutricional** del sistema NUR-TRICENTER. FastAPI +
SQLAlchemy async + PostgreSQL 15 + aio-pika, Python >= 3.12, gestionado con **uv** (no pip, no poetry).

| Aspecto | Valor |
|---|---|
| Puerto | host **8010** → contenedor 8000 (`uv run fastapi dev main.py` en el host usa 8000) |
| Base de datos | `db_plan_nutricional`, puerto host **5434** |
| Nombre en Consul (H1) | `ms-plan-nutricional` |
| Prefijo en el gateway | `/plan-nutricional/**` (el gateway reenvía quitando el prefijo) |
| Cola (M1, M2) | `ms-plan-nutricional.eventos` con DLQ `ms-plan-nutricional.eventos.dlq` |
| Publica | `plan_nutricional.creado`, `.actualizado`, `.finalizado`, `.cancelado` |
| Consume | `servicio.contratado`, `contrato.cancelado` (réplica `asesoramientos_habilitados`, que habilita la creación de planes: I-P8) |

El diseño completo (21 secciones) está en `docs/DESIGN.md`; las pruebas, en `tests/README.md`.
La documentación y los nombres de test están en español: mantené ese idioma.

## Comandos

```bash
uv sync                                                          # instalar (incluye grupo dev)
docker compose -f ms-plan-nutricional-docker-compose.yml up -d plan_nutricional_db   # solo la BD
uv run alembic upgrade head                                      # esquema (base vacía o existente)
uv run fastapi dev main.py                                       # API en el host → :8000, docs en /docs (solo APP_ENV=development, R-10)

uv run pytest -q                                     # suite completa
uv run pytest tests/unit -q                          # unitarias (no necesitan BD)
uv run pytest -m integration -v                      # integración (necesita BD; se omiten sin ella)
uv run pytest -m contract -v                         # contrato (Pact)
uv run pytest tests/unit/domain/test_plan_nutricional.py::test_X -v   # un test
```

Cobertura: hay **dos** mediciones y no son intercambiables.

```bash
# OFICIAL (>= 80 %): capa unitaria, sin BD.
uv run pytest tests/unit --cov --cov-report=term-missing \
    --cov-report=html:htmlcov-unit --cov-report=xml:coverage-unit.xml

# Suite completa con PostgreSQL levantado.
uv run pytest --cov --cov-report=term-missing --cov-report=html:htmlcov
```

Linter y hook de git (Husky + lint-staged):

```bash
npm install                                          # una vez tras clonar: el script `prepare` instala los hooks de Husky
uv run ruff format .                                 # formateador (lo mismo que aplica el hook; el CI lo verifica con --check)
uv run ruff check .                                  # linter (lo mismo que ejecuta el hook y el CI)
npx lint-staged                                      # ejecutar a mano el hook sobre lo que está en staging
```

Flujo del commit: `git commit` → `.husky/pre-commit` → `npx lint-staged` → `uv run ruff check --fix` y
`uv run ruff format` (en ese orden: un fix puede dejar código sin formatear) sobre los `*.py` en staging (config en `package.json`) → `uv run pytest tests/unit -q -x`.
Lo autocorregible se corrige y se re-agrega; si queda un error de lint (p. ej. `F821`) o falla un test unitario,
el commit se aborta. El `package.json` de la raíz es **solo tooling**.

Ruff usa un `select` explícito en `pyproject.toml` (`E4`, `E7`, `E9`, `F`, `W191`, `E101`) para que el
resultado no cambie con la versión de ruff. `W191`/`E101` fuerzan indentación con **espacios** (PEP 8),
igual que `.editorconfig`. El formateo masivo con `ruff format` está en un commit `style:` aislado, listado en
`.git-blame-ignore-revs` (GitHub lo respeta solo; en local: `git config blame.ignoreRevsFile .git-blame-ignore-revs`).

## CI y calidad

- **Build** (`.github/workflows/build.yml`): **solo** en pull requests a `main`/`develop` (tipos `opened`, `synchronize`,
  `reopened`, `review_requested`). Un job: `uv sync --locked` → `compileall` + `uv build` → `ruff format --check` →
  `ruff check` → `pytest tests/unit --cov --cov-report=xml:coverage.xml` → SonarCloud.
- **Release** (`.github/workflows/release.yml`): **solo** en push a `main`. Dos jobs: `build` (compilación, ruff, tests
  y publica `<DOCKERHUB_USERNAME>/ms-plan-nutricional-mod-6:latest` y `:<sha>`) y `release` (`needs: build`; SSH a la
  EC2 → `deploy/deploy.sh <sha> <imagen>` y los últimos logs de la API en el resumen del run).
- **Despliegue** (`deploy/`): `setup-server.sh` prepara la EC2 una vez; `docker-compose.prod.yml` levanta PostgreSQL →
  `alembic upgrade head` → API + **Dozzle** (monitoreo: logs en vivo en el puerto 8080, usuario `admin`, contraseña
  en `DOZZLE_PASSWORD` del `.env` del servidor, que `deploy.sh` genera la primera vez). Todos los servicios rotan
  logs (`json-file`, 3 × 10 MB). `deploy/logs.sh [servicio]` sigue los logs por terminal.
  Secrets: `SONAR_TOKEN`, `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY`.
  La imagen es `ms-plan-nutricional-mod-6` (no `ms-plan-nutricional`) para no pisar el `:latest` del repositorio del Módulo 5.
- **Ramas**: `main` y `develop` protegidas por un ruleset de GitHub (PR obligatorio con el check de Build, sin force push
  ni borrado). Flujo: `feature/*` → PR a `develop` → PR `develop → main` → Release.
- **SonarCloud** (`sonar-project.properties`): org `nurtricenter-sistema-mod-6`, projectKey `nurtricenter-sistema-mod-6_ms-plan-nutricional-mod-6`.
  Requiere el secret `SONAR_TOKEN` en GitHub y **Automatic Analysis desactivado** en SonarCloud (si no, el scan del CI falla).
- Para configurar o diagnosticar hooks/CI/Sonar, carga la skill `ci-quality-plan-nutricional`.

Trampas:
- **Husky fija `core.hooksPath=.husky/_`**: `.pre-commit-config.yaml` ya no se ejecuta. No corras `pre-commit install`: chocaría con Husky.
- El hook corre en Git Bash: `uv` y `npx` deben estar en el PATH. Sin `npm install` en el clon, `core.hooksPath` queda
  vacío y el commit pasa **sin** hook.
- La EC2 no tiene Elastic IP: al encenderla cambia la IP pública y hay que actualizar el secret `SSH_HOST`.
- `coverage.xml` (CI) está en `.gitignore`; la evidencia versionada sigue siendo `coverage-unit.xml`.

## Trampas del entorno

- **La BD escucha en el 5434**, no en el 5432, para no chocar con otros servicios. El default de
  `Settings.database_url` ya lo refleja.
- **La API dockerizada** (`plan_nutricional_api`, `AUTH_HABILITADA=true`) necesita la red `nurtricenter_net`,
  que crea el compose del repositorio `ms-api-gateway` (Consul, RabbitMQ y gateway). En el host, Consul y
  RabbitMQ quedan desactivados por defecto (los activan `CONSUL_URL` y `RABBITMQ_URL`), pero la
  **autenticación está activada** (S2): apagarla exige `AUTH_HABILITADA=false`, solo en desarrollo.
- **Esquema con Alembic**: `uv run alembic upgrade head` (en Docker, el servicio `plan_nutricional_migrate`).
  Sirve con base vacía y con un volumen anterior. Un cambio de esquema es una revisión nueva en
  `migrations/versions/` con su SQL en `migrations/sql/`; nunca se edita uno existente. Las pruebas de
  integración se omiten si la base no está migrada.
- **Cola existente sin dead letter**: RabbitMQ no cambia los argumentos de una cola declarada; hay que
  borrarla una vez (PRECONDITION_FAILED).
- **`get_db_session` siempre con `scope="function"`** (FastAPI ≥ 0.121): sin él, el commit corre después de
  enviar la respuesta y un commit fallido llega al cliente como un 200 falso. Además, los repositorios hacen
  `flush()` dentro de `guardar()` para que un error de la base sea su 400/409 de negocio.
- **FastAPI ≥ 0.13x**: `app.routes` ya no lista las rutas de los routers incluidos; para inspeccionarlas,
  leé `app.openapi()["paths"]`.
- **Cobertura en 0 %** → falta la instalación editable: `uv sync`.
- **`fail_under = 80` aplica a cualquier invocación con `--cov`**: medir una subcarpeta suelta falla aunque
  sus tests pasen. La medición oficial es `tests/unit` completo.
- `htmlcov*/` y `coverage*.xml` no se versionan: se regeneran con el comando de arriba.
- `docker compose down -v` borra el volumen de la base: no hacerlo.

## Arquitectura

Clean Architecture + DDD + CQRS ligero. Dependencias hacia adentro: `presentation → application → domain`,
con `infrastructure` implementando los puertos. El dominio es Python puro: no importa FastAPI, SQLAlchemy
ni aio-pika.

```
src/plan_nutricional/
├── domain/          model/ (3 Aggregate Roots + entidades + VOs + enums + eventos), exceptions/, repositories/ (puertos ABC)
├── application/     commands/ y queries/ (dataclasses frozen), use_cases/ (una clase por caso de uso), reloj.py (puerto)
├── infrastructure/  persistence/ (ORM, repos, auditoría), messaging/ (outbox, consumidor), discovery/, config/
└── presentation/    api/routers/, api/schemas/ (Pydantic + mappers), exception_handlers.py, security.py, main.py
```

- Tres Aggregate Roots: `PlanNutricional` (con ciclo de vida), `RecetaCatalogo` y `PlantillaPlan`. Las
  invariantes se protegen **dentro** del agregado. Dos excepciones, porque cruzan agregados: I-C2 (receta de
  catálogo inactiva) la comprueban los casos de uso que leen el catálogo, e I-P8 (asesoramiento) los dos de
  creación de plan, sobre la réplica de otro BC.
- Forma canónica de un caso de uso: obtener el agregado → `PlanNoEncontradoError` si es `None` → método del
  dominio (aquí se lanzan las reglas) → `guardar`.
- **No hay contenedor de DI.** Cada router define `_get_repo` y similares con `Depends(get_db_session, scope="function")`,
  anotando el **puerto ABC**, no la implementación; un test unitario lo vigila. `get_db_session` es la única
  hoja compartida y el punto donde las pruebas de integración inyectan su sesión; hace `commit` al salir y
  `rollback` si hay excepción.
- El repositorio carga el agregado completo (opciones de carga ansiosa) y escribe el outbox en la misma
  sesión que el agregado (M4).
- **Errores → HTTP**: cada excepción de dominio declara su `codigo`; `STATUS_POR_CODIGO` decide el status
  (409 para duplicados, `PLAN_NO_MODIFICABLE`, `TRANSICION_ESTADO_INVALIDA`, `RECETA_CATALOGO_INACTIVA`; 400
  para el resto, incluido `*_NO_ENCONTRADO`). Los genéricos salen de `presentation/api/errores_genericos.py`
  (D2.1). Si añadís una excepción de dominio, dale un `codigo` y exportala en `domain/exceptions/__init__.py`:
  un test exige su manejador.

## Invariantes que conviene saber de memoria

- `DuracionPlan` solo admite **15 o 30 días**.
- **I-P1 / I-P2**: `crear()` rechaza un `paciente_id` en ceros (400 `ID_INVALIDO`, campo `pacienteId`; D6) y
  una `fecha_inicio` fuera de 2000-01-01..2099-12-31 (400 `FECHA_INICIO_FUERA_DE_RANGO`), antes de cualquier
  `timedelta`.
- **I-P8 (R-4)**: un plan (directo o desde plantilla) solo se crea si el paciente tiene un ASESORAMIENTO
  activo en la réplica `asesoramientos_habilitados`; si no, 400 `ASESORAMIENTO_NO_HABILITADO`. Lo comprueban los
  dos casos de uso con el puerto `AsesoramientoRepository`, después de `crear()`: `CrearPlanUseCase(repo, asesoramientos)`
  y `CrearPlanDesdePlantillaUseCase(plan_repo, plantilla_repo, catalogo_repo, asesoramientos)`. La cancelación es
  terminal: si `contrato.cancelado` llega antes que su `servicio.contratado`, `manejadores.contrato_cancelado` guarda
  la fila ya inactiva y el alta posterior no la reactiva. En los tests de integración, la fixture
  `paciente_asesorado` siembra la réplica dentro de la transacción reversible.
- **I-P**: el plan nace con exactamente los días `1..N`; no se agregan ni se borran (`DELETE /dias/{n}` vacía
  el día). Fuera de `1..N` → 400 `DIA_FUERA_DE_DURACION`.
- Las recetas del plan son **copias** de las del catálogo (K5): editar o desactivar el catálogo no altera
  planes ya armados.
- Transiciones: `ACTIVO → {FINALIZADO, CANCELADO}`, ambos terminales. Un plan no `ACTIVO` rechaza toda
  modificación (`PlanNoModificableError`).
- `PlantillaPlan` no tiene ciclo de vida: siempre es editable y sus días sí se agregan y borran.
- Recetas duplicadas se detectan **ignorando mayúsculas**. `plan.dias`, `dia.tiempos_comida` y
  `tiempo.recetas` devuelven **copias defensivas**.
- La factoría `crear()` valida; el constructor `__init__` (rehidratación) **no**, a propósito.

## Testing

Antes de escribir un test, cargá la skill que corresponda: `testing-plan-nutricional` (unitarias),
`integration-testing-plan-nutricional` (integración) o `contract-testing-plan-nutricional` (Pact). Los
subagentes `test-writer`, `integration-test-writer` y `pact-writer` tienen alcances que no se solapan.

- **AAA** con `# Arrange` / `# Act` / `# Assert` (se fusionan en `# Act / Assert` en un `pytest.raises`).
- Nombres en español: `test_<accion>_<condicion>_<resultado_esperado>`. `asyncio_mode = "auto"`: sin decorador.
- Dobles: **siempre** `AsyncMock(spec=<PuertoABC>)`; `assert_awaited_once_with`, nunca `assert_called_once_with`;
  cada rama de error cierra con `repo.guardar.assert_not_awaited()`.
- Fechas fijas (`date(2026, 1, 1)`), nunca `date.today()`. Reutilizá las fixtures de `tests/conftest.py`
  (`construir_plan`, `plan_repo_mock`, `asesoramiento_repo_mock`…) y, en integración, las de
  `tests/integration/conftest.py`: `cliente`, `fabrica_sesion` y `paciente_asesorado` (todo test que crea un plan la pide).
- Dónde va cada test lo decide el **I/O**: dominio, casos de uso, mappers y tabla excepción→HTTP en
  `tests/unit/`; cuerpos de endpoint y SQL de repositorios en `tests/integration/`.
- Prohibido en `tests/unit/`: doblar `AsyncSession`, simular resultados de SQLAlchemy, levantar un cliente HTTP.
- **`tests/integration/`**: cero mocks, ningún test asume BD vacía, nada de `TRUNCATE`/`DELETE`/`DROP`;
  aislamiento por transacción reversible (`join_transaction_mode="create_savepoint"`).
  `test_convenciones_del_entorno.py` es un guardián estático: nunca lo relajes para que pase un test.
- Prohibido `# pragma: no cover` y bajar `fail_under`.
- Si cambia un endpoint, actualizá el contrato Pact (si otro servicio lo consume) y las peticiones de plan
  nutricional en la colección Postman `NUR-TRICENTER-Defensa` del repositorio `ms-api-gateway`; este servicio
  no tiene colección propia.

## Reglas comunes del sistema

Ids de las reglas mínimas que comparten los seis servicios y el gateway. **DEBE** salvo que se indique.

**Gobierno.** G1: lo transversal (estas reglas y el catálogo de eventos de integración) manda sobre los
documentos de este servicio. G2: un contrato de evento cambia en este orden: catálogo, productor,
consumidores. G3: el código es la verdad cuando un documento lo contradice; se corrige uno de los dos.

**Arquitectura.**
- A1: dependencias hacia adentro; Domain no importa ORM, web, broker ni serialización.
- A2: Application libre de ORM; una query que necesita SQLAlchemy vive en Infrastructure detrás de un puerto.
- A3: eventos de dominio separados de los de integración; la traducción ocurre en el borde.
- A4: sin HTTP síncrono entre servicios en tiempo de ejecución (los clientes que solo usan los tests Pact
  están permitidos).
- A5: todo éxito es **200 con JSON** (nunca 201 ni 204); una creación o un comando devuelven el recurso como
  su GET. HTTP en **camelCase**; toda respuesta es JSON, incluidos errores y `/health`.

**DDD.**
- D1: invariantes dentro del agregado, antes de mutar, citando su código (`# I-P2`).
- D2: todo fallo de negocio esperable es 400 o 409, nunca 500. Entrada externa: nunca se parsea a ciegas
  (la configuración leída al arrancar puede fallar rápido). Id mal formado o vacío → 400 `ID_INVALIDO`; id
  bien formado inexistente → **400** `<ENTIDAD>_NO_ENCONTRADO` (si es la réplica de otro BC que puede no haber
  llegado, el código de la invariante: aquí `ASESORAMIENTO_NO_HABILITADO`); 404 solo para un path inexistente; rol o
  pertenencia → 403 `ACCESO_DENEGADO`. Un código único por caso, mensaje en español con tilde. No se usa 422.
- D3: un agregado por transacción; lo que toca a otro viaja por evento.
- D4: cada regla del caso de estudio vive solo en su BC dueño. Este servicio es dueño de la duración del
  plan (15 o 30 días).
- D5: todo cambio de estado que otro BC necesita conocer emite un evento.
- D6: nunca se inventa un dato faltante (UUID en ceros, valores por defecto): es un estado del modelo o un error.
- D7: el «hoy» del negocio se calcula en `America/La_Paz` con un reloj inyectable (`Reloj`,
  `hoy_negocio()`), nunca `date.today()` ni `datetime.now()` en domain o application.
- D8: todo lo que se crea o modifica guarda `fecha_creacion` y `fecha_modificacion` como instante
  (`timestamptz`); las fija la persistencia (`infrastructure/persistence/auditoria.py`), nunca el handler, y
  se devuelven en UTC-4 con `-04:00`.

**Catálogo genérico de errores (D2.1).** Todo error responde `{ "codigo": "...", "mensaje": "..." }`, con
estos códigos y mensajes idénticos en todos los servicios; el detalle técnico va al log.

| Caso | HTTP | `codigo` |
|---|---|---|
| Bug real | 500 | `ERROR_INTERNO` (mensaje fijo) |
| Base o broker inalcanzable | 503 | `SERVICIO_NO_DISPONIBLE` |
| Restricción única o FK sin código de negocio | 409 | `CONFLICTO_DE_DATOS` |
| Concurrencia optimista (aquí no se usa) | 409 | `CONFLICTO_DE_CONCURRENCIA` |
| Cuerpo ilegible, tipo incorrecto o enum desconocido al deserializar | 400 | `SOLICITUD_INVALIDA` (nombra el campo en camelCase) |
| Valor que rechaza un value object (`ValueError`) | 400 | `VALOR_INVALIDO` |
| Id mal formado o vacío | 400 | `ID_INVALIDO` |
| Longitud o rango excedido en la base | 400 | `DATO_FUERA_DE_RANGO` |
| Cuerpo demasiado grande / Content-Type no soportado | 413 / 415 | `SOLICITUD_DEMASIADO_GRANDE` / `TIPO_DE_CONTENIDO_NO_SOPORTADO` |
| Path inexistente / método no permitido | 404 / 405 | `RECURSO_NO_ENCONTRADO` / `METODO_NO_PERMITIDO` |
| Sin token o token inválido | 401 | `NO_AUTENTICADO` |
| Rol insuficiente o recurso ajeno | 403 | `ACCESO_DENEGADO` |
| Límite de solicitudes (lo aplica el gateway; este servicio no lo produce) | 429 | `DEMASIADAS_SOLICITUDES` |

Un error de negocio usa el código propio de su catálogo (`docs/DESIGN.md` §13), nunca uno de esta tabla.

**Mensajería.**
- M1: un exchange topic durable `nurtricenter.events`; routing keys `<entidad>.<participio>` en snake_case;
  una cola `<servicio>.eventos`.
- M2: DLX `nurtricenter.events.dlx` con una cola `<cola>.dlq`; nada se descarta.
- M3: un fallo transitorio se reintenta una vez y va a la DLQ; un payload que viola el contrato o que rechaza una
  regla de negocio (`PlanNutricionalDomainError`) va directo a la DLQ.
- M4: Outbox en la misma transacción que el agregado; relay con publisher confirms; `message_id` = id de la fila.
  El relay toma las filas con `FOR UPDATE SKIP LOCKED` (cada fila la publica una sola réplica) y aparta una fila
  (`fallido_en`) tras 10 intentos fallidos con el broker disponible; una caída del broker no cuenta intentos.
- M5: Inbox (`message_id`) en la misma transacción que el efecto. M6: manejadores idempotentes igual.
- M7: ids UUID en texto, fechas de negocio `YYYY-MM-DD` (los instantes de auditoría, timestamp ISO 8601), decimales como texto; cada evento conserva el estilo de su
  productor (este servicio publica en snake_case) y los consumidores toleran camelCase y snake_case.
- M8: todo evento publicado tiene un consumidor con efecto o está marcado como informativo en el catálogo.

**Seguridad.**
- S1: el gateway es la única entrada pública. S2: cada servicio valida el JWT, con la autenticación activada
  por defecto. S3: cada endpoint declara sus roles.
- S4: con rol `paciente`, el recurso debe ser del claim `paciente_id` (lo emite el gateway; sin él, 403).
  `sub` es el nombre de usuario, no el PacienteId.
- S6: `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` comunes a todos los servicios, con el secreto sin valor por defecto: los secretos salen del `.env` (no versionado; `.env.example` con marcadores) junto con las credenciales de RabbitMQ y de la base, y el servicio o el compose no arrancan si falta uno (R-8). `JWT_ISSUER` y `JWT_AUDIENCE` **no son secretos**: tienen valor por defecto (`nurtricenter-gateway`, `nurtricenter-api`) en el compose y en la configuración, deben ser iguales en el gateway y en los seis servicios y el `.env` puede sobrescribirlos. Con la autenticación activada, sin `JWT_SECRET` la configuración no carga; los tests fijan el suyo en `tests/conftest.py`. `DATABASE_URL` (lleva la contraseña de la base) tampoco tiene valor por defecto: sin ella la configuración no carga (`tests/unit/infrastructure/test_settings.py`); los tests unitarios fijan una URL ficticia en `tests/conftest.py` y la integración usa `TEST_DATABASE_URL`.
- S8: autenticación por defecto; solo `/health` es anónimo. Un token con más de un `rol` (o un `rol` que no
  es texto) no tiene ningún rol: 403.
- Los roles por ruta coinciden con la matriz de roles del gateway.

**Descubrimiento y salud.** H1: registro en Consul con el nombre que usa el gateway (cada instancia lo comprueba periódicamente y lo rehace si Consul lo perdió, R-1) y check HTTP a
`/health`. H2: `/health` comprueba base y broker y responde 200 o 503 con
`{"estado":"DISPONIBLE"|"NO_DISPONIBLE","componentes":[{"nombre":"baseDeDatos",...},{"nombre":"broker",...}]}`.
H3 (DEBERÍA): propagar `X-Correlation-Id` de punta a punta. Se acepta si cumple `^[A-Za-z0-9._-]{1,64}$`; si
falta o no cumple se genera uno nuevo (nunca se rechaza la petición) y toda respuesta lo devuelve, también los
errores. Cada fila de outbox guarda `correlation_id` (el del contexto; sin contexto, uno nuevo) y el relay lo
publica como propiedad AMQP `correlation_id` (una fila anterior sin valor sale con su `message_id`). El
consumidor toma el `correlation_id` del mensaje (si falta, su `message_id`) como contexto del manejador: los
eventos que emite lo heredan. Un job que escribe en el outbox abre un id nuevo por ejecución (aquí no hay).
Los logs de la petición y del mensaje lo incluyen. Código: `infrastructure/correlacion.py` y
`presentation/api/correlacion.py`.

**Clean Code y tests.**
- K1: lenguaje ubicuo del caso (Paciente, Plan, Receta, Tiempo de comida…).
- K2: ninguna constante que decida negocio fija en un caso de uso.
- K3: un caso de uso por acción; ninguna dependencia muerta sin documentar.
- K4: un test unitario por invariante, un test de contrato por evento publicado o consumido, Outbox e Inbox
  con al menos un test de integración; AAA, un comportamiento por test, fechas fijas, `assert` de pytest,
  integración contra una base real.
- K5: las recetas compartidas se referencian por id del catálogo; si se copian como snapshot, es una
  decisión documentada (aquí lo es: `docs/DESIGN.md` §18).

## Cómo trabajamos

- **Plan antes de código.** Todo cambio no trivial empieza por un plan concreto (spec, tareas y registro de
  avance) y espera la aprobación del usuario antes de tocar `src/`.
- **Test primero.** Para cada regla: test en rojo observado (RED), implementación, test en verde (GREEN).
- **Un test nunca se hace pasar tocando `src/` a ciegas.** Si un test revela que el código contradice la
  especificación, se documenta el comportamiento actual con un test y se aplica el protocolo de incoherencias.
- **La documentación se actualiza con el código**: `docs/DESIGN.md`, `README.md`, `tests/README.md` y este archivo.
- **Commits**: solo cuando el usuario lo pide. Conventional Commits en español, en imperativo y sin punto
  final (`fix(plan-nutricional): rechazar ids nulos en los eventos consumidos`). Sin atribución de IA.
- **Nunca** `git push`, `git reset --hard`, `git clean`, borrado de datos ni de volúmenes.
- **Al cerrar un bloque**: suite unitaria con cobertura (y la de integración si hay BD). Se informa el
  resultado real, incluido lo que no se pudo probar.

## Protocolo de incoherencias (parada obligatoria)

Si dos fuentes se contradicen (este archivo, `docs/DESIGN.md`, el README o el código):

1. No la resuelvas por tu cuenta ni elijas la opción que te parezca mejor.
2. No escribas código que dependa del punto en disputa; si podés avanzar con otra parte, seguí y dejalo aislado.
3. Registrala con la skill `/incoherencia`. El primer registro crea el `INCOHERENCIAS.md` global del repositorio de sistema `nurtricenter-sistema-mod-6` (clonado al lado de este: `../nurtricenter-sistema-mod-6/INCOHERENCIAS.md`)
   con su plantilla; cada entrada lleva el siguiente `INC-<n>` y el estado `ABIERTA`.
4. Empezá la respuesta con `⚠ INC-<n>`, con las opciones y tu recomendación.
5. Solo el usuario decide. Cuando decida, anotá su decisión en la entrada y pasala a `RESUELTA`.

Detección en `.claude/`:

| Mecanismo | Cuándo | Qué hace |
|---|---|---|
| `hooks/incoherencias-abiertas.ps1` | Al abrir sesión | Lista las entradas `ABIERTA` de `INCOHERENCIAS.md`, si existe |
| `hooks/chequeos-reglas.ps1` | Después de cada `Edit`/`Write` | Grep sin IA de violaciones fáciles en `.py`: reloj real en domain/application (D7), 201/204/422 (A5). Avisa, no bloquea. Con `-Todos` revisa todo el repositorio |
| `/verificar-coherencia` | Cuando se pide | Corre el grep y el agente `auditor-coherencia` (solo lectura) que compara `CLAUDE.md`, `docs/DESIGN.md` y el código. Muestra candidatas y solo registra las que el usuario confirma |
