"""App Lab entry point. The WebUI brick owns HTTP; the app owns vehicle state."""
import atexit
import json
import os
from pathlib import Path
import secrets

from arduino.app_bricks.web_ui import WebUI
from arduino.app_utils import App, Bridge
from fastapi import Request
from fastapi.responses import JSONResponse, Response

from vehicle_console.console import Console

root = Path(__file__).resolve().parents[1]
console = Console(root / "data", os.environ.get("VEHICLE_HOST_SOCKET"))
web = WebUI(port=7000, assets_dir_path=str(root / "assets"), cors_origins="")
token = secrets.token_urlsafe(24)


@web.app.middleware("http")
async def protect_actions(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        expected_origin = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if (origin is not None and origin != expected_origin) or not secrets.compare_digest(
                request.headers.get("x-vehicle-token", ""), token):
            return JSONResponse({"error": "Open this console to use its controls"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def session():
    return {"token": token}


def state_response():
    # Avoid FastAPI walking the large nested state a second time. The WebUI
    # brick supports native responses; sensors/recording remain on App Lab.
    return Response(json.dumps(console.snapshot(), allow_nan=False), media_type='application/json')


async def do_action(name: str, request: Request):
    # Body is bounded; never accept arbitrary bridge methods or shell commands.
    body = await request.body()
    if len(body) > 1024:
        return JSONResponse({"error": "Action too large"}, status_code=413)
    import json
    try:
        payload = json.loads(body or b"{}")
        if not isinstance(payload, dict):
            raise ValueError("Invalid action")
        # Host operations use a bounded socket, off the WebUI event loop.
        import asyncio
        return await asyncio.to_thread(console.action, name, payload)
    except ValueError as error:
        return JSONResponse({"error": str(error)}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Vehicle service unavailable"}, status_code=503)


def download(identifier: str):
    try:
        content = console.export(identifier)
    except ValueError as error:
        return JSONResponse({"error": str(error)}, status_code=404)
    return Response(content, media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="motion-{identifier}.csv"'})


web.expose_api("GET", "/api/session", session)
web.expose_api("GET", "/api/state", state_response)
web.expose_api("POST", "/api/actions/{name}", do_action)
web.expose_api("GET", "/api/recordings/{identifier}.csv", download)


def download_vehicle(identifier: str):
    try:
        content = console.export_vehicle(identifier)
    except ValueError as error:
        return JSONResponse({'error': str(error)}, status_code=404)
    return Response(content, media_type='text/csv', headers={
        'Content-Disposition': f'attachment; filename="vehicle-{identifier}.csv"'})


web.expose_api('GET', '/api/vehicle-recordings/{identifier}.csv', download_vehicle)


def download_obd_evidence():
    import json
    return Response(json.dumps(console.obd_evidence(), ensure_ascii=False, indent=2), media_type='application/json',
                    headers={'Content-Disposition': 'attachment; filename="obd-capabilities.json"'})


web.expose_api('GET', '/api/obd-capabilities.json', download_obd_evidence)
console.start(Bridge, can_enabled=os.environ.get("VEHICLE_CAN_ENABLED") == "1")
atexit.register(console.close)
print("Vehicle Console ready on port 7000. Missing sensors display as unavailable.")
App.run()
