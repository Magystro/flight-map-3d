"""Export: 3MF (un oggetto con più parti colorate) e ZIP di STL separati."""
from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import quoteattr

import numpy as np

CT = ('<?xml version="1.0" encoding="UTF-8"?>'
      '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
      '</Types>')
RELS = ('<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')


def write_3mf(parts, title: str) -> bytes:
    x = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
         f'<metadata name="Title">{quoteattr(title)[1:-1]}</metadata>',
         '<resources>', '<basematerials id="1">']
    for p in parts:
        x.append(f'<base name={quoteattr(p.name)} displaycolor="{p.color}FF"/>')
    x.append('</basematerials>')
    ids = []
    for i, p in enumerate(parts):
        oid = i + 2
        ids.append(oid)
        x.append(f'<object id="{oid}" name={quoteattr(p.name)} type="model" pid="1" pindex="{i}"><mesh><vertices>')
        x.append("".join(f'<vertex x="{a:.3f}" y="{b:.3f}" z="{c:.3f}"/>' for a, b, c in p.verts.tolist()))
        x.append('</vertices><triangles>')
        x.append("".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in p.faces.tolist()))
        x.append('</triangles></mesh></object>')
    asm = len(parts) + 2
    x.append(f'<object id="{asm}" name={quoteattr(title)} type="model"><components>')
    x.append("".join(f'<component objectid="{i}"/>' for i in ids))
    x.append('</components></object></resources>')
    x.append(f'<build><item objectid="{asm}"/></build></model>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CT)
        z.writestr("_rels/.rels", RELS)
        z.writestr("3D/3dmodel.model", "\n".join(x))
    return buf.getvalue()


def _stl(verts: np.ndarray, faces: np.ndarray) -> bytes:
    dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    arr = np.zeros(len(faces), dt)
    arr["v"] = verts[faces]
    return b"flight-map-3d".ljust(80, b" ") + np.uint32(len(faces)).tobytes() + arr.tobytes()


def write_stl_zip(parts) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in parts:
            z.writestr(f"{p.name}.stl", _stl(p.verts, p.faces))
    return buf.getvalue()
