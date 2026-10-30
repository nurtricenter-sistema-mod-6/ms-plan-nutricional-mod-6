using Contratos.Application.Integracion.ProcesarPlanAsignado;
using Contratos.Application.IntegrationEvents.Entrantes;
using Contratos.Application.Ports;
using MediatR;

namespace Contratos.Application.Integracion.Manejadores;

// plan_nutricional.creado (ms-plan-nutricional): aporta fechaInicio y
// duracionDias del plan para derivar la vigencia del contrato de catering.
public sealed class PlanNutricionalCreadoManejador(ISender sender) : IManejadorEventoIntegracion
{
    public string RoutingKey => "plan_nutricional.creado";

    public Task ManejarAsync(string payloadJson, CancellationToken ct)
    {
        var evento = JsonEntrante.Leer<PlanNutricionalCreadoIntegrationEvent>(payloadJson, JsonEntrante.SnakeCase);
        return sender.Send(new ProcesarPlanAsignadoCommand(evento.PacienteId, evento.PlanId, evento.FechaInicio, evento.DuracionDias), ct);
    }
}
