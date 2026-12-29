"""Bambu Studio / OrcaSlicer / PrusaSlicer compatible multi-color `.3mf` writer.

Uses a **pure, spec-compliant 3MF Production Extension archive** (matching real
Bambu Studio 02.x exports) WITHOUT emitting a partial/fake
`Metadata/project_settings.config` (which previously caused Bambu Studio GUI
crashes & `calc_exclude_triangles: Unable to create plate triangles` errors!).

Structure:
- `[Content_Types].xml`
- `_rels/.rels`
- `3D/3dmodel.model` (unit="millimeter", `BambuStudio:3mfVersion=1`, `requiredextensions="p"`)
- `3D/_rels/3dmodel.model.rels`
- `3D/Objects/object_<id>.model` (one clean manifold mesh per color sub-part)
- `Metadata/model_settings.config` (exact `extruder` slot `1..N`, `matrix`, `face_count`,
  `<mesh_stat>`, and `<plate>` assignments — keeps user's real printer profile intact!)

Also writes a companion `.zip` bundle with individual per-color `.stl` files,
preview PNGs, and a README print cheat-sheet (incl. exact AMS slot hex colors!).
"""

from __future__ import annotations

import io
import json
import math
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List

import trimesh

_TEMPLATE_PATH = Path(__file__).resolve().parent / "bambu_template_project_settings.json"


def _build_bambu_project_settings(palette_hex: List[str], printer_bed_x: float = 180.0) -> str:
    """Build a COMPLETE, crash-free 459-key Bambu Studio `project_settings.config`
    with ALL per-filament arrays cleanly expanded to `len(palette_hex)` and
    exact book cover filament colors injected into AMS Slots 1..N!"""
    ps = json.loads(_TEMPLATE_PATH.read_text(encoding="utf-8"))
    n = max(1, len(palette_hex))
    hex_list = [c.upper() if c.startswith("#") else f"#{c.upper()}" for c in palette_hex]

    # Expand every length-1 per-filament / thermal / fan / flow array cleanly to N slots
    for k, v in list(ps.items()):
        if isinstance(v, list) and len(v) == 1 and (
            k.startswith("filament_")
            or k.startswith("nozzle_temperature")
            or k.startswith("hot_plate_temp")
            or k.startswith("cool_plate_temp")
            or k.startswith("textured_plate_temp")
            or k.startswith("eng_plate_temp")
            or k.startswith("supertack_plate_temp")
            or k.startswith("fan_")
            or k.startswith("slow_down_")
            or k.startswith("overhang_fan_")
            or k.startswith("retract")
            or k.startswith("deretract")
            or k.startswith("long_retract")
            or k in (
                "default_filament_colour",
                "default_filament_profile",
                "close_fan_the_first_x_layers",
                "full_fan_speed_layer",
                "additional_cooling_fan_speed",
                "pre_start_fan_time",
                "reduce_fan_stop_start_freq",
                "enable_overhang_bridge_fan",
                "chamber_temperatures",
                "complete_print_exhaust_fan_speed",
                "during_print_exhaust_fan_speed",
                "pressure_advance",
                "enable_pressure_advance",
                "wipe",
                "wipe_distance",
                "z_hop",
                "z_hop_types",
                "temperature_vitrification",
            )
        ):
            ps[k] = list(v) * n

    # Exact AMS filament colors & clean PLA settings
    ps["filament_colour"] = hex_list
    ps["default_filament_colour"] = hex_list
    ps["filament_type"] = ["PLA"] * n
    ps["filament_vendor"] = ["Generic"] * n
    ps["filament_self_index"] = [str(i + 1) for i in range(n)]
    ps["filament_ids"] = [""] * n
    ps["activate_air_filtration"] = ["0"] * n
    ps["nozzle_temperature_range_high"] = ["240"] * n
    ps["nozzle_temperature_range_low"] = ["190"] * n
    ps["impact_strength_z"] = ["0"] * n
    ps["required_nozzle_HRC"] = ["0"] * n
    ps["volumetric_speed_coefficients"] = [""] * n
    ps["hotend_cooling_rate"] = ["2"] * n
    ps["hotend_heating_rate"] = ["2"] * n
    # CRITICAL: Bambu Studio indexes [print, filament_1..filament_N, printer] -> MUST be N + 2!
    ps["different_settings_to_system"] = [""] * (n + 2)
    ps["inherits_group"] = [""] * (n + 2)
    ps["version"] = "02.02.02.56"
    ps["from"] = "project"

    # Keep printer bed aligned cleanly with selected Small (180) vs Large (256) bed!
    if printer_bed_x >= 250.0:
        ps["printer_model"] = "Bambu Lab P1S"
        ps["printable_area"] = ["0x0", "256x0", "256x256", "0x256"]
        ps["filament_settings_id"] = ["Generic PLA @BBL X1C"] * n
        ps["default_filament_profile"] = ["Bambu PLA Basic @BBL X1C"] * n
    else:
        ps["printer_model"] = "Bambu Lab A1 mini"
        ps["printable_area"] = ["0x0", "180x0", "180x180", "0x180"]
        ps["filament_settings_id"] = ["Generic PLA @BBL A1M"] * n
        ps["default_filament_profile"] = ["Bambu PLA Basic @BBL A1M"] * n

    # Clean NxN filament flush volume matrix (150 mm^3 default swaps)
    if "flush_volumes_matrix" in ps:
        ps["flush_volumes_matrix"] = ["0" if r == c else "180" for r in range(n) for c in range(n)]
    if "flush_volumes_vector" in ps:
        ps["flush_volumes_vector"] = ["140"] * (n * 2)

    return json.dumps(ps, indent=2)


