from django.urls import path

from .views import PincodeView

urlpatterns = [
    path("pincode/<str:code>/", PincodeView.as_view(), name="pincode"),
]