# ms-plan-nutricional — BC2 Planificación Nutricional proyecto final modulo CI/CD

**Sistema:** NUR-TRICENTER — Sistema Integral de Gestión Nutricional  
**Responsable:** Luis Humberto Navarro Ribeiro  
**Bounded Context:** BC2 – Planificación Nutricional  
**Diseño del servicio:** [`docs/DESIGN.md`](docs/DESIGN.md) · **Pruebas:** [`tests/README.md`](tests/README.md)  
**Repositorio:** https://github.com/nurtricenter-sistema-mod-6/ms-plan-nutricional-mod-6

[![Build](https://github.com/nurtricenter-sistema-mod-6/ms-plan-nutricional-mod-6/actions/workflows/build.yml/badge.svg)](https://github.com/nurtricenter-sistema-mod-6/ms-plan-nutricional-mod-6/actions/workflows/build.yml)
[![Release](https://github.com/nurtricenter-sistema-mod-6/ms-plan-nutricional-mod-6/actions/workflows/release.yml/badge.svg)](https://github.com/nurtricenter-sistema-mod-6/ms-plan-nutricional-mod-6/actions/workflows/release.yml)

Microservicio desarrollado aplicando **Domain Driven Design (DDD)**, **Arquitectura Limpia (Clean Architecture)**
y **CQRS**, con separación estricta de comandos (escritura) y consultas (lectura). Expone una **API REST**
(FastAPI) que da acceso a todas sus funcionalidades. No incluye frontend, según lo permitido por el enunciado.

---

## Descripción

Este microservicio gestiona los **planes de alimentación personalizados** asignados a cada paciente.
El nutricionista elabora un plan estructurado por días, donde cada día contiene distintos tiempos
de comida (desayuno, almuerzo, cena, etc.) y cada tiempo de comida tiene asignadas una o varias
recetas con su porción correspondiente. Para armarlo rápido ofrece un **catálogo de recetas** reutilizable
y **plantillas de plan**; las recetas se copian al plan (K5), así que editar el catálogo no altera planes ya armados.

Un plan solo se crea para un paciente con un **ASESORAMIENTO** contratado y vigente (I-P8, R-4): el servicio
mantiene una réplica (`asesoramientos_habilitados`) alimentada por los eventos `servicio.contratado` y
`contrato.cancelado` de ms-contratos; sin ella, `POST /planes` y `POST /planes/desde-plantilla` responden 400
`ASESORAMIENTO_NO_HABILITADO`. Publica el ciclo de vida del plan (`plan_nutricional.creado`, `.actualizado`,
`.finalizado`, `.cancelado`) para catering, contratos y producción.

Lenguaje ubicuo, modelo de dominio, invariantes, eventos y decisiones: [`docs/DESIGN.md`](docs/DESIGN.md).

---

## Historias de Usuario cubiertas

| HU | Requisito | Método del dominio |
|----|-----------|-------------------|
| HU-13 | Crear plan alimenticio personalizado (15/30 días) con recetas por tiempo de comida | `PlanNutricional.crear()` (nace con sus días 1..N) + `agregar_tiempo_comida()`/`agregar_receta()` |
| HU-14 | Gestionar catálogo de recetas reutilizables en distintos planes | `RecetaCatalogo` (`/catalogo-recetas`: alta, edición, activar/desactivar) + `AgregarRecetaDesdeCatalogoUseCase` |
| HU-15 | Asignar plan base al paciente y personalizarlo | `CrearPlanDesdePlantillaUseCase` (copia la estructura de una `PlantillaPlan`; el plan resultante queda `ACTIVO` y editable) |
| HU-16 | Consultar recetas de un plan para un día específico | `GET /planes/{id}` → estructura anidada `dias → tiemposComida → recetas` |
| HU-17 | Gestionar planes alimentarios base (plantillas) | CRUD sobre `PlantillaPlan` en `/plantillas` |
| HU-18 | Consultar plan de alimentación actual desde la app | `GET /planes/paciente/{paciente_id}` |

---

## Endpoints

Por el gateway: `http://localhost:5000/plan-nutricional/<ruta>` (el gateway quita el prefijo). Todo exige JWT
salvo `/health` (S2, S8); todo éxito es **200 con JSON en camelCase** y una escritura devuelve el agregado padre
como su GET (A5). Errores: `{"codigo": "...", "mensaje": "..."}`; un id que no existe es 400 y 404 queda solo
para un path inexistente (D2). Detalle de cada ruta con sus errores, cuerpos de entrada y salida y un ejemplo
de `POST /planes`: [DESIGN §11](docs/DESIGN.md#11-api-rest);
catálogo de códigos: [DESIGN §13](docs/DESIGN.md#13-catálogo-de-errores).

| Método | Ruta | Roles |
|---|---|---|
| GET | `/health` | anónimo (lo usa Consul; 200 o 503 con `baseDeDatos` y `broker`) |
| POST | `/planes`, `/planes/desde-plantilla` | admin, nutricionista (exige I-P8) |
| GET | `/planes` (planes `ACTIVO`) | admin, nutricionista |
| GET | `/planes/{plan_id}`, `/planes/paciente/{paciente_id}` | admin, nutricionista, paciente (solo lo suyo, por el claim `paciente_id`: S4) |
| PATCH | `/planes/{plan_id}/recomendacion`, `/planes/{plan_id}/estado` | admin, nutricionista |
| DELETE | `/planes/{plan_id}/dias/{numero_dia}` (vacía el día; los días nacen con el plan y no se agregan) | admin, nutricionista |
| POST / DELETE | `/planes/{plan_id}/dias/{numero_dia}/tiempos[/{tipo}]` | admin, nutricionista |
| POST | `/planes/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas`, `.../recetas/desde-catalogo` | admin, nutricionista |
| DELETE | `/planes/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas/{receta_id}` | admin, nutricionista |
| GET / POST | `/catalogo-recetas` (`?solo_activas=true`), `/catalogo-recetas/{receta_catalogo_id}` | admin, nutricionista |
| PATCH | `/catalogo-recetas/{receta_catalogo_id}`, `.../activar`, `.../desactivar` | admin, nutricionista |
| GET / POST | `/plantillas`, `/plantillas/{plantilla_id}`, `/plantillas/{plantilla_id}/dias` | admin, nutricionista |
| POST / DELETE | `/plantillas/{plantilla_id}/dias/{numero_dia}[/tiempos[/{tipo}[/recetas[/{receta_id}]]]]` | admin, nutricionista |

Un cuerpo en snake_case se rechaza con 400 `SOLICITUD_INVALIDA`; los eventos de integración van en snake_case (M7).
`/docs` y `/redoc` solo existen con `APP_ENV=development`.

---

## Cómo levantarlo

Guía autosuficiente para correr este servicio como repositorio propio (Módulo 6).

**Requisitos.** Docker con Compose v2; para desarrollar, Python 3.12 y uv. La infraestructura común (Consul,
RabbitMQ, el API Gateway y la red externa `nurtricenter_net`) la levanta el repositorio `ms-api-gateway`
(`docker compose up -d --build` allí, o el sistema completo con `scripts/levantar.ps1` del repo `nurtricenter-sistema-mod-6`).

**1. Secretos (`.env`, S6).** Nada se versiona ni tiene valor por defecto: sin `.env` el compose no arranca.
Para el sistema completo, `pwsh -File scripts/generar-env.ps1` del repo `nurtricenter-sistema-mod-6` escribe un `.env` Ãºnico con estas mismas variables. A mano:

```bash
cp .env.example .env
```

| Variable | Origen |
|---|---|
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` | Copiar del `.env` de `ms-api-gateway`: deben ser idénticas en todo el sistema |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Copiar del `.env` de `ms-api-gateway` (el usuario lo crea RabbitMQ al iniciar su volumen) |
| `PLAN_NUTRICIONAL_DB_PASSWORD` | Propia: letras y dígitos, por ejemplo `openssl rand -base64 24 \| tr -dc A-Za-z0-9` |
| `DATABASE_URL`, `APP_ENV`, `LOG_LEVEL` | Solo para correr en el host; `DATABASE_URL` es obligatoria (sin valor por defecto, S6): `postgresql+asyncpg://postgres:<PLAN_NUTRICIONAL_DB_PASSWORD>@localhost:5434/db_plan_nutricional` |

La base fija su contraseña al crear el volumen: si se cambia `PLAN_NUTRICIONAL_DB_PASSWORD`, hay que recrear el volumen
(`docker compose -f ms-plan-nutricional-docker-compose.yml down -v`, borra los datos).

**2. Docker.**

```bash
docker compose -f ms-plan-nutricional-docker-compose.yml up -d --build
```

Levanta tres servicios: `plan_nutricional_db` (PostgreSQL 15, host 5434, volumen `plan_nutricional_postgres_data`),
`plan_nutricional_migrate` (aplica `alembic upgrade head` y termina; sirve con base vacía o existente) y
`plan_nutricional_api` (host 8010, arranca cuando la migración terminó bien).

El servicio se registra en Consul como `ms-plan-nutricional` y se usa por el gateway: `http://localhost:5000/plan-nutricional/...`
con un token de `POST /auth/login` (claves demo `CLAVE_<ROL>` del `.env` del gateway). El puerto 8010 queda solo
para depurar; también exige token (S2).

**3. En el equipo (desarrollo).**

```bash
docker compose -f ms-plan-nutricional-docker-compose.yml up -d plan_nutricional_db
uv sync
uv run alembic upgrade head          # el esquema lo crea Alembic
uv run fastapi dev main.py           # http://localhost:8000; lee DATABASE_URL y JWT_SECRET del .env
```

Con la autenticación activada (S2, el valor por defecto) y sin `JWT_SECRET`, la configuración no carga y la API
no arranca. Consul y RabbitMQ quedan desactivados en el host (`CONSUL_URL` y `RABBITMQ_URL` vacíos).

**4. Tests.** No necesitan `.env`: inyectan su propio secreto de prueba.

```bash
uv run pytest tests/unit -q          # unitarias, sin base
uv run pytest -q                     # suite completa: integración contra PostgreSQL migrado (TEST_DATABASE_URL o DATABASE_URL)
```

**5. CI/CD (Husky + GitHub Actions + AWS EC2 + Dozzle).** El ciclo completo:

| Etapa | Dónde | Cuándo | Qué hace |
|---|---|---|---|
| Pre-commit | `.husky/pre-commit` + `package.json` | cada `git commit` | `ruff check --fix` y luego `ruff format` sobre los `*.py` en staging y `pytest tests/unit`; si un test falla, no hay commit |
| Build | `.github/workflows/build.yml` | pull request a `main`/`develop` (abierto, commits nuevos, reabierto o review solicitado) | `uv sync --locked` → compilación (`compileall` + `uv build`) → `ruff format --check` + `ruff check` → `pytest tests/unit --cov` → SonarCloud con cobertura |
| Release, job `build` | `.github/workflows/release.yml` | push a `main` (merge de un PR) | Compilación y tests; publica la imagen en Docker Hub (`ms-plan-nutricional-mod-6:latest` y `:<sha>`) |
| Release, job `release` | `release.yml` (`needs: build`) | después de `build` | Por SSH copia `deploy/` a la EC2, ejecuta `deploy/deploy.sh <sha> <imagen>` y deja los últimos logs de la API en el resumen del run |
| Monitoreo | Dozzle en la EC2 | siempre | Logs en vivo de todos los contenedores en `http://<IP>:8080` (usuario `admin`) |

Las ramas `main` y `develop` están protegidas con un ruleset de GitHub: no admiten push directo, exigen un pull
request con el check de **Build** en verde y bloquean el force push y el borrado.

`deploy.sh` descarga la imagen y levanta `deploy/docker-compose.prod.yml`: PostgreSQL → migración
(`alembic upgrade head`) → API + Dozzle, y espera a que `/health` de la API y `/healthcheck` de Dozzle respondan.
La primera vez crea el usuario `admin` de Dozzle con una contraseña aleatoria que guarda en `DOZZLE_PASSWORD`
del `.env` del servidor (`grep DOZZLE_PASSWORD ~/ms-plan-nutricional/.env`). Todos los contenedores rotan sus
logs (3 archivos de 10 MB). El servidor se prepara una sola vez con `deploy/setup-server.sh` (Docker, swap de
1 GB, `~/ms-plan-nutricional/.env` y la red `nurtricenter_net`):

```bash
scp -i clave.pem deploy/setup-server.sh ubuntu@<IP>:~
ssh -i clave.pem ubuntu@<IP> 'bash setup-server.sh'
```

Secrets del repositorio: `SONAR_TOKEN`, `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `SSH_HOST`, `SSH_USER` (`ubuntu`) y
`SSH_PRIVATE_KEY` (contenido del `.pem`). Los secretos de la aplicación (`POSTGRES_PASSWORD`, `JWT_SECRET`) viven
solo en el `.env` del servidor. Sin Elastic IP, la IP pública cambia al reiniciar la instancia: hay que actualizar
`SSH_HOST`. El Security Group de la EC2 debe abrir el puerto de la API (8000) y el de Dozzle (8080). Logs en el
servidor desde la terminal: `bash ~/ms-plan-nutricional/deploy/logs.sh [servicio]`.

**Comandos útiles**

```bash
docker compose -f ms-plan-nutricional-docker-compose.yml down        # detener (con -v borra también los datos)
docker logs plan_nutricional_db
docker exec -it plan_nutricional_db psql -U postgres -d db_plan_nutricional
```

En Windows, si la consola es cp1252: `PYTHONIOENCODING=utf-8 uv run uvicorn main:app`. Variables de entorno
completas: [DESIGN §17](docs/DESIGN.md#17-guía-de-ejecución).

---

## Pruebas y calidad

Tres capas: unitarias (`tests/unit/`, sin base), integración (`tests/integration/`, API y PostgreSQL reales sin
mocks, cada test en una transacción que se revierte) y contrato con Pact (`tests/contract/`: este servicio es
provider de `app-paciente` para `GET /planes/...`). Sin PostgreSQL, las de integración se marcan `skipped`.

```bash
uv run pytest -q                                  # toda la suite
uv run pytest tests/unit -q                       # unitarias
uv run pytest -m integration -v                   # integración (base migrada)
uv run pytest -m contract -v                      # contrato (Pact)

# Cobertura OFICIAL: capa unitaria, umbral fail_under = 80 (pyproject.toml)
uv run pytest tests/unit --cov --cov-report=term-missing \
    --cov-report=html:htmlcov-unit --cov-report=xml:coverage-unit.xml
```

Cómo se montan, qué cubre cada capa y por qué la cobertura unitaria y la completa no miden lo mismo:
[`tests/README.md`](tests/README.md). Convenciones para escribir tests (y los subagentes `test-writer`,
`integration-test-writer` y `pact-writer`): las skills de `.claude/skills/`.

**Postman.** El servicio no tiene colección propia: el flujo contra el sistema levantado lo prueba la colección
común `NUR-TRICENTER-Defensa` del repositorio `ms-api-gateway`, a través del gateway.

**Calidad.** Cada `git commit` formatea y revisa con Ruff y corre las pruebas unitarias por Husky + lint-staged
(`npm install` una vez tras clonar), y cada pull request a `main`/`develop` corre el Build en GitHub Actions con
el mismo formato y linter, las pruebas unitarias con cobertura y el escaneo de SonarCloud (ver «CI/CD» arriba). Detalle y
diagnóstico: `CLAUDE.md` («CI y calidad») y la skill `.claude/skills/ci-quality-plan-nutricional/SKILL.md`.

---

## Stack Tecnológico

| Capa | Tecnología |
|---|---|
| Lenguaje | Python 3.12+ |
| HTTP | FastAPI + Uvicorn |
| Base de datos | PostgreSQL 15 vía SQLAlchemy 2.x async (asyncpg); esquema con Alembic |
| Mensajería y descubrimiento | RabbitMQ con aio-pika (outbox e inbox) · Consul |
| Validación | Pydantic v2 |
| Contenedores | Docker + Docker Compose |
| Dependencias | `uv` con `pyproject.toml` |
| Pruebas | pytest + pytest-asyncio + pytest-cov · mocks con `unittest.mock.AsyncMock` · integración con `httpx.AsyncClient` |
