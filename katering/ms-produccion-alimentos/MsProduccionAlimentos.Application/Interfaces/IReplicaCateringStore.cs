using MsProduccionAlimentos.Application.ReadModels;

namespace MsProduccionAlimentos.Application.Interfaces;

/// <summary>
/// Acceso a la réplica local de datos de catering. Los cambios quedan en el DbContext del
/// scope y se guardan junto con el registro del inbox (misma transacción del consumidor).
/// </summary>
public interface IReplicaCateringStore
{
    Task<PacienteCatering?> ObtenerPacienteAsync(Guid pacienteId, CancellationToken cancellationToken = default);
    void AgregarPaciente(PacienteCatering paciente);
    Task<DireccionEntregaDia?> ObtenerDireccionDiaAsync(Guid pacienteId, DateOnly fecha, CancellationToken cancellationToken = default);
    void AgregarDireccionDia(DireccionEntregaDia direccion);
}
