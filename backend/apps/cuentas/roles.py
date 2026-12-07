"""Roles (grupos de Django). Separan quién tramita, quién verifica, quién aprueba, quién administra y quién audita."""

TITULAR = "TITULAR"
VERIFICADOR = "VERIFICADOR"
APROBADOR = "APROBADOR"
ADMIN = "ADMIN"
AUDITOR = "AUDITOR"

ROLES = {
    TITULAR: "Tramita su certificado: genera su llave, consulta su expediente y descarga su .cer",
    VERIFICADOR: "Valida la identidad del titular en persona (y con huella si está activa)",
    APROBADOR: "Autoriza la emisión y revoca certificados",
    ADMIN: "Administra cuentas y roles. No verifica ni aprueba",
    AUDITOR: "Consulta bitácora y expedientes (solo lectura)",
}

# Todo rol que no sea TITULAR es personal: entra con contraseña + TOTP
PERSONAL = frozenset(ROLES) - {TITULAR}

# Combinaciones prohibidas en la misma persona (quien administra cuentas no puede darse acceso a emitir)
INCOMPATIBLES = [frozenset({ADMIN, VERIFICADOR}), frozenset({ADMIN, APROBADOR})]


def roles_de(usuario) -> list[str]:
    if not usuario or not usuario.is_authenticated:
        return []
    return sorted(set(usuario.groups.values_list("name", flat=True)) & set(ROLES))


def tiene_rol(usuario, *roles: str) -> bool:
    return bool(set(roles_de(usuario)) & set(roles))


def es_personal(usuario) -> bool:
    return bool(set(roles_de(usuario)) & PERSONAL)


def conflicto(roles: set[str]) -> frozenset | None:
    """La primera combinación prohibida contenida en `roles`, o None."""
    return next((par for par in INCOMPATIBLES if par <= roles), None)
