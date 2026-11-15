# ms-plan-nutricional — BC3 Planificación Nutricional

**Sistema:** NUR-TRICENTER — Sistema Integral de Gestión Nutricional  
**Responsable:** Luis Humberto Navarro Ribeiro  
**Bounded Context:** BC3 – Planificación Nutricional  
**Repositorio:** _<!-- TODO: reemplazar por la URL del repositorio GitHub -->_ `https://github.com/luishumbertonavarro/ms-plan-nutricional`

Microservicio desarrollado aplicando **Domain Driven Design (DDD)**, **Arquitectura Limpia (Clean Architecture)**
y **CQRS**, con separación estricta de comandos (escritura) y consultas (lectura). Expone una **API REST**
(FastAPI) que da acceso a todas sus funcionalidades. No incluye frontend, según lo permitido por el enunciado.

---

## Descripción

Este microservicio gestiona los **planes de alimentación personalizados** asignados a cada paciente.
El nutricionista elabora un plan estructurado por días, donde cada día contiene distintos tiempos
de comida (desayuno, almuerzo, cena, etc.) y cada tiempo de comida tiene asignadas una o varias
recetas con su porción correspondiente.

---

## Bounded Context y Lenguaje Ubicuo

| Término | Definición |
|---|---|
| **Plan Nutricional** | Programa alimenticio personalizado asignado a un paciente, con duración de 15 o 30 días. |
| **Plan Día** | Representación de un día dentro del plan, identificado por su número de día. |
| **Tiempo de Comida** | Ingesta diaria definida en el plan: desayuno, almuerzo, cena, etc. |
| **Receta** | Preparación culinaria específica asignada a un tiempo de comida. |
| **Porción** | Cantidad y unidad de una receta asignada al paciente (ej. 200 gr, 1 unidad). |
| **Necesidad Nutricional** | Requerimientos calóricos y de macronutrientes específicos del paciente. |
| **Duración del Plan** | Período válido del plan: solo se permiten 15 o 30 días. |
| **Recomendación Nutricional** | Indicaciones del nutricionista que guían la composición del plan. |
| **Estado del Plan** | Situación actual del plan: ACTIVO, FINALIZADO o CANCELADO. |
| **Receta de Catálogo** | Receta reutilizable, independiente de cualquier plan o plantilla, que sirve de fuente para poblar recetas en planes y plantillas. |
| **Plantilla de Plan** | Estructura base reutilizable de días/tiempos de comida/recetas (referenciando el catálogo) que el nutricionista usa para generar planes personalizados por paciente. |

---

## Historias de Usuario cubiertas

| HU | Requisito | Método del dominio |
|----|-----------|-------------------|
| HU-13 | Crear plan alimenticio personalizado (15/30 días) con recetas por tiempo de comida | `PlanNutricional.crear()` (nace con sus días 1..N) + `agregar_tiempo_comida()`/`agregar_receta()` |
| HU-14 | Gestionar catálogo de recetas reutilizables en distintos planes | `RecetaCatalogo` (CRUD en `/catalogo-recetas`) + `AgregarRecetaDesdeCatalogoUseCase` |
| HU-15 | Asignar plan base al paciente y personalizarlo | `CrearPlanDesdePlantillaUseCase` (copia la estructura de una `PlantillaPlan`; el plan resultante queda `ACTIVO` y editable) |
| HU-16 | Consultar recetas de un plan para un día específico | `GET /planes/{id}` → estructura anidada `dias → tiempos_comida → recetas` |
| HU-17 | Gestionar planes alimentarios base (plantillas) | CRUD sobre `PlantillaPlan` en `/plantillas` |
| HU-18 | Consultar plan de alimentación actual desde la app | `GET /planes/paciente/{paciente_id}` |

---

## Diagrama de Clases

