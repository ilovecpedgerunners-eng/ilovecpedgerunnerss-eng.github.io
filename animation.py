import os
import sys
import math
import random
import pygame

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

pygame.init()

SCREEN_WIDTH, SCREEN_HEIGHT = 1920, 1080
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.DOUBLEBUF)
pygame.display.set_caption("Mid-Air Iron Bomb -> Eyes -> Prisheekaaa -> Message")
clock = pygame.time.Clock()

BLACK = (0, 0, 0)
EYES_PATH = "eyes.jpg"
SECOND_PIC_PATH = "prisheekaaa.jpg"
FINAL_MESSAGE = "I LOVEEE YOUUUUHHH PRISHEEKAAA <3333"

# Background music: matches the MP3 in your folder, with auto-fallback to any local audio file
MUSIC_PATH = "Dilruba Dilnasheen(KoshalWorld.Com).mp3"
MUSIC_START_SEC = 0.0   # set > 0 only if using a full track and your decoder supports set_pos
MUSIC_VOLUME = 0.55

# Particle density & low-end-friendly pacing
PARTICLE_COUNT = 130000
TARGET_FPS = 60
BLOOM_INTERVAL = 3

# Live controls: [ / ] brightness, G bloom toggle, M mute, SPACE replay, ESC quit
BRIGHTNESS = 1.12
BLOOM_ENABLED = True
BLOOM_GAIN = 0.24

# Phase timings (seconds)
DISPERSE_DURATION = 0.78
MORPH_DURATION = 4.00
IMAGE_FADE_DURATION = 2.00
HOLD_EYES_DURATION = 2.00
CRACK_DURATION = 0.90
HOLD_SECOND_PIC_DURATION = 1.25
FINAL_MORPH_DURATION = 4.00

DETONATE_X = SCREEN_WIDTH * 0.50
DETONATE_Y = SCREEN_HEIGHT * 0.42


def start_bg_music():
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()

        music_file = MUSIC_PATH
        if not os.path.exists(music_file):
            candidates = [
                f for f in sorted(os.listdir("."))
                if f.lower().endswith((".mp3", ".ogg", ".wav"))
            ]
            if not candidates:
                print(f"[INFO] '{MUSIC_PATH}' not found — running without background music.")
                return
            music_file = candidates[0]
            print(f"[INFO] Using '{music_file}' for background music.")

        pygame.mixer.music.load(music_file)
        pygame.mixer.music.set_volume(MUSIC_VOLUME)
        pygame.mixer.music.play(-1)
        if MUSIC_START_SEC > 0.0:
            try:
                pygame.mixer.music.set_pos(MUSIC_START_SEC)
            except pygame.error:
                print("[WARN] set_pos() not supported for this audio file; trim the hook clip with ffmpeg/Audacity.")
    except Exception as e:
        print(f"[WARN] Mixer init/playback skipped: {e}")


start_bg_music()


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def load_fitted_image(path, fallback_label="image"):
    max_w, max_h = SCREEN_WIDTH * 0.96, SCREEN_HEIGHT * 0.92
    if not os.path.exists(path):
        print(f"[WARN] '{path}' not found in {os.getcwd()} — using procedural {fallback_label}.")
        return None, 0.0, 0.0, 0, 0
    try:
        src = pygame.image.load(path).convert()
        iw, ih = src.get_size()
        scale = min(max_w / iw, max_h / ih)
        nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
        fitted = pygame.transform.smoothscale(src, (nw, nh))
        ox = (SCREEN_WIDTH - nw) * 0.5
        oy = (SCREEN_HEIGHT - nh) * 0.5
        return fitted, ox, oy, nw, nh
    except Exception as e:
        print(f"[WARN] Could not load '{path}': {e}")
        return None, 0.0, 0.0, 0, 0


def build_procedural_eyes_surface():
    surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surf.fill((8, 8, 12))
    cx, cy = SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2
    for offset in (-315, 315):
        ex = cx + offset
        pygame.draw.ellipse(surf, (235, 225, 220), (ex - 225, cy - 112, 450, 225))
        pygame.draw.circle(surf, (92, 62, 48), (ex, cy), 96)
        pygame.draw.circle(surf, (18, 16, 20), (ex, cy), 42)
        pygame.draw.circle(surf, (255, 248, 242), (ex - 27, cy - 30), 16)
    return surf


