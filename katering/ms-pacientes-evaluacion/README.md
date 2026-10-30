# MsPacientesEvaluacion.Api

Microservicio de Pacientes y Evaluación Nutricional — parte del proyecto **NurTricenter** (Diplomado de Arquitectura de Microservicios).

Responsable de: registro de pacientes, consultas iniciales, evaluaciones de seguimiento, asignación de nutricionista, y publicación del evento `PacienteRegistrado` (vía RabbitMQ, con patrón Transactional Outbox) para que lo consuma el microservicio de Producción.

## Tecnología

.NET 8, ASP.NET Core (Minimal Hosting), MediatR (CQRS), Entity Framework Core, JWT (autenticación/autorización por roles), RabbitMQ (mensajería), Consul (Service Discovery).

## Cómo correrlo con Docker

```
docker build -t ms-pacientes-evaluacion .
docker run -p 5144:8080 ms-pacientes-evaluacion
```

Requiere variables de entorno para conectarse a SQL Server, RabbitMQ y Consul — ver `appsettings.json` para los nombres de configuración esperados (`ConnectionStrings:PacientesConnection`, `RabbitMq:*`, `ServiceDiscovery:*`, `Jwt:*`).

## Usuarios de prueba (login en `POST /api/auth/login`)

| Usuario | Password | Rol |
|---|---|---|
| admin | Admin123! | Administrador |
| nutricionista | Nutri123! | Nutricionista |
| operador | Operador123! | Operador |
