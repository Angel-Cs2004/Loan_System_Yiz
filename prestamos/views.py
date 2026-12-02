import uuid

from django.db.models import Count, Prefetch, Q
from catalogo.models import EstadoEjemplar, FichaRecurso

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from users.permissions import EsAdministrador

from auditoria.models import AccionAuditoria
from auditoria.services import registrar

from .models import ColaReserva, EstadoCola, EstadoPrestamo, Feriado, PoliticaPrestamo, Prestamo
from .serializers import (
    ColaCreateSerializer,
    ColaAdminEntradaSerializer,
    ColaRecursoAdminSerializer,
    ColaReservaSerializer,
    DevolucionSerializer,
    FeriadoSerializer,
    PerdidaSerializer,
    PoliticaPrestamoSerializer,
    PrestamoAdminCreateSerializer,
    PrestamoAdminSerializer,
    PrestamoCreateSerializer,
    PrestamoSerializer,
)
from .services import (
    cancelar_prestamo,
    entregar_prestamo,
    marcar_perdido,
    registrar_devolucion,
    registrar_prestamo,
    renovar_prestamo,
    unirse_a_cola,
)


def prestamos_con_detalle():
    return Prestamo.objects.select_related(
        "usuario", "registrado_por", "ejemplar_fisico__ficha_recurso"
    )


def responder(prestamo, codigo=status.HTTP_200_OK):
    return Response(
        PrestamoSerializer(prestamos_con_detalle().get(pk=prestamo.pk)).data,
        status=codigo,
    )


class PoliticaPrestamoAdminListView(generics.ListAPIView):
    queryset = PoliticaPrestamo.objects.order_by("tipo_usuario")
    serializer_class = PoliticaPrestamoSerializer
    permission_classes = [EsAdministrador]


class PoliticaPrestamoAdminDetailView(generics.RetrieveUpdateAPIView):
    queryset = PoliticaPrestamo.objects.all()
    serializer_class = PoliticaPrestamoSerializer
    permission_classes = [EsAdministrador]
    http_method_names = ["get", "patch"]

    def perform_update(self, serializer):
        politica = serializer.save()
        registrar(self.request.user, AccionAuditoria.POLITICA_EDITADA, f'Politica {politica.tipo_usuario}')


class FeriadoAdminListCreateView(generics.ListCreateAPIView):
    queryset = Feriado.objects.all()
    serializer_class = FeriadoSerializer
    permission_classes = [EsAdministrador]


class FeriadoAdminDetailView(generics.RetrieveDestroyAPIView):
    queryset = Feriado.objects.all()
    serializer_class = FeriadoSerializer
    permission_classes = [EsAdministrador]


class PrestamoCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=PrestamoCreateSerializer, responses={201: PrestamoSerializer}
    )
    def post(self, request):
        serializer = PrestamoCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        prestamo = registrar_prestamo(
            request.user, serializer.validated_data["ficha_recurso"]
        )
        return responder(prestamo, status.HTTP_201_CREATED)


class MisPrestamosView(generics.ListAPIView):
    serializer_class = PrestamoSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return prestamos_con_detalle().filter(usuario=self.request.user)


class MiPrestamoCancelarView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=PrestamoSerializer)
    def post(self, request, pk):
        return responder(cancelar_prestamo(pk, request.user))


class ColaListCreateView(generics.ListCreateAPIView):
    serializer_class = ColaReservaSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            ColaReserva.objects.filter(usuario=self.request.user, estado=EstadoCola.ESPERANDO)
            .select_related('ficha_recurso')
        )

    @extend_schema(request=ColaCreateSerializer, responses={201: ColaReservaSerializer})
    def create(self, request, *args, **kwargs):
        serializer = ColaCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entrada = unirse_a_cola(request.user, serializer.validated_data['ficha_recurso'])
        return Response(ColaReservaSerializer(entrada).data, status=status.HTTP_201_CREATED)


