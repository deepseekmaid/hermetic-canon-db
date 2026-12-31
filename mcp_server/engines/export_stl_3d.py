#!/usr/bin/env python3
"""
全 9 体系 3D 水密 2-流形实体铸造/打印导出引擎（浮雕护符币 / 阴刻铸模 / 镜像火漆印章头，二进制 `.stl`，v6.0.0 / 3.0.0）。

特性：
  - 支持全部 9 大古典体系 100+ 标准图版（`auto` / `circle` / `rounded_rect` 板型 + C1 相切外置顶部挂耳通孔）；
  - 三种 3D 物理制造形态（`artifact_mode`）：
      1. `relief_talisman`：阳刻浮雕护符币（支持单面或双面 `duplex_back_entity_id`、保护外圈凸缘 `rim_bezel_width_mm` 及挂耳通孔）；
      2. `intaglio_mold`：阴刻凹槽浇铸/压印模具（顶面平整、图案内凹 `relief_depth_mm`，严禁击穿底板）；
      3. `wax_seal_stamp`：火漆蜡封印章头（默认直径 `30.0 mm`、底座厚 `5.0 mm`、阴刻深 `0.9 mm`，**强制水平镜像 $X \mapsto -X$** 使火漆压印呈正向阅读，可选背部居中圆柱握柄凸台 `include_handle=True`）；
  - 基于 2D 平面排列（Planar Arrangement `polygonize`）+ 双指针入射高度切片侧壁缝合器（Two-Pointer Incident-Z Wall Stitcher）：
      * 从数学上根除一切 T-junctions（T 型悬空顶点）、非流形边、开放边界边与内孔填死；
  - 内置严格二进制 STL 拓扑自检门禁 `verify_watertight_2manifold_stl(stl_bytes)`：
      * 逐面回读 IEEE-754 float32 二进制三角片，强制断言 `open_boundary_edges == 0`、`non_manifold_edges == 0`、`degenerate_faces == 0`、`signed_volume_mm3 > 0`。
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import re
import struct
import sys
import tempfile
from pathlib import Path
from typing import Any

import shapely
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import polygonize, unary_union

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.export_fabrication import (
    DEFAULT_OUT_DIR,
    DEFAULT_SQLITE,
    VALID_BOARD_SHAPES,
    _validate_float,
    extract_seal_board_geometry,
)
from mcp_server.engines.export_kicad_pcb import build_artwork_multipolygon_mm, iter_polygons

VALID_ARTIFACT_MODES = ("relief_talisman", "intaglio_mold", "wax_seal_stamp")
GRID_PRECISION_MM = 0.002  # 2 microns >> IEEE-754 float32 ULP (~1.5e-5 mm at 150 mm)


def _f32(val: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(val)))[0]


def _pt2_f32(pt: tuple[float, float]) -> tuple[float, float]:
    return (_f32(pt[0]), _f32(pt[1]))


def verify_watertight_2manifold_stl(stl_bytes: bytes) -> dict[str, Any]:
    """Read back raw binary STL bytes and enforce strict closed 2-manifold watertight topology."""
    if len(stl_bytes) < 84:
        raise RuntimeError(f"二进制 STL 文件过短 ({len(stl_bytes)} B < 84 B)")
    tri_count = struct.unpack("<I", stl_bytes[80:84])[0]
    expected_len = 84 + 50 * tri_count
    if tri_count == 0 or len(stl_bytes) != expected_len:
        raise RuntimeError(f"二进制 STL 长度不匹配: tri_count={tri_count}, expected={expected_len}, actual={len(stl_bytes)}")

    dir_edges: Counter[tuple[bytes, bytes]] = Counter()
    undir_edges: Counter[tuple[bytes, bytes]] = Counter()
    vertices_seen: set[bytes] = set()
    degenerate_faces = 0
    nan_inf_count = 0
    vol6 = 0.0

    min_x = min_y = min_z = float("inf")
    max_x = max_y = max_z = float("-inf")

    offset = 84
    for _ in range(tri_count):
        nx, ny, nz, x0, y0, z0, x1, y1, z1, x2, y2, z2, _attr = struct.unpack_from("<12fH", stl_bytes, offset)
        v0_raw = stl_bytes[offset + 12 : offset + 24]
        v1_raw = stl_bytes[offset + 24 : offset + 36]
        v2_raw = stl_bytes[offset + 36 : offset + 48]
        offset += 50

        coords = (nx, ny, nz, x0, y0, z0, x1, y1, z1, x2, y2, z2)
        if not all(math.isfinite(v) for v in coords):
            nan_inf_count += 1
            continue

        vertices_seen.update((v0_raw, v1_raw, v2_raw))
        for vx, vy, vz in ((x0, y0, z0), (x1, y1, z1), (x2, y2, z2)):
            if vx < min_x:
                min_x = vx
            if vx > max_x:
                max_x = vx
            if vy < min_y:
                min_y = vy
            if vy > max_y:
                max_y = vy
            if vz < min_z:
                min_z = vz
            if vz > max_z:
                max_z = vz

        # Check geometric degeneracy (collinear or duplicate vertices)
        ux, uy, uz = x1 - x0, y1 - y0, z1 - z0
        wx, wy, wz = x2 - x0, y2 - y0, z2 - z0
        cx, cy, cz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        area2_sq = cx * cx + cy * cy + cz * cz
        if v0_raw == v1_raw or v1_raw == v2_raw or v2_raw == v0_raw or area2_sq <= 1e-20:
            degenerate_faces += 1

        for a_raw, b_raw in ((v0_raw, v1_raw), (v1_raw, v2_raw), (v2_raw, v0_raw)):
            dir_edges[(a_raw, b_raw)] += 1
            ukey = (a_raw, b_raw) if a_raw < b_raw else (b_raw, a_raw)
            undir_edges[ukey] += 1

        vol6 += x0 * (y1 * z2 - z1 * y2) - y0 * (x1 * z2 - z1 * x2) + z0 * (x1 * y2 - y1 * x2)

    open_boundary_edges = sum(1 for _, cnt in undir_edges.items() if cnt == 1)
    non_manifold_undir = sum(1 for _, cnt in undir_edges.items() if cnt != 2)
    orientation_conflicts = sum(
        1 for (a_raw, b_raw), cnt in dir_edges.items() if cnt != 1 or dir_edges.get((b_raw, a_raw), 0) != 1
    )
    non_manifold_edges = max(non_manifold_undir, orientation_conflicts)
    signed_volume_mm3 = vol6 / 6.0
    euler_v_minus_e_plus_f = len(vertices_seen) - len(undir_edges) + tri_count

    if nan_inf_count > 0:
        raise RuntimeError(f"3D STL 包含 {nan_inf_count} 个 NaN/Inf 非法坐标面")
    if degenerate_faces > 0:
        raise RuntimeError(f"3D STL 包含 {degenerate_faces} 个退化零面积三角片")
    if open_boundary_edges > 0:
        raise RuntimeError(f"3D STL 非水密：检测到 {open_boundary_edges} 条开放边界边")
    if non_manifold_edges > 0:
        raise RuntimeError(f"3D STL 非 2-流形：检测到 {non_manifold_edges} 条非流形或法向冲突边")
    if signed_volume_mm3 <= 0.0:
        raise RuntimeError(f"3D STL 有向体积非正 ({signed_volume_mm3:.4f} mm^3)，外法向反向或网格自交")

    return {
        "watertight_2manifold_verified": True,
        "triangle_count": tri_count,
        "unique_vertex_count": len(vertices_seen),
        "unique_edge_count": len(undir_edges),
        "euler_characteristic": euler_v_minus_e_plus_f,
        "open_boundary_edges": open_boundary_edges,
        "non_manifold_edges": non_manifold_edges,
        "degenerate_faces": degenerate_faces,
        "signed_volume_mm3": round(signed_volume_mm3, 4),
        "bbox_min_mm": [round(min_x, 4), round(min_y, 4), round(min_z, 4)],
        "bbox_max_mm": [round(max_x, 4), round(max_y, 4), round(max_z, 4)],
        "dimensions_mm": [round(max_x - min_x, 4), round(max_y - min_y, 4), round(max_z - min_z, 4)],
    }


def _build_planar_arrangement_stl_bytes(
    base_footprint: Any,
    feature_layers: dict[str, Any],
    z_interval_fn: Any,
    header_label: str,
) -> bytes:
    """Extrude a multi-height 2.5D planar arrangement into an exact closed 2-manifold binary STL."""
    base_snapped = shapely.set_precision(base_footprint.buffer(0), GRID_PRECISION_MM)
    snapped_layers: dict[str, Any] = {}
    boundaries = [base_snapped.boundary]
    for name, geom in feature_layers.items():
        if geom is not None and not geom.is_empty:
            sg = shapely.set_precision(geom.intersection(base_snapped).buffer(0), GRID_PRECISION_MM)
            # Deterministically heal any 0D figure-8 / checkerboard pinch vertices (degree > 2 on sg.boundary)
            for _round_idx in range(4):
                v_deg: Counter[tuple[float, float]] = Counter()
                for pg in iter_polygons(sg):
                    for ring in [pg.exterior] + list(pg.interiors):
                        rpts = [_pt2_f32(c) for c in ring.coords]
                        for k_i in range(len(rpts) - 1):
                            if rpts[k_i] != rpts[k_i + 1]:
                                v_deg[rpts[k_i]] += 1
                                v_deg[rpts[k_i + 1]] += 1
                pinches = [Point(vx, vy).buffer(GRID_PRECISION_MM * 3.0, quad_segs=2) for (vx, vy), dg in v_deg.items() if dg > 2]
                if not pinches:
                    break
                sg = shapely.set_precision(sg.union(unary_union(pinches)).intersection(base_snapped).buffer(0), GRID_PRECISION_MM)
            snapped_layers[name] = sg
            if not sg.is_empty:
                boundaries.append(sg.boundary)
        else:
            snapped_layers[name] = Polygon()

    noded = shapely.set_precision(unary_union(boundaries), GRID_PRECISION_MM)
    raw_cells = list(polygonize(noded))

    active_cells: list[tuple[Polygon, float, float]] = []
    edge_owner: dict[tuple[tuple[float, float], tuple[float, float]], tuple[float, float]] = {}
    vertex_zs: dict[tuple[float, float], set[float]] = defaultdict(set)

    for cell in raw_cells:
        if cell.area <= 1e-6:
            continue
        rp = cell.representative_point()
        if not base_snapped.contains(rp):
            continue
        flags = {name: bool(not sg.is_empty and sg.contains(rp)) for name, sg in snapped_layers.items()}
        z_low_raw, z_high_raw = z_interval_fn(flags)
        z0, z1 = _f32(z_low_raw), _f32(z_high_raw)
        if z1 <= z0:
            raise RuntimeError(f"非法 Z 轴厚度区间: [{z0}, {z1}]")

        cp = shapely.geometry.polygon.orient(cell, sign=1.0)
        # Validate clean float32 ring coordinates without consecutive duplicates
        ext_pts: list[tuple[float, float]] = []
        for c in cp.exterior.coords:
            p = _pt2_f32(c)
            if not ext_pts or p != ext_pts[-1]:
                ext_pts.append(p)
        if len(ext_pts) < 4:
            continue

        hole_rings: list[list[tuple[float, float]]] = []
        for h in cp.interiors:
            h_pts: list[tuple[float, float]] = []
            for c in h.coords:
                p = _pt2_f32(c)
                if not h_pts or p != h_pts[-1]:
                    h_pts.append(p)
            if len(h_pts) >= 4:
                hole_rings.append(h_pts)

        clean_poly = Polygon(ext_pts, hole_rings)
        if clean_poly.is_empty or clean_poly.area <= 1e-6:
            continue
        clean_poly = shapely.geometry.polygon.orient(clean_poly, sign=1.0)
        active_cells.append((clean_poly, z0, z1))

        for ring in [clean_poly.exterior] + list(clean_poly.interiors):
            rpts = [_pt2_f32(c) for c in ring.coords]
            for idx in range(len(rpts) - 1):
                a, b = rpts[idx], rpts[idx + 1]
                if a != b:
                    edge_owner[(a, b)] = (z0, z1)
                    vertex_zs[a].update((z0, z1))
                    vertex_zs[b].update((z0, z1))

    if not active_cells:
        raise RuntimeError("3D 平面排列未生成任何有效实体单元")

    faces: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []

    # 1. Horizontal Top (+Z) and Bottom (-Z) Caps via hole-preserving CDT
    for cp, z0, z1 in active_cells:
        cdt = shapely.constrained_delaunay_triangles(cp)
        for tri in iter_polygons(cdt):
            if not cp.contains(tri.representative_point()):
                continue
            cs = [_pt2_f32(c) for c in tri.exterior.coords[:-1]]
            if len(cs) != 3 or cs[0] == cs[1] or cs[1] == cs[2] or cs[2] == cs[0]:
                continue
            area2 = (cs[1][0] - cs[0][0]) * (cs[2][1] - cs[0][1]) - (cs[1][1] - cs[0][1]) * (cs[2][0] - cs[0][0])
            if abs(area2) <= 1e-10:
                continue
            if area2 < 0.0:
                cs = [cs[0], cs[2], cs[1]]
            # Top cap (+Z normal, CCW)
            faces.append(((cs[0][0], cs[0][1], z1), (cs[1][0], cs[1][1], z1), (cs[2][0], cs[2][1], z1)))
            # Bottom cap (-Z normal, CW)
            faces.append(((cs[0][0], cs[0][1], z0), (cs[2][0], cs[2][1], z0), (cs[1][0], cs[1][1], z0)))

    # 2. Vertical Side & Step Walls via Two-Pointer Incident-Z Fan (zero T-junctions guaranteed)
    def _emit_two_pointer_wall(
        a: tuple[float, float],
        b: tuple[float, float],
        z_low: float,
        z_high: float,
    ) -> None:
        if z_high - z_low <= 1e-7:
            return
        za_list = sorted(z for z in vertex_zs[a] if z_low - 1e-7 <= z <= z_high + 1e-7)
        zb_list = sorted(z for z in vertex_zs[b] if z_low - 1e-7 <= z <= z_high + 1e-7)
        if not za_list or za_list[0] != z_low:
            za_list.insert(0, z_low)
        if za_list[-1] != z_high:
            za_list.append(z_high)
        if not zb_list or zb_list[0] != z_low:
            zb_list.insert(0, z_low)
        if zb_list[-1] != z_high:
            zb_list.append(z_high)

        i, j = 0, 0
        p_max, q_max = len(za_list) - 1, len(zb_list) - 1
        while i < p_max or j < q_max:
            va = (a[0], a[1], za_list[i])
            vb = (b[0], b[1], zb_list[j])
            if i < p_max and (j == q_max or za_list[i + 1] <= zb_list[j + 1]):
                va_nxt = (a[0], a[1], za_list[i + 1])
                faces.append((va, vb, va_nxt))
                i += 1
            else:
                vb_nxt = (b[0], b[1], zb_list[j + 1])
                faces.append((va, vb, vb_nxt))
                j += 1

    for (a, b), (z0, z1) in edge_owner.items():
        nbr = edge_owner.get((b, a))
        if nbr is None:
            _emit_two_pointer_wall(a, b, z0, z1)
        else:
            w0, w1 = nbr
            if z1 > w1 + 1e-7:
                _emit_two_pointer_wall(a, b, w1, z1)
            if z0 < w0 - 1e-7:
                _emit_two_pointer_wall(a, b, z0, w0)

    # Pack binary STL (80-byte ASCII header + uint32 count + 50-byte triangle records)
    hdr_raw = header_label.encode("ascii", errors="replace")[:79]
    header_80 = hdr_raw.ljust(80, b" ")
    buf = bytearray(84 + 50 * len(faces))
    buf[0:80] = header_80
    struct.pack_into("<I", buf, 80, len(faces))

    off = 84
    for v0, v1, v2 in faces:
        ux, uy, uz = v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2]
        wx, wy, wz = v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2]
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nlen > 1e-18:
            nx, ny, nz = nx / nlen, ny / nlen, nz / nlen
        else:
            nx, ny, nz = 0.0, 0.0, 1.0
        struct.pack_into(
            "<12fH",
            buf,
            off,
            nx, ny, nz,
            v0[0], v0[1], v0[2],
            v1[0], v1[1], v1[2],
            v2[0], v2[1], v2[2],
            0,
        )
        off += 50

    return bytes(buf)


def export_3d_talisman_stl(
    sqlite_path: Path,
    entity_id: str,
    artifact_mode: str = "relief_talisman",
    diameter_mm: float | None = None,
    board_shape: str = "auto",
    corner_radius_mm: float = 3.0,
    base_thickness_mm: float | None = None,
    relief_depth_mm: float | None = None,
    rim_bezel_width_mm: float = 1.4,
    bail_hole_mm: float = 0.0,
    duplex_back_entity_id: str | None = None,
    mirror_back: bool = True,
    include_handle: bool = False,
    handle_height_mm: float = 12.0,
    min_feature_width_mm: float = 0.28,
    chord_tol_mm: float = 0.04,
    ornament_crosses: bool = True,
    edition_variant: str = "sloane_3188_text",
    out_dir: Path = DEFAULT_OUT_DIR,
) -> dict[str, Any]:
    if not isinstance(artifact_mode, str) or artifact_mode not in VALID_ARTIFACT_MODES:
        raise ValueError(f"非法 artifact_mode: {artifact_mode!r}（允许值: {list(VALID_ARTIFACT_MODES)}）")
    if not isinstance(board_shape, str) or board_shape not in VALID_BOARD_SHAPES:
        raise ValueError(f"非法 board_shape: {board_shape!r}（允许值: {list(VALID_BOARD_SHAPES)}）")
    if not isinstance(mirror_back, bool):
        raise ValueError("mirror_back 必须为布尔值")
    if not isinstance(include_handle, bool):
        raise ValueError("include_handle 必须为布尔值")
    if not isinstance(ornament_crosses, bool):
        raise ValueError("ornament_crosses 必须为布尔值")
    if edition_variant not in ("sloane_3188_text", "sloane_3188_fol30r"):
        raise ValueError(f"非法 edition_variant: {edition_variant!r}")

    if duplex_back_entity_id and artifact_mode != "relief_talisman":
        raise ValueError(f"artifact_mode={artifact_mode!r} 不支持双面背面雕刻 duplex_back_entity_id（仅 relief_talisman 支持）")
    if include_handle and artifact_mode != "wax_seal_stamp":
        raise ValueError(f"include_handle=True 仅适用于 wax_seal_stamp 火漆印章模式（当前: {artifact_mode!r}）")

    eff_diam = _validate_float(
        (30.0 if artifact_mode == "wax_seal_stamp" else 60.0) if diameter_mm is None else diameter_mm,
        "diameter_mm",
        15.0,
        300.0,
    )
    default_base = 5.0 if artifact_mode == "wax_seal_stamp" else (3.2 if artifact_mode == "intaglio_mold" else 2.6)
    default_rel = 0.9 if artifact_mode in ("wax_seal_stamp", "intaglio_mold") else 0.8
    eff_base = _validate_float(default_base if base_thickness_mm is None else base_thickness_mm, "base_thickness_mm", 1.2, 30.0)
    eff_rel = _validate_float(default_rel if relief_depth_mm is None else relief_depth_mm, "relief_depth_mm", 0.2, 10.0)

    if artifact_mode in ("intaglio_mold", "wax_seal_stamp") and eff_rel > eff_base - 0.8:
        raise ValueError(
            f"{artifact_mode} 阴刻深度 ({eff_rel:.2f} mm) 过深，底板剩余厚度必须 >= 0.80 mm (base_thickness_mm={eff_base:.2f} mm)"
        )

    eff_bezel = _validate_float(rim_bezel_width_mm, "rim_bezel_width_mm", 0.0, min(10.0, eff_diam * 0.2))
    eff_bail = _validate_float(bail_hole_mm, "bail_hole_mm", 0.0, min(15.0, eff_diam / 3.0))
    eff_corner_req = _validate_float(corner_radius_mm, "corner_radius_mm", 0.0, 50.0)
    eff_handle_h = _validate_float(handle_height_mm, "handle_height_mm", 4.0, 40.0) if include_handle else 0.0
    eff_min_feat = _validate_float(min_feature_width_mm, "min_feature_width_mm", 0.12, 2.0)
    ctol = _validate_float(chord_tol_mm, "chord_tol_mm", 0.005, 0.5, inclusive_min=False)

    # Wax seal stamp face (+Z) MUST automatically mirror X -> -X so stamped wax impression reads right-side-up!
    front_mirror_x = artifact_mode == "wax_seal_stamp"
    edge_clr = max(0.55, eff_bezel + 0.25) if eff_bezel > 0 else 0.55
    # Automatically scale min_feature_width_mm down gently on compact <=35mm wax seals so fine dense rings stay crisp
    scaled_min_feat = min(eff_min_feat, max(0.14, eff_diam * 0.0055)) if eff_diam <= 40.0 else eff_min_feat

    front_geom = extract_seal_board_geometry(
        sqlite_path=sqlite_path,
        entity_id=entity_id,
        diameter_mm=eff_diam,
        bail_hole_mm=eff_bail,
        board_shape=board_shape,
        corner_radius_mm=eff_corner_req,
        mirror_x=front_mirror_x,
        color_mode="monochrome_etch",
        ornament_crosses=ornament_crosses,
        edition_variant=edition_variant,
        chord_tol_mm=ctol,
    )
    front_rep = front_geom["report"]
    resolved_shape = front_geom["board_shape_resolved"]
    bw_mm = float(front_geom["board_width_mm"])
    bh_mm = float(front_geom["board_height_mm"])
    eff_corner_r = float(front_geom["corner_radius_mm"])
    lug = front_geom["lug"]

    front_art_mp, board_outer_poly, front_stats = build_artwork_multipolygon_mm(
        front_geom,
        min_feature_width_mm=scaled_min_feat,
        edge_clearance_mm=min(edge_clr, min(bw_mm, bh_mm) * 0.08),
        hole_clearance_mm=0.60,
        chord_tol_mm=ctol,
    )

    # Subtract physical bail through-hole from base footprint
    base_footprint = board_outer_poly
    if lug is not None:
        bail_hole_poly = Point(0.0, float(lug["bail_y"])).buffer(float(lug["bail_r"]), quad_segs=32)
        base_footprint = base_footprint.difference(bail_hole_poly)

    bezel_poly: Any = Polygon()
    if eff_bezel > 0.0 and artifact_mode == "relief_talisman":
        inner_core = board_outer_poly.buffer(-eff_bezel, quad_segs=24)
        bezel_ring = board_outer_poly.difference(inner_core)
        if lug is not None:
            # Keep comfortable bezel around bail hole too
            bezel_ring = bezel_ring.difference(Point(0.0, float(lug["bail_y"])).buffer(float(lug["bail_r"]), quad_segs=32))
        bezel_poly = bezel_ring.intersection(base_footprint)

    back_rep = None
    back_art_mp: MultiPolygon | None = None
    back_stats = None
    if duplex_back_entity_id:
        # Back face looks along -Z: mirror_back=True mirrors X -> -X in global top-down XY so flipping around Y-axis reads upright!
        back_geom = extract_seal_board_geometry(
            sqlite_path=sqlite_path,
            entity_id=duplex_back_entity_id,
            diameter_mm=eff_diam,
            bail_hole_mm=eff_bail,
            board_shape=resolved_shape,
            corner_radius_mm=eff_corner_r,
            mirror_x=mirror_back,
            color_mode="monochrome_etch",
            ornament_crosses=ornament_crosses,
            edition_variant=edition_variant,
            chord_tol_mm=ctol,
            forced_envelope=(resolved_shape, bw_mm, bh_mm, eff_corner_r),
        )
        back_rep = back_geom["report"]
        back_art_mp, _, back_stats = build_artwork_multipolygon_mm(
            back_geom,
            min_feature_width_mm=scaled_min_feat,
            edge_clearance_mm=min(edge_clr, min(bw_mm, bh_mm) * 0.08),
            hole_clearance_mm=0.60,
            chord_tol_mm=ctol,
        )

    feature_layers: dict[str, Any] = {}
    if artifact_mode == "relief_talisman":
        front_raised = front_art_mp.union(bezel_poly) if not bezel_poly.is_empty else front_art_mp
        feature_layers["front_raised"] = front_raised
        if back_art_mp is not None:
            back_raised = back_art_mp.union(bezel_poly) if not bezel_poly.is_empty else back_art_mp
            feature_layers["back_raised"] = back_raised
            expected_total_z = eff_base + 2.0 * eff_rel

            def _z_fn(fl: dict[str, bool]) -> tuple[float, float]:
                z_lo = 0.0 if fl.get("back_raised") else eff_rel
                z_hi = (eff_rel + eff_base + eff_rel) if fl.get("front_raised") else (eff_rel + eff_base)
                return (z_lo, z_hi)

        else:
            expected_total_z = eff_base + eff_rel

            def _z_fn(fl: dict[str, bool]) -> tuple[float, float]:
                return (0.0, (eff_base + eff_rel) if fl.get("front_raised") else eff_base)

    elif artifact_mode == "intaglio_mold":
        feature_layers["cavity"] = front_art_mp
        expected_total_z = eff_base

        def _z_fn(fl: dict[str, bool]) -> tuple[float, float]:
            return (0.0, (eff_base - eff_rel) if fl.get("cavity") else eff_base)

    else:  # wax_seal_stamp
        # Stamp intaglio face on +Z (mirrored X -> -X so stamped wax reads upright!); optional handle boss on -Z [0, h_handle]
        feature_layers["intaglio_cavity"] = front_art_mp
        handle_r = round(min(8.5, 0.26 * min(bw_mm, bh_mm)), 3) if include_handle else 0.0
        if include_handle:
            feature_layers["handle_boss"] = Point(0.0, 0.0).buffer(handle_r, quad_segs=32)
        expected_total_z = eff_base + eff_handle_h

        def _z_fn(fl: dict[str, bool]) -> tuple[float, float]:
            z_lo = 0.0 if (not include_handle or fl.get("handle_boss")) else eff_handle_h
            z_hi = (eff_handle_h + eff_base - eff_rel) if fl.get("intaglio_cavity") else (eff_handle_h + eff_base)
            return (z_lo, z_hi)

    header_label = f"HermeticCanonDB v6.0.0 | {front_rep['entity_id']} | {artifact_mode}"
    stl_bytes = _build_planar_arrangement_stl_bytes(
        base_footprint=base_footprint,
        feature_layers=feature_layers,
        z_interval_fn=_z_fn,
        header_label=header_label,
    )
    mesh_ver = verify_watertight_2manifold_stl(stl_bytes)
    actual_z = mesh_ver["dimensions_mm"][2]
    if abs(actual_z - expected_total_z) > 0.02:
        raise RuntimeError(f"3D STL Z 轴总厚度偏差超限: expected={expected_total_z:.3f}mm, actual={actual_z:.3f}mm")

    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", front_rep["entity_id"].replace(":", "_")).strip("_")
    diam_str = f"{int(eff_diam)}" if abs(eff_diam - round(eff_diam)) < 1e-6 else f"{eff_diam:.1f}"
    shape_tag = "" if board_shape == "auto" else f"_{resolved_shape}"
    h_tag = "_handled" if include_handle else ""
    d_tag = "_duplex" if duplex_back_entity_id else ""
    stem = f"{slug}_{diam_str}mm{shape_tag}_{artifact_mode}{d_tag}{h_tag}"

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stl_path = out_dir / f"{stem}.stl"
    audit_path = out_dir / f"{stem}.stl.audit.json"

    stl_path.write_bytes(stl_bytes)

    audit = {
        "version": "6.0.0",
        "fabrication_kind": "3d_watertight_stl",
        "artifact_mode": artifact_mode,
        "entity_id": front_rep["entity_id"],
        "witness_id": front_rep.get("witness_id"),
        "locator": front_rep.get("locator"),
        "duplex_back_entity_id": back_rep["entity_id"] if back_rep else None,
        "mirror_back": mirror_back if back_rep else None,
        "mirrored_for_wax_impression": front_mirror_x,
        "board_shape_requested": board_shape,
        "board_shape_resolved": resolved_shape,
        "board_dimensions_mm": [round(bw_mm, 4), round(bh_mm, 4)],
        "corner_radius_mm": round(eff_corner_r, 4),
        "parameters": {
            "diameter_mm": eff_diam,
            "base_thickness_mm": eff_base,
            "relief_depth_mm": eff_rel,
            "rim_bezel_width_mm": eff_bezel,
            "bail_hole_mm": eff_bail,
            "include_handle": include_handle,
            "handle_height_mm": eff_handle_h,
            "min_feature_width_mm": scaled_min_feat,
            "chord_tol_mm": ctol,
        },
        "front_artwork": {
            "polygon_count": front_stats["polygon_count"],
            "preserved_interior_holes": front_stats["preserved_interior_holes"],
            "area_mm2": front_stats["copper_area_mm2"],
        },
        "back_artwork": (
            {
                "polygon_count": back_stats["polygon_count"],
                "preserved_interior_holes": back_stats["preserved_interior_holes"],
                "area_mm2": back_stats["copper_area_mm2"],
            }
            if back_stats is not None
            else None
        ),
        "mesh_verification": mesh_ver,
        "stl": {
            "path": str(stl_path),
            "format": "binary_stl_ieee754",
            "size_bytes": len(stl_bytes),
            "sha256": hashlib.sha256(stl_bytes).hexdigest(),
        },
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {
        "stl_path": str(stl_path),
        "audit_path": str(audit_path),
        "audit": audit,
    }


# =============================================================================
# CLI Self-Test & Main Entrypoint
# =============================================================================

def run_self_test(sqlite_path: Path) -> None:
    with tempfile.TemporaryDirectory() as td:
        out_p = Path(td)

        # 1. Duplex circular relief talisman coin + rim bezel + bail through-hole (Solomon Jupiter 1 + Sun 1)
        r_coin = export_3d_talisman_stl(
            sqlite_path=sqlite_path,
            entity_id="solomon:jupiter:01",
            duplex_back_entity_id="solomon:sun:01",
            artifact_mode="relief_talisman",
            diameter_mm=60.0,
            bail_hole_mm=3.5,
            base_thickness_mm=2.6,
            relief_depth_mm=0.8,
            out_dir=out_p,
        )
        mv_c = r_coin["audit"]["mesh_verification"]
        assert mv_c["watertight_2manifold_verified"] is True
        assert mv_c["open_boundary_edges"] == 0 and mv_c["non_manifold_edges"] == 0 and mv_c["degenerate_faces"] == 0
        assert mv_c["signed_volume_mm3"] > 5000.0
        assert abs(mv_c["dimensions_mm"][2] - 4.2) <= 0.01

        # 2. Rounded-rect intaglio mold (Agrippa Kamea of Saturn)
        r_mold = export_3d_talisman_stl(
            sqlite_path=sqlite_path,
            entity_id="agrippa:kamea:saturn",
            artifact_mode="intaglio_mold",
            diameter_mm=50.0,
            base_thickness_mm=3.2,
            relief_depth_mm=0.9,
            out_dir=out_p,
        )
        mv_m = r_mold["audit"]["mesh_verification"]
        assert r_mold["audit"]["board_shape_resolved"] == "rounded_rect"
        assert mv_m["open_boundary_edges"] == 0 and mv_m["non_manifold_edges"] == 0 and mv_m["degenerate_faces"] == 0
        assert abs(mv_m["dimensions_mm"][2] - 3.2) <= 0.01

        # 3. 30mm Mirrored Wax Seal Stamp WITH back cylindrical handle boss (Picatrix Behenian Regulus)
        r_wax = export_3d_talisman_stl(
            sqlite_path=sqlite_path,
            entity_id="picatrix:behenian:07",
            artifact_mode="wax_seal_stamp",
            include_handle=True,
            handle_height_mm=12.0,
            out_dir=out_p,
        )
        mv_w = r_wax["audit"]["mesh_verification"]
        assert r_wax["audit"]["mirrored_for_wax_impression"] is True
        assert r_wax["audit"]["parameters"]["diameter_mm"] == 30.0
        assert r_wax["audit"]["parameters"]["base_thickness_mm"] == 5.0
        assert r_wax["audit"]["parameters"]["relief_depth_mm"] == 0.9
        assert mv_w["open_boundary_edges"] == 0 and mv_w["non_manifold_edges"] == 0 and mv_w["degenerate_faces"] == 0
        assert abs(mv_w["dimensions_mm"][2] - 17.0) <= 0.01

    print(
        "[PASS] export_stl_3d v6.0.0 自检通过: 3 形态(双面浮雕挂孔护符币 / 圆角矩形阴刻铸模 / 30mm镜像带柄火漆印章) "
        "全部通过 2-流形水密校验 (open=0, non_manifold=0, degenerate=0, vol>0)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Watertight 2-Manifold 3D Binary STL Talisman / Mold / Wax Seal Stamp")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--entity-id", type=str, default="solomon:mars:06")
    parser.add_argument("--artifact-mode", choices=list(VALID_ARTIFACT_MODES), default="relief_talisman")
    parser.add_argument("--diameter-mm", type=float, default=None)
    parser.add_argument("--board-shape", choices=list(VALID_BOARD_SHAPES), default="auto")
    parser.add_argument("--corner-radius-mm", type=float, default=3.0)
    parser.add_argument("--base-thickness-mm", type=float, default=None)
    parser.add_argument("--relief-depth-mm", type=float, default=None)
    parser.add_argument("--rim-bezel-width-mm", type=float, default=1.4)
    parser.add_argument("--bail-hole-mm", type=float, default=0.0)
    parser.add_argument("--duplex-back-entity-id", type=str, default=None)
    parser.add_argument("--mirror-back", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--include-handle", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--handle-height-mm", type=float, default=12.0)
    parser.add_argument("--min-feature-width-mm", type=float, default=0.28)
    parser.add_argument("--chord-tol-mm", type=float, default=0.04)
    parser.add_argument("--ornament-crosses", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--edition-variant", choices=["sloane_3188_text", "sloane_3188_fol30r"], default="sloane_3188_text")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    if args.self_test:
        run_self_test(args.sqlite)
        return
    res = export_3d_talisman_stl(
        sqlite_path=args.sqlite,
        entity_id=args.entity_id,
        artifact_mode=args.artifact_mode,
        diameter_mm=args.diameter_mm,
        board_shape=args.board_shape,
        corner_radius_mm=args.corner_radius_mm,
        base_thickness_mm=args.base_thickness_mm,
        relief_depth_mm=args.relief_depth_mm,
        rim_bezel_width_mm=args.rim_bezel_width_mm,
        bail_hole_mm=args.bail_hole_mm,
        duplex_back_entity_id=args.duplex_back_entity_id,
        mirror_back=args.mirror_back,
        include_handle=args.include_handle,
        handle_height_mm=args.handle_height_mm,
        min_feature_width_mm=args.min_feature_width_mm,
        chord_tol_mm=args.chord_tol_mm,
        ornament_crosses=args.ornament_crosses,
        edition_variant=args.edition_variant,
        out_dir=args.out_dir,
    )
    mv = res["audit"]["mesh_verification"]
    print(f"[OK] BINARY STL: {res['stl_path']} (tris={mv['triangle_count']}, vol={mv['signed_volume_mm3']} mm^3, watertight=True)")
    print(f"[OK] AUDIT: {res['audit_path']}")


if __name__ == "__main__":
    main()
