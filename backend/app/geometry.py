"""Costruzione del quadro: cornice nera, terra verde, rotta gialla.

La terra è un solido a colonne sulla griglia del DEM; la rotta è invece un nastro vettoriale
indipendente dalla griglia, quindi risulta liscia e non a gradini.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw

R = 6378137.0

COLORS = {"cornice_nera": "#1A1A1A", "terra_verde": "#2E7D4F", "rotta_gialla": "#FFD21F"}


@dataclass
class Params:
    size_mm: float = 250.0        # lato totale, cornice inclusa
    frame_mm: float = 10.0        # larghezza cornice (interna alle misure totali)
    base_mm: float = 2.0          # spessore del fondo nero
    land_min_mm: float = 0.8      # spessore minimo della terra sopra il fondo
    relief_mm: float = 16.0       # altezza obiettivo del punto più alto del rilievo (sopra il mare)
    exag: float | None = None     # None = automatica (stessa scala per rilievo e quota di volo)
    exag_min: float = 0.3
    exag_max: float = 100.0
    frame_height_mm: float = 15.0 # altezza FISSA della cornice: rilievo e rotta possono sporgere
    follow_alt: bool = True       # la rotta segue la quota di volo (cortina piena dal fondo)
    route_max_mm: float = 45.0    # tetto di altezza della rotta sopra il livello del mare
    alt_smooth_frac: float = 0.02 # finestra di media mobile sulla quota (frazione dei punti)
    route_width_mm: float = 2.0
    route_lift_mm: float = 0.8    # quanto la rotta sporge sopra il rilievo (distanza minima)
    gap_mm: float = 0.0           # gioco per stampare la rotta a parte: scanalatura allargata di gap per lato
    route_smooth_mm: float = 0.6  # tolleranza di semplificazione: più alta = rotta più dritta
    res_mm: float = 0.8           # passo della griglia del terreno
    margin: float = 0.12          # margine attorno alla rotta (frazione)
    min_side_km: float = 10.0     # lato minimo dell'area rappresentata
    sea_threshold_m: float = 0.5

    @classmethod
    def scaled(cls, s: float, **over) -> "Params":
        """Formato in scala s rispetto al riferimento 250 mm (s=0.8 -> quadro da 200 mm).
        Scalano le misure fisiche del quadro; lo spessore minimo della terra resta 0,8 mm (minimo stampabile).
        Le altre voci si possono sovrascrivere con **over (valori in mm reali)."""
        base = dict(
            size_mm=250.0 * s, frame_mm=10.0 * s, base_mm=2.0 * s, frame_height_mm=15.0 * s,
            relief_mm=16.0 * s, route_max_mm=45.0 * s, route_width_mm=2.0 * s,
            route_lift_mm=0.8 * s, route_smooth_mm=0.6 * s, res_mm=0.8 * s,
        )
        base.update(over)
        return cls(**base)


@dataclass
class Part:
    name: str
    color: str
    verts: np.ndarray  # (N,3) float
    faces: np.ndarray  # (M,3) int


def mercator(lat, lon):
    lat = np.clip(lat, -85.05112878, 85.05112878)
    return R * np.radians(lon), R * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))


# ----------------------------------------------------------------------------- terra

def fix_diagonals(mask: np.ndarray, forbid: np.ndarray | None = None, iters: int = 8) -> np.ndarray:
    """Elimina i contatti 'a scacchiera' (due celle che si toccano solo in un angolo):
    producono spigoli non-manifold nella mesh."""
    m = mask.copy()
    free = np.ones_like(m) if forbid is None else ~forbid
    for _ in range(iters):
        a, b, c, d = m[:-1, :-1], m[:-1, 1:], m[1:, :-1], m[1:, 1:]
        p1 = a & d & ~b & ~c
        p2 = b & c & ~a & ~d
        if not (p1.any() or p2.any()):
            break
        fa, fb, fc, fd = free[:-1, :-1], free[:-1, 1:], free[1:, :-1], free[1:, 1:]
        m[:-1, 1:] |= p1 & fb
        m[1:, :-1] |= p1 & ~fb & fc
        m[:-1, :-1] |= p2 & fa
        m[1:, 1:] |= p2 & ~fa & fd
    return m


def rasterize_route(px, py, n: int, width_cells: float, ss: int = 4, any_cover: bool = False) -> np.ndarray:
    """Disegna la rotta su una griglia n x n (supercampionata) -> maschera booleana.
    any_cover=True: la cella è marcata se la rotta ne tocca anche solo una parte (non > 50%)."""
    img = Image.new("L", (n * ss, n * ss), 0)
    d = ImageDraw.Draw(img)
    pts = [(float(x) * ss, float(y) * ss) for x, y in zip(px, py)]
    w = max(1, int(round(width_cells * ss)))
    d.line(pts, fill=255, width=w, joint="curve")
    r = w / 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    a = np.asarray(img, dtype=np.float32).reshape(n, ss, n, ss).mean(axis=(1, 3))
    return a > 0 if any_cover else a > 127.5


def column_mesh(mask, zv, zb, x_off, y_off, cell):
    """Solido a colonne: sopra segue zv (per vertice), sotto è piatto a zb, pareti dove la maschera finisce."""
    n = mask.shape[0]
    m = n + 1
    rr, cc = np.nonzero(mask)
    if rr.size == 0:
        return None
    nw = rr * m + cc
    ne, sw = nw + 1, nw + m
    se = sw + 1
    nb = m * m  # offset dei vertici di fondo
    tris = [
        np.stack([nw, sw, se], 1), np.stack([nw, se, ne], 1),                                # sopra
        np.stack([nw + nb, se + nb, sw + nb], 1), np.stack([nw + nb, ne + nb, se + nb], 1),  # sotto
    ]
    pad = np.pad(mask, 1)
    open_ = {
        "w": ~pad[1:n + 1, 0:n], "s": ~pad[2:n + 2, 1:n + 1],
        "e": ~pad[1:n + 1, 2:n + 2], "n": ~pad[0:n, 1:n + 1],
    }
    edges = {"w": (nw, sw), "s": (sw, se), "e": (se, ne), "n": (ne, nw)}  # in senso antiorario
    for k, (p, q) in edges.items():
        sel = open_[k][rr, cc]
        if not sel.any():
            continue
        p, q = p[sel], q[sel]
        tris.append(np.stack([p + nb, q + nb, q], 1))
        tris.append(np.stack([p + nb, q, p], 1))
    faces = np.concatenate(tris)

    gr, gc = np.mgrid[0:m, 0:m]
    x = (x_off + gc * cell).ravel()
    y = (y_off + (n - gr) * cell).ravel()
    verts = np.concatenate([
        np.stack([x, y, zv.ravel()], 1),
        np.stack([x, y, np.full(x.shape, zb)], 1),
    ])
    used = np.unique(faces)
    remap = np.full(len(verts), -1, np.int64)
    remap[used] = np.arange(len(used))
    return verts[used].astype(np.float32), remap[faces].astype(np.int32)


def tray(size, frame, base, top):
    """Cornice + fondo come un unico solido: scatola con una vasca interna."""
    S, F = size, frame
    o = [(0, 0), (S, 0), (S, S), (0, S)]
    i = [(F, F), (S - F, F), (S - F, S - F), (F, S - F)]
    v = ([(x, y, 0) for x, y in o] + [(x, y, top) for x, y in o]
         + [(x, y, top) for x, y in i] + [(x, y, base) for x, y in i])
    f = [(0, 2, 1), (0, 3, 2), (12, 13, 14), (12, 14, 15)]
    for a in range(4):
        b = (a + 1) % 4
        f += [(a, b, 4 + b), (a, 4 + b, 4 + a)]                  # pareti esterne
        f += [(4 + a, 4 + b, 8 + b), (4 + a, 8 + b, 8 + a)]      # bordo superiore
        f += [(12 + a, 8 + b, 12 + b), (12 + a, 8 + a, 8 + b)]   # pareti interne
    return np.array(v, np.float32), np.array(f, np.int32)


# ----------------------------------------------------------------------------- rotta vettoriale

def simplify(pts: np.ndarray, tol: float) -> np.ndarray:
    """Douglas-Peucker: toglie le oscillazioni più piccole di tol (mm)."""
    n = len(pts)
    if n < 3 or tol <= 0:
        return pts
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        p, q = pts[a], pts[b]
        d = q - p
        L = float(np.hypot(*d))
        seg = pts[a + 1:b]
        if L < 1e-9:
            dist = np.hypot(seg[:, 0] - p[0], seg[:, 1] - p[1])
        else:
            dist = np.abs(d[0] * (seg[:, 1] - p[1]) - d[1] * (seg[:, 0] - p[0])) / L
        i = int(np.argmax(dist))
        if dist[i] > tol:
            mid = a + 1 + i
            keep[mid] = True
            stack += [(a, mid), (mid, b)]
    return pts[keep]


def densify(pts: np.ndarray, max_seg: float) -> np.ndarray:
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        k = max(1, int(math.ceil(float(np.hypot(*(b - a))) / max_seg)))
        out.extend(a + (b - a) * j / k for j in range(1, k + 1))
    return np.array(out)


def chaikin(pts: np.ndarray) -> np.ndarray:
    """Un passo di taglio degli angoli (estremi fissi)."""
    if len(pts) < 3:
        return pts
    a, b = pts[:-1], pts[1:]
    q, r = 0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b
    mid = np.empty((2 * len(a), 2))
    mid[0::2], mid[1::2] = q, r
    return np.vstack([pts[:1], mid, pts[-1:]])


def resample(pts: np.ndarray, step: float) -> np.ndarray:
    s = np.r_[0.0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    if s[-1] < 1e-9:
        return pts[:1]
    t = np.linspace(0, s[-1], max(2, int(math.ceil(s[-1] / step)) + 1))
    return np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], 1)


def sample_grid(zv, X, Y, frame, cell, n):
    """Quota bilineare del terreno nei punti (X, Y) in mm."""
    c = np.clip((X - frame) / cell, 0, n - 1e-6)
    r = np.clip(n - (Y - frame) / cell, 0, n - 1e-6)
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    top = zv[r0, c0] * (1 - fc) + zv[r0, c0 + 1] * fc
    bot = zv[r0 + 1, c0] * (1 - fc) + zv[r0 + 1, c0 + 1] * fc
    return top * (1 - fr) + bot * fr


def ribbon_mesh(path: np.ndarray, hw: float, z_top: np.ndarray, base: float):
    """Nastro di larghezza 2*hw lungo il percorso: sopra a quota z_top, sotto piatto a 'base'."""
    m = len(path)
    t = np.gradient(path, axis=0)
    t /= np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-12)[:, None]
    nrm = np.stack([-t[:, 1], t[:, 0]], 1)
    L, Rr = path + nrm * hw, path - nrm * hw
    zb = np.full(m, base)
    verts = np.concatenate([
        np.column_stack([L, z_top]), np.column_stack([Rr, z_top]),   # TL, TR
        np.column_stack([L, zb]), np.column_stack([Rr, zb]),         # BL, BR
    ])
    TL, TR, BL, BR = (np.arange(m) + k * m for k in range(4))
    i, j = np.arange(m - 1), np.arange(1, m)
    f = [
        (TL[i], TR[i], TR[j]), (TL[i], TR[j], TL[j]),   # sopra
        (BL[i], BR[j], BR[i]), (BL[i], BL[j], BR[j]),   # sotto
        (BL[i], TL[j], BL[j]), (BL[i], TL[i], TL[j]),   # fianco sinistro
        (BR[i], BR[j], TR[j]), (BR[i], TR[j], TR[i]),   # fianco destro
    ]
    faces = [np.stack(x, 1) for x in f]
    e = m - 1
    faces.append(np.array([[TL[0], BL[0], BR[0]], [TL[0], BR[0], TR[0]]]))   # testa
    faces.append(np.array([[TL[e], BR[e], BL[e]], [TL[e], TR[e], BR[e]]]))   # coda
    return verts.astype(np.float32), np.concatenate(faces).astype(np.int32)


# ----------------------------------------------------------------------------- modello

def smooth_altitude(alt: np.ndarray, frac: float) -> np.ndarray:
    """Riempie i buchi per interpolazione e leviga con media mobile (estremi preservati)."""
    a = alt.astype(float).copy()
    bad = ~np.isfinite(a)
    if bad.all():
        return a
    idx = np.arange(len(a))
    a[bad] = np.interp(idx[bad], idx[~bad], a[~bad])
    w = int(round(len(a) * frac))
    w += (w + 1) % 2  # dispari
    if w >= 3:
        pad = np.pad(a, w // 2, mode="edge")
        sm = np.convolve(pad, np.ones(w) / w, mode="valid")
        sm[0], sm[-1] = a[0], a[-1]
        a = sm
    return np.maximum(a, 0.0)


def build_model(points: np.ndarray, p: Params, heights_fn: Callable):
    """points: (N,2) lat/lon oppure (N,3) lat/lon/quota_m. heights_fn(x0, y1, side, n) -> (heights, zoom)."""
    alt_m = points[:, 2] if points.shape[1] > 2 else np.full(len(points), np.nan)
    has_alt = p.follow_alt and bool(np.isfinite(alt_m).any())
    lat = points[:, 0]
    lon = np.degrees(np.unwrap(np.radians(points[:, 1])))
    mx, my = mercator(lat, lon)
    cx, cy = (mx.min() + mx.max()) / 2, (my.min() + my.max()) / 2
    lat_c = math.degrees(2 * math.atan(math.exp(cy / R)) - math.pi / 2)
    coslat = math.cos(math.radians(lat_c))
    span = max(np.ptp(mx), np.ptp(my))
    side = max(span * (1 + 2 * p.margin), p.min_side_km * 1000 / coslat)

    map_mm = p.size_mm - 2 * p.frame_mm
    n = int(round(map_mm / p.res_mm))
    cell = map_mm / n
    x0, y1 = cx - side / 2, cy + side / 2

    h, zoom = heights_fn(x0, y1, side, n)
    h = np.asarray(h, np.float32)
    assert h.shape == (n + 1, n + 1)

    # scala verticale
    ground_scale = (map_mm / side) / coslat  # mm per metro di quota (scala reale)
    hmax = float(max(h.max(), 0.0))
    alt_s = smooth_altitude(alt_m, p.alt_smooth_frac) if has_alt else None
    altmax = float(alt_s.max()) if has_alt else 0.0

    # UNA sola scala verticale per rilievo e quota di volo: l'esagerazione è la più grande che
    # rispetta sia l'altezza obiettivo del rilievo sia il tetto di altezza della rotta
    limits = []
    if hmax > 0:
        limits.append(p.relief_mm / (hmax * ground_scale))
    if altmax > 0:
        limits.append(p.route_max_mm / (altmax * ground_scale))
    if p.exag:
        exag = p.exag
    elif limits:
        exag = float(np.clip(min(limits), p.exag_min, p.exag_max))
    else:
        exag = 1.0
    k = ground_scale * exag
    z_ref = p.base_mm + p.land_min_mm  # quota (mm) del livello del mare per rilievo e rotta

    zv = z_ref + k * np.maximum(h, 0)  # quota superiore del terreno per vertice
    h_cell = 0.25 * (h[:-1, :-1] + h[1:, :-1] + h[:-1, 1:] + h[1:, 1:])

    # rotta: percorso in mm -> semplificato -> angoli smussati -> ricampionato
    path = np.stack([
        p.frame_mm + (mx - x0) / side * map_mm,
        p.frame_mm + (my - (y1 - side)) / side * map_mm,
    ], 1)
    if has_alt:  # profilo di quota in funzione della lunghezza d'arco normalizzata
        s0 = np.r_[0.0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
        s0 = s0 / max(s0[-1], 1e-9)
    path = simplify(path, p.route_smooth_mm)
    path = densify(path, 3.0)
    for _ in range(2):
        path = chaikin(path)
    path = resample(path, p.res_mm)
    hw = p.route_width_mm / 2

    # la terra viene scavata sotto la rotta (solo celle quasi interamente coperte): i corpi non si sovrappongono
    gx = (path[:, 0] - p.frame_mm) / cell
    gy = n - (path[:, 1] - p.frame_mm) / cell
    if p.gap_mm > 0:
        # zona di rispetto = nastro + gioco (+0,25 mm per lato per la quantizzazione): ogni cella che la tocca viene tolta
        wcells = (2 * hw + 2 * p.gap_mm + 0.5) / cell
        cut = fix_diagonals(rasterize_route(gx, gy, n, wcells, ss=8, any_cover=True))
    else:
        cut = fix_diagonals(rasterize_route(gx, gy, n, max(1.0, (2 * hw - 0.7 * cell) / cell)))
    land = (h_cell > p.sea_threshold_m) & ~cut
    land = fix_diagonals(land, forbid=cut)

    frame_h = p.frame_height_mm  # fissa: tutto il resto sporge
    parts = []
    route_top = clearance = None
    v, f = tray(p.size_mm, p.frame_mm, p.base_mm, frame_h)
    parts.append(Part("cornice_nera", COLORS["cornice_nera"], v, f))
    mesh = column_mesh(land, zv, p.base_mm, p.frame_mm, p.frame_mm, cell)
    if mesh is not None:
        parts.append(Part("terra_verde", COLORS["terra_verde"], *mesh))
    if len(path) >= 2:
        t = np.gradient(path, axis=0)
        t /= np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-12)[:, None]
        nrm = np.stack([-t[:, 1], t[:, 0]], 1)
        zs = np.maximum.reduce([
            sample_grid(zv, *(path + s * nrm * hw).T, p.frame_mm, cell, n) for s in (-1, 0, 1)
        ])
        if has_alt:
            sf = np.r_[0.0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
            sf = sf / max(sf[-1], 1e-9)
            z_alt = z_ref + np.minimum(k * np.interp(sf, s0, alt_s), p.route_max_mm)
            z_top = np.maximum(z_alt, zs) + p.route_lift_mm   # mai sotto il terreno
        else:
            z_top = zs + p.route_lift_mm                      # segue il rilievo
        route_top, clearance = z_top, z_top - zs
        parts.append(Part("rotta_gialla", COLORS["rotta_gialla"],
                          *ribbon_mesh(path, hw, z_top, p.base_mm)))

    terrain_top = z_ref + k * hmax
    info = {
        "size_mm": p.size_mm, "cells": n, "zoom": int(zoom),
        "side_km": round(float(side * coslat / 1000), 1), "hmax_m": int(round(hmax)),
        "exag": round(float(exag), 1), "frame_height_mm": round(float(frame_h), 1),
        "follow_alt": bool(has_alt), "alt_max_m": int(round(altmax)) if has_alt else None,
        "relief_top_mm": round(float(terrain_top), 1),
        "route_top_mm": round(float(route_top.max()), 1) if route_top is not None else None,
        "min_clearance_mm": round(float(clearance.min()), 2) if clearance is not None else None,
        "total_height_mm": round(float(max(frame_h, terrain_top, route_top.max() if route_top is not None else 0)), 1),
        "triangles": int(sum(len(x.faces) for x in parts)),
    }
    return parts, info