class ColaSalirView(generics.DestroyAPIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return ColaReserva.objects.filter(usuario=self.request.user, estado=EstadoCola.ESPERANDO)

    def perform_destroy(self, entrada):
        entrada.estado = EstadoCola.CANCELADO
        entrada.save(update_fields=['estado'])


class ColaAdminListView(generics.ListAPIView):
    serializer_class = ColaAdminEntradaSerializer
    permission_classes = [EsAdministrador]

    @extend_schema(parameters=[
        OpenApiParameter('ficha_recurso', str, description='UUID del recurso'),
        OpenApiParameter('estado', str, description=', '.join(EstadoCola.values)),
    ])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        queryset = ColaReserva.objects.select_related('usuario', 'ficha_recurso').order_by('fecha_solicitud', 'pk')
        ficha = self.request.query_params.get('ficha_recurso')
        if ficha:
            try:
                ficha = uuid.UUID(ficha)
            except ValueError:
                raise ValidationError({'ficha_recurso': 'Debe ser un UUID valido.'})
            queryset = queryset.filter(ficha_recurso_id=ficha)
        estado = self.request.query_params.get('estado')
        if estado:
            if estado not in EstadoCola.values:
                raise ValidationError({'estado': f'Debe ser uno de: {", ".join(EstadoCola.values)}.'})
            queryset = queryset.filter(estado=estado)
        return queryset


class ColaRecursosAdminListView(generics.ListAPIView):
    """Una pagina contiene fichas completas, no fragmentos de una misma cola."""
    serializer_class = ColaRecursoAdminSerializer
    permission_classes = [EsAdministrador]

    @extend_schema(parameters=[
        OpenApiParameter('q', str, description='Nombre del recurso'),
        OpenApiParameter('estado', str, description=', '.join(EstadoCola.values)),
    ])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        # distinct evita multiplicar ejemplares por solicitudes al combinar relaciones.
        queryset = FichaRecurso.objects.select_related('categoria').annotate(
            total_ejemplares=Count('ejemplares', filter=~Q(ejemplares__estado=EstadoEjemplar.DADO_DE_BAJA), distinct=True),
            disponibles=Count('ejemplares', filter=Q(ejemplares__estado=EstadoEjemplar.DISPONIBLE), distinct=True),
            prestados=Count('ejemplares', filter=Q(ejemplares__estado=EstadoEjemplar.PRESTADO), distinct=True),
            reservados=Count('ejemplares', filter=Q(ejemplares__estado=EstadoEjemplar.RESERVADO), distinct=True),
            mantenimiento=Count('ejemplares', filter=Q(ejemplares__estado=EstadoEjemplar.EN_MANTENIMIENTO), distinct=True),
            esperando=Count('cola', filter=Q(cola__estado=EstadoCola.ESPERANDO), distinct=True),
            atendidos=Count('cola', filter=Q(cola__estado=EstadoCola.ATENDIDO), distinct=True),
            cancelados=Count('cola', filter=Q(cola__estado=EstadoCola.CANCELADO), distinct=True),
        ).filter(Q(esperando__gt=0) | Q(atendidos__gt=0) | Q(cancelados__gt=0))
        q = self.request.query_params.get('q', '').strip()
        if q:
            queryset = queryset.filter(nombre__icontains=q)
        estado = self.request.query_params.get('estado')
        conteos = {EstadoCola.ESPERANDO: 'esperando', EstadoCola.ATENDIDO: 'atendidos', EstadoCola.CANCELADO: 'cancelados'}
        if estado:
            if estado not in conteos:
                raise ValidationError({'estado': f'Debe ser uno de: {", ".join(EstadoCola.values)}.'})
            queryset = queryset.filter(**{f'{conteos[estado]}__gt': 0})
        return queryset.prefetch_related(Prefetch(
            'cola', queryset=ColaReserva.objects.filter(estado=EstadoCola.ESPERANDO)
                .select_related('usuario', 'ficha_recurso').order_by('fecha_solicitud', 'pk'),
            to_attr='cola_pendiente',
        )).order_by('-esperando', 'nombre', 'pk')


def validar_filtro_estado(estado):
    if estado not in EstadoPrestamo.values:
        raise ValidationError(
            {"estado": f'Debe ser uno de: {", ".join(EstadoPrestamo.values)}.'}
        )
    return estado


class PrestamoListView(generics.ListAPIView):
    serializer_class = PrestamoAdminSerializer
    permission_classes = [EsAdministrador]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "estado", str, description=", ".join(EstadoPrestamo.values)
            ),
            OpenApiParameter(
                "usuario", int, description="id del usuario, para ver su historial"
            ),
            OpenApiParameter(
                "codigo_inventario",
                str,
                description="codigo de la etiqueta del ejemplar (LAP-002)",
            ),
            OpenApiParameter(
                "ficha_recurso",
                str,
                description="UUID del recurso, para ver su historial",
            ),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        request=PrestamoAdminCreateSerializer, responses={201: PrestamoSerializer}
    )
    def post(self, request):
        serializer = PrestamoAdminCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        prestamo = registrar_prestamo(
            datos["usuario"],
            datos["ficha_recurso"],
            ejemplar=datos.get("ejemplar"),
            registrado_por=request.user,
        )
        return responder(prestamo, status.HTTP_201_CREATED)

    def get_queryset(self):
        queryset = prestamos_con_detalle()
        estado = self.request.query_params.get("estado")
        if estado:
            queryset = queryset.filter(estado=validar_filtro_estado(estado))

        usuario = self.request.query_params.get("usuario")
        if usuario:
            if not usuario.isdigit():
                raise ValidationError(
                    {"usuario": "Debe ser el id numerico del usuario."}
                )
            queryset = queryset.filter(usuario_id=int(usuario))

        codigo = self.request.query_params.get("codigo_inventario")
        if codigo:
            queryset = queryset.filter(
                ejemplar_fisico__codigo_inventario=codigo.strip().upper()
            )

        ficha = self.request.query_params.get("ficha_recurso")
        if ficha:
            try:
                ficha = uuid.UUID(ficha)
            except ValueError:
                raise ValidationError({"ficha_recurso": "Debe ser un UUID valido."})
            queryset = queryset.filter(ejemplar_fisico__ficha_recurso_id=ficha)
        return queryset


