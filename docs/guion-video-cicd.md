# Guion del video — CI/CD de ms-plan-nutricional (Tarea 4, Módulo 6)

Duración estimada: 6 minutos. Cada escena tiene lo que se ve en pantalla (**Pantalla**) y el texto para leer en
voz alta (**Decir**). Los comandos de apoyo son para **PowerShell** (Windows PowerShell 5.1 no acepta `&&`: los
comandos van en líneas separadas) y se ejecutan desde la raíz del repositorio.

> Sustituir `<IP>` por la IP pública actual de la EC2 (la del secret `SSH_HOST`). Sin Elastic IP, cambia cada vez
> que la instancia se enciende.

## Antes de grabar

- [ ] EC2 `ms-plan-nutricional-mod-6` encendida y el secret `SSH_HOST` con su IP pública actual.
- [ ] Security Group con los puertos 8000 (API) y 8080 (Dozzle) abiertos.
- [ ] Ruleset `proteger-main-develop` activo en GitHub.
- [ ] Contraseña de Dozzle a mano, sin mostrarla en cámara. Se consulta con:
      `ssh -i "<ruta>\clave.pem" ubuntu@<IP> "grep DOZZLE_PASSWORD ~/ms-plan-nutricional/.env"`
- [ ] Una terminal limpia (sin la contraseña de Dozzle en el historial visible).
- [ ] Rama de trabajo nueva desde `develop`:
      ```powershell
      git switch develop
      git pull
      git switch -c feature/demo-video
      ```
- [ ] Pestañas abiertas: VS Code con el repositorio, GitHub (Pull requests y Actions), SonarCloud y Dozzle.

---

## Escena 1 — Presentación (30 s)

**Pantalla:** el README del repositorio en GitHub, con los badges de Build y Release.

**Decir:**
> Hola, soy Luis Humberto Navarro, responsable del microservicio ms-plan-nutricional, el contexto de
> Planificación Nutricional del sistema NUR-TRICENTER. En este video muestro el ciclo completo de CI/CD del
> servicio: los hooks que se ejecutan antes del commit, el flujo de integración continua que corre en cada pull
> request, el release automático a una máquina virtual en AWS y el monitoreo del servidor de producción.

---

## Escena 2 — Hook pre-commit: lint y formateo (60 s)

**Pantalla:** VS Code con `.husky/pre-commit` y la sección `lint-staged` de `package.json`. Luego el archivo de
demostración y la terminal.

**Archivo de demostración:** `src/plan_nutricional/demo_formato.py`, con este código mal escrito a propósito:

<!-- El CI formatea los bloques de Python del Markdown: fmt:off conserva el ejemplo sin formatear. -->
<!-- fmt:off -->
```python
import os
import json
def   calcular_calorias( porciones,calorias_por_porcion ):
    total=porciones*calorias_por_porcion
    mensaje = f'Total calculado'
    return {'total':total,'mensaje':mensaje}
```
<!-- fmt:on -->

Qué tiene mal y quién lo corrige:

| Problema | Regla | Lo corrige |
|---|---|---|
| `import os` y `import json` no se usan | F401 | `ruff check --fix` (los borra) |
| `f'Total calculado'` es un f-string sin variables | F541 | `ruff check --fix` (lo vuelve string normal) |
| Espacios de más en `def   calcular_calorias( porciones,...` | formato | `ruff format` |
| Sin espacios alrededor de `=` y `*`, sin espacio tras las comas | formato | `ruff format` |
| Comillas simples en lugar de dobles | formato | `ruff format` |

Resultado que queda en el commit:

```python
def calcular_calorias(porciones, calorias_por_porcion):
    total = porciones * calorias_por_porcion
    mensaje = "Total calculado"
    return {"total": total, "mensaje": mensaje}
```

