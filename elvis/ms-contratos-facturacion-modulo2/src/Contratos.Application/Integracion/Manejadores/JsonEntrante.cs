using System.Text.Json;
using System.Text.Json.Serialization;

namespace Contratos.Application.Integracion.Manejadores;

// Formatos de los productores: los servicios .NET publican camelCase (con enums
// como string) y los de Python snake_case.
internal static class JsonEntrante
{
    public static readonly JsonSerializerOptions CamelCase = new(JsonSerializerDefaults.Web)
    {
        Converters = { new JsonStringEnumConverter() }
    };

    public static readonly JsonSerializerOptions SnakeCase = new(JsonSerializerDefaults.Web)
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        Converters = { new JsonStringEnumConverter() }
    };

    // Un payload que no se puede leer es un incumplimiento de contrato: el
    // consumidor lo manda a la DLQ en vez de reintentarlo.
    public static T Leer<T>(string json, JsonSerializerOptions opciones) =>
        JsonSerializer.Deserialize<T>(json, opciones)
        ?? throw new JsonException($"Payload vacío para {typeof(T).Name}.");
}
