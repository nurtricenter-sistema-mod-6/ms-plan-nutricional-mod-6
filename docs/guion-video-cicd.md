# Guion del video — CI/CD de ms-plan-nutricional (Tarea 4, Módulo 6)

Duración objetivo: 5 a 6 minutos. Una toma por escena; cada una muestra un punto del enunciado.

## Antes de grabar

- [ ] EC2 `ms-plan-nutricional-mod-6` encendida y el secret `SSH_HOST` con su IP pública actual.
- [ ] Security Group con los puertos 8000 (API) y 8080 (Dozzle) abiertos.
- [ ] Ruleset de `main` y `develop` activo en GitHub.
- [ ] `develop` sincronizada con `main`.
- [ ] Pestañas abiertas: VS Code con el repo, GitHub (Actions y Pull requests), SonarCloud, Dozzle.

## Escenas

| # | Requisito | Qué mostrar | Qué decir (idea) |
|---|---|---|---|
| 1 | Introducción | README con los badges de Build y Release | "Soy Luis Navarro, responsable de ms-plan-nutricional (BC2). Muestro su ciclo CI/CD completo." |
| 2 | Pre-commit: formateo | `.husky/pre-commit` y `lint-staged` en `package.json`. Commit de un `.py` mal formateado: el hook lo formatea y lo re-agrega | "Antes de cada commit, Husky corre `ruff format` y `ruff check --fix` sobre lo que está en staging." |
| 3 | Pre-commit: unit tests | Commit con un test roto: `FAILED` y `husky - pre-commit script failed`; se revierte el test | "Después corre las pruebas unitarias; si una falla, no hay commit." |
| 4 | Ramas bloqueadas | `git push origin main` rechazado por el ruleset; luego el ruleset en Settings → Rules | "main y develop no aceptan push directo: todo entra por pull request." |
| 5 | Build en PR | Push de `feature/...` y PR a `develop`: el workflow **Build** arranca solo por el PR. Pasos: compilación (`compileall` + `uv build`), ruff, pytest con cobertura, SonarCloud | "El Build solo corre al abrir un PR o al solicitar un review, no en push." |
| 6 | SonarCloud + coverage | Proyecto en SonarCloud: Quality Gate y la cobertura (≈ 83 %) del análisis del PR | "La cobertura que mide pytest se sube a SonarCloud con el análisis." |
| 7 | Release con 2 jobs | Merge del PR `develop → main`: corre **Release** con los jobs `Compilación y tests` → `Release en EC2 (SSH + Docker)` | "El Release solo corre en push a main y tiene dos jobs: compilación con tests, y release por SSH con Docker." |
| 8 | Release en la VM | Log del job `release`: copia por SCP, `deploy.sh`, migración, `OK API`, `OK monitoreo`; luego `http://<IP>:8000/health` en el navegador | "La imagen se publica en Docker Hub y la EC2 la descarga y la levanta." |
| 9 | Monitoreo | Resumen del run con los últimos logs; Dozzle en `http://<IP>:8080`: login y logs en vivo de la API mientras se hace una petición | "Después del release, monitoreo los logs de producción en vivo con Dozzle." |
| 10 | Cierre | Diagrama mental: commit → PR/Build → merge/Release → monitoreo | "Ese es el ciclo completo de ms-plan-nutricional." |

## Comandos de apoyo

```bash
# Escena 2: archivo mal formateado
printf "x = {  'a':1 }\n" > src/plan_nutricional/_demo.py
git add src/plan_nutricional/_demo.py && git commit -m "demo: formateo"
git show HEAD:src/plan_nutricional/_demo.py      # queda x = {"a": 1}
git reset -q --soft HEAD~1 && git rm -q --cached src/plan_nutricional/_demo.py && rm src/plan_nutricional/_demo.py

# Escena 3: test roto
printf 'def test_demo():\n    assert 1 == 2\n' > tests/unit/test_demo.py
git add tests/unit/test_demo.py && git commit -m "demo: test roto"   # se aborta
git rm -q --cached tests/unit/test_demo.py && rm tests/unit/test_demo.py

# Escena 4: push directo rechazado
git push origin main

# Escena 9: contraseña de Dozzle (en la EC2)
grep DOZZLE_PASSWORD ~/ms-plan-nutricional/.env
```
