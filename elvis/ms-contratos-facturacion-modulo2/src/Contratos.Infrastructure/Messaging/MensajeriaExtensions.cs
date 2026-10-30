using Contratos.Application.Integracion.Manejadores;
using Contratos.Application.Ports;
using Contratos.Infrastructure.Outbox;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

namespace Contratos.Infrastructure.Messaging;

public static class MensajeriaExtensions
{
    // RabbitMQ (exchange topic nurtricenter.events): Outbox para publicar e inbox
    // idempotente para consumir. No hay HTTP entre microservicios.
    public static IServiceCollection AddMensajeria(this IServiceCollection services, IConfiguration configuration)
    {
        services.Configure<RabbitMqOptions>(configuration.GetSection("RabbitMq"));
        services.AddSingleton<RabbitMqConexion>();
        services.AddSingleton<RabbitMqPublicador>();

        services.AddScoped<IIntegrationEventPublisher, OutboxIntegrationEventPublisher>();
        services.AddHostedService<OutboxPublisherBackgroundService>();

        services.AddScoped<IManejadorEventoIntegracion, PacienteRegistradoManejador>();
        services.AddScoped<IManejadorEventoIntegracion, PlanNutricionalCreadoManejador>();
        services.AddScoped<IManejadorEventoIntegracion, EvaluacionRegistradaManejador>();
        services.AddHostedService<ConsumidorEventosIntegracion>();

        return services;
    }
}
