"""Asset pipeline for OffWork Cat sprites.

Functions:
- White-matte decontamination for legacy breed PNGs (protects interior white fur).
- Chroma-key green removal (exterior flood-fill protects green eyes) + despill.
- Automatic 4-frame slicing from horizontal sprite sheets into <pose>_f1..f4.png.
- Gentle localized procedural 4-frame fallback for poses awaiting AI sheets.
- Uniform canvas & bottom-baseline normalization across all 4 breeds.
- Light/dark contact sheet generation for visual QA.

Double-click / zero-CLI safe: all parameters live in CONFIG below.
"""

from collections import deque
from pathlib import Path
import sys
import traceback

import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
PKG_DIR = Path(__file__).resolve().parent.parent
BACKUP_BREEDS_DIR = PKG_DIR / "tools" / "backup_breeds"
OUT_BREEDS_DIR = PKG_DIR / "assets" / "breeds"
RAW_SHEETS_DIRS = [
    PKG_DIR / "tools" / "raw_sheets",
]
CONTACT_SHEET_DIR = PKG_DIR / "tools" / "contact_sheets"

BREEDS = ("cow", "orange", "tabby", "calico")
MULTIFRAME_POSES = ("sit", "loaf", "sleep", "play", "eat")

# Normalized square canvas (px) and transparent bottom pad below ground line (px)
CANVAS_W = 176
CANVAS_H = 176
BOTTOM_PAD = 6

# Target visible bounding size per pose (max_width_px, max_height_px)
POSE_TARGET_BOX = {
    "sit": (132, 148),
    "loaf": (146, 134),
    "sleep": (150, 102),
    "play": (146, 146),
    "eat": (148, 134),
    "curious": (128, 148),
    "fishing": (148, 148),
    "groom": (136, 144),
    "knead": (142, 140),
    "lie": (152, 118),
    "litter1": (148, 140),
    "litter2": (148, 140),
    "peek": (126, 116),
    "stretch": (152, 128),
}

# Chroma-key thresholds for AI #00FF00 sheets
KEY_GREEN_MIN = 115
KEY_EXCESS_FULL = 65
KEY_EXCESS_EDGE = 20

# White-matte decontamination threshold for legacy PNGs
WHITE_LUMA_MIN = 185
ALPHA_OPAQUE_CUT = 236
ALPHA_TRANS_CUT = 10

# Optional contact sheet export for visual QA
WRITE_CONTACT_SHEETS = True


