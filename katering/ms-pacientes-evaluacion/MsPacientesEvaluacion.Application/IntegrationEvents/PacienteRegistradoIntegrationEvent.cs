namespace MsPacientesEvaluacion.Application.IntegrationEvents;

/// <summary>
/// Contrato de integración publicado en RabbitMQ cuando se registra un paciente.
/// Es independiente del evento de dominio PacienteRegistrado: usa solo tipos primitivos
/// para no acoplar a otros microservicios con los Value Objects internos de este dominio.
/// Lleva NroIdentificacion y Contacto porque ms-contratos-facturacion arma con ellos su
/// réplica local del paciente (no vuelve a preguntarlos por HTTP).
/// Routing key: "paciente.registrado"
/// </summary>
public sealed record PacienteRegistradoIntegrationEvent(
    Guid PacienteId,
    string Nombre,
    string NroIdentificacion,
    ContactoPaciente Contacto,
    DateTime FechaRegistro);

public sealed record ContactoPaciente(
    string Telefono,
    string Email,
    string Direccion);
