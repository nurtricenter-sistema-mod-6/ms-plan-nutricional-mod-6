using System.IdentityModel.Tokens.Jwt;
using System.Security.Claims;
using System.Text;
using Microsoft.IdentityModel.Tokens;

namespace MsPacientesEvaluacion.IntegrationTests.Infrastructure;

/// <summary>
/// Genera un JWT con el mismo secreto, issuer y audience que el API Gateway (ver la sección
/// Jwt de appsettings.json), para probar los endpoints protegidos sin levantar el Gateway.
/// </summary>
public static class TokenDePrueba
{
    public static string Generar(string rol)
    {
        var credenciales = new SigningCredentials(
            new SymmetricSecurityKey(Encoding.UTF8.GetBytes("nurtricenter-secreto-compartido-2026")),
            SecurityAlgorithms.HmacSha256);

        var token = new JwtSecurityToken(
            issuer: "nurtricenter-gateway",
            audience: "nurtricenter-api",
            claims: new[] { new Claim(JwtRegisteredClaimNames.Sub, "tests"), new Claim("rol", rol) },
            expires: DateTime.UtcNow.AddMinutes(10),
            signingCredentials: credenciales);

        return new JwtSecurityTokenHandler().WriteToken(token);
    }
}
