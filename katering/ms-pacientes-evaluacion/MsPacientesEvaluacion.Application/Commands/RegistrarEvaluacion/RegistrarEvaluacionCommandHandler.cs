using MediatR;
using MsPacientesEvaluacion.Application.Interfaces;
using MsPacientesEvaluacion.Application.IntegrationEvents;
using MsPacientesEvaluacion.Domain.Enums;
using MsPacientesEvaluacion.Domain.ValueObjects;

namespace MsPacientesEvaluacion.Application.Commands.RegistrarEvaluacion;

public class RegistrarEvaluacionCommandHandler : IRequestHandler<RegistrarEvaluacionCommand, Unit>
{
    // Las evaluaciones de seguimiento son controles: ms-contratos-facturacion decide con
    // este tipo si corresponde cobrar un control adicional (paciente sin catering vigente).
    private const string TipoControl = "CONTROL";

    private readonly IPacienteRepository _repository;
    private readonly IUnitOfWork _unitOfWork;
    private readonly IIntegrationEventOutbox _outbox;

    public RegistrarEvaluacionCommandHandler(
        IPacienteRepository repository,
        IUnitOfWork unitOfWork,
        IIntegrationEventOutbox outbox)
    {
        _repository = repository;
        _unitOfWork = unitOfWork;
        _outbox = outbox;
    }

    public async Task<Unit> Handle(RegistrarEvaluacionCommand request, CancellationToken cancellationToken)
    {
        var pacienteId = PacienteId.De(request.PacienteId);
        var paciente = await _repository.ObtenerPorId(pacienteId)
            ?? throw new KeyNotFoundException($"Paciente {request.PacienteId} no encontrado.");

        var medidas = Medidas.Crear(request.Cintura, request.Cadera, request.Imc);
        var adherencia = Enum.Parse<NivelAdherencia>(request.Adherencia, ignoreCase: true);
        
        paciente.RegistrarEvaluacion(request.Fecha, request.Peso, medidas, request.Observaciones, adherencia, request.PlanId);

        // Transactional Outbox: el evento se guarda en el mismo GuardarCambios que la evaluación.
        var evaluacion = paciente.Evaluaciones[^1];
        _outbox.Enqueuear("evaluacion.registrada", new EvaluacionRegistradaIntegrationEvent(
            request.PacienteId,
            evaluacion.Id.Valor,
            evaluacion.Fecha,
            TipoControl));

        await _unitOfWork.GuardarCambios(cancellationToken);
        return Unit.Value;
    }
}
