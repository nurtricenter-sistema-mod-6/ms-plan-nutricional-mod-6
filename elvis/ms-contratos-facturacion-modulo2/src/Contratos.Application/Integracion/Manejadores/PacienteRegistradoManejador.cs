using Contratos.Application.Integracion.ProcesarPacienteRegistrado;
using Contratos.Application.IntegrationEvents.Entrantes;
using Contratos.Application.Ports;
using MediatR;

namespace Contratos.Application.Integracion.Manejadores;

// paciente.registrado (ms-pacientes-evaluacion): mismo comando que antes recibía
// POST /api/integracion/paciente-registrado, ahora por RabbitMQ.
public sealed class PacienteRegistradoManejador(ISender sender) : IManejadorEventoIntegracion
{
    public string RoutingKey => "paciente.registrado";

    public Task ManejarAsync(string payloadJson, CancellationToken ct)
    {
        var evento = JsonEntrante.Leer<PacienteRegistradoIntegrationEvent>(payloadJson, JsonEntrante.CamelCase);
        return sender.Send(new ProcesarPacienteRegistradoCommand(evento.PacienteId, evento.Nombre, evento.NroIdentificacion ?? string.Empty), ct);
    }
}
