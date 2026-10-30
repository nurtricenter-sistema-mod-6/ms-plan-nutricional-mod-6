using Contratos.Application.Integracion.ProcesarEvaluacionRegistrada;
using Contratos.Application.IntegrationEvents.Entrantes;
using Contratos.Application.Ports;
using MediatR;

namespace Contratos.Application.Integracion.Manejadores;

// evaluacion.registrada (ms-pacientes-evaluacion): si es CONTROL y el paciente
// no tiene catering vigente, se genera y factura un control adicional (RN-06).
public sealed class EvaluacionRegistradaManejador(ISender sender) : IManejadorEventoIntegracion
{
    public string RoutingKey => "evaluacion.registrada";

    public Task ManejarAsync(string payloadJson, CancellationToken ct)
    {
        var evento = JsonEntrante.Leer<EvaluacionRegistradaIntegrationEvent>(payloadJson, JsonEntrante.CamelCase);
        return sender.Send(new ProcesarEvaluacionRegistradaCommand(evento.PacienteId, evento.EvaluacionId, evento.Fecha, evento.Tipo), ct);
    }
}