```mermaid
classDiagram
    direction TB

    class PlanNutricional {
        +UUID id
        +UUID paciente_id
        +date fecha_inicio
        +date fecha_fin
        +EstadoPlan estado
        +crear(paciente_id, fecha_inicio, duracion, necesidad, recomendacion) PlanNutricional$
        +vaciar_dia(numero_dia)
        +agregar_tiempo_comida(numero_dia, tipo) TiempoComida
        +eliminar_tiempo_comida(numero_dia, tipo)
        +agregar_receta(numero_dia, tipo, nombre, descripcion, instrucciones, cantidad, unidad) Receta
        +eliminar_receta(numero_dia, tipo, receta_id)
        +cambiar_estado(nuevo_estado)
        +modificar_recomendacion(texto)
        +finalizar()
        +cancelar()
    }

    class PlanDia {
        +UUID id
        +int numero_dia
        +agregar_tiempo_comida(tipo) TiempoComida
        +eliminar_tiempo_comida(tipo)
    }

    class TiempoComida {
        +UUID id
        +TipoTiempoComida tipo
        +agregar_receta(receta)
        +eliminar_receta(receta_id)
    }

    class Receta {
        +UUID id
        +str nombre
        +str descripcion
        +str instrucciones
        +Porcion porcion
    }

    class NecesidadNutricional {
        <<Value Object>>
        +float calorias
        +float proteinas
        +float grasas
        +float carbohidratos
    }

    class DuracionPlan {
        <<Value Object>>
        +int dias
    }

    class RecomendacionNutricional {
        <<Value Object>>
        +str texto
    }

    class Porcion {
        <<Value Object>>
        +float cantidad
        +str unidad
    }

    class EstadoPlan {
        <<Enumeration>>
        ACTIVO
        FINALIZADO
        CANCELADO
    }

    class TipoTiempoComida {
        <<Enumeration>>
        DESAYUNO
        MEDIA_MANANA
        ALMUERZO
        MERIENDA
        CENA
        MEDIA_NOCHE
    }

    PlanNutricional "1" *-- "1..*" PlanDia : contiene
    PlanNutricional --> NecesidadNutricional : define
    PlanNutricional --> DuracionPlan : tiene
    PlanNutricional --> RecomendacionNutricional : tiene
    PlanNutricional --> EstadoPlan : tiene

    PlanDia "1" *-- "1..*" TiempoComida : contiene
    TiempoComida --> TipoTiempoComida : tiene
    TiempoComida "1" *-- "1..*" Receta : contiene
    Receta --> Porcion : tiene
```

> **Leyenda:**  
> `*--` composición (el hijo no existe sin el padre) · `-->` uso/asociación  
> `<<Value Object>>` inmutable y sin identidad propia · `$` método de fábrica (classmethod)

---

## Catálogo de Recetas y Plantillas de Plan

Dos agregados adicionales, independientes de `PlanNutricional`, que habilitan la reutilización (HU-14, HU-15, HU-17):

- **`RecetaCatalogo`**: receta reutilizable, con su propio ciclo de vida (`activa`/`inactiva`). Sirve de fuente
  tanto para agregar recetas a un plan de paciente (`.../recetas/desde-catalogo`) como para las plantillas.
- **`PlantillaPlan`**: estructura base de días → tiempos de comida → recetas, donde cada receta es siempre
  una *referencia* a `RecetaCatalogo` (nunca texto libre) — esto fuerza la reutilización real. No tiene
  ciclo de vida ACTIVO/FINALIZADO/CANCELADO: es catálogo, siempre editable.
- **`CrearPlanDesdePlantillaUseCase`**: genera un `PlanNutricional` para un paciente copiando la estructura
  de una `PlantillaPlan` (resolviendo cada receta contra el catálogo). El plan resultante queda `ACTIVO`,
  por lo que el nutricionista puede seguir personalizándolo con los casos de uso normales de `PlanNutricional`.

```mermaid
classDiagram
    direction TB

    class RecetaCatalogo {
        +UUID id
        +str nombre
        +str descripcion
        +str instrucciones
        +Porcion porcion_default
        +bool activa
        +crear(nombre, descripcion, instrucciones, cantidad, unidad) RecetaCatalogo$
        +actualizar(nombre, descripcion, instrucciones, cantidad, unidad)
        +activar()
        +desactivar()
    }

    class PlantillaPlan {
        +UUID id
        +str nombre
        +str descripcion
        +DuracionPlan duracion
        +crear(nombre, descripcion, duracion) PlantillaPlan$
        +agregar_dia(numero_dia) PlantillaDia
        +eliminar_dia(numero_dia)
        +agregar_tiempo_comida(numero_dia, tipo) PlantillaTiempoComida
        +eliminar_tiempo_comida(numero_dia, tipo)
        +agregar_receta(numero_dia, tipo, receta_catalogo_id, cantidad, unidad) PlantillaReceta
        +eliminar_receta(numero_dia, tipo, receta_id)
    }

    class PlantillaDia {
        +UUID id
        +int numero_dia
    }

    class PlantillaTiempoComida {
        +UUID id
        +TipoTiempoComida tipo
    }

    class PlantillaReceta {
        +UUID id
        +UUID receta_catalogo_id
        +Porcion porcion
    }

    PlantillaPlan "1" *-- "1..*" PlantillaDia : contiene
    PlantillaDia "1" *-- "1..*" PlantillaTiempoComida : contiene
    PlantillaTiempoComida "1" *-- "0..*" PlantillaReceta : contiene
    PlantillaReceta --> RecetaCatalogo : referencia (nunca texto libre)
```

---

## Reglas de Negocio e Invariantes

### Invariantes del agregado (siempre se cumplen)