**Decir:**
> Empiezo por lo que pasa antes del commit. Uso Husky para instalar el hook de git y lint-staged para trabajar
> solo sobre los archivos que están en staging. A cada archivo Python le aplica primero `ruff check --fix`, que
> corrige los errores del linter, y después `ruff format`, que lo formatea. El orden importa: una corrección del
> linter puede dejar código sin formatear, por eso el formateo va al final.
>
> Para demostrarlo, creo este archivo escrito mal a propósito: tiene dos imports que no se usan, un f-string sin
> variables, espacios de más, comillas simples y le faltan espacios alrededor de los operadores. Lo agrego y hago
> commit. Como se ve, el hook borró los imports sin usar, convirtió el f-string en un string normal y formateó
> todo el archivo. Lo que quedó guardado en el commit es la versión corregida, no la que yo escribí. Ahora deshago
> este commit de prueba.

**Comandos de apoyo:**
```powershell
# Crear el archivo de demostración (o pegar el código en VS Code)
@'
import os
import json
def   calcular_calorias( porciones,calorias_por_porcion ):
    total=porciones*calorias_por_porcion
    mensaje = f'Total calculado'
    return {'total':total,'mensaje':mensaje}
'@ | Set-Content -Encoding ascii src/plan_nutricional/demo_formato.py

git add src/plan_nutricional/demo_formato.py
git commit -m "demo: formateo"
git show HEAD:src/plan_nutricional/demo_formato.py      # muestra la versión corregida

# Deshacer la demostración
git reset -q --soft HEAD~1
git rm -q --cached src/plan_nutricional/demo_formato.py
Remove-Item src/plan_nutricional/demo_formato.py
```

---

## Escena 3 — Hook pre-commit: pruebas unitarias (40 s)

**Pantalla:** la terminal.

**Decir:**
> El mismo hook, después del lint y el formateo, ejecuta todas las pruebas unitarias. Si alguna falla, el commit
> no se crea. Lo demuestro con una prueba que falla a propósito: la agrego, intento hacer commit y el hook la
> detecta. Aparece el test que falló y el mensaje de Husky indicando que el pre-commit falló, así que el commit se
> cancela. Esto garantiza que nunca llegue al repositorio código que rompe las pruebas.

**Comandos de apoyo:**
```powershell
@'
def test_demo():
    assert 1 == 2
'@ | Set-Content -Encoding ascii tests/unit/test_demo.py

git add tests/unit/test_demo.py
git commit -m "demo: test roto"       # se cancela: FAILED + "husky - pre-commit script failed"

# Deshacer la demostración
git rm -q --cached tests/unit/test_demo.py
Remove-Item tests/unit/test_demo.py
```

---

## Escena 4 — Ramas protegidas (30 s)

**Pantalla:** la terminal y luego GitHub, en Settings → Rules → Rulesets → `proteger-main-develop`.

**Decir:**
> Las ramas principales, main y develop, están bloqueadas para commits directos. Si intento hacer push directo a
> main, GitHub lo rechaza. La regla está configurada con un ruleset: exige un pull request, exige que el check de
> Build esté en verde, y bloquea el force push y el borrado de la rama. Todo cambio entra por pull request.

**Comandos de apoyo:**
```powershell
git switch main
git pull
git commit --allow-empty -m "demo: push directo"
git push origin main                  # rechazado por el ruleset

# Deshacer la demostración
git reset -q --soft HEAD~1            # quita el commit vacío local
git switch feature/demo-video
```

---

## Escena 5 — Build en el pull request (60 s)

**Pantalla:** GitHub, el pull request de la rama de trabajo hacia `develop` y la pestaña Checks / Actions con el
workflow **Build**.

**Decir:**
> Ahora el flujo después del commit. Subo mi rama de trabajo y abro un pull request hacia develop. En ese momento
> arranca el workflow Build. Está configurado para ejecutarse solamente cuando se abre un pull request, cuando se
> suben commits nuevos a él o cuando se solicita un review; un push normal no lo dispara.
>
> El Build tiene un solo job con estos pasos: instala las dependencias con uv usando el lockfile; compila el
> código fuente con compileall y empaqueta el proyecto con uv build; verifica el formato y el linter con Ruff;
> ejecuta las pruebas unitarias midiendo la cobertura; y finalmente envía el análisis a SonarCloud.

