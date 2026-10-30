namespace Contratos.Application.Ports;

// Reacción de BC3 a un evento de integración de otro microservicio, recibido por
// RabbitMQ. El consumidor genérico (Infrastructure) enlaza la cola a cada
// RoutingKey registrada, garantiza que cada mensaje se procese una sola vez
// (inbox) y despacha el payload JSON al manejador correspondiente.
public interface IManejadorEventoIntegracion
{
    public string RoutingKey { get; }

    public Task ManejarAsync(string payloadJson, CancellationToken ct);
}