- Todo `PlanNutricional` pertenece a exactamente un paciente (`paciente_id`).
- Todo `PlanNutricional` tiene exactamente los días `1..N`, con `N` su duración (I-P, S18).
- Todo `PlanDia` pertenece a un único `PlanNutricional`.
- Todo `TiempoComida` pertenece a un único `PlanDia`.
- Toda `Receta` pertenece a un único `TiempoComida`.
- Una `Porcion` siempre debe ser válida (cantidad > 0).

### Reglas de negocio

| Regla | Descripción |
|---|---|
| Duración válida | Solo se permiten planes de 15 o 30 días (`DuracionPlan`) |
| Días 1..N | El plan nace con sus N días; no se agregan ni se borran, se llenan o se vacían |
| Sin recetas duplicadas | Un `TiempoComida` no puede tener la misma receta más de una vez |
| Plan no modificable si finalizado | No se pueden agregar ni quitar tiempos ni recetas, ni vaciar días, en un plan `FINALIZADO` o `CANCELADO` |
| Días dentro de la duración | Operar sobre un `numero_dia` fuera de `1..N` es un error de negocio (400) |
| Porción siempre positiva | La cantidad de una `Porcion` debe ser mayor que cero |
| Recomendación no vacía | `RecomendacionNutricional` no acepta texto vacío |
| Necesidad nutricional positiva | Ningún valor de `NecesidadNutricional` puede ser negativo |
| Receta de catálogo única por nombre | `catalogo_recetas.nombre` es único; el caso de uso lo comprueba (409) |
| Plantilla única por nombre | `plantillas_planes.nombre` es único; el caso de uso lo comprueba (409) |
| Receta de catálogo inactiva no reutilizable | No se puede agregar a un plan ni a una plantilla si `activa = False` |
| Plantillas solo referencian catálogo | `PlantillaReceta` guarda `receta_catalogo_id`, nunca texto libre de receta |
| Días de plantilla dentro de la duración | Igual que en `PlanNutricional`, pero aplicado a `PlantillaPlan` |

---

## Excepciones de Dominio

| Excepción | HTTP | Situación |
|---|---|---|
| `PlanNoEncontradoError` | 400 | No existe un plan con el ID indicado (D2: un id que no existe es 400) |
| `DiaNoEncontradoError` / `TiempoComidaNoEncontradoError` / `RecetaNoEncontradaError` | 400 | El día/tiempo/receta no existe dentro del plan |
| `RecetaCatalogoNoEncontradaError` | 400 | No existe la receta de catálogo indicada |
| `PlantillaNoEncontradaError` / `PlantillaDiaNoEncontradoError` / `PlantillaTiempoComidaNoEncontradoError` / `PlantillaRecetaNoEncontradaError` | 400 | El recurso de plantilla indicado no existe |
| `IdInvalidoError` | 400 | `paciente_id` en ceros (`ID_INVALIDO`, campo `pacienteId`) |
| `PlanNoModificableError` | 409 | El plan no está `ACTIVO` |
| `TransicionEstadoInvalidaError` | 409 | Cambio de estado no permitido |
| `TiempoComidaDuplicadoError` / `RecetaDuplicadaError` | 409 | Ya existe ese tiempo/receta en el plan |
| `RecetaCatalogoDuplicadaError` / `PlantillaDuplicadaError` | 409 | Ya existe una receta de catálogo / plantilla con ese nombre |
| `PlantillaDiaDuplicadoError` / `PlantillaTiempoComidaDuplicadoError` | 409 | Ya existe ese día/tiempo en la plantilla |
| `RecetaCatalogoInactivaError` | 409 | La receta de catálogo está desactivada |
| `DiaFueraDeDuracionError` / `PlantillaDiaFueraDeDuracionError` | 400 | El número de día está fuera de la duración del plan/plantilla |

El cuerpo de todo error es `{"codigo": ..., "mensaje": ...}`; el detalle completo está en la sección
«Adecuación a las reglas del sistema (P6)».

---

## Adecuación a las reglas del sistema (P6)

Cambios de la parte P6 del plan de adecuación (`../../odd/tasks/plan-adecuacion.md`,
`../../REGLAS-MINIMAS.md`). Mandan sobre lo que digan secciones anteriores de este README.

### El plan nace con sus días (S18, decisión D4)

- **Invariante I-P**: un `PlanNutricional` tiene siempre exactamente los días `1..N`, con `N` la
  duración (15 o 30). `PlanNutricional.crear()` los genera vacíos.
- `POST /planes/{id}/dias` **ya no existe** (404). Los días no se agregan: se llenan con tiempos
  de comida y recetas.
