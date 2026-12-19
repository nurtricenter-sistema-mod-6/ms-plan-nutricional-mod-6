---
name: ci-quality-plan-nutricional
description: Configuración y diagnóstico del ciclo CI/CD de ms-plan-nutricional — hook pre-commit con Husky + lint-staged (ruff format, ruff check y pruebas unitarias), workflows Build (pull request) y Release (push a main, 2 jobs) en GitHub Actions, SonarCloud, deploy por SSH en la EC2 y monitoreo con Dozzle. Úsala al tocar package.json, .husky/, .github/workflows/, deploy/, sonar-project.properties o reglas de ruff, o cuando falle un commit, el pipeline, el deploy o el Quality Gate.
---

# Calidad y CI/CD — ms-plan-nutricional

## 1. Piezas y quién hace qué

| Pieza | Archivo | Qué hace |
|---|---|---|
| Linter y formateador | `pyproject.toml` → `[tool.ruff]` | Ruff con `select` explícito: `E4, E7, E9, F, W191, E101`; `ruff format` para el formato |
| Hook | `.husky/pre-commit` | `npx lint-staged` y luego `uv run pytest tests/unit -q -x` en cada `git commit` |
| Archivos en staging | `package.json` → `"lint-staged"` | `*.py` → `uv run ruff check --fix` y luego `uv run ruff format` (un fix puede dejar código sin formatear) |
| Build | `.github/workflows/build.yml` | **Solo** en PR a `main`/`develop` (`opened`, `synchronize`, `reopened`, `review_requested`): `uv sync --locked` → `compileall` + `uv build` → `ruff format --check` → `ruff check` → `pytest tests/unit --cov` → SonarCloud |
| Release | `.github/workflows/release.yml` | **Solo** en push a `main`. Job `build` (compilación, tests, imagen a Docker Hub) → job `release` (SSH a la EC2, `deploy/deploy.sh`, logs en el resumen) |
| Monitoreo | `deploy/docker-compose.prod.yml` → servicio `dozzle`, `deploy/logs.sh` | Logs en vivo en `http://<IP>:8080` (usuario `admin`, contraseña `DOZZLE_PASSWORD` del `.env` del servidor) |
| Análisis estático | `sonar-project.properties` | Organización y projectKey de SonarCloud, `src/` y `tests/`, cobertura desde `coverage.xml` |
| Ramas | Ruleset de GitHub (manual) | `main` y `develop`: PR obligatorio con el check de Build, sin force push ni borrado |

El formato y el linter son **los mismos** en el hook y en el CI. Si el hook pasa, los pasos de ruff del CI también pasan. Si cambias las reglas en `pyproject.toml`, ambos lugares quedan actualizados.

## 2. Instalación después de clonar

```bash
uv sync          # Python: dependencias + ruff
npm install      # Node: husky + lint-staged; `prepare` fija core.hooksPath=.husky/_
git config core.hooksPath   # debe imprimir .husky/_
```

## 3. Reglas al modificar

- Un reformateo masivo (p. ej. al cambiar la versión de ruff) va en un commit `style:` aislado y su SHA se agrega a `.git-blame-ignore-revs`.
- **No** agregues `push` a `build.yml` ni `pull_request` a `release.yml`: el enunciado exige Build solo en PR/review y Release solo en push a `main`.
- Si cambias la versión de Dozzle, cámbiala en `docker-compose.prod.yml` **y** en `DOZZLE_IMAGE` de `deploy.sh`.
- **No** corras `pre-commit install`. `.pre-commit-config.yaml` es el registro de la tarea anterior y pelearía con Husky por el hook.
- **No** bajes `fail_under` ni ignores reglas de ruff para que el CI pase. Corrige el código o documenta la excepción con `# noqa: <regla>` y una justificación.
- Las versiones de las acciones van fijadas a una versión mayor (`@v4`, `@v6`, `@v5`). No uses `@master`.
- Las pruebas de integración y de contrato **no** corren en el CI básico porque necesitan PostgreSQL. Si se agregan, usa `services: postgres` en el puerto 5434 y `uv run alembic upgrade head` antes de los tests.

## 4. Diagnóstico

| Síntoma | Causa | Solución |
|---|---|---|
| El commit pasa sin ejecutar el hook | No se corrió `npm install`, o `core.hooksPath` está vacío | `npm install` (o `npx husky`) |
| `uv: command not found` en el hook | Git Bash no ve `uv` | Agregar `~/.local/bin` al PATH de Git Bash |
| `husky - pre-commit script failed` | Ruff encontró un error que no corrige solo, o falló un test unitario | Leer la regla (p. ej. `F821`) o el `FAILED` de pytest y corregir |
| El Build no corre al hacer push | Es lo esperado: solo corre en pull requests | Abrir el PR o solicitar un review |
| El Release falla en el job `release` con "Dozzle no respondió" | Puerto 8080 ocupado o el contenedor no arrancó | `bash ~/ms-plan-nutricional/deploy/logs.sh dozzle --tail=50` |
| No puedo entrar a Dozzle desde el navegador | El Security Group no abre el 8080, o la IP cambió | Abrir el 8080 en el Security Group; usar la IP pública actual |
| No sé la contraseña de Dozzle | La generó `deploy.sh` | `grep DOZZLE_PASSWORD ~/ms-plan-nutricional/.env` en la EC2 |
| El CI falla en `uv sync --locked` | `uv.lock` está desactualizado | `uv lock` local y commitear el lock |
| El CI falla en pytest con cobertura menor a 80 % | Se agregó código sin pruebas | Escribir pruebas con la skill `testing-plan-nutricional` |
| El paso de Sonar dice "You are running CI analysis while Automatic Analysis is enabled" | Automatic Analysis está activo en SonarCloud | Ir a *Administration → Analysis Method* y desactivarlo |
| El paso de Sonar falla con 401 o "Project not found" | Falta `SONAR_TOKEN`, o la organización o el projectKey no coinciden | Revisar el secret y `sonar-project.properties` |
| Sonar muestra 0 % de cobertura | No encuentra `coverage.xml` | El paso de pytest debe generar `--cov-report=xml:coverage.xml` antes del scan |
| El job `release` falla en "Configurar la clave SSH" (`ssh-keyscan`) | La EC2 está apagada o su IP pública cambió (sin Elastic IP) | Encender la instancia y actualizar el secret `SSH_HOST` |
| `deploy.sh` termina con "la API no respondió" | Falló la migración o falta una variable del `.env` del servidor | `docker compose --env-file ~/ms-plan-nutricional/.env -f ~/ms-plan-nutricional/deploy/docker-compose.prod.yml logs` |

## 5. Verificar que el hook bloquea

```bash
printf 'def f():\n    return x_indefinida\n' > src/plan_nutricional/_tmp.py
git add src/plan_nutricional/_tmp.py && git commit -m "prueba"   # debe abortar con F821
git reset -q src/plan_nutricional/_tmp.py && rm src/plan_nutricional/_tmp.py

printf 'def test_falla():\n    assert 1 == 2\n' > tests/unit/test_tmp.py
git add tests/unit/test_tmp.py && git commit -m "prueba"          # debe abortar: FAILED en pytest
git reset -q tests/unit/test_tmp.py && rm tests/unit/test_tmp.py
```
