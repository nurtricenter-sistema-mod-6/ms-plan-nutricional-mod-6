using System.Globalization;
using System.Text.Json;

namespace MsProduccionAlimentos.Application.IntegrationEvents.Manejadores;

/// <summary>
/// Lectura tolerante de payloads de otros equipos: los servicios .NET publican camelCase y
/// los de Python snake_case, así que cada campo se busca por cualquiera de sus nombres.
/// Un campo obligatorio ausente lanza ArgumentException (el mensaje va a la DLQ).
/// </summary>
internal static class PayloadJson
{
    public static JsonElement Leer(string json)
    {
        using var documento = JsonDocument.Parse(json);
        return documento.RootElement.Clone();
    }

    public static JsonElement? Opcional(JsonElement e, params string[] nombres)
    {
        foreach (var nombre in nombres)
        {
            if (e.TryGetProperty(nombre, out var valor) && valor.ValueKind != JsonValueKind.Null)
                return valor;
        }

        return null;
    }

    public static JsonElement Requerido(JsonElement e, params string[] nombres) =>
        Opcional(e, nombres) ?? throw new ArgumentException($"Falta el campo '{nombres[0]}' en el evento.");

    public static Guid Guid(JsonElement e, params string[] nombres) => Requerido(e, nombres).GetGuid();

    public static string Texto(JsonElement e, params string[] nombres) => Requerido(e, nombres).GetString()!;

    public static string? TextoOpcional(JsonElement e, params string[] nombres) => Opcional(e, nombres)?.GetString();

    public static DateOnly Fecha(JsonElement e, params string[] nombres) =>
        DateOnly.Parse(Texto(e, nombres)[..10], CultureInfo.InvariantCulture);

    public static decimal? Decimal(JsonElement e, params string[] nombres) => Opcional(e, nombres)?.GetDecimal();
}
