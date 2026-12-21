from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.authentication import APIKeyAuthentication

SAMPLE_PINCODES = {
    "110001": {"city": "New Delhi", "state": "Delhi"},
    "201001": {"city": "Ghaziabad", "state": "Uttar Pradesh"},
    "400001": {"city": "Mumbai", "state": "Maharashtra"},
}


class PincodeView(APIView):
    authentication_classes = [APIKeyAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        data = SAMPLE_PINCODES.get(code)
        if data is None:
            return Response(
                {"error": "Pincode not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"pincode": code, **data})