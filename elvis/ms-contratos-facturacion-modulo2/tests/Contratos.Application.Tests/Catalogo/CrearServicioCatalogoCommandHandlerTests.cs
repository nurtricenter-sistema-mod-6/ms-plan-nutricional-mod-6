using Contratos.Application.Catalogo.CrearServicioCatalogo;
using Contratos.Application.Tests.Fakes;
using Contratos.Domain.Shared;
using Joseco.DDD.Core.Results;

namespace Contratos.Application.Tests.Catalogo;

public class CrearServicioCatalogoCommandHandlerTests
{
    [Fact]
    public async Task Handle_HappyPath_CreaYPersisteElServicio()
    {
        var repo = new FakeServicioCatalogoRepository();
        var unitOfWork = new FakeUnitOfWork();
        var handler = new CrearServicioCatalogoCommandHandler(repo, unitOfWork);
        var command = new CrearServicioCatalogoCommand(TipoServicio.EVALUACION, "Evaluación corporal y consulta", 150m, "BOB");

        var servicioId = await handler.Handle(command, CancellationToken.None);

        var servicio = await repo.GetByIdAsync(servicioId);
        Assert.NotNull(servicio);
        Assert.Equal("Evaluación corporal y consulta", servicio!.Nombre);
        Assert.Equal(150m, servicio.PrecioVigente.Monto);
        Assert.True(servicio.Activo);
        Assert.Equal(1, unitOfWork.Commits);
    }

    [Fact]
    public async Task Handle_SegundoServicioActivoDelMismoTipo_FallaConC15()
    {
        var repo = new FakeServicioCatalogoRepository();
        var unitOfWork = new FakeUnitOfWork();
        var handler = new CrearServicioCatalogoCommandHandler(repo, unitOfWork);
        await handler.Handle(new CrearServicioCatalogoCommand(TipoServicio.CATERING, "Catering 15 días", 1500m, "BOB"), CancellationToken.None);

        var ex = await Assert.ThrowsAsync<DomainException>(() =>
            handler.Handle(new CrearServicioCatalogoCommand(TipoServicio.CATERING, "Catering 30 días", 2800m, "BOB"), CancellationToken.None));

        Assert.Equal("C15_SERVICIO_TIPO_YA_ACTIVO", ex.Error.Code);
        Assert.Equal(ErrorType.Conflict, ex.Error.Type);
        Assert.Equal(1, unitOfWork.Commits);
    }
}
