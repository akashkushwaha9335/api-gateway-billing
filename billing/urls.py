from django.urls import path

from .views import InvoiceListView, PayInvoiceView, VerifyPaymentView

urlpatterns = [
    path("invoices/", InvoiceListView.as_view(), name="invoice-list"),
    path("invoices/<int:invoice_id>/pay/", PayInvoiceView.as_view(), name="invoice-pay"),
    path("invoices/<int:invoice_id>/verify/", VerifyPaymentView.as_view(), name="invoice-verify"),
]