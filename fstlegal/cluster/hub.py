"""The hub's HTTP API: trusted laptops pull model-call jobs from the queue (D-005).

Every request carries ``Authorization: Bearer <device token>``. A request from an
unknown or revoked device, or from outside the device's address range, gets 401.
Workers connect out to the hub; only the hub needs an open port.

    POST /nodes/heartbeat      the device is alive (also sent with every other call)
    POST /jobs/claim           wait up to ``claim_wait`` seconds for a job
    POST /jobs/{id}/heartbeat  keep the lease on a running job
    POST /jobs/{id}/complete   send the result
    POST /jobs/{id}/fail       report an error so the job can go to another device
    GET  /nodes                devices and whether they are online (admin token)

A device that stops calling is dropped after ``online_after`` seconds and its jobs
go straight back to the queue; the lease expiring is the second safety net.

Run: ``python -m fstlegal.cluster.hub add-device NAME [--cidr 192.168.1.0/24]``,
then ``python -m fstlegal.rlm.engine --serve-hub 8000 "question"`` (the hub shares
the engine's queue, so remote devices take its sub-calls).
"""

from __future__ import annotations

import argparse
import hmac
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel

from .queue import JobQueue
from .registry import Device, Registry
from .replica import snapshot

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data" / "cluster"


class Heartbeat(BaseModel):
    info: dict = {}  # model, GPU, free memory: shown in /nodes


class Result(BaseModel):
    result: dict


class Failure(BaseModel):
    error: str


def lease_owner(device_name: str) -> str:
    """Lease owner recorded in the queue for a remote device. The prefix keeps it apart
    from the hub's own workers ("local-1", ...), whatever a device is called."""
    return f"remote:{device_name}"


def reap(queue: JobQueue, registry: Registry) -> dict[str, int]:
    """Give back the jobs of every device that left, was revoked or went quiet."""
    return {name: n for name in registry.silent_devices()
            if (n := queue.release_worker(lease_owner(name)))}


def create_app(queue: JobQueue, registry: Registry, admin_token: str | None = None,
               claim_wait: float = 20.0, reap_every: float = 5.0,
               model: str | None = None, replicate: dict[str, Path] | None = None) -> FastAPI:
    stop = threading.Event()

    def reaper() -> None:
        while not stop.wait(reap_every):
            reap(queue, registry)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        threading.Thread(target=reaper, daemon=True, name="reaper").start()
        yield
        stop.set()

    app = FastAPI(title="fstlegal hub", docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan)

    def device(request: Request, authorization: str = Header(default="")) -> Device:
        scheme, _, token = authorization.partition(" ")
        address = request.client.host if request.client else None
        found = registry.authenticate(token, address) if scheme == "Bearer" and token else None
        if found is None:
            raise HTTPException(401, "unknown, revoked or not allowed from this address")
        registry.touch(found.name, address)
        return found

    @app.post("/nodes/heartbeat")
    def heartbeat(body: Heartbeat, dev: Device = Depends(device)) -> dict:
        registry.touch(dev.name, info=body.info)
        return {"ok": True}

    @app.post("/jobs/claim")
    def claim(body: Heartbeat | None = None, dev: Device = Depends(device)) -> dict:
        theirs = body.info.get("model") if body else None
        if model and theirs != model:  # FR-22: answers must come from the same model
            raise HTTPException(409, f"this hub runs {model}, the device runs {theirs}")
        deadline = time.time() + claim_wait
        while True:
            job = queue.claim(lease_owner(dev.name))
            if job:
                return {"job": {"id": job.id, "kind": job.kind, "payload": job.payload,
                                "attempts": job.attempts}}
            if time.time() >= deadline:
                return {"job": None}
            time.sleep(0.25)

    @app.post("/jobs/{job_id}/heartbeat")
    def job_heartbeat(job_id: str, dev: Device = Depends(device)) -> dict:
        return {"ok": queue.heartbeat(job_id, lease_owner(dev.name))}

    @app.post("/jobs/{job_id}/complete")
    def complete(job_id: str, body: Result, dev: Device = Depends(device)) -> dict:
        return {"ok": queue.complete(job_id, lease_owner(dev.name), body.result)}

    @app.post("/jobs/{job_id}/fail")
    def fail(job_id: str, body: Failure, dev: Device = Depends(device)) -> dict:
        return {"ok": queue.fail(job_id, lease_owner(dev.name), body.error)}

    def admin(x_admin_token: str = Header(default="")) -> None:
        if not admin_token or not hmac.compare_digest(x_admin_token, admin_token):
            raise HTTPException(403, "admin token required")

    @app.get("/nodes", dependencies=[Depends(admin)])
    def nodes() -> list[dict]:
        return registry.devices()

    @app.get("/replica/{name}", dependencies=[Depends(admin)])
    def replica(name: str) -> Response:
        """A consistent copy of one state file, for the standby (FR-42)."""
        if name not in (replicate or {}):
            raise HTTPException(404, "no such file")
        return Response(snapshot(replicate[name]), media_type="application/octet-stream")

    return app


def serve_in_thread(queue: JobQueue, registry: Registry, host: str, port: int,
                    admin_token: str | None = None, model: str | None = None,
                    replicate: dict[str, Path] | None = None):
    """Run the hub next to the code that owns ``queue``. Returns the uvicorn server."""
    import uvicorn
    app = create_app(queue, registry, admin_token, model=model, replicate=replicate)
    server = uvicorn.Server(uvicorn.Config(app,
                                           host=host, port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True, name="hub").start()
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--registry", type=Path, default=DEFAULT_DIR / "registry.db")
    sub = parser.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add-device", help="trust a laptop and print its token (shown once)")
    add.add_argument("name")
    add.add_argument("--cidr", help="only accept this device from this address range")
    rev = sub.add_parser("revoke", help="stop trusting a device")
    rev.add_argument("name")
    sub.add_parser("list", help="devices and whether they are online")
    args = parser.parse_args()

    args.registry.parent.mkdir(parents=True, exist_ok=True)
    registry = Registry(args.registry)
    if args.cmd == "add-device":
        token = registry.add_device(args.name, args.cidr)
        print(f"Device {args.name!r} is trusted. Its token (shown once, keep it secret):\n{token}")
    elif args.cmd == "revoke":
        print("revoked" if registry.revoke(args.name) else f"no device named {args.name!r}")
    else:
        for d in registry.devices():
            state = "revoked" if d["revoked"] else "online" if d["online"] else "offline"
            print(f"{d['name']:20s} {state:8s} {d['address'] or '-':16s} "
                  f"{d['allowed_cidr'] or 'any address'}")


if __name__ == "__main__":
    main()
