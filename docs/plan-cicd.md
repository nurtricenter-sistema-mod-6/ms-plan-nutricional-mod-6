# Plan — CI/CD completo de ms-plan-nutricional-mod-6 (Tarea 4 del Módulo 6)

> Plan pendiente de ejecutar. Adaptado del plan del repositorio del Módulo 5 (`ms-plan-nutricional`,
> `docs/plan-cicd.md`) al estado de este repositorio. Estado al escribirlo: `main` = `51962eb` (merge del PR #1
> `feature/cicd-tareas-2-3`); `origin/develop` está 2 commits por detrás de `main`; último run de `CI` en `main`
> en verde (build + docker + deploy en EC2, 2026-12-17).

## Enunciado de la tarea

Se pide realizar la implementación del ciclo de CI/CD de cada uno de los microservicios. Mínimamente:

- **Antes del commit**
  - Hooks pre-commit que realicen el formateo del código.
  - Hooks pre-commit que ejecuten los unit tests.
- **Después del commit**, un flujo de CI con:
  - Compilación del código fuente.
  - Análisis de código mediante SonarCloud.
  - Reporte de code coverage en SonarCloud.
- **Cuando se decida hacer el release**:
  - Ciclo con 2 jobs: compilación y release.
  - El job de compilación ejecuta compilación y tests.
  - El job de release ejecuta los comandos para hacer el release en una VM en internet (DigitalOcean u otra),
    p. ej. por SSH + Docker.
  - Luego del release, monitoreo del servidor de producción con alguna herramienta (aunque sea solo logs).
- **Repositorio**
  - Ramas principales (`main` y `develop`) bloqueadas para commit directo.
  - El action de **Build** solo se ejecuta al abrir un pull request o cuando se solicita un review.
  - El action de **Release** solo se ejecuta en push a `master`/`main`.
- Video de presentación corto, claro y conciso de todo lo anterior y de cómo se ejecuta. Cada integrante sube
  el video de su microservicio; este repositorio cubre **ms-plan-nutricional**.

## Context

Ya existe casi todo (tareas 2 y 3, `odd/tasks/cicd-tareas-2-3.md`), pero no encaja con el enunciado:

| Requisito | Hoy | Brecha |
|---|---|---|
| Hook: formateo | `lint-staged` solo corre `ruff check --fix` | Falta `ruff format` (hoy reformatearía 104 archivos) |
| Hook: unit tests | `.husky/pre-commit` solo ejecuta `npx lint-staged` | Falta `pytest tests/unit` |
| Build solo en PR / review | `ci.yml` corre en push **y** PR a `main`/`develop` | Separar y disparar solo con `pull_request` |
| Release con 2 jobs, solo en push a `main` | `ci.yml` con 3 jobs (`build`, `docker`, `deploy`) | Workflow propio con 2 jobs |
| Monitoreo post-release | Solo `logs --tail=50` de la API si falla el health check | Falta herramienta de monitoreo |
| Ramas bloqueadas | Sin rulesets en GitHub | Configurar ruleset |

Lo que ya está y se reutiliza: compilación (`compileall`), ruff, pytest con `coverage.xml`, SonarCloud
(`sonar-project.properties`, org `nurtricenter-sistema-mod-6`), imagen `betonavarro/ms-plan-nutricional-mod-6`,
`deploy/` (`setup-server.sh`, `deploy.sh`, `docker-compose.prod.yml`) y los 6 secrets (`SONAR_TOKEN`,
`DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY`).

## Flujo de ramas

1. Sincronizar `develop` con `main` (hoy está 2 commits por detrás): PR `main → develop` o merge local + push.
2. Rama `feature/cicd-tarea-4` desde `develop` → PR a `develop` (dispara **Build**).
3. PR `develop → main` (dispara **Build**) → merge = push a `main` (dispara **Release**).

Así queda demostrado todo el ciclo en el video.

## Cambios

### 1. Hooks pre-commit (`.husky/pre-commit`, `package.json`)
- `lint-staged`: `"*.py": ["uv run ruff format", "uv run ruff check --fix"]`.
- `.husky/pre-commit`: `npx lint-staged` y luego `uv run pytest tests/unit -q -x`.
- Commit aparte `style: aplicar ruff format a todo el repositorio` (sin cambios de lógica; verificar con la
  suite unitaria y la cobertura antes y después).
- `.git-blame-ignore-revs` con el SHA de ese commit.

### 2. Workflow Build — `.github/workflows/build.yml`
```yaml
on:
  pull_request:
    branches: [main, develop]
    types: [opened, synchronize, reopened, review_requested]
```
Un job: checkout (`fetch-depth: 0`) → setup-uv → `uv sync --locked` → **compilación**
(`uv run python -m compileall -q src` + `uv build`) → `ruff format --check` + `ruff check` →
`pytest tests/unit --cov --cov-report=xml:coverage.xml` → SonarCloud (importa `coverage.xml`). Se reutilizan
los pasos del job `build` actual de `ci.yml`.