**Comandos de apoyo:**
```powershell
git push -u origin feature/demo-video
gh pr create --base develop --head feature/demo-video --title "Demo del ciclo CI/CD" --body "Cambio para el video"
gh pr checks --watch
```

---

## Escena 6 — SonarCloud y cobertura (40 s)

**Pantalla:** SonarCloud, el proyecto `ms-plan-nutricional-mod-6`: Quality Gate, cobertura y el análisis del
pull request.

**Decir:**
> En SonarCloud se ve el resultado del análisis estático: el Quality Gate, los bugs, las vulnerabilidades y los
> code smells. También aparece la cobertura de código: el reporte que genera pytest en el Build se sube junto con
> el análisis, y la cobertura de las pruebas unitarias está por encima del ochenta por ciento, que es el umbral
> mínimo que exige el proyecto.

---

## Escena 7 — Release con dos jobs (60 s)

**Pantalla:** GitHub. Merge del pull request de `develop` hacia `main`; luego Actions con el workflow **Release**
y sus dos jobs.

**Decir:**
> Cuando se decide hacer el release, se aprueba y se mergea el pull request de develop hacia main. Ese merge es un
> push a main, y es lo único que dispara el workflow Release.
>
> El Release tiene dos jobs. El primero, Compilación y tests, vuelve a compilar el código, ejecuta las pruebas y
> construye la imagen Docker del servicio, que publica en Docker Hub con dos etiquetas: latest y el hash del
> commit. El segundo job, Release, depende del primero: solo corre si la compilación y las pruebas pasaron.

**Comandos de apoyo:**
```powershell
gh pr create --base main --head develop --title "Release demo CI/CD" --body "Release"
gh run watch
```

---

## Escena 8 — Release en la máquina virtual (45 s)

**Pantalla:** el log del job `Release en EC2 (SSH + Docker)` y después el navegador en `http://<IP>:8000/health`.

**Decir:**
> El job de release se conecta por SSH a una máquina virtual en AWS EC2. Copia los archivos de despliegue y
> ejecuta el script deploy.sh, que descarga la nueva imagen, aplica las migraciones de la base de datos con
> Alembic y levanta la API con Docker Compose. Al final verifica que la API responda en su endpoint de salud y
> que la herramienta de monitoreo esté activa. En el navegador se ve que la API de producción está disponible,
> junto con el estado de su base de datos.

**Comandos de apoyo:**
```powershell
curl.exe http://<IP>:8000/health
```

---

## Escena 9 — Monitoreo de producción (45 s)

**Pantalla:** el resumen del run de Release con los últimos logs; luego Dozzle en `http://<IP>:8080`: login y los
logs en vivo de `plan_nutricional_api` mientras se hace una petición.

**Decir:**
> Después del release viene el monitoreo. El mismo workflow deja en su resumen los últimos logs de la API. Para
> verlos en vivo, en el servidor corre Dozzle, un visor web de los logs de los contenedores Docker, protegido con
> usuario y contraseña. Entro, selecciono el contenedor de la API y hago una petición al servicio: el log aparece
> en tiempo real. Además, todos los contenedores rotan sus logs para no llenar el disco del servidor.

**Comandos de apoyo:**
```powershell
curl.exe http://<IP>:8000/health      # genera una línea de log para verla en Dozzle
ssh -i "<ruta>\clave.pem" ubuntu@<IP> "bash ~/ms-plan-nutricional/deploy/logs.sh plan_nutricional_api --tail=20 --no-color"
```

---

## Escena 10 — Cierre (20 s)

**Pantalla:** el README con los badges en verde.

**Decir:**
> Ese es el ciclo completo de ms-plan-nutricional: antes del commit, lint, formateo y pruebas unitarias; en cada
> pull request, compilación, pruebas y análisis en SonarCloud con cobertura; al mergear a main, release automático
> a AWS con Docker por SSH; y después, monitoreo de los logs de producción con Dozzle. Gracias.
