namespace MsProduccionAlimentos.Application.ReadModels;

/// <summary>
/// Réplica local (read model) de un paciente con catering, armada solo con eventos de
/// integración: servicio.contratado (contrato, nombre, CI) y calendario.creado (dirección
/// por defecto). Con ella Producción arma el evento paquetes.listos para Logística sin
/// consultar a otros servicios por HTTP.
/// </summary>
public class PacienteCatering
{
    public Guid PacienteId { get; set; }
    public Guid? ContratoCateringId { get; set; }
    public string Nombre { get; set; } = string.Empty;
    public string NroIdentificacion { get; set; } = string.Empty;
    public string? Direccion { get; set; }
    public string? Referencia { get; set; }
    public string? Zona { get; set; }
    public decimal? Latitud { get; set; }
    public decimal? Longitud { get; set; }
}
