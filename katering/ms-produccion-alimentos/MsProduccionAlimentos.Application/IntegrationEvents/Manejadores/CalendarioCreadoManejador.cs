using Microsoft.Extensions.Logging;
using MsProduccionAlimentos.Application.Interfaces;
using MsProduccionAlimentos.Application.ReadModels;

namespace MsProduccionAlimentos.Application.IntegrationEvents.Manejadores;

/// <summary>
/// calendario.creado (ms-catering): guarda la dirección de entrega por defecto del paciente.
/// </summary>
public sealed class CalendarioCreadoManejador : IManejadorEventoIntegracion
{
    private readonly IReplicaCateringStore _replica;
    private readonly ILogger<CalendarioCreadoManejador> _logger;

    public CalendarioCreadoManejador(IReplicaCateringStore replica, ILogger<CalendarioCreadoManejador> logger)
    {
        _replica = replica;
        _logger = logger;
    }

    public string RoutingKey => "calendario.creado";

    public async Task ManejarAsync(string payloadJson, CancellationToken cancellationToken)
    {
        var evento = PayloadJson.Leer(payloadJson);
        var pacienteId = PayloadJson.Guid(evento, "paciente_id", "pacienteId");
        var direccion = PayloadJson.Requerido(evento, "direccion_entrega", "direccionEntrega");

        var paciente = await _replica.ObtenerPacienteAsync(pacienteId, cancellationToken);
        if (paciente is null)
        {
            paciente = new PacienteCatering { PacienteId = pacienteId };
            _replica.AgregarPaciente(paciente);
        }

        paciente.Direccion = PayloadJson.Texto(direccion, "direccion");
        paciente.Referencia = PayloadJson.TextoOpcional(direccion, "referencia");
        paciente.Zona = PayloadJson.TextoOpcional(direccion, "zona");
        paciente.Latitud = PayloadJson.Decimal(direccion, "latitud");
        paciente.Longitud = PayloadJson.Decimal(direccion, "longitud");

        _logger.LogInformation("[Integración RabbitMQ] Calendario de entregas creado para el paciente {PacienteId} ({Direccion}).",
            pacienteId, paciente.Direccion);
    }
}
