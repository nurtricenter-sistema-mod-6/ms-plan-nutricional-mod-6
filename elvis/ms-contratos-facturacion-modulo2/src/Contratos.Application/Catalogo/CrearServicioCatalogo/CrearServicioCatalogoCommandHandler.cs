using Contratos.Application.Errors;
using Contratos.Application.Ports;
using Contratos.Domain.Catalogo;
using Contratos.Domain.Shared;
using Joseco.DDD.Core.Abstractions;
using Joseco.DDD.Core.Results;
using MediatR;

namespace Contratos.Application.Catalogo.CrearServicioCatalogo;

public sealed class CrearServicioCatalogoCommandHandler(
    IServicioCatalogoRepository servicioCatalogoRepository,
    IUnitOfWork unitOfWork) : IRequestHandler<CrearServicioCatalogoCommand, Guid>
{
    public async Task<Guid> Handle(CrearServicioCatalogoCommand request, CancellationToken cancellationToken)
    {
        // C15 (RN-26): un solo servicio activo por tipo. Sin esta guarda el
        // índice ux_servicios_catalogo_tipo_activo lo rechaza igual, pero como
        // excepción de base de datos (500) en vez de un 409 con código de catálogo.
        if (await servicioCatalogoRepository.GetByTipoAsync(request.Tipo) is not null)
            throw new DomainException(CatalogoErrors.ServicioTipoYaActivo());

        var precio = Money.Crear(request.Precio, request.Moneda);
        var servicio = ServicioCatalogo.Crear(request.Tipo, request.Nombre, precio);

        await servicioCatalogoRepository.AddAsync(servicio);
        await unitOfWork.CommitAsync(cancellationToken);

        return servicio.ServicioId.Value;
    }
}
