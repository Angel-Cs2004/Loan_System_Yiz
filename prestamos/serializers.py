from django.contrib.auth import get_user_model
from django.db.models import Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from catalogo.models import CondicionEjemplar, EjemplarFisico, EstadoFicha, FichaRecurso
from catalogo.services import ejemplares_prestables

from .models import ColaReserva, EstadoCola, EstadoPrestamo, Feriado, PoliticaPrestamo, Prestamo, MAX_USUARIOS_COLA
from .services import limite_para_recoger


class FeriadoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Feriado
        fields = ['id', 'fecha', 'descripcion']
        read_only_fields = ['id']


class PoliticaPrestamoSerializer(serializers.ModelSerializer):
    class Meta:
        model = PoliticaPrestamo
        fields = ['id', 'tipo_usuario', 'dias_maximo_prestamo', 'max_prestamos_simultaneos',
                  'dias_suspension_por_dia_retraso', 'dias_suspension_por_perdida']
        read_only_fields = ['id', 'tipo_usuario']


def validar_ficha_prestable(ficha):
    if ficha.estado_ficha != EstadoFicha.ACTIVA:
        raise serializers.ValidationError('Este recurso fue dado de baja y no se puede prestar.')
    if not ejemplares_prestables(ficha).exists():
        raise serializers.ValidationError('No hay ejemplares disponibles de este recurso.')
    return ficha


class PrestamoCreateSerializer(serializers.Serializer):
    ficha_recurso = serializers.PrimaryKeyRelatedField(queryset=FichaRecurso.objects.all())

    def validate_ficha_recurso(self, ficha):
        return validar_ficha_prestable(ficha)


class PrestamoAdminCreateSerializer(serializers.Serializer):
    usuario = serializers.PrimaryKeyRelatedField(queryset=get_user_model().objects.all())
    ficha_recurso = serializers.PrimaryKeyRelatedField(queryset=FichaRecurso.objects.all(), required=False)
    codigo_inventario = serializers.CharField(required=False, max_length=50)

    def validate_usuario(self, usuario):
        if not usuario.is_active:
            raise serializers.ValidationError('El usuario no esta activo.')
        return usuario

    def validate_codigo_inventario(self, codigo):
        codigo = codigo.strip().upper()
        ejemplar = EjemplarFisico.objects.select_related('ficha_recurso').filter(codigo_inventario=codigo).first()
        if ejemplar is None:
            raise serializers.ValidationError(f'No existe un ejemplar con el codigo {codigo}.')
        return ejemplar

    def validate(self, attrs):
        ficha = attrs.get('ficha_recurso')
        ejemplar = attrs.pop('codigo_inventario', None)
        if (ficha is None) == (ejemplar is None):
            raise serializers.ValidationError('Envia ficha_recurso o codigo_inventario (solo uno de los dos).')
        if ejemplar is not None:
            if ejemplar.ficha_recurso.estado_ficha != EstadoFicha.ACTIVA:
                raise serializers.ValidationError({'codigo_inventario': 'Este recurso fue dado de baja y no se puede prestar.'})
            attrs['ficha_recurso'] = ejemplar.ficha_recurso
            attrs['ejemplar'] = ejemplar
        else:
            validar_ficha_prestable(ficha)
        return attrs


class PrestamoSerializer(serializers.ModelSerializer):
    usuario_email = serializers.EmailField(source='usuario.email', read_only=True)
    codigo_inventario = serializers.CharField(source='ejemplar_fisico.codigo_inventario', read_only=True)
    ficha_recurso_nombre = serializers.CharField(source='ejemplar_fisico.ficha_recurso.nombre', read_only=True)
    tipo_usuario = serializers.CharField(source='usuario.tipo_usuario', read_only=True)
    registrado_por_email = serializers.EmailField(source='registrado_por.email', read_only=True, default=None)
    con_retraso = serializers.SerializerMethodField()
    recoger_antes_de = serializers.SerializerMethodField()

    class Meta:
        model = Prestamo
        fields = ['id', 'usuario', 'usuario_email', 'tipo_usuario', 'ejemplar_fisico', 'codigo_inventario',
                  'ficha_recurso_nombre', 'fecha_prestamo', 'fecha_entrega', 'fecha_limite', 'fecha_devolucion',
                  'estado', 'recoger_antes_de',
                  'con_retraso', 'renovaciones', 'condicion_entrega', 'condicion_devolucion', 'observaciones', 'registrado_por_email']
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.DATETIME)
    def get_recoger_antes_de(self, prestamo):
        if prestamo.estado != EstadoPrestamo.RESERVADO:
            return None
        return serializers.DateTimeField().to_representation(limite_para_recoger(prestamo.fecha_prestamo))

    def get_con_retraso(self, prestamo) -> bool:
        if prestamo.fecha_devolucion is not None:
            return prestamo.fecha_devolucion > prestamo.fecha_limite
        return prestamo.estado == EstadoPrestamo.VENCIDO