### 3. Workflow Release — `.github/workflows/release.yml`
`on: push: branches: [main]` (+ `workflow_dispatch`). **Dos jobs:**
- `build` — "Compilación y tests": uv sync → compileall → ruff → pytest unit + cobertura → `docker build` y push
  a Docker Hub (`:latest`, `:<sha>`). La imagen es el artefacto compilado.
- `release` — `needs: build`: configurar clave SSH → `scp` de `deploy/` (compose, `deploy.sh`, monitoreo) →
  `ssh … deploy/deploy.sh <sha> <imagen>`. Se reutiliza el bloque SSH del job `deploy` actual.
  `concurrency: deploy-produccion`.

Se borra `ci.yml` y se actualizan los badges del README.

### 4. Monitoreo — **decisión pendiente**
La EC2 es una t3.micro (1 GB + swap) que ya corre PostgreSQL, la migración y la API.

| Opción | Qué agrega | A favor | En contra |
|---|---|---|---|
| **A. Dozzle** (recomendada) | 1 contenedor (~10 MB) que muestra los logs de Docker en el navegador, con login | Estable en 1 GB; cumple "aunque sea solamente logs" | Solo logs, sin métricas |
| **B. Prometheus + Grafana** | `/metrics` en la API (`prometheus-fastapi-instrumentator`), `node_exporter`, Prometheus, Grafana con dashboard | Métricas (req/s, latencia p95, 5xx, CPU/RAM); luce más en el video | Riesgo de OOM; toca `src/` y `uv.lock`; más configuración |

Común a ambas:
- Driver `json-file` con rotación (`max-size: 10m`, `max-file: 3`) en todos los servicios de
  `docker-compose.prod.yml`.
- `deploy/logs.sh` (`docker compose logs -f --tail=200 <servicio>`).
- `deploy.sh`: tras el health check de la API, comprobar que la herramienta de monitoreo responde.
- `setup-server.sh`: credencial de la herramienta (aleatoria, idempotente) en el `.env` del servidor.
- Puerto de la herramienta abierto en el Security Group solo para la IP propia, si es posible.

Si se elige B: `Instrumentator().instrument(app).expose(app, include_in_schema=False)` en
`src/plan_nutricional/presentation/api/main.py`, anónimo como `/health` (S8), con test unitario de que la ruta
existe (skill `testing-plan-nutricional`), y `mem_limit` en Prometheus y Grafana.

### 5. Protección de ramas (`main`, `develop`) — manual en GitHub
Settings → Rules → Ruleset sobre `main` y `develop`: *Require a pull request*, *Require status checks*
(job del Build), *Block force pushes*, *Restrict deletions*. El repositorio es público, así que los rulesets
están disponibles en el plan gratuito. Documentarlo en el README.

### 6. Documentación
- README: sección CI/CD (hook → Build → Release → monitoreo, secrets, URL de monitoreo, protección de ramas) y
  badges de Build y Release.
- `CLAUDE.md` (sección "CI y calidad": formateador, dos workflows, monitoreo; quitar "No hay formateador") y skill
  `ci-quality-plan-nutricional`.
- Guion del video (≈5 min) en `docs/guion-video-cicd.md`: commit con hook fallando y pasando → PR → Build +
  SonarCloud → merge a `main` → Release (2 jobs) → app en EC2 → monitoreo/logs → push directo a `main`
  rechazado.

### 7. Preparación de la EC2
- Encenderla si está apagada. Sin **Elastic IP** la IP pública cambia: actualizar el secret `SSH_HOST`.
- Abrir el puerto de la herramienta de monitoreo en el Security Group.
- Re-ejecutar `setup-server.sh` una vez si se agrega una credencial nueva al `.env`.

## Archivos críticos
`.husky/pre-commit`, `package.json`, `.git-blame-ignore-revs` (nuevo), `.github/workflows/build.yml` (nuevo),
`.github/workflows/release.yml` (nuevo), `.github/workflows/ci.yml` (borrar), `deploy/docker-compose.prod.yml`,
`deploy/deploy.sh`, `deploy/setup-server.sh`, `deploy/logs.sh` (nuevo), `deploy/monitoring/**` (solo opción B),
`src/plan_nutricional/presentation/api/main.py` y `pyproject.toml`/`uv.lock` (solo opción B), `README.md`,
`CLAUDE.md`, `.claude/skills/ci-quality-plan-nutricional/`, `docs/guion-video-cicd.md` (nuevo).

## Verificación
1. Local: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest tests/unit --cov` (≥ 80 %).
2. Hook: stagear un `.py` mal formateado → el commit lo formatea; romper un test → el commit se aborta.
3. `docker compose -f deploy/docker-compose.prod.yml config` valida el compose con la herramienta de monitoreo.
4. GitHub: PR a `develop` → corre solo **Build** + Sonar con cobertura; merge a `main` → corre solo **Release**
   con 2 jobs; con la EC2 encendida, `curl http://<IP>:<API_PORT>/health` y la herramienta de monitoreo abierta.
5. `git push origin main` directo → rechazado por el ruleset.
