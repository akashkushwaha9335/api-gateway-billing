import logging
import secrets

import requests
from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.authentication import APIKeyAuthentication

from .models import Invoice

logger = logging.getLogger(__name__)

CASHFREE_API_VERSION = "2025-01-01"


def keys_missing():
    return not settings.CASHFREE_APP_ID or not settings.CASHFREE_SECRET_KEY


def cashfree_headers():
    return {
        "x-client-id": settings.CASHFREE_APP_ID,
        "x-client-secret": settings.CASHFREE_SECRET_KEY,
        "x-api-version": CASHFREE_API_VERSION,
    }


class BillingBaseView(APIView):
    authentication_classes = [APIKeyAuthentication]
    permission_classes = [IsAuthenticated]


class InvoiceListView(BillingBaseView):
    def get(self, request):
        invoices = Invoice.objects.filter(user=request.user)
        data = [
            {
                "id": inv.id,
                "plan": inv.plan_name,
                "period_start": str(inv.period_start),
                "period_end": str(inv.period_end),
                "total_requests": inv.total_requests,
                "amount": str(inv.amount),
                "status": inv.status,
            }
            for inv in invoices
        ]
        return Response(data)


class PayInvoiceView(BillingBaseView):
    def post(self, request, invoice_id):
        try:
            invoice = Invoice.objects.get(id=invoice_id, user=request.user)
        except Invoice.DoesNotExist:
            return Response(
                {"error": "Invoice not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if invoice.status == Invoice.Status.PAID:
            return Response(
                {"error": "Invoice is already paid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if invoice.amount < 1:
            return Response(
                {"error": "Amount must be at least Rs. 1 to pay online."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if keys_missing():
            return Response(
                {"error": "Payment gateway keys are not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not invoice.gateway_order_id:
            order_id = f"inv{invoice.id}-{secrets.token_hex(4)}"
            body = {
                "order_id": order_id,
                "order_amount": float(invoice.amount),
                "order_currency": "INR",
                "customer_details": {
                    "customer_id": f"user_{request.user.id}",
                    "customer_phone": "9999999999",
                },
            }

            try:
                response = requests.post(
                    f"{settings.CASHFREE_BASE_URL}/orders",
                    json=body,
                    headers=cashfree_headers(),
                    timeout=15,
                )
            except requests.RequestException:
                logger.exception("Cashfree create order request failed")
                return Response(
                    {"error": "Could not reach payment gateway."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

            if response.status_code != 200:
                logger.error(
                    "Cashfree create order failed: %s %s",
                    response.status_code,
                    response.text,
                )
                return Response(
                    {"error": "Could not create payment order."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

            data = response.json()
            invoice.gateway_order_id = order_id
            invoice.gateway_session_id = data["payment_session_id"]
            invoice.save(update_fields=["gateway_order_id", "gateway_session_id"])

        return Response(
            {
                "invoice_id": invoice.id,
                "order_id": invoice.gateway_order_id,
                "payment_session_id": invoice.gateway_session_id,
                "amount": str(invoice.amount),
                "currency": "INR",
            }
        )


class VerifyPaymentView(BillingBaseView):
    def post(self, request, invoice_id):
        try:
            invoice = Invoice.objects.get(id=invoice_id, user=request.user)
        except Invoice.DoesNotExist:
            return Response(
                {"error": "Invoice not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if invoice.status == Invoice.Status.PAID:
            return Response(
                {
                    "detail": "Invoice is already paid.",
                    "invoice_id": invoice.id,
                    "status": invoice.status,
                }
            )

        if not invoice.gateway_order_id:
            return Response(
                {"error": "No payment has been started for this invoice."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if keys_missing():
            return Response(
                {"error": "Payment gateway keys are not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            response = requests.get(
                f"{settings.CASHFREE_BASE_URL}/orders/{invoice.gateway_order_id}",
                headers=cashfree_headers(),
                timeout=15,
            )
        except requests.RequestException:
            logger.exception("Cashfree fetch order request failed")
            return Response(
                {"error": "Could not reach payment gateway."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if response.status_code != 200:
            logger.error(
                "Cashfree fetch order failed: %s %s",
                response.status_code,
                response.text,
            )
            return Response(
                {"error": "Could not check payment status."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        order_status = response.json().get("order_status")

        if order_status != "PAID":
            return Response(
                {
                    "detail": "Payment not completed yet.",
                    "order_status": order_status,
                    "invoice_status": invoice.status,
                },
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )

        invoice.status = Invoice.Status.PAID
        invoice.paid_at = timezone.now()
        invoice.save(update_fields=["status", "paid_at"])

        return Response(
            {
                "detail": "Payment verified. Invoice marked as paid.",
                "invoice_id": invoice.id,
                "status": invoice.status,
            }
        )