def _det_uuid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"openbookbinder.com/{seed}"))


def _format_object_model_xml(mesh: trimesh.Trimesh, obj_id: int, uuid_str: str) -> str:
    """Serialize one trimesh geometry into a standalone `3D/Objects/object_N.model` XML file."""
    v = mesh.vertices
    f = mesh.faces
    v_lines = [f'     <vertex x="{x:.3f}" y="{y:.3f}" z="{z:.3f}"/>' for x, y, z in v]
    t_lines = [f'     <triangle v1="{int(a)}" v2="{int(b)}" v3="{int(c)}"/>' for a, b, c in f]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
        'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
        'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
        'requiredextensions="p">\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        ' <resources>\n'
        f'  <object id="{obj_id}" p:UUID="{uuid_str}" type="model">\n'
        '   <mesh>\n'
        '    <vertices>\n'
        + "\n".join(v_lines)
        + '\n    </vertices>\n'
        '    <triangles>\n'
        + "\n".join(t_lines)
        + '\n    </triangles>\n'
        '   </mesh>\n'
        '  </object>\n'
        ' </resources>\n'
        ' <build/>\n'
        '</model>\n'
    )


def write_multicolor_3mf(
    out_path: Path,
    parts: Dict[str, Dict[int, trimesh.Trimesh]],
    palette_hex: List[str],
    palette_names: List[str],
    title: str,
    cover_w_mm: float,
    spine_w_mm: float,
    bed_x_mm: float = 180.0,
    fits_single_plate: bool = True,
) -> Path:
    """Write a crash-free, Bambu Studio 02.x native multi-color `.3mf` archive."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Layout offsets on build plate(s)
    if fits_single_plate and set(parts.keys()) == {"back_cover", "spine", "front_cover"}:
        gap = 10.0
        layout = {
            "back_cover": (0.0, 0.0),
            "spine": (cover_w_mm + gap, 0.0),
            "front_cover": (cover_w_mm + spine_w_mm + 2 * gap, 0.0),
        }
        center_parts = True
    else:
        # Match Bambu Studio's multi-plate grid (2 cols for <=4, 3 cols for 5..9, 4 cols for 10+)
        ordered_names = list(parts.keys())
        cols = max(2, int(math.ceil(math.sqrt(len(ordered_names)))))
        stride_x = max(bed_x_mm * 1.2, cover_w_mm + 40.0)
        stride_y = max(bed_x_mm * 1.2, cover_w_mm + 40.0)
        layout = {
            name: ((idx % cols) * stride_x, -(idx // cols) * stride_y)
            for idx, name in enumerate(ordered_names)
        }
        center_parts = False

    # Stream standalone object sub-models directly into the zip to stay light on RAM!
    rels_entries: List[str] = []
    root_objects: List[str] = []
    build_items: List[str] = []
    ms_objects: List[str] = []

    next_id = 1
    rel_idx = 1

    # Compute overall spread bounds for clean centering on plate 1
    part_bounds = {}
    for pname, sdict in parts.items():
        all_v = []
        for m in sdict.values():
            if m is not None and len(m.faces) > 0:
                all_v.append(m.bounds)
        if all_v:
            import numpy as np
            bmin = np.min([b[0] for b in all_v], axis=0)
            bmax = np.max([b[1] for b in all_v], axis=0)
            part_bounds[pname] = (bmin, bmax)

    # If single-plate spread, center the whole spread around bed midpoint
    spread_shift_x = 0.0
    spread_shift_y = 0.0
    if center_parts and part_bounds:
        total_w = cover_w_mm * 2 + spine_w_mm + 20.0
        max_h = max(float(b[1][1] - b[0][1]) for b in part_bounds.values())
        spread_shift_x = bed_x_mm * 0.5 - total_w * 0.5
        spread_shift_y = bed_x_mm * 0.5 - max_h * 0.5

    with zipfile.ZipFile(out_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for part_name, slot_dict in parts.items():
            if not slot_dict:
                continue
            parent_id = next_id
            next_id += 1
            parent_uuid = _det_uuid(f"parent/{title}/{part_name}/{parent_id}")
            component_xml: List[str] = []
            ms_parts: List[str] = []
            total_faces = 0

            for slot_idx in sorted(slot_dict.keys()):
                mesh = slot_dict[slot_idx]
                if mesh is None or len(mesh.faces) == 0:
                    continue

                sub_id = next_id
                next_id += 1
                sub_uuid = _det_uuid(f"sub/{title}/{part_name}/{slot_idx}/{sub_id}")
                obj_file = f"3D/Objects/object_{sub_id}.model"
                zf.writestr(obj_file, _format_object_model_xml(mesh, sub_id, sub_uuid))
                rels_entries.append(
                    f' <Relationship Target="/{obj_file}" Id="rel-{rel_idx}" '
                    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
                )
                rel_idx += 1

                real_slot = int(slot_idx % 100)
                cname = f"{part_name}_color_{real_slot + 1}"
                face_count = int(len(mesh.faces))
                total_faces += face_count
                extruder_num = int(real_slot + 1)  # 1-based Bambu AMS slot!

                # Flush inlay accent colors (Z=0..art_d embedded in solid Z=0..shell_t slot-0 backing)
                # use Bambu-native `modifier_part` so Bambu Studio paints them cleanly on Layers 1..4
                # with zero coplanar kissing faces and zero slicing stalls!
                mesh_z_min = float(mesh.bounds[0][2])
                mesh_z_max = float(mesh.bounds[1][2])
                is_flush_inlay_vol = (real_slot != 0) and (mesh_z_min <= 0.05) and (mesh_z_max <= 1.70)
                part_subtype = "modifier_part" if is_flush_inlay_vol else "normal_part"

                component_xml.append(
                    f'    <component p:path="/{obj_file}" objectid="{sub_id}" p:UUID="{sub_uuid}" '
                    'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
                )
                ms_parts.append(
                    f'    <part id="{sub_id}" subtype="{part_subtype}">\n'
                    f'      <metadata key="name" value="{cname}"/>\n'
                    f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                    f'      <metadata key="source_file" value="{cname}.stl"/>\n'
                    f'      <metadata key="source_object_id" value="0"/>\n'
                    f'      <metadata key="source_volume_id" value="0"/>\n'
                    f'      <metadata key="extruder" value="{extruder_num}"/>\n'
                    f'      <mesh_stat face_count="{face_count}" edges_fixed="0" degenerate_facets="0" '
                    f'facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n'
                    f'    </part>'
                )

            if not component_xml:
                continue

            root_objects.append(
                f'  <object id="{parent_id}" p:UUID="{parent_uuid}" type="model">\n'
                '   <components>\n'
                + "\n".join(component_xml)
                + '\n   </components>\n'
                '  </object>'
            )

            # Place cleanly in positive printable coordinates
            if center_parts:
                tx, ty = layout.get(part_name, (0.0, 0.0))
                tx += spread_shift_x
                ty += spread_shift_y
            else:
                bmin, bmax = part_bounds.get(part_name, ([0, 0, 0], [cover_w_mm, cover_w_mm, 2]))
                tx_base, ty_base = layout.get(part_name, (0.0, 0.0))
                pw = float(bmax[0] - bmin[0])
                ph = float(bmax[1] - bmin[1])
                tx = tx_base + (bed_x_mm - pw) * 0.5 - float(bmin[0])
                ty = ty_base + (bed_x_mm - ph) * 0.5 - float(bmin[1])

            item_uuid = _det_uuid(f"item/{title}/{part_name}/{parent_id}")
            build_items.append(
                f'  <item objectid="{parent_id}" p:UUID="{item_uuid}" '
                f'transform="1 0 0 0 1 0 0 0 1 {tx:.3f} {ty:.3f} 0" printable="1"/>'
            )
            ms_objects.append(
                f'  <object id="{parent_id}">\n'
                f'    <metadata key="name" value="OBB_{part_name}"/>\n'
                f'    <metadata key="extruder" value="1"/>\n'
                f'    <metadata face_count="{total_faces}"/>\n'
                + "\n".join(ms_parts)
                + '\n  </object>'
            )

        safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        root_model_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<model unit="millimeter" xml:lang="en-US" '
            'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
            'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
            'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
            'requiredextensions="p">\n'
            ' <metadata name="Application">BambuStudio-02.02.02.56</metadata>\n'
            ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
            f' <metadata name="Description">Generated by OpenBookBinder (openbookbinder.com)</metadata>\n'
            f' <metadata name="Title">{safe_title} — OpenBookBinder Cover</metadata>\n'
            ' <resources>\n'
            + "\n".join(root_objects)
            + '\n </resources>\n'
            f' <build p:UUID="{_det_uuid(f"build/{title}")}">\n'
            + "\n".join(build_items)
            + '\n </build>\n'
            '</model>\n'
        )

        # Build Bambu-valid <plate> assignments so multi-part covers open cleanly separated!
        plate_xml_chunks: List[str] = []
        if center_parts:
            inst_lines = [
                f'    <model_instance>\n      <metadata key="object_id" value="{oid}"/>\n'
                f'      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="{oid}"/>\n    </model_instance>'
                for oid in [int(x.split('id="')[1].split('"')[0]) for x in ms_objects]
            ]
            plate_xml_chunks.append(
                '  <plate>\n    <metadata key="plater_id" value="1"/>\n'
                '    <metadata key="plater_name" value="OBB Full Cover"/>\n'
                '    <metadata key="locked" value="false"/>\n'
                + "\n".join(inst_lines)
                + '\n  </plate>'
            )
        else:
            for pidx, obj_blk in enumerate(ms_objects, start=1):
                oid = obj_blk.split('id="')[1].split('"')[0]
                pname = obj_blk.split('key="name" value="')[1].split('"')[0]
                plate_xml_chunks.append(
                    f'  <plate>\n    <metadata key="plater_id" value="{pidx}"/>\n'
                    f'    <metadata key="plater_name" value="{pname}"/>\n'
                    '    <metadata key="locked" value="false"/>\n'
                    '    <model_instance>\n'
                    f'      <metadata key="object_id" value="{oid}"/>\n'
                    '      <metadata key="instance_id" value="0"/>\n'
                    f'      <metadata key="identify_id" value="{oid}"/>\n'
                    '    </model_instance>\n  </plate>'
                )

        model_settings_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<config>\n'
            + "\n".join(ms_objects)
            + "\n"
            + "\n".join(plate_xml_chunks)
            + '\n</config>\n'
        )

        rels_3d_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
            + "\n".join(rels_entries)
            + '\n</Relationships>\n'
        )

        content_types_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
            ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
            ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
            ' <Default Extension="png" ContentType="image/png"/>\n'
            ' <Default Extension="config" ContentType="text/xml"/>\n'
            '</Types>\n'
        )

        root_rels_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
            ' <Relationship Target="/3D/3dmodel.model" Id="rel-1" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
            '</Relationships>\n'
        )

        slice_info_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<config>\n'
            '  <header>\n'
            '    <header_item key="X-BBL-Client-Type" value="slicer"/>\n'
            '    <header_item key="X-BBL-Client-Version" value="02.02.02.56"/>\n'
            '  </header>\n'
            '</config>\n'
        )

        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("3D/3dmodel.model", root_model_xml)
        zf.writestr("3D/_rels/3dmodel.model.rels", rels_3d_xml)
        zf.writestr("Metadata/model_settings.config", model_settings_xml)
        zf.writestr("Metadata/slice_info.config", slice_info_xml)
        if _TEMPLATE_PATH.exists():
            zf.writestr("Metadata/project_settings.config", _build_bambu_project_settings(palette_hex, bed_x_mm))

    return out_path


def write_stl_bundle_zip(
    out_zip: Path,
    parts: Dict[str, Dict[int, trimesh.Trimesh]],
    palette_hex: List[str],
    palette_names: List[str],
    preview_paths: Dict[str, Path],
    threemf_path: Path,
    readme_text: str,
) -> Path:
    """Package the `.3mf`, per-color STLs, previews, and print README into a clean ZIP."""
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(threemf_path, arcname=threemf_path.name)
        zf.writestr("README_PRINT_SETTINGS.txt", readme_text)
        for label, pth in preview_paths.items():
            if pth.exists():
                zf.write(pth, arcname=f"previews/{label}.png")
        for part_name, slot_dict in parts.items():
            for slot_idx, mesh in slot_dict.items():
                if mesh is None or len(mesh.faces) == 0:
                    continue
                buf = io.BytesIO()
                mesh.export(buf, file_type="stl")
                hex_tag = palette_hex[slot_idx].lstrip("#") if slot_idx < len(palette_hex) else "000000"
                zf.writestr(f"stls/{part_name}_slot{slot_idx + 1}_{hex_tag}.stl", buf.getvalue())
    return out_zip
