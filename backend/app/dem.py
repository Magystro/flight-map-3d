"""Elevazione: tile Terrarium (AWS Open Data, gratuiti, senza chiave) campionati su griglia."""
from __future__ import annotations

import io
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
from PIL import Image

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
R = 6378137.0
ORIGIN = math.pi * R
HEADERS = {"User-Agent": "flight-map-3d/1.0 (uso personale)"}


class DemError(RuntimeError):
    pass


def choose_zoom(side_m: float, n: int, lo: int = 2, hi: int = 13) -> int:
    """Zoom con almeno ~1 pixel DEM per cella della griglia."""
    z = math.ceil(math.log2(156543.03392 * n / side_m))
    return max(lo, min(hi, z))


def _get_tile(z: int, x: int, y: int, cache: Path) -> np.ndarray:
    f = cache / str(z) / str(x) / f"{y}.png"
    if f.exists():
        data = f.read_bytes()
    else:
        last = None
        for _ in range(3):
            try:
                r = requests.get(TILE_URL.format(z=z, x=x, y=y), headers=HEADERS, timeout=30)
                if r.status_code == 404:
                    return np.zeros((256, 256), np.float32)
                r.raise_for_status()
                data = r.content
                break
            except requests.RequestException as e:
                last = e
        else:
            raise DemError(f"Download del tile {z}/{x}/{y} non riuscito: {last}")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    a = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.float32)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768  # metri


def _bilinear(img: np.ndarray, fy: np.ndarray, fx: np.ndarray) -> np.ndarray:
    h, w = img.shape
    y0 = np.clip(np.floor(fy).astype(int), 0, h - 2)
    x0 = np.clip(np.floor(fx).astype(int), 0, w - 2)
    ty = np.clip(fy - y0, 0, 1)[:, None]
    tx = np.clip(fx - x0, 0, 1)[None, :]
    y0, x0 = y0[:, None], x0[None, :]
    top = img[y0, x0] * (1 - tx) + img[y0, x0 + 1] * tx
    bot = img[y0 + 1, x0] * (1 - tx) + img[y0 + 1, x0 + 1] * tx
    return top * (1 - ty) + bot * ty


def load_heights(x0: float, y1: float, side: float, n: int, cache_dir) -> tuple[np.ndarray, int]:
    """Quote (m) sui (n+1)x(n+1) vertici di un quadrato Web Mercator.

    x0 = bordo sinistro, y1 = bordo alto (metri Mercator), side = lato in metri Mercator.
    La riga 0 è il nord.
    """
    z = choose_zoom(side, n)
    world = 256 * 2**z
    xs = x0 + np.arange(n + 1) / n * side
    ys = y1 - np.arange(n + 1) / n * side
    px = (xs + ORIGIN) / (2 * ORIGIN) * world
    py = np.clip((ORIGIN - ys) / (2 * ORIGIN) * world, 0, world - 1e-6)
    tx0, tx1 = int(px.min() // 256), int(px.max() // 256)
    ty0, ty1 = int(py.min() // 256), int(py.max() // 256)
    ntiles = 2**z
    jobs = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    cache = Path(cache_dir)
    with ThreadPoolExecutor(8) as ex:
        tiles = list(ex.map(lambda t: _get_tile(z, t[0] % ntiles, t[1], cache), jobs))
    mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), np.float32)
    for (tx, ty), t in zip(jobs, tiles):
        mosaic[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = t
    h = _bilinear(mosaic, py - ty0 * 256 - 0.5, px - tx0 * 256 - 0.5)
    return h.astype(np.float32), z