- `DELETE /planes/{id}/dias/{n}` **vacía** el día (quita sus tiempos de comida) y el día sigue en el plan.
- Un número de día fuera de `1..N` responde 400 `DIA_FUERA_DE_DURACION`.
- Crear un plan desde una plantilla llena los días que el plan ya trae.
- Las **plantillas** conservan su comportamiento: sus días se agregan y se borran a mano. Son
  catálogo (una estructura base parcial), no el plan del paciente.
- Los eventos no cambian de forma: `plan_nutricional.actualizado` sigue llevando la lista
  `dias`, que ahora trae también los días vacíos.

### Recetas como copia instantánea (S18 / K5, decisión D5)

Al agregar una receta al plan desde el catálogo, o al crear el plan desde una plantilla, la
receta **se copia** (nombre, descripción, instrucciones y porción) dentro del plan. El plan no
guarda el id del catálogo. Es una decisión: el plan de un paciente es un documento clínico que
no debe cambiar si mañana se edita o se desactiva la receta del catálogo. Por la misma razón,
`plan_nutricional.actualizado` publica la receta copiada con su propio `receta_id`.

### Autenticación y roles (S2, S3, S4; decisión D7)

La autenticación está **activada por defecto**. Apagarla exige `AUTH_HABILITADA=false`, solo en
desarrollo. Cada endpoint valida el JWT del api-gateway: el claim `rol` decide el permiso y, con
rol `paciente`, el claim `paciente_id` decide la pertenencia (sin ese claim, 403).

| Método | Ruta | Roles | Pertenencia |
|---|---|---|---|
| GET | `/health` | sin token (lo usa Consul) | — |
| POST | `/planes`, `/planes/desde-plantilla` | admin, nutricionista | — |
| GET | `/planes` (listado global de activos) | admin, nutricionista | — |
| GET | `/planes/{plan_id}` | admin, nutricionista, paciente | paciente: solo si el plan es suyo |
| GET | `/planes/paciente/{paciente_id}` | admin, nutricionista, paciente | paciente: solo su propio `paciente_id` |
| PATCH | `/planes/{plan_id}/recomendacion`, `/planes/{plan_id}/estado` | admin, nutricionista | — |
| POST / DELETE | `/planes/{plan_id}/dias/{n}/...` (vaciar día, tiempos, recetas) | admin, nutricionista | — |
| GET / POST / PATCH | `/catalogo-recetas/**` | admin, nutricionista | — |
| GET / POST / DELETE | `/plantillas/**` | admin, nutricionista | — |

### Respuestas (S27)

- Todo éxito responde **200 con cuerpo JSON** (nunca 201 ni 204). Las creaciones
  (`POST /planes`, `POST /planes/desde-plantilla`, `POST /catalogo-recetas`, `POST /plantillas`)
  y las escrituras que antes respondían 204 devuelven el agregado padre (plan, receta de
  catálogo o plantilla) igual que su GET; `tests/integration/test_respuestas_api.py` compara cada
  escritura con su GET.
- Los nombres JSON de HTTP son **camelCase** de entrada y de salida (`pacienteId`, `fechaInicio`,
  `fechaFin`, `duracionDias`, `recomendacionTexto`, `nuevoEstado`, `numeroDia`, `tiemposComida`,
  `recetaCatalogoId`, `plantillaId`, `fechaCreacion`, `fechaModificacion`…); un cuerpo en
  snake_case se rechaza con 400 `SOLICITUD_INVALIDA`, que nombra el campo en camelCase. Los
  parámetros de ruta y de query no cambian. Los eventos de integración siguen en snake_case (M7).
- `GET /health` es anónimo y responde 200 o 503 con
  `{"estado": "DISPONIBLE"|"NO_DISPONIBLE", "componentes": [{"nombre": "baseDeDatos", "estado": …}, {"nombre": "broker", "estado": …}]}`
  (H2); el componente `broker` aparece solo si `RABBITMQ_URL` está configurado.
- Un path con barra final (`/planes/`) responde 404 `RECURSO_NO_ENCONTRADO` en JSON, sin
  redirección 307.

### Errores (S19)

Todo error responde `{"codigo": "...", "mensaje": "..."}`. Ya no hay 422:

