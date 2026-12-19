"""Autotest della geometria con un terreno sintetico (nessuna rete).

Uso:  python -m app.selftest
Verifica che ogni parte sia un solido chiuso e con volume positivo, e che il 3MF sia valido.
"""
from __future__ import annotations

import io
import math
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np

from .export3mf import write_3mf, write_stl_zip
from .geometry import R, Params, build_model


def fake_heights(x0, y1, side, n):
    xs = np.linspace(0, 1, n + 1)[None, :]
    ys = np.linspace(0, 1, n + 1)[:, None]
    g = lambda cx, cy, s: np.exp(-((xs - cx) ** 2 + (ys - cy) ** 2) / s)
    h = 1800 * g(0.45, 0.4, 0.02) + 900 * g(0.75, 0.7, 0.01) + 400 * (xs - 0.25)
    return h.astype(np.float32), 8


def check_closed(v, f):
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]).astype(np.int64)
    key = e[:, 0] * len(v) + e[:, 1]
    rev = e[:, 1] * len(v) + e[:, 0]
    duplicati = int((np.unique(key, return_counts=True)[1] > 1).sum())
    aperti = int((~np.isin(key, rev)).sum())
    return duplicati, aperti


def volume(v, f):
    a, b, c = v[f[:, 0]].astype(float), v[f[:, 1]].astype(float), v[f[:, 2]].astype(float)
    return float(np.einsum("ij,ij->", a, np.cross(b, c)) / 6)


def straight_line_test() -> bool:
    """Una rotta diagonale (retta in Mercator) deve restare una retta: nessuna scalinatura."""
    a, b = np.array([1.2e6, 5.0e6]), np.array([1.9e6, 5.6e6])
    pts = []
    for tt in np.linspace(0, 1, 40):
        x, y = a + (b - a) * tt
        pts.append([math.degrees(2 * math.atan(math.exp(y / R)) - math.pi / 2), math.degrees(x / R)])
    parts, _ = build_model(np.array(pts), Params(), fake_heights)
    v = next(p for p in parts if p.name == "rotta_gialla").verts[:, :2].astype(float)
    c = v - v.mean(0)
    nrm = np.linalg.svd(c, full_matrices=False)[2][1]  # asse minore = trasversale alla rotta
    larg = float(np.ptp(c @ nrm))
    print(f"rotta diagonale: larghezza misurata {larg:.2f} mm (attesa 2.00) -> {'OK' if larg < 2.3 else 'A GRADINI'}")
    return larg < 2.3


def altitude_test() -> bool:
    """Quota: profilo salita-crociera-discesa; stessa scala del rilievo; cortina sempre sopra il terreno."""
    lats = np.linspace(41.8, 47.4, 60)
    lons = np.linspace(12.25, 8.55, 60)
    prof = np.r_[np.linspace(0, 11000, 15), np.full(30, 11000.0), np.linspace(11000, 0, 15)]
    pts = np.column_stack([lats, lons, prof])
    parts, info = build_model(pts, Params(), fake_heights)
    print("info quota:", info)
    ok = True
    r = next(p for p in parts if p.name == "rotta_gialla").verts
    zmax = float(r[:, 2].max())
    ok &= abs(zmax - info["route_top_mm"]) < 0.05
    ok &= info["route_top_mm"] <= 2.8 + 45.0 + 0.8 + 0.05   # livello mare + tetto + lift
    ok &= info["min_clearance_mm"] >= 0.8 - 1e-3             # mai sotto il terreno
    ok &= info["frame_height_mm"] == 15.0
    ok &= info["total_height_mm"] > 15.0                      # rilievo/rotta sporgono dalla cornice
    # stessa scala: rapporto tra altezza rotta e quota = rapporto tra altezza rilievo e quota
    z_ref = 2.8
    k_route = (info["route_top_mm"] - 0.8 - z_ref) / info["alt_max_m"]
    k_rel = (info["relief_top_mm"] - z_ref) / max(info["hmax_m"], 1)
    same = abs(k_route - k_rel) / k_rel < 0.02 or info["route_top_mm"] >= 45.0 - 1e-6
    ok &= same
    print(f"scala: rotta {k_route * 1000:.3f} mm/km, rilievo {k_rel * 1000:.3f} mm/km -> {'OK' if same else 'DIVERSE'}")
    # senza quota: la rotta segue il rilievo
    _, info2 = build_model(pts[:, :2], Params(), fake_heights)
    ok &= info2["follow_alt"] is False
    print("quota:", "OK" if ok else "PROBLEMA")
    return ok


