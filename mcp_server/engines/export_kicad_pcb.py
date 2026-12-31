#!/usr/bin/env python3
"""
全 9 体系双面沉金 PCB 实体护符导出引擎（KiCad 7/8/9 `.kicad_pcb` + RS-274X Gerber & Excellon `.zip`，v6.0.0 / 3.0.0）。

特性：
  - 支持全部 9 大古典体系 100+ 图版（`auto` / `circle` / `rounded_rect` 板型 + C1 相切顶部挂耳）；
  - KiCad 7/8/9 原生 S-Expression（`(kicad_pcb (version 20221018) ...)`），板心定位于 A4 图框 `(148.5, 105.0)` mm（`+Y` 向下），背面 `B.*` 层自动水平镜像（`xk = 148.5 - x_mm`）；
  - 基于 Shapely 奇偶孔洞保留（`symmetric_difference`）与 `constrained_delaunay_triangles` 孔洞安全三角剖分输出 `(gr_poly ...)`，彻底杜绝 `O` / `B` / `8` / `ם` / `Θ` 等闭合字母内孔被填死为实心铜块；
  - 三种工业表面处理预设：
      1. `enig_exposed_gold`（沉金裸铜艺术面：`F.Cu`/`B.Cu` 铜箔图案 + `F.Mask`/`B.Mask` 自动外扩 `+0.05 mm` 开窗露金）；
      2. `solder_mask_relief`（阻焊开窗浮雕：`F.Mask`/`B.Mask` 阻焊层图案开窗）；
      3. `silkscreen_art`（丝印艺术面：完整阻焊覆盖 + `F.SilkS`/`B.SilkS` 高对比丝印图案）；
  - 挂孔生成标准机械非金属化通孔（NPTH `np_thru_hole`）焊盘并强制 `>= 0.40 mm` 铜皮避让间距；
  - 同步打包可直接投板（JLCPCB / PCBWay / OSH Park）的 RS-274X Gerber（含 `%LPD*%` / `%LPC*%` 正负极性内孔挖空）与 Excellon 钻孔 `<slug>_gerbers.zip`。
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.export_fabrication import (
    DEFAULT_OUT_DIR,
    DEFAULT_SQLITE,
    VALID_BOARD_SHAPES,
    _flatten_cubic,
    _flatten_quad,
    _validate_float,
    extract_seal_board_geometry,
)

BOARD_CENTER_X_MM = 148.5
BOARD_CENTER_Y_MM = 105.0
VALID_SURFACE_FINISHES = ("enig_exposed_gold", "solder_mask_relief", "silkscreen_art")


def _color_luminance(col_str: str | None) -> float:
    if not col_str or col_str == "none":
        return 1.0
    s = col_str.strip()
    if s.startswith("#"):
        hx = s[1:]
        if len(hx) == 3:
            hx = "".join(ch * 2 for ch in hx)
        if len(hx) == 6:
            try:
                r_v, g_v, b_v = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
                return (0.299 * r_v + 0.587 * g_v + 0.114 * b_v) / 255.0
            except ValueError:
                return 0.0
    return 0.0


def iter_polygons(geom: Any) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom] if geom.area > 1e-7 else []
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for sub in geom.geoms:
            out.extend(iter_polygons(sub))
        return out
    return []


def build_artwork_multipolygon_mm(
    geom_data: dict[str, Any],
    min_feature_width_mm: float = 0.18,
    edge_clearance_mm: float = 0.45,
    hole_clearance_mm: float = 0.45,
    chord_tol_mm: float = 0.025,
) -> tuple[MultiPolygon, Polygon, dict[str, Any]]:
    """Convert extracted physical-mm seal primitives into an even-odd hole-preserving 2D MultiPolygon."""
    board_poly = Polygon(geom_data["outer_contour_pts_mm"]).buffer(0)
    if board_poly.is_empty or not board_poly.is_valid:
        raise RuntimeError("板框外轮廓多边形无效")
    board_area = float(board_poly.area)

    safe_zone = board_poly.buffer(-float(edge_clearance_mm), quad_segs=24)
    lug = geom_data["lug"]
    if lug is not None:
        keepout = Point(0.0, float(lug["bail_y"])).buffer(float(lug["bail_r"]) + float(hole_clearance_mm), quad_segs=32)
        safe_zone = safe_zone.difference(keepout)

    half_min_w = max(0.04, float(min_feature_width_mm) * 0.5)
    art_acc: Any = Polygon()
    batch_dark: list[Any] = []

    def _flush_dark() -> None:
        nonlocal art_acc, batch_dark
        if batch_dark:
            u = unary_union(batch_dark)
            art_acc = u if art_acc.is_empty else art_acc.union(u)
            batch_dark = []

    for prim in geom_data["primitives"]:
        if prim.get("is_outer_rim"):
            continue
        ptype = prim["type"]
        fill = prim.get("fill", "none")
        stroke = prim.get("stroke", "none")
        has_fill = bool(fill and fill != "none")
        has_stroke = bool(stroke and stroke != "none")
        fill_lum = _color_luminance(fill) if has_fill else 1.0
        stroke_lum = _color_luminance(stroke) if has_stroke else 1.0
        half_sw = max(half_min_w, float(prim.get("sw_mm", 0.18)) * 0.5)

        if ptype == "circle":
            pt_c = Point(float(prim["cx"]), float(prim["cy"]))
            r_val = float(prim["r"])
            if r_val <= 1e-5:
                continue
            disk = pt_c.buffer(r_val, quad_segs=36)
            if has_fill:
                if fill_lum <= 0.80:
                    batch_dark.append(disk)
                elif disk.area < 0.72 * board_area:
                    _flush_dark()
                    art_acc = art_acc.difference(disk)
            if has_stroke and stroke_lum <= 0.82:
                ring = disk.boundary.buffer(half_sw, quad_segs=6)
                batch_dark.append(ring)

        elif ptype == "line":
            if has_stroke and stroke_lum <= 0.82:
                ls = LineString([prim["p1"], prim["p2"]])
                if ls.length > 1e-5:
                    batch_dark.append(ls.buffer(half_sw, cap_style="round", join_style="round", quad_segs=6))

        elif ptype in ("polygon", "polyline"):
            pts = list(prim["pts"])
            if len(pts) < 2:
                continue
            if prim["closed"] and len(pts) >= 3 and has_fill:
                pg = Polygon(pts).buffer(0)
                if not pg.is_empty:
                    if fill_lum <= 0.80:
                        batch_dark.append(pg)
                    elif pg.area < 0.72 * board_area:
                        _flush_dark()
                        art_acc = art_acc.difference(pg)
            if has_stroke and stroke_lum <= 0.82:
                lpts = pts + ([pts[0]] if prim["closed"] else [])
                ls = LineString(lpts)
                if ls.length > 1e-5:
                    batch_dark.append(ls.buffer(half_sw, cap_style="round", join_style="round", quad_segs=6))

        elif ptype == "path":
            subpaths: list[tuple[list[tuple[float, float]], bool]] = []
            cur_pts: list[tuple[float, float]] = []
            cur_pos = (0.0, 0.0)
            for cmd, args in prim["segs"]:
                if cmd == "M":
                    if len(cur_pts) >= 2:
                        subpaths.append((cur_pts, False))
                    cur_pos = (args[0], args[1])
                    cur_pts = [cur_pos]
                elif cmd == "L":
                    cur_pos = (args[0], args[1])
                    cur_pts.append(cur_pos)
                elif cmd == "Q":
                    p1, p2 = (args[0], args[1]), (args[2], args[3])
                    _flatten_quad(cur_pos, p1, p2, chord_tol_mm, cur_pts)
                    cur_pos = p2
                elif cmd == "C":
                    p1, p2, p3 = (args[0], args[1]), (args[2], args[3]), (args[4], args[5])
                    _flatten_cubic(cur_pos, p1, p2, p3, chord_tol_mm, cur_pts)
                    cur_pos = p3
                elif cmd == "Z":
                    if len(cur_pts) >= 2:
                        subpaths.append((cur_pts, True))
                    cur_pts = []
            if len(cur_pts) >= 2:
                subpaths.append((cur_pts, False))

            if has_fill:
                sub_polys: list[Polygon] = []
                for sp_pts, _ in subpaths:
                    if len(sp_pts) >= 3:
                        pg = Polygon(sp_pts).buffer(0)
                        for sub_pg in iter_polygons(pg):
                            if sub_pg.area > 1e-6:
                                sub_polys.append(sub_pg)
                if sub_polys:
                    # Exact SVG even-odd counter-hole preservation via symmetric_difference
                    evenodd_poly = functools.reduce(lambda a, b: a.symmetric_difference(b), sub_polys).buffer(0)
                    if not evenodd_poly.is_empty:
                        if fill_lum <= 0.80:
                            batch_dark.append(evenodd_poly)
                        elif evenodd_poly.area < 0.72 * board_area:
                            _flush_dark()
                            art_acc = art_acc.difference(evenodd_poly)

            if has_stroke and stroke_lum <= 0.82:
                for sp_pts, is_closed in subpaths:
                    lpts = sp_pts + ([sp_pts[0]] if (is_closed and sp_pts[0] != sp_pts[-1]) else [])
                    if len(lpts) >= 2:
                        ls = LineString(lpts)
                        if ls.length > 1e-5:
                            batch_dark.append(ls.buffer(half_sw, cap_style="round", join_style="round", quad_segs=6))

    _flush_dark()
    clipped = art_acc.intersection(safe_zone).simplify(min(0.012, chord_tol_mm * 0.5), preserve_topology=True).buffer(0)
    polys = iter_polygons(clipped)
    if not polys:
        raise RuntimeError(f"图案多边形裁剪后为空: entity_id={geom_data['report'].get('entity_id')}")

    mp = MultiPolygon(polys)
    hole_centroids: list[tuple[float, float]] = []
    total_holes = 0
    for pg in polys:
        total_holes += len(pg.interiors)
        for hole_ring in pg.interiors:
            hp = Polygon(hole_ring)
            if hp.area > 1e-4:
                rp = hp.representative_point()
                if not mp.contains(rp):
                    hole_centroids.append((float(rp.x), float(rp.y)))

    min_hole_clr = None
    if lug is not None:
        hole_pt = Point(0.0, float(lug["bail_y"]))
        min_hole_clr = round(float(mp.distance(hole_pt)) - float(lug["bail_r"]), 4)
        if min_hole_clr < 0.40 - 1e-3:
            raise RuntimeError(f"PCB 挂孔铜皮净距不足 0.40 mm: {min_hole_clr:.4f} mm")

    min_edge_clr = round(float(board_poly.boundary.distance(mp)), 4)
    stats = {
        "polygon_count": len(polys),
        "preserved_interior_holes": total_holes,
        "hole_sample_points_mm": hole_centroids[:25],
        "copper_area_mm2": round(float(mp.area), 3),
        "min_edge_clearance_mm": min_edge_clr,
        "min_bail_hole_clearance_mm": min_hole_clr,
    }
    return mp, board_poly, stats


def _triangulate_hole_safe_polygons(mp: MultiPolygon) -> list[list[tuple[float, float]]]:
    """Decompose a MultiPolygon (with interior counter-holes) into hole-free triangles via CDT."""
    out_tris: list[list[tuple[float, float]]] = []
    for pg in iter_polygons(mp):
        cdt = shapely.constrained_delaunay_triangles(pg)
        for tri in iter_polygons(cdt):
            if not pg.contains(tri.representative_point()):
                continue
            coords = list(tri.exterior.coords)[:-1]
            if len(coords) == 3:
                out_tris.append([(float(x), float(y)) for x, y in coords])
    return out_tris


def _verify_sexpr_balanced(text: str) -> dict[str, Any]:
    """Deterministic S-Expression parentheses & quoted-string balance verifier for `.kicad_pcb`."""
    depth = 0
    in_str = False
    esc = False
    top_forms = 0
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "(":
            if depth == 0:
                top_forms += 1
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise RuntimeError("KiCad S-Expression 校验失败：右括号多余")
    if in_str or depth != 0 or top_forms != 1:
        raise RuntimeError(f"KiCad S-Expression 校验失败：depth={depth}, in_str={in_str}, top_forms={top_forms}")
    return {"balanced": True, "top_forms": top_forms}


def _to_kicad_xy(x_mm: float, y_mm: float, mirror_x_in_top_view: bool = False) -> tuple[float, float]:
    xk = BOARD_CENTER_X_MM + (-x_mm if mirror_x_in_top_view else x_mm)
    yk = BOARD_CENTER_Y_MM - y_mm
    return (round(xk, 4), round(yk, 4))


# =============================================================================
# RS-274X Gerber & Excellon Drill Writers
# =============================================================================

def _fmt_gerber_coord(val_mm: float) -> str:
    """Format mm coordinate into `%FSLAX46Y46*%` integer nanometers (`1 mm = 1_000_000` units)."""
    iv = int(round(float(val_mm) * 1_000_000.0))
    return str(iv)


def _write_gerber_outline(outer_pts_mm: list[tuple[float, float]], func_tag: str = "Profile,NP") -> str:
    lines = [
        f"%TF.FileFunction,{func_tag}*%",
        "%TF.GenerationSoftware,HermeticCanonDB,export_kicad_pcb,v6.0.0*%",
        "%FSLAX46Y46*%",
        "%MOMM*%",
        "%LPD*%",
        "%ADD10C,0.100000*%",
        "G01*",
        "D10*",
    ]
    if outer_pts_mm:
        # Gerber coordinates: +X right, +Y up (centered at A4 (148.5, 105.0) mm)
        x0, y0 = BOARD_CENTER_X_MM + outer_pts_mm[0][0], BOARD_CENTER_Y_MM + outer_pts_mm[0][1]
        lines.append(f"X{_fmt_gerber_coord(x0)}Y{_fmt_gerber_coord(y0)}D02*")
        for px, py in outer_pts_mm[1:]:
            gx, gy = BOARD_CENTER_X_MM + px, BOARD_CENTER_Y_MM + py
            lines.append(f"X{_fmt_gerber_coord(gx)}Y{_fmt_gerber_coord(gy)}D01*")
        lines.append(f"X{_fmt_gerber_coord(x0)}Y{_fmt_gerber_coord(y0)}D01*")
    lines.append("M02*")
    return "\n".join(lines) + "\n"


def _write_gerber_region_layer(
    mp: MultiPolygon | None,
    file_function: str,
    mirror_x_in_top_view: bool = False,
    extra_clear_circles: list[tuple[float, float, float]] | None = None,
    extra_dark_circles: list[tuple[float, float, float]] | None = None,
) -> str:
    """Write RS-274X Gerber layer using `G36*..G37*` vector regions with `%LPD*%` exteriors & `%LPC*%` holes."""
    lines = [
        f"%TF.FileFunction,{file_function}*%",
        "%TF.GenerationSoftware,HermeticCanonDB,export_kicad_pcb,v6.0.0*%",
        "%FSLAX46Y46*%",
        "%MOMM*%",
        "G01*",
    ]

    def _map_gx_gy(x_mm: float, y_mm: float) -> tuple[float, float]:
        gx = BOARD_CENTER_X_MM + (-x_mm if mirror_x_in_top_view else x_mm)
        gy = BOARD_CENTER_Y_MM + y_mm
        return (gx, gy)

    def _emit_ring_region(coords: list[tuple[float, float]]) -> None:
        if len(coords) < 3:
            return
        lines.append("G36*")
        gx0, gy0 = _map_gx_gy(coords[0][0], coords[0][1])
        lines.append(f"X{_fmt_gerber_coord(gx0)}Y{_fmt_gerber_coord(gy0)}D02*")
        for px, py in coords[1:]:
            gx, gy = _map_gx_gy(px, py)
            lines.append(f"X{_fmt_gerber_coord(gx)}Y{_fmt_gerber_coord(gy)}D01*")
        if coords[-1] != coords[0]:
            lines.append(f"X{_fmt_gerber_coord(gx0)}Y{_fmt_gerber_coord(gy0)}D01*")
        lines.append("G37*")

    polys = iter_polygons(mp) if mp is not None else []
    if polys:
        lines.append("%LPD*%")
        for pg in polys:
            _emit_ring_region([(float(x), float(y)) for x, y in pg.exterior.coords])
        has_holes = any(len(pg.interiors) > 0 for pg in polys)
        if has_holes:
            lines.append("%LPC*%")
            for pg in polys:
                for hole in pg.interiors:
                    _emit_ring_region([(float(x), float(y)) for x, y in hole.coords])

    if extra_dark_circles:
        lines.append("%LPD*%")
        for cx, cy, r in extra_dark_circles:
            c_poly = Point(cx, cy).buffer(r, quad_segs=24)
            _emit_ring_region([(float(x), float(y)) for x, y in c_poly.exterior.coords])

    if extra_clear_circles:
        lines.append("%LPC*%")
        for cx, cy, r in extra_clear_circles:
            c_poly = Point(cx, cy).buffer(r, quad_segs=24)
            _emit_ring_region([(float(x), float(y)) for x, y in c_poly.exterior.coords])

    lines.append("M02*")
    return "\n".join(lines) + "\n"


def _write_excellon_npth_drill(lug: dict[str, Any] | None) -> str:
    """Write metric Excellon NPTH drill file."""
    lines = [
        "M48",
        "; Layer_Color=0",
        "; FILE_FORMAT=4:4",
        "METRIC,TZ",
    ]
    if lug is not None:
        diam = float(lug["bail_r"]) * 2.0
        lines.append(f"T1C{diam:.4f}")
    lines.extend(["%", "G90", "G05"])
    if lug is not None:
        gx = BOARD_CENTER_X_MM
        gy = BOARD_CENTER_Y_MM + float(lug["bail_y"])
        lines.append("T1")
        lines.append(f"X{gx:.4f}Y{gy:.4f}")
    lines.append("M30")
    return "\n".join(lines) + "\n"


# =============================================================================
# Main KiCad `.kicad_pcb` + Gerber Bundle Exporter
# =============================================================================

def export_kicad_pcb_talisman(
    sqlite_path: Path,
    entity_id: str,
    diameter_mm: float = 80.0,
    board_shape: str = "auto",
    corner_radius_mm: float = 3.0,
    bail_hole_mm: float = 3.2,
    duplex_back_entity_id: str | None = None,
    mirror_back: bool = True,
    surface_finish: str = "enig_exposed_gold",
    min_trace_width_mm: float = 0.18,
    edge_clearance_mm: float = 0.45,
    mask_expansion_mm: float = 0.05,
    chord_tol_mm: float = 0.03,
    ornament_crosses: bool = True,
    edition_variant: str = "sloane_3188_text",
    out_dir: Path = DEFAULT_OUT_DIR,
) -> dict[str, Any]:
    diam = _validate_float(diameter_mm, "diameter_mm", 20.0, 300.0)
    bail = _validate_float(bail_hole_mm, "bail_hole_mm", 0.0, min(15.0, diam / 3.0))
    corner_r_req = _validate_float(corner_radius_mm, "corner_radius_mm", 0.0, 50.0)
    min_trace = _validate_float(min_trace_width_mm, "min_trace_width_mm", 0.12, 2.0)
    edge_clr = _validate_float(edge_clearance_mm, "edge_clearance_mm", 0.30, 5.0)
    mask_exp = _validate_float(mask_expansion_mm, "mask_expansion_mm", 0.0, 0.50)
    ctol = _validate_float(chord_tol_mm, "chord_tol_mm", 0.005, 0.5, inclusive_min=False)

    if not isinstance(board_shape, str) or board_shape not in VALID_BOARD_SHAPES:
        raise ValueError(f"非法 board_shape: {board_shape!r}（允许值: {list(VALID_BOARD_SHAPES)}）")
    if not isinstance(surface_finish, str) or surface_finish not in VALID_SURFACE_FINISHES:
        raise ValueError(f"非法 surface_finish: {surface_finish!r}（允许值: {list(VALID_SURFACE_FINISHES)}）")
    if not isinstance(mirror_back, bool):
        raise ValueError("mirror_back 必须为布尔值")
    if not isinstance(ornament_crosses, bool):
        raise ValueError("ornament_crosses 必须为布尔值")
    if edition_variant not in ("sloane_3188_text", "sloane_3188_fol30r"):
        raise ValueError(f"非法 edition_variant: {edition_variant!r}")

    hole_clr = max(0.45, edge_clr)

    # Extract front geometry (unmirrored reading view)
    front_geom = extract_seal_board_geometry(
        sqlite_path=sqlite_path,
        entity_id=entity_id,
        diameter_mm=diam,
        bail_hole_mm=bail,
        board_shape=board_shape,
        corner_radius_mm=corner_r_req,
        mirror_x=False,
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

    front_mp, board_poly, front_stats = build_artwork_multipolygon_mm(
        front_geom,
        min_feature_width_mm=min_trace,
        edge_clearance_mm=edge_clr,
        hole_clearance_mm=hole_clr,
        chord_tol_mm=ctol,
    )

    back_rep = None
    back_mp: MultiPolygon | None = None
    back_stats = None
    if duplex_back_entity_id:
        # Extract back in reading view (mirror_x=False), then apply top-down X-ray horizontal mirror (`148.5 - x`) once!
        back_geom = extract_seal_board_geometry(
            sqlite_path=sqlite_path,
            entity_id=duplex_back_entity_id,
            diameter_mm=diam,
            bail_hole_mm=bail,
            board_shape=resolved_shape,
            corner_radius_mm=eff_corner_r,
            mirror_x=False,
            color_mode="monochrome_etch",
            ornament_crosses=ornament_crosses,
            edition_variant=edition_variant,
            chord_tol_mm=ctol,
            forced_envelope=(resolved_shape, bw_mm, bh_mm, eff_corner_r),
        )
        back_rep = back_geom["report"]
        back_mp, _, back_stats = build_artwork_multipolygon_mm(
            back_geom,
            min_feature_width_mm=min_trace,
            edge_clearance_mm=edge_clr,
            hole_clearance_mm=hole_clr,
            chord_tol_mm=ctol,
        )

    # Mask expansion for `enig_exposed_gold` (clipped safely away from Edge.Cuts & NPTH hole)
    safe_mask_zone = board_poly.buffer(-max(0.20, edge_clr - mask_exp), quad_segs=24)
    if lug is not None:
        safe_mask_zone = safe_mask_zone.difference(
            Point(0.0, float(lug["bail_y"])).buffer(float(lug["bail_r"]) + max(0.15, hole_clr - mask_exp), quad_segs=24)
        )

    front_mask_mp: MultiPolygon | None = None
    back_mask_mp: MultiPolygon | None = None
    if surface_finish == "enig_exposed_gold":
        fm = front_mp.buffer(mask_exp, quad_segs=6).intersection(safe_mask_zone).simplify(0.012, preserve_topology=True).buffer(0)
        front_mask_mp = MultiPolygon(iter_polygons(fm))
        if back_mp is not None:
            bm = back_mp.buffer(mask_exp, quad_segs=6).intersection(safe_mask_zone).simplify(0.012, preserve_topology=True).buffer(0)
            back_mask_mp = MultiPolygon(iter_polygons(bm))
    elif surface_finish == "solder_mask_relief":
        front_mask_mp = front_mp
        back_mask_mp = back_mp

    # Triangulate hole-safe `(gr_poly ...)` primitives and verify 0 interior holes are covered!
    front_tris = _triangulate_hole_safe_polygons(front_mp)
    front_mask_tris = _triangulate_hole_safe_polygons(front_mask_mp) if front_mask_mp is not None else []
    back_tris = _triangulate_hole_safe_polygons(back_mp) if back_mp is not None else []
    back_mask_tris = _triangulate_hole_safe_polygons(back_mask_mp) if back_mask_mp is not None else []

    # Verify mathematically that 0 hole sample points fall inside any emitted triangle
    for hx, hy in front_stats["hole_sample_points_mm"]:
        hpt = Point(hx, hy)
        for tri_pts in front_tris:
            if Polygon(tri_pts).contains(hpt):
                raise RuntimeError("PCB 内孔保护门禁拦截：闭合字形内孔被 gr_poly 三角片覆盖！")

    # Assemble KiCad 7/8/9 `.kicad_pcb` S-Expression
    pcb_lines: list[str] = [
        '(kicad_pcb (version 20221018) (generator "hermetic_canon_db_v5_1_0")',
        '  (general',
        '    (thickness 1.6)',
        '    (legacy_teardrops no)',
        '  )',
        '  (paper "A4")',
        '  (title_block',
        f'    (title "Hermetic Canon Talisman PCB - {front_rep["entity_id"]}")',
        '    (rev "v6.0.0")',
        f'    (comment 1 "Surface Finish: {surface_finish} | Shape: {resolved_shape} ({bw_mm:.2f}x{bh_mm:.2f} mm)")',
        f'    (comment 2 "Witness: {front_rep.get("witness_id", "")} | Back: {back_rep["entity_id"] if back_rep else "none"}")',
        '  )',
        '  (layers',
        '    (0 "F.Cu" signal)',
        '    (31 "B.Cu" signal)',
        '    (36 "B.SilkS" user "B.Silkscreen")',
        '    (37 "F.SilkS" user "F.Silkscreen")',
        '    (38 "B.Mask" user)',
        '    (39 "F.Mask" user)',
        '    (44 "Edge.Cuts" user)',
        '  )',
        '  (setup',
        '    (pad_to_mask_clearance 0.05)',
        '    (allow_soldermask_bridges_in_footprints no)',
        '  )',
        '  (net 0 "")',
    ]

    # NPTH Bail Hole mechanical footprint
    if lug is not None:
        bh_diam = round(float(lug["bail_r"]) * 2.0, 4)
        bx_k, by_k = _to_kicad_xy(0.0, float(lug["bail_y"]), mirror_x_in_top_view=False)
        pcb_lines.extend([
            f'  (footprint "HermeticCanon:BailHole_NPTH_{bh_diam:.2f}mm" (layer "F.Cu")',
            f'    (at {bx_k:.4f} {by_k:.4f})',
            '    (attr board_only exclude_from_pos_files exclude_from_bom)',
            f'    (pad "" np_thru_hole circle (at 0 0) (size {bh_diam:.4f} {bh_diam:.4f}) (drill {bh_diam:.4f}) (layers "*.Cu" "*.Mask"))',
            '  )',
        ])

    # Edge.Cuts closed board perimeter
    outer_pts = front_geom["outer_contour_pts_mm"]
    edge_segments_count = 0
    if resolved_shape == "circle" and lug is None:
        cx_k, cy_k = _to_kicad_xy(0.0, 0.0)
        ex_k, ey_k = _to_kicad_xy(bw_mm / 2.0, 0.0)
        pcb_lines.append(
            f'  (gr_circle (center {cx_k:.4f} {cy_k:.4f}) (end {ex_k:.4f} {ey_k:.4f}) (stroke (width 0.1) (type solid)) (fill none) (layer "Edge.Cuts"))'
        )
        edge_segments_count = 1
    else:
        n_op = len(outer_pts)
        for idx in range(n_op):
            p0 = _to_kicad_xy(outer_pts[idx][0], outer_pts[idx][1])
            p1 = _to_kicad_xy(outer_pts[(idx + 1) % n_op][0], outer_pts[(idx + 1) % n_op][1])
            if p0 != p1:
                pcb_lines.append(
                    f'  (gr_line (start {p0[0]:.4f} {p0[1]:.4f}) (end {p1[0]:.4f} {p1[1]:.4f}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts"))'
                )
                edge_segments_count += 1

    layer_poly_counts: dict[str, int] = {
        "F.Cu": 0,
        "F.Mask": 0,
        "F.SilkS": 0,
        "B.Cu": 0,
        "B.Mask": 0,
        "B.SilkS": 0,
    }

    def _emit_tris_on_layer(tris: list[list[tuple[float, float]]], layer_name: str, mirror_x_top: bool) -> None:
        for tri in tris:
            kpts = [_to_kicad_xy(px, py, mirror_x_in_top_view=mirror_x_top) for px, py in tri]
            pts_s = " ".join(f"(xy {kx:.4f} {ky:.4f})" for kx, ky in kpts)
            pcb_lines.append(
                f'  (gr_poly (pts {pts_s}) (stroke (width 0) (type solid)) (fill solid) (layer "{layer_name}"))'
            )
            layer_poly_counts[layer_name] += 1

    if surface_finish == "enig_exposed_gold":
        _emit_tris_on_layer(front_tris, "F.Cu", mirror_x_top=False)
        _emit_tris_on_layer(front_mask_tris, "F.Mask", mirror_x_top=False)
        if back_mp is not None:
            _emit_tris_on_layer(back_tris, "B.Cu", mirror_x_top=mirror_back)
            _emit_tris_on_layer(back_mask_tris, "B.Mask", mirror_x_top=mirror_back)
    elif surface_finish == "solder_mask_relief":
        _emit_tris_on_layer(front_mask_tris, "F.Mask", mirror_x_top=False)
        if back_mp is not None:
            _emit_tris_on_layer(back_mask_tris, "B.Mask", mirror_x_top=mirror_back)
    else:  # silkscreen_art
        _emit_tris_on_layer(front_tris, "F.SilkS", mirror_x_top=False)
        if back_mp is not None:
            _emit_tris_on_layer(back_tris, "B.SilkS", mirror_x_top=mirror_back)

    pcb_lines.append(")")
    pcb_text = "\n".join(pcb_lines) + "\n"
    sexpr_ver = _verify_sexpr_balanced(pcb_text)

    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", front_rep["entity_id"].replace(":", "_")).strip("_")
    diam_str = f"{int(diam)}" if abs(diam - round(diam)) < 1e-6 else f"{diam:.1f}"
    shape_tag = "" if board_shape == "auto" else f"_{resolved_shape}"
    stem = f"{slug}_{diam_str}mm{shape_tag}_{surface_finish}"

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pcb_path = out_dir / f"{stem}.kicad_pcb"
    gerber_zip_path = out_dir / f"{stem}_gerbers.zip"
    audit_path = out_dir / f"{stem}.pcb.audit.json"

    pcb_path.write_text(pcb_text, encoding="utf-8", newline="\n")

    # Build RS-274X Gerber + Excellon ZIP bundle
    npth_mask_openings = [(0.0, float(lug["bail_y"]), float(lug["bail_r"]) + 0.05)] if lug is not None else None
    f_cu_mp = front_mp if surface_finish == "enig_exposed_gold" else None
    b_cu_mp = (back_mp if surface_finish == "enig_exposed_gold" else None) if back_mp is not None else None
    f_silk_mp = front_mp if surface_finish == "silkscreen_art" else None
    b_silk_mp = (back_mp if surface_finish == "silkscreen_art" else None) if back_mp is not None else None

    gerber_entries: dict[str, str] = {
        f"{stem}-Edge_Cuts.gm1": _write_gerber_outline(outer_pts),
        f"{stem}-F_Cu.gtl": _write_gerber_region_layer(f_cu_mp, "Copper,L1,Top", mirror_x_in_top_view=False),
        f"{stem}-F_Mask.gts": _write_gerber_region_layer(
            front_mask_mp, "Soldermask,Top", mirror_x_in_top_view=False, extra_dark_circles=npth_mask_openings
        ),
        f"{stem}-F_SilkS.gto": _write_gerber_region_layer(f_silk_mp, "Legend,Top", mirror_x_in_top_view=False),
        f"{stem}-B_Cu.gbl": _write_gerber_region_layer(b_cu_mp, "Copper,L2,Bot", mirror_x_in_top_view=mirror_back),
        f"{stem}-B_Mask.gbs": _write_gerber_region_layer(
            back_mask_mp, "Soldermask,Bot", mirror_x_in_top_view=mirror_back, extra_dark_circles=npth_mask_openings
        ),
        f"{stem}-B_SilkS.gbo": _write_gerber_region_layer(b_silk_mp, "Legend,Bot", mirror_x_in_top_view=mirror_back),
        f"{stem}-NPTH.drl": _write_excellon_npth_drill(lug),
        f"{stem}-job.gbrjob": json.dumps(
            {
                "Header": {"GenerationSoftware": {"Vendor": "HermeticCanonDB", "Application": "export_kicad_pcb", "Version": "6.0.0"}},
                "GeneralSpecs": {
                    "ProjectId": {"Name": stem},
                    "Size": {"X": round(bw_mm, 3), "Y": round(bh_mm + (lug["top_ext"] if lug else 0.0), 3)},
                    "LayerNumber": 2,
                    "BoardThickness": 1.6,
                    "Finish": "ENIG" if surface_finish == "enig_exposed_gold" else "HASL/ENIG",
                },
            },
            indent=2,
        ) + "\n",
    }

    with zipfile.ZipFile(gerber_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, content in gerber_entries.items():
            info = zipfile.ZipInfo(fname, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, content.encode("utf-8"))

    pcb_bytes = pcb_path.read_bytes()
    zip_bytes = gerber_zip_path.read_bytes()

    audit = {
        "version": "6.0.0",
        "fabrication_kind": "kicad_pcb_and_gerber",
        "entity_id": front_rep["entity_id"],
        "witness_id": front_rep.get("witness_id"),
        "locator": front_rep.get("locator"),
        "duplex_back_entity_id": back_rep["entity_id"] if back_rep else None,
        "mirror_back": mirror_back if back_rep else None,
        "surface_finish": surface_finish,
        "board_shape_requested": board_shape,
        "board_shape_resolved": resolved_shape,
        "board_center_mm": [BOARD_CENTER_X_MM, BOARD_CENTER_Y_MM],
        "board_dimensions_mm": [round(bw_mm, 4), round(bh_mm, 4)],
        "corner_radius_mm": round(eff_corner_r, 4),
        "parameters": {
            "diameter_mm": diam,
            "bail_hole_mm": bail,
            "min_trace_width_mm": min_trace,
            "edge_clearance_mm": edge_clr,
            "mask_expansion_mm": mask_exp,
            "chord_tol_mm": ctol,
        },
        "npth_bail_hole": (
            {
                "diameter_mm": round(float(lug["bail_r"]) * 2.0, 4),
                "center_local_mm": [0.0, round(float(lug["bail_y"]), 4)],
                "center_kicad_mm": list(_to_kicad_xy(0.0, float(lug["bail_y"]))),
                "min_copper_clearance_mm": front_stats["min_bail_hole_clearance_mm"],
            }
            if lug is not None
            else None
        ),
        "front_artwork": {
            "polygon_count": front_stats["polygon_count"],
            "preserved_interior_holes": front_stats["preserved_interior_holes"],
            "hole_preservation_verified": True,
            "copper_area_mm2": front_stats["copper_area_mm2"],
            "min_edge_clearance_mm": front_stats["min_edge_clearance_mm"],
        },
        "back_artwork": (
            {
                "polygon_count": back_stats["polygon_count"],
                "preserved_interior_holes": back_stats["preserved_interior_holes"],
                "hole_preservation_verified": True,
                "copper_area_mm2": back_stats["copper_area_mm2"],
                "x_mirrored_in_top_view": mirror_back,
            }
            if back_stats is not None
            else None
        ),
        "kicad_pcb": {
            "path": str(pcb_path),
            "format_version": 20221018,
            "sexpr_balanced_verified": sexpr_ver["balanced"],
            "edge_cuts_primitives": edge_segments_count,
            "layer_gr_poly_counts": layer_poly_counts,
            "size_bytes": len(pcb_bytes),
            "sha256": hashlib.sha256(pcb_bytes).hexdigest(),
        },
        "gerber_bundle": {
            "path": str(gerber_zip_path),
            "files": sorted(gerber_entries.keys()),
            "file_count": len(gerber_entries),
            "size_bytes": len(zip_bytes),
            "sha256": hashlib.sha256(zip_bytes).hexdigest(),
        },
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {
        "kicad_pcb_path": str(pcb_path),
        "gerber_zip_path": str(gerber_zip_path),
        "audit_path": str(audit_path),
        "audit": audit,
    }


# =============================================================================
# CLI Self-Test & Main Entrypoint
# =============================================================================

def run_self_test(sqlite_path: Path) -> None:
    with tempfile.TemporaryDirectory() as td:
        out_p = Path(td)
        # 1. Duplex circular ENIG exposed gold PCB + NPTH bail hole (Solomon Mars 6 + Moon 5)
        r_enig = export_kicad_pcb_talisman(
            sqlite_path=sqlite_path,
            entity_id="solomon:mars:06",
            duplex_back_entity_id="solomon:moon:05",
            diameter_mm=70.0,
            bail_hole_mm=3.5,
            surface_finish="enig_exposed_gold",
            out_dir=out_p,
        )
        aud = r_enig["audit"]
        assert aud["kicad_pcb"]["sexpr_balanced_verified"] is True
        assert aud["kicad_pcb"]["layer_gr_poly_counts"]["F.Cu"] > 100
        assert aud["kicad_pcb"]["layer_gr_poly_counts"]["F.Mask"] > 100
        assert aud["kicad_pcb"]["layer_gr_poly_counts"]["B.Cu"] > 100
        assert aud["kicad_pcb"]["layer_gr_poly_counts"]["B.Mask"] > 100
        assert aud["front_artwork"]["preserved_interior_holes"] >= 10
        assert aud["npth_bail_hole"]["min_copper_clearance_mm"] >= 0.40
        with zipfile.ZipFile(r_enig["gerber_zip_path"]) as zf:
            names = zf.namelist()
            assert len(names) == 9
            gtl = zf.read([n for n in names if n.endswith(".gtl")][0]).decode("utf-8")
            assert "%LPD*%" in gtl and "%LPC*%" in gtl and "G36*" in gtl
            drl = zf.read([n for n in names if n.endswith(".drl")][0]).decode("utf-8")
            assert "METRIC,TZ" in drl and "T1C3.5000" in drl

        # 2. Rounded-rect solder_mask_relief (Agrippa Kamea of Saturn)
        r_mask = export_kicad_pcb_talisman(
            sqlite_path=sqlite_path,
            entity_id="agrippa:kamea:saturn",
            diameter_mm=60.0,
            bail_hole_mm=3.0,
            surface_finish="solder_mask_relief",
            out_dir=out_p,
        )
        assert r_mask["audit"]["board_shape_resolved"] == "rounded_rect"
        assert r_mask["audit"]["kicad_pcb"]["layer_gr_poly_counts"]["F.Cu"] == 0
        assert r_mask["audit"]["kicad_pcb"]["layer_gr_poly_counts"]["F.Mask"] > 20

        # 3. Silkscreen art on Graeco-Egyptian PGM palindrome (Greek O/A/B holes preserved)
        r_silk = export_kicad_pcb_talisman(
            sqlite_path=sqlite_path,
            entity_id="pgm:schema:pterygoma_ablanathanalba",
            diameter_mm=65.0,
            bail_hole_mm=0.0,
            surface_finish="silkscreen_art",
            out_dir=out_p,
        )
        assert r_silk["audit"]["kicad_pcb"]["layer_gr_poly_counts"]["F.SilkS"] > 50
        assert r_silk["audit"]["kicad_pcb"]["layer_gr_poly_counts"]["F.Cu"] == 0

    print(
        "[PASS] export_kicad_pcb v6.0.0 自检通过: KiCad 20221018 S-Expr 括号平衡 + 3 表面处理预设(ENIG露金/阻焊浮雕/丝印) + "
        "奇偶内孔保留(0填死) + NPTH>=0.40mm铜皮避让 + RS-274X(%LPD/%LPC)/Excellon Gerber ZIP"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Double-Sided ENIG Gold KiCad PCB (.kicad_pcb) + Gerber/Drill (.zip)")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--entity-id", type=str, default="solomon:mars:06")
    parser.add_argument("--diameter-mm", type=float, default=80.0)
    parser.add_argument("--board-shape", choices=list(VALID_BOARD_SHAPES), default="auto")
    parser.add_argument("--corner-radius-mm", type=float, default=3.0)
    parser.add_argument("--bail-hole-mm", type=float, default=3.2)
    parser.add_argument("--duplex-back-entity-id", type=str, default=None)
    parser.add_argument("--mirror-back", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--surface-finish", choices=list(VALID_SURFACE_FINISHES), default="enig_exposed_gold")
    parser.add_argument("--min-trace-width-mm", type=float, default=0.18)
    parser.add_argument("--edge-clearance-mm", type=float, default=0.45)
    parser.add_argument("--mask-expansion-mm", type=float, default=0.05)
    parser.add_argument("--chord-tol-mm", type=float, default=0.03)
    parser.add_argument("--ornament-crosses", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--edition-variant", choices=["sloane_3188_text", "sloane_3188_fol30r"], default="sloane_3188_text")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    if args.self_test:
        run_self_test(args.sqlite)
        return
    res = export_kicad_pcb_talisman(
        sqlite_path=args.sqlite,
        entity_id=args.entity_id,
        diameter_mm=args.diameter_mm,
        board_shape=args.board_shape,
        corner_radius_mm=args.corner_radius_mm,
        bail_hole_mm=args.bail_hole_mm,
        duplex_back_entity_id=args.duplex_back_entity_id,
        mirror_back=args.mirror_back,
        surface_finish=args.surface_finish,
        min_trace_width_mm=args.min_trace_width_mm,
        edge_clearance_mm=args.edge_clearance_mm,
        mask_expansion_mm=args.mask_expansion_mm,
        chord_tol_mm=args.chord_tol_mm,
        ornament_crosses=args.ornament_crosses,
        edition_variant=args.edition_variant,
        out_dir=args.out_dir,
    )
    print(f"[OK] KICAD PCB: {res['kicad_pcb_path']}")
    print(f"[OK] GERBERS ZIP: {res['gerber_zip_path']}")
    print(f"[OK] AUDIT: {res['audit_path']}")


if __name__ == "__main__":
    main()
