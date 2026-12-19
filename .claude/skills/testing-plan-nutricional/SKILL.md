---
name: testing-plan-nutricional
description: Convenciones de testing de ms-plan-nutricional — patrón AAA, naming en español, cómo doblar los puertos de repositorio con AsyncMock, y cómo medir cobertura con uv. Úsala al escribir, revisar o depurar cualquier test del proyecto.
---

# Convenciones de testing — ms-plan-nutricional

## 1. Dónde va cada test

| Qué se prueba | Dónde vive el test | Qué doble se usa |
|---|---|---|
| Value Object, entidad, Aggregate Root | `tests/unit/domain/` | ninguno — objetos reales |
| Caso de uso (`use_cases/*.py`) | `tests/unit/application/` | `AsyncMock(spec=<PuertoABC>)` |
| Mappers, tabla excepción→HTTP, composición de la app | `tests/unit/presentation/` | ninguno — funciones puras y `FastAPI()` desnudo, **sin base de datos** |
| Infraestructura sin I/O (consumidor, relay, reloj, mapeo ORM) | `tests/unit/infrastructure/` | ninguno — sin red ni base |
| **Cuerpos** de endpoint y SQL de los repositorios | `tests/integration/` | ninguno — PostgreSQL real |

Fixtures compartidas: `tests/conftest.py` (unitarias: `construir_plan`,
`construir_plantilla`, `necesidad`, `receta_catalogo`, `reloj_fijo`, `plan_repo_mock`,
`catalogo_repo_mock`, `plantilla_repo_mock`, `asesoramiento_repo_mock`) y
`tests/integration/conftest.py` (integración: `cliente`, `fabrica_sesion`,
`paciente_asesorado`). Son mundos separados: las de integración no usan los
builders ni los mocks de las unitarias.

**Regla para elegir:** si lo que se prueba es una *regla de negocio*, va en
`tests/unit/` con mocks. Si lo que se prueba es el *cableado entre capas* — que
el ORM persiste bien, que un error de dominio sale como 409 en una petición
real, que el `rollback` funciona — va en `tests/integration/`. Nunca se repite
una regla de negocio en integración: ahí ya está cubierta y el test sería más
lento sin aportar nada.

**Matiz sobre `presentation/` e `infrastructure/`.** Que una capa sea "externa"
no la convierte automáticamente en territorio de integración. Lo que marca la
frontera es si hace **I/O**:

- `schemas/mappers.py` son funciones puras dominio→Pydantic. Unitarias.
- Los manejadores de `exception_handlers.py` son closures sin `request`; se
  recuperan de `app.exception_handlers[<Excepcion>]` sobre un `FastAPI()` vacío
  y se invocan directamente. Unitarias. Que FastAPI **enrute** de verdad esa
  excepción durante una petición sigue siendo integración.
- Un repositorio ejecutando SQL o un endpoint atendiendo HTTP: integración,
  siempre.

**Prohibido en `tests/unit/`:** doblar `AsyncSession`, simular resultados de
SQLAlchemy o levantar un cliente HTTP. Si un test necesita cualquiera de esas
tres cosas, está en la carpeta equivocada.

Ver la sección 8 para el patrón de las pruebas de integración.

## 2. Patrón AAA y naming

Nombre: `test_<accion>_<condicion>_<resultado_esperado>`, en español.

```python
def test_vaciar_dia_fuera_de_duracion_lanza_error(construir_plan):
    # Arrange
    plan = construir_plan()  # 15 días

    # Act / Assert
    with pytest.raises(DiaFueraDeDuracionError):
        plan.vaciar_dia(16)
```

Cuando Act y Assert son la misma línea (`pytest.raises`), se fusionan los
comentarios en `# Act / Assert`.

## 3. Qué es un mock y por qué se usa aquí

Los casos de uso reciben un repositorio por inyección de dependencias. El
repositorio real habla con PostgreSQL: usarlo en una prueba unitaria obligaría a
levantar la base de datos y haría el test lento y frágil.

Un **mock** es un objeto falso que ocupa el lugar de esa dependencia. Permite dos
cosas:

```python
# (a) Controlar qué devuelve la dependencia
plan_repo_mock.obtener_por_id.return_value = plan

# (b) Verificar cómo se la usó
plan_repo_mock.obtener_por_id.assert_awaited_once_with(plan.id)
plan_repo_mock.guardar.assert_awaited_once_with(plan)
```

`AsyncMock` es la variante para dependencias asíncronas (sus métodos se pueden
`await`). Los cuatro puertos del proyecto (`PlanNutricionalRepository`,
`RecetaCatalogoRepository`, `PlantillaPlanRepository`, `AsesoramientoRepository`)
son 100 % `async`.

