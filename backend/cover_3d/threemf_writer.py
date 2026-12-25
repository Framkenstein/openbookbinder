"""Native multi-color Bambu Studio / OrcaSlicer / PrusaSlicer `.3mf` writer.

Produces a clean, spec-compliant `.3mf` ZIP archive containing:
- `[Content_Types].xml`
- `_rels/.rels`
- `3D/3dmodel.model` (unit="millimeter", colored base materials + multi-object assemblies)
- `Metadata/model_settings.config` (Bambu Studio / OrcaSlicer native extruder slot IDs `1..N`!)
- `Metadata/project_settings.config` (filament hex color array hint!)

Plus exports a companion `.zip` bundle with individual per-color `.stl` files and
quantized artwork previews so literally ANY slicer (even older Cura/Simplify3D)
works seamlessly!
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Dict, List
from xml.etree import ElementTree as ET

import trimesh


def _format_mesh_xml(mesh: trimesh.Trimesh, obj_id: int, name: str, pid: int, pindex: int) -> str:
    """Serialize one trimesh geometry into a `<object>` XML fragment quickly."""
    v = mesh.vertices
    f = mesh.faces
    v_lines = [f'<vertex x="{x:.3f}" y="{y:.3f}" z="{z:.3f}"/>' for x, y, z in v]
    t_lines = [f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in f]
    return (
        f'<object id="{obj_id}" type="model" name="{name}" pid="{pid}" pindex="{pindex}">'
        f'<mesh><vertices>{"".join(v_lines)}</vertices><triangles>{"".join(t_lines)}</triangles></mesh>'
        f'</object>'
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
    """Write a native multi-color `.3mf` ready to drag straight into Bambu Studio."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Color materials table (pid="1")
    mat_entries = [
        f'<base name="{palette_names[i] if i < len(palette_names) else f"Color {i+1}"}" displaycolor="{c.upper()}FF"/>'
        for i, c in enumerate(palette_hex)
    ]

    # Layout offsets on build plate(s) — cleanly handles both uncut 3-part AND auto-split 6-part dovetail builds!
    if fits_single_plate and set(parts.keys()) == {"back_cover", "spine", "front_cover"}:
        gap = 10.0
        layout = {
            "back_cover": (0.0, 0.0),
            "spine": (cover_w_mm + gap, 0.0),
            "front_cover": (cover_w_mm + spine_w_mm + 2 * gap, 0.0),
        }
    else:
        stride = max(bed_x_mm + 20.0, cover_w_mm + 25.0)
        ordered_names = list(parts.keys())
        layout = {name: (idx * stride, 0.0) for idx, name in enumerate(ordered_names)}

    object_xml_chunks: List[str] = []
    build_items: List[str] = []
    ms_objects: List[str] = []

    next_id = 2  # id 1 reserved for <basematerials>

    for part_name, slot_dict in parts.items():
        if not slot_dict:
            continue
        parent_id = next_id
        next_id += 1
        child_refs: List[str] = []
        ms_parts: List[str] = []

        for slot_idx in sorted(slot_dict.keys()):
            mesh = slot_dict[slot_idx]
            if mesh is None or len(mesh.faces) == 0:
                continue
            sub_id = next_id
            next_id += 1
            cname = f"{part_name}_color_{slot_idx + 1}"
            pindex = min(slot_idx, len(palette_hex) - 1)
            object_xml_chunks.append(_format_mesh_xml(mesh, sub_id, cname, pid=1, pindex=pindex))
            child_refs.append(f'<component objectid="{sub_id}"/>')
            extruder_num = slot_idx + 1  # Bambu Studio 1-based extruder slot!
            ms_parts.append(
                f'    <part id="{sub_id}" subtype="normal_part">\n'
                f'      <metadata key="name" value="{cname}"/>\n'
                f'      <metadata key="extruder" value="{extruder_num}"/>\n'
                f'    </part>'
            )

        if not child_refs:
            continue

        # Composite parent object assembling all color regions cleanly!
        object_xml_chunks.append(
            f'<object id="{parent_id}" type="model" name="OBB_{part_name}">'
            f'<components>{"".join(child_refs)}</components>'
            f'</object>'
        )
        tx, ty = layout.get(part_name, (0.0, 0.0))
        build_items.append(
            f'<item objectid="{parent_id}" transform="1 0 0 0 1 0 0 0 1 {tx:.3f} {ty:.3f} 0"/>'
        )
        ms_objects.append(
            f'  <object id="{parent_id}">\n'
            f'    <metadata key="name" value="OBB_{part_name}"/>\n'
            f'    <metadata key="extruder" value="1"/>\n'
            + "\n".join(ms_parts)
            + "\n  </object>"
        )

    safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    model_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
        f'  <metadata name="Title">{safe_title} — OpenBookBinder Cover</metadata>\n'
        '  <metadata name="Application">OpenBookBinder (openbookbinder.com)</metadata>\n'
        '  <resources>\n'
        f'    <basematerials id="1">{"".join(mat_entries)}</basematerials>\n'
        + "\n".join(object_xml_chunks)
        + "\n  </resources>\n"
        '  <build>\n    '
        + "\n    ".join(build_items)
        + "\n  </build>\n"
        '</model>\n'
    )

    model_settings_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<config>\n'
        + "\n".join(ms_objects)
        + "\n</config>\n"
    )

    project_settings = {
        "filament_colour": [c.upper() for c in palette_hex],
        "filament_type": ["PLA" for _ in palette_hex],
        "layer_height": "0.16",
        "initial_layer_print_height": "0.2",
        "wall_loops": "3",
        "sparse_infill_pattern": "gyroid",
        "sparse_infill_density": "20%",
        "generator": "OpenBookBinder (openbookbinder.com)",
    }

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        '  <Default Extension="config" ContentType="text/xml"/>\n'
        '</Types>\n'
    )

    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel-1" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>\n'
    )

    with zipfile.ZipFile(out_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("3D/3dmodel.model", model_xml)
        zf.writestr("Metadata/model_settings.config", model_settings_xml)
        zf.writestr("Metadata/project_settings.config", json.dumps(project_settings, indent=2))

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
