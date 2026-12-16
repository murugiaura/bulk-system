from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import ALLOWED_RANGES, DEFAULT_RANGE, build_dashboard


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        raw = request.query_params.get("days", DEFAULT_RANGE)
        try:
            days = int(raw)
        except (TypeError, ValueError):
            days = None

        if days not in ALLOWED_RANGES:
            choices = ", ".join(str(r) for r in ALLOWED_RANGES)
            raise ValidationError({"days": f"Choose one of: {choices}."})

        return Response(build_dashboard(days))