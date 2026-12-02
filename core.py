"""Hanger geometry and the build: the five plain hanger-good-v2 parts (bases/), their printable faces,
the open <-> print pose maps, inlay pockets (0.8 mm, both faces) and the 3MF with filament slots.
bases/ were recovered from saved exports (pocketed base + its own inlays = the untouched part)."""
import math, zipfile, numpy as np, trimesh, manifold3d as mf
from shapely.geometry import Polygon, Point, MultiPolygon
from shapely.ops import unary_union
from shapely.affinity import rotate, scale
import os
KIT = os.path.dirname(os.path.abspath(__file__))
PARTS = ['yoke', 'inner_arm_L', 'outer_arm_L', 'inner_arm_R', 'outer_arm_R']
OPP = {'yoke': 'yoke', 'inner_arm_L': 'inner_arm_R', 'inner_arm_R': 'inner_arm_L', 'outer_arm_L': 'outer_arm_R', 'outer_arm_R': 'outer_arm_L'}
THK, INL = 8.0, 0.8
P = (-54.7, 0.0); FMP = 70.0
HM_OPEN = (-54.7 + 62*math.cos(math.radians(205)), 62*math.sin(math.radians(205)))
def M(m): return mf.Manifold(mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32), tri_verts=np.asarray(m.faces, np.uint32)))
def T(r): return trimesh.Trimesh(vertices=r.vert_properties[:, :3], faces=r.tri_verts)
def raw_bases():
    """the five plain hanger-good-v2 parts, print pose, mm"""
    return {p: trimesh.load(f'{KIT}/bases/{p}.stl') for p in PARTS}
def section(m, z):
    s = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    pl, _ = s.to_2D(to_2D=np.eye(4))
    return unary_union([Polygon(p.exterior, p.interiors).buffer(0) for p in pl.polygons_full])
def canvases_tight(B, edge=0.8, hole=0.4):
    """printable faces per part, print pose: 0.8 mm in from outer edges (edge break), only 0.4 mm from hinge
    bores and pin gaps. (The old canvases() used 0.8 everywhere and left blank rings at the joints.)"""
    def one(sec):
        polys = sec.geoms if hasattr(sec, 'geoms') else [sec]
        outer = unary_union([Polygon(q.exterior) for q in polys]).buffer(-edge, join_style=1)
        return sec.buffer(-hole, join_style=1).intersection(outer)
    return {p: one(section(B[p], THK - 0.05)) for p in PARTS}, {p: one(section(B[p], 0.05)) for p in PARTS}
def mirror(g): return scale(g, -1, 1, origin=(0, 0))
def to_print(part, g):
    """open-pose 2D geometry -> print pose of that part (left-side rule, right side mirrored)"""
    if part == 'yoke': return g
    right = part.endswith('_R')
    if right: g = mirror(g)
    if part.startswith('outer'): g = rotate(g, -90, origin=HM_OPEN)
    g = rotate(g, -FMP, origin=P)
    return mirror(g) if right else g
def clean(g, w=0.4, amin=0.6):
    """drop features narrower than 2w and pieces smaller than amin; never grows the shape (mitred corners can)"""
    o = g.buffer(-w, cap_style=2, join_style=2).buffer(w, cap_style=2, join_style=2).intersection(g)
    return unary_union([q for q in (o.geoms if hasattr(o, 'geoms') else [o]) if q.geom_type == 'Polygon' and q.area > amin])
def polys(g):
    if g.is_empty: return []
    return [q for q in (g.geoms if hasattr(g, 'geoms') else [g]) if q.geom_type == 'Polygon' and q.area > 0.05]
def prism(g, z0, z1):
    from shapely.geometry.polygon import orient
    ms = []
    for q in polys(g):
        m = trimesh.creation.extrude_polygon(orient(q.buffer(0), 1.0), z1 - z0)
        if m.volume < 0: m.invert()
        ms.append(m)
    if not ms: return None
    m = trimesh.util.concatenate(ms); m.apply_translation([0, 0, z0]); return m
