"""Enrolar (verificador) y comparar 1:1 (oficial de emisión). Las reglas viven aquí, no en las vistas.

    EN_REVISION ── verificador ENROLA huella/iris (con la identificación en la mano) ──► validar_identidad
    APROBADO    ── oficial COMPARA 1:1 ── COINCIDE ──► Comprobacion (5 min, un solo uso, de ese oficial)
                                                        └──► servicio.emitir_en_ventanilla la CONSUME
"""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.auditoria.servicio import registrar
from apps.cuentas.models import Usuario
from apps.cuentas.roles import OFICIAL_EMISION, VERIFICADOR, tiene_rol
from apps.expedientes.models import Estado, Expediente
from apps.expedientes.servicio import ErrorExpediente

from .comparador import MuestraInvalida, comparador
from .models import AUTORIZAN, POSICIONES, Comprobacion, Enrolamiento, Modalidad

VENTANA_FALLOS = timedelta(minutes=15)


def _modalidad(modalidad: str, posicion: str) -> tuple[str, str]:
    if modalidad not in Modalidad.values:
        raise ErrorExpediente(f"Modalidad desconocida. Opciones: {', '.join(Modalidad.values)}", 400)
    if posicion not in POSICIONES[modalidad]:
        raise ErrorExpediente(f"Posición no válida para {modalidad}: {', '.join(POSICIONES[modalidad])}", 400)
    return modalidad, posicion


def dio_consentimiento(titular: Usuario) -> bool:
    from apps.cuentas.models import Consentimiento

    return Consentimiento.objects.filter(usuario=titular, documento=Consentimiento.Documento.BIOMETRIA).exists()


def consentir(titular: Usuario, request=None):
    """El titular acepta, desde SU sesión, el tratamiento de sus datos biométricos (dato sensible: consentimiento
    expreso). Queda la versión del aviso que aceptó. Idempotente por versión."""
    from apps.auditoria.servicio import ip_de
    from apps.cuentas.models import Consentimiento

    version = settings.LLAVE["AVISO_VERSION"]
    _, nuevo = Consentimiento.objects.get_or_create(
        usuario=titular, documento=Consentimiento.Documento.BIOMETRIA, version=version,
        defaults={"ip": ip_de(request)})
    if nuevo:
        registrar("consentimiento.biometria", actor=f"usuario:{titular.username}", objeto=titular, request=request,
                  datos={"version": version})


def desactivar(titular: Usuario, motivo: str, actor: str, request=None) -> int:
    """Baja de la biometría (p. ej. suplantación: las plantillas son del impostor). Se conservan inactivas para la
    auditoría; ya no autorizan nada."""
    n = Enrolamiento.objects.filter(titular=titular, activo=True).update(activo=False)
    if n:
        registrar("biometria.baja", actor=actor, objeto=titular, request=request, datos={"motivo": motivo, "n": n})
    return n


def enrolados(titular: Usuario) -> list[Enrolamiento]:
    return list(Enrolamiento.objects.filter(titular=titular, activo=True))


def puede_autorizar(titular: Usuario) -> bool:
    """¿Tiene al menos una huella o un iris enrolados? Sin eso no se valida la identidad."""
    return Enrolamiento.objects.filter(titular=titular, activo=True, modalidad__in=AUTORIZAN).exists()


@transaction.atomic
def enrolar(exp: Expediente, verificador: Usuario, modalidad: str, posicion: str, muestra: dict,
            request=None) -> Enrolamiento:
    exp = Expediente.objects.select_for_update().select_related("titular").get(pk=exp.pk)
    if not tiene_rol(verificador, VERIFICADOR):
        raise ErrorExpediente("Solo un verificador enrola la biometría", 403)
    if verificador.pk == exp.titular_id:
        raise ErrorExpediente("No puedes enrolar tu propia biometría", 403)
    if exp.estado != Estado.EN_REVISION:
        raise ErrorExpediente("Se enrola mientras el expediente está EN REVISIÓN, con la persona presente")
    if not dio_consentimiento(exp.titular):
        raise ErrorExpediente("El titular todavía no acepta el tratamiento de sus datos biométricos: debe hacerlo "
                              "desde su cuenta, en «Mi trámite»", 400)
    modalidad, posicion = _modalidad(modalidad, posicion)
    motor = comparador()
    try:
        plantilla, calidad = motor.plantilla_de(muestra)
    except MuestraInvalida as e:
        raise ErrorExpediente(str(e), 400) from e
    # Reenrolar la misma posición reemplaza a la anterior (que se conserva inactiva para la auditoría)
    Enrolamiento.objects.filter(titular=exp.titular, modalidad=modalidad, posicion=posicion,
                                activo=True).update(activo=False)
    nuevo = Enrolamiento.objects.create(titular=exp.titular, modalidad=modalidad, posicion=posicion,
                                        plantilla=plantilla, proveedor=motor.proveedor, calidad=calidad,
                                        verificador=verificador, expediente=exp)
    registrar("biometria.enrolar", actor=f"usuario:{verificador.username}", objeto=nuevo, request=request,
              datos={"titular": exp.titular.username, "modalidad": modalidad, "posicion": posicion,
                     "proveedor": motor.proveedor, "calidad": calidad})
    return nuevo