def _find_latest_sheet(breed: str, pose: str) -> Path | None:
    """Return newest raw sheet image matching <breed>_<pose>_sheet*."""
    candidates: list[Path] = []
    for folder in RAW_SHEETS_DIRS:
        if not folder.is_dir():
            continue
        for pat in (f"{breed}_{pose}_sheet*.jpg", f"{breed}_{pose}_sheet*.png"):
            candidates.extend(folder.glob(pat))
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def _exterior_bg_mask(candidate_bg: np.ndarray) -> np.ndarray:
    """Flood-fill exterior pixels from image border to protect interior colors."""
    h, w = candidate_bg.shape
    ext = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if candidate_bg[0, x] and not ext[0, x]:
            ext[0, x] = True
            q.append((0, x))
        if candidate_bg[h - 1, x] and not ext[h - 1, x]:
            ext[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if candidate_bg[y, 0] and not ext[y, 0]:
            ext[y, 0] = True
            q.append((y, 0))
        if candidate_bg[y, w - 1] and not ext[y, w - 1]:
            ext[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        if cy > 0 and candidate_bg[cy - 1, cx] and not ext[cy - 1, cx]:
            ext[cy - 1, cx] = True
            q.append((cy - 1, cx))
        if cy + 1 < h and candidate_bg[cy + 1, cx] and not ext[cy + 1, cx]:
            ext[cy + 1, cx] = True
            q.append((cy + 1, cx))
        if cx > 0 and candidate_bg[cy, cx - 1] and not ext[cy, cx - 1]:
            ext[cy, cx - 1] = True
            q.append((cy, cx - 1))
        if cx + 1 < w and candidate_bg[cy, cx + 1] and not ext[cy, cx + 1]:
            ext[cy, cx + 1] = True
            q.append((cy, cx + 1))
    return ext


def _dilate_bool(mask: np.ndarray, iters: int = 1) -> np.ndarray:
    """Fast 4/8-neighborhood binary dilation in pure NumPy."""
    out = mask.copy()
    for _ in range(iters):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[1:-1, 1:-1]
            | p[:-2, 1:-1] | p[2:, 1:-1]
            | p[1:-1, :-2] | p[1:-1, 2:]
            | p[:-2, :-2] | p[:-2, 2:]
            | p[2:, :-2] | p[2:, 2:]
        )
    return out


def remove_chroma_green(rgb_img: Image.Image) -> Image.Image:
    """Convert #00FF00 chroma-key sprite sheet to clean despilted RGBA."""
    arr = np.asarray(rgb_img.convert("RGB"), dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    max_rb = np.maximum(r, b)
    excess = g - max_rb

    # Flood-fill exterior strongly-green regions so interior green eyes stay opaque
    strong_bg = (g > KEY_GREEN_MIN) & (excess > KEY_EXCESS_EDGE)
    ext_bg = _exterior_bg_mask(strong_bg)

    # Also treat tiny enclosed bright-green holes between paws/whiskers/tail as bg
    pure_hole = (g > 185) & (r < 95) & (b < 95) & (excess > 110)
    bg_region = ext_bg | pure_hole

    # Edge band bordering background gets smooth ramp alpha and green despill
    edge_band = _dilate_bool(bg_region, iters=3) & (~bg_region)
    alpha = np.where(bg_region, 0.0, 255.0)

    # Soft feather for pixels inside bg_region right next to subject (JPEG halo)
    fg_border = _dilate_bool(~bg_region, iters=2)
    soft_fg_halo = bg_region & fg_border & (excess < KEY_EXCESS_FULL)
    ramp = np.clip((KEY_EXCESS_FULL - excess) / max(1.0, KEY_EXCESS_FULL - KEY_EXCESS_EDGE), 0.0, 1.0)
    alpha = np.where(soft_fg_halo, ramp * 180.0, alpha)

    # Edge-band anti-aliasing alpha attenuation based on remaining green spill
    edge_spill = np.clip((excess - 6.0) / 36.0, 0.0, 1.0)
    alpha = np.where(edge_band, alpha * (1.0 - edge_spill * 0.65), alpha)

    # Despill green excess on border band and soft halo
    despill_mask = edge_band | soft_fg_halo
    clean_g = np.where(despill_mask, np.minimum(g, max_rb * 0.98 + 2.0), g)
    # Darken residual bright green fringe slightly toward warm dark outline
    fringe_bright = (edge_band & (excess > 10.0)) | soft_fg_halo
    scale_dark = np.where(fringe_bright, np.clip(1.0 - edge_spill * 0.45, 0.42, 1.0), 1.0)
    out_r = np.clip(r * scale_dark, 0, 255)
    out_g = np.clip(clean_g * scale_dark, 0, 255)
    out_b = np.clip(b * scale_dark, 0, 255)
    out_a = np.clip(alpha, 0, 255)

    # Zero RGB on fully transparent pixels for crisp premultiplied filtering
    zero = out_a < 2.0
    out_r[zero] = 0
    out_g[zero] = 0
    out_b[zero] = 0
    out_a[zero] = 0

    rgba = np.stack([out_r, out_g, out_b, out_a], axis=2).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def defringe_white_matte(img: Image.Image) -> Image.Image:
    """Remove white/grey exterior halo from legacy RGBA cutouts without touching white fur."""
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]

    # Identify exterior transparent canvas via flood fill from border
    ext_trans = _exterior_bg_mask(a < 40)
    outer_rim = _dilate_bool(ext_trans, iters=3)
    semi = outer_rim & (a > ALPHA_TRANS_CUT) & (a < ALPHA_OPAQUE_CUT)
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # Estimate warm dark-brown outline color from confident opaque edge neighbors
    outline_px = outer_rim & (a >= ALPHA_OPAQUE_CUT) & (luma < 140)
    if np.any(outline_px):
        outline_rgb = np.median(arr[outline_px][:, :3], axis=0)
    else:
        outline_rgb = np.array([62.0, 44.0, 36.0], dtype=np.float32)

    # White-matte un-premultiplication & blend toward outline on bright semi-transparent rim
    bright_rim = semi & (luma > WHITE_LUMA_MIN)
    if np.any(bright_rim):
        af = np.clip(a[bright_rim] / 255.0, 0.08, 0.99)
        # Unmix assumed white background: fg = (px - (1 - a) * 255) / a
        ur = np.clip((r[bright_rim] - (1.0 - af) * 255.0) / af, 0.0, 255.0)
        ug = np.clip((g[bright_rim] - (1.0 - af) * 255.0) / af, 0.0, 255.0)
        ub = np.clip((b[bright_rim] - (1.0 - af) * 255.0) / af, 0.0, 255.0)
        # Where unmixed result is still very bright (pure white matte fringe), pull toward dark outline
        uluma = 0.299 * ur + 0.587 * ug + 0.114 * ub
        pull = np.clip((uluma - 150.0) / 105.0, 0.0, 0.88)
        r[bright_rim] = ur * (1.0 - pull) + outline_rgb[0] * pull
        g[bright_rim] = ug * (1.0 - pull) + outline_rgb[1] * pull
        b[bright_rim] = ub * (1.0 - pull) + outline_rgb[2] * pull
        # Gently tighten low-alpha dusty outer fringe
        a[bright_rim] = np.where(a[bright_rim] < 95.0, a[bright_rim] * 0.45, a[bright_rim] * 0.92)

    # Clean fully transparent stray pixels
    dead = a <= ALPHA_TRANS_CUT
    r[dead] = 0
    g[dead] = 0
    b[dead] = 0
    a[dead] = 0

    out = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255), np.clip(a, 0, 255)], axis=2)
    res = Image.fromarray(out.astype(np.uint8), mode="RGBA")
    bbox = res.getbbox()
    return res.crop(bbox) if bbox is not None else res


