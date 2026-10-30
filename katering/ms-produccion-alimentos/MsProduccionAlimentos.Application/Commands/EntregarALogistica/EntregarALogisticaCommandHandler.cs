using MediatR;
using MsProduccionAlimentos.Application.Interfaces;
using MsProduccionAlimentos.Application.IntegrationEvents;
using MsProduccionAlimentos.Domain.Aggregates;
using MsProduccionAlimentos.Domain.ValueObjects;

namespace MsProduccionAlimentos.Application.Commands.EntregarALogistica;

public class EntregarALogisticaCommandHandler : IRequestHandler<EntregarALogisticaCommand, Unit>
{
    private const string Ciudad = "Santa Cruz de la Sierra";
    private const string ZonaSinDato = "Sin zona";

    // Centro de Santa Cruz: se usa cuando ms-catering todavía no geolocalizó la dirección.
    private static readonly Coordenadas CoordenadasPorDefecto = new(-17.7833m, -63.1821m);

    private readonly IPaqueteRepository _repository;
    private readonly IUnitOfWork _unitOfWork;
    private readonly IIntegrationEventOutbox _outbox;
    private readonly IReplicaCateringStore _replica;

    public EntregarALogisticaCommandHandler(
        IPaqueteRepository repository,
        IUnitOfWork unitOfWork,
        IIntegrationEventOutbox outbox,
        IReplicaCateringStore replica)
    {
        _repository = repository;
        _unitOfWork = unitOfWork;
        _outbox = outbox;
        _replica = replica;
    }

    public async Task<Unit> Handle(EntregarALogisticaCommand request, CancellationToken cancellationToken)
    {
        var paquete = await _repository.ObtenerPorId(PaqueteId.De(request.PaqueteId))
            ?? throw new InvalidOperationException($"No se encontró el paquete con Id '{request.PaqueteId}'.");

        paquete.MarcarListo();
        paquete.EntregarALogistica();

        // Transactional Outbox: paquetes.listos se guarda en el mismo GuardarCambios que el
        // cambio de estado del paquete; Logística lo recibe por RabbitMQ.
        var evento = await ConstruirEventoAsync(paquete, cancellationToken);
        _outbox.Enqueuear("paquetes.listos", evento);

        await _unitOfWork.GuardarCambios(cancellationToken);
        return Unit.Value;
    }

    // La dirección sale de la réplica local alimentada por ms-catering: primero el cambio
    // puntual de ese día, luego la dirección del calendario y, si no llegó ninguno de los
    // dos eventos, el texto de la etiqueta del paquete.
    private async Task<PaquetesListosParaEntregaIntegrationEvent> ConstruirEventoAsync(Paquete paquete, CancellationToken cancellationToken)
    {
        var replica = await _replica.ObtenerPacienteAsync(paquete.PacienteId, cancellationToken);
        var dia = await _replica.ObtenerDireccionDiaAsync(paquete.PacienteId, paquete.Fecha, cancellationToken);

        var direccion = dia is not null
            ? CrearDireccion(dia.Direccion, dia.Zona, dia.Referencia, dia.Latitud, dia.Longitud)
            : replica?.Direccion is not null
                ? CrearDireccion(replica.Direccion, replica.Zona, replica.Referencia, replica.Latitud, replica.Longitud)
                : CrearDireccion(paquete.Etiqueta.DireccionEntrega, null, null, null, null);

        var etiqueta = new EtiquetaPaquete(
            paquete.Id.Valor,
            paquete.Etiqueta.NombrePaciente,
            paquete.Etiqueta.NumeroId,
            direccion,
            paquete.Fecha,
            $"NUR-{paquete.Id.Valor:N}");

        var paqueteListo = new PaqueteListo(
            paquete.Id.Valor,
            paquete.PacienteId,
            paquete.Etiqueta.NombrePaciente,
            direccion,
            replica?.ContratoCateringId ?? Guid.Empty,
            etiqueta);

        return new PaquetesListosParaEntregaIntegrationEvent(paquete.Fecha, new[] { paqueteListo });
    }

    private static DireccionGeo CrearDireccion(string calle, string? zona, string? referencia, decimal? latitud, decimal? longitud) =>
        new(
            calle,
            string.IsNullOrWhiteSpace(zona) ? ZonaSinDato : zona,
            Ciudad,
            referencia,
            latitud is not null && longitud is not null ? new Coordenadas(latitud.Value, longitud.Value) : CoordenadasPorDefecto);
}
