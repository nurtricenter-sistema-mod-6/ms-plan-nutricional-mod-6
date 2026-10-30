namespace MsProduccionAlimentos.Application.ReadModels;

/// <summary>
/// Dirección de entrega de un paciente para un día puntual, cuando difiere de la dirección
/// por defecto del calendario (evento direccion_entrega.cambiada de ms-catering).
/// </summary>
public class DireccionEntregaDia
{
    public Guid PacienteId { get; set; }
    public DateOnly Fecha { get; set; }
    public string Direccion { get; set; } = string.Empty;
    public string? Referencia { get; set; }
    public string? Zona { get; set; }
    public decimal? Latitud { get; set; }
    public decimal? Longitud { get; set; }
}