def write_3mf(path, name, parts):
    objs, comps, cfg = [], [], []
    for i, (pn, m, ext) in enumerate(parts, 1):
        v = ''.join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % tuple(p) for p in m.vertices)
        t = ''.join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(f) for f in m.faces)
        objs.append('<object id="%d" type="model" name="%s"><mesh><vertices>%s</vertices><triangles>%s</triangles></mesh></object>' % (i, pn, v, t))
        comps.append('<component objectid="%d"/>' % i)
        cfg.append('    <part id="%d" subtype="normal_part">\n      <metadata key="name" value="%s"/>\n      <metadata key="extruder" value="%d"/>\n    </part>' % (i, pn, ext))
    a = len(parts) + 1
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>%s'
             '<object id="%d" type="model" name="%s"><components>%s</components></object></resources><build><item objectid="%d" transform="1 0 0 0 1 0 0 0 1 128 128 0" printable="1"/></build></model>') % (''.join(objs), a, name, ''.join(comps), a)
    conf = '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <object id="%d">\n    <metadata key="name" value="%s"/>\n    <metadata key="extruder" value="1"/>\n%s\n  </object>\n</config>\n' % (a, name, '\n'.join(cfg))
    ct = '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="text/xml"/></Types>'
    rels = '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', ct); z.writestr('_rels/.rels', rels); z.writestr('3D/3dmodel.model', model); z.writestr('Metadata/model_settings.config', conf)
THIN_R = 0.45                     # features narrower than 2 * THIN_R count as too thin to print
LIMITS = {'outside_mm3': 1.0, 'overlap_mm3': 1.0, 'thin_mm2': 2.0}
def opening(g, r): return g.buffer(-r, cap_style=2, join_style=2).buffer(r, cap_style=2, join_style=2)
def printable(g, r=THIN_R, amin=0.3):
    """g without anything narrower than 2r, and without specks under amin mm2; never grows the shape"""
    o = g.buffer(-r).buffer(r).intersection(g)
    return unary_union([q for q in (o.geoms if hasattr(o, 'geoms') else [o]) if q.geom_type == 'Polygon' and q.area > amin])
def build(design, layers, colours, B, outdir):
    """layers[part][side][colour] = 2D geometry in PRINT pose. Pockets the base, writes STLs + one 3MF.
    Returns {'parts': volumes per part and colour, 'checks': {...}}. checks['ok'] is False when colour
    sits outside the part, colour and base overlap, or inlays have features too thin to print."""
    os.makedirs(outdir, exist_ok=True)
    parts3 = []; rep = {}; chk = {'outside_mm3': 0.0, 'overlap_mm3': 0.0, 'thin_mm2': 0.0, 'inlay_mm2': 0.0}
    for p in PARTS:
        cm = {}
        for side, (z0, z1) in (('top', (THK - INL, THK)), ('bot', (0.0, INL))):
            for c, g in layers[p][side].items():
                # the last word on thin parts: whatever the earlier steps let through (needle tips, slivers left by
                # clipping or by turning the art into print pose) is removed here, so a hanger is not refused for it.
                # Round corners (a nozzle rounds them anyway) make this exact: what is left has no part narrower than
                # 2 * THIN_R. The check uses a slightly smaller radius, so only something this cannot fix fails it.
                g = printable(g.simplify(0.02, preserve_topology=True).buffer(0), THIN_R)
                if g.is_empty: continue
                chk['inlay_mm2'] += g.area; chk['thin_mm2'] += max(0.0, g.difference(g.buffer(-(THIN_R - 0.05)).buffer(THIN_R - 0.05)).area)
                m = prism(g, z0, z1)
                if m is not None: cm.setdefault(c, []).append(m)
        cm = {c: trimesh.util.concatenate(v) for c, v in cm.items()}
        raw = M(B[p]); b = raw
        for m in cm.values():
            t = m.copy(); z = t.vertices[:, 2]
            t.vertices[:, 2] = np.where(z > THK - 0.01, z + 0.05, np.where(z < 0.01, z - 0.05, z))
            b = b - M(t)
        for m in cm.values():
            chk['outside_mm3'] += (M(m) - raw).volume(); chk['overlap_mm3'] += (M(m) ^ b).volume()
        base = T(b.to_mesh()); base.export(f'{outdir}/{design}_{p}_base.stl'); parts3.append((p, base, 1))
        rep[p] = {'base': base.volume}
        for c, m in cm.items():
            cn = c.lstrip('#'); m.export(f'{outdir}/{design}_{p}_{cn}.stl'); parts3.append((f'{p}_{cn}', m, colours.index(c) + 1)); rep[p][c] = m.volume
    write_3mf(f'{outdir}/hanger-good-v2_{design}.3mf', 'hanger-good-v2 %s' % design, parts3)
    chk = {k: round(v, 2) for k, v in chk.items()}
    chk['ok'] = all(chk[k] <= lim for k, lim in LIMITS.items())
    return {'parts': rep, 'checks': chk}
def to_open(part, g):
    """inverse of to_print"""
    if part == 'yoke': return g
    right = part.endswith('_R')
    if right: g = mirror(g)
    g = rotate(g, FMP, origin=P)
    if part.startswith('outer'): g = rotate(g, 90, origin=HM_OPEN)
    return mirror(g) if right else g
