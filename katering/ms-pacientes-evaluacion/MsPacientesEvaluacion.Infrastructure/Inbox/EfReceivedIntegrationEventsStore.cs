using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using MsPacientesEvaluacion.Application.Interfaces;
using MsPacientesEvaluacion.Infrastructure.Persistence;

namespace MsPacientesEvaluacion.Infrastructure.Inbox;

/// <summary>Lee los últimos eventos recibidos desde el inbox (tabla EventosProcesados).</summary>
public sealed class EfReceivedIntegrationEventsStore : IReceivedIntegrationEventsStore
{
    private readonly PacientesDbContext _context;

    public EfReceivedIntegrationEventsStore(PacientesDbContext context)
    {
        _context = context;
    }

    public async Task<IReadOnlyList<ReceivedIntegrationEvent>> ObtenerUltimosAsync(int cantidad, CancellationToken cancellationToken = default)
    {
        var filas = await _context.EventosProcesados
            .AsNoTracking()
            .OrderByDescending(e => e.RecibidoEn)
            .Take(cantidad)
            .ToListAsync(cancellationToken);

        return filas
            .Select(e => new ReceivedIntegrationEvent(
                e.MessageId, e.RoutingKey, e.RecibidoEn, JsonSerializer.Deserialize<JsonElement>(e.Payload)))
            .ToList();
    }
}
