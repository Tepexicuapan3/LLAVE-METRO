"""Roles (grupos de Django). Separan quién tramita, quién verifica, quién aprueba, quién administra y quién audita."""

TITULAR = "TITULAR"
VERIFICADOR = "VERIFICADOR"
APROBADOR = "APROBADOR"
ADMIN = "ADMIN"
AUDITOR = "AUDITOR"
OFICIAL_EMISION = "OFICIAL_EMISION"

ROLES = {
    TITULAR: "Tramita su certificado: genera su llave, consulta su expediente y descarga su .cer",
    VERIFICADOR: "Valida la identidad del titular en persona con su identificación y enrola su biometría",
    APROBADOR: "Autoriza la emisión y revoca certificados",
    ADMIN: "Administra cuentas y roles. No verifica ni aprueba",
    AUDITOR: "Consulta bitácora y expedientes (solo lectura)",
    OFICIAL_EMISION: "Atiende la ventanilla: compara la biometría del titular y entrega su firma en la USB",
}

# Todo rol que no sea TITULAR es personal: entra con contraseña + TOTP
PERSONAL = frozenset(ROLES) - {TITULAR}

# Combinaciones prohibidas en la misma persona (quien administra cuentas no puede darse acceso a emitir)
INCOMPATIBLES = [frozenset({ADMIN, VERIFICADOR}), frozenset({ADMIN, APROBADOR}), frozenset({ADMIN, OFICIAL_EMISION})]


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