def gap_test() -> bool:
    """Con gap_mm la terra resta a distanza >= gap dal nastro; con gap 0 il comportamento non cambia."""
    lats = np.linspace(41.8, 47.4, 40)
    lons = np.linspace(12.25, 8.55, 40)
    pts = np.column_stack([lats, lons, np.full(40, 9000.0)])
    ok = True
    for gap in (0.2, 0.4):
        parts, _ = build_model(pts, Params(gap_mm=gap), fake_heights)
        rib = next(p for p in parts if p.name == "rotta_gialla").verts
        land = next(p for p in parts if p.name == "terra_verde").verts
        # asse del nastro = punti medi tra vertici sinistro/destro in alto; distanza dei vertici di terra dall'asse
        top = rib[rib[:, 2] > rib[:, 2].min() + 1e-3]
        centre = top[:, :2]
        lv = land[:, :2]
        # solo i vertici di terra vicini al nastro
        mn, mx = centre.min(0) - 5, centre.max(0) + 5
        lv = lv[(lv[:, 0] > mn[0]) & (lv[:, 0] < mx[0]) & (lv[:, 1] > mn[1]) & (lv[:, 1] < mx[1])]
        # distanza minima dai segmenti dell'asse (asse ricostruito da min/max trasversali non serve: uso i vertici del bordo)
        d = np.sqrt(((lv[:, None, :] - centre[None, ::3, :]) ** 2).sum(-1)).min(1)
        # i vertici del bordo del nastro distano hw dall'asse: la terra deve stare a >= gap dal BORDO
        dmin = float(d.min())
        good = dmin >= gap - 0.02
        ok &= good
        print(f"gap {gap}: distanza minima terra-bordo nastro {dmin:.2f} mm -> {'OK' if good else 'TROPPO VICINA'}")
    return ok


def scale_test() -> bool:
    """Formato in scala 0.8: 200 mm totali, cornice 8, cornice alta 12, rotta fino a 36 mm; tutti i solidi chiusi."""
    lats = np.linspace(41.8, 47.4, 50)
    lons = np.linspace(12.25, 8.55, 50)
    pts = np.column_stack([lats, lons, np.r_[np.linspace(0, 11000, 12), np.full(26, 11000.0), np.linspace(11000, 0, 12)]])
    p = Params.scaled(0.8)
    parts, info = build_model(pts, p, fake_heights)
    ok = abs(info["size_mm"] - 200) < 1e-6 and abs(info["frame_height_mm"] - 12) < 1e-6
    ok &= info["route_top_mm"] <= p.base_mm + p.land_min_mm + 36.0 + p.route_lift_mm + 0.05
    ok &= info["min_clearance_mm"] >= p.route_lift_mm - 1e-3
    allv = np.vstack([q.verts[:, :2] for q in parts])
    ok &= float(allv.max()) <= 200.0 + 1e-3 and float(allv.min()) >= -1e-3
    for q in parts:
        d, a = check_closed(q.verts, q.faces)
        ok &= (d == 0 and a == 0 and volume(q.verts, q.faces) > 0)
    print(f"scala 0.8: lato {info['size_mm']:.0f} mm, cornice alta {info['frame_height_mm']} mm, altezza totale {info['total_height_mm']} mm, rotta {info['route_top_mm']} mm -> {'OK' if ok else 'PROBLEMA'}")
    return bool(ok)


def parser_test() -> bool:
    from .flight import parse_flight
    csv_fr24 = 'Timestamp,UTC,Callsign,Position,Altitude,Speed,Direction\n' + "\n".join(
        f'{i},x,AZ1,"{41.8 + i * 0.1:.4f},{12.0 - i * 0.05:.4f}",{30000 if i else 0},400,330' for i in range(6))
    a = parse_flight("v.csv", csv_fr24.encode())
    ok = a.shape == (6, 3) and abs(a[3, 2] - 30000 * 0.3048) < 1e-6 and a[0, 2] == 0
    kml = '<kml><Placemark><LineString><coordinates>12,41,0 11,42,3000 10,43,6000</coordinates></LineString></Placemark></kml>'
    b = parse_flight("v.kml", kml.encode())
    ok &= b.shape == (3, 3) and b[2, 2] == 6000
    gpx = '<gpx><trk><trkseg><trkpt lat="41" lon="12"><ele>100</ele></trkpt><trkpt lat="42" lon="11"><ele>200</ele></trkpt></trkseg></trk></gpx>'
    c = parse_flight("v.gpx", gpx.encode())
    ok &= c.shape == (2, 3) and c[1, 2] == 200
    d = parse_flight("v.csv", b"latitude,longitude\n41,12\n42,11\n")
    ok &= np.isnan(d[:, 2]).all()
    e = parse_flight("v.csv", b"lat,lon,altitude_m\n41,12,0\n42,11,9000\n")
    ok &= abs(e[1, 2] - 9000) < 1e-6
    print("parser quota (FR24 ft, KML, GPX, CSV m, senza quota):", "OK" if ok else "PROBLEMA")
    return ok


def main() -> int:
    route = np.array([[41.80, 12.25], [43.0, 11.5], [44.5, 10.9], [45.6, 9.9], [47.4, 8.55]])
    parts, info = build_model(route, Params(), fake_heights)
    print("info:", info)
    ok = True
    for p in parts:
        dup, open_ = check_closed(p.verts, p.faces)
        vol = volume(p.verts, p.faces)
        good = dup == 0 and open_ == 0 and vol > 0
        ok &= good
        print(f"  {p.name:14s} tri={len(p.faces):7d} spigoli_doppi={dup} spigoli_aperti={open_} volume={vol / 1000:.1f} cm3  {'OK' if good else 'PROBLEMA'}")
    ok &= straight_line_test()
    ok &= parser_test()
    ok &= scale_test()
    ok &= gap_test()
    ok &= altitude_test()
    raw = write_3mf(parts, "test")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    n_obj = len(root.findall(".//m:object", ns))
    print(f"3MF: {len(raw) / 1e6:.1f} MB, oggetti={n_obj}")
    out = Path(tempfile.gettempdir()) / "selftest.3mf"
    out.write_bytes(raw)
    (Path(tempfile.gettempdir()) / "selftest_stl.zip").write_bytes(write_stl_zip(parts))
    print("scritto", out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
