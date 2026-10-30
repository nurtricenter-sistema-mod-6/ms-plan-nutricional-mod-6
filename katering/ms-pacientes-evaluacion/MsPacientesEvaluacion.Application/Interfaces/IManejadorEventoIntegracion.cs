namespace MsPacientesEvaluacion.Application.Interfaces;

/// <summary>
/// Reacción de este microservicio a un evento de integración publicado por otro, recibido
/// por RabbitMQ. El consumidor genérico (Infrastructure) enlaza la cola a cada RoutingKey
/// registrada, garantiza que cada mensaje se procese una sola vez (inbox) y despacha el
/// payload JSON al manejador correspondiente.
/// </summary>
public interface IManejadorEventoIntegracion
{
    string RoutingKey { get; }

    Task ManejarAsync(string payloadJson, CancellationToken cancellationToken);
}
