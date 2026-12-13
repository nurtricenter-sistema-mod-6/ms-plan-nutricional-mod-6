# ms-plan-nutricional — Diseño

BC2 Plan nutricional · Python 3.12, FastAPI, SQLAlchemy async (asyncpg), aio-pika, uv · puerto host 8010 (contenedor 8000) · PostgreSQL 15.

## Índice

1. [Propósito](#1-propósito)
2. [Ubicación en el sistema](#2-ubicación-en-el-sistema)
3. [Lenguaje ubicuo](#3-lenguaje-ubicuo)
4. [Historias de usuario / casos de uso](#4-historias-de-usuario--casos-de-uso)
5. [Modelo de dominio](#5-modelo-de-dominio)
6. [Invariantes](#6-invariantes)
7. [Máquinas de estado](#7-máquinas-de-estado)
8. [Eventos de dominio y políticas](#8-eventos-de-dominio-y-políticas)
9. [Integración con otros contextos](#9-integración-con-otros-contextos)
10. [Diseño CQRS](#10-diseño-cqrs)
11. [API REST](#11-api-rest)
12. [Flujos principales](#12-flujos-principales)
13. [Catálogo de errores](#13-catálogo-de-errores)
14. [Persistencia](#14-persistencia)
15. [Plan de pruebas](#15-plan-de-pruebas)
16. [Trazabilidad](#16-trazabilidad)
17. [Guía de ejecución](#17-guía-de-ejecución)
18. [Decisiones de diseño](#18-decisiones-de-diseño)
19. [Desviaciones conocidas](#19-desviaciones-conocidas)
20. [Fuera de alcance](#20-fuera-de-alcance)
21. [Integración del Módulo 5](#21-integración-del-módulo-5)

---

## 1. Propósito

Permite al nutricionista armar y mantener el **Plan nutricional** de un paciente: un plan de 15 o 30 días, dividido en días, tiempos de comida y recetas, con la necesidad nutricional (calorías y macronutrientes) y una recomendación. Además ofrece dos herramientas de apoyo para armarlo rápido:

- un **catálogo de recetas** reutilizable, y
- **plantillas de plan** (estructura de días, tiempos y referencias al catálogo) a partir de las cuales se genera un plan.

El servicio publica el ciclo de vida del plan (`plan_nutricional.*`) para que otros contextos (catering, contratos, producción) reaccionen, y mantiene una réplica local de los contratos de asesoramiento (`asesoramientos_habilitados`): un plan solo se crea para un paciente con un ASESORAMIENTO contratado y vigente (I-P8, R-4), porque el plan es el producto de ese servicio.

## 2. Ubicación en el sistema

| Aspecto | Valor |
|---|---|
| Contexto | BC2 Plan nutricional (Planificación nutricional) |
| Rol en el context map | Proveedor de eventos del plan (upstream de catering, contratos y producción); consumidor de contratos: la réplica de asesoramiento habilita la creación de planes (I-P8) |
| Upstream | `ms-contratos-facturacion` (BC3): `servicio.contratado`, `contrato.cancelado` |
| Downstream | catering (`plan_nutricional.creado`, `.finalizado`, `.cancelado`), contratos (`plan_nutricional.creado`), producción (`plan_nutricional.actualizado`). Detalle en §9 |
| Prefijo en el gateway | `/plan-nutricional/**` (el gateway reenvía quitando el prefijo) |
| Nombre en Consul | `ms-plan-nutricional` (`SERVICIO_NOMBRE`) |
| Puertos | host 8010 → contenedor 8000; base en el host 5434 |
| Cliente directo | La app del paciente consume `GET /planes/...` (pact `pacts/app-paciente-ms-plan-nutricional.json`) |

No hay llamadas HTTP síncronas a otros servicios en tiempo de ejecución (A4). Tampoco hay puerto hacia ms-pacientes: los datos de otros servicios llegan por eventos (§9.4).

## 3. Lenguaje ubicuo

| Término | Significado en este servicio |
|---|---|
| Plan (`PlanNutricional`) | Plan alimenticio de un paciente, con ciclo de vida (`ACTIVO`, `FINALIZADO`, `CANCELADO`) |
| Duración (`DuracionPlan`) | 15 o 30 días; define cuántos días tiene el plan |
| Día (`PlanDia`) | Día numerado `1..N` del plan; el plan nace con todos sus días |
| Tiempo de comida (`TiempoComida`) | Ingesta del día: `DESAYUNO`, `MEDIA_MANANA`, `ALMUERZO`, `MERIENDA`, `CENA`, `MEDIA_NOCHE` |
| Receta | Preparación asignada a un tiempo de comida, con su porción. Es una **copia** de la del catálogo (§18, K5) |
| Porción | Cantidad (> 0) y unidad |
| Necesidad nutricional | Calorías, proteínas, grasas y carbohidratos del paciente (no negativos) |
| Recomendación | Texto del nutricionista que guía el plan |
| Receta de catálogo (`RecetaCatalogo`) | Receta reutilizable e independiente de cualquier plan; puede estar activa o inactiva |
| Plantilla (`PlantillaPlan`) | Estructura reutilizable de días, tiempos y referencias a recetas del catálogo; sin ciclo de vida |
| Asesoramiento habilitado | Réplica local de un contrato de tipo ASESORAMIENTO; sin uno activo no se crea un plan (I-P8) |

## 4. Historias de usuario / casos de uso

Cada caso de uso es una clase en `src/plan_nutricional/application/use_cases/` (una por archivo). Las consultas usan manejadores (§10).

### Planes

| Caso de uso | Actor | Resultado |
|---|---|---|
| `CrearPlanUseCase` | admin, nutricionista | Crea el plan ACTIVO con sus N días vacíos y publica `plan_nutricional.creado`; exige el asesoramiento del paciente (I-P8) |
| `CrearPlanDesdePlantillaUseCase` | admin, nutricionista | Igual, con la duración de la plantilla, llenando días, tiempos y recetas (copia del catálogo); también exige I-P8 |
| `AgregarTiempoComidaUseCase` / `EliminarTiempoComidaUseCase` | admin, nutricionista | Altera los tiempos de un día |
| `AgregarRecetaUseCase` / `AgregarRecetaDesdeCatalogoUseCase` / `EliminarRecetaUseCase` | admin, nutricionista | Altera las recetas de un tiempo de comida (la segunda copia la receta del catálogo) |
| `VaciarDiaUseCase` | admin, nutricionista | Quita los tiempos de un día; el día sigue existiendo |
| `ModificarRecomendacionUseCase` | admin, nutricionista | Cambia el texto de la recomendación |
| `CambiarEstadoPlanUseCase` | admin, nutricionista | `ACTIVO → FINALIZADO` o `ACTIVO → CANCELADO` |
| Consultas de plan | admin, nutricionista, paciente | Por id, por paciente (el paciente solo ve lo suyo, S4); listado de activos (solo personal) |

### Catálogo de recetas y plantillas

| Caso de uso | Resultado |
|---|---|
| `CrearRecetaCatalogoUseCase`, `ActualizarRecetaCatalogoUseCase`, `CambiarEstadoRecetaCatalogoUseCase` | Alta, edición, activación y desactivación de recetas del catálogo |
| `CrearPlantillaUseCase` | Alta de una plantilla (nombre único, duración 15 o 30) |
| `AgregarPlantillaDiaUseCase`, `EliminarPlantillaDiaUseCase`, `AgregarPlantillaTiempoComidaUseCase`, `EliminarPlantillaTiempoComidaUseCase`, `AgregarPlantillaRecetaUseCase`, `EliminarPlantillaRecetaUseCase` | Edición de la estructura de la plantilla |
| Consultas (`catalogo_queries.py`, `plantilla_queries.py`) | Obtener y listar |

### Mensajería (infraestructura)

| Manejador | Resultado |
|---|---|
| `servicio_contratado` (`servicio.contratado`) | Si `tipoServicio = ASESORAMIENTO`, crea la fila de `asesoramientos_habilitados` con `activo = true` o actualiza una activa; una fila inactiva (contrato cancelado) no se reactiva |
| `contrato_cancelado` (`contrato.cancelado`) | Marca `activo = false` la fila de ese contrato; si aún no existe y es un ASESORAMIENTO, crea la fila ya inactiva (marca de cancelación terminal, §9.2) |

## 5. Modelo de dominio

Tres agregados raíz. El dominio es Python puro: no importa FastAPI, SQLAlchemy ni aio-pika, y las invariantes se comprueban dentro del agregado.

```mermaid
classDiagram
    class PlanNutricional {
      +id, pacienteId
      +fechaInicio, fechaFin
      +estado: EstadoPlan
      +duracion: DuracionPlan
      +necesidad: NecesidadNutricional
      +recomendacion: RecomendacionNutricional
      +crear()$
      +vaciarDia() agregarTiempoComida() eliminarTiempoComida()
      +agregarReceta() eliminarReceta()
      +modificarRecomendacion() cambiarEstado()
    }
    class PlanDia { +id, planId, numeroDia }
    class TiempoComida { +id, tipo: TipoTiempoComida }
    class Receta { +id, nombre, descripcion, instrucciones, porcion }
    PlanNutricional "1" *-- "N (1..duración)" PlanDia
    PlanDia "1" *-- "0..6" TiempoComida
    TiempoComida "1" *-- "0..*" Receta

    class RecetaCatalogo { +id, nombre, descripcion, instrucciones, porcionDefault, activa }
    class PlantillaPlan { +id, nombre, descripcion, duracion }
    class PlantillaDia { +numeroDia }
    class PlantillaTiempoComida { +tipo }
    class PlantillaReceta { +recetaCatalogoId, porcion }
    PlantillaPlan "1" *-- "0..N" PlantillaDia
    PlantillaDia "1" *-- "0..6" PlantillaTiempoComida
    PlantillaTiempoComida "1" *-- "0..*" PlantillaReceta
    PlantillaReceta ..> RecetaCatalogo : referencia por id
```

| Elemento | Tipo | Archivo |
|---|---|---|
| `PlanNutricional` | Aggregate Root | `domain/model/plan_nutricional.py` |
| `PlanDia`, `TiempoComida`, `Receta` | Entidades hijas del plan (listas privadas, propiedades con copia defensiva) | `plan_dia.py`, `tiempo_comida.py`, `receta.py` |
| `RecetaCatalogo` | Aggregate Root | `receta_catalogo.py` |
| `PlantillaPlan`, `PlantillaDia`, `PlantillaTiempoComida`, `PlantillaReceta` | Aggregate Root y sus hijos | `plantilla_plan.py` |
| `NecesidadNutricional`, `DuracionPlan`, `RecomendacionNutricional`, `Porcion` | Value objects inmutables (`@dataclass(frozen=True)`), validan en `__post_init__` con `ValueError` | `value_objects.py` |
| `EstadoPlan`, `TipoTiempoComida` | Enumeraciones | `enums.py` |

La factoría `PlanNutricional.crear()` valida; el constructor `__init__` (rehidratación desde el repositorio) no lo hace, a propósito.

**Plan y días.** `crear()` genera exactamente los días `1..N` (N = `DuracionPlan.dias`), vacíos (§18). No existe operación para agregar ni borrar días: `vaciar_dia` quita los tiempos de comida y el día permanece.

**Recetas del plan.** `Receta` guarda su propio nombre, descripción, instrucciones y porción: no guarda el id de la receta de catálogo. Es una copia instantánea de lo que valía el catálogo al agregarla.

**Plantilla.** A diferencia del plan, una plantilla sí admite agregar y eliminar días (`agregar_dia`, `eliminar_dia`) dentro de `1..N`; no tiene estado y siempre es editable.

## 6. Invariantes

| Código | Regla | RN del caso | Dónde se hace cumplir |
|---|---|---|---|
| I-P | El plan tiene siempre los días `1..N`; fuera de ese rango → `DIA_FUERA_DE_DURACION` | Plan de 15 o 30 días | `PlanNutricional.crear`, `_obtener_dia` en `domain/model/plan_nutricional.py` |
| I-P1 (D6) | `paciente_id` obligatorio; un UUID en ceros es un dato faltante → `ID_INVALIDO` (campo `pacienteId`) | — | `PlanNutricional.crear` |
| I-P2 | `fecha_inicio` entre 2000-01-01 y 2099-12-31 (`FECHA_INICIO_FUERA_DE_RANGO`); se valida antes del `timedelta` para que una fecha extrema no llegue a 500 | — | `PlanNutricional.crear` |
| I-P3 | Duración solo 15 o 30 días (`ValueError` del VO → 400 `VALOR_INVALIDO`) | Planes de 15 o 30 días | `DuracionPlan` en `value_objects.py` |
| I-P4 | Necesidad nutricional sin valores negativos | — | `NecesidadNutricional` |
| I-P8 (R-4) | El paciente tiene un ASESORAMIENTO contratado y vigente en la réplica `asesoramientos_habilitados` (`activo = true`); si no, `ASESORAMIENTO_NO_HABILITADO` (400) y no se guarda nada. Se comprueba después de `crear()`, así `ID_INVALIDO` y `FECHA_INICIO_FUERA_DE_RANGO` conservan su prioridad | El plan es el resultado del asesoramiento nutricional contratado | `CrearPlanUseCase` y `CrearPlanDesdePlantillaUseCase`, con el puerto `AsesoramientoRepository` (cruza otro contexto: no vive en el agregado) |
| I-P5 | Recomendación no vacía | — | `RecomendacionNutricional` |
| I-P6 | Un plan que no está `ACTIVO` rechaza toda modificación (`PLAN_NO_MODIFICABLE`, 409) | — | `_verificar_modificable` (no cubre `cambiar_estado`, que usa la tabla de transiciones) |
| I-P7 | Transiciones válidas: solo `ACTIVO → FINALIZADO` y `ACTIVO → CANCELADO` (`TRANSICION_ESTADO_INVALIDA`, 409) | — | `PlanNutricional.cambiar_estado` |
| I-D1 | Un tipo de tiempo de comida una sola vez por día (`TIEMPO_COMIDA_DUPLICADO`, 409) | — | `PlanDia.agregar_tiempo_comida` |
| I-T1 | Receta sin nombre repetido en el mismo tiempo de comida, ignorando mayúsculas (`RECETA_DUPLICADA`, 409) | — | `TiempoComida.agregar_receta` |
| I-R1 | Receta con nombre no vacío; porción con cantidad > 0 y unidad no vacía | — | `Receta.crear`, `Porcion` |
| I-C1 | Receta de catálogo con nombre no vacío y nombre único (`RECETA_CATALOGO_DUPLICADA`, 409; también `UNIQUE` en la base) | — | `RecetaCatalogo`, `RecetaCatalogoRepositoryImpl`, tabla `catalogo_recetas` |
| I-C2 | Una receta de catálogo inactiva no se puede agregar a un plan ni a una plantilla (`RECETA_CATALOGO_INACTIVA`, 409) | — | `AgregarRecetaDesdeCatalogoUseCase`, `CrearPlanDesdePlantillaUseCase` y `AgregarPlantillaRecetaUseCase`. Vive en Application porque cruza dos agregados: `PlanNutricional` no conoce `RecetaCatalogo` |
| I-PL1 | Plantilla con nombre no vacío y único (`PLANTILLA_DUPLICADA`, 409) | — | `PlantillaPlan.crear`, repositorio y `UNIQUE` en `plantillas_planes` |
| I-PL2 | Día de plantilla dentro de `1..N` y no repetido (`PLANTILLA_DIA_FUERA_DE_DURACION`, `PLANTILLA_DIA_DUPLICADO`) | — | `PlantillaPlan.agregar_dia` |
| I-PL3 | Tiempo de comida no repetido por día de plantilla (`PLANTILLA_TIEMPO_COMIDA_DUPLICADO`) | — | `PlantillaDia.agregar_tiempo_comida` |

Los códigos I-P, I-D, etc. son locales a este documento; las reglas comunes del sistema se citan por su id (D, S, M, H, K; resumen en `CLAUDE.md`). Los códigos de error son los de `domain/exceptions/`.

## 7. Máquinas de estado

```mermaid
stateDiagram-v2
    [*] --> ACTIVO : crear()
    ACTIVO --> FINALIZADO : finalizar()
    ACTIVO --> CANCELADO : cancelar()
    FINALIZADO --> [*]
    CANCELADO --> [*]
```

- `FINALIZADO` y `CANCELADO` son terminales: cualquier otra transición responde 409 `TRANSICION_ESTADO_INVALIDA`.
- Solo `ACTIVO` admite modificaciones; en otro estado, 409 `PLAN_NO_MODIFICABLE`.
- No hay una transición automática por fecha: `FINALIZADO` solo ocurre cuando alguien llama a `PATCH /planes/{id}/estado`. `fecha_fin` es un dato calculado al crear (`fecha_inicio + duración - 1`).
- La fecha de cancelación (`cancelado_el`) sale del reloj inyectado (`hoy_negocio()`, America/La_Paz); la de finalización es `fecha_fin` del plan.
- La receta de catálogo tiene un booleano `activa` (activar/desactivar), no una máquina de estados. La plantilla no tiene estado.

## 8. Eventos de dominio y políticas

Eventos en `domain/model/eventos.py` (`@dataclass(frozen=True)`, con `plan_id` y `ocurrido_en` en UTC):

| Evento de dominio | Lo lanza | Se traduce a |
|---|---|---|
| `PlanNutricionalCreado` | `PlanNutricional.crear` | `plan_nutricional.creado` |
| `PlanNutricionalActualizado` | Cualquier cambio de días, tiempos o recetas (un solo evento por guardado: lleva el plan completo) | `plan_nutricional.actualizado` |
| `PlanNutricionalFinalizado` | `cambiar_estado(FINALIZADO)` | `plan_nutricional.finalizado` |
| `PlanNutricionalCancelado` | `cambiar_estado(CANCELADO)` | `plan_nutricional.cancelado` |

Políticas:

- `modificar_recomendacion` **no** registra evento: la recomendación no viaja en ningún evento de integración.
- Los eventos se acumulan en el agregado; el repositorio los extrae (`extraer_eventos`) al guardar y los escribe en `outbox` en la misma sesión (M4).
- `RecetaCatalogo` y `PlantillaPlan` no emiten eventos.

## 9. Integración con otros contextos

Los contratos de los eventos los fija el catálogo de eventos de integración del sistema; aquí se describe qué hace este servicio con cada uno.

### 9.1 Eventos publicados

| Routing key | Traductor | Notas |
|---|---|---|
| `plan_nutricional.creado` | `infrastructure/messaging/eventos_integracion.py` (`_creado`) | Incluye `plantilla_origen_id`, que este servicio siempre publica como `null` (ni siquiera `crear-desde-plantilla` guarda de qué plantilla vino) |
| `plan_nutricional.actualizado` | `_actualizado` | *Event-carried state transfer*: el plan completo (días ordenados, fecha de cada día, tiempos y recetas con nombre, instrucciones y porción), para no depender del orden de los eventos |
| `plan_nutricional.finalizado` | `a_mensaje` | `plan_id`, `paciente_id`, `fecha_fin` |
| `plan_nutricional.cancelado` | `a_mensaje` | `plan_id`, `paciente_id`, `cancelado_el` |

- **Estilo de serialización:** snake_case (estilo del productor Python, M7). Las cantidades y la necesidad viajan como texto con dos decimales (`"2000.00"`). `ocurrido_en` se fija en UTC (`datetime.now(timezone.utc)`).
- **Sobre:** el payload viaja directo, sin sobre. Una routing key sin traductor lanza `ValueError`.
- **message_id:** el `id` de la fila de `outbox` (M4).
- **correlation_id (H3, R-13):** propiedad AMQP con el `outbox.correlation_id` de la fila; una fila anterior a R-13 (columna en NULL) sale con su `message_id`.

### 9.2 Eventos consumidos

| Routing key | Manejador | Efecto | Idempotencia |
|---|---|---|---|
| `servicio.contratado` | `manejadores.servicio_contratado` | Si `tipoServicio == "ASESORAMIENTO"`: upsert en `asesoramientos_habilitados` con `activo = true`. Otros tipos: ignora. Exige `contratoId`, `pacienteId` y `fechaInicio` | Inbox (`eventos_procesados`) + el upsert es repetible |
| `contrato.cancelado` | `manejadores.contrato_cancelado` | `activo = false` en el contrato. Si llega antes que su `servicio.contratado` (M3 reencola un fallo transitorio) y es de un ASESORAMIENTO, deja la fila con `activo = false`: la cancelación es terminal y un `servicio.contratado` posterior no la reactiva. Sin `tipoServicio` solo desactiva una fila existente. Exige `contratoId`, y `pacienteId` si es un ASESORAMIENTO (la marca lo necesita) | Inbox + repetible |

- Los consumidores toleran camelCase y snake_case (M7): helper `campo(payload, "contratoId", "contrato_id")`.
- **Validación del contrato (D6, M3).** Antes de tocar la sesión, el manejador lee los ids con `uuid_requerido(payload, "contratoId", "contrato_id")` (`consumidor.py`): un id ausente, mal formado o en ceros (`00000000-…`) lanza `ValueError`. En `servicio.contratado`, `fechaInicio` es obligatoria (catálogo §5) y una ausente, vacía o que no es fecha también lanza `ValueError`. `procesar` convierte ese `ValueError` en `MensajeInvalidoError` y el mensaje va **directo a la DLQ**, sin réplica ni fila de inbox. Tests: `tests/unit/infrastructure/test_manejadores.py` y `tests/integration/test_consumidor_inbox.py`.
- **Efecto de negocio (R-4).** La réplica habilita la creación de planes (I-P8): sin un `servicio.contratado` de ASESORAMIENTO, o después de su `contrato.cancelado`, `POST /planes` y `POST /planes/desde-plantilla` responden 400 `ASESORAMIENTO_NO_HABILITADO`. El catálogo (§5) lista a plan como consumidor «con efecto» de los dos eventos. `contrato.completado` no se consume: el ASESORAMIENTO dura un día en ms-contratos y el plan es su producto (§18).
- Comportamiento ante fallos: ver §21.

### 9.3 Réplicas y read models

`asesoramientos_habilitados` (contrato_id, paciente_id, fecha_inicio, activo) es la única réplica. La escriben los manejadores de §9.2 (sobre la sesión, sin puerto) y la lee el puerto `AsesoramientoRepository` (`domain/repositories/asesoramiento_repository.py`), implementado por `AsesoramientoRepositoryImpl.tiene_asesoramiento_habilitado` (un `EXISTS` por `paciente_id` y `activo`) para I-P8; el plan no consulta otros datos de otros contextos.

### 9.4 No hay puerto hacia ms-pacientes

El servicio no consulta datos del paciente: solo guarda `paciente_id`, que llega en el comando o en `servicio.contratado`. Sin HTTP síncrono entre servicios (A4): no hay adaptador, puerto ni pact de consumidor hacia ms-pacientes; los datos de otros servicios llegan por eventos.

## 10. Diseño CQRS

CQRS ligero: comandos y consultas son `dataclass(frozen=True)`; ambos se ejecutan en clases de `application/use_cases/`. No hay bus ni mediador.

| Lado | Dónde | Cómo |
|---|---|---|
| Comandos | `application/commands/commands.py` (20 clases `*Command`, p. ej. `CrearPlanCommand`) | Un caso de uso por comando; carga el agregado por el puerto, llama a un método del dominio y guarda |
| Consultas | `application/queries/queries.py` (7 `*Query`) | Manejadores en `use_cases/queries.py`, `catalogo_queries.py` y `plantilla_queries.py`; usan el puerto del repositorio (ABC), nunca el ORM (A2) |
| Puertos | `domain/repositories/` (`PlanNutricionalRepository`, `RecetaCatalogoRepository`, `PlantillaPlanRepository`, `AsesoramientoRepository`) | Implementados en `infrastructure/persistence/` (`*RepositoryImpl`). Los dos casos de creación de plan reciben además el puerto de asesoramiento: `CrearPlanUseCase(repo, asesoramientos)` y `CrearPlanDesdePlantillaUseCase(plan_repo, plantilla_repo, catalogo_repo, asesoramientos)` |
| Reloj | `application/reloj.py` (`Reloj`, `ZONA_NEGOCIO`) | Implementación `infrastructure/reloj.py` (`RelojSistema`) |

Forma canónica de un caso de uso: obtener el agregado → `PlanNoEncontradoError` si es `None` → método del dominio (aquí se lanzan las reglas) → `guardar`.

No hay contenedor de inyección de dependencias: cada router define `_get_repo` y similares con `Depends(get_db_session, scope="function")`, anotando el **puerto ABC**, no la implementación; un test unitario lo vigila (`test_composicion_de_la_app.py`).

## 11. API REST

- **Autenticación por defecto (S2/S8):** `AUTH_HABILITADA` es `true` por defecto; solo `/health` es anónimo. Apagarla exige `AUTH_HABILITADA=false` (solo desarrollo).
- **Roles (S3):** el claim `rol` es un texto único; si no es texto (lista, objeto) → 403. Los roles de lectura (GET) y de escritura se declaran por router en `presentation/api/main.py` mediante `proteger(lectura=..., escritura=...)`.
- **Pertenencia (S4):** con rol `paciente`, se compara el claim **`paciente_id`** del token con el `paciente_id` del recurso; un token de paciente sin ese claim, o con un valor que no es UUID, responde 403 (`security.py`: `paciente_del_token`, `verificar_pertenencia`). El gateway emite el claim.
- **Respuestas (A5):** todo éxito es **200 con JSON en camelCase** (nunca 201 ni 204); una escritura devuelve el agregado padre como lo devuelve su GET. Las peticiones solo aceptan nombres en camelCase.
- **Límites:** cuerpo mayor a 1 MiB → 413 `SOLICITUD_DEMASIADO_GRANDE`; cuerpo que no es `application/json` (o `+json`) → 415 `TIPO_DE_CONTENIDO_NO_SOPORTADO` (`limites.py`).
- **Barra final:** `redirect_slashes=False`: `/planes/` responde 404 JSON `RECURSO_NO_ENCONTRADO`, no una redirección 307.
- La matriz de roles del gateway coincide con la tabla de abajo.

Roles: **A** = admin, **N** = nutricionista, **P** = paciente (solo lo suyo).

### Planes (`/planes`)

| Método | Ruta | Roles | Éxito | Errores propios |
|---|---|---|---|---|
| POST | `/planes` | A, N | Plan creado | `ID_INVALIDO` (pacienteId en ceros), `FECHA_INICIO_FUERA_DE_RANGO`, `VALOR_INVALIDO` (duración, necesidad, recomendación), `ASESORAMIENTO_NO_HABILITADO` (I-P8) |
| POST | `/planes/desde-plantilla` | A, N | Plan creado con días llenos | `PLANTILLA_NO_ENCONTRADA`, `RECETA_CATALOGO_NO_ENCONTRADA` + los de creación |
| GET | `/planes` | A, N | Lista de planes `ACTIVO` | — |
| GET | `/planes/paciente/{paciente_id}` | A, N, P (pertenencia) | Lista de planes del paciente | `ID_INVALIDO` |
| GET | `/planes/{plan_id}` | A, N, P (pertenencia) | Plan | `PLAN_NO_ENCONTRADO` (400), `ID_INVALIDO` |
| PATCH | `/planes/{plan_id}/recomendacion` | A, N | Plan | `PLAN_NO_ENCONTRADO`, `PLAN_NO_MODIFICABLE`, `VALOR_INVALIDO` |
| PATCH | `/planes/{plan_id}/estado` | A, N | Plan (cuerpo `{"nuevoEstado": ...}`) | `TRANSICION_ESTADO_INVALIDA` |
| DELETE | `/planes/{plan_id}/dias/{numero_dia}` | A, N | Plan (el día se vacía, no se borra) | `DIA_FUERA_DE_DURACION`, `PLAN_NO_MODIFICABLE` |
| POST | `/planes/{plan_id}/dias/{numero_dia}/tiempos` | A, N | Plan | `TIEMPO_COMIDA_DUPLICADO`, `DIA_FUERA_DE_DURACION` |
| DELETE | `/planes/{plan_id}/dias/{numero_dia}/tiempos/{tipo}` | A, N | Plan | `TIEMPO_COMIDA_NO_ENCONTRADO` |
| POST | `/planes/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas` | A, N | Plan | `RECETA_DUPLICADA`, `TIEMPO_COMIDA_NO_ENCONTRADO`, `VALOR_INVALIDO` |
| POST | `/planes/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas/desde-catalogo` | A, N | Plan (copia la receta, K5) | `RECETA_CATALOGO_NO_ENCONTRADA`, `RECETA_CATALOGO_INACTIVA`, `RECETA_DUPLICADA` |
| DELETE | `/planes/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas/{receta_id}` | A, N | Plan | `RECETA_NO_ENCONTRADA` |

### Catálogo de recetas (`/catalogo-recetas`)

Roles: A, N para todo (lectura y escritura).

| Método | Ruta | Éxito | Errores propios |
|---|---|---|---|
| POST | `/catalogo-recetas` | Receta de catálogo | `RECETA_CATALOGO_DUPLICADA`, `VALOR_INVALIDO` |
| GET | `/catalogo-recetas?solo_activas=true` | Lista (por defecto todas; con `solo_activas=true`, solo las activas) | — |
| GET | `/catalogo-recetas/{receta_catalogo_id}` | Receta | `RECETA_CATALOGO_NO_ENCONTRADA` |
| PATCH | `/catalogo-recetas/{receta_catalogo_id}` | Receta | `RECETA_CATALOGO_NO_ENCONTRADA`, `RECETA_CATALOGO_DUPLICADA` |
| PATCH | `/catalogo-recetas/{receta_catalogo_id}/activar` | Receta (`activa = true`) | `RECETA_CATALOGO_NO_ENCONTRADA` |
| PATCH | `/catalogo-recetas/{receta_catalogo_id}/desactivar` | Receta (`activa = false`) | `RECETA_CATALOGO_NO_ENCONTRADA` |

### Plantillas (`/plantillas`)

Roles: A, N para todo.

| Método | Ruta | Éxito | Errores propios |
|---|---|---|---|
| POST | `/plantillas` | Plantilla | `PLANTILLA_DUPLICADA`, `VALOR_INVALIDO` (duración) |
| GET | `/plantillas` | Lista | — |
| GET | `/plantillas/{plantilla_id}` | Plantilla | `PLANTILLA_NO_ENCONTRADA` |
| POST | `/plantillas/{plantilla_id}/dias` | Plantilla | `PLANTILLA_DIA_DUPLICADO`, `PLANTILLA_DIA_FUERA_DE_DURACION` |
| DELETE | `/plantillas/{plantilla_id}/dias/{numero_dia}` | Plantilla | `PLANTILLA_DIA_NO_ENCONTRADO` |
| POST | `/plantillas/{plantilla_id}/dias/{numero_dia}/tiempos` | Plantilla | `PLANTILLA_TIEMPO_COMIDA_DUPLICADO` |
| DELETE | `/plantillas/{plantilla_id}/dias/{numero_dia}/tiempos/{tipo}` | Plantilla | `PLANTILLA_TIEMPO_COMIDA_NO_ENCONTRADO` |
| POST | `/plantillas/{plantilla_id}/dias/{numero_dia}/tiempos/{tipo}/recetas` | Plantilla | `RECETA_CATALOGO_NO_ENCONTRADA`, `RECETA_CATALOGO_INACTIVA` (`AgregarPlantillaRecetaUseCase`) |
| DELETE | `/plantillas/{plantilla_id}/dias/{numero_dia}/tiempos/{tipo}/recetas/{receta_id}` | Plantilla | `PLANTILLA_RECETA_NO_ENCONTRADA` |

### Salud

| Método | Ruta | Acceso | Respuesta |
|---|---|---|---|
| GET | `/health` | anónimo | 200 o 503: `{"estado": "DISPONIBLE" \| "NO_DISPONIBLE", "componentes": [{"nombre": "baseDeDatos", "estado": ...}, {"nombre": "broker", "estado": ...}]}`. El componente `broker` solo aparece si `RABBITMQ_URL` está configurada (H2) |

### Cuerpos (`presentation/api/schemas/schemas.py`)

Entrada y salida en camelCase (`ModeloEntrada` solo acepta el alias camelCase; `ModeloSalida` serializa por alias). Límites: `nombre` ≤ 200, `unidad` ≤ 50, macronutrientes < 100 000 000, `cantidad` < 10 000 000 (§13). De entrada, los decimales se aceptan como número o texto; de salida, Pydantic los serializa como texto (`"2000.00"`). Los instantes de auditoría salen con `-04:00`.

| Escritura | Cuerpo de entrada (schema) | Responde |
|---|---|---|
| `POST /planes` | `CrearPlanRequest`: `pacienteId`, `fechaInicio` (`YYYY-MM-DD`), `duracionDias` (15 o 30), `necesidad{calorias, proteinas, grasas, carbohidratos}`, `recomendacionTexto` | `PlanResponse` |
| `POST /planes/desde-plantilla` | `CrearPlanDesdePlantillaRequest`: `plantillaId`, `pacienteId`, `fechaInicio`, `necesidad{…}`, `recomendacionTexto` (la duración sale de la plantilla) | `PlanResponse` |
| `PATCH /planes/{plan_id}/recomendacion` | `ModificarRecomendacionRequest`: `texto` | `PlanResponse` |
| `PATCH /planes/{plan_id}/estado` | `CambiarEstadoPlanRequest`: `nuevoEstado` (`ACTIVO`, `FINALIZADO`, `CANCELADO`) | `PlanResponse` |
| `POST /planes/.../tiempos`, `POST /plantillas/.../tiempos` | `AgregarTiempoComidaRequest` / `AgregarPlantillaTiempoComidaRequest`: `tipo` (`DESAYUNO`, `MEDIA_MANANA`, `ALMUERZO`, `MERIENDA`, `CENA`, `MEDIA_NOCHE`; otro valor → 400 `SOLICITUD_INVALIDA`) | `PlanResponse` / `PlantillaResponse` |
| `POST /planes/.../recetas` | `AgregarRecetaRequest`: `nombre`, `descripcion`, `instrucciones`, `cantidad`, `unidad` | `PlanResponse` |
| `POST /planes/.../recetas/desde-catalogo` | `AgregarRecetaDesdeCatalogoRequest`: `recetaCatalogoId`, `cantidad?`, `unidad?` (si faltan, la porción por defecto del catálogo) | `PlanResponse` |
| `POST /catalogo-recetas`, `PATCH /catalogo-recetas/{receta_catalogo_id}` | `CrearRecetaCatalogoRequest` / `ActualizarRecetaCatalogoRequest`: `nombre`, `descripcion`, `instrucciones`, `cantidad`, `unidad` | `RecetaCatalogoResponse` |
| `POST /plantillas` | `CrearPlantillaRequest`: `nombre`, `descripcion`, `duracionDias` | `PlantillaResponse` |
| `POST /plantillas/{plantilla_id}/dias` | `AgregarPlantillaDiaRequest`: `numeroDia` | `PlantillaResponse` |
| `POST /plantillas/.../recetas` | `AgregarPlantillaRecetaRequest`: `recetaCatalogoId`, `cantidad`, `unidad` | `PlantillaResponse` |

Los `DELETE` y los `PATCH .../activar` y `.../desactivar` no llevan cuerpo.

| Respuesta | Campos |
|---|---|
| `PlanResponse` | `id`, `pacienteId`, `fechaInicio`, `fechaFin`, `estado`, `duracionDias`, `necesidad{calorias, proteinas, grasas, carbohidratos}`, `recomendacionTexto`, `dias[{id, numeroDia, tiemposComida[{id, tipo, recetas[{id, nombre, descripcion, instrucciones, cantidad, unidad}]}]}]`, `fechaCreacion`, `fechaModificacion` |
| `RecetaCatalogoResponse` | `id`, `nombre`, `descripcion`, `instrucciones`, `cantidad`, `unidad`, `activa`, `fechaCreacion`, `fechaModificacion` |
| `PlantillaResponse` | `id`, `nombre`, `descripcion`, `duracionDias`, `dias[{id, numeroDia, tiemposComida[{id, tipo, recetas[{id, recetaCatalogoId, cantidad, unidad}]}]}]`, `fechaCreacion`, `fechaModificacion` |

Ejemplo mínimo (el paciente necesita un ASESORAMIENTO activo, I-P8):

```http
POST /planes
Authorization: Bearer <token de admin o nutricionista>
Content-Type: application/json

{
  "pacienteId": "3f2b8c1e-5d4a-4e6b-9c7d-1a2b3c4d5e6f",
  "fechaInicio": "2026-01-01",
  "duracionDias": 15,
  "necesidad": {"calorias": 2000, "proteinas": 120, "grasas": 60, "carbohidratos": 250},
  "recomendacionTexto": "Dieta hipocalórica"
}
```

Responde 200 con el `PlanResponse`: `estado` `ACTIVO`, `fechaFin` `2026-01-15` y `dias` con los números 1 a 15, sin tiempos de comida.

## 12. Flujos principales

### 12.1 Crear un plan y publicar el evento (M4)

```mermaid
sequenceDiagram
    participant C as Cliente (vía gateway)
    participant R as Router /planes
    participant UC as CrearPlanUseCase
    participant D as PlanNutricional
    participant Repo as PlanNutricionalRepositoryImpl
    participant DB as PostgreSQL
    participant Rel as OutboxRelay
    participant MQ as RabbitMQ
    C->>R: POST /planes (JWT, rol N/A)
    R->>UC: CrearPlanCommand
    UC->>D: crear() valida I-P1, I-P2; genera días 1..N
    UC->>DB: I-P8: ¿asesoramiento activo del paciente? (réplica)
    UC->>Repo: guardar(plan)
    Repo->>DB: INSERT plan + días + fila outbox (misma sesión)
    Repo->>DB: flush()
    R->>Repo: obtener_por_id (relee fechas de auditoría)
    Note over R,DB: get_db_session hace commit antes de responder (scope="function")
    R-->>C: 200 PlanResponse
    Rel->>DB: SELECT outbox pendientes (publicado_en y fallido_en nulos) FOR UPDATE SKIP LOCKED
    Rel->>MQ: publish (confirms) plan_nutricional.creado
    Rel->>DB: publicado_en = ahora (o intentos/ultimo_error; fallido_en al décimo)
```

### 12.2 Crear un plan desde plantilla

1. Se carga la plantilla (`PLANTILLA_NO_ENCONTRADA` si no existe).
2. `PlanNutricional.crear` con la **duración de la plantilla** (el plan nace con sus N días).
3. Por cada día/tiempo de la plantilla: `agregar_tiempo_comida`; por cada receta referenciada: se lee el catálogo (`RECETA_CATALOGO_NO_ENCONTRADA` si falta) y se llama `agregar_receta` con **nombre, descripción e instrucciones del catálogo y la porción de la plantilla** (copia, K5). Una receta de catálogo inactiva aborta la creación con `RECETA_CATALOGO_INACTIVA` (409) y no se guarda nada (I-C2).
4. Un solo `guardar`: se emite `plan_nutricional.creado` y un `plan_nutricional.actualizado` (porque hubo cambios de estructura en el mismo guardado).

### 12.3 Consumir un evento con inbox (M5)

```mermaid
sequenceDiagram
    participant MQ as ms-plan-nutricional.eventos
    participant C as ConsumidorEventos
    participant DB as PostgreSQL
    MQ->>C: servicio.contratado (message_id)
    C->>DB: BEGIN
    C->>DB: ¿existe eventos_procesados[message_id]?
    alt ya procesado
        C->>DB: COMMIT (sin efecto)
        C->>MQ: ack
    else nuevo
        C->>DB: manejador (upsert asesoramientos_habilitados)
        C->>DB: INSERT eventos_procesados
        C->>DB: COMMIT (efecto + inbox juntos)
        C->>MQ: ack
    end
```

H3 (R-13): toda la entrega (inbox, efecto, outbox y logs, también el de la DLQ) corre con el `correlation_id` del mensaje como contexto; si falta o no cumple `^[A-Za-z0-9._-]{1,64}$`, con el `message_id` efectivo (o el hash del contenido). Una fila de outbox que escriba un manejador lo hereda.

## 13. Catálogo de errores

Todo error responde `{ "codigo": "...", "mensaje": "..." }`. Los códigos genéricos (`SOLICITUD_INVALIDA`, `VALOR_INVALIDO`, `DATO_FUERA_DE_RANGO`, `ID_INVALIDO`, 401, 403, 413, 415, 404 `RECURSO_NO_ENCONTRADO`, 405, `CONFLICTO_DE_DATOS`, 503, 500) son los del catálogo común D2.1 (resumen en `CLAUDE.md`) y salen de `presentation/api/errores_genericos.py`. No se usa 422.

### Códigos propios (`domain/exceptions/`; status en `STATUS_POR_CODIGO`, lo no listado es 400)

| Código | HTTP | Excepción (`domain/exceptions/`) | Caso |
|---|---|---|---|
| `PLAN_NO_ENCONTRADO` | 400 | `PlanNoEncontradoError` (plan_exceptions.py) | Plan inexistente con id bien formado (D2) |
| `DIA_NO_ENCONTRADO` | 400 | `DiaNoEncontradoError` (plan_exceptions.py) | El plan guardado no tiene ese día (solo planes anteriores a I-P) |
| `DIA_FUERA_DE_DURACION` | 400 | `DiaFueraDeDuracionError` (plan_exceptions.py) | Día fuera de `1..N` |
| `TIEMPO_COMIDA_NO_ENCONTRADO` | 400 | `TiempoComidaNoEncontradoError` (plan_exceptions.py) | El día no tiene ese tiempo |
| `RECETA_NO_ENCONTRADA` | 400 | `RecetaNoEncontradaError` (plan_exceptions.py) | El tiempo no tiene esa receta |
| `FECHA_INICIO_FUERA_DE_RANGO` | 400 | `FechaInicioFueraDeRangoError` (plan_exceptions.py) | Fuera de 2000-01-01..2099-12-31 |
| `ASESORAMIENTO_NO_HABILITADO` | 400 | `AsesoramientoNoHabilitadoError` (plan_exceptions.py) | El paciente no tiene un ASESORAMIENTO contratado y vigente (I-P8, R-4) |
| `ID_INVALIDO` | 400 | `IdInvalidoError` (plan_exceptions.py) | `pacienteId` en ceros (I-P1). Un UUID mal formado en ruta o query da el mismo código, pero desde Pydantic (tabla de abajo) |
| `PLAN_NO_MODIFICABLE` | 409 | `PlanNoModificableError` (plan_exceptions.py) | Plan no `ACTIVO` |
| `TRANSICION_ESTADO_INVALIDA` | 409 | `TransicionEstadoInvalidaError` (plan_exceptions.py) | Cambio de estado no permitido |
| `TIEMPO_COMIDA_DUPLICADO` | 409 | `TiempoComidaDuplicadoError` (plan_exceptions.py) | Tipo ya presente en el día |
| `RECETA_DUPLICADA` | 409 | `RecetaDuplicadaError` (plan_exceptions.py) | Nombre repetido en el tiempo (sin distinguir mayúsculas) |
| `RECETA_CATALOGO_NO_ENCONTRADA` | 400 | `RecetaCatalogoNoEncontradaError` (catalogo_exceptions.py) | Receta de catálogo inexistente |
| `RECETA_CATALOGO_INACTIVA` | 409 | `RecetaCatalogoInactivaError` (catalogo_exceptions.py) | Receta de catálogo desactivada |
| `RECETA_CATALOGO_DUPLICADA` | 409 | `RecetaCatalogoDuplicadaError` (catalogo_exceptions.py) | Nombre de catálogo repetido |
| `PLANTILLA_NO_ENCONTRADA` | 400 | `PlantillaNoEncontradaError` (plantilla_exceptions.py) | Plantilla inexistente |
| `PLANTILLA_DIA_NO_ENCONTRADO` | 400 | `PlantillaDiaNoEncontradoError` (plantilla_exceptions.py) | Día ausente en la plantilla |
| `PLANTILLA_DIA_FUERA_DE_DURACION` | 400 | `PlantillaDiaFueraDeDuracionError` (plantilla_exceptions.py) | Día fuera de `1..N` de la plantilla |
| `PLANTILLA_TIEMPO_COMIDA_NO_ENCONTRADO` | 400 | `PlantillaTiempoComidaNoEncontradoError` (plantilla_exceptions.py) | Tiempo ausente |
| `PLANTILLA_RECETA_NO_ENCONTRADA` | 400 | `PlantillaRecetaNoEncontradaError` (plantilla_exceptions.py) | Receta ausente en la plantilla |
| `PLANTILLA_DUPLICADA` | 409 | `PlantillaDuplicadaError` (plantilla_exceptions.py) | Nombre de plantilla repetido |
| `PLANTILLA_DIA_DUPLICADO` | 409 | `PlantillaDiaDuplicadoError` (plantilla_exceptions.py) | Día ya existente en la plantilla |
| `PLANTILLA_TIEMPO_COMIDA_DUPLICADO` | 409 | `PlantillaTiempoComidaDuplicadoError` (plantilla_exceptions.py) | Tipo ya presente en el día de la plantilla |
| `REGLA_DE_NEGOCIO` | 400 | `PlanNutricionalDomainError` (base) (plan_exceptions.py) | `codigo` por defecto de la base `PlanNutricionalDomainError` (`domain/exceptions/plan_exceptions.py`); solo sale si se lanza una excepción de dominio sin código propio. Toda excepción concreta declara el suyo |

### Cómo se produce cada respuesta (`exception_handlers.py`)

| Situación | Respuesta |
|---|---|
| Excepción de dominio (`PlanNutricionalDomainError`) | Status de `STATUS_POR_CODIGO` o 400; el mensaje es el de la excepción (en español) |
| UUID mal formado en ruta o query (error de Pydantic `uuid_*`) | 400 `ID_INVALIDO`, nombrando el campo en camelCase |
| Otro cuerpo, parámetro o enum inválido (incluido un `pacienteId` nulo o con otro tipo en el cuerpo) | 400 `SOLICITUD_INVALIDA` con el campo en camelCase; nunca el texto de Pydantic (el detalle va al log, nivel INFO) |
| `ValueError` de un value object | 400 `VALOR_INVALIDO`, mensaje fijo (el detalle va al log, nivel INFO) |
| La base rechaza un valor (SQLSTATE clase 22) | 400 `DATO_FUERA_DE_RANGO` |
| Violación de un índice único con regla de negocio (carrera que el caso de uso no vio) | 409 con el código de su regla y mensaje fijo, según `_ERRORES_POR_RESTRICCION`: `uq_catalogo_recetas_nombre` → `RECETA_CATALOGO_DUPLICADA`, `uq_plantillas_planes_nombre` → `PLANTILLA_DUPLICADA`, `uq_tiempos_comida_dia_tipo` → `TIEMPO_COMIDA_DUPLICADO`, `uq_recetas_tiempo_nombre` → `RECETA_DUPLICADA`, `uq_plantilla_dias_plantilla_numero` → `PLANTILLA_DIA_DUPLICADO`, `uq_plantilla_tiempos_comida_dia_tipo` → `PLANTILLA_TIEMPO_COMIDA_DUPLICADO` (mismo criterio que ms-catering) |
| Otra violación de integridad (SQLSTATE 23, p. ej. `uq_plan_dias_plan_numero`, cuyos días nacen fijos) | 409 `CONFLICTO_DE_DATOS` |
| Base o pool inalcanzable (OperationalError, SQLSTATE 08/57P, `OSError`, asyncpg) | 503 `SERVICIO_NO_DISPONIBLE` |
| Cualquier otra excepción | 500 `ERROR_INTERNO`, mensaje fijo, detalle solo al log |
| 401, 403 | Mensaje fijo del catálogo; el motivo concreto solo va al log |

Ninguna entrada realista llega a la base con un valor que no cabe: los schemas (`presentation/api/schemas/schemas.py`) limitan `nombre` a 200 caracteres, `unidad` a 50, los macronutrientes a < 100 000 000 y las cantidades a < 10 000 000 (fuera de eso, 400 `SOLICITUD_INVALIDA`).

No existe `CONFLICTO_DE_CONCURRENCIA` en uso: no hay control de concurrencia optimista (§14.3). El código está declarado en el catálogo común (`errores_genericos.py`) pero ningún manejador lo produce.

`DEMASIADAS_SOLICITUDES` (429) también está declarado en `errores_genericos.py` y en `POR_STATUS` (un `HTTPException` 429 se respondería con él), pero el límite de solicitudes lo aplica el gateway: este servicio no lo produce.

## 14. Persistencia

### 14.1 Motor y tablas

PostgreSQL 15 (`postgresql+asyncpg`), base `db_plan_nutricional`. Modelos en `infrastructure/persistence/orm_models.py`; el esquema lo gestiona **Alembic** (§14.4). La aplicación **no** crea tablas al arrancar.

| Tabla | Contenido | Claves y restricciones |
|---|---|---|
| `planes_nutricionales` | Raíz del plan (necesidad aplanada en 4 columnas `Numeric(10,2)`) | PK `id` |
| `plan_dias` | Día del plan | FK a plan; `uq_plan_dias_plan_numero` `UNIQUE (plan_id, numero_dia)` |
| `tiempos_comida` | Tiempo de comida | FK a día; `uq_tiempos_comida_dia_tipo` `UNIQUE (plan_dia_id, tipo)` |
| `recetas` | Receta del plan (copia) | FK a tiempo; `uq_recetas_tiempo_nombre` `UNIQUE (tiempo_comida_id, nombre)` |
| `catalogo_recetas` | Receta de catálogo (porción aplanada) | `uq_catalogo_recetas_nombre` `UNIQUE (nombre)` |
| `plantillas_planes`, `plantilla_dias`, `plantilla_tiempos_comida`, `plantilla_recetas` | Plantilla y su estructura | `uq_plantillas_planes_nombre` `UNIQUE (nombre)`; `uq_plantilla_dias_plantilla_numero` `UNIQUE (plantilla_id, numero_dia)`; `uq_plantilla_tiempos_comida_dia_tipo` `UNIQUE (plantilla_dia_id, tipo)`; `plantilla_recetas` referencia `catalogo_recetas` por FK |
| `outbox` | Eventos pendientes (M4) | PK `id`; payload `JSONB`; `publicado_en`, `intentos`, `ultimo_error`, `fallido_en`, `correlation_id` (`VARCHAR(64)`, nullable; H3); índice parcial `ix_outbox_pendientes` sobre `ocurrido_en` donde `publicado_en IS NULL AND fallido_en IS NULL` |
| `eventos_procesados` | Inbox (M5) | PK `message_id` (`eventos_procesados_pkey`), `routing_key`, `procesado_en` |
| `asesoramientos_habilitados` | Réplica de contratos de asesoramiento | PK `contrato_id`; índice por `paciente_id` |

Los nombres de las restricciones son los de `migrations/sql/0001_esquema_base.sql`; §13 dice qué código de negocio responde cada una ante una carrera.

Repositorios (`infrastructure/persistence/`), uno por puerto de `domain/repositories/`:

| Archivo | Clase | Puerto |
|---|---|---|
| `plan_repository_impl.py` | `PlanNutricionalRepositoryImpl` (`guardar`, `obtener_por_id`, `obtener_por_paciente`, `listar_activos`; escribe el outbox) | `PlanNutricionalRepository` |
| `receta_catalogo_repository_impl.py` | `RecetaCatalogoRepositoryImpl` (`guardar`, `obtener_por_id`, `listar(solo_activas)`, `existe_con_nombre`) | `RecetaCatalogoRepository` |
| `plantilla_plan_repository_impl.py` | `PlantillaPlanRepositoryImpl` (`guardar`, `obtener_por_id`, `listar`, `existe_con_nombre`) | `PlantillaPlanRepository` |
| `asesoramiento_repository_impl.py` | `AsesoramientoRepositoryImpl` (`tiene_asesoramiento_habilitado`, solo lectura) | `AsesoramientoRepository` |
| `database.py` | `get_db_session`: sesión por petición, `commit` al salir y `rollback` ante excepción; punto de inyección de las pruebas de integración | — |

`existe_con_nombre` es lo que comprueban los casos de uso para I-C1 e I-PL1 (409) antes de que actúe el `UNIQUE`.

El repositorio de planes sincroniza el árbol completo (días, tiempos, recetas): lo que desaparece del agregado se quita de la colección ORM. `guardar` hace `flush()` dentro del repositorio para que un error de la base sea su 400/409 de negocio. El commit de `get_db_session` corre **antes** de enviar la respuesta (`Depends(..., scope="function")`, FastAPI ≥ 0.121): si falla, el cliente recibe 503 `SERVICIO_NO_DISPONIBLE` y no un 200 de algo que no se guardó (`test_si_la_base_se_cae_al_confirmar_la_respuesta_es_503_y_no_un_200_falso`).

### 14.2 Fechas de auditoría (D7, D8)

`fecha_creacion` y `fecha_modificacion` existen en las **tres raíces** (planes, catálogo, plantillas) como `timestamptz`. Las fija un `before_flush` de SQLAlchemy (`persistence/auditoria.py`) con el reloj de America/La_Paz, nunca un handler. Una fila hija (día, tiempo, receta) que se crea, cambia o borra mueve la `fecha_modificacion` de su raíz; guardar sin cambios no mueve nada. La API las devuelve con desplazamiento `-04:00`. Las columnas heredadas `created_at` y `updated_at` se conservan.

### 14.3 Concurrencia

**No existe concurrencia optimista**: ninguna tabla tiene columna de versión ni `rowversion`, y no hay `CONFLICTO_DE_CONCURRENCIA`. Dos escrituras simultáneas sobre el mismo plan se resuelven por «la última gana» a nivel de fila, con las restricciones `UNIQUE` como red de seguridad (un choque responde 409 con el código de la regla del índice, o `CONFLICTO_DE_DATOS` si no tiene; §13). Para varias réplicas, el relay del outbox usa `FOR UPDATE SKIP LOCKED` y el inbox resuelve la carrera por la PK.

### 14.4 Migraciones

El esquema lo aplica **Alembic** (`uv run alembic upgrade head`; en Docker, el servicio `plan_nutricional_migrate`, del que depende `plan_nutricional_api` con `service_completed_successfully`). Es el mismo patrón que ms-catering. No se usa `docker-entrypoint-initdb.d` porque PostgreSQL solo lo ejecuta con el volumen vacío: un volumen existente quedaría sin las tablas y columnas nuevas.

Las revisiones (`migrations/versions/`) ejecutan SQL escrito a mano y congelado en `migrations/sql/`; un cambio de esquema es siempre una revisión nueva. Son solo hacia adelante y todas idempotentes:

| Revisión | Qué hace |
|---|---|
| `0001_esquema_base` | El esquema más antiguo conocido (el `initdb` de octubre de 2026): las tablas de los tres agregados |
| `0002_mensajeria` | Crea `outbox` (con su índice parcial), `eventos_procesados` y `asesoramientos_habilitados` |
| `0003_auditoria` | Añade `fecha_creacion` y `fecha_modificacion` a las tres raíces, las rellena desde `created_at`/`updated_at` y las deja `NOT NULL` |
| `0004_outbox_fallido` | Añade `outbox.fallido_en` y rehace `ix_outbox_pendientes` para excluir las filas apartadas por el tope de intentos |
| `0005_outbox_correlation_id` | Añade `outbox.correlation_id VARCHAR(64)` nullable (H3, R-13); las filas anteriores quedan en NULL |

La base es el esquema más antiguo, y no el actual, para que la misma cadena sirva con una base vacía y con un volumen creado antes de Alembic (sin `alembic_version`): sobre un volumen así, `upgrade head` aplica todo, solo agrega lo que falta y lo deja marcado. Las revisiones ejecutan el script con la conexión de asyncpg sin preparar (varias sentencias en una llamada), dentro de la transacción de Alembic.

`tests/integration/test_migraciones.py` lo prueba sin crear bases: migra esquemas temporales dentro de una transacción que se revierte y compara el resultado con el esquema del último `initdb` (`tests/integration/datos/esquema_volumen_2026_12.sql`) más las columnas de las revisiones posteriores (`_COLUMNAS_POSTERIORES_AL_INITDB`: `outbox.correlation_id`) desde una base vacía, desde un volumen de octubre y desde uno de diciembre; además, `upgrade head` repetido no cambia nada.

## 15. Plan de pruebas

| Capa | Carpeta | Cómo correrla |
|---|---|---|
| Unitaria | `tests/unit/{domain,application,infrastructure,presentation}` | `uv run pytest tests/unit -q` (sin base de datos) |
| Integración | `tests/integration/` | `uv run pytest -m integration -v` (PostgreSQL real; se omiten si no hay base) |
| Contrato | `tests/contract/` | `uv run pytest -m contract -v` (Pact) |

- **Unitarias:** AAA, nombres en español, dobles con `AsyncMock(spec=<PuertoABC>)`, fechas fijas. Cubren dominio, casos de uso, traductores de eventos, consumidor (`decidir`, inbox), relay, auditoría, Consul, límites, seguridad y tabla excepción→HTTP.
- **Integración:** cero mocks; aislamiento por transacción reversible (`create_savepoint`); `test_convenciones_del_entorno.py` es un guardián estático de esas reglas. Todo test que crea un plan pide la fixture `paciente_asesorado` (`tests/integration/conftest.py`): `await paciente_asesorado()` ejecuta el manejador real de `servicio.contratado` dentro de la transacción del test y devuelve el id de un paciente habilitado (I-P8). Cubre flujos de la API, errores y seguridad, auditoría, respuestas, el consumidor con inbox y el outbox (`test_outbox_planes.py`: `POST /planes` deja el plan y una fila `plan_nutricional.creado` pendiente; un rechazo por regla o por la base no deja fila). La fixture `fabrica_sesion` del conftest comparte la transacción del `cliente` para leer la base. El relay se prueba contra PostgreSQL con un exchange falso, el único doble de la carpeta (`tests/integration/test_outbox_relay.py`: tope de intentos, broker caído y fallo único), porque la suite no tiene broker propio; la concurrencia entre réplicas (`SKIP LOCKED`) necesita dos conexiones y la prueban los relays .NET con el mismo patrón. La unitaria `test_outbox_relay.py` cubre el mensaje AMQP y el ciclo de vida de la tarea. H3 (R-13): `tests/integration/test_correlacion_api.py` (eco, generado, inválido reemplazado, 401/404/415/500 con la cabecera, fila de outbox con el id de la petición y con uno nuevo sin contexto), `test_consumidor_inbox.py` (el manejador hereda el `correlation_id` del mensaje o el `message_id`) y `test_outbox_relay.py` (la propiedad AMQP); unitarias en `tests/unit/infrastructure/test_correlacion.py` y `tests/unit/presentation/test_correlacion_middleware.py`.
- **Contrato:** el pact `pacts/app-paciente-ms-plan-nutricional.json` (consumidor `app-paciente`, interacciones de `GET /planes/...`) lo genera `consumer/test_app_paciente_consume_planes.py` y lo verifica `provider/test_verificar_planes_provider.py` contra la app real sobre PostgreSQL. `test_convenciones_contrato.py` vigila las convenciones.
- **Cobertura (K4):** medición oficial = capa unitaria, `fail_under = 80` (`pyproject.toml`). Prohibido `# pragma: no cover` y bajar `fail_under`. Medir una subcarpeta suelta con `--cov` falla aunque sus pruebas pasen.
- **Linter:** Ruff (`select` explícito en `pyproject.toml`), en el hook de pre-commit y en el CI; no hay formateador. Detalle en `CLAUDE.md` («CI y calidad») y la skill `ci-quality-plan-nutricional`.
- Convenciones de cada capa: `tests/README.md` y las skills `testing-plan-nutricional`, `integration-testing-plan-nutricional` y `contract-testing-plan-nutricional`.

## 16. Trazabilidad

| Regla | Código | Prueba (carpeta o archivo) |
|---|---|---|
| I-P: el plan nace con los días `1..N` | `plan_nutricional.py` (`crear`, `_obtener_dia`) | `tests/unit/domain/test_plan_nutricional.py` |
| I-P1 / I-P2 | `plan_nutricional.py` | `test_plan_nutricional.py`; `test_errores_y_seguridad.py` (400 `ID_INVALIDO`, `FECHA_INICIO_FUERA_DE_RANGO`) |
| I-P8: el plan exige el asesoramiento (R-4) | `crear_plan.py`, `crear_plan_desde_plantilla.py`, `asesoramiento_repository_impl.py` | `test_crear_plan.py`, `test_crear_plan_desde_plantilla.py`; `tests/integration/test_planes_api_flujo_incorrecto.py` (sin réplica, contrato cancelado, cancelación llegada antes que el contrato, desde plantilla) y la fixture `paciente_asesorado` de `tests/integration/conftest.py` |
| Ciclo de vida (I-P6, I-P7) | `plan_nutricional.py` (`cambiar_estado`, `_verificar_modificable`) | `test_plan_nutricional.py`, `tests/unit/application/test_cambiar_estado_plan.py` |
| VOs (duración, porción, necesidad, recomendación) | `value_objects.py` | `tests/unit/domain/test_value_objects.py` |
| Receta copia del catálogo (K5) | `agregar_receta_desde_catalogo.py`, `crear_plan_desde_plantilla.py` | `test_agregar_receta_desde_catalogo.py`, `test_crear_plan_desde_plantilla.py` |
| Eventos de dominio → integración (M7, M8) | `eventos_integracion.py` | `tests/unit/infrastructure/test_eventos_integracion.py`, `tests/unit/domain/test_eventos_plan_nutricional.py` |
| Outbox transaccional (M4) | `plan_repository_impl.py`, `outbox_relay.py` | `test_outbox_relay.py`, `test_mapeo_orm.py`; `tests/integration/test_outbox_planes.py`, `tests/integration/test_outbox_relay.py` |
| Inbox en una transacción (M5, M6) | `consumidor.py`, `manejadores.py` | `test_consumidor.py`, `test_manejadores.py`, `tests/integration/test_consumidor_inbox.py` |
| DLX y DLQ, reintento una vez (M2, M3) | `consumidor.py` (`decidir`, `_declarar_topologia`) | `tests/unit/infrastructure/test_consumidor.py` |
| `X-Correlation-Id` de punta a punta (H3, R-13) | `infrastructure/correlacion.py`, `presentation/api/correlacion.py`, `exception_handlers.py` (500), `plan_repository_impl.py`, `outbox_relay.py`, `consumidor.py` | `test_correlacion.py`, `test_correlacion_middleware.py`, `test_outbox_relay.py`, `test_consumidor.py`; `tests/integration/test_correlacion_api.py`, `test_consumidor_inbox.py`, `test_outbox_relay.py`, `test_migraciones.py` |
| Auth por defecto, roles y pertenencia (S2, S3, S4, S8) | `security.py`, `main.py` | `tests/unit/presentation/test_security.py`, `tests/integration/test_errores_y_seguridad.py` |
| Catálogo de errores y status (D2, D2.1, A5) | `exception_handlers.py`, `errores_genericos.py` | `test_exception_handlers.py`, `test_errores_y_seguridad.py` |
| 413 y 415 (D2.1) | `limites.py` | `tests/unit/presentation/test_limites.py` |
| 200 con recurso, camelCase (A5) | `schemas/schemas.py`, `mappers.py` | `test_mappers.py`, `tests/integration/test_respuestas_api.py` |
| `/health` con base y broker (H2) | `routers/health.py` | `tests/integration/test_errores_y_seguridad.py` (503 con la base inalcanzable, componente `broker`) |
| Consul (H1) | `discovery/consul.py` | `tests/unit/infrastructure/test_registro_consul.py` |
| Auditoría en `-04:00` (D7, D8) | `persistence/auditoria.py`, `reloj.py` | `test_auditoria.py`, `test_reloj.py`, `tests/integration/test_auditoria_api.py` |
| Contrato con la app del paciente | rutas `GET /planes/...` | `tests/contract/` |

## 17. Guía de ejecución

### Variables de entorno (`infrastructure/config/settings.py`)

| Variable | Valor por defecto | Uso |
|---|---|---|
| `DATABASE_URL` | — (obligatoria, S6: sin ella no arranca; el `.env` y el compose la fijan con `PLAN_NUTRICIONAL_DB_PASSWORD`, p. ej. `postgresql+asyncpg://postgres:<PLAN_NUTRICIONAL_DB_PASSWORD>@localhost:5434/db_plan_nutricional`) | Base de datos |
| `APP_ENV`, `LOG_LEVEL` | `development`, `INFO` | Entorno y log (formato `%(asctime)s %(levelname)s [%(correlation_id)s] %(name)s: %(message)s`; `-` fuera de una petición o mensaje, H3) |
| `MAX_TAMANO_SOLICITUD_BYTES` | `1048576` | Límite de cuerpo (413) |
| `AUTH_HABILITADA` | `true` | S2; `false` solo en desarrollo |
| `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_ISSUER`, `JWT_AUDIENCE` | — (obligatorio con `AUTH_HABILITADA=true`: sin él la configuración no carga, R-8), `HS256`, `nurtricenter-gateway`, `nurtricenter-api` | S6; exige `sub`, `exp`, `iss` y `aud` |
| `RABBITMQ_URL` | vacío | Vacío = no arrancan relay ni consumidor |
| `RABBITMQ_EXCHANGE`, `RABBITMQ_COLA` | `nurtricenter.events`, `ms-plan-nutricional.eventos` | Topología |
| `OUTBOX_INTERVALO_SEGUNDOS` | `2.0` | Frecuencia del relay |
| `CONSUL_URL`, `SERVICIO_NOMBRE`, `SERVICIO_PUERTO` | vacío, `ms-plan-nutricional`, `8000` | Registro en Consul (vacío = no se registra) |
| `CONSUL_REREGISTRO_SEGUNDOS` | `10` | Cada cuánto se comprueba el registro en Consul y se rehace si se perdió (R-1) |
| `SERVICIO_DIRECCION` | vacío | Dirección que se anuncia en Consul y que usa su health check. Vacío = la IP del hostname; si no resuelve, `127.0.0.1` con un warning (R-19) |

### Ejecución

```bash
uv sync                                                          # instalar (incluye dev)
docker compose -f ms-plan-nutricional-docker-compose.yml up -d plan_nutricional_db   # solo la BD (host :5434)
uv run fastapi dev main.py                                       # API en el host
docker compose -f ms-plan-nutricional-docker-compose.yml up -d --build   # BD + API (necesita la red nurtricenter_net)
```

- El compose tiene tres servicios: `plan_nutricional_db` (PostgreSQL 15, volumen `plan_nutricional_postgres_data`), `plan_nutricional_migrate` (`alembic upgrade head`, termina al acabar) y `plan_nutricional_api` (arranca cuando la migración terminó bien).
- La red `nurtricenter_net` la crea el `docker-compose.yml` del repositorio `ms-api-gateway` (Consul, RabbitMQ y gateway); el sistema completo está en su `docker-compose.sistema.yml`.
- En contenedor la API escucha en 8000 y se publica en el host como 8010 (acceso directo solo para depurar; el camino normal es `localhost:5000/plan-nutricional`). El compose fija `AUTH_HABILITADA=true`, `CONSUL_URL=http://consul:8500` y `RABBITMQ_URL=amqp://${RABBITMQ_USER}:${RABBITMQ_PASSWORD}@rabbitmq:5672/`. Los secretos (`JWT_SECRET`, `RABBITMQ_*`, `PLAN_NUTRICIONAL_DB_PASSWORD`) salen del `.env` sin versionar y no tienen valor por defecto: sin ellos el compose no arranca (S6, R-8; plantilla en `.env.example`). `plan_nutricional_migrate` corre con `AUTH_HABILITADA=false`: no atiende HTTP y no recibe el secreto. La imagen es `betonavarro/ms-plan-nutricional:2.0.0`.
- Un `docker compose down -v` borra el volumen de la base: no hacerlo sin necesidad.
- **Cola existente:** RabbitMQ no cambia los argumentos de una cola ya declarada. Si `ms-plan-nutricional.eventos` existía sin la dead letter, la nueva declaración falla con `PRECONDITION_FAILED`: hay que borrar esa cola una vez desde la consola de RabbitMQ.
- **Migraciones:** ver §14.4.
- La prueba e2e del sistema (`flujo-e2e.ps1`) y la única colección Postman (`NUR-TRICENTER-Defensa`) viven en el repositorio `ms-api-gateway`.

## 18. Decisiones de diseño

| Decisión | Motivo |
|---|---|
| **El plan nace con sus N días** (según `DuracionPlan`) y no se agregan ni se borran | El plan es una grilla fija de 15 o 30 días; `DELETE /dias/{n}` solo vacía. Evita planes con huecos y simplifica la réplica en producción |
| **K5: la receta del plan es una copia instantánea** del catálogo | Cambiar o desactivar una receta del catálogo no altera planes ya armados. El plan no guarda el id de catálogo |
| **Event-carried state transfer** en `plan_nutricional.actualizado` | El consumidor (producción) reemplaza su réplica sin depender del orden de los eventos |
| **Un solo `actualizado` por guardado** | Evita ráfagas de eventos al editar el plan en lote |
| **S2: autenticación activada por defecto** | Regla común del sistema |
| **S4: pertenencia por el claim `paciente_id`** | El `sub` del token es el usuario, no un `PacienteId` |
| **D2: «no encontrado» es 400** con código de entidad; 404 solo para un path inexistente; sin 422 | Regla común de errores del sistema |
| **200 con el recurso en toda escritura**, camelCase en HTTP; snake_case en eventos | A5 para HTTP; M7 mantiene el estilo del productor Python |
| **El repositorio hace `flush()` en `guardar`** | Un error de base se traduce a 400/409 antes de responder |
| **El plan exige el asesoramiento (I-P8, R-4)** | El plan es el producto del ASESORAMIENTO contratado en ms-contratos: la réplica lo habilita y su cancelación lo revoca. `contrato.completado` no revoca: el ASESORAMIENTO dura un día y el job diario de contratos lo completa, pero el plan que produjo sigue su curso. Es una precondición sobre una réplica de otro BC, como `C1_PACIENTE_DESCONOCIDO` en contratos: 400 y no 409 |
| **La cancelación del asesoramiento es terminal y no depende del orden de llegada** (`manejadores.contrato_cancelado`) | M3 reencola un fallo transitorio, así que `contrato.cancelado` puede procesarse antes que su `servicio.contratado`: se guarda la fila ya inactiva y el alta posterior no la reactiva. Sin esa marca, un contrato cancelado habilitaría planes |
| **Sin HTTP síncrono entre servicios (A4)**: no hay puerto ni adaptador hacia ms-pacientes | Los datos de otros servicios llegan por eventos |
| **Alembic con SQL escrito a mano** (`migrations/sql/`), no autogenerado | El esquema ya existía en SQL; la cadena parte del esquema más antiguo para migrar también volúmenes anteriores (§14.4) |
| **Sin contenedor de DI**; routers anotan el puerto ABC | Test unitario vigila la inversión de dependencias |
| `/docs`, `/redoc` y `/openapi.json` solo con `APP_ENV=development` (R-10, `presentation/api/documentacion.py`) | Son anónimos: en Docker (`APP_ENV=docker`) el puerto directo no expone el contrato sin token; `app.openapi()` sigue disponible para los tests |

## 19. Desviaciones conocidas

| Desviación | Estado |
|---|---|
| **Sin control de concurrencia optimista** (§14.3): la regla común contempla `CONFLICTO_DE_CONCURRENCIA`, pero aquí no se implementa | Conocida |
| **`plantilla_origen_id` siempre `null`** en `plan_nutricional.creado`, incluso para un plan creado desde plantilla | Conocida; el catálogo lo lista como campo del evento |
| **Plan de asesoramiento de 30 días admitido**: el caso de estudio pide 15, pero `DuracionPlan` acepta 15 o 30 sin distinguir el servicio, porque el plan no conoce el servicio contratado | Conocida y aceptada |

## 20. Fuera de alcance

- Cálculo de la necesidad nutricional o la validación nutricional del plan: el servicio solo guarda lo que se le envía.
- Finalización automática de un plan al llegar su `fecha_fin`: no hay proceso programado.
- Cancelación automática del plan al cancelarse un contrato (la réplica de asesoramiento se actualiza, pero no se toca ningún plan).
- Datos del paciente: no se consultan; no hay puerto hacia ms-pacientes (§9.4).
- Optimistic locking, borrado físico de planes y versionado de recetas.
- Emisión de eventos para el catálogo o las plantillas.

## 21. Integración del Módulo 5

| Aspecto | Qué hace este servicio |
|---|---|
| **Exchange** | `nurtricenter.events` (topic, durable), declarado por el relay y por el consumidor |
| **Cola** | `ms-plan-nutricional.eventos`, durable, con enlaces para `servicio.contratado` y `contrato.cancelado` |
| **DLX / DLQ (M2)** | `nurtricenter.events.dlx` (direct, durable) y la cola `ms-plan-nutricional.eventos.dlq`, enlazada con routing key `ms-plan-nutricional.eventos`. La cola principal declara `x-dead-letter-exchange` y `x-dead-letter-routing-key` |
| **Reintentos (M3)** | `decidir`: contrato incumplido (`MensajeInvalidoError`: sin manejador, JSON inválido, payload que no es objeto, `KeyError`/`TypeError`/`ValueError` del manejador, incluido un id en ceros o un `fechaInicio` ausente, §9.2) y regla de negocio (`PlanNutricionalDomainError`) → directo a la DLQ; cualquier otro fallo es transitorio: una espera de 1 s y `nack(requeue=True)` en la primera entrega, y a la DLQ si ya venía `redelivered` |
| **Outbox (M4)** | Cada `guardar()` del repositorio de planes inserta en `outbox` los eventos del agregado en la misma sesión. `OutboxRelay` (tarea en segundo plano) lee pendientes en lotes de 50 con `FOR UPDATE SKIP LOCKED`, publica con confirmación del broker (`DeliveryMode.PERSISTENT`, `message_id` = id de la fila) y marca `publicado_en`. Si el broker no responde al abrir el exchange, corta la vuelta sin contar intentos. Si falla la publicación de una fila con el broker disponible, sube `intentos`, guarda `ultimo_error` y corta el lote para conservar el orden; al llegar a `TOPE_INTENTOS` (10) marca `fallido_en`, lo registra como error, reabre el exchange y sigue con la siguiente fila |
| **Correlación (H3, R-13)** | `CorrelacionDeSolicitud` (middleware ASGI, el más externo de los propios) toma `X-Correlation-Id` si cumple `^[A-Za-z0-9._-]{1,64}$` o genera `uuid4().hex` (nunca rechaza), lo fija en un `ContextVar` (`infrastructure/correlacion.py`) y lo devuelve en toda respuesta, también 401/403/404/413/415; el 500 lo responde `ServerErrorMiddleware`, por fuera, y su manejador lo lee de `scope["state"]`. Cada fila de `outbox` guarda el id del contexto (sin contexto, uno nuevo); el relay lo publica como propiedad AMQP `correlation_id` (fila anterior: su `message_id`); el consumidor usa el `correlation_id` del mensaje (o su `message_id`) como contexto del manejador. `FiltroDeCorrelacion` lo pone en cada línea de log. No hay jobs programados que escriban en el outbox |
| **Inbox (M5, M6)** | `eventos_procesados` con PK `message_id`; el efecto y el registro en el inbox van en una sola transacción. Sin `message_id` se usa el hash SHA-256 del contenido. Un choque con la PK del inbox (otra réplica) se trata como «ya procesado»; cualquier otra violación de integridad se propaga como fallo transitorio |
| **Arranque** | `lifespan` arranca relay y consumidor **solo si `RABBITMQ_URL`** tiene valor, y registra en Consul solo si `CONSUL_URL` tiene valor; el consumidor reintenta la conexión cada 5 s mientras el broker no esté disponible (`connect_robust`) |
| **JWT (S2, S6)** | HS256 con `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` comunes; exige `sub`, `exp`, `iss` y `aud` |
| **Consul (H1)** | `RegistroConsul` anuncia el servicio con su IP de contenedor y puerto, con un health check HTTP a `/health` cada 5 s (timeout 3 s; R-12). Cada `CONSUL_REREGISTRO_SEGUNDOS` (10) hace `GET /v1/agent/service/{id}` y, si responde 404 (Consul reiniciado), lo vuelve a registrar (R-1) |
| **Salud (H2)** | `/health` ejecuta `SELECT 1` y, si hay broker configurado, abre y cierra una conexión (timeout 3 s) |
| **Reloj (D7)** | El «hoy» del negocio sale de un `Reloj` en America/La_Paz (`hoy_negocio()`), nunca de `date.today()` dentro de la lógica |
