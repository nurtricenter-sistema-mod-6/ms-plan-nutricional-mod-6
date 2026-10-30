namespace Contratos.Application.IntegrationEvents.Entrantes;

// BC2 -> BC3 por RabbitMQ (routing key plan_nutricional.creado). ms-plan-nutricional
// es Python y publica en snake_case (plan_id, paciente_id, fecha_inicio,
// duracion_dias); se deserializa con JsonNamingPolicy.SnakeCaseLower. Reemplaza al
// POST /api/integracion/plan-asignado: BC3 solo necesita fechaInicio y duracionDias
// para derivar la vigencia (RN-01b); el resto del payload se ignora.
public sealed record PlanNutricionalCreadoIntegrationEvent(
    Guid PlanId,
    Guid PacienteId,
    DateOnly FechaInicio,
    int DuracionDias);