def build_target_points_from_surface(fitted_img, ox, oy, nw, nh, seed=42, label="target"):
    if fitted_img is not None and HAS_NUMPY:
        raw = pygame.surfarray.array3d(fitted_img).astype(np.float32)
        total_px = nw * nh
        rng = np.random.default_rng(seed)

        base_n = min(total_px, int(PARTICLE_COUNT * 0.60))
        base_idx = np.linspace(0, total_px - 1, base_n, dtype=np.int64)
        rng.shuffle(base_idx)

        lum = 0.299 * raw[..., 0] + 0.587 * raw[..., 1] + 0.114 * raw[..., 2]
        gx = np.zeros_like(lum)
        gy = np.zeros_like(lum)
        gx[1:, :] = np.abs(lum[1:, :] - lum[:-1, :])
        gy[:, 1:] = np.abs(lum[:, 1:] - lum[:, :-1])
        edge = np.hypot(gx, gy)
        sat = np.max(raw, axis=-1) - np.min(raw, axis=-1)

        weight = (
            0.20
            + (lum / 255.0) * 1.10
            + (sat / 255.0) * 0.85
            + np.clip(edge / 55.0, 0.0, 2.20)
        ).ravel()
        w_sum = float(np.sum(weight))
        weight = weight / w_sum if w_sum > 0 else np.full_like(weight, 1.0 / len(weight))

        extra_n = max(0, PARTICLE_COUNT - base_n)
        extra_idx = rng.choice(total_px, size=extra_n, replace=True, p=weight)
        idx = np.concatenate([base_idx, extra_idx])

        xs = idx // nh
        ys = idx % nh
        px = ox + xs.astype(np.float32)
        py = oy + ys.astype(np.float32)
        cols = raw[xs, ys]
        print(f"[OK] Loaded {len(px)} atoms for {label} ({nw}x{nh})")
        return px, py, cols[:, 0], cols[:, 1], cols[:, 2]

    cx, cy = SCREEN_WIDTH * 0.5, SCREEN_HEIGHT * 0.5
    xs_g, ys_g = np.meshgrid(
        np.linspace(cx - 780, cx + 780, 520),
        np.linspace(cy - 420, cy + 420, 310),
    )
    px = xs_g.ravel()[:PARTICLE_COUNT].astype(np.float32)
    py = ys_g.ravel()[:PARTICLE_COUNT].astype(np.float32)
    return (
        px,
        py,
        np.full_like(px, 255.0),
        np.full_like(px, 194.0),
        np.full_like(px, 220.0),
    )


def build_text_target_points(text, seed=99):
    surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surf.fill(BLACK)

    words = text.split(" ")
    if len(words) >= 4:
        lines = [" ".join(words[:3]), " ".join(words[3:])]
    else:
        lines = [text]

    font_size = 140
    font = pygame.font.SysFont("arial", font_size, bold=True) or pygame.font.Font(None, font_size)
    while font_size > 48:
        rendered = [font.render(ln, True, (255, 255, 255)) for ln in lines]
        if max(r.get_width() for r in rendered) <= SCREEN_WIDTH * 0.90:
            break
        font_size -= 4
        font = pygame.font.SysFont("arial", font_size, bold=True) or pygame.font.Font(None, font_size)

    total_h = sum(r.get_height() for r in rendered) + (len(rendered) - 1) * 36
    y_cursor = (SCREEN_HEIGHT - total_h) // 2
    for r in rendered:
        x_cursor = (SCREEN_WIDTH - r.get_width()) // 2
        surf.blit(r, (x_cursor, y_cursor))
        y_cursor += r.get_height() + 36

    mask = pygame.surfarray.array3d(surf)[..., 0] > 40
    ys_idx, xs_idx = np.where(mask.T)
    if len(xs_idx) == 0:
        return build_target_points_from_surface(None, 0, 0, 0, 0, seed=seed, label="text_fallback")

    rng = np.random.default_rng(seed)
    chosen = rng.choice(len(xs_idx), size=PARTICLE_COUNT, replace=True)
    px = xs_idx[chosen].astype(np.float32) + rng.uniform(-1.8, 1.8, PARTICLE_COUNT).astype(np.float32)
    py = ys_idx[chosen].astype(np.float32) + rng.uniform(-1.8, 1.8, PARTICLE_COUNT).astype(np.float32)

    shimmer = rng.uniform(-12.0, 12.0, PARTICLE_COUNT).astype(np.float32)
    tr = np.clip(255.0 + shimmer * 0.4, 0, 255).astype(np.float32)
    tg = np.clip(194.0 + shimmer, 0, 255).astype(np.float32)
    tb = np.clip(220.0 + shimmer, 0, 255).astype(np.float32)
    return px, py, tr, tg, tb


def generate_crack_branches(cx, cy, max_radius, seed=11):
    rng = random.Random(seed)
    branches = []
    num_main = 13
    for i in range(num_main):
        angle = (math.tau * i / num_main) + rng.uniform(-0.22, 0.22)
        pts = [(cx, cy)]
        x, y = cx, cy
        steps = rng.randint(7, 12)
        step_len = max_radius / steps
        for s in range(steps):
            angle += rng.uniform(-0.34, 0.34)
            x += math.cos(angle) * step_len * rng.uniform(0.75, 1.25)
            y += math.sin(angle) * step_len * rng.uniform(0.75, 1.25)
            pts.append((x, y))
            if 2 <= s <= steps - 2 and rng.random() < 0.45:
                sub_ang = angle + rng.choice((-1.0, 1.0)) * rng.uniform(0.45, 0.95)
                sx, sy = x, y
                sub_pts = [(sx, sy)]
                for _ in range(rng.randint(3, 6)):
                    sub_ang += rng.uniform(-0.4, 0.4)
                    sx += math.cos(sub_ang) * step_len * 0.72
                    sy += math.sin(sub_ang) * step_len * 0.72
                    sub_pts.append((sx, sy))
                branches.append((sub_pts, rng.uniform(0.25, 0.65)))
        branches.append((pts, 0.0))
    return branches


