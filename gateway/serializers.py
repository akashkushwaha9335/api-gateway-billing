from rest_framework import serializers


class PincodeResponseSerializer(serializers.Serializer):
    pincode = serializers.CharField()
    office_name = serializers.CharField()
    district = serializers.CharField()
    state = serializers.CharField()