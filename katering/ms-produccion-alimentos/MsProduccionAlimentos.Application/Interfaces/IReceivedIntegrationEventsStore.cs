namespace MsProduccionAlimentos.Application.Interfaces;

/// <summary>
/// Consulta de los últimos eventos de integración recibidos por RabbitMQ. Se lee de la
/// tabla EventosProcesados (el inbox del consumidor), así que persiste entre reinicios y
/// permite demostrar/verificar el flujo vía HTTP sin depender solo de los logs.
/// </summary>
public interface IReceivedIntegrationEventsStore
{
    Task<IReadOnlyList<ReceivedIntegrationEvent>> ObtenerUltimosAsync(int cantidad, CancellationToken cancellationToken = default);
}

public sealed record ReceivedIntegrationEvent(
    string MessageId,
    string RoutingKey,
    DateTime RecibidoEn,
    object Payload);
