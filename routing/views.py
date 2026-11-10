from django.shortcuts import render
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteRequestSerializer
from .services import locations, optimizer, ors, trip


class RouteView(APIView):
    """GET or POST /api/route/  ->  route, cheapest fuel stops and total fuel cost."""

    def get(self, request):
        return self._handle({k: v for k, v in request.query_params.items()})

    def post(self, request):
        return self._handle({k: v for k, v in request.data.items()})

    def _handle(self, data):
        ser = RouteRequestSerializer(data=data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        try:
            result = trip.plan_trip(v["start"], v["finish"], v["charge_initial_tank"])
        except locations.LocationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except optimizer.NoFeasibleRoute as exc:
            return Response({"error": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        except ors.ORSError as exc:
            return Response({"error": f"Routing service problem: {exc}"},
                            status=status.HTTP_502_BAD_GATEWAY)
        return Response(result)


def map_page(request):
    """Simple Leaflet page that calls the API and draws the route and stops."""
    return render(request, "routing/map.html", {
        "start": request.GET.get("start", "Dallas, TX"),
        "finish": request.GET.get("finish", "Los Angeles, CA"),
    })
