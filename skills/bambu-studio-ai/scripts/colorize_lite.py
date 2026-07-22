"""Lightweight pure-Python colorizer: extract texture colors from a GLB and
emit a vertex-colored OBJ/3MF that maps to a user-supplied AMS palette.

No Blender required. Uses trimesh to read the GLB's texture + UVs, samples
the texture per vertex, k-means clusters to N colors, then snaps each
cluster centroid to the nearest filament color in CIELAB space.
"""

import sys
import json
import argparse
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image


def rgb_to_lab(rgb):
    # rgb in 0..1, returns Lab
    rgb = np.clip(rgb, 0, 1)
    mask = rgb > 0.04045
    rgb_lin = np.where(mask, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    # sRGB to XYZ (D65)
    M = np.array([
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ])
    xyz = rgb_lin @ M.T
    ref = np.array([0.95047, 1.00000, 1.08883])
    xyz = xyz / ref
    delta = 6 / 29
    f = np.where(xyz > delta ** 3, xyz ** (1 / 3), xyz / (3 * delta ** 2) + 4 / 29)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def kmeans(samples, k, iters=30, seed=0):
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(samples), size=k, replace=False)
    centers = samples[idx].copy()
    for _ in range(iters):
        d = np.linalg.norm(samples[:, None] - centers[None], axis=2)
        labels = np.argmin(d, axis=1)
        new = np.array([
            samples[labels == i].mean(axis=0) if np.any(labels == i) else centers[i]
            for i in range(k)
        ])
        if np.allclose(new, centers, atol=1e-3):
            break
        centers = new
    return centers, labels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="GLB file with texture")
    ap.add_argument("-o", "--output", required=True, help="Output OBJ path")
    ap.add_argument("--palette", required=True,
                    help="JSON list of hex colors e.g. '[\"D3C5A3\",\"7C4B00\",\"F330F9\",\"161616\"]'")
    ap.add_argument("--height", type=float, default=0, help="Scale so Z=height in mm")
    args = ap.parse_args()

    palette_hex = json.loads(args.palette)
    palette_rgb = np.array([
        [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
        for h in palette_hex
    ], dtype=float) / 255.0
    palette_lab = rgb_to_lab(palette_rgb)

    print(f"🎨 Colorize-lite | palette: {palette_hex}")
    print(f"   Input:  {args.input}")
    print(f"   Output: {args.output}")

    scene = trimesh.load(args.input, force="scene")
    if isinstance(scene, trimesh.Scene):
        geoms = list(scene.geometry.values())
        mesh = trimesh.util.concatenate(geoms) if len(geoms) > 1 else geoms[0]
    else:
        mesh = scene

    print(f"   Verts:  {len(mesh.vertices):,}  Faces: {len(mesh.faces):,}")

    # Extract per-vertex RGB from texture via trimesh visual
    visual = mesh.visual
    if hasattr(visual, "to_color"):
        col_visual = visual.to_color()
        vertex_colors = np.asarray(col_visual.vertex_colors)[:, :3].astype(float) / 255.0
    elif hasattr(visual, "vertex_colors") and visual.vertex_colors is not None:
        vertex_colors = np.asarray(visual.vertex_colors)[:, :3].astype(float) / 255.0
    else:
        print("❌ Could not extract vertex colors from GLB (no texture or visual data)")
        sys.exit(1)

    print(f"   Sampled per-vertex colors: {vertex_colors.shape}")

    # K-means cluster vertex colors in Lab space to len(palette) clusters
    sample_n = min(50000, len(vertex_colors))
    rng = np.random.default_rng(42)
    sample_idx = rng.choice(len(vertex_colors), size=sample_n, replace=False)
    samples_lab = rgb_to_lab(vertex_colors[sample_idx])
    centers_lab, _ = kmeans(samples_lab, k=len(palette_hex))

    # Snap each cluster centroid to nearest palette color (greedy unique assignment)
    cost = np.linalg.norm(centers_lab[:, None] - palette_lab[None], axis=2)
    used = set()
    assign = []
    for ci in np.argsort(cost.min(axis=1)):
        order = np.argsort(cost[ci])
        for pi in order:
            if pi not in used:
                assign.append((ci, pi))
                used.add(pi)
                break
    cluster_to_palette = {c: p for c, p in assign}

    # Assign every vertex to nearest cluster then map to palette
    vertices_lab = rgb_to_lab(vertex_colors)
    d_all = np.linalg.norm(vertices_lab[:, None] - centers_lab[None], axis=2)
    vertex_cluster = np.argmin(d_all, axis=1)
    vertex_palette = np.array([cluster_to_palette[c] for c in vertex_cluster])

    # Per-face color = majority vote across the 3 vertices of each face
    face_v_pal = vertex_palette[mesh.faces]  # (F, 3)
    face_palette = np.array([np.bincount(row, minlength=len(palette_hex)).argmax() for row in face_v_pal])

    # Rotate Y-up (GLB convention) → Z-up (3D printing convention): 90° around X
    R = trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])
    mesh.apply_transform(R)

    # Scale so Z extent matches requested height
    if args.height > 0:
        bounds = mesh.bounds
        cur_z = bounds[1][2] - bounds[0][2]
        if cur_z > 0:
            factor = args.height / cur_z
            mesh.apply_scale(factor)
            print(f"\n   Rotated to Z-up, scaled by {factor:.3f}x to Z={args.height}mm")

    # Drop on bed (z >= 0) and center on origin
    b = mesh.bounds
    mesh.apply_translation([-(b[0][0] + b[1][0]) / 2, -(b[0][1] + b[1][1]) / 2, -b[0][2]])

    # Report distribution
    print("\n   AMS slot usage:")
    for pi, hex_c in enumerate(palette_hex):
        pct = (face_palette == pi).sum() / len(face_palette) * 100
        print(f"     slot {pi+1} #{hex_c}: {pct:5.1f}% of faces")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    # Single colored mesh (PLY + 3MF for reference / future BS support)
    final_rgb_v = palette_rgb[vertex_palette]
    combined = trimesh.Trimesh(
        vertices=mesh.vertices,
        faces=mesh.faces,
        vertex_colors=(final_rgb_v * 255).astype(np.uint8),
        process=False,
    )
    combined.export(str(out.with_suffix(".ply")))
    print(f"✅ Combined PLY: {out.with_suffix('.ply')}")
    try:
        combined.export(str(out.with_suffix(".3mf")))
        print(f"✅ Combined 3MF: {out.with_suffix('.3mf')}")
    except Exception as e:
        print(f"⚠️ 3MF export failed: {e}")

    # Split into one STL per palette color — BS lets user assign each to an AMS slot
    print("\n   Splitting into per-color STL parts:")
    part_paths = []
    for pi, hex_c in enumerate(palette_hex):
        face_mask = face_palette == pi
        if not face_mask.any():
            print(f"     slot {pi+1} #{hex_c}: no faces, skipped")
            continue
        sub_faces = mesh.faces[face_mask]
        # Remap to keep only referenced vertices
        used = np.unique(sub_faces)
        idx_map = -np.ones(len(mesh.vertices), dtype=np.int64)
        idx_map[used] = np.arange(len(used))
        sub_verts = mesh.vertices[used]
        sub_faces_remapped = idx_map[sub_faces]
        part = trimesh.Trimesh(vertices=sub_verts, faces=sub_faces_remapped, process=False)
        part_path = out.parent / f"{out.stem}_slot{pi+1}_{hex_c}.stl"
        part.export(str(part_path))
        part_paths.append(str(part_path))
        print(f"     slot {pi+1} #{hex_c}: {face_mask.sum():,} faces → {part_path.name}")

    # Filament map
    map_path = out.with_suffix(".filament_map.txt")
    with open(map_path, "w", encoding="utf-8") as f:
        f.write("AMS Slot Mapping (per-color STL parts)\n")
        f.write("======================================\n\n")
        for pi, hex_c in enumerate(palette_hex):
            pct = (face_palette == pi).sum() / len(face_palette) * 100
            f.write(f"Slot {pi+1}: #{hex_c} ({pct:.1f}% of faces) — {out.stem}_slot{pi+1}_{hex_c}.stl\n")
    print(f"\n✅ Filament map: {map_path}")
    print("\nOpen all *_slot*.stl files in Bambu Studio together — each becomes its own object you can assign to an AMS slot.")


if __name__ == "__main__":
    main()
