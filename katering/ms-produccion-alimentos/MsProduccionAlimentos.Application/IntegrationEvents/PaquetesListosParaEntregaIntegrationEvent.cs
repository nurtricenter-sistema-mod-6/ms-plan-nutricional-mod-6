namespace MsProduccionAlimentos.Application.IntegrationEvents;

/// <summary>
/// Contrato de integración publicado cuando un paquete etiquetado se entrega a logística.
/// Lo consume ms-logistica-entrega para registrar los paquetes pendientes de asignar a una
/// ruta. La estructura coincide con el pact de Logística
/// (ms-logistica-entrega-ms-produccion-alimentos.json): coordenadas anidadas y etiqueta
/// estructurada.
/// Routing key: "paquetes.listos"
/// </summary>
public sealed record PaquetesListosParaEntregaIntegrationEvent(
    DateOnly Fecha,
    IReadOnlyCollection<PaqueteListo> Paquetes);

public sealed record PaqueteListo(
    Guid PaqueteId,
    Guid PacienteId,
    string PacienteNombre,
    DireccionGeo DireccionEntrega,
    Guid ContratoCateringId,
    EtiquetaPaquete Etiqueta);

public sealed record EtiquetaPaquete(
    Guid PaqueteId,
    string NombrePaciente,
    string NroIdentificacion,
    DireccionGeo DireccionEntrega,
    DateOnly Fecha,
    string? CodigoQR);

public sealed record DireccionGeo(
    string Calle,
    string Zona,
    string Ciudad,
    string? Referencia,
    Coordenadas Coordenadas);

public sealed record Coordenadas(decimal Latitud, decimal Longitud);
