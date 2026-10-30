using Microsoft.Extensions.Logging;
using MsProduccionAlimentos.Application.Interfaces;
using MsProduccionAlimentos.Application.ReadModels;

namespace MsProduccionAlimentos.Application.IntegrationEvents.Manejadores;

/// <summary>
/// servicio.contratado (ms-contratos-facturacion): si el servicio es CATERING, guarda en la
/// réplica local el contrato, el nombre y el CI del paciente para etiquetar sus paquetes.
/// </summary>
public sealed class ServicioContratadoManejador : IManejadorEventoIntegracion
{
    private readonly IReplicaCateringStore _replica;
    private readonly ILogger<ServicioContratadoManejador> _logger;

    public ServicioContratadoManejador(IReplicaCateringStore replica, ILogger<ServicioContratadoManejador> logger)
    {
        _replica = replica;
        _logger = logger;
    }

    public string RoutingKey => "servicio.contratado";

    public async Task ManejarAsync(string payloadJson, CancellationToken cancellationToken)
    {
        var evento = PayloadJson.Leer(payloadJson);
        var tipoServicio = PayloadJson.Texto(evento, "tipoServicio", "tipo_servicio");
        if (!string.Equals(tipoServicio, "CATERING", StringComparison.OrdinalIgnoreCase))
            return;

        var pacienteId = PayloadJson.Guid(evento, "pacienteId", "paciente_id");
        var paciente = await _replica.ObtenerPacienteAsync(pacienteId, cancellationToken);
        if (paciente is null)
        {
            paciente = new PacienteCatering { PacienteId = pacienteId };
            _replica.AgregarPaciente(paciente);
        }

        paciente.ContratoCateringId = PayloadJson.Guid(evento, "contratoId", "contrato_id");
        paciente.Nombre = PayloadJson.TextoOpcional(evento, "pacienteNombre", "paciente_nombre") ?? paciente.Nombre;
        paciente.NroIdentificacion = PayloadJson.TextoOpcional(evento, "nroIdentificacion", "nro_identificacion") ?? paciente.NroIdentificacion;

        _logger.LogInformation("[Integración RabbitMQ] Catering contratado para el paciente {PacienteId} (contrato {ContratoId}).",
            pacienteId, paciente.ContratoCateringId);
    }
}