def strip_baked_grey_shadow(img: Image.Image) -> Image.Image:
    """Remove pale neutral-grey drop-shadow strips baked near bottom of legacy sprites."""
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    h, w, _ = arr.shape
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    chroma = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    yy = np.arange(h)[:, None]
    # Only touch exterior-connected low-chroma neutral grey in bottom 22% (protects cat white fur inside outlines)
    shadow_cand = (a > 10) & (yy > int(h * 0.78)) & (chroma < 18.0) & (luma > 135.0) & (luma < 228.0)
    if np.any(shadow_cand):
        # Touch pixels connected to transparent exterior below/beside the cat
        ext_trans = _exterior_bg_mask((a < 40) | shadow_cand)
        kill = ext_trans & shadow_cand
        r[kill] = 0
        g[kill] = 0
        b[kill] = 0
        a[kill] = 0
    out = np.stack([r, g, b, a], axis=2).astype(np.uint8)
    res = Image.fromarray(out, mode="RGBA")
    bbox = res.getbbox()
    return res.crop(bbox) if bbox is not None else res


def _remove_tiny_specks(img: Image.Image, min_pixels: int = 24) -> Image.Image:
    """Drop tiny isolated alpha specks left over after chroma keying."""
    arr = np.asarray(img, dtype=np.uint8).copy()
    mask = arr[:, :, 3] > 20
    h, w = mask.shape
    visited = np.zeros((h, w), dtype=bool)
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or visited[y, x]:
                continue
            comp = []
            q = deque([(y, x)])
            visited[y, x] = True
            while q:
                cy, cx = q.popleft()
                comp.append((cy, cx))
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not visited[ny, nx]:
                        visited[ny, nx] = True
                        q.append((ny, nx))
            if len(comp) < min_pixels:
                for cy, cx in comp:
                    arr[cy, cx, :] = 0
    return Image.fromarray(arr, mode="RGBA")