**`spec=` es obligatorio.** `AsyncMock(spec=PlanNutricionalRepository)` obliga al
mock a exponer exactamente los métodos del puerto. Sin `spec`, escribir
`repo.obtner_por_id(...)` devolvería otro mock y el test pasaría en verde
ocultando el error.

### Cheatsheet

| Necesito… | Cómo |
|---|---|
| Que devuelva un valor fijo | `mock.metodo.return_value = plan` |
| Que devuelva "no existe" | `mock.metodo.return_value = None` |
| Un valor distinto por llamada | `mock.metodo.side_effect = [a, b, None]` |
| Que lance una excepción | `mock.metodo.side_effect = ErrorDeDominio(...)` |
| Verificar una llamada exacta | `mock.metodo.assert_awaited_once_with(id)` |
| Verificar que NO se llamó | `mock.metodo.assert_not_awaited()` |
| Contar llamadas | `mock.metodo.await_count == 2` |
| Verificar varias llamadas | `mock.metodo.assert_has_awaits([call(a), call(b)])` |
| Inspeccionar el argumento guardado | `mock.guardar.await_args.args[0]` |

> Nota: para `AsyncMock` se usan las variantes `*_awaited_*`
> (`assert_awaited_once_with`), no `assert_called_once_with`.

## 4. Patrón de test de un caso de uso

Los casos de uso que modifican un plan siguen la misma forma: `obtener_por_id`
→ si `None` lanzar → método de dominio → `guardar`. Por tanto, todos se prueban
igual (de `tests/unit/application/test_agregar_tiempo_comida.py`):

```python
async def test_agregar_un_tiempo_de_comida_valido_lo_devuelve_y_persiste_el_plan(
    plan_repo_mock, construir_plan
):
    # Arrange
    plan = construir_plan()
    plan_repo_mock.obtener_por_id.return_value = plan
    caso_de_uso = AgregarTiempoComidaUseCase(plan_repo_mock)

    # Act
    tiempo = await caso_de_uso.ejecutar(
        AgregarTiempoComidaCommand(
            plan_id=plan.id, numero_dia=1, tipo=TipoTiempoComida.DESAYUNO
        )
    )

    # Assert
    assert tiempo.tipo is TipoTiempoComida.DESAYUNO
    plan_repo_mock.obtener_por_id.assert_awaited_once_with(plan.id)
    plan_repo_mock.guardar.assert_awaited_once_with(plan)
```

Los de creación no cargan un plan: `CrearPlanUseCase(repo, asesoramientos)` y
`CrearPlanDesdePlantillaUseCase(plan_repo, plantilla_repo, catalogo_repo, asesoramientos)`
llaman a `PlanNutricional.crear()` y después consultan I-P8 con
`asesoramientos.tiene_asesoramiento_habilitado(paciente_id)`. El doble
`asesoramiento_repo_mock` devuelve `True` por defecto; para probar la rama de
error, `asesoramiento_repo_mock.tiene_asesoramiento_habilitado.return_value = False`
y se espera `AsesoramientoNoHabilitadoError` sin `guardar`.

Y **cada rama de error** debe comprobar que no se persistió nada:

```python
    with pytest.raises(PlanNoEncontradoError):
        await caso_de_uso.ejecutar(cmd)

    plan_repo_mock.guardar.assert_not_awaited()
```

Con varios repositorios inyectados se puede además verificar el **corto-circuito**:
si el plan no existe, el catálogo ni siquiera debería consultarse
(`catalogo_repo_mock.obtener_por_id.assert_not_awaited()`).

Ejemplos completos ya escritos:
- `tests/unit/application/test_agregar_tiempo_comida.py` — patrón de referencia.
- `tests/unit/application/test_crear_plan.py` — I-P8 con `asesoramiento_repo_mock` y prioridad de `ID_INVALIDO`.
- `tests/unit/application/test_agregar_receta_desde_catalogo.py` — dos mocks, tres ramas de error, valores por defecto.
- `tests/unit/application/test_crear_plan_desde_plantilla.py` — cuatro mocks, `side_effect`, `assert_has_awaits`.

## 5. Invariantes del dominio que conviene recordar

- `DuracionPlan` solo admite **15 o 30** días.
- El plan nace con los días `1..N` (I-P) y no tiene `agregar_dia`: operar sobre un
  día fuera de `1..N` lanza `DiaFueraDeDuracionError`; `vaciar_dia` quita sus tiempos.
- I-P8: crear un plan exige el asesoramiento del paciente; lo comprueban los casos
  de uso de creación, no el agregado (`AsesoramientoNoHabilitadoError`).
