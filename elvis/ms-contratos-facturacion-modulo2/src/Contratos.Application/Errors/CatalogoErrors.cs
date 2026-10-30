using Joseco.DDD.Core.Results;

namespace Contratos.Application.Errors;

public static class CatalogoErrors
{
    public static Error ServicioInactivo() => new(
        "C9_SERVICIO_INACTIVO",
        "No se puede contratar un servicio inactivo en el catálogo.",
        ErrorType.Validation);

    // C15 (RN-26): un solo servicio activo por tipo; respaldado por el índice
    // único filtrado ux_servicios_catalogo_tipo_activo (§14).
    public static Error ServicioTipoYaActivo() => new(
        "C15_SERVICIO_TIPO_YA_ACTIVO",
        "Ya existe un servicio activo de este tipo en el catálogo. Desactívelo o actualice su precio.",
        ErrorType.Conflict);

    public static Error ServicioNoEncontrado() => new(
        "SERVICIO_NO_ENCONTRADO",
        "No existe un servicio del catálogo con el identificador indicado.",
        ErrorType.NotFound);

    // Referencia interna que el sistema debería garantizar: el catálogo no
    // tiene configurado un servicio activo para el tipo pedido.
    public static Error CatalogoMalConfigurado() => new(
        "CATALOGO_MAL_CONFIGURADO",
        "El catálogo no tiene configurado un servicio activo para este tipo. Contacte al administrador.",
        ErrorType.Failure);
}
