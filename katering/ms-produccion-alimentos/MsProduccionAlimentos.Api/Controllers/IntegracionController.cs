using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using MsProduccionAlimentos.Application.Interfaces;

namespace MsProduccionAlimentos.Api.Controllers;

/// <summary>
/// Endpoint de apoyo para la demo/defensa: permite verificar, vía HTTP, los últimos
/// eventos de integración recibidos por RabbitMQ (se leen del inbox EventosProcesados)
/// sin depender únicamente de los logs. Solo lectura: no es un canal de integración.
/// </summary>
[ApiController]
[Route("api/integracion")]
[Authorize(Roles = "admin")]
public class IntegracionController : ControllerBase
{
    private readonly IReceivedIntegrationEventsStore _store;

    public IntegracionController(IReceivedIntegrationEventsStore store)
    {
        _store = store;
    }

    [HttpGet("eventos-recibidos")]
    public async Task<IActionResult> ObtenerEventosRecibidos([FromQuery] int cantidad = 20, CancellationToken cancellationToken = default)
    {
        var eventos = await _store.ObtenerUltimosAsync(cantidad, cancellationToken);
        return Ok(eventos);
    }
}
