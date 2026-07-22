"""Pure-Python AMS colorizer — no Blender needed.

Pipeline:
  GLB -> sample texture per vertex via UVs -> k-means to N clusters
  -> snap each vertex to nearest cluster -> match clusters to AMS palette
  -> write OBJ with per-vertex colors (Wavefront vertex-color extension)
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image


def hex_to_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i+2], 16) for i in (0, 2, 4)], dtype=np.float64)


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0-255) -> CIELAB. Vectorized."""
    rgb = rgb / 255.0
    mask = rgb > 0.04045
    lin = np.where(mask, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    # sRGB -> XYZ (D65)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = lin @ m.T
    # XYZ -> LAB (D65 ref white)
    ref = np.array([0.95047, 1.00000, 1.08883])
    xyz = xyz / ref
    eps = 0.008856
    f = np.where(xyz > eps, xyz ** (1/3), 7.787 * xyz + 16/116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def kmeans(samples: np.ndarray, k: int, iters: int = 25, seed: int = 0):
    rng = np.random.default_rng(seed)
    # k-means++ init
    idx = [int(rng.integers(len(samples)))]
    for _ in range(k - 1):
        d2 = np.min(((samples[:, None, :] - samples[idx][None, :, :]) ** 2).sum(-1), axis=1)
        probs = d2 / d2.sum()
        idx.append(int(rng.choice(len(samples), p=probs)))
    centers = samples[idx].astype(np.float64).copy()
    for _ in range(iters):
        d2 = ((samples[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
        labels = np.argmin(d2, axis=1)
        new_centers = np.array([
            samples[labels == j].mean(0) if (labels == j).any() else centers[j]
            for j in range(k)
        ])
        if np.allclose(new_centers, centers, atol=1e-3):
            centers = new_centers
            break
        centers = new_centers
    return centers, labels


def sample_texture(mesh: trimesh.Trimesh, image: Image.Image) -> np.ndarray:
    """Return (V, 3) uint8 RGB sampled at each vertex's UV."""
    uvs = mesh.visual.uv  # (V, 2) in [0,1]
    if uvs is None:
        raise SystemExit("Mesh has no UVs — texture sampling impossible.")
    w, h = image.size
    px = np.clip((uvs[:, 0] * (w - 1)).astype(np.int32), 0, w - 1)
    # OBJ/GLTF UV origin is bottom-left; PIL image origin is top-left.
    py = np.clip(((1 - uvs[:, 1]) * (h - 1)).astype(np.int32), 0, h - 1)
    arr = np.array(image.convert("RGB"))
    return arr[py, px]  # (V, 3) uint8


def write_obj_vertex_colors(path: Path, verts: np.ndarray, faces: np.ndarray,
                             vcolors_u8: np.ndarray, palette: list) -> None:
    """Write Wavefront OBJ with per-vertex colors (Bambu Studio compatible)."""
    with open(path, "w") as f:
        f.write(f"# Colorized for AMS — {len(palette)} colors\n")
        for hexcol in palette:
            f.write(f"# AMS color: #{hexcol}\n")
        col = vcolors_u8 / 255.0
        for v, c in zip(verts, col):
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f} {c[0]:.4f} {c[1]:.4f} {c[2]:.4f}\n")
        for face in faces:
            # 1-indexed
            f.write(f"f {face[0]+1} {face[1]+1} {face[2]+1}\n")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("input", help="Input GLB with texture")
    p.add_argument("-o", "--output", required=True, help="Output OBJ path")
    p.add_argument("--max-colors", type=int, default=4)
    p.add_argument("--ams", nargs="*", default=["D3C5A3", "7C4B00", "F330F9", "161616"],
                   help="AMS palette as hex (no #)")
    p.add_argument("--height", type=float, default=None,
                   help="Target Z height in mm (rescales mesh)")
    args = p.parse_args()

    print(f"📂 Loading {args.input}")
    scene = trimesh.load(args.input, force="scene")
    if isinstance(scene, trimesh.Scene):
        # Concatenate all geometries; keep first textured one's texture
        meshes = list(scene.geometry.values())
        textured = next((m for m in meshes if getattr(m.visual, "material", None) and
                         getattr(m.visual.material, "baseColorTexture", None) is not None), None)
        if textured is None:
            raise SystemExit("No textured mesh found in GLB.")
        mesh = textured
        for m in meshes:
            if m is not textured:
                mesh = trimesh.util.concatenate([mesh, m])
    else:
        mesh = scene

    # Get texture image
    img = None
    if hasattr(mesh.visual, "material"):
        tex = getattr(mesh.visual.material, "baseColorTexture", None)
        if tex is not None:
            img = tex
    if img is None:
        raise SystemExit("Mesh has no base color texture.")

    print(f"🔺 Mesh: {len(mesh.vertices):,} verts / {len(mesh.faces):,} faces")
    print(f"🖼️  Texture: {img.size}")

    # Optional scale
    if args.height:
        cur_h = mesh.bounds[1, 2] - mesh.bounds[0, 2]
        scale = args.height / cur_h
        mesh.apply_scale(scale)
        print(f"📏 Scaled by {scale:.3f}x to height={args.height}mm")

    print("🎨 Sampling texture per vertex...")
    vcols = sample_texture(mesh, img)  # (V, 3) uint8

    # Direct vertex -> nearest AMS color in CIELAB. No intermediate clustering;
    # this naturally uses every AMS slot whose color matches some part of the mesh.
    ams_rgb = np.array([hex_to_rgb(h) for h in args.ams])
    ams_lab = rgb_to_lab(ams_rgb)
    lab_all = rgb_to_lab(vcols.astype(np.float64))
    print("🎯 Assigning each vertex to nearest AMS color in CIELAB...")
    d = ((lab_all[:, None, :] - ams_lab[None, :, :]) ** 2).sum(-1)
    labels = np.argmin(d, axis=1)  # (V,) -> AMS slot
    cluster_to_ams = np.arange(len(args.ams))

    print("\n📋 AMS slot usage:")
    for ams_idx in range(len(args.ams)):
        pct = (labels == ams_idx).mean() * 100
        # Average ΔE for vertices assigned to this slot
        sel = labels == ams_idx
        if sel.any():
            avg_de = np.sqrt(d[sel, ams_idx]).mean()
            print(f"  slot {ams_idx} (#{args.ams[ams_idx]}): {pct:5.1f}%  avg ΔE={avg_de:.1f}")
        else:
            print(f"  slot {ams_idx} (#{args.ams[ams_idx]}): unused")

    # Final vertex colors = AMS hex for each vertex
    final_rgb_u8 = ams_rgb[labels].astype(np.uint8)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_obj_vertex_colors(out, mesh.vertices, mesh.faces, final_rgb_u8, args.ams)
    print(f"\n✅ Wrote {out}")

    # Color map summary
    map_path = out.with_suffix(".color_map.txt")
    with open(map_path, "w") as f:
        f.write("# AMS slot → color usage (% of vertices)\n")
        for ams_idx in range(len(args.ams)):
            verts_for_slot = sum((cluster_to_ams[labels] == ams_idx))
            pct = verts_for_slot / len(labels) * 100
            f.write(f"slot {ams_idx}  #{args.ams[ams_idx]}  {pct:5.1f}%\n")
    print(f"📝 Color map: {map_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
