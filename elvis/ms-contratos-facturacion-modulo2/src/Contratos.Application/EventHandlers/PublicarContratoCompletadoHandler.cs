using Contratos.Application.IntegrationEvents.Salientes;
using Contratos.Application.Ports;
using Contratos.Domain.Contratos;
using MediatR;

namespace Contratos.Application.EventHandlers;

// Política de §8.2: traductora pura, el evento de dominio trae todo lo necesario.
public sealed class PublicarContratoCompletadoHandler(
    IIntegrationEventPublisher integrationEventPublisher) : INotificationHandler<ContratoCompletado>
{
    public Task Handle(ContratoCompletado notification, CancellationToken cancellationToken)
    {
        var evento = new ContratoCompletadoIntegrationEvent(
            notification.ContratoId.Value,
            notification.PacienteId.Value,
            notification.TipoServicio,
            notification.FechaFin);

        return integrationEventPublisher.PublishAsync(evento, cancellationToken);
    }
}
