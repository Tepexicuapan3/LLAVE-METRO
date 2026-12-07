"""Bitácora para el AUDITOR: solo lectura. Nadie la modifica desde la API (el modelo tampoco lo permite)."""

from datetime import datetime

from rest_framework import serializers
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.roles import AUDITOR

from .models import Registro
from .servicio import verificar


class RegistroSerializer(serializers.ModelSerializer):
    class Meta:
        model = Registro
        fields = ["id", "momento", "actor", "accion", "objeto_tipo", "objeto_id", "datos", "ip", "hash"]


class RegistrosView(ListAPIView):
    """GET /api/auditoria/registros/?accion=&actor=&objeto_id=&desde=AAAA-MM-DD&hasta=AAAA-MM-DD — los más recientes
    primero, 50 por página."""

    roles = [AUDITOR]
    serializer_class = RegistroSerializer

    def get_queryset(self):
        qs = Registro.objects.order_by("-id")
        p = self.request.query_params
        if p.get("accion"):
            qs = qs.filter(accion__startswith=p["accion"])
        if p.get("actor"):
            qs = qs.filter(actor__icontains=p["actor"])
        if p.get("objeto_id"):
            qs = qs.filter(objeto_id=p["objeto_id"])
        for campo, filtro in (("desde", "momento__date__gte"), ("hasta", "momento__date__lte")):
            if p.get(campo):
                try:
                    qs = qs.filter(**{filtro: datetime.strptime(p[campo], "%Y-%m-%d").date()})
                except ValueError as e:
                    raise serializers.ValidationError({campo: "Usa el formato AAAA-MM-DD"}) from e
        return qs


class VerificarView(APIView):
    """GET /api/auditoria/verificar/ → {ok, total, ...}: recorre toda la cadena de hashes."""

    roles = [AUDITOR]

    def get(self, request):
        return Response(verificar())
