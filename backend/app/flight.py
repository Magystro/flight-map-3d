"""Lettura della traccia di un volo da CSV / KML / GPX (export Flightradar24), quota inclusa.

Restituisce un array (N, 3): latitudine, longitudine, quota in METRI (NaN se il file non la contiene).
Unità di partenza:
  - CSV Flightradar24 (colonna "Position"): colonna Altitude in PIEDI;
  - CSV generico: "altitude_m" / "alt (m)" -> metri, "altitude_ft" / "altitude" / "alt" -> piedi;
  - KML (terza coordinata) e GPX (<ele>): metri.
"""
from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET

import numpy as np

FT = 0.3048


class FlightParseError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _alt(value, factor: float) -> float:
    """Converte in metri; 'ground' = 0; valori non leggibili -> NaN."""
    if value is None:
        return float("nan")
    s = str(value).strip().strip('"').lower()
    if not s:
        return float("nan")
    if s.startswith("ground"):
        return 0.0
    try:
        return float(s) * factor
    except ValueError:
        return float("nan")


def _alt_column(cols: dict):
    """Trova la colonna della quota e l'unità (fattore verso i metri)."""
    for key, name in cols.items():
        if not re.fullmatch(r"(altitude|alt|height|quota|elevation)([ _\-]*\(?(m|ft|feet|meters?|metres?)\)?)?", key):
            continue
        unit = re.search(r"(m|ft|feet|meters?|metres?)\)?$", key)
        metric = bool(unit) and unit.group(1) in ("m", "meter", "meters", "metre", "metres") and key not in ("alt", "altitude")
        return name, (1.0 if metric else FT)
    return None, FT


def _parse_csv(text: str) -> list:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise FlightParseError("Il CSV è vuoto.")
    cols = {name.strip().lower(): name for name in reader.fieldnames if name}
    alt_k, factor = _alt_column(cols)
    pts = []
    if "position" in cols:  # formato Flightradar24: "lat,lon"
        for row in reader:
            parts = (row.get(cols["position"]) or "").strip().strip('"').split(",")
            if len(parts) >= 2:
                pts.append([parts[0], parts[1], _alt(row.get(alt_k), factor) if alt_k else float("nan")])
    else:
        lat_k = next((cols[k] for k in ("latitude", "lat") if k in cols), None)
        lon_k = next((cols[k] for k in ("longitude", "lon", "lng") if k in cols), None)
        if not lat_k or not lon_k:
            raise FlightParseError("Nel CSV non trovo né 'Position' né latitudine/longitudine.")
        for row in reader:
            pts.append([row.get(lat_k), row.get(lon_k), _alt(row.get(alt_k), factor) if alt_k else float("nan")])
    return pts


def _parse_kml(data: bytes) -> list:
    root = ET.fromstring(data)
    cands, track = [], []
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "coordinates" and el.text:
            pts = []
            for tok in el.text.split():
                p = tok.split(",")
                if len(p) >= 2:
                    pts.append([p[1], p[0], _alt(p[2], 1.0) if len(p) > 2 else float("nan")])  # KML: lon,lat,alt
            cands.append(pts)
        elif tag == "coord" and el.text:  # gx:Track: "lon lat alt"
            p = el.text.split()
            if len(p) >= 2:
                track.append([p[1], p[0], _alt(p[2], 1.0) if len(p) > 2 else float("nan")])
    if track:
        cands.append(track)
    if not cands:
        raise FlightParseError("Nel KML non ci sono coordinate.")
    return max(cands, key=len)  # la rotta è la sequenza più lunga


def _parse_gpx(data: bytes) -> list:
    root = ET.fromstring(data)
    out = []
    for el in root.iter():
        if _local(el.tag) != "trkpt":
            continue
        ele = next((c.text for c in el if _local(c.tag) == "ele"), None)
        out.append([el.get("lat"), el.get("lon"), _alt(ele, 1.0)])
    return out


def parse_flight(filename: str, data: bytes) -> np.ndarray:
    """Array (N, 3) [lat, lon, quota_m], senza punti consecutivi identici. Quota NaN se assente."""
    name = (filename or "").lower()
    try:
        if name.endswith(".kml"):
            raw = _parse_kml(data)
        elif name.endswith(".gpx"):
            raw = _parse_gpx(data)
        else:
            raw = _parse_csv(data.decode("utf-8-sig", errors="replace"))
    except ET.ParseError as e:
        raise FlightParseError(f"File non valido: {e}") from e

    pts = []
    for a, b, h in raw:
        try:
            la, lo = float(a), float(b)
        except (TypeError, ValueError):
            continue
        if -90 <= la <= 90 and -180 <= lo <= 180:
            pts.append((la, lo, h))
    arr = np.array(pts, dtype=float)
    if len(arr) < 2:
        raise FlightParseError("Servono almeno 2 punti validi nella traccia.")
    keep = np.r_[True, np.any(np.abs(np.diff(arr[:, :2], axis=0)) > 1e-6, axis=1)]
    arr = arr[keep]
    if len(arr) < 2:
        raise FlightParseError("La traccia contiene un solo punto distinto.")
    # file con quota tutta a zero (tipico di KML senza dati): trattata come assente
    if np.all(np.nan_to_num(arr[:, 2], nan=0.0) == 0.0):
        arr[:, 2] = np.nan
    return arr
