from rest_framework import serializers


class ErrorSerializer(serializers.Serializer):
    error = serializers.CharField()


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()