def draw_cracking_image(surface, img, ox, oy, branches, progress, shake_x=0.0, shake_y=0.0):
    if img is None:
        return
    iw, ih = img.get_size()
    cx = ox + iw * 0.5
    cy = oy + ih * 0.5

    cols, rows = 4, 3
    tile_w = iw / cols
    tile_h = ih / rows
    drift = (progress ** 1.7) * 38.0

    for r in range(rows):
        for c in range(cols):
            src_rect = pygame.Rect(int(c * tile_w), int(r * tile_h), int(tile_w) + 1, int(tile_h) + 1)
            tx = ox + c * tile_w
            ty = oy + r * tile_h
            dx = (tx + tile_w * 0.5 - cx) / max(1.0, iw * 0.5)
            dy = (ty + tile_h * 0.5 - cy) / max(1.0, ih * 0.5)
            jitter = math.sin(progress * 42.0 + r * 7 + c * 13) * progress * 4.5
            dst_x = int(tx + dx * drift + shake_x + jitter)
            dst_y = int(ty + dy * drift + shake_y - jitter * 0.6)
            surface.blit(img, (dst_x, dst_y), src_rect)

    crack_overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    for pts, start_at in branches:
        local_p = max(0.0, min(1.0, (progress - start_at) / max(0.01, 1.0 - start_at)))
        if local_p <= 0.0:
            continue
        count = max(2, int(len(pts) * local_p))
        seg = [(px + shake_x, py + shake_y) for px, py in pts[:count]]
        pygame.draw.lines(crack_overlay, (10, 8, 8, 225), False, seg, 5)
        seam_alpha = int(120 + 135 * progress)
        pygame.draw.lines(crack_overlay, (255, 175, 95, seam_alpha), False, seg, 2)
        if progress > 0.55:
            pygame.draw.aalines(crack_overlay, (255, 248, 230, 230), False, seg)

    surface.blit(crack_overlay, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)


