namespace MsPacientesEvaluacion.Application.IntegrationEvents;

/// <summary>
/// Contrato de integración publicado cuando el nutricionista registra una evaluación de
/// seguimiento. ms-contratos-facturacion lo consume: si Tipo es CONTROL y el paciente no
/// tiene catering vigente, genera y factura un control adicional (RN-06).
/// Routing key: "evaluacion.registrada"
/// </summary>
public sealed record EvaluacionRegistradaIntegrationEvent(
    Guid PacienteId,
    Guid EvaluacionId,
    DateOnly Fecha,
    string Tipo);