- Transiciones: `ACTIVO → {FINALIZADO, CANCELADO}`; FINALIZADO y CANCELADO son
  terminales. Cualquier otra lanza `TransicionEstadoInvalidaError`.
- Un plan no ACTIVO lanza `PlanNoModificableError` ante cualquier modificación.
- `plan.dias`, `dia.tiempos_comida` y `tiempo.recetas` devuelven **copias
  defensivas**: mutar lo devuelto no altera el agregado (y eso es un test válido).
- `TiempoComida.agregar_receta` compara nombres en minúsculas → duplicado
  case-insensitive.
- `PlantillaPlan` **no** tiene ciclo de vida: siempre es editable.

## 6. Comandos

```powershell
# Suite completa (unitarias + integración)
uv run pytest -q

# Solo unitarias / solo integración
uv run pytest tests/unit -q
uv run pytest tests/integration -v

# Un archivo, con detalle
uv run pytest tests/unit/domain/test_plan_nutricional.py -v

# Filtrar por nombre
uv run pytest -k "duplicado" -v

# COBERTURA DE LA CAPA UNITARIA — la medición oficial del taller (>= 80 %)
uv run pytest tests/unit --cov --cov-report=term-missing `
    --cov-report=html:htmlcov-unit --cov-report=xml:coverage-unit.xml
Start-Process .\htmlcov-unit\index.html

# Cobertura de la suite completa (requiere PostgreSQL levantado)
uv run pytest --cov --cov-report=term-missing --cov-report=html:htmlcov
Start-Process .\htmlcov\index.html
```

Cobertura configurada en `pyproject.toml`: mide el paquete `plan_nutricional`
completo — no se excluyen `infrastructure/` ni `presentation/`; solo se omiten los `__init__.py`.

**Umbral `fail_under = 80`.** La suite falla si la cobertura baja del mínimo
exigido. Se aplica a *cualquier* invocación con `--cov`, así que medir una sola
subcarpeta (`tests/unit/domain --cov`) fallará aunque sus tests pasen: no es un
error, es que el denominador sigue siendo el paquete entero. La medición oficial
es siempre `tests/unit` completo.

**Dos números, dos significados.** La suite completa da más cobertura que
`tests/unit`, y la diferencia no es ruido: parte de la cobertura que aporta la suite
unitaria sobre `infrastructure/` y `presentation/` es **de cableado** (líneas de
módulo: declaraciones de ruta, columnas del ORM, campos Pydantic, que se
ejecutan al importar). Los *cuerpos* de los repositorios y de los endpoints solo
los recorren las pruebas de integración. Al reportar cobertura, no presentes la
cifra unitaria como si los repositorios estuvieran probados.

## 7. Errores frecuentes

- **`AsyncMock()` sin `spec`** → los typos pasan silenciosos. Siempre `spec=`.
- **Cobertura en 0 %** → falta la instalación editable: ejecuta `uv sync`.
- **`assert_called_once_with` en un `AsyncMock`** → usa `assert_awaited_once_with`.
- **Olvidar el orden de los parámetros** de `CrearPlanDesdePlantillaUseCase`:
  es `(plan_repo, plantilla_repo, catalogo_repo, asesoramientos)`; el de
  `CrearPlanUseCase` es `(repo, asesoramientos)`.
- **Tests dependientes de la fecha actual** → usa fechas fijas.
- **Cambiar el estado del plan antes de agregarle días** en un builder: un plan
  no ACTIVO no admite cambios (por eso `construir_plan` cambia el estado al
  final).
- **Escribir una prueba de integración con mocks** → si hay un `AsyncMock`, no es
  una prueba de integración. Se cambia de carpeta o se quita el mock.

## 8. Pruebas de integración

Viven en `tests/integration/` y son otro mundo: sin mocks, contra la API y
PostgreSQL reales. Sus convenciones están en su propia skill:

```
/integration-testing-plan-nutricional
```

Lo mínimo que conviene saber desde aquí:

- Llevan `pytestmark = pytest.mark.integration` y usan la fixture `cliente`
  (`httpx.AsyncClient` sobre la app FastAPI real); `fabrica_sesion` lee la base
  en la misma transacción, y todo test que crea un plan pide `paciente_asesorado`
  (I-P8).
- Corren sobre `db_plan_nutricional` —la misma de desarrollo— **sin ensuciarla**:
  cada test va dentro de una transacción que se revierte al terminar. Nunca
  añadas un `TRUNCATE` ahí.
- Nunca repitas en integración una regla de negocio ya cubierta en unitarias.

Para escribirlas, el subagente es `integration-test-writer` (el `test-writer` de
este proyecto solo hace unitarias).
