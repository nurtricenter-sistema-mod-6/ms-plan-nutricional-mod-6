using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using MsPacientesEvaluacion.Application.Interfaces;
using MsPacientesEvaluacion.Application.IntegrationEvents.Manejadores;
using MsPacientesEvaluacion.Infrastructure.Inbox;
using MsPacientesEvaluacion.Infrastructure.Messaging;
using MsPacientesEvaluacion.Infrastructure.Outbox;
using MsPacientesEvaluacion.Infrastructure.Persistence;
using MsPacientesEvaluacion.Infrastructure.Persistence.Repositories;

namespace MsPacientesEvaluacion.Infrastructure;

public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(
        this IServiceCollection services,
        IConfiguration configuration)
    {
        services.AddDbContext<PacientesDbContext>(options =>
            options.UseSqlServer(configuration.GetConnectionString("PacientesConnection")));

        services.AddScoped<IPacienteRepository, PacienteRepository>();
        services.AddScoped<IUnitOfWork, UnitOfWork>();
        services.AddScoped<IPacientesDbContext>(sp => sp.GetRequiredService<PacientesDbContext>());

        // Mensajería (RabbitMQ, exchange topic "nurtricenter.events"). Toda la comunicación
        // con los demás microservicios es asíncrona por aquí; no hay llamadas HTTP entre servicios.
        services.Configure<RabbitMqOptions>(configuration.GetSection("RabbitMq"));
        services.AddSingleton<RabbitMqConexion>();
        services.AddSingleton<IEventPublisher, RabbitMqEventPublisher>();

        // Patrón Transactional Outbox: el handler escribe en OutboxMessages dentro de la
        // misma transacción que el aggregate (EfOutboxWriter); este BackgroundService la
        // publica a RabbitMQ por separado, garantizando entrega "al menos una vez" aunque
        // el proceso se caiga justo después de guardar en la base.
        services.AddScoped<IIntegrationEventOutbox, EfOutboxWriter>();
        services.AddHostedService<OutboxPublisherBackgroundService>();

        // Consumo: una cola por servicio, inbox idempotente (EventosProcesados) y DLQ.
        services.AddScoped<IReceivedIntegrationEventsStore, EfReceivedIntegrationEventsStore>();
        services.AddHostedService<ConsumidorEventosIntegracion>();
        AgregarBitacora(services, "orden.cancelada", "Orden de producción cancelada (ms-produccion-alimentos)");
        AgregarBitacora(services, "servicio.contratado", "Servicio contratado por el paciente (ms-contratos-facturacion)");
        AgregarBitacora(services, "contrato.cancelado", "Contrato cancelado (ms-contratos-facturacion)");
        AgregarBitacora(services, "contrato.completado", "Contrato completado (ms-contratos-facturacion)");
        AgregarBitacora(services, "entrega.confirmada", "Entrega confirmada con constancia (ms-logistica-entrega)");
        AgregarBitacora(services, "incidencia_entrega.registrada", "Incidencia de entrega (ms-logistica-entrega)");
        AgregarBitacora(services, "calendario.completado", "Período de catering completado (ms-catering)");

        return services;
    }

    private static void AgregarBitacora(IServiceCollection services, string routingKey, string descripcion) =>
        services.AddScoped<IManejadorEventoIntegracion>(sp =>
            new BitacoraEventoManejador(routingKey, descripcion, sp.GetRequiredService<ILogger<BitacoraEventoManejador>>()));
}
