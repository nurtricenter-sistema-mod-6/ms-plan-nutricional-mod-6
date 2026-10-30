# Imagen de ms-contratos-facturacion (Módulo 5: integración con Gateway, Consul y RabbitMQ).
# Etapa 1: compila y publica. Etapa 2: solo el runtime de ASP.NET.
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS builder
WORKDIR /src

# Primero los .csproj, para cachear el restore mientras no cambien las dependencias.
COPY src/Contratos.Domain/Contratos.Domain.csproj src/Contratos.Domain/
COPY src/Contratos.Application/Contratos.Application.csproj src/Contratos.Application/
COPY src/Contratos.Infrastructure/Contratos.Infrastructure.csproj src/Contratos.Infrastructure/
COPY src/Contratos.WebApi/Contratos.WebApi.csproj src/Contratos.WebApi/
RUN dotnet restore src/Contratos.WebApi/Contratos.WebApi.csproj

COPY src/ src/
RUN dotnet publish src/Contratos.WebApi/Contratos.WebApi.csproj -c Release --no-restore -o /app/publish

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app
COPY --from=builder /app/publish .
EXPOSE 8080
ENTRYPOINT ["dotnet", "Contratos.WebApi.dll"]
