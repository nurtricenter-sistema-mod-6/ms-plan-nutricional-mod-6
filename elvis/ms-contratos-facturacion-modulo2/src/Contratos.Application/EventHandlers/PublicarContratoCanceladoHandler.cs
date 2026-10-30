using Contratos.Application.Errors;
using Contratos.Application.IntegrationEvents.Salientes;
using Contratos.Application.Ports;
using Contratos.Domain.Contratos;
using Joseco.DDD.Core.Results;
using MediatR;

namespace Contratos.Application.EventHandlers;

// Política de §8.2: traductora pura. El agregado ya está trackeado por el
// mismo DbContext (UnitOfWork despacha antes de SaveChanges), así que leerlo
// del repositorio no va a la base y devuelve el estado ya cancelado.
public sealed class PublicarContratoCanceladoHandler(
    IContratoRepository contratoRepository,
    IIntegrationEventPublisher integrationEventPublisher) : INotificationHandler<ContratoCancelado>
{
    public async Task Handle(ContratoCancelado notification, CancellationToken cancellationToken)
    {
        var contrato = await contratoRepository.GetByIdAsync(notification.ContratoId.Value)
            ?? throw new DomainException(ContratosErrors.ContratoNoEncontrado());

        var evento = new ContratoCanceladoIntegrationEvent(
            notification.ContratoId.Value,
            contrato.PacienteId.Value,
            contrato.Servicio.Tipo,
            notification.FacturaId.Value,
            DateOnly.FromDateTime(DateTime.UtcNow),
            null);

        await integrationEventPublisher.PublishAsync(evento, cancellationToken);
    }
}
