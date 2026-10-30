using Contratos.Domain.Shared;

namespace Contratos.Application.IntegrationEvents.Salientes;

// BC3 -> BC1, BC2, BC4 (Eventos_Integracion §4.3). El evento de dominio solo
// trae contratoId y facturaId; pacienteId y tipoServicio se agregan porque los
// consumidores los necesitan (ms-catering cancela el calendario, ms-plan-nutricional
// revoca el asesoramiento).
public sealed record ContratoCanceladoIntegrationEvent(
    Guid ContratoId,
    Guid PacienteId,
    TipoServicio TipoServicio,
    Guid FacturaId,
    DateOnly FechaCancelacion,
    string? Motivo);