class PrestamoDetailView(generics.RetrieveAPIView):
    serializer_class = PrestamoSerializer
    permission_classes = [EsAdministrador]

    def get_queryset(self):
        return prestamos_con_detalle()


class PrestamoCancelarAdminView(APIView):
    permission_classes = [EsAdministrador]

    @extend_schema(request=None, responses=PrestamoSerializer)
    def post(self, request, pk):
        prestamo = cancelar_prestamo(pk)
        registrar(request.user, AccionAuditoria.PRESTAMO_CANCELADO, f'Prestamo #{prestamo.pk}')
        return responder(prestamo)


class PrestamoEntregaView(APIView):
    permission_classes = [EsAdministrador]

    @extend_schema(request=None, responses=PrestamoSerializer)
    def post(self, request, pk):
        return responder(entregar_prestamo(pk, request.user))


class PrestamoDevolucionView(APIView):
    permission_classes = [EsAdministrador]

    @extend_schema(request=DevolucionSerializer, responses=PrestamoSerializer)
    def post(self, request, pk):
        serializer = DevolucionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        return responder(
            registrar_devolucion(pk, datos["condicion"], datos.get("observaciones", ""))
        )


class PrestamoPerdidoView(APIView):
    permission_classes = [EsAdministrador]

    @extend_schema(request=PerdidaSerializer, responses=PrestamoSerializer)
    def post(self, request, pk):
        serializer = PerdidaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        prestamo = marcar_perdido(pk, serializer.validated_data.get("observaciones", ""))
        registrar(request.user, AccionAuditoria.PRESTAMO_PERDIDO, f'Prestamo #{prestamo.pk}')
        return responder(prestamo)


class PrestamoRenovarAdminView(APIView):
    permission_classes = [EsAdministrador]

    @extend_schema(request=None, responses=PrestamoSerializer)
    def post(self, request, pk):
        return responder(renovar_prestamo(pk))
