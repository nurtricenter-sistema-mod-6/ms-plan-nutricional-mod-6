using Microsoft.EntityFrameworkCore;
using MsProduccionAlimentos.Application.Interfaces;
using MsProduccionAlimentos.Application.ReadModels;

namespace MsProduccionAlimentos.Infrastructure.Persistence;

public sealed class ReplicaCateringStore : IReplicaCateringStore
{
    private readonly NurTricenterDbContext _context;

    public ReplicaCateringStore(NurTricenterDbContext context)
    {
        _context = context;
    }

    public Task<PacienteCatering?> ObtenerPacienteAsync(Guid pacienteId, CancellationToken cancellationToken = default) =>
        _context.PacientesCatering.FirstOrDefaultAsync(p => p.PacienteId == pacienteId, cancellationToken);

    public void AgregarPaciente(PacienteCatering paciente) => _context.PacientesCatering.Add(paciente);

    public Task<DireccionEntregaDia?> ObtenerDireccionDiaAsync(Guid pacienteId, DateOnly fecha, CancellationToken cancellationToken = default) =>
        _context.DireccionesEntregaDia.FirstOrDefaultAsync(d => d.PacienteId == pacienteId && d.Fecha == fecha, cancellationToken);

    public void AgregarDireccionDia(DireccionEntregaDia direccion) => _context.DireccionesEntregaDia.Add(direccion);
}
