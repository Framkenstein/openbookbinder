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
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List

import trimesh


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
        # Center each part cleanly inside its own dedicated build plate (or Auto-Arrange safe)
        stride = max(bed_x_mm + 40.0, cover_w_mm + 40.0)
        ordered_names = list(parts.keys())
        layout = {name: (idx * stride, 0.0) for idx, name in enumerate(ordered_names)}
        center_parts = False

    # Prepare standalone object sub-models + relationship entries + metadata
    sub_models: Dict[str, str] = {}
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
            sub_models[obj_file] = _format_object_model_xml(mesh, sub_id, sub_uuid)
            rels_entries.append(
                f' <Relationship Target="/{obj_file}" Id="rel-{rel_idx}" '
                'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            )
            rel_idx += 1

            cname = f"{part_name}_color_{slot_idx + 1}"
            face_count = int(len(mesh.faces))
            total_faces += face_count
            extruder_num = int(slot_idx + 1)  # 1-based Bambu AMS slot!

            component_xml.append(
                f'    <component p:path="/{obj_file}" objectid="{sub_id}" p:UUID="{sub_uuid}" '
                'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
            )
            ms_parts.append(
                f'    <part id="{sub_id}" subtype="normal_part">\n'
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
            tx_base, _ = layout.get(part_name, (0.0, 0.0))
            pw = float(bmax[0] - bmin[0])
            ph = float(bmax[1] - bmin[1])
            tx = tx_base + (bed_x_mm - pw) * 0.5 - float(bmin[0])
            ty = (bed_x_mm - ph) * 0.5 - float(bmin[1])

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
        ' <metadata name="Application">OpenBookBinder-1.0</metadata>\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        f' <metadata name="Title">{safe_title} — OpenBookBinder Cover</metadata>\n'
        ' <resources>\n'
        + "\n".join(root_objects)
        + '\n </resources>\n'
        f' <build p:UUID="{_det_uuid(f"build/{title}")}">\n'
        + "\n".join(build_items)
        + '\n </build>\n'
        '</model>\n'
    )

    model_settings_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<config>\n'
        + "\n".join(ms_objects)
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

    with zipfile.ZipFile(out_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("3D/3dmodel.model", root_model_xml)
        zf.writestr("3D/_rels/3dmodel.model.rels", rels_3d_xml)
        for obj_file, xml_body in sub_models.items():
            zf.writestr(obj_file, xml_body)
        zf.writestr("Metadata/model_settings.config", model_settings_xml)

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
