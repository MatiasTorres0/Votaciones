from rest_framework import serializers

from .models import Opcion, Pregunta


class OpcionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Opcion
        fields = ('id', 'pregunta', 'opcion', 'medias', 'color')


class PreguntaSerializer(serializers.ModelSerializer):
    opcion_set = OpcionSerializer(source='opciones', many=True, read_only=True)

    class Meta:
        model = Pregunta
        fields = ('id', 'encuesta', 'pregunta', 'opcion_set')
