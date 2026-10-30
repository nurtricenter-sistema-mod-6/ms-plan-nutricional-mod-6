namespace MsProduccionAlimentos.Application.Interfaces;

/// <summary>
/// Puerto de salida para publicar eventos de integración hacia otros microservicios.
/// La implementación concreta (RabbitMQ) vive en la capa de Infrastructure.
/// Solo lo usa el OutboxPublisherBackgroundService: los handlers nunca publican directo,
/// encolan en el Outbox (IIntegrationEventOutbox) dentro de su propia transacción.
/// </summary>
public interface IEventPublisher
{
    /// <summary>
    /// Publica un payload JSON ya serializado tal cual. <paramref name="messageId"/> viaja como
    /// MessageId del mensaje AMQP (el Id de la fila del Outbox) y es lo que usan los
    /// consumidores para descartar duplicados (inbox idempotente).
    /// </summary>
    Task PublishRawAsync(string routingKey, string jsonPayload, string messageId, CancellationToken cancellationToken = default);
}
