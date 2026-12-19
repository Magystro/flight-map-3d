"""API locale: carica il CSV/KML di Flightradar24 e genera il quadro 3D."""
from __future__ import annotations

import base64
import re
import shutil
import uuid
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .dem import DemError, load_heights
from .export3mf import write_3mf, write_stl_zip
from .flight import FlightParseError, parse_flight
from .geometry import Params, build_model

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "output"
CACHE = BASE / ".cache" / "tiles"
OUT.mkdir(exist_ok=True)

app = FastAPI(title="flight-map-3d")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"], allow_headers=["*"],
)


def _b64(a: np.ndarray, dtype: str) -> str:
    return base64.b64encode(np.ascontiguousarray(a, dtype=dtype).tobytes()).decode()


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/generate")
def generate(
    file: UploadFile = File(...),
    label: str = Form("volo"),
    scale: float = Form(0.8),
    res_mm: float = Form(0.64),
    exag: float = Form(0.0),
    route_width_mm: float = Form(1.6),
    margin_pct: float = Form(12.0),
    smooth_mm: float = Form(0.48),
    follow_alt: bool = Form(True),
    relief_mm: float = Form(12.8),
    route_max_mm: float = Form(36.0),
    gap_mm: float = Form(0.0),
):
    if not 0.5 <= scale <= 1.0:
        raise HTTPException(400, "Scala fuori range (0.5–1.0).")
    if not 0.3 <= res_mm <= 1.5:
        raise HTTPException(400, "Risoluzione fuori range (0.3–1.5 mm).")
    data = file.file.read(10_000_001)
    if len(data) > 10_000_000:
        raise HTTPException(400, "File troppo grande (max 10 MB).")
    try:
        points = parse_flight(file.filename or "", data)
    except FlightParseError as e:
        raise HTTPException(400, str(e))

    params = Params.scaled(
        scale,
        res_mm=res_mm,
        exag=exag if exag > 0 else None,
        route_width_mm=min(max(route_width_mm, 0.8), 6.0),
        margin=min(max(margin_pct, 3.0), 40.0) / 100,
        route_smooth_mm=min(max(smooth_mm, 0.0), 4.0),
        follow_alt=follow_alt,
        relief_mm=min(max(relief_mm, 4.0), 40.0),
        route_max_mm=min(max(route_max_mm, 10.0), 80.0),
        gap_mm=min(max(gap_mm, 0.0), 1.0),
    )
    try:
        parts, info = build_model(points, params, lambda x0, y1, s, n: load_heights(x0, y1, s, n, CACHE))
    except DemError as e:
        raise HTTPException(502, f"Dati di elevazione non disponibili: {e}")

    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", label).strip("_")[:40] or "volo"
    job = uuid.uuid4().hex
    folder = OUT / job
    folder.mkdir()
    (folder / f"{safe}.3mf").write_bytes(write_3mf(parts, safe))
    (folder / f"{safe}_stl.zip").write_bytes(write_stl_zip(parts))
    for old in sorted(OUT.iterdir(), key=lambda p: p.stat().st_mtime)[:-15]:
        shutil.rmtree(old, ignore_errors=True)

    info["route_points"] = int(len(points))
    return {
        "job_id": job,
        "info": info,
        "parts": [
            {"name": p.name, "color": p.color,
             "positions": _b64(p.verts, "<f4"), "indices": _b64(p.faces, "<u4")}
            for p in parts
        ],
        "downloads": {"threemf": f"/api/download/{job}/3mf", "stl": f"/api/download/{job}/stl"},
    }


@app.get("/api/download/{job_id}/{kind}")
def download(job_id: str, kind: str):
    if not re.fullmatch(r"[0-9a-f]{32}", job_id) or kind not in ("3mf", "stl"):
        raise HTTPException(404)
    pattern = "*.3mf" if kind == "3mf" else "*_stl.zip"
    files = list((OUT / job_id).glob(pattern))
    if not files:
        raise HTTPException(404, "File non trovato (i più vecchi vengono eliminati).")
    return FileResponse(files[0], filename=files[0].name)


# Versione "lite": se esiste backend/static (interfaccia già compilata) la serviamo da qui, senza Node/npm.
STATIC = BASE / "static"
if (STATIC / "index.html").exists():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="ui")