| Caso | HTTP | `codigo` |
|---|---|---|
| Regla de negocio (`DIA_FUERA_DE_DURACION`, `PLANTILLA_DIA_FUERA_DE_DURACION`, `FECHA_INICIO_FUERA_DE_RANGO`) | 400 | el de la regla |
| Recurso inexistente (`PLAN_NO_ENCONTRADO`, `DIA_NO_ENCONTRADO`, `TIEMPO_COMIDA_NO_ENCONTRADO`, `RECETA_NO_ENCONTRADA`, `RECETA_CATALOGO_NO_ENCONTRADA`, `PLANTILLA_*_NO_ENCONTRADO/A`; D2: un id que no existe es 400) | 400 | el del recurso |
| UUID mal formado en la ruta o la query · `paciente_id` en ceros (`IdInvalidoError`) | 400 | `ID_INVALIDO` («El identificador '{campo}' no tiene un formato válido.», campo en camelCase) |
| Cuerpo o parámetro inválido, texto más largo que su columna, número que no cabe | 400 | `SOLICITUD_INVALIDA` («El campo '{campo}' no tiene un valor válido.», campo en camelCase; «La solicitud no es válida.» si no hay campo) |
| `ValueError` de un objeto de valor | 400 | `VALOR_INVALIDO` (mensaje fijo «Un valor de la solicitud no es válido.») |
| Valor que la base rechaza (SQLSTATE 22, p. ej. carácter NUL) | 400 | `DATO_FUERA_DE_RANGO` |
| Sin token / token inválido o vencido | 401 | `NO_AUTENTICADO` (mensaje fijo del catálogo) |
| Rol insuficiente · `rol` que es una lista · paciente sin claim `paciente_id` · recurso de otro paciente | 403 | `ACCESO_DENEGADO` (mensaje fijo del catálogo; el motivo solo va al log) |
| Path inexistente (también con barra final) / método no permitido | 404 / 405 | `RECURSO_NO_ENCONTRADO` / `METODO_NO_PERMITIDO` |
| Conflicto (`PLAN_NO_MODIFICABLE`, `TRANSICION_ESTADO_INVALIDA`, `*_DUPLICADO/A`, `RECETA_CATALOGO_INACTIVA`) | 409 | el del conflicto |
| Nombre repetido en el catálogo o en las plantillas | 409 | `RECETA_CATALOGO_DUPLICADA`, `PLANTILLA_DUPLICADA` |
| Restricción de la base no prevista | 409 | `CONFLICTO_DE_DATOS` |
| Cuerpo mayor que 1 MiB (`MAX_TAMANO_SOLICITUD_BYTES`) / cuerpo que no es JSON | 413 / 415 | `SOLICITUD_DEMASIADO_GRANDE` / `TIPO_DE_CONTENIDO_NO_SOPORTADO` |
| Base de datos o broker inalcanzable | 503 | `SERVICIO_NO_DISPONIBLE` |
| Bug del servidor | 500 | `ERROR_INTERNO` (mensaje fijo, sin detalles) |

Los códigos y mensajes genéricos son los del catálogo común de `REGLAS-MINIMAS.md` §2.2 (D2.1),
en `presentation/api/errores_genericos.py`; el límite de tamaño y el tipo de contenido los aplica
el middleware `presentation/api/limites.py`. No hay concurrencia optimista (ninguna columna de
versión), así que `CONFLICTO_DE_CONCURRENCIA` no aplica.

Antes de S19 había 500 reales: nombre repetido en el catálogo o en una plantilla (restricción
única de la base), textos más largos que su columna y necesidades que desbordaban `NUMERIC(10,2)`.
Hoy los schemas declaran los límites de las columnas (`nombre` 200, `unidad` 50, macros
< 100 000 000, porciones < 10 000 000) y los casos de uso comprueban el nombre repetido. Los
repositorios hacen `flush()` dentro de la petición, así que un valor que la base rechaza llega
como 400/409 y nunca como un 2xx falso.

### Fechas de auditoría (S23, decisión D6)

`planes_nutricionales`, `catalogo_recetas` y `plantillas_planes` guardan `fecha_creacion` y
`fecha_modificacion` (`timestamptz`). Las fija la persistencia
(`infrastructure/persistence/auditoria.py`, `before_flush` con el reloj de America/La_Paz),
nunca un handler. Un cambio en un hijo (día, tiempo de comida, receta) mueve la
`fecha_modificacion` de su raíz. Las respuestas las devuelven con `-04:00`.

- Base nueva: `bd-ms-plan-nutricional.sql` ya trae las columnas.
- Base existente: aplicar una vez `migraciones/002_auditoria.sql`, que es aditivo (agrega las
  columnas, las rellena desde `created_at`/`updated_at` y conserva las viejas).

### Reloj del negocio (S21)

La fecha de negocio (por ejemplo `cancelado_el` de `plan_nutricional.cancelado`) se calcula en
America/La_Paz con un `Reloj` inyectable (`application/reloj.py`); el dominio la recibe del caso
de uso y nunca llama a `date.today()`.

### Mensajería: dead letters (M2, M3)

La cola `ms-plan-nutricional.eventos` se declara con `x-dead-letter-exchange =
nurtricenter.events.dlx` y su `ms-plan-nutricional.eventos.dlq`. Un mensaje que viola el
contrato va directo a la DLQ; un fallo transitorio se reintenta una vez y después va a la DLQ.
El inbox (`eventos_procesados`) se guarda en la misma transacción que el efecto del manejador.