def puede_emitir(exp: Expediente, oficial: Usuario) -> ErrorExpediente | None:
    """None si este oficial puede atender este expediente en la ventanilla; si no, el error a devolver."""
    if not tiene_rol(oficial, OFICIAL_EMISION):
        return ErrorExpediente("Solo un oficial de emisión atiende la ventanilla", 403)
    if oficial.pk == exp.titular_id:
        return ErrorExpediente("No puedes emitir tu propia firma", 403)
    if oficial.pk in (exp.verificador_id, exp.aprobador_id):
        return ErrorExpediente("Validaste o aprobaste este expediente: la firma la entrega otra persona", 403)
    if exp.estado != Estado.APROBADO:
        return ErrorExpediente("El expediente debe estar APROBADO")
    return None


def comparar(exp: Expediente, oficial: Usuario, modalidad: str, posicion: str, muestra: dict,
             request=None) -> Comprobacion:
    exp = Expediente.objects.select_related("titular").get(pk=exp.pk)
    error = puede_emitir(exp, oficial)
    if error:
        raise error
    modalidad, posicion = _modalidad(modalidad, posicion)
    if modalidad not in AUTORIZAN:
        raise ErrorExpediente("El rostro solo es apoyo visual: la emisión la autoriza la huella o el iris", 400)
    ajustes = settings.LLAVE
    fallos = Comprobacion.objects.filter(expediente=exp, resultado=Comprobacion.Resultado.NO_COINCIDE,
                                         creado__gte=timezone.now() - VENTANA_FALLOS).count()
    if fallos >= ajustes["BIOMETRIA_MAX_FALLOS"]:
        raise ErrorExpediente("Demasiadas comparaciones fallidas: espera 15 minutos o revisa la identidad de la "
                              "persona", 429)
    motor = comparador()
    plantilla = Enrolamiento.objects.filter(titular=exp.titular, modalidad=modalidad, posicion=posicion,
                                            proveedor=motor.proveedor, activo=True).first()
    if plantilla is None:
        raise ErrorExpediente(f"El titular no tiene enrolado {modalidad} {posicion} con este lector", 409)
    try:
        resultado = motor.comparar(plantilla.plantilla, muestra)
    except MuestraInvalida as e:
        raise ErrorExpediente(str(e), 400) from e
    comp = Comprobacion.objects.create(
        expediente=exp, titular=exp.titular, oficial=oficial, modalidad=modalidad, puntaje=resultado.puntaje,
        proveedor=motor.proveedor, vence=timezone.now() + timedelta(seconds=ajustes["BIOMETRIA_VIDA_SEGUNDOS"]),
        resultado=Comprobacion.Resultado.COINCIDE if resultado.coincide else Comprobacion.Resultado.NO_COINCIDE)
    registrar("biometria.comparar", actor=f"usuario:{oficial.username}", objeto=comp, request=request,
              datos={"titular": exp.titular.username, "modalidad": modalidad, "posicion": posicion,
                     "resultado": comp.resultado, "puntaje": comp.puntaje})
    return comp


def consumir(comprobacion_id, exp: Expediente, oficial: Usuario) -> Comprobacion:
    """Dentro de la transacción de emisión: si la emisión falla, la comprobación vuelve a quedar libre."""
    comp = Comprobacion.objects.select_for_update().filter(pk=comprobacion_id).first()
    if comp is None or comp.expediente_id != exp.pk or comp.titular_id != exp.titular_id:
        raise ErrorExpediente("No hay una comparación biométrica de este titular", 403)
    if comp.oficial_id != oficial.pk:
        raise ErrorExpediente("La comparación la hizo otro oficial", 403)
    if comp.resultado != Comprobacion.Resultado.COINCIDE:
        raise ErrorExpediente("La biometría no coincidió: no se puede generar la firma", 403)
    if comp.usada is not None:
        raise ErrorExpediente("Esa comparación ya se usó: vuelve a comparar", 403)
    if comp.vence <= timezone.now():
        raise ErrorExpediente("La comparación venció: vuelve a comparar", 403)
    comp.usada = timezone.now()
    comp.save(update_fields=["usada"])
    return comp
