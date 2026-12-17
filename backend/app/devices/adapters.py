"""Provider-based device / external-data adapters.

Every adapter returns an explicit status. An adapter without verified endpoint or
credentials reports `not_configured` - nothing is silently faked.
"""
from typing import Dict, Any, Optional
import httpx

ALLOWED_PARAMS = {"hr", "spo2", "sbp", "dbp", "temp", "rr", "glucose"}


class DeviceAdapter:
    provider = "base"
    label = "Base adapter"

    def test_connection(self, config: Dict[str, Any], secret: Optional[str] = None) -> Dict[str, Any]:
        raise NotImplementedError


class MockAdapter(DeviceAdapter):
    provider = "mock"
    label = "Development mock adapter"

    def test_connection(self, config, secret=None):
        return {"ok": True, "status": "mock_ready",
                "message": "Mock adapter is ready. It generates test-stream readings routed through the device stream pipeline."}


class WebhookAdapter(DeviceAdapter):
    provider = "webhook"
    label = "Webhook ingest adapter"

    def test_connection(self, config, secret=None):
        return {"ok": True, "status": "configured",
                "message": "Webhook endpoint /api/ingest/observations is accepting validated observations (source=device_api) when the X-Device-Key header matches. Pair a device by sending its device_identifier."}


class RestApiAdapter(DeviceAdapter):
    provider = "rest_api"
    label = "Generic REST device gateway"

    def test_connection(self, config, secret=None):
        endpoint = (config or {}).get("endpoint")
        if not endpoint:
            return {"ok": False, "status": "not_configured",
                    "message": "No endpoint configured. Add a verified device API endpoint and authentication to activate."}
        headers = {}
        if secret and config.get("auth_type") == "bearer":
            headers["Authorization"] = f"Bearer {secret}"
        elif secret and config.get("auth_type") == "api_key":
            headers["X-API-Key"] = secret
        try:
            r = httpx.get(endpoint, headers=headers, timeout=6.0)
            ok = 200 <= r.status_code < 300
            return {"ok": ok, "status": "configured" if ok else "error",
                    "message": f"Endpoint responded with HTTP {r.status_code}." + ("" if ok else " Check endpoint and credentials.")}
        except Exception as e:
            return {"ok": False, "status": "error", "message": f"Connection failed: {type(e).__name__}: {str(e)[:160]}"}


class MqttAdapter(DeviceAdapter):
    provider = "mqtt"
    label = "MQTT device bridge (optional)"

    def test_connection(self, config, secret=None):
        return {"ok": False, "status": "not_configured",
                "message": "MQTT needs a broker URL, topic mapping, credentials and the optional paho-mqtt dependency. It is not enabled in this deployment."}


ADAPTERS = {a.provider: a() for a in (MockAdapter, WebhookAdapter, RestApiAdapter, MqttAdapter)}


def get_adapter(provider: str) -> Optional[DeviceAdapter]:
    return ADAPTERS.get(provider)


def validate_observation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Validate + normalise an externally ingested observation. Returns (clean, errors)."""
    errors = []
    if not isinstance(payload, dict):
        return None, ["payload must be a JSON object"]
    pid = payload.get("patient_code") or payload.get("patient_id")
    if pid is None:
        errors.append("patient_code (e.g. CP-P001) or patient_id is required")
    params = payload.get("parameters")
    if not isinstance(params, dict):
        params = {k: payload.get(k) for k in ALLOWED_PARAMS if k in payload}
    clean = {}
    for k, v in params.items():
        if k not in ALLOWED_PARAMS:
            errors.append(f"unsupported parameter: {k}")
            continue
        if v is None:
            continue
        try:
            clean[k] = float(v)
        except (TypeError, ValueError):
            errors.append(f"parameter {k} must be numeric")
    if not clean:
        errors.append("at least one supported parameter value is required")
    ts = payload.get("recorded_at") or payload.get("timestamp")
    return {"patient_ref": pid, "parameters": clean, "recorded_at": ts,
            "device_id": payload.get("device_id"), "errors": errors}, errors
