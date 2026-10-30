using Microsoft.Extensions.Logging;
using MsProduccionAlimentos.Application.Interfaces;
using MsProduccionAlimentos.Application.ReadModels;

namespace MsProduccionAlimentos.Application.IntegrationEvents.Manejadores;

/// <summary>
/// direccion_entrega.cambiada (ms-catering): guarda la dirección de un día puntual, que tiene
/// prioridad sobre la dirección por defecto al etiquetar el paquete de ese día.
/// </summary>
public sealed class DireccionEntregaCambiadaManejador : IManejadorEventoIntegracion
{
    private readonly IReplicaCateringStore _replica;
    private readonly ILogger<DireccionEntregaCambiadaManejador> _logger;

    public DireccionEntregaCambiadaManejador(IReplicaCateringStore replica, ILogger<DireccionEntregaCambiadaManejador> logger)
    {
        _replica = replica;
        _logger = logger;
    }

    public string RoutingKey => "direccion_entrega.cambiada";

    public async Task ManejarAsync(string payloadJson, CancellationToken cancellationToken)
    {
        var evento = PayloadJson.Leer(payloadJson);
        var pacienteId = PayloadJson.Guid(evento, "paciente_id", "pacienteId");
        var fecha = PayloadJson.Fecha(evento, "fecha_entrega", "fechaEntrega");
        var nueva = PayloadJson.Requerido(evento, "direccion_nueva", "direccionNueva");

        var dia = await _replica.ObtenerDireccionDiaAsync(pacienteId, fecha, cancellationToken);
        if (dia is null)
        {
            dia = new DireccionEntregaDia { PacienteId = pacienteId, Fecha = fecha };
            _replica.AgregarDireccionDia(dia);
        }

        dia.Direccion = PayloadJson.Texto(nueva, "direccion");
        dia.Referencia = PayloadJson.TextoOpcional(nueva, "referencia");
        dia.Zona = PayloadJson.TextoOpcional(nueva, "zona");
        dia.Latitud = PayloadJson.Decimal(nueva, "latitud");
        dia.Longitud = PayloadJson.Decimal(nueva, "longitud");

        _logger.LogInformation("[Integración RabbitMQ] Dirección del {Fecha} cambiada para el paciente {PacienteId}: {Direccion}.",
            fecha, pacienteId, dia.Direccion);
    }
}