class PrestamoAdminSerializer(PrestamoSerializer):
    usuario_nombre = serializers.CharField(source='usuario.get_full_name', read_only=True)

    class Meta(PrestamoSerializer.Meta):
        fields = PrestamoSerializer.Meta.fields + ['usuario_nombre']
        read_only_fields = fields


class ColaCreateSerializer(serializers.Serializer):
    ficha_recurso = serializers.PrimaryKeyRelatedField(queryset=FichaRecurso.objects.all())


class ColaReservaSerializer(serializers.ModelSerializer):
    usuario_email = serializers.EmailField(source='usuario.email', read_only=True)
    ficha_recurso_nombre = serializers.CharField(source='ficha_recurso.nombre', read_only=True)
    posicion = serializers.SerializerMethodField()

    class Meta:
        model = ColaReserva
        fields = ['id', 'usuario', 'usuario_email', 'ficha_recurso', 'ficha_recurso_nombre',
                  'fecha_solicitud', 'estado', 'posicion']
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.INT)
    def get_posicion(self, entrada):
        if entrada.estado != EstadoCola.ESPERANDO:
            return None
        if hasattr(entrada, 'posicion_fifo'):
            return entrada.posicion_fifo
        return ColaReserva.objects.filter(
            ficha_recurso_id=entrada.ficha_recurso_id, estado=EstadoCola.ESPERANDO,
        ).filter(Q(fecha_solicitud__lt=entrada.fecha_solicitud) | Q(
            fecha_solicitud=entrada.fecha_solicitud, pk__lte=entrada.pk,
        )).count()


class ColaAdminEntradaSerializer(ColaReservaSerializer):
    usuario_nombre = serializers.CharField(source='usuario.get_full_name', read_only=True)
    suspendido_hasta = serializers.DateField(source='usuario.suspendido_hasta', read_only=True)
    usuario_activo = serializers.BooleanField(source='usuario.is_active', read_only=True)

    class Meta(ColaReservaSerializer.Meta):
        fields = ColaReservaSerializer.Meta.fields + ['usuario_nombre', 'suspendido_hasta', 'usuario_activo']
        read_only_fields = fields


class ColaRecursoAdminSerializer(serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source='categoria.nombre', read_only=True, default=None)
    total_ejemplares = serializers.IntegerField(read_only=True)
    disponibles = serializers.IntegerField(read_only=True)
    prestados = serializers.IntegerField(read_only=True)
    reservados = serializers.IntegerField(read_only=True)
    mantenimiento = serializers.IntegerField(read_only=True)
    esperando = serializers.IntegerField(read_only=True)
    atendidos = serializers.IntegerField(read_only=True)
    cancelados = serializers.IntegerField(read_only=True)
    limite_cola = serializers.SerializerMethodField()
    cola = serializers.SerializerMethodField()

    class Meta:
        model = FichaRecurso
        fields = ['id', 'nombre', 'categoria_nombre', 'estado_ficha', 'total_ejemplares', 'disponibles',
                  'prestados', 'reservados', 'mantenimiento', 'esperando', 'atendidos', 'cancelados', 'limite_cola', 'cola']
        read_only_fields = fields

    def get_limite_cola(self, ficha) -> int:
        return MAX_USUARIOS_COLA

    @extend_schema_field(ColaAdminEntradaSerializer(many=True))
    def get_cola(self, ficha):
        # El prefetch contiene TODAS las solicitudes pendientes en orden FIFO.
        for posicion, entrada in enumerate(ficha.cola_pendiente, 1):
            entrada.posicion_fifo = posicion
        return ColaAdminEntradaSerializer(ficha.cola_pendiente, many=True).data


class DevolucionSerializer(serializers.Serializer):
    condicion = serializers.ChoiceField(choices=CondicionEjemplar.choices)
    observaciones = serializers.CharField(required=False, allow_blank=True, max_length=500)


class PerdidaSerializer(serializers.Serializer):
    observaciones = serializers.CharField(required=False, allow_blank=True, max_length=500)