class IronBomb:
    """Unenchanted cast-iron bomb with parabolic throw physics, fuse sparks, and shrapnel."""

    def __init__(self):
        self.rng = random.Random(19)
        self.smoke = []
        self.sparks = []
        self.shrapnel = []
        self.body_sprite = self._build_iron_bomb_sprite(176)

    def _build_iron_bomb_sprite(self, size):
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        cx, cy = size // 2, size // 2 + 14
        rad = 52

        pygame.draw.rect(surf, (82, 86, 92, 255), (cx - 14, cy - rad - 16, 28, 20), border_radius=3)
        pygame.draw.rect(surf, (130, 122, 108, 255), (cx - 11, cy - rad - 13, 7, 15), border_radius=2)

        for r in range(rad, 0, -1):
            t = 1.0 - (r / float(rad))
            base = int(34 + 58 * (t ** 1.35))
            spec = int(52 * (max(0.0, t - 0.65) / 0.35) ** 2)
            col = (
                min(255, base + spec),
                min(255, base + int(spec * 0.95)),
                min(255, base + int(spec * 0.9)),
                255,
            )
            pygame.draw.circle(surf, col, (cx, cy), r)

        pygame.draw.ellipse(surf, (175, 182, 190, 85), (cx - 31, cy - 33, 26, 15))
        pygame.draw.circle(surf, (24, 26, 30, 220), (cx, cy), rad, 2)
        return surf

    def reset(self):
        self.smoke.clear()
        self.sparks.clear()
        self.shrapnel.clear()

    def draw(self, surface, x, y, angle, elapsed, dt, shake_x=0.0, shake_y=0.0):
        px_center = x + shake_x
        py_center = y + shake_y

        if self.rng.random() < 0.85:
            self.smoke.append([
                x, y,
                self.rng.uniform(-55.0, 20.0),
                self.rng.uniform(-45.0, 30.0),
                self.rng.uniform(5.0, 11.0),
                self.rng.uniform(0.32, 0.65),
            ])

        alive_smoke = []
        for s in self.smoke:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] += 15.0 * dt
            s[5] -= dt
            if s[5] > 0.0:
                alpha = int(75 * min(1.0, s[5] * 2.2))
                rad = int(s[4])
                puff = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
                pygame.draw.circle(puff, (125, 122, 128, alpha), (rad + 1, rad + 1), rad)
                surface.blit(puff, (int(s[0] + shake_x) - rad, int(s[1] + shake_y) - rad))
                alive_smoke.append(s)
        self.smoke = alive_smoke

        rot = pygame.transform.rotate(self.body_sprite, -math.degrees(angle))
        rect = rot.get_rect(center=(int(round(px_center)), int(round(py_center))))
        surface.blit(rot, rect.topleft)

        cos_a, sin_a = math.cos(angle), math.sin(angle)

        def rot_pt(lx, ly):
            return (x + lx * cos_a - ly * sin_a, y + lx * sin_a + ly * cos_a)

        fuse_pts = [
            rot_pt(0, -56),
            rot_pt(16, -77),
            rot_pt(35, -74 + math.sin(elapsed * 24.0) * 5.0),
            rot_pt(48, -90 + math.cos(elapsed * 29.0) * 6.0),
        ]
        fuse_screen = [(int(fx + shake_x), int(fy + shake_y)) for fx, fy in fuse_pts]
        pygame.draw.aalines(surface, (165, 145, 118), False, fuse_screen)
        tip_x, tip_y = fuse_pts[-1]

        for _ in range(3):
            ang = self.rng.uniform(0.0, math.tau)
            spd = self.rng.uniform(100.0, 320.0)
            self.sparks.append([
                tip_x, tip_y,
                math.cos(ang) * spd - 60.0,
                math.sin(ang) * spd,
                self.rng.uniform(0.14, 0.34),
            ])

        alive_sparks = []
        for sp in self.sparks:
            sp[0] += sp[2] * dt
            sp[1] += sp[3] * dt
            sp[3] += 420.0 * dt
            sp[4] -= dt
            if sp[4] > 0.0:
                t = min(1.0, sp[4] * 3.5)
                col = (255, int(150 + 100 * t), int(55 + 140 * t))
                p_end = (int(sp[0] - sp[2] * 0.02 + shake_x), int(sp[1] - sp[3] * 0.02 + shake_y))
                p_cur = (int(sp[0] + shake_x), int(sp[1] + shake_y))
                pygame.draw.line(surface, col, p_end, p_cur, 2)
                alive_sparks.append(sp)
        self.sparks = alive_sparks

        pygame.draw.circle(surface, (255, 185, 80), (int(tip_x + shake_x), int(tip_y + shake_y)), 6)
        pygame.draw.circle(surface, (255, 250, 225), (int(tip_x + shake_x), int(tip_y + shake_y)), 2)

    def spawn_shrapnel(self, x, y):
        for _ in range(48):
            ang = self.rng.uniform(0.0, math.tau)
            spd = self.rng.uniform(240.0, 980.0)
            self.shrapnel.append([
                x, y,
                math.cos(ang) * spd,
                math.sin(ang) * spd,
                self.rng.uniform(0.0, math.tau),
                self.rng.uniform(-16.0, 16.0),
                self.rng.uniform(3.0, 8.0),
                self.rng.uniform(0.32, 0.72),
            ])

    def draw_shrapnel(self, surface, dt, shake_x=0.0, shake_y=0.0):
        gravity = 880.0
        alive = []
        for d in self.shrapnel:
            d[0] += d[2] * dt
            d[1] += d[3] * dt
            d[3] += gravity * dt
            d[4] += d[5] * dt
            d[7] -= dt
            if d[7] > 0.0:
                fade = min(1.0, d[7] * 2.1)
                col = (int(165 * fade + 60 * (1.0 - fade)), int(130 * fade), int(105 * fade))
                r = d[6]
                ca, sa = math.cos(d[4]), math.sin(d[4])
                pts = [
                    (int(d[0] + (lx * ca - ly * sa) + shake_x), int(d[1] + (lx * sa + ly * ca) + shake_y))
                    for lx, ly in ((-r, -r * 0.6), (r, -r * 0.4), (r * 0.7, r * 0.7), (-r * 0.8, r * 0.5))
                ]
                pygame.draw.polygon(surface, col, pts)
                alive.append(d)
        self.shrapnel = alive