> **Nota operativa.** RabbitMQ no cambia los argumentos de una cola existente. Si
> `ms-plan-nutricional.eventos` ya existe sin argumentos, el servicio falla al declararla
> (PRECONDITION_FAILED): hay que borrar esa cola una vez desde la consola de administración.

### Health (H2)

`GET /health` comprueba la base (`SELECT 1`) y, si `RABBITMQ_URL` está configurado, abre y cierra
una conexión con el broker. Responde 200 con `"estado": "DISPONIBLE"` o, si cualquiera de los
dos falla, 503 con `"estado": "NO_DISPONIBLE"`, y en `componentes` el estado de `baseDeDatos` y
`broker` (formato en «Respuestas (S27)»). Sin `RABBITMQ_URL` (desarrollo local) solo se comprueba la base,
porque entonces el servicio tampoco usa el broker.

---

## Datos de Otros Bounded Contexts (Mockups)

`ms-plan-nutricional` es **dueño exclusivo** de los datos de BC3 (Plan, Días, Tiempos, Recetas).
Los datos que **provienen de otros microservicios** se reciben a través de **interfaces (puertos)**
con implementaciones mock para desarrollo:

| Dato | Origen | Interfaz | Mock actual |
|---|---|---|---|
| Datos del paciente (nombre, código) | **ms-pacientes** (BC1) | `PacienteGateway` | `PacienteGatewayMock`; sin adaptador HTTP hacia ms-pacientes: A4 prohíbe el HTTP síncrono entre servicios y nadie lo llamaba (INC-5, opción A) |
| Confirmación de contrato activo | **ms-contratos** (BC4) | referenciado por ID (UUID) | campo `paciente_id` en `PlanNutricional` |

Cuando los microservicios externos estén disponibles, basta reemplazar los mocks por implementaciones HTTP
sin tocar el dominio.

---

## Value Objects — Validaciones

| Value Object | Campo | Restricción |
|---|---|---|
| `DuracionPlan` | `dias` | Solo acepta 15 o 30 |
| `NecesidadNutricional` | `calorias`, `proteinas`, `grasas`, `carbohidratos` | Ninguno puede ser negativo |
| `RecomendacionNutricional` | `texto` | No puede estar vacío |
| `Porcion` | `cantidad` | Debe ser mayor que cero |
| `Porcion` | `unidad` | Ejemplos: `gr`, `ml`, `unidad` |

---

## Arquitectura — DDD, Clean Architecture y CQRS

Cómo se aplica cada principio en el código:

| Principio | Aplicación en este microservicio |
|---|---|
| **Domain Driven Design** | Capa `domain/` en Python puro (sin frameworks): Aggregate Roots (`PlanNutricional`, `RecetaCatalogo`, `PlantillaPlan`), entidades hijas, Value Objects inmutables, excepciones de dominio e interfaces de repositorio/gateway. Las invariantes se protegen dentro del agregado. |
| **Arquitectura Limpia** | Dependencias apuntando hacia adentro: `presentation → application → domain`. El dominio no conoce FastAPI ni SQLAlchemy; la infraestructura implementa los puertos (repositorios/gateways) definidos en el dominio. |
| **CQRS** | Separación explícita entre **comandos** (`application/commands/` + casos de uso que mutan estado) y **consultas** (`application/queries/` + `*_queries.py` que solo leen). Cada caso de uso es una clase con una única responsabilidad. |

```
src/plan_nutricional/
├── domain/                              ← Python puro, sin frameworks
│   ├── model/
│   │   ├── plan_nutricional.py          # Aggregate Root
│   │   ├── plan_dia.py                  # Entidad
│   │   ├── tiempo_comida.py             # Entidad
│   │   ├── receta.py                    # Entidad
│   │   ├── receta_catalogo.py           # Aggregate Root — catálogo reutilizable
│   │   ├── plantilla_plan.py            # Aggregate Root — plantillas + entidades hijas
│   │   ├── value_objects.py             # NecesidadNutricional, DuracionPlan, RecomendacionNutricional, Porcion
│   │   └── enums.py                     # EstadoPlan, TipoTiempoComida
│   ├── exceptions/                      # plan_exceptions.py, catalogo_exceptions.py, plantilla_exceptions.py
│   ├── repositories/                    # PlanNutricionalRepository, RecetaCatalogoRepository, PlantillaPlanRepository
│   └── gateways/                        # PacienteGateway (interfaz hacia BC1)
├── application/
│   ├── commands/                        # Dataclasses de comandos
│   ├── queries/                         # Dataclasses de consultas
│   └── use_cases/                       # Un archivo por caso de uso (planes, catálogo y plantillas)
├── infrastructure/
│   ├── persistence/                     # ORM models + repositorios (plan, catálogo, plantilla)
│   └── gateways/                        # PacienteGatewayMock
└── presentation/
    └── api/
        ├── routers/                     # planes.py, catalogo_recetas.py, plantillas.py
        └── schemas/                     # Schemas Pydantic + mappers
```

