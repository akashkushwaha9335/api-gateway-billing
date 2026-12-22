from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.authentication import APIKeyAuthentication
from billing.permissions import HasActiveSubscription
from .models import Pincode
from .throttling import PlanRateThrottle

class PincodeView(APIView):
    authentication_classes = [APIKeyAuthentication]
    permission_classes = [IsAuthenticated, HasActiveSubscription]
    throttle_classes = [PlanRateThrottle]
    
    def get(self, request, code):
        try:
            p = Pincode.objects.get(code=code)
        except Pincode.DoesNotExist:
            return Response(
                {"error": "Pincode not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "pincode": p.code,
                "office_name": p.office_name,
                "district": p.district,
                "state": p.state,
            }
        )