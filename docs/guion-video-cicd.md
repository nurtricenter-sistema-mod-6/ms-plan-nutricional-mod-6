# Guion del video — CI/CD de ms-plan-nutricional (Tarea 4, Módulo 6)

Duración estimada: 6 minutos. Cada escena tiene lo que se ve en pantalla (**Pantalla**) y el texto para leer en
voz alta (**Decir**). Los comandos de apoyo están al final de cada escena.

> Sustituir `<IP>` por la IP pública actual de la EC2 (la del secret `SSH_HOST`). Sin Elastic IP, cambia cada vez
> que la instancia se enciende.

## Antes de grabar

- [ ] EC2 `ms-plan-nutricional-mod-6` encendida y el secret `SSH_HOST` con su IP pública actual.
- [ ] Security Group con los puertos 8000 (API) y 8080 (Dozzle) abiertos.
- [ ] Ruleset de `main` y `develop` activo en GitHub.
- [ ] Contraseña de Dozzle a mano (`grep DOZZLE_PASSWORD ~/ms-plan-nutricional/.env` en la EC2).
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

## Escena 2 — Hook pre-commit: formateo (45 s)

**Pantalla:** VS Code con `.husky/pre-commit` y la sección `lint-staged` de `package.json`. Luego la terminal.

**Decir:**
> Empiezo por lo que pasa antes del commit. Uso Husky para instalar el hook de git y lint-staged para trabajar
> solo sobre los archivos que están en staging. A cada archivo Python le aplica primero `ruff format`, que lo
> formatea, y después `ruff check --fix`, que corrige los problemas del linter.
>
> Para demostrarlo, creo un archivo con un formato incorrecto: espacios de más y comillas simples. Lo agrego y
> hago commit. Como se ve, el hook lo formateó y lo volvió a agregar: el archivo que quedó en el commit ya tiene
> el formato correcto. Ahora deshago este commit de prueba.

**Comandos de apoyo:**
```bash
printf "x = {  'a':1 }\n" > src/plan_nutricional/_demo.py
git add src/plan_nutricional/_demo.py
git commit -m "demo: formateo"
git show HEAD:src/plan_nutricional/_demo.py      # muestra: x = {"a": 1}
git reset -q --soft HEAD~1 && git rm -q --cached src/plan_nutricional/_demo.py && rm src/plan_nutricional/_demo.py
```

---

## Escena 3 — Hook pre-commit: pruebas unitarias (40 s)

**Pantalla:** la terminal.

**Decir:**
> El mismo hook, después del formateo, ejecuta todas las pruebas unitarias. Si alguna falla, el commit no se
> crea. Lo demuestro con una prueba que falla a propósito: la agrego, intento hacer commit y el hook la detecta.
> Aparece el test que falló y el mensaje de Husky indicando que el pre-commit falló, así que el commit se
> cancela. Esto garantiza que nunca llegue al repositorio código que rompe las pruebas.

**Comandos de apoyo:**
```bash
printf 'def test_demo():\n    assert 1 == 2\n' > tests/unit/test_demo.py
git add tests/unit/test_demo.py
git commit -m "demo: test roto"                  # se cancela: FAILED + "husky - pre-commit script failed"
git rm -q --cached tests/unit/test_demo.py && rm tests/unit/test_demo.py
```

---

## Escena 4 — Ramas protegidas (30 s)

**Pantalla:** la terminal y luego GitHub, en Settings → Rules → Rulesets.

**Decir:**
> Las ramas principales, main y develop, están bloqueadas para commits directos. Si intento hacer push directo a
> main, GitHub lo rechaza. La regla está configurada con un ruleset: exige un pull request, exige que el check de
> Build esté en verde, y bloquea el force push y el borrado de la rama. Todo cambio entra por pull request.

**Comandos de apoyo:**
```bash
git switch main
git commit --allow-empty -m "demo: push directo"
git push origin main                             # rechazado por el ruleset
git reset -q --soft HEAD~1                       # deshace el commit vacío local
git switch -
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
```bash
git push -u origin feature/cicd-tarea-4
gh pr create --base develop --title "CI/CD tarea 4" --body "Ciclo CI/CD completo"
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
```bash
curl http://<IP>:8000/health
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
```bash
curl http://<IP>:8000/health                                  # genera una línea de log para verla en Dozzle
ssh -i clave.pem ubuntu@<IP> 'bash ~/ms-plan-nutricional/deploy/logs.sh plan_nutricional_api --tail=20'
```

---

## Escena 10 — Cierre (20 s)

**Pantalla:** el README con los badges en verde.

**Decir:**
> Ese es el ciclo completo de ms-plan-nutricional: antes del commit, formateo y pruebas unitarias; en cada pull
> request, compilación, pruebas y análisis en SonarCloud con cobertura; al mergear a main, release automático a
> AWS con Docker por SSH; y después, monitoreo de los logs de producción con Dozzle. Gracias.