---

## Cómo Ejecutar

> Se requiere tener la base de datos PostgreSQL activa antes de iniciar la API.

```bash
# 1. Levantar PostgreSQL (crea la BD y las tablas automáticamente)
docker compose -f ms-plan-nutricional-docker-compose.yml up -d

# 2. Instalar dependencias
uv sync

# 3. Levantar la API
uv run fastapi dev main.py
# → disponible en http://localhost:8000
# → documentación Swagger en http://localhost:8000/docs
# La autenticación está activada: cada petición necesita el JWT del api-gateway.
# Solo para desarrollo se puede apagar con AUTH_HABILITADA=false.
# En Windows, si la consola es cp1252: PYTHONIOENCODING=utf-8 uv run uvicorn main:app
```

Una base creada antes de la mensajería o de S23 necesita, una vez, los scripts aditivos:

```bash
docker exec -i plan_nutricional_db psql -U postgres -d db_plan_nutricional < migraciones/001_mensajeria.sql
docker exec -i plan_nutricional_db psql -U postgres -d db_plan_nutricional < migraciones/002_auditoria.sql
```

```bash
# Detener la base de datos
docker compose -f ms-plan-nutricional-docker-compose.yml down

# Ver logs de la BD
docker logs plan_nutricional_db

# Inspeccionar la BD manualmente
docker exec -it plan_nutricional_db psql -U postgres -d db_plan_nutricional
```

---

## Pruebas y Cobertura

La suite recoge **tres talleres**: pruebas unitarias (`tests/unit/`), pruebas de
integración (`tests/integration/`) y pruebas de contrato con Pact (`tests/contract/`).

```bash
# Instalar dependencias (grupo dev: pytest, pytest-asyncio, pytest-cov, httpx)
uv sync

# Toda la suite
uv run pytest -q

# Solo unitarias (no necesitan PostgreSQL) / solo integración (sí lo necesita)
uv run pytest tests/unit -q
uv run pytest tests/integration -v

# COBERTURA DE LA CAPA UNITARIA — el reporte oficial (umbral: 80 %)
uv run pytest tests/unit --cov --cov-report=term-missing \
    --cov-report=html:htmlcov-unit --cov-report=xml:coverage-unit.xml

# Cobertura de la suite completa (requiere PostgreSQL levantado)
uv run pytest --cov --cov-report=term-missing --cov-report=html:htmlcov
```

| Alcance | Detalle |
|---|---|
| Capa unitaria (sin I/O) | 388 tests — dominio, casos de uso con **mocks** de los repositorios (`AsyncMock(spec=...)`), mappers, pipeline de errores, seguridad, consumidor (M2/M3), auditoría, reloj y mapeo ORM |
| Integración (API + BD) | 66 tests — `httpx.AsyncClient` contra la app FastAPI real y PostgreSQL, **sin mocks**: flujos de planes, errores y seguridad, auditoría e inbox del consumidor |
| Entorno de pruebas | 10 tests que validan las reglas del propio entorno de integración (ver `tests/README.md` §9) |
| Contratos (Pact) | 3 interacciones consumer en 1 relación · 1 verificación de provider · 12 tests del guardián |
| **Cobertura de la capa unitaria** | **81,81 %** de todo el microservicio, sin base de datos (medición oficial) |
| Suite completa | 537 tests en verde, 0 fallos, con PostgreSQL levantado |
| Cobertura de la suite completa | 89 %, con PostgreSQL levantado |

`pyproject.toml` fija `fail_under = 80`: la suite falla si la cobertura cae por
debajo del mínimo exigido. Los dos números no miden lo mismo y `tests/README.md`
§7.3 explica la diferencia — parte de lo que la capa unitaria cubre de
`infrastructure/` y `presentation/` es **cableado** (declaraciones de ruta,
columnas del ORM, campos Pydantic), mientras que los cuerpos de los repositorios
y de los endpoints solo los recorren las pruebas de integración.

**Pruebas unitarias.** No requieren PostgreSQL: los repositorios se sustituyen
por mocks, de modo que se ejecutan aisladas de la infraestructura. Cubren el
dominio y la aplicación al 100 %, y además la parte de `presentation/` e
`infrastructure/` que no hace I/O (funciones puras y cableado).

