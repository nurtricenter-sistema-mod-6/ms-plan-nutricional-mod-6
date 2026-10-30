using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using MsProduccionAlimentos.Application.Interfaces;
using Microsoft.Extensions.Logging;
using MsProduccionAlimentos.Application.IntegrationEvents.Manejadores;
using MsProduccionAlimentos.Infrastructure.Inbox;
using MsProduccionAlimentos.Infrastructure.Messaging;
using MsProduccionAlimentos.Infrastructure.Outbox;
using MsProduccionAlimentos.Infrastructure.Persistence;
using MsProduccionAlimentos.Infrastructure.Persistence.Repositories;

namespace MsProduccionAlimentos.Infrastructure;

public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(
        this IServiceCollection services,
        IConfiguration configuration)
    {
        services.AddDbContext<NurTricenterDbContext>(options =>
            options.UseSqlServer(
                configuration.GetConnectionString("DefaultConnection"),
                sqlOptions => sqlOptions.EnableRetryOnFailure(
                    maxRetryCount: 10,
                    maxRetryDelay: TimeSpan.FromSeconds(5),
                    errorNumbersToAdd: null)));

        services.AddScoped<IOrdenRepository, OrdenRepository>();
        services.AddScoped<IPaqueteRepository, PaqueteRepository>();
        services.AddScoped<IUnitOfWork, UnitOfWork>();
        services.AddScoped<INurTricenterDbContext>(sp =>
            sp.GetRequiredService<NurTricenterDbContext>());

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
        // ms-catering y ms-contratos alimentan la réplica local que se usa para etiquetar
        // los paquetes y armar paquetes.listos para Logística.
        services.AddScoped<IReceivedIntegrationEventsStore, EfReceivedIntegrationEventsStore>();
        services.AddScoped<IReplicaCateringStore, ReplicaCateringStore>();
        services.AddHostedService<ConsumidorEventosIntegracion>();
        services.AddScoped<IManejadorEventoIntegracion, ServicioContratadoManejador>();
        services.AddScoped<IManejadorEventoIntegracion, CalendarioCreadoManejador>();
        services.AddScoped<IManejadorEventoIntegracion, DireccionEntregaCambiadaManejador>();
        AgregarBitacora(services, "paciente.registrado", "Paciente registrado (ms-pacientes-evaluacion)");
        AgregarBitacora(services, "dia_sin_entrega.marcado", "Día sin entrega (ms-catering)");
        AgregarBitacora(services, "calendario.cancelado", "Calendario de entregas cancelado (ms-catering)");
        AgregarBitacora(services, "calendario.completado", "Calendario de entregas completado (ms-catering)");
        AgregarBitacora(services, "plan_nutricional.actualizado", "Plan nutricional actualizado (ms-plan-nutricional)");

        return services;
    }

    private static void AgregarBitacora(IServiceCollection services, string routingKey, string descripcion) =>
        services.AddScoped<IManejadorEventoIntegracion>(sp =>
            new BitacoraEventoManejador(routingKey, descripcion, sp.GetRequiredService<ILogger<BitacoraEventoManejador>>()));
}