def slice_four_frames(sheet_rgba: Image.Image) -> list[Image.Image]:
    """Find 4 separated sprites horizontally and trim each frame."""
    alpha = np.asarray(sheet_rgba)[:, :, 3]
    fg_col = (alpha > 20).sum(axis=0)
    thresh = max(8, int(sheet_rgba.height * 0.015))
    active = fg_col > thresh

    runs: list[tuple[int, int]] = []
    start = None
    for x, val in enumerate(active):
        if val and start is None:
            start = x
        elif not val and start is not None:
            if x - start > 30:
                runs.append((start, x))
            start = None
    if start is not None and len(active) - start > 30:
        runs.append((start, len(active)))

    if len(runs) != 4:
        raise ValueError(f"Expected 4 horizontal sprites, found {len(runs)}: {runs}")

    frames: list[Image.Image] = []
    h = sheet_rgba.height
    for x0, x1 in runs:
        pad = 6
        crop = sheet_rgba.crop((max(0, x0 - pad), 0, min(sheet_rgba.width, x1 + pad), h))
        crop = _remove_tiny_specks(crop, min_pixels=36)
        bbox = crop.getbbox()
        if bbox is None:
            raise ValueError("Empty sprite frame after chroma-keying")
        frames.append(crop.crop(bbox))
    return frames


def normalize_to_canvas(sprite: Image.Image, pose_key: str, scale_override: float | None = None) -> Image.Image:
    """Scale sprite to pose target box and place bottom edge on shared baseline."""
    max_w, max_h = POSE_TARGET_BOX.get(pose_key, (144, 144))
    w, h = sprite.size
    if w <= 0 or h <= 0:
        return Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    scale = scale_override if scale_override is not None else min(max_w / float(w), max_h / float(h))
    nw = max(16, int(round(w * scale)))
    nh = max(16, int(round(h * scale)))
    resized = sprite.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    paste_x = (CANVAS_W - nw) // 2
    paste_y = CANVAS_H - BOTTOM_PAD - nh
    canvas.alpha_composite(resized, (max(0, min(CANVAS_W - nw, paste_x)), max(0, paste_y)))
    return canvas


def _warp_rgba(img: Image.Image, sx_fn, sy_fn, dx_fn, dy_fn) -> Image.Image:
    """Inverse-map RGBA canvas with smooth bilinear warp for gentle organic frames."""
    arr = np.asarray(img, dtype=np.float32)
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = (xx - w * 0.5) / (w * 0.5)
    v = (yy - (h - BOTTOM_PAD)) / float(h)

    src_x = w * 0.5 + (xx - w * 0.5 - dx_fn(u, v)) / sx_fn(u, v)
    src_y = (h - BOTTOM_PAD) + (yy - (h - BOTTOM_PAD) - dy_fn(u, v)) / sy_fn(u, v)

    x0 = np.floor(src_x).astype(np.int32)
    y0 = np.floor(src_y).astype(np.int32)
    fx = (src_x - x0)[:, :, None]
    fy = (src_y - y0)[:, :, None]

    x0c = np.clip(x0, 0, w - 1)
    x1c = np.clip(x0 + 1, 0, w - 1)
    y0c = np.clip(y0, 0, h - 1)
    y1c = np.clip(y0 + 1, 0, h - 1)

    valid = ((src_x >= 0) & (src_x <= w - 1) & (src_y >= 0) & (src_y <= h - 1))[:, :, None]
    # Premultiply alpha before bilinear interpolation to prevent dark halos
    pre = arr.copy()
    af = pre[:, :, 3:4] / 255.0
    pre[:, :, :3] *= af

    c00 = pre[y0c, x0c]
    c10 = pre[y0c, x1c]
    c01 = pre[y1c, x0c]
    c11 = pre[y1c, x1c]
    interp = (c00 * (1 - fx) * (1 - fy) + c10 * fx * (1 - fy) + c01 * (1 - fx) * fy + c11 * fx * fy) * valid

    out_a = np.clip(interp[:, :, 3], 0.0, 255.0)
    safe_a = np.where(out_a[:, :, None] > 1.0, out_a[:, :, None] / 255.0, 1.0)
    out_rgb = np.where(out_a[:, :, None] > 1.0, interp[:, :, :3] / safe_a, 0.0)
    out = np.concatenate([np.clip(out_rgb, 0, 255), out_a[:, :, None]], axis=2).astype(np.uint8)
    return Image.fromarray(out, mode="RGBA")