**Pruebas de integración.** Recorren el camino completo
`HTTP → router → caso de uso → repositorio → PostgreSQL → HTTP` sobre el agregado
`PlanNutricional`, con un flujo correcto de punta a punta y trece flujos
incorrectos que verifican el mapeo de cada error de dominio a su status HTTP.
Corren contra la **misma** `db_plan_nutricional` del docker-compose —no hace
falta ninguna base adicional— y aun así **no dejan ni una fila**: cada test se
envuelve en una transacción que se revierte al terminar. Si PostgreSQL no está
levantado se marcan como `skipped` y la suite no se rompe:

```bash
docker compose -f ms-plan-nutricional-docker-compose.yml up -d
uv run pytest tests/integration -v
```

**Postman.** La colección propia del servicio se retiró (commit `41b6971`, decisión L59 del
plan de adecuación). El flujo de plan nutricional contra el sistema levantado lo prueba la
colección común `ms-api-gateway/pruebas/postman/NUR-TRICENTER-Defensa.postman_collection.json`,
a través del gateway.

**Entorno de pruebas asistido por IA.** El repositorio incluye dos subagentes
especializados —`test-writer` (unitarias) e `integration-test-writer` (API y
persistencia)— con una skill de convenciones cada uno y alcances que no se
solapan. Lo que lo hace un entorno *validado* y no solo documentado: el flujo de
cada agente le obliga a ejecutar la suite y reportar la salida real, tiene
prohibido modificar `src/` para hacer pasar un test, y
`tests/integration/test_convenciones_del_entorno.py` comprueba automáticamente que
nadie introduzca mocks en integración, borre datos de la base o rompa el
aislamiento transaccional. Detalle completo en `tests/README.md` §9.

**Contract testing con Pact.** `tests/contract/` aplica el taller de contract
testing con `pact-python` v3, en los dos roles:

| Relación | Rol de este servicio | Interacciones | Estado |
|---|---|---|---|
| `app-paciente` → `ms-plan-nutricional` | **Provider** | `GET /planes/{id}` (200 y 400 `PLAN_NO_ENCONTRADO`), `GET /planes/paciente/{id}` | ✅ Verificado contra la API real + PostgreSQL (con rollback) |

```bash
uv run pytest tests/contract/consumer -v    # genera pacts/*.json
uv run pytest tests/contract/provider -v    # el provider verifica el contrato
```

El subagente `pact-writer` y la skill `contract-testing-plan-nutricional`
extienden el entorno para IA a los contratos, y
`tests/contract/test_convenciones_contrato.py` valida sus reglas. Detalle en
`tests/README.md` §11.

Ver **[tests/README.md](tests/README.md)** para el detalle: qué es un mock y cómo
se usa aquí, el patrón AAA, el inventario completo de la suite, cómo se montan las
pruebas de integración y los hallazgos.

---

## Estado Actual

| Componente | Estado |
|---|---|
| Capa de Dominio (AR, Entidades, VOs, Excepciones) | Completo — incluye `PlanNutricional`, `RecetaCatalogo` y `PlantillaPlan` |
| Interfaces de Repositorio y Gateway | Completo |
| Capa de Aplicación (casos de uso, queries) | Completo |
| Pruebas unitarias | 388 tests · `pytest` + `unittest.mock` · **81,81 % de cobertura**, umbral `fail_under = 80` |
| Pruebas de integración | 66 tests (API + PostgreSQL reales, sin dejar datos) · `httpx` |
| Pruebas de contrato | Pact v3: `app-paciente` → este servicio (verificado) |
| Entorno de pruebas para IA | 3 subagentes (`test-writer`, `integration-test-writer`, `pact-writer`) + 3 skills + 2 guardianes automáticos (10 + 12 tests) |
| API REST (FastAPI, endpoints, schemas) | Completo — `/planes`, `/catalogo-recetas`, `/plantillas` |
| Persistencia | PostgreSQL 16 vía SQLAlchemy async (activo) |
| Mensajería | Outbox + relay, consumidor con inbox, DLX `nurtricenter.events.dlx` y cola `.dlq` (M2/M3) |
| Gateway Pacientes | `PacienteGatewayMock` para pruebas unitarias, aún no cableado en los casos de uso; sin adaptador HTTP hacia ms-pacientes: A4 prohíbe el HTTP síncrono entre servicios y nadie lo llamaba (INC-5, opción A) |
| Base de datos | DDL en `bd-ms-plan-nutricional.sql` · se crea automáticamente con Docker |

---

## Stack Tecnológico

| Capa | Tecnología |
|---|---|
| Lenguaje | Python 3.12+ |
| HTTP | FastAPI + Uvicorn |
| Base de datos | PostgreSQL 16 vía SQLAlchemy 2.x async |
| Validación | Pydantic v2 |
| Contenedores | Docker + Docker Compose |
| Dependencias | `uv` con `pyproject.toml` |
| Pruebas | pytest + pytest-asyncio + pytest-cov · mocks con `unittest.mock.AsyncMock` · integración con `httpx.AsyncClient` |
