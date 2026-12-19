"""Public error envelopes for legacy APIs which raise instead of returning RouteResult."""

from fastapi import HTTPException

from app.adapters.routing.provider import RoutingProviderError


def routing_http_error(error: RoutingProviderError, *, geocoding: bool = False) -> HTTPException:
    code = error.code
    status, message = {
        "ROUTING_NOT_CONFIGURED": (503, "Routing provider is not configured."),
        "ROUTING_ACCESS_DENIED": (502, "Routing provider denied access."),
        "ROUTING_TIMEOUT": (504, "Routing provider timed out."),
        "ROUTING_QUOTA_EXCEEDED": (503, "Routing provider request limit reached. Try again later."),
        "OUTSIDE_PILOT": (422, "The requested walk is outside the pilot area."),
        "ROUTING_INVALID_REQUEST": (502, "Routing provider rejected the request."),
        "ROUTING_INVALID_RESPONSE": (502, "Routing provider returned invalid data."),
    }.get(code, (502, "Routing provider is unavailable."))
    if geocoding:
        code = code.replace("ROUTING_", "GEOCODING_", 1)
        message = message.replace("Routing provider", "Geocoding provider")
    headers = {"Retry-After": str(error.retry_after_sec)} if error.retry_after_sec else None
    return HTTPException(status, detail={"code": code, "message": message}, headers=headers)