def build_procedural_frames(base_canvas: Image.Image, pose_key: str) -> list[Image.Image]:
    """Create 4 gentle breathing/bobbing/sway frames when no AI sheet is available."""
    f1 = base_canvas.copy()
    if pose_key == "eat":
        # Anchor heavy bowl area (bottom 35%) stable; bob head/torso gently for munching
        def _eat_frame(head_dy: float, head_sx: float, chew_dx: float = 0.0) -> Image.Image:
            def sx_fn(u, v):
                w = np.clip((-v - 0.30) / 0.55, 0.0, 1.0)
                return 1.0 + head_sx * w

            def sy_fn(u, v):
                w = np.clip((-v - 0.30) / 0.55, 0.0, 1.0)
                return 1.0 - head_sx * 0.65 * w

            def dx_fn(u, v):
                w = np.clip((-v - 0.32) / 0.55, 0.0, 1.0)
                return chew_dx * w

            def dy_fn(u, v):
                w = np.clip((-v - 0.30) / 0.55, 0.0, 1.0)
                return head_dy * w

            return _warp_rgba(base_canvas, sx_fn, sy_fn, dx_fn, dy_fn)

        f2 = _eat_frame(head_dy=5.2, head_sx=0.025)
        f3 = _eat_frame(head_dy=1.6, head_sx=0.032, chew_dx=1.4)
        f4 = _eat_frame(head_dy=-1.6, head_sx=-0.014, chew_dx=-0.8)
        return [f1, f2, f3, f4]

    if pose_key == "sleep":
        def _sleep_frame(bulge: float, ear_dy: float = 0.0) -> Image.Image:
            def sx_fn(u, v):
                body = np.exp(-((v + 0.30) / 0.32) ** 2)
                return 1.0 + bulge * body

            def sy_fn(u, v):
                body = np.exp(-((v + 0.32) / 0.34) ** 2)
                return 1.0 + bulge * 1.45 * body

            def dx_fn(u, v):
                return np.zeros_like(u)

            def dy_fn(u, v):
                ear = np.clip((-v - 0.42) / 0.25, 0.0, 1.0) * np.clip((-u + 0.1) / 0.6, 0.0, 1.0)
                return ear_dy * ear

            return _warp_rgba(base_canvas, sx_fn, sy_fn, dx_fn, dy_fn)

        return [f1, _sleep_frame(0.034), _sleep_frame(0.018, ear_dy=-3.2), _sleep_frame(-0.014)]

    # Default (loaf): cozy torso breath + soft ear-tip flick on frame 3
    def _loaf_frame(bulge: float, head_tilt: float = 0.0, tail_dx: float = 0.0) -> Image.Image:
        def sx_fn(u, v):
            torso = np.exp(-((v + 0.28) / 0.32) ** 2)
            return 1.0 + bulge * torso

        def sy_fn(u, v):
            torso = np.exp(-((v + 0.30) / 0.34) ** 2)
            return 1.0 + bulge * 1.3 * torso

        def dx_fn(u, v):
            tail = np.clip((u - 0.28) / 0.55, 0.0, 1.0) * np.clip((v + 0.50) / 0.40, 0.0, 1.0)
            return tail_dx * tail

        def dy_fn(u, v):
            head = np.clip((-v - 0.38) / 0.42, 0.0, 1.0)
            return head_tilt * u * head

        return _warp_rgba(base_canvas, sx_fn, sy_fn, dx_fn, dy_fn)

    return [
        f1,
        _loaf_frame(0.028, head_tilt=0.8),
        _loaf_frame(0.016, head_tilt=-2.4, tail_dx=2.6),
        _loaf_frame(-0.010, head_tilt=1.0, tail_dx=-2.0),
    ]