def draw_midair_shockwave(surface, bx, by, t, shake_x=0.0, shake_y=0.0):
    cx = int(bx + shake_x)
    cy = int(by + shake_y)

    if t < 0.24:
        k = 1.0 - (t / 0.24)
        core_r = int(56 + (1.0 - k) * 300)
        core = pygame.Surface((core_r * 2 + 4, core_r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(core, (255, 245, 225, int(230 * (k ** 1.6))), (core_r + 2, core_r + 2), core_r)
        surface.blit(core, (cx - core_r - 2, cy - core_r - 2), special_flags=pygame.BLEND_RGB_ADD)

    wave_ease = 1.0 - ((1.0 - t) ** 2.6)
    r1 = int(42 + wave_ease * 1020)
    a1 = int(240 * ((1.0 - t) ** 1.7))
    thick1 = max(2, int(24 * (1.0 - t * 0.82)))
    if a1 > 4:
        s1 = pygame.Surface((r1 * 2 + thick1 * 2 + 8, r1 * 2 + thick1 * 2 + 8), pygame.SRCALPHA)
        m = r1 + thick1 + 4
        pygame.draw.circle(s1, (255, 236, 200, a1), (m, m), r1, thick1)
        pygame.draw.circle(s1, (255, 165, 95, int(a1 * 0.55)), (m, m), max(1, r1 - thick1), max(1, thick1 // 2))
        surface.blit(s1, (cx - m, cy - m), special_flags=pygame.BLEND_RGB_ADD)

    t2 = max(0.0, min(1.0, (t - 0.08) / 0.92))
    r2 = int(28 + (1.0 - ((1.0 - t2) ** 2.1)) * 645)
    a2 = int(160 * ((1.0 - t2) ** 2.0))
    if a2 > 4:
        s2 = pygame.Surface((r2 * 2 + 24, r2 * 2 + 24), pygame.SRCALPHA)
        m2 = r2 + 12
        pygame.draw.circle(s2, (255, 125, 55, a2), (m2, m2), r2, max(2, int(13 * (1.0 - t2))))
        surface.blit(s2, (cx - m2, cy - m2), special_flags=pygame.BLEND_RGB_ADD)


class ParticleSystem:
    def __init__(self, initial_target, ox, oy):
        tx, ty, tr, tg, tb = initial_target
        self.n = len(tx)
        self.tx = np.asarray(tx, dtype=np.float32)
        self.ty = np.asarray(ty, dtype=np.float32)
        self.tr = np.asarray(tr, dtype=np.float32)
        self.tg = np.asarray(tg, dtype=np.float32)
        self.tb = np.asarray(tb, dtype=np.float32)

        rng = np.random.default_rng()
        self.x = ox + rng.uniform(-32, 32, self.n).astype(np.float32)
        self.y = oy + rng.uniform(-32, 32, self.n).astype(np.float32)
        self.sx = self.x.copy()
        self.sy = self.y.copy()

        mode = np.arange(self.n) % 4
        self.r = np.where(mode == 0, 255.0, np.where(mode == 1, 255.0, np.where(mode == 2, 225.0, 175.0))).astype(np.float32)
        self.g = np.where(mode == 0, 240.0, np.where(mode == 1, 165.0, np.where(mode == 2, 95.0, 150.0))).astype(np.float32)
        self.b = np.where(mode == 0, 195.0, np.where(mode == 1, 75.0,  np.where(mode == 2, 45.0, 145.0))).astype(np.float32)
        self.sr, self.sg, self.sb = self.r.copy(), self.g.copy(), self.b.copy()

        ang = rng.uniform(0.0, math.tau, self.n).astype(np.float32)
        spd = rng.uniform(320.0, 1420.0, self.n).astype(np.float32)
        self.vx = np.cos(ang) * spd
        self.vy = np.sin(ang) * spd
        self.swirl_dir = rng.choice(np.array([-1.0, 1.0], dtype=np.float32), size=self.n)
        self.seed = rng.uniform(0, math.tau, self.n).astype(np.float32)
        self.morph_started = False

        self.rgb_buf = np.empty((self.n, 3), dtype=np.uint8)
        self.base_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.bw, self.bh = SCREEN_WIDTH // 8, SCREEN_HEIGHT // 8
        self.bloom_small = pygame.Surface((self.bw, self.bh))
        self.bloom_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.bloom_scaled = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.frame_counter = 0
        self.has_bloom = False

    def set_target(self, target_data):
        tx, ty, tr, tg, tb = target_data
        self.tx = np.asarray(tx, dtype=np.float32)
        self.ty = np.asarray(ty, dtype=np.float32)
        self.tr = np.asarray(tr, dtype=np.float32)
        self.tg = np.asarray(tg, dtype=np.float32)
        self.tb = np.asarray(tb, dtype=np.float32)
        self.morph_started = False

    def trigger_blast(self, ox, oy):
        rng = np.random.default_rng()
        ang = rng.uniform(0.0, math.tau, self.n).astype(np.float32)
        spd = rng.uniform(380.0, 1480.0, self.n).astype(np.float32)
        self.vx = np.cos(ang) * spd + (self.x - ox) * 1.4
        self.vy = np.sin(ang) * spd + (self.y - oy) * 1.4
        mode = np.arange(self.n) % 4
        self.r = np.where(mode == 0, 255.0, np.where(mode == 1, 255.0, np.where(mode == 2, 225.0, 175.0))).astype(np.float32)
        self.g = np.where(mode == 0, 240.0, np.where(mode == 1, 165.0, np.where(mode == 2, 95.0, 150.0))).astype(np.float32)
        self.b = np.where(mode == 0, 195.0, np.where(mode == 1, 75.0,  np.where(mode == 2, 45.0, 145.0))).astype(np.float32)
        self.morph_started = False

    def update(self, mode, elapsed, dt, progress):
        if mode == "dispersing":
            drag = math.exp(-3.1 * dt)
            self.vy += 280.0 * dt
            self.x += self.vx * dt + np.sin(elapsed * 4.0 + self.seed) * 34.0 * dt
            self.y += self.vy * dt + np.cos(elapsed * 4.0 + self.seed) * 34.0 * dt
            self.vx *= drag
            self.vy *= drag
            self.morph_started = False
        elif mode == "locked":
            self.x[:] = self.tx
            self.y[:] = self.ty
            self.r[:] = self.tr
            self.g[:] = self.tg
            self.b[:] = self.tb
        else:
            if not self.morph_started:
                self.sx[:] = self.x
                self.sy[:] = self.y
                self.sr[:] = self.r
                self.sg[:] = self.g
                self.sb[:] = self.b
                self.morph_started = True

            stagger = (self.seed / math.tau) * 0.14
            local_t = np.clip((progress - stagger) / (1.0 - 0.14), 0.0, 1.0)
            ease = local_t * local_t * (3.0 - 2.0 * local_t)
            ease = 1.0 - (1.0 - ease) ** 1.65

            dx = self.tx - self.sx
            dy = self.ty - self.sy
            env = np.sin(local_t * math.pi)
            swirl_px = (1.0 - local_t) * env * 78.0 * self.swirl_dir
            inv_dist = 1.0 / (np.hypot(dx, dy) + 1e-4)
            nx = -dy * inv_dist
            ny = dx * inv_dist

            self.x = self.sx + dx * ease + nx * swirl_px
            self.y = self.sy + dy * ease + ny * swirl_px

            col_t = np.clip(progress * 1.35, 0.0, 1.0)
            col_e = col_t * col_t * (3.0 - 2.0 * col_t)
            self.r = self.sr + (self.tr - self.sr) * col_e
            self.g = self.sg + (self.tg - self.sg) * col_e
            self.b = self.sb + (self.tb - self.sb) * col_e

    def draw(self, surface, particle_scale=1.0, bloom_scale=1.0, allow_bloom=True, shake_x=0.0, shake_y=0.0):
        self.frame_counter += 1
        gain = BRIGHTNESS * particle_scale

        self.rgb_buf[:, 0] = np.clip(self.r * gain, 0, 255).astype(np.uint8)
        self.rgb_buf[:, 1] = np.clip(self.g * gain, 0, 255).astype(np.uint8)
        self.rgb_buf[:, 2] = np.clip(self.b * gain, 0, 255).astype(np.uint8)

        self.base_surf.fill(BLACK)
        buf = pygame.surfarray.pixels3d(self.base_surf)
        xs = np.clip(np.rint(self.x + shake_x).astype(np.int32), 0, SCREEN_WIDTH - 1)
        ys = np.clip(np.rint(self.y + shake_y).astype(np.int32), 0, SCREEN_HEIGHT - 1)
        buf[xs, ys] = self.rgb_buf
        del buf

        surface.blit(self.base_surf, (0, 0))

        if BLOOM_ENABLED and allow_bloom and bloom_scale > 0.02 and particle_scale > 0.02:
            if not self.has_bloom or (self.frame_counter % BLOOM_INTERVAL) == 0:
                pygame.transform.smoothscale(self.base_surf, (self.bw, self.bh), self.bloom_small)
                b_arr = pygame.surfarray.pixels3d(self.bloom_small)
                b_arr[np.max(b_arr, axis=-1) <= 110] = 0
                del b_arr
                pygame.transform.smoothscale(self.bloom_small, (SCREEN_WIDTH, SCREEN_HEIGHT), self.bloom_surf)
                self.has_bloom = True

            scale = min(1.0, BLOOM_GAIN * bloom_scale)
            src_arr = pygame.surfarray.pixels3d(self.bloom_surf)
            dst_arr = pygame.surfarray.pixels3d(self.bloom_scaled)
            np.multiply(src_arr, scale, out=dst_arr, casting="unsafe")
            del src_arr, dst_arr
            surface.blit(self.bloom_scaled, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


eyes_img, eyes_ox, eyes_oy, _, _ = load_fitted_image(EYES_PATH, "eyes")
if eyes_img is None:
    eyes_img = build_procedural_eyes_surface()
    eyes_ox, eyes_oy = 0, 0
eyes_overlay = eyes_img.copy()
eyes_target = build_target_points_from_surface(eyes_img, eyes_ox, eyes_oy, eyes_img.get_width(), eyes_img.get_height(), seed=42, label="eyes")
eyes_cracks = generate_crack_branches(
    eyes_ox + eyes_img.get_width() * 0.5,
    eyes_oy + eyes_img.get_height() * 0.5,
    max(eyes_img.get_width(), eyes_img.get_height()) * 0.55,
    seed=211,
)

pic2_img, pic2_ox, pic2_oy, _, _ = load_fitted_image(SECOND_PIC_PATH, "prisheekaaa")
pic2_overlay = pic2_img.copy() if pic2_img is not None else None
pic2_target = build_target_points_from_surface(pic2_img, pic2_ox, pic2_oy, pic2_img.get_width() if pic2_img else 0, pic2_img.get_height() if pic2_img else 0, seed=77, label=SECOND_PIC_PATH)
pic2_cracks = generate_crack_branches(
    (pic2_ox + pic2_img.get_width() * 0.5) if pic2_img else DETONATE_X,
    (pic2_oy + pic2_img.get_height() * 0.5) if pic2_img else DETONATE_Y,
    max(pic2_img.get_width(), pic2_img.get_height()) * 0.55 if pic2_img else 630.0,
    seed=307,
)

message_target = build_text_target_points(FINAL_MESSAGE, seed=99)

bomb = IronBomb()
ps = None

state = "throwing"
elapsed = 0.0
bomb_x = -100.0
bomb_y = SCREEN_HEIGHT * 0.56
bomb_vx = 1020.0
bomb_vy = -490.0
bomb_angle = -0.35
impact_x = DETONATE_X
impact_y = DETONATE_Y
shake_amp = 0.0
smooth_fps = float(TARGET_FPS)


def reset_sim():
    global state, elapsed, bomb_x, bomb_y, bomb_vx, bomb_vy, bomb_angle, shake_amp, ps
    state = "throwing"
    elapsed = 0.0
    bomb_x = -100.0
    bomb_y = SCREEN_HEIGHT * 0.56
    bomb_vx = 1020.0
    bomb_vy = -490.0
    bomb_angle = -0.35
    shake_amp = 0.0
    bomb.reset()
    ps = None
    start_bg_music()


running = True
while running:
    raw_dt = clock.tick(TARGET_FPS) / 1000.0
    dt = min(0.05, max(0.001, raw_dt))
    smooth_fps = smooth_fps * 0.9 + (1.0 / dt) * 0.1

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                running = False
            elif event.key == pygame.K_SPACE:
                reset_sim()
            elif event.key == pygame.K_LEFTBRACKET:
                BRIGHTNESS = max(0.5, BRIGHTNESS - 0.05)
            elif event.key == pygame.K_RIGHTBRACKET:
                BRIGHTNESS = min(2.5, BRIGHTNESS + 0.05)
            elif event.key == pygame.K_g:
                BLOOM_ENABLED = not BLOOM_ENABLED
            elif event.key == pygame.K_m:
                try:
                    cur = pygame.mixer.music.get_volume()
                    pygame.mixer.music.set_volume(0.0 if cur > 0.0 else MUSIC_VOLUME)
                except Exception:
                    pass

    screen.fill(BLACK)
    elapsed += dt

    if shake_amp > 0.1:
        shake_x = random.uniform(-shake_amp, shake_amp)
        shake_y = random.uniform(-shake_amp, shake_amp)
        shake_amp *= math.exp(-9.5 * dt)
    else:
        shake_x = shake_y = 0.0

    if state == "throwing":
        bomb_vy += 760.0 * dt
        bomb_x += bomb_vx * dt
        bomb_y += bomb_vy * dt
        bomb_angle += 10.5 * dt
        bomb.draw(screen, bomb_x, bomb_y, bomb_angle, elapsed, dt, shake_x, shake_y)
        if bomb_x >= DETONATE_X or (bomb_vy > 0.0 and bomb_y >= DETONATE_Y):
            impact_x, impact_y = bomb_x, bomb_y
            shake_amp = 24.0
            bomb.spawn_shrapnel(impact_x, impact_y)
            ps = ParticleSystem(eyes_target, impact_x, impact_y)
            state = "dispersing_eyes"
            elapsed = 0.0

    elif state == "dispersing_eyes":
        t = min(1.0, elapsed / DISPERSE_DURATION)
        draw_midair_shockwave(screen, impact_x, impact_y, t, shake_x, shake_y)
        bomb.draw_shrapnel(screen, dt, shake_x, shake_y)
        ps.update("dispersing", elapsed, dt, 0.0)
        ps.draw(screen, 1.0, 1.2, smooth_fps >= 25.0, shake_x, shake_y)
        if elapsed >= DISPERSE_DURATION:
            ps.set_target(eyes_target)
            state = "morphing_eyes"
            elapsed = 0.0

    elif state == "morphing_eyes":
        progress = min(1.0, elapsed / MORPH_DURATION)
        ps.update("morphing", elapsed, dt, progress)
        ps.draw(screen, 1.0, 1.0 - progress * 0.65, smooth_fps >= 25.0, shake_x, shake_y)
        if progress >= 1.0:
            state = "revealing_eyes"
            elapsed = 0.0

    elif state == "revealing_eyes":
        reveal = smoothstep(elapsed / IMAGE_FADE_DURATION)
        ps.update("locked", elapsed, dt, 1.0)
        ps.draw(screen, 1.0 - reveal * 0.65, max(0.0, 0.35 * (1.0 - reveal)), smooth_fps >= 25.0)
        eyes_overlay.set_alpha(int(255 * reveal))
        screen.blit(eyes_overlay, (int(eyes_ox), int(eyes_oy)))
        if elapsed >= IMAGE_FADE_DURATION:
            state = "hold_eyes"
            elapsed = 0.0

    elif state == "hold_eyes":
        screen.blit(eyes_img, (int(eyes_ox), int(eyes_oy)))
        if elapsed >= HOLD_EYES_DURATION:
            state = "cracking_eyes"
            elapsed = 0.0

    elif state == "cracking_eyes":
        p = min(1.0, elapsed / CRACK_DURATION)
        tremor = (1.5 + p * 6.5) * math.sin(elapsed * 75.0)
        draw_cracking_image(screen, eyes_img, eyes_ox, eyes_oy, eyes_cracks, p, tremor, tremor * 0.6)
        if elapsed >= CRACK_DURATION:
            shake_amp = 22.0
            bomb.spawn_shrapnel(DETONATE_X, DETONATE_Y)
            ps.trigger_blast(DETONATE_X, DETONATE_Y)
            state = "blast_to_pic2"
            elapsed = 0.0

    elif state == "blast_to_pic2":
        t = min(1.0, elapsed / DISPERSE_DURATION)
        draw_midair_shockwave(screen, DETONATE_X, DETONATE_Y, t, shake_x, shake_y)
        bomb.draw_shrapnel(screen, dt, shake_x, shake_y)
        ps.update("dispersing", elapsed, dt, 0.0)
        ps.draw(screen, 1.0, 1.25, smooth_fps >= 25.0, shake_x, shake_y)
        if elapsed >= DISPERSE_DURATION:
            ps.set_target(pic2_target)
            state = "morphing_pic2"
            elapsed = 0.0

    elif state == "morphing_pic2":
        progress = min(1.0, elapsed / MORPH_DURATION)
        ps.update("morphing", elapsed, dt, progress)
        ps.draw(screen, 1.0, 1.0 - progress * 0.65, smooth_fps >= 25.0, shake_x, shake_y)
        if progress >= 1.0:
            state = "revealing_pic2" if pic2_overlay is not None else "hold_pic2"
            elapsed = 0.0

    elif state == "revealing_pic2":
        reveal = smoothstep(elapsed / IMAGE_FADE_DURATION)
        ps.update("locked", elapsed, dt, 1.0)
        ps.draw(screen, 1.0 - reveal * 0.65, max(0.0, 0.35 * (1.0 - reveal)), smooth_fps >= 25.0)
        pic2_overlay.set_alpha(int(255 * reveal))
        screen.blit(pic2_overlay, (int(pic2_ox), int(pic2_oy)))
        if elapsed >= IMAGE_FADE_DURATION:
            state = "hold_pic2"
            elapsed = 0.0

    elif state == "hold_pic2":
        if pic2_img is not None:
            screen.blit(pic2_img, (int(pic2_ox), int(pic2_oy)))
        else:
            ps.draw(screen, 1.0, 0.25, smooth_fps >= 25.0)
        if elapsed >= HOLD_SECOND_PIC_DURATION:
            if pic2_img is not None:
                state = "cracking_pic2"
                elapsed = 0.0
            else:
                shake_amp = 26.0
                bomb.spawn_shrapnel(DETONATE_X, DETONATE_Y)
                ps.trigger_blast(DETONATE_X, DETONATE_Y)
                state = "blast_to_message"
                elapsed = 0.0

    elif state == "cracking_pic2":
        p = min(1.0, elapsed / CRACK_DURATION)
        tremor = (1.8 + p * 7.0) * math.sin(elapsed * 82.0)
        draw_cracking_image(screen, pic2_img, pic2_ox, pic2_oy, pic2_cracks, p, tremor, tremor * 0.6)
        if elapsed >= CRACK_DURATION:
            shake_amp = 26.0
            bomb.spawn_shrapnel(DETONATE_X, DETONATE_Y)
            ps.trigger_blast(DETONATE_X, DETONATE_Y)
            state = "blast_to_message"
            elapsed = 0.0

    elif state == "blast_to_message":
        t = min(1.0, elapsed / DISPERSE_DURATION)
        draw_midair_shockwave(screen, DETONATE_X, DETONATE_Y, t, shake_x, shake_y)
        bomb.draw_shrapnel(screen, dt, shake_x, shake_y)
        ps.update("dispersing", elapsed, dt, 0.0)
        ps.draw(screen, 1.0, 1.3, smooth_fps >= 25.0, shake_x, shake_y)
        if elapsed >= DISPERSE_DURATION:
            ps.set_target(message_target)
            state = "morphing_message"
            elapsed = 0.0

    elif state == "morphing_message":
        progress = min(1.0, elapsed / FINAL_MORPH_DURATION)
        ps.update("morphing", elapsed, dt, progress)
        ps.draw(screen, 1.15, 0.95, smooth_fps >= 25.0, shake_x, shake_y)
        if progress >= 1.0:
            state = "final_message"
            elapsed = 0.0

    elif state == "final_message":
        ps.update("locked", elapsed, dt, 1.0)
        ps.draw(screen, 1.20, 0.75, smooth_fps >= 25.0)

    pygame.display.flip()

pygame.quit()
sys.exit()