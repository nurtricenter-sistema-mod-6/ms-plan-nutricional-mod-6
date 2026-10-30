using System.IdentityModel.Tokens.Jwt;
using System.Security.Claims;
using System.Text;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.IdentityModel.Tokens;

namespace MsPacientesEvaluacion.ContractTests;

/// <summary>
/// Agrega a cada request de la verificación Pact un JWT válido (mismo secreto, issuer y
/// audience que emite el API Gateway). El contrato verifica la forma de las respuestas; la
/// autenticación la cubren los tests de integración.
/// </summary>
public sealed class TokenDePruebaStartupFilter : IStartupFilter
{
    public Action<IApplicationBuilder> Configure(Action<IApplicationBuilder> next) => app =>
    {
        var token = GenerarToken();
        app.Use((context, siguiente) =>
        {
            if (!context.Request.Headers.ContainsKey("Authorization"))
                context.Request.Headers.Authorization = $"Bearer {token}";
            return siguiente();
        });
        next(app);
    };

    private static string GenerarToken()
    {
        var credenciales = new SigningCredentials(
            new SymmetricSecurityKey(Encoding.UTF8.GetBytes("nurtricenter-secreto-compartido-2026")),
            SecurityAlgorithms.HmacSha256);

        var token = new JwtSecurityToken(
            issuer: "nurtricenter-gateway",
            audience: "nurtricenter-api",
            claims: new[] { new Claim(JwtRegisteredClaimNames.Sub, "pact"), new Claim("rol", "admin") },
            expires: DateTime.UtcNow.AddMinutes(30),
            signingCredentials: credenciales);

        return new JwtSecurityTokenHandler().WriteToken(token);
    }
}
