using Contratos.Domain.Shared;

namespace Contratos.Application.IntegrationEvents.Salientes;

// BC3 -> BC1, BC4 (Eventos_Integracion §4.3, RN-19): venció la vigencia del
// contrato. El evento de dominio ya trae todos los campos.
public sealed record ContratoCompletadoIntegrationEvent(
    Guid ContratoId,
    Guid PacienteId,
    TipoServicio TipoServicio,
    DateOnly FechaFin);