def _halo_ratio(img: Image.Image) -> float:
    """Measure bright semi-transparent exterior edge ratio (lower = cleaner on dark bg)."""
    arr = np.asarray(img.convert("RGBA"))
    a = arr[:, :, 3]
    ext = _exterior_bg_mask(a < 40)
    rim = _dilate_bool(ext, iters=2)
    semi = rim & (a > 12) & (a < 230)
    n = int(semi.sum())
    if n < 5:
        return 0.0
    rgb = arr[semi][:, :3].astype(np.float32)
    bright = (rgb.mean(axis=1) > 205.0).sum()
    return float(bright) / float(n)


def build_contact_sheet(breed: str, out_dir: Path, bg_rgb: tuple[int, int, int], tag: str) -> Path:
    """Render all 5 multi-frame poses (4 frames/row) plus static poses onto one QA sheet."""
    cell = 136
    cols = 4
    rows = len(MULTIFRAME_POSES) + 3
    sheet = Image.new("RGBA", (cols * cell + 20, rows * cell + 36), (*bg_rgb, 255))
    bdir = OUT_BREEDS_DIR / breed
    from PIL import ImageDraw
    d = ImageDraw.Draw(sheet)
    fg = (45, 34, 28, 255) if sum(bg_rgb) > 380 else (235, 238, 248, 255)
    d.text((12, 10), f"{breed} ({tag})", fill=fg)

    for r_idx, pose in enumerate(MULTIFRAME_POSES):
        y0 = 32 + r_idx * cell
        d.line((10, y0 + cell - 8, sheet.width - 10, y0 + cell - 8), fill=(180, 140, 120, 70), width=1)
        for c_idx in range(4):
            fp = bdir / f"{pose}_f{c_idx + 1}.png"
            if fp.exists():
                im = Image.open(fp).convert("RGBA").resize((cell - 8, cell - 8), Image.Resampling.LANCZOS)
                sheet.alpha_composite(im, (10 + c_idx * cell + 4, y0 + 2))
                d.text((14 + c_idx * cell, y0 + 4), f"{pose}_{c_idx + 1}", fill=fg)

    static_poses = ("curious", "fishing", "groom", "knead", "lie", "litter1", "litter2", "peek", "stretch")
    for i, pose in enumerate(static_poses):
        r_idx = len(MULTIFRAME_POSES) + (i // cols)
        c_idx = i % cols
        y0 = 32 + r_idx * cell
        fp = bdir / f"{pose}.png"
        if fp.exists():
            im = Image.open(fp).convert("RGBA").resize((cell - 8, cell - 8), Image.Resampling.LANCZOS)
            sheet.alpha_composite(im, (10 + c_idx * cell + 4, y0 + 2))
            d.text((14 + c_idx * cell, y0 + 4), pose, fill=fg)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"qa_{breed}_{tag}.png"
    sheet.convert("RGB").save(out_path, optimize=True)
    return out_path


def process_all() -> dict[str, list[str]]:
    """Run full defringe, slicing, procedural fallback, and normalization pipeline."""
    if not BACKUP_BREEDS_DIR.is_dir():
        raise FileNotFoundError(f"Backup directory missing: {BACKUP_BREEDS_DIR}")

    summary: dict[str, list[str]] = {"ai_sheets": [], "procedural_fallback": [], "static_normalized": []}

    for breed in BREEDS:
        src_dir = BACKUP_BREEDS_DIR / breed
        if not src_dir.is_dir():
            print(f"[SKIP] Missing source breed folder: {src_dir}")
            continue
        src_pngs = sorted(src_dir.glob("*.png"))
        if not src_pngs:
            print(f"[SKIP] No PNGs found in: {src_dir}")
            continue
        dst_dir = OUT_BREEDS_DIR / breed
        dst_dir.mkdir(parents=True, exist_ok=True)
        staged: dict[str, Image.Image] = {}

        for src_path in src_pngs:
            pose = src_path.stem
            if pose in MULTIFRAME_POSES:
                sheet_path = _find_latest_sheet(breed, pose)
                if sheet_path is not None:
                    raw_sheet = Image.open(sheet_path)
                    keyed = remove_chroma_green(raw_sheet)
                    frames = slice_four_frames(keyed)
                    # Share one uniform scale factor across all 4 frames of a pose
                    # so head/body never pops between frames.
                    max_w, max_h = POSE_TARGET_BOX.get(pose, (144, 144))
                    union_w = max(fr.width for fr in frames)
                    union_h = max(fr.height for fr in frames)
                    shared_scale = min(max_w / float(union_w), max_h / float(union_h))
                    norm_frames = [normalize_to_canvas(fr, pose, scale_override=shared_scale) for fr in frames]
                    for idx, nf in enumerate(norm_frames, start=1):
                        staged[f"{pose}_f{idx}.png"] = nf
                    staged[f"{pose}.png"] = norm_frames[0]
                    halo_avg = sum(_halo_ratio(nf) for nf in norm_frames) / 4.0
                    print(f"[AI 4f] {breed}/{pose}: from {sheet_path.name}, shared_scale={shared_scale:.3f}, halo={halo_avg:.2f}")
                    summary["ai_sheets"].append(f"{breed}/{pose}")
                    continue

                # Fallback: defringe original backup sprite and build 4 subtle organic frames
                base_raw = Image.open(src_path)
                cleaned = defringe_white_matte(base_raw)
                if pose in ("loaf", "lie"):
                    cleaned = strip_baked_grey_shadow(cleaned)
                norm_base = normalize_to_canvas(cleaned, pose)
                proc_frames = build_procedural_frames(norm_base, pose)
                for idx, pf in enumerate(proc_frames, start=1):
                    staged[f"{pose}_f{idx}.png"] = pf
                staged[f"{pose}.png"] = norm_base
                print(f"[PROC 4f] {breed}/{pose}: halo={_halo_ratio(norm_base):.2f}")
                summary["procedural_fallback"].append(f"{breed}/{pose}")
            else:
                cleaned = defringe_white_matte(Image.open(src_path))
                if pose in ("loaf", "lie"):
                    cleaned = strip_baked_grey_shadow(cleaned)
                norm = normalize_to_canvas(cleaned, pose)
                staged[f"{pose}.png"] = norm
                summary["static_normalized"].append(f"{breed}/{pose}")

        # Only replace existing frames after all poses for this breed succeeded
        for old_f in dst_dir.glob("*_f*.png"):
            if old_f.name not in staged:
                old_f.unlink()
        for fname, img_out in staged.items():
            img_out.save(dst_dir / fname, optimize=True)

        if WRITE_CONTACT_SHEETS:
            build_contact_sheet(breed, CONTACT_SHEET_DIR, (255, 252, 245), "light")
            build_contact_sheet(breed, CONTACT_SHEET_DIR, (30, 34, 46), "dark")

    print(
        f"Done: AI sheets={len(summary['ai_sheets'])}, "
        f"procedural fallbacks={len(summary['procedural_fallback'])}, "
        f"static normalized={len(summary['static_normalized'])}"
    )
    return summary


def main() -> int:
    rc = 0
    try:
        process_all()
    except Exception:
        traceback.print_exc()
        rc = 1
    if len(sys.argv) == 1 and sys.stdout is not None and sys.stdout.isatty():
        input("\nPress Enter to close ...")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
