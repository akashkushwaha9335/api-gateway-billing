from rest_framework import serializers


class InvoiceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    plan = serializers.CharField()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    total_requests = serializers.IntegerField()
    amount = serializers.CharField()
    status = serializers.CharField()


class PaymentOrderSerializer(serializers.Serializer):
    invoice_id = serializers.IntegerField()
    order_id = serializers.CharField()
    payment_session_id = serializers.CharField()
    amount = serializers.CharField()
    currency = serializers.CharField()


class PaymentResultSerializer(serializers.Serializer):
    detail = serializers.CharField()
    invoice_id = serializers.IntegerField()
    status = serializers.CharField()


class PaymentPendingSerializer(serializers.Serializer):
    detail = serializers.CharField()
    order_status = serializers.CharField()
    invoice_status = serializers.CharField()