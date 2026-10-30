using Microsoft.Extensions.Logging;
using MsProduccionAlimentos.Application.Interfaces;

namespace MsProduccionAlimentos.Application.IntegrationEvents.Manejadores;

/// <summary>
/// Manejador que registra en la bitácora del servicio un evento de integración recibido.
/// El payload completo queda persistido en el inbox (EventosProcesados) y se puede consultar
/// en GET /api/integracion/eventos-recibidos: es el historial de lo que otros servicios
/// informaron sobre los pacientes (entregas, incidencias, contratos, órdenes canceladas).
/// </summary>
public sealed class BitacoraEventoManejador : IManejadorEventoIntegracion
{
    private readonly string _descripcion;
    private readonly ILogger<BitacoraEventoManejador> _logger;

    public BitacoraEventoManejador(string routingKey, string descripcion, ILogger<BitacoraEventoManejador> logger)
    {
        RoutingKey = routingKey;
        _descripcion = descripcion;
        _logger = logger;
    }

    public string RoutingKey { get; }

    public Task ManejarAsync(string payloadJson, CancellationToken cancellationToken)
    {
        _logger.LogInformation("[Integración RabbitMQ] {Descripcion} ({RoutingKey}): {Payload}", _descripcion, RoutingKey, payloadJson);
        return Task.CompletedTask;
    }
}
