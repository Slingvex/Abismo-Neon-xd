#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=======================================================================
   A B I S M O   N E O N      roguelite de disparos twin-stick
=======================================================================
 Un solo archivo, sin imagenes ni sonidos externos: todo se dibuja y se
 sintetiza por codigo.

   Requisitos :  Python 3.8+  y  pygame 2.x      (pip install pygame)
   Ejecutar   :  python abismo_neon.py
   Pruebas    :  python abismo_neon.py --debug
               F5 mejora gratis  F6 llamar al jefe  F7 matar al jefe
               F8 especial listo  F9 sube los modulos  F10 ir al SECTOR NÉBULA

 CONTROLES
   WASD / Flechas ... mover              Raton ........... apuntar
   Clic izq / J ..... disparar           F ............... disparo automatico
   ESPACIO / SHIFT .. dash (invulnerable un instante)
   E / Q / clic der. habilidad especial (cuando la barra esta llena)
   P / ESC .......... pausa              F11 ............. pantalla completa
   F3 ............... FPS                F12 ............. captura
=======================================================================
"""
import math
import random
import json
import os
import sys
import array
import threading
import time
import colorsys

try:
    import pygame
except ImportError:
    print("Falta pygame. Instálalo con:   pip install pygame")
    sys.exit(1)

W, H = 1280, 720
FPS = 60
ARENA = 3400
CELL = 96
STAGE_TIME = 100.0
TAU = math.tau
DEBUG = "--debug" in sys.argv

# PyInstaller-compatible save file location
# Save to %LOCALAPPDATA%/AbismoNeon/ on Windows, or a user dir on other OS
# Use pathlib for cross-platform path handling
from pathlib import Path  # noqa: E402 (import after app init is fine for single-file apps)

if getattr(sys, 'frozen', False):
    # Running in PyInstaller bundle
    base_dir = Path(sys._MEIPASS) if hasattr(sys, '_MEIPASS') else Path(__file__).parent
else:
    base_dir = Path(__file__).parent

# User directory for save files (AppData/Local on Windows, or home/.local on others)
save_dir = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local'))) / 'AbismoNeon'
save_dir.mkdir(parents=True, exist_ok=True)
SAVE_FILE = save_dir / 'abismo_neon_save.json'

rnd = random.random
uni = random.uniform


# =====================================================================
#  1. UTILIDADES
# =====================================================================
def clamp(v, a, b):
    return a if v < a else (b if v > b else v)


def ang_diff(a, b):
    return (b - a + math.pi) % TAU - math.pi


def cmul(c, k):
    return (clamp(int(c[0] * k), 0, 255), clamp(int(c[1] * k), 0, 255), clamp(int(c[2] * k), 0, 255))


def cmix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def seg_dist(px, py, x1, y1, x2, y2):
    dx = x2 - x1
    dy = y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-6:
        return math.hypot(px - x1, py - y1)
    t = clamp(((px - x1) * dx + (py - y1) * dy) / l2, 0.0, 1.0)
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def poly(x, y, r, n, rot, inner=1.0):
    pts = []
    if inner != 1.0:
        for i in range(n * 2):
            rr = r if i % 2 == 0 else r * inner
            a = rot + i * math.pi / n
            pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
    else:
        for i in range(n):
            a = rot + i * TAU / n
            pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
    return pts


def xp_needed(lv):
    return int(5 + 2.6 * lv + 0.22 * lv * lv)


_fonts = {}
_texts = {}


def get_font(size):
    f = _fonts.get(size)
    if f is None:
        f = _fonts[size] = pygame.font.Font(None, size)
    return f


def render_text(txt, size, color):
    key = (txt, size, color)
    s = _texts.get(key)
    if s is None:
        if len(_texts) > 1500:
            _texts.clear()
        s = _texts[key] = get_font(size).render(txt, True, color)
    return s


def draw_text(surf, txt, size, color, x, y, anchor="topleft", shadow=True):
    s = render_text(txt, size, color)
    r = s.get_rect()
    setattr(r, anchor, (int(x), int(y)))
    if shadow:
        surf.blit(render_text(txt, size, (0, 0, 0)), (r.x + 2, r.y + 2))
    surf.blit(s, r)
    return r


_glows = {}
GFX_HI = False


def glow_surf(radius, color):
    if GFX_HI:
        r = max(4, int(radius))
        c = (int(color[0]), int(color[1]), int(color[2]))
    else:
        r = max(4, int(radius) // 4 * 4)
        c = (color[0] // 16 * 16, color[1] // 16 * 16, color[2] // 16 * 16)
    key = (r, c, GFX_HI)
    s = _glows.get(key)
    if s is None:
        s = pygame.Surface((r * 2, r * 2))
        s.fill((0, 0, 0))
        step = 1 if GFX_HI else (2 if r > 24 else 1)
        for i in range(r, 0, -step):
            k = (1.0 - i / r) ** 2
            pygame.draw.circle(s, (int(c[0] * k), int(c[1] * k), int(c[2] * k)), (r, r), i)
        _glows[key] = s
    return s


def add_glow(surf, x, y, radius, color):
    g = glow_surf(min(radius, 220), color)
    surf.blit(g, (int(x) - g.get_width() // 2, int(y) - g.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)


def apply_bloom(surf, amount=0.9, div=4):
    """Resplandor global: reduce, desenfoca y vuelve a sumar la imagen (bloom)."""
    w, h = surf.get_size()
    sw, sh = max(2, w // div), max(2, h // div)
    small = pygame.transform.smoothscale(surf, (sw, sh))
    tiny = pygame.transform.smoothscale(small, (max(2, sw // 2), max(2, sh // 2)))
    blurred = pygame.transform.smoothscale(tiny, (sw, sh))
    big = pygame.transform.scale(blurred, (w, h))
    k = int(clamp(amount, 0.0, 1.0) * 255)
    big.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
    surf.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


# ---------------------------------------------------------------------
#  Fondo parallax: capas espaciales generadas por codigo
# ---------------------------------------------------------------------
STAR_LAYERS = (
    # profundidad respecto a la camara, n de estrellas, lado px, brillo, parpadeo
    (0.14, 120, 1, 0.55, 1.2),
    (0.30, 72, 2, 0.85, 1.8),
    (0.52, 40, 2, 1.15, 2.7),
)
NEB_LAYERS = (
    # profundidad, n de manchas, radio min/max (relativo), intensidad
    (0.05, 6, 0.30, 0.60, 0.070),
    (0.13, 5, 0.22, 0.45, 0.050),
)


def soft_disc(radius, color, rings=14):
    """Circulo gigante de borde difuso, horneado una sola vez."""
    r = max(6, int(radius))
    s = pygame.Surface((r * 2, r * 2))
    s.fill((0, 0, 0))
    for i in range(rings, 0, -1):
        f = i / float(rings)
        pygame.draw.circle(s, cmul(color, (1.0 - f) ** 2.2), (r, r), max(1, int(r * f)))
    return s


def make_nebula(w, h, color, seed, blobs, rmin, rmax, inten):
    """Hornea una capa de nebulosa con manchas de circulos enormes y aditivos."""
    g = random.Random(seed)
    low = pygame.Surface((max(8, w // 4), max(8, h // 4)))
    low.fill((0, 0, 0))
    lw, lh = low.get_size()
    base = min(lw, lh)
    for _ in range(blobs):
        rad = int(base * g.uniform(rmin, rmax))
        blob = soft_disc(rad, cmul(color, inten * g.uniform(0.5, 1.3)))
        bx = g.uniform(0, lw)
        by = g.uniform(0, lh)
        for _ in range(3):
            px = int(bx + g.uniform(-rad * 0.5, rad * 0.5)) - rad
            py = int(by + g.uniform(-rad * 0.5, rad * 0.5)) - rad
            for dx in (-lw, 0, lw):
                for dy in (-lh, 0, lh):
                    if px + dx < lw and px + dx + 2 * rad > 0 and py + dy < lh and py + dy + 2 * rad > 0:
                        low.blit(blob, (px + dx, py + dy), special_flags=pygame.BLEND_RGB_ADD)
    return pygame.transform.smoothscale(low, (w, h))


def blit_tiled_add(dst, tex, ox, oy):
    """Pega una textura repetida con scroll, sumando luz (BLEND_RGB_ADD)."""
    tw, th = tex.get_size()
    dw, dh = dst.get_size()
    x = -(int(ox) % tw)
    while x < dw:
        y = -(int(oy) % th)
        while y < dh:
            dst.blit(tex, (x, y), special_flags=pygame.BLEND_RGB_ADD)
            y += th
        x += tw


def draw_bar(s, x, y, w, h, frac, col, back=(18, 20, 34), border=(190, 200, 255)):
    frac = clamp(frac, 0.0, 1.0)
    pygame.draw.rect(s, back, (x, y, w, h))
    if frac > 0:
        pygame.draw.rect(s, col, (x, y, int(w * frac), h))
    if border:
        pygame.draw.rect(s, border, (x, y, w, h), 1)


def draw_panel(s, rect, alpha=190, border=None, fill=(8, 10, 26)):
    surf = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
    surf.fill((fill[0], fill[1], fill[2], alpha))
    s.blit(surf, (rect[0], rect[1]))
    if border:
        pygame.draw.rect(s, border, rect, 2, border_radius=6)


# =====================================================================
#  2. GUARDADO
# =====================================================================
DEFAULT_SAVE = {
    "frag": 0,
    "meta": {"hp": 0, "dmg": 0, "spd": 0, "magnet": 0, "xp": 0, "luck": 0, "regen": 0, "revive": 0, "start": 0},
    "unlocked": ["vanguardia"],
    "ach": [],
    "best": {"time": 0, "kills": 0, "score": 0, "stage": 0},
    "stats": {"runs": 0, "kills": 0, "bosses": 0, "wins": 0, "buys": 0},
    "opts": {"sfx": 0.7, "music": 0.45, "shake": 1.0, "quality": 0, "autofire": False,
             "dmgnum": True, "fullscreen": False, "force_gfx": False, "diff": 0, "last": "vanguardia"},
}


def _merge(dst, src):
    for k, v in src.items():
        if k not in dst:
            continue
        if isinstance(dst[k], dict) and isinstance(v, dict):
            _merge(dst[k], v)
        elif type(v) is type(dst[k]) or (isinstance(v, (int, float)) and isinstance(dst[k], (int, float))
                                          and not isinstance(v, bool) and not isinstance(dst[k], bool)):
            dst[k] = v
    # quality se usa como indice de tuplas de 4 elementos: se acota siempre
    q = dst.get("quality")
    if isinstance(q, (int, float)) and not isinstance(q, bool):
        dst["quality"] = int(clamp(q, 0, 3))


def load_save():
    data = json.loads(json.dumps(DEFAULT_SAVE))
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            _merge(data, json.load(f))
    except Exception:
        pass
    # el indice de calidad nunca puede salirse de la tabla de calidades
    q = data["opts"].get("quality", 0)
    if not isinstance(q, (int, float)) or isinstance(q, bool):
        q = 0
    data["opts"]["quality"] = int(clamp(q, 0, 3))
    return data


def save_game(data):
    try:
        os.makedirs(os.path.dirname(SAVE_FILE), exist_ok=True)
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception as e:
        print("ERROR al guardar la partida en %s: %s" % (SAVE_FILE, e))


# =====================================================================
#  3. AUDIO (todo sintetizado por codigo)
# =====================================================================
def _tone(sr, f0, f1, dur, wave="sine", vol=0.5, decay=2.0, noise=0.0, attack=0.004):
    n = max(1, int(sr * dur))
    out = [0.0] * n
    ph = 0.0
    na = max(1, int(sr * attack))
    sin = math.sin
    for i in range(n):
        t = i / n
        ph += (f0 + (f1 - f0) * t) / sr
        p = ph % 1.0
        if wave == "sine":
            s = sin(p * TAU)
        elif wave == "square":
            s = 1.0 if p < 0.5 else -1.0
        elif wave == "saw":
            s = p * 2.0 - 1.0
        else:
            s = 4.0 * abs(p - 0.5) - 1.0
        if noise:
            s = s * (1.0 - noise) + (rnd() * 2.0 - 1.0) * noise
        env = (1.0 - t) ** decay
        if i < na:
            env *= i / na
        out[i] = s * env * vol
    return out


def _noise(sr, dur, vol=0.5, decay=2.0, lp=1.0, hp=False):
    n = max(1, int(sr * dur))
    out = [0.0] * n
    y = 0.0
    for i in range(n):
        x = rnd() * 2.0 - 1.0
        y += lp * (x - y)
        out[i] = (x - y if hp else y) * ((1.0 - i / n) ** decay) * vol
    return out


def _mix(*parts):
    n = max(len(p) for p in parts)
    out = [0.0] * n
    for p in parts:
        for i, v in enumerate(p):
            out[i] += v
    return out


def _seq(sr, notes, step, wave="square", vol=0.3, decay=1.5):
    out = []
    for f in notes:
        out += _tone(sr, f, f, step, wave, vol, decay)
    return out


def make_music(sr, bpm, chords, o):
    step = int(sr * 60.0 / bpm / 4.0)
    steps = 64
    total = step * steps
    buf = [0.0] * total
    sin = math.sin
    exp = math.exp
    seq = (0, 1, 2, 3, 2, 1, 3, 2)
    prev = 0.0

    def mt(m):
        return 440.0 * 2.0 ** ((m - 69) / 12.0)

    def wav(ph, kind):
        if kind == "sine":
            return sin(ph * TAU)
        if kind == "square":
            return 1.0 if ph < 0.5 else -1.0
        if kind == "saw":
            return ph * 2.0 - 1.0
        if kind == "pulse":
            return 1.0 if ph < 0.28 else -1.0
        return 4.0 * abs(ph - 0.5) - 1.0

    for s in range(steps):
        bar, k = divmod(s, 16)
        ch = chords[bar % len(chords)]
        base = s * step
        room = total - base
        if k == 0 and o["pad"]:
            ln = min(step * 16, room)
            f1, f2, f3 = mt(ch[1]), mt(ch[2]), mt(ch[3])
            for i in range(ln):
                t = i / sr
                env = min(1.0, i / 3000.0, (ln - i) / 3000.0)
                buf[base + i] += (sin(TAU * f1 * t) + sin(TAU * f2 * t) + sin(TAU * f3 * t)) * o["pad"] * env
                ra = o.get("pad_hi")
                if ra:
                    buf[base + i] += sin(TAU * (f1 * 2.0) * t) * ra * env
        if k % 2 == 0:
            f = mt(ch[0] + (12 if (k // 2) % 4 == 3 and o["drums"] else 0))
            ln = min(step * 2, room)
            for i in range(ln):
                ph = (i / sr * f) % 1.0
                env = 1.0 - 0.7 * i / (step * 2)
                buf[base + i] += (sin(ph * TAU) * 0.8 + (ph * 2.0 - 1.0) * o["bass_saw"]) * env * 0.26
        tones = (ch[1] + 12, ch[2] + 12, ch[3] + 12, ch[1] + 24, ch[2] + 24, ch[3] + 24)
        aseq = o.get("arp_seq", seq)
        sw = o.get("swing", 0.0)
        if sw:
            if o["arp"] == 16:
                off = int(step * sw) if k % 2 else 0
            else:
                off = int(step * sw) if k % 4 == 2 else 0
        else:
            off = 0
        abase = base + off
        aroom = total - abase
        if aroom > 0 and (o["arp"] == 16 or k % 2 == 0):
            f = mt(tones[aseq[k % len(aseq)] % len(tones)])
            tot = min(step * (1 if o["arp"] == 16 else 2), aroom)
            for i in range(tot):
                ph = (i / sr * f) % 1.0
                w = wav(ph, o["wave"])
                buf[abase + i] += w * (1.0 - i / tot) ** 2 * o["arp_vol"]
        ld = o.get("lead")
        if ld and k % 2 == 0:
            note = ld[(bar * 8 + k // 2) % len(ld)]
            if note is not None:
                f = mt(tones[note % len(tones)])
                loff = int(step * sw) if (sw and k % 4 == 2) else 0
                lbase = base + loff
                tot = min(int(step * o.get("lead_len", 3.0)), total - lbase)
                if tot > 0:
                    lw = o.get("lead_wave", "tri")
                    lv = o.get("lead_vol", 0.01)
                    for i in range(tot):
                        ph = (i / sr * f) % 1.0
                        env = min(1.0, i / 300.0) * (1.0 - i / tot) ** 1.4
                        buf[lbase + i] += wav(ph, lw) * env * lv
                    ev = o.get("lead_echo", 0.0)
                    ebase = lbase + int(step * 3)
                    if ev and ebase < total:
                        etot = min(tot, total - ebase)
                        for i in range(etot):
                            ph = (i / sr * f) % 1.0
                            env = min(1.0, i / 300.0) * (1.0 - i / etot) ** 1.4
                            buf[ebase + i] += wav(ph, lw) * env * lv * ev
        shv = o.get("shimmer", 0.0)
        if shv and k in (4, 12):
            f = mt((ch[2] + 24) if k == 4 else (ch[3] + 24))
            tot = min(int(step * 3.5), room)
            for i in range(tot):
                ph = (i / sr * f) % 1.0
                buf[base + i] += sin(ph * TAU) * (1.0 - i / tot) ** 2 * shv
        wa = o.get("wash", 0.0)
        if wa and k == 0:
            ln = min(step * 16, room)
            y = 0.0
            for i in range(ln):
                x = rnd() * 2.0 - 1.0
                y += 0.08 * (x - y)
                buf[base + i] += y * (1.0 - i / ln) ** 2 * wa
        hv = o.get("heart", 0.0)
        if hv and k in (0, 6):
            ln = min(int(sr * 0.24), room)
            ph = 0.0
            for i in range(ln):
                t = i / sr
                ph += (50.0 + 34.0 * exp(-t * 30.0)) / sr
                buf[base + i] += sin(ph * TAU) * exp(-t * 13.0) * hv
        d = o["drums"]
        if d:
            if k % 4 == 0:
                ph = 0.0
                for i in range(min(int(sr * 0.17), room)):
                    t = i / sr
                    ph += (45.0 + 140.0 * exp(-t * 22.0)) / sr
                    buf[base + i] += sin(ph * TAU) * exp(-t * 12.0) * 0.5
            if d >= 2 and k in (4, 12):
                for i in range(min(int(sr * 0.14), room)):
                    t = i / sr
                    buf[base + i] += ((rnd() * 2.0 - 1.0) * 0.5 + sin(TAU * 190.0 * t) * 0.5) * exp(-t * 24.0) * 0.2
            if (d == 1 and k % 4 == 2) or (d == 2 and k % 2 == 1) or d == 3:
                for i in range(min(int(sr * 0.045), room)):
                    t = i / sr
                    x = rnd() * 2.0 - 1.0
                    buf[base + i] += (x - prev) * exp(-t * 70.0) * 0.06
                    prev = x
    out = array.array("h", [0]) * total
    for i in range(total):
        out[i] = int(math.tanh(buf[i] * 1.5) * 25000)
    return out


# Cada sector tiene su propia pista: mismo motor y paleta, distinto caracter.
# arp_seq/lead usan los tonos del acorde: 0-2 fundamental/tercera/quinta, 3-5 una octava arriba.
MUSIC_DEFS = [
    ("menu", 92, [(45, 57, 60, 64), (41, 53, 57, 60), (48, 60, 64, 67), (43, 55, 59, 62)],
     dict(pad=0.05, bass_saw=0.0, arp=8, wave="tri", arp_vol=0.16, drums=0)),
    # 1. ALFA: synthwave limpio, melodía heroica y brillo suave.
    ("alfa", 122, [(45, 57, 60, 64), (41, 53, 57, 60), (48, 60, 64, 67), (43, 55, 59, 62)],
     dict(pad=0.035, bass_saw=0.20, arp=16, wave="pulse", arp_vol=0.075, drums=2,
          arp_seq=(0, 1, 2, 3, 2, 1, 0, 1),
          lead=(2, None, 1, None, 3, None, 2, 1), lead_wave="tri", lead_vol=0.065,
          lead_echo=0.28, shimmer=0.014)),
    # 2. BETA: fundición industrial, arpegio de sierra y aire metálico.
    ("beta", 140, [(38, 50, 53, 57), (34, 46, 50, 53), (41, 53, 57, 60), (36, 48, 52, 55)],
     dict(pad=0.028, bass_saw=0.55, arp=16, wave="saw", arp_vol=0.055, drums=2,
          arp_seq=(0, 0, 1, 0, 2, 1, 0, 2), wash=0.05,
          lead=(0, None, 0, 1, None, 2, None, 1), lead_wave="square", lead_vol=0.040,
          lead_echo=0.12)),
    # 3. GAMMA: jardín espectral, balanceo ternario y cristales.
    ("gamma", 112, [(40, 52, 55, 59), (36, 48, 52, 55), (43, 55, 59, 62), (38, 50, 54, 57)],
     dict(pad=0.05, bass_saw=0.10, arp=8, wave="tri", arp_vol=0.12, drums=1,
          swing=0.20, arp_seq=(0, 2, 3, 1, 2, 0, 1, 3),
          lead=(3, None, 2, None, 1, None, 2, None), lead_wave="sine", lead_vol=0.055,
          lead_echo=0.38, shimmer=0.032, pad_hi=0.010)),
    # 4. DELTA: forja solar, arpegio cuadrado y metales con eco.
    ("delta", 132, [(48, 60, 63, 67), (44, 56, 60, 63), (51, 63, 67, 70), (46, 58, 62, 65)],
     dict(pad=0.04, bass_saw=0.38, arp=16, wave="square", arp_vol=0.045, drums=3,
          arp_seq=(0, 1, 2, 1, 3, 2, 1, 2),
          lead=(0, 2, 3, 2, 1, 3, 2, 0), lead_wave="saw", lead_vol=0.045,
          lead_echo=0.18, shimmer=0.008)),
    # 5. ABISMO: medio tiempo, pad profundo y melodía lejana.
    ("abismo", 104, [(41, 53, 56, 60), (37, 49, 52, 56), (36, 48, 51, 55), (43, 55, 58, 62)],
     dict(pad=0.06, bass_saw=0.14, arp=8, wave="tri", arp_vol=0.085, drums=1,
          swing=0.22, arp_seq=(3, 2, 1, 2, 0, 1, 2, 1),
          lead=(2, None, None, 1, None, 0, None, None), lead_wave="sine", lead_vol=0.050,
          lead_echo=0.42, wash=0.025, pad_hi=0.008)),
    # 6. NÉBULA: velo de cristal, arpegio flotante y campanillas.
    ("nebula", 118, [(45, 57, 60, 64), (41, 53, 57, 64), (48, 60, 64, 67), (43, 55, 59, 64)],
     dict(pad=0.055, bass_saw=0.08, arp=16, wave="pulse", arp_vol=0.05, drums=1,
          swing=0.14, arp_seq=(0, 2, 1, 4, 3, 2, 1, 0),
          lead=(4, None, 3, None, 2, None, 1, None), lead_wave="sine", lead_vol=0.045,
          lead_echo=0.45, shimmer=0.035, pad_hi=0.014)),
    # 7. VACÍO: sin batería convencional, latido grave y ecos en el silencio.
    ("vacio", 96, [(33, 45, 48, 52), (31, 43, 46, 50), (29, 41, 44, 48), (28, 40, 43, 47)],
     dict(pad=0.07, bass_saw=0.06, arp=8, wave="tri", arp_vol=0.045, drums=0,
          swing=0.30, arp_seq=(0, 0, 2, 0, 1, 0, 0, 0),
          lead=(None, None, 4, None, None, 2, None, None), lead_wave="sine", lead_vol=0.035,
          lead_echo=0.50, wash=0.055, heart=0.32, pad_hi=0.006)),
    # pista de respaldo para cualquier escenario sin musica propia
    ("battle", 128, [(45, 57, 60, 64), (43, 55, 59, 62), (41, 53, 57, 60), (40, 52, 56, 59)],
     dict(pad=0.035, bass_saw=0.25, arp=16, wave="pulse", arp_vol=0.07, drums=2)),
    ("boss", 150, [(50, 62, 65, 69), (46, 58, 62, 65), (43, 55, 58, 62), (45, 57, 61, 64)],
     dict(pad=0.04, bass_saw=0.5, arp=16, wave="pulse", arp_vol=0.08, drums=3)),
    ("omega", 168, [(43, 55, 58, 62), (41, 53, 56, 60), (39, 51, 55, 58), (46, 58, 62, 65)],
     dict(pad=0.05, bass_saw=0.6, arp=16, wave="pulse", arp_vol=0.10, drums=3)),
]


class Audio:
    def __init__(self, opts):
        self.opts = opts
        self.ok = False
        self.sfx = {}
        self.last = {}
        self.raw = {}
        self.snd = {}
        self.cur = None
        self.want = None
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
            try:
                pygame.mixer.init(22050, -16, 1, 512, allowedchanges=0)
            except TypeError:
                pygame.mixer.init(22050, -16, 1, 512)
            except pygame.error:
                if pygame.mixer.get_init():
                    pygame.mixer.quit()
                pygame.mixer.init(22050, -16, 2, 512)
            self.sr, fmt, self.ch = pygame.mixer.get_init()
            if fmt != -16:
                raise RuntimeError("formato de audio no soportado")
            pygame.mixer.set_num_channels(40)
            # dos canales reservados solo para musica: los efectos nunca los roban
            pygame.mixer.set_reserved(2)
            self.mch = [pygame.mixer.Channel(0), pygame.mixer.Channel(1)]
            self.mch_i = 0
            self.ok = True
            self.build_sfx()
            threading.Thread(target=self._music_thread, daemon=True).start()
        except Exception:
            self.ok = False

    def _chan(self, a):
        if self.ch == 2:
            b = array.array("h", bytes(len(a) * 4))
            b[0::2] = a
            b[1::2] = a
            return b
        return a

    def _snd(self, data):
        a = array.array("h", [int(clamp(v, -1.0, 1.0) * 30000) for v in data])
        return pygame.mixer.Sound(buffer=self._chan(a).tobytes())

    def build_sfx(self):
        sr = self.sr

        def T(*a, **k):
            return _tone(sr, *a, **k)

        def N(*a, **k):
            return _noise(sr, *a, **k)

        defs = {
            "shoot": T(900, 240, 0.09, "square", 0.20, 1.6),
            "shoot2": T(1300, 500, 0.06, "saw", 0.16, 1.4),
            "eshoot": T(420, 160, 0.12, "tri", 0.22, 1.5),
            "shotgun": _mix(N(0.2, 0.55, 2.2, 0.30), T(220, 60, 0.18, "saw", 0.3, 1.5)),
            "laser": _mix(T(2200, 300, 0.25, "saw", 0.2, 1.2), N(0.1, 0.12, 2, 0.5, True)),
            "hit": _mix(N(0.05, 0.35, 2, 0.5), T(320, 140, 0.05, "square", 0.15, 1)),
            "kill": _mix(T(500, 90, 0.14, "square", 0.18, 1.5), N(0.12, 0.3, 2, 0.3)),
            "boom": _mix(N(0.6, 0.8, 1.8, 0.10), T(120, 30, 0.6, "sine", 0.7, 1.4)),
            "hurt": _mix(T(330, 70, 0.32, "saw", 0.45, 1.2), N(0.2, 0.3, 2, 0.4)),
            "gem": T(1000, 1700, 0.06, "sine", 0.22, 1.0),
            "pickup": _seq(sr, [660, 880, 1320], 0.06, "square", 0.2),
            "level": _seq(sr, [523, 659, 784, 1046, 1318], 0.07, "square", 0.22, 1.0),
            "dash": _mix(N(0.22, 0.4, 1.5, 0.15), T(700, 180, 0.2, "sine", 0.3, 1.2)),
            "nova": _mix(T(90, 700, 0.5, "saw", 0.4, 1.0), N(0.5, 0.35, 1.5, 0.2)),
            "zap": _mix(N(0.16, 0.35, 1.5, 0.9, True), T(1500, 200, 0.16, "square", 0.2, 1.2)),
            "missile": _mix(T(260, 700, 0.25, "saw", 0.22, 1.0), N(0.2, 0.2, 1.5, 0.3)),
            "warn": _seq(sr, [440, 330, 440, 330], 0.14, "square", 0.25, 0.8),
            "click": T(1100, 800, 0.03, "square", 0.18, 1),
            "select": _seq(sr, [660, 990], 0.05, "square", 0.2),
            "back": T(500, 280, 0.07, "square", 0.18, 1),
            "buy": _seq(sr, [988, 1318], 0.08, "square", 0.2),
            "win": _seq(sr, [523, 659, 784, 1046, 784, 1046, 1318], 0.12, "square", 0.25, 0.8),
            "shield": T(300, 1000, 0.35, "sine", 0.35, 1.0),
        }
        for k, v in defs.items():
            self.sfx[k] = self._snd(v)

    def _music_thread(self):
        for name, bpm, chords, o in MUSIC_DEFS:
            try:
                self.raw[name] = make_music(self.sr, bpm, chords, o)
            except Exception:
                pass
            # cede el GIL entre pistas para que el menu no pierda fluidez
            time.sleep(0.03)

    def play(self, name, vol=1.0, gap=0.04):
        if not self.ok:
            return
        s = self.sfx.get(name)
        if s is None:
            return
        now = pygame.time.get_ticks()
        if now - self.last.get(name, -9999) < gap * 1000:
            return
        self.last[name] = now
        ch = s.play()
        if ch:
            ch.set_volume(clamp(vol * self.opts["sfx"], 0.0, 1.0))

    def set_music(self, name):
        self.want = name
        if not self.ok:
            return
        if name is None:
            for ch in self.mch:
                if ch.get_busy():
                    ch.fadeout(450)
            self.cur = None

    def volume_changed(self):
        if self.ok:
            for ch in self.mch:
                ch.set_volume(clamp(self.opts["music"], 0.0, 1.0))

    def update(self):
        if not self.ok or not self.want:
            return
        if self.want == self.cur and self.mch[self.mch_i].get_busy():
            return
        # la pista aun se esta generando en _music_thread: se reintenta cada frame
        a = self.raw.get(self.want)
        if a is None:
            return
        snd = self.snd.get(self.want)
        if snd is None:
            try:
                snd = pygame.mixer.Sound(buffer=self._chan(a).tobytes())
            except Exception:
                return
            self.snd[self.want] = snd
        old = self.mch[self.mch_i]
        if old.get_busy():
            old.fadeout(600)
        self.mch_i ^= 1
        ch = self.mch[self.mch_i]
        ch.stop()
        ch.set_volume(clamp(self.opts["music"], 0.0, 1.0))
        try:
            ch.play(snd, loops=-1, fade_ms=800)
        except pygame.error:
            return
        self.cur = self.want


# =====================================================================
#  4. DATOS DEL JUEGO
# =====================================================================
CLASSES = {
    "vanguardia": dict(
        name="VANGUARDIA", tag="Equilibrada", col=(70, 205, 255), hp=100, spd=330, dash=1.5, crit=0.05,
        special="nova", cost=0,
        desc="Nave versátil con fuego rápido y fiable. La mejor para empezar.",
        gun=dict(name="Pulso", dmg=12, rate=0.155, speed=920, count=1, spread=0.11, pierce=0, size=4,
                 homing=0.0, explode=0, life=1.0, col=(110, 230, 255), snd="shoot")),
    "fantasma": dict(
        name="FANTASMA", tag="Veloz y letal", col=(190, 120, 255), hp=72, spd=395, dash=1.15, crit=0.18,
        special="slow", cost=400,
        desc="Frágil pero rapidísima. Su riel perfora enemigos y rara vez falla un crítico.",
        gun=dict(name="Riel", dmg=24, rate=0.30, speed=1500, count=1, spread=0.03, pierce=2, size=3,
                 homing=0.0, explode=0, life=0.9, col=(225, 175, 255), snd="shoot2")),
    "artillero": dict(
        name="ARTILLERO", tag="Tanque explosivo", col=(255, 150, 60), hp=150, spd=268, dash=1.7, crit=0.04,
        special="missiles", cost=900,
        desc="Lenta y blindada. Dispara obuses que explotan y arrasan en área.",
        gun=dict(name="Obús", dmg=36, rate=0.62, speed=660, count=1, spread=0.05, pierce=0, size=7,
                 homing=0.0, explode=64, life=1.3, col=(255, 190, 90), snd="shotgun")),
    "singular": dict(
        name="SINGULAR", tag="Control gravitatorio", col=(90, 255, 170), hp=92, spd=325, dash=1.4, crit=0.07,
        special="blackhole", cost=1500,
        desc="Orbes teledirigidos que nunca fallan y un agujero negro devastador.",
        gun=dict(name="Orbes", dmg=13, rate=0.28, speed=430, count=2, spread=0.35, pierce=1, size=6,
                 homing=2.6, explode=0, life=1.8, col=(110, 255, 190), snd="shoot2")),
    "espejismo": dict(
        name="ESPEJISMO", tag="Escopeta de plasma", col=(255, 90, 200), hp=88, spd=340, dash=1.3, crit=0.09,
        special="plasma", cost=700,
        desc="Abanicos de plasma que revientan a quemarropa. Devastadora de cerca, inútil de lejos.",
        gun=dict(name="Escopeta de plasma", dmg=10, rate=0.50, speed=760, count=6, spread=0.20, pierce=0, size=5,
                 homing=0.0, explode=44, life=0.30, col=(255, 130, 220), snd="shotgun")),
}
CLASS_ORDER = ["vanguardia", "fantasma", "espejismo", "artillero", "singular"]

SPECIALS = {
    "nova": ("NOVA PULSO", "Onda expansiva que daña todo y borra las balas enemigas"),
    "slow": ("TIEMPO LENTO", "El mundo se ralentiza durante 5 segundos"),
    "missiles": ("LLUVIA DE MISILES", "Salva de misiles teledirigidos"),
    "blackhole": ("SINGULARIDAD", "Agujero negro que arrastra y destruye"),
    "plasma": ("BOCACHA DE PLASMA", "Cono de plasma a quemarropa que arrasa lo que tengas delante"),
}

# nombre, multiplicador de vida enemiga, de daño enemigo y de fragmentos
DIFFS = [("NORMAL", 1.0, 1.0, 1.0), ("DIFÍCIL", 1.35, 1.25, 1.6), ("PESADILLA", 1.8, 1.55, 2.4)]

# --- Director IA: evaluador de poder ---
THREAT_PERIOD = 15.0   # cada cuantos segundos se evalua el Nivel de Amenaza
THREAT_CRIT = 55.0     # umbral critico que dispara el evento La Muralla
WALL_CD = 60.0         # enfriamiento entre murallas
WARN_TIME = 3.0        # aviso con franjas de peligro antes de la muralla
THREAT_MIN_SECTOR = 2  # indice 0-based: el evento nace desde el Sector 3

META = [
    dict(id="hp", name="CASCO REFORZADO", desc="+10 vida máxima", max=10, base=40, mult=1.42, icon="plus", col=(110, 255, 120)),
    dict(id="dmg", name="MUNICIÓN MEJORADA", desc="+4% de daño", max=10, base=55, mult=1.48, icon="star", col=(255, 90, 90)),
    dict(id="spd", name="MOTORES", desc="+2% de velocidad", max=8, base=40, mult=1.45, icon="arrow", col=(90, 220, 255)),
    dict(id="magnet", name="IMÁN BASE", desc="+8% radio de recogida", max=8, base=30, mult=1.4, icon="magnet", col=(150, 140, 255)),
    dict(id="xp", name="PROCESADOR NEURAL", desc="+4% de experiencia", max=10, base=60, mult=1.48, icon="diamond", col=(120, 200, 255)),
    dict(id="luck", name="SUERTE", desc="+3% suerte (drops y cartas)", max=8, base=70, mult=1.5, icon="clover", col=(140, 255, 90)),
    dict(id="regen", name="REPARACIÓN", desc="+0.15 vida por segundo", max=6, base=90, mult=1.55, icon="heart", col=(120, 255, 200)),
    dict(id="revive", name="SEGUNDA VIDA", desc="Revives una vez con 50% de vida", max=2, base=500, mult=3.0, icon="drop", col=(255, 70, 110)),
    dict(id="start", name="ARRANQUE RÁPIDO", desc="Empiezas con +1 mejora gratis", max=3, base=160, mult=2.0, icon="chev", col=(255, 220, 120)),
]


def meta_cost(m, lv):
    return int(m["base"] * (m["mult"] ** lv))


# ---------------------------------------------------------------------
#  Cartas de mejora (kind: p pasiva, g arma, m modulo, e evolucion, f otro)
# ---------------------------------------------------------------------
ITEMS = {}


def _it(iid, name, kind, mx, desc, col, icon, req=None):
    ITEMS[iid] = dict(id=iid, name=name, kind=kind, max=mx, desc=desc, col=col, icon=icon, req=req)


_it("dano", "NÚCLEO DE DAÑO", "p", 8, "+12% de daño", (255, 90, 90), "star")
_it("cadencia", "REACTOR VELOZ", "p", 8, "+10% de cadencia de fuego", (255, 200, 80), "chev")
_it("vida", "BLINDAJE", "p", 8, "+22 vida máxima y cura 22", (110, 255, 120), "plus")
_it("veloc", "PROPULSORES", "p", 6, "+7% de velocidad", (90, 220, 255), "arrow")
_it("iman", "CAMPO MAGNÉTICO", "p", 6, "+30% radio de recogida", (150, 140, 255), "magnet")
_it("critico", "MIRA LÁSER", "p", 6, "+7% prob. crítica y +10% daño crítico", (255, 120, 220), "cross")
_it("regen", "NANOBOTS", "p", 5, "+0.7 vida por segundo", (120, 255, 200), "heart")
_it("xpmas", "SINTONIZADOR", "p", 5, "+12% de experiencia", (120, 200, 255), "diamond")
_it("dashcd", "DASH TURBO", "p", 5, "-12% de recarga del dash", (200, 230, 255), "streak")
_it("armadura", "PLACAS DE IMPACTO", "p", 5, "-7% de daño recibido", (190, 190, 215), "shield")
_it("suerte", "TRÉBOL DE NEÓN", "p", 4, "+15% de suerte (drops y cartas)", (140, 255, 90), "clover")
_it("vampiro", "SUCCIÓN VITAL", "p", 5, "+2% de curar 3 de vida al matar", (255, 70, 110), "drop")

_it("multi", "DISPARO MÚLTIPLE", "g", 4, "+1 proyectil por disparo", (255, 220, 120), "fan")
_it("perfora", "BALAS PERFORANTES", "g", 4, "+1 perforación", (255, 160, 100), "pierce")
_it("rebote", "BALAS REBOTANTES", "g", 3, "+1 rebote hacia otro enemigo", (120, 255, 220), "zig")
_it("explosivo", "CABEZA EXPLOSIVA", "g", 4, "Las balas explotan (más radio por nivel)", (255, 140, 60), "burst")
_it("buscador", "GUÍA INTELIGENTE", "g", 3, "Las balas persiguen enemigos", (200, 150, 255), "spiral")
_it("cruzado", "FUEGO CRUZADO", "g", 3,
    ["Dispara también hacia atrás", "Dispara también a los lados", "Dispara en 8 direcciones"],
    (255, 120, 120), "cross8")
_it("velbala", "ACELERADORES", "g", 4, "+12% velocidad y alcance de bala", (160, 255, 255), "chev")

_it("orbitales", "SATÉLITES", "m", 5,
    ["Dos satélites giran a tu alrededor", "+1 satélite", "+1 satélite y más daño",
     "+1 satélite y giran más rápido", "+1 satélite y daño mayor"], (120, 220, 255), "orbit")
_it("dron", "DRON ARTILLERO", "m", 5,
    ["Un dron te acompaña y dispara solo", "Dron más rápido y fuerte", "+1 dron",
     "Más daño y cadencia", "+1 dron y daño máximo"], (255, 230, 120), "drone")
_it("evo_dron", "ENJAMBRE LÁSER", "e", 1,
    "Los drones disparan agujas láser al doble de velocidad y triple daño, y giran mucho más rápido",
    (255, 130, 90), "drone", req=("dron", 5, "cadencia", 4))
_it("evo_hielo", "CERO ABSOLUTO", "e", 1,
    "Tus balas congelan a los enemigos 3 segundos y se vuelven de un cian brillante",
    (140, 245, 255), "diamond", req=("velbala", 4, "perfora", 3))
_it("rayo", "RAYO EN CADENA", "m", 5,
    ["Un rayo salta entre 3 enemigos", "Rayo más frecuente y +1 salto", "+1 salto y más daño",
     "Más frecuente y +1 salto", "+1 salto y daño máximo"], (150, 190, 255), "bolt")
_it("minas", "CAMPO DE MINAS", "m", 5,
    ["Sueltas minas que explotan al contacto", "Más minas y más rápido", "Explosión mayor",
     "Más minas y más daño", "Explosión devastadora"], (255, 120, 100), "mine")
_it("misiles", "MISILES BUSCADORES", "m", 5,
    ["Lanza 2 misiles teledirigidos", "+1 misil", "+1 misil y más daño",
     "+1 misil y más frecuentes", "+1 misil y explosión mayor"], (255, 160, 80), "rocket")
_it("aura", "AURA DE PLASMA", "m", 5,
    ["Campo que daña y frena enemigos", "Radio mayor", "Más daño y frena más",
     "Radio mayor", "Radio y daño máximos"], (190, 120, 255), "aura")
_it("haz", "HAZ GIRATORIO", "m", 5,
    ["Un haz láser gira a tu alrededor", "+1 haz", "Haces más largos y fuertes",
     "+1 haz", "Haces largos y potentes"], (255, 90, 160), "beam")
_it("escudo", "ESCUDO REGENERATIVO", "m", 4,
    ["Absorbe un golpe cada 14 s", "Recarga más rápida", "Recarga más rápida", "Recarga muy rápida"],
    (120, 255, 255), "shieldm")

_it("evo_orbit", "SIERRAS SOLARES", "e", 1, "Los satélites se vuelven sierras gigantes que disparan",
    (255, 225, 90), "orbit", req=("orbitales", 5, "dano", 4))
_it("evo_rayo", "TORMENTA PERPETUA", "e", 1, "Rayos casi continuos que saltan entre 10 enemigos",
    (170, 210, 255), "bolt", req=("rayo", 5, "cadencia", 4))
_it("evo_misil", "ENJAMBRE DE MISILES", "e", 1, "Misiles x2 que sueltan submuniciones",
    (255, 135, 70), "rocket", req=("misiles", 5, "multi", 2))
_it("evo_aura", "HORIZONTE DE SUCESOS", "e", 1, "El aura arrastra enemigos y te cura",
    (205, 125, 255), "aura", req=("aura", 5, "vida", 4))
_it("evo_haz", "PRISMA LETAL", "e", 1, "5 haces letales con críticos",
    (255, 95, 205), "beam", req=("haz", 5, "critico", 3))

_it("f_heal", "REPARACIÓN DE EMERGENCIA", "f", 99, "Recupera 40% de tu vida", (110, 255, 120), "plus")
_it("f_frag", "CARGA DE FRAGMENTOS", "f", 99, "+30 fragmentos para la Forja", (120, 240, 255), "diamond")


def item_text(iid, lv):
    d = ITEMS[iid]["desc"]
    if isinstance(d, list):
        return d[min(lv, len(d)) - 1]
    return d


# ---------------------------------------------------------------------
#  Enemigos
# ---------------------------------------------------------------------
EDEF = {
    "drone": dict(name="Zángano", hp=14, spd=122, r=13, dmg=10, xp=1, sc=10, cost=1.0, col=(255, 70, 100), sides=3),
    "swarm": dict(name="Enjambre", hp=6, spd=190, r=8, dmg=6, xp=1, sc=5, cost=0.6, col=(255, 150, 70), sides=3),
    "shooter": dict(name="Tirador", hp=24, spd=100, r=14, dmg=7, xp=2, sc=20, cost=3.0, col=(255, 210, 70), sides=4),
    "brute": dict(name="Bruto", hp=130, spd=70, r=27, dmg=22, xp=7, sc=60, cost=8.0, col=(235, 70, 210), sides=6),
    "charger": dict(name="Embestidor", hp=36, spd=108, r=15, dmg=18, xp=3, sc=30, cost=3.5, col=(255, 110, 50), sides=4),
    "bomber": dict(name="Kamikaze", hp=18, spd=150, r=12, dmg=0, xp=2, sc=20, cost=2.5, col=(255, 235, 90), sides=8),
    "splitter": dict(name="Divisor", hp=50, spd=88, r=20, dmg=10, xp=3, sc=30, cost=4.0, col=(120, 255, 160), sides=5),
    "sniper": dict(name="Francotirador", hp=28, spd=72, r=13, dmg=6, xp=3, sc=35, cost=4.5, col=(130, 200, 255), sides=4),
    "healer": dict(name="Sanador", hp=42, spd=88, r=15, dmg=5, xp=4, sc=40, cost=5.0, col=(100, 255, 210), sides=6),
    "summoner": dict(name="Invocador", hp=80, spd=62, r=21, dmg=8, xp=6, sc=60, cost=8.0, col=(195, 120, 255), sides=5),
    "turret": dict(name="Torreta", hp=100, spd=0, r=19, dmg=10, xp=6, sc=60, cost=9.0, col=(190, 190, 215), sides=8),
    "wraith": dict(name="Espectro", hp=32, spd=150, r=14, dmg=9, xp=3, sc=35, cost=3.5, col=(170, 150, 255), sides=3),
    "node": dict(name="Nodo", hp=150, spd=0, r=16, dmg=8, xp=0, sc=100, cost=0, col=(255, 120, 230), sides=6),
    "weaver": dict(name="Tejedor", hp=70, spd=118, r=17, dmg=6, xp=5, sc=50, cost=6.0, col=(255, 60, 140), sides=6),
    "stalker": dict(name="Merodeador", hp=36, spd=232, r=13, dmg=13, xp=4, sc=45, cost=4.2, col=(150, 110, 255), sides=3),
    "heavy": dict(name="Artillero Pesado", hp=115, spd=62, r=22, dmg=12, xp=6, sc=75, cost=7.0, col=(255, 165, 90), sides=8),
    # minijefe: siempre cuenta como elite (aro dorado, barra de vida y botin mejorado)
    "hunter": dict(name="Cazador Estelar", hp=600, spd=220, r=22, dmg=16, xp=14, sc=140, cost=14.0,
                   col=(180, 255, 70), sides=3, elite=True),
}

# pool: (tipo, tiempo minimo en segundos, peso)
STAGES = [
    dict(name="SECTOR ALFA", sub="Los Páramos de Neón", void=(3, 4, 10), bg=(8, 11, 26), grid=(20, 32, 66),
         acc=(70, 205, 255), music="alfa",
         pool=[("drone", 0, 10), ("swarm", 6, 5), ("shooter", 20, 4), ("brute", 55, 1.6)],
         meteors=0.0, beams=0.0),
    dict(name="SECTOR BETA", sub="La Fundición Escarlata", void=(10, 3, 6), bg=(22, 8, 14), grid=(66, 22, 36),
         acc=(255, 85, 110), music="beta",
         pool=[("drone", 0, 7), ("swarm", 0, 5), ("shooter", 0, 4), ("charger", 6, 5), ("bomber", 12, 4),
               ("splitter", 30, 3), ("brute", 40, 2)],
         meteors=0.09, beams=0.0),
    dict(name="SECTOR GAMMA", sub="El Jardín Espectral", void=(7, 3, 12), bg=(14, 8, 28), grid=(48, 28, 86),
         acc=(190, 115, 255), music="gamma",
         pool=[("drone", 0, 5), ("swarm", 0, 5), ("shooter", 0, 3), ("wraith", 4, 5), ("sniper", 14, 4),
               ("healer", 25, 3), ("splitter", 0, 3), ("charger", 0, 3), ("brute", 40, 2),
               ("weaver", 20, 2.5)],
         meteors=0.07, beams=0.05),
    dict(name="SECTOR DELTA", sub="La Forja Solar", void=(12, 7, 2), bg=(24, 15, 6), grid=(80, 52, 16),
         acc=(255, 175, 60), music="delta",
         pool=[("drone", 0, 4), ("swarm", 0, 4), ("shooter", 0, 3), ("charger", 0, 3), ("bomber", 0, 3),
               ("turret", 8, 2), ("summoner", 18, 3), ("sniper", 10, 3), ("brute", 20, 3), ("wraith", 0, 2),
               ("weaver", 12, 2.5), ("hunter", 24, 1.6)],
         meteors=0.12, beams=0.08),
    dict(name="EL ABISMO", sub="Donde acaba la luz", void=(8, 2, 10), bg=(14, 4, 20), grid=(70, 20, 80),
         acc=(255, 80, 235), music="abismo",
         pool=[("drone", 0, 3), ("swarm", 0, 4), ("shooter", 0, 3), ("charger", 0, 3), ("bomber", 0, 3),
               ("splitter", 0, 3), ("wraith", 0, 3), ("sniper", 5, 3), ("healer", 8, 2), ("turret", 8, 2),
               ("summoner", 12, 3), ("brute", 10, 3), ("hunter", 14, 1.6)],
         meteors=0.14, beams=0.10),
    dict(name="SECTOR NÉBULA", sub="El Velo de Cristal", void=(3, 2, 12), bg=(13, 9, 32), grid=(46, 34, 96),
         acc=(150, 125, 255), boss=5, stars=2.4, frag_mul=1.20, music="nebula",
         pool=[("drone", 0, 3), ("swarm", 0, 4), ("shooter", 0, 3), ("wraith", 0, 4), ("stalker", 0, 5),
               ("sniper", 8, 3), ("weaver", 10, 2.5), ("heavy", 12, 3), ("splitter", 0, 2),
               ("brute", 24, 2), ("hunter", 34, 1.4)],
         meteors=0.09, beams=0.10),
    dict(name="EL VACÍO CÓSMICO", sub="Donde no existe el eco", void=(0, 0, 2), bg=(2, 2, 7), grid=(14, 16, 36),
         acc=(115, 190, 240), boss=6, stars=0.45, frag_mul=1.45, spd_mul=1.15, rate=1.30,
         music="vacio",
         pool=[("swarm", 0, 4), ("drone", 0, 3), ("shooter", 0, 3), ("charger", 0, 4), ("stalker", 0, 5),
               ("wraith", 0, 3), ("bomber", 0, 3), ("heavy", 4, 4), ("sniper", 0, 3),
               ("brute", 8, 3), ("summoner", 12, 2), ("hunter", 20, 1.8)],
         meteors=0.13, beams=0.14),
]
CAMPAIGN = len(STAGES)  # sectores de la campaña; el último termina con OMEGA


# ataque: (fase minima, nombre, peso)
BOSSES = [
    dict(name="CENTINELA", sub="Guardián del Sector Alfa", col=(80, 225, 255), r=56, hp=3200, sides=6, spd=75,
         dist=330, dmg=20, phases=3,
         atk=[(0, "ring", 3), (0, "aimed", 3), (0, "summon", 1), (1, "spiral", 3), (1, "cross", 2),
              (2, "pulse", 3), (2, "spiral", 2), (2, "cross", 2)]),
    dict(name="ARÁCNIDO", sub="Tejedor Escarlata", col=(255, 90, 110), r=50, hp=6000, sides=8, spd=95,
         dist=300, dmg=22, phases=3,
         atk=[(0, "dash", 3), (0, "aimed", 2), (0, "slam", 2), (1, "web", 3), (1, "cross", 2),
              (2, "dash", 2), (2, "web", 2), (2, "summon", 2)]),
    dict(name="NÚCLEO", sub="Corazón del Vacío", col=(255, 110, 235), r=52, hp=9500, sides=5, spd=60,
         dist=380, dmg=22, phases=3, nodes=True,
         atk=[(0, "ring", 2), (0, "aimed", 3), (0, "missiles", 2), (1, "pulse", 3), (1, "spiral", 2),
              (2, "blackholes", 2), (2, "cross", 2), (2, "pulse", 2)]),
    dict(name="TITÁN", sub="Coloso de Ámbar", col=(255, 185, 60), r=74, hp=17000, sides=4, spd=62,
         dist=300, dmg=28, phases=3,
         atk=[(0, "slam", 3), (0, "missiles", 2), (0, "wall", 2), (1, "dash", 3), (1, "ring", 2),
              (2, "wall", 3), (2, "cross", 2), (2, "slam", 2), (2, "blackholes", 1)]),
    dict(name="EL DEVORADOR", sub="Hambre del Abismo", col=(205, 95, 255), r=68, hp=30000, sides=7, spd=80,
         dist=340, dmg=30, phases=4,
         atk=[(0, "ring", 2), (0, "aimed", 2), (0, "spiral", 2), (0, "slam", 2), (1, "cross", 3),
              (1, "missiles", 2), (1, "pulse", 2), (2, "blackholes", 3), (2, "wall", 2), (2, "dash", 2),
              (3, "spiral", 4), (3, "cross", 3), (3, "wall", 2), (3, "pulse", 3), (3, "summon", 2)]),
    dict(name="ORÁCULO", sub="Voz de la Nebulosa", col=(165, 120, 255), r=64, hp=42000, sides=7, spd=78,
         dist=340, dmg=26, phases=4,
         atk=[(0, "ring", 2), (0, "aimed", 2), (0, "summon", 2), (1, "missiles", 2), (1, "spiral", 3),
              (1, "cross", 2), (2, "pulse", 2), (2, "web", 2), (2, "blackholes", 2),
              (3, "spiral", 3), (3, "pulse", 2), (3, "cross", 3), (3, "missiles", 3)]),
    dict(name="OMEGA", sub="El Último Latido", col=(90, 230, 255), r=82, hp=90000, sides=12, spd=70,
         dist=360, dmg=36, phases=5, hook="omega",
         atk=[(0, "om_rosa", 3), (0, "om_estrellas", 3), (0, "om_convergencia", 2), (0, "om_tablero", 2),
              (1, "om_reloj", 3), (1, "om_pulso", 3), (1, "om_cometa", 2),
              (2, "om_refugio", 3), (2, "om_vortice", 2), (2, "om_tablero", 2),
              (3, "om_reloj", 2), (3, "om_cometa", 3), (3, "om_refugio", 2), (3, "om_convergencia", 3),
              (4, "om_rosa", 3), (4, "om_refugio", 3), (4, "om_tablero", 3), (4, "om_vortice", 2), (4, "om_cometa", 3)]),
]

ACH = [
    ("primera_sangre", "PRIMERA SANGRE", "Elimina a tu primer enemigo", 10),
    ("exterminador", "EXTERMINADOR", "Elimina 500 enemigos en total", 40),
    ("plaga", "PLAGA CÓSMICA", "Elimina 5000 enemigos en total", 150),
    ("nivel15", "EN ASCENSO", "Llega al nivel 15 en una partida", 30),
    ("nivel30", "PODER ABSOLUTO", "Llega al nivel 30 en una partida", 90),
    ("jefe1", "CAZACENTINELAS", "Derrota al CENTINELA", 50),
    ("jefe3", "CORAZÓN ROTO", "Derrota al NÚCLEO", 80),
    ("jefe5", "DEVORADOR DEVORADO", "Derrota a EL DEVORADOR", 300),
    ("intocable", "INTOCABLE", "Derrota a un jefe sin recibir daño", 120),
    ("evolucion", "METAMORFOSIS", "Consigue una evolución", 60),
    ("combo3", "IMPARABLE", "Alcanza un multiplicador de combo x3", 40),
    ("especiales", "PODER EN RESERVA", "Usa 5 especiales en una partida", 25),
    ("forjador", "FORJADOR", "Compra 10 mejoras en la Forja", 60),
    ("maestro", "MAESTRO DE NAVES", "Desbloquea todas las naves", 100),
    ("pesadilla", "PESADILLA VENCIDA", "Gana en dificultad Pesadilla", 500),
    ("omega", "EL ÚLTIMO LATIDO", "Derrota a OMEGA, el jefe secreto", 500),
]
ACH_BY_ID = {a[0]: a for a in ACH}


# =====================================================================
#  5. ICONOS Y TEXTO
# =====================================================================
def wrap_text(txt, size, maxw):
    f = get_font(size)
    lines = []
    cur = ""
    for w in txt.split(" "):
        t = (cur + " " + w).strip()
        if f.size(t)[0] <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_icon(surf, name, cx, cy, s, col):
    cx = int(cx)
    cy = int(cy)
    s = int(s)
    w = max(2, s // 6)
    L = pygame.draw.line
    C = pygame.draw.circle
    P = pygame.draw.polygon
    if name == "star":
        P(surf, col, poly(cx, cy, s, 5, -math.pi / 2, 0.45), w)
    elif name == "chev":
        for dx in (-0.45, 0.25):
            x = cx + s * dx
            L(surf, col, (x - s * 0.2, cy - s * 0.6), (x + s * 0.3, cy), w)
            L(surf, col, (x + s * 0.3, cy), (x - s * 0.2, cy + s * 0.6), w)
    elif name == "plus":
        pygame.draw.rect(surf, col, (cx - s * 0.2, cy - s * 0.8, s * 0.4, s * 1.6))
        pygame.draw.rect(surf, col, (cx - s * 0.8, cy - s * 0.2, s * 1.6, s * 0.4))
    elif name == "arrow":
        P(surf, col, [(cx + s, cy), (cx - s * 0.1, cy - s * 0.8), (cx - s * 0.1, cy - s * 0.3), (cx - s, cy - s * 0.3),
                      (cx - s, cy + s * 0.3), (cx - s * 0.1, cy + s * 0.3), (cx - s * 0.1, cy + s * 0.8)], w)
    elif name == "magnet":
        pygame.draw.arc(surf, col, (cx - s * 0.7, cy - s * 0.5, s * 1.4, s * 1.4), math.pi, TAU, w + 1)
        L(surf, col, (cx - s * 0.7, cy + s * 0.2), (cx - s * 0.7, cy - s * 0.8), w + 1)
        L(surf, col, (cx + s * 0.7, cy + s * 0.2), (cx + s * 0.7, cy - s * 0.8), w + 1)
    elif name == "cross":
        C(surf, col, (cx, cy), int(s * 0.6), w)
        L(surf, col, (cx - s, cy), (cx - s * 0.3, cy), w)
        L(surf, col, (cx + s, cy), (cx + s * 0.3, cy), w)
        L(surf, col, (cx, cy - s), (cx, cy - s * 0.3), w)
        L(surf, col, (cx, cy + s), (cx, cy + s * 0.3), w)
    elif name == "heart":
        C(surf, col, (cx - s * 0.4, cy - s * 0.25), int(s * 0.45))
        C(surf, col, (cx + s * 0.4, cy - s * 0.25), int(s * 0.45))
        P(surf, col, [(cx - s * 0.82, cy - s * 0.05), (cx + s * 0.82, cy - s * 0.05), (cx, cy + s * 0.85)])
    elif name == "diamond":
        P(surf, col, [(cx, cy - s), (cx + s * 0.7, cy), (cx, cy + s), (cx - s * 0.7, cy)])
    elif name == "streak":
        for i, (ln, dy) in enumerate(((1.0, -0.5), (0.7, 0.0), (0.45, 0.5))):
            L(surf, col, (cx + s, cy + s * dy), (cx + s - s * 2 * ln, cy + s * dy), w + 1)
    elif name == "shield":
        P(surf, col, [(cx - s * 0.8, cy - s * 0.7), (cx + s * 0.8, cy - s * 0.7), (cx + s * 0.8, cy + s * 0.1),
                      (cx, cy + s), (cx - s * 0.8, cy + s * 0.1)], w)
    elif name == "clover":
        for dx, dy in ((-0.4, -0.4), (0.4, -0.4), (-0.4, 0.4), (0.4, 0.4)):
            C(surf, col, (cx + s * dx, cy + s * dy), int(s * 0.42))
    elif name == "drop":
        C(surf, col, (cx, cy + s * 0.25), int(s * 0.6))
        P(surf, col, [(cx, cy - s), (cx - s * 0.55, cy + s * 0.05), (cx + s * 0.55, cy + s * 0.05)])
    elif name == "fan":
        for a in (-0.5, 0.0, 0.5):
            L(surf, col, (cx - s * 0.7, cy), (cx - s * 0.7 + math.cos(a) * s * 1.6, cy + math.sin(a) * s * 1.6), w)
    elif name == "pierce":
        L(surf, col, (cx - s, cy), (cx + s, cy), w)
        P(surf, col, [(cx + s, cy), (cx + s * 0.4, cy - s * 0.4), (cx + s * 0.4, cy + s * 0.4)])
        C(surf, col, (cx - s * 0.1, cy), int(s * 0.5), w)
    elif name == "zig":
        pts = [(cx - s, cy + s * 0.6), (cx - s * 0.4, cy - s * 0.6), (cx + s * 0.1, cy + s * 0.5), (cx + s, cy - s * 0.6)]
        pygame.draw.lines(surf, col, False, pts, w + 1)
    elif name == "burst":
        for i in range(8):
            a = i * TAU / 8
            L(surf, col, (cx + math.cos(a) * s * 0.35, cy + math.sin(a) * s * 0.35),
              (cx + math.cos(a) * s, cy + math.sin(a) * s), w)
        C(surf, col, (cx, cy), int(s * 0.25))
    elif name == "spiral":
        pts = []
        for i in range(26):
            a = i * 0.45
            rr = s * (0.1 + i * 0.036)
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        pygame.draw.lines(surf, col, False, pts, w)
    elif name == "cross8":
        for i in range(8):
            a = i * TAU / 8
            L(surf, col, (cx + math.cos(a) * s * 0.4, cy + math.sin(a) * s * 0.4),
              (cx + math.cos(a) * s, cy + math.sin(a) * s), w)
    elif name == "orbit":
        C(surf, col, (cx, cy), int(s * 0.25))
        C(surf, col, (cx, cy), int(s * 0.85), 1)
        for a in (0.6, 2.7, 4.8):
            C(surf, col, (cx + math.cos(a) * s * 0.85, cy + math.sin(a) * s * 0.85), max(2, int(s * 0.2)))
    elif name == "drone":
        P(surf, col, [(cx + s * 0.8, cy), (cx - s * 0.6, cy - s * 0.6), (cx - s * 0.6, cy + s * 0.6)], w)
        C(surf, col, (cx - s * 0.2, cy - s * 0.95), max(2, int(s * 0.2)))
        C(surf, col, (cx - s * 0.2, cy + s * 0.95), max(2, int(s * 0.2)))
    elif name == "bolt":
        P(surf, col, [(cx + s * 0.2, cy - s), (cx - s * 0.6, cy + s * 0.1), (cx - s * 0.05, cy + s * 0.1),
                      (cx - s * 0.2, cy + s), (cx + s * 0.6, cy - s * 0.2), (cx + s * 0.05, cy - s * 0.2)])
    elif name == "mine":
        C(surf, col, (cx, cy), int(s * 0.55))
        for i in range(8):
            a = i * TAU / 8
            L(surf, col, (cx + math.cos(a) * s * 0.55, cy + math.sin(a) * s * 0.55),
              (cx + math.cos(a) * s, cy + math.sin(a) * s), w)
    elif name == "rocket":
        P(surf, col, [(cx + s, cy), (cx + s * 0.2, cy - s * 0.35), (cx - s * 0.7, cy - s * 0.35),
                      (cx - s * 0.7, cy + s * 0.35), (cx + s * 0.2, cy + s * 0.35)], w)
        P(surf, col, [(cx - s * 0.7, cy - s * 0.35), (cx - s, cy - s * 0.75), (cx - s * 0.3, cy - s * 0.35)])
        P(surf, col, [(cx - s * 0.7, cy + s * 0.35), (cx - s, cy + s * 0.75), (cx - s * 0.3, cy + s * 0.35)])
    elif name == "aura":
        C(surf, col, (cx, cy), int(s * 0.3))
        C(surf, col, (cx, cy), int(s * 0.62), 2)
        C(surf, col, (cx, cy), int(s * 0.95), 1)
    elif name == "beam":
        L(surf, col, (cx, cy), (cx + s, cy - s * 0.6), w + 1)
        L(surf, col, (cx, cy), (cx - s, cy + s * 0.6), w + 1)
        C(surf, col, (cx, cy), int(s * 0.28))
    elif name == "shieldm":
        P(surf, col, poly(cx, cy, s, 6, math.pi / 6), w)
        C(surf, col, (cx, cy), int(s * 0.3))
    else:
        C(surf, col, (cx, cy), s, w)


# =====================================================================
#  6. EFECTOS Y ENTIDADES
# =====================================================================
class FX:
    """Particulas, anillos expansivos y numeros flotantes."""

    def __init__(self, app):
        self.app = app
        self.p = []
        self.rings = []
        self.texts = []

    def spark(self, x, y, col, n=8, speed=200.0, life=0.45, size=3, drag=2.5):
        k = self.app.fxk
        n = int(n * k + rnd())
        if n <= 0 or len(self.p) > 900 * k:
            return
        P = self.p
        cos = math.cos
        sin = math.sin
        for _ in range(n):
            a = rnd() * TAU
            s = speed * (0.25 + rnd() * 0.75)
            lf = life * (0.5 + rnd() * 0.5)
            P.append([x, y, cos(a) * s, sin(a) * s, lf, lf, size, col, drag])

    def cone(self, x, y, ang, spread, col, n=5, speed=250.0, life=0.3, size=3):
        k = self.app.fxk
        n = int(n * k + rnd())
        if n <= 0 or len(self.p) > 900 * k:
            return
        for _ in range(n):
            a = ang + uni(-spread, spread)
            s = speed * (0.3 + rnd() * 0.7)
            lf = life * (0.5 + rnd() * 0.5)
            self.p.append([x, y, math.cos(a) * s, math.sin(a) * s, lf, lf, size, col, 3.0])

    def ring(self, x, y, r0, r1, dur, col, width=3):
        if len(self.rings) < 40:
            self.rings.append([x, y, r0, r1, 0.0, dur, col, width])

    def text(self, x, y, txt, col, size=22):
        if len(self.texts) < 50:
            self.texts.append([x + uni(-8, 8), y, 0.0, 0.7, txt, size, col])

    def clear(self):
        self.p = []
        self.rings = []
        self.texts = []

    def update(self, dt):
        out = []
        for q in self.p:
            q[4] -= dt
            if q[4] > 0:
                d = 1.0 - q[8] * dt
                if d < 0.0:
                    d = 0.0
                q[2] *= d
                q[3] *= d
                q[0] += q[2] * dt
                q[1] += q[3] * dt
                out.append(q)
        self.p = out
        out = []
        for r in self.rings:
            r[4] += dt
            if r[4] < r[5]:
                out.append(r)
        self.rings = out
        out = []
        for t in self.texts:
            t[2] += dt
            t[1] -= 46 * dt
            if t[2] < t[3]:
                out.append(t)
        self.texts = out

    def draw(self, surf, cx, cy):
        fill = surf.fill
        ADD = pygame.BLEND_RGB_ADD
        for q in self.p:
            x = q[0] - cx
            y = q[1] - cy
            if -8 < x < W and -8 < y < H:
                k = q[4] / q[5]
                c = q[7]
                s = max(1, int(q[6] * (0.35 + 0.65 * k)))
                fill((int(c[0] * k), int(c[1] * k), int(c[2] * k)), (int(x) - (s >> 1), int(y) - (s >> 1), s, s), ADD)
        for r in self.rings:
            k = r[4] / r[5]
            rad = r[2] + (r[3] - r[2]) * (1.0 - (1.0 - k) ** 2)
            sx = r[0] - cx
            sy = r[1] - cy
            if -rad < sx < W + rad and -rad < sy < H + rad:
                c = r[6]
                f = 1.0 - k
                pygame.draw.circle(surf, (int(c[0] * f), int(c[1] * f), int(c[2] * f)), (int(sx), int(sy)),
                                   max(1, int(rad)), max(1, int(r[7] * (1.0 - k * 0.6))))
        for t in self.texts:
            sx = t[0] - cx
            sy = t[1] - cy
            if -40 < sx < W + 40 and -20 < sy < H + 20:
                draw_text(surf, t[4], t[5], t[6], sx, sy, "center")


class Bullet:
    """Bala del jugador (tambien misiles y orbes)."""
    __slots__ = ("x", "y", "ox", "oy", "vx", "vy", "dmg", "r", "life", "pierce", "hit", "crit", "bounce",
                 "homing", "explode", "col", "kind", "tgt", "tt", "cl")

    def __init__(self, x, y, ang, speed, dmg, r, life, pierce, col, crit=False, bounce=0, homing=0.0,
                 explode=0, kind="n"):
        self.x = x
        self.y = y
        self.ox = x
        self.oy = y
        self.vx = math.cos(ang) * speed
        self.vy = math.sin(ang) * speed
        self.dmg = dmg
        self.r = r
        self.life = life
        self.pierce = pierce
        self.hit = []
        self.crit = crit
        self.bounce = bounce
        self.homing = homing
        self.explode = explode
        self.col = col
        self.kind = kind
        self.tgt = None
        self.tt = 0.0
        self.cl = False


class EBullet:
    """Bala enemiga. kind: 0 redonda, 1 misil, 2 orbe grande, 3 aguja."""
    __slots__ = ("x", "y", "vx", "vy", "r", "dmg", "life", "col", "kind", "hm", "t")

    def __init__(self, x, y, ang, speed, dmg, r, col, kind=0, life=7.0, hm=0.0):
        self.x = x
        self.y = y
        self.vx = math.cos(ang) * speed
        self.vy = math.sin(ang) * speed
        self.r = r
        self.dmg = dmg
        self.life = life
        self.col = col
        self.kind = kind
        self.hm = hm
        self.t = 0.0


class Gem:
    __slots__ = ("x", "y", "v", "tier", "pull", "t")

    def __init__(self, x, y, v, tier):
        self.x = x
        self.y = y
        self.v = v
        self.tier = tier
        self.pull = False
        self.t = 0.0


class Drop:
    __slots__ = ("x", "y", "kind", "t", "life")

    def __init__(self, x, y, kind, life=30.0):
        self.x = x
        self.y = y
        self.kind = kind
        self.t = 0.0
        self.life = life


DROP_COL = {"heart": (255, 80, 110), "magnet": (150, 140, 255), "bomb": (255, 170, 60), "shield": (110, 240, 255),
            "double": (255, 90, 90), "freeze": (150, 220, 255), "chest": (255, 225, 90), "frag": (110, 240, 255)}
DROP_ICON = {"heart": "heart", "magnet": "magnet", "bomb": "burst", "shield": "shieldm", "double": "star",
             "freeze": "aura", "chest": "diamond", "frag": "diamond"}


class Hazard:
    """Zona de peligro con aviso: circulo (explosion) o haz (laser)."""

    def __init__(self, kind, x, y, warn, active, dmg, r=60.0, ang=0.0, length=1500.0, width=30.0, spin=0.0,
                 col=(255, 70, 70), follow=None, harmless=False):
        self.kind = kind
        self.x = x
        self.y = y
        self.warn = warn
        self.active = active
        self.dmg = dmg
        self.r = r
        self.ang = ang
        self.length = length
        self.width = width
        self.spin = spin
        self.col = col
        self.follow = follow
        self.harmless = harmless
        self.t = 0.0
        self.fired = False
        self.tick = 0.0
        self.dead = False

    def update(self, run, dt):
        self.t += dt
        if self.follow is not None:
            if self.follow.dead:
                self.dead = True
                return
            self.x = self.follow.x
            self.y = self.follow.y
        self.ang += self.spin * dt
        if self.t >= self.warn + self.active:
            self.dead = True
            return
        if self.t >= self.warn:
            p = run.p
            if not self.fired:
                self.fired = True
                if self.kind == "circle" and not self.harmless:
                    run.fx.spark(self.x, self.y, self.col, 12, 300, 0.55, 3)
                    run.fx.ring(self.x, self.y, self.r * 0.4, self.r * 1.1, 0.35, self.col, 4)
                    run.add_shake(4)
                    run.audio.play("boom", 0.4, 0.12)
                    if math.hypot(p.x - self.x, p.y - self.y) < self.r + p.r:
                        run.hurt_player(self.dmg, "hazard")
                elif self.kind == "beam" and not self.harmless:
                    run.audio.play("laser", 0.4, 0.15)
            if self.kind == "zone" and not self.harmless:
                # trampa estatica: danio mientras el jugador permanezca dentro
                self.tick -= dt
                if self.tick <= 0:
                    self.tick = 0.4
                    if math.hypot(p.x - self.x, p.y - self.y) < self.r + p.r * 0.7:
                        run.hurt_player(self.dmg, "hazard")
            if self.kind == "beam" and not self.harmless:
                self.tick -= dt
                if self.tick <= 0:
                    self.tick = 0.2
                    ex = self.x + math.cos(self.ang) * self.length
                    ey = self.y + math.sin(self.ang) * self.length
                    if seg_dist(p.x, p.y, self.x, self.y, ex, ey) < self.width * 0.5 + p.r * 0.8:
                        run.hurt_player(self.dmg, "hazard")

    def draw(self, surf, cx, cy):
        sx = self.x - cx
        sy = self.y - cy
        col = self.col
        warn = self.t < self.warn
        if self.kind == "circle":
            r = max(1, int(self.r))
            if warn:
                k = self.t / self.warn
                if not self.harmless:
                    pygame.draw.circle(surf, cmul(col, 0.10 + 0.20 * k), (int(sx), int(sy)), max(1, int(r * k)))
                pygame.draw.circle(surf, cmul(col, 0.5 + 0.5 * k), (int(sx), int(sy)), r, 2)
            elif not self.harmless:
                k = (self.t - self.warn) / max(0.01, self.active)
                pygame.draw.circle(surf, cmul(col, 1.0 - 0.6 * k), (int(sx), int(sy)), r)
                pygame.draw.circle(surf, (255, 255, 255), (int(sx), int(sy)), max(1, int(r * 0.55 * (1 - k))))
        elif self.kind == "safe":
            r = max(1, int(self.r))
            pc = (int(sx), int(sy))
            k = min(1.0, self.t / self.warn) if warn else 1.0
            g = (110, 255, 190)
            pygame.draw.circle(surf, cmul(g, 0.12 + 0.08 * math.sin(self.t * 6)), pc, r)
            pygame.draw.circle(surf, g, pc, r, 3)
            for i in range(28):
                a = self.t * 1.3 + i * TAU / 28
                pygame.draw.line(surf, cmul(g, 0.8), (sx + math.cos(a) * (r + 4), sy + math.sin(a) * (r + 4)),
                                 (sx + math.cos(a) * (r + 12), sy + math.sin(a) * (r + 12)), 2)
            pygame.draw.circle(surf, (255, 255, 255), pc, max(1, int(r * (1.0 - k))), 1)
            draw_text(surf, "REFUGIO", 22, g, sx, sy, "center")
        elif self.kind == "zone":
            # trampa toxica del Tejedor: aviso tenue y luego charco pulsante
            pc = (int(sx), int(sy))
            r = max(1, int(self.r))
            if warn:
                k = self.t / self.warn
                pygame.draw.circle(surf, cmul(col, 0.10 + 0.18 * k), pc, max(1, int(r * k)))
                pygame.draw.circle(surf, cmul(col, 0.55 + 0.45 * k), pc, r, 2)
            else:
                k = 0.5 + 0.5 * math.sin(self.t * 6)
                pygame.draw.circle(surf, cmul(col, 0.16 + 0.10 * k), pc, r)
                pygame.draw.circle(surf, cmul(col, 0.85), pc, r, 2)
                pygame.draw.circle(surf, cmul(col, 0.45 + 0.2 * k), pc, max(1, int(r * 0.55)), 1)
        else:
            ca = math.cos(self.ang)
            sa = math.sin(self.ang)
            ex = sx + ca * self.length
            ey = sy + sa * self.length
            hw = self.width * 0.5
            nx = -sa * hw
            ny = ca * hw
            pts = [(sx + nx, sy + ny), (ex + nx, ey + ny), (ex - nx, ey - ny), (sx - nx, sy - ny)]
            if warn:
                k = self.t / self.warn
                if not self.harmless:
                    pygame.draw.polygon(surf, cmul(col, 0.07 + 0.12 * k), pts)
                c = cmul(col, 0.45 + 0.55 * k)
                pygame.draw.line(surf, c, pts[0], pts[1], 1)
                pygame.draw.line(surf, c, pts[3], pts[2], 1)
            elif not self.harmless:
                k = (self.t - self.warn) / max(0.01, self.active)
                pygame.draw.polygon(surf, cmul(col, 0.8 - 0.25 * k), pts)
                core = [(sx + nx * 0.4, sy + ny * 0.4), (ex + nx * 0.4, ey + ny * 0.4),
                        (ex - nx * 0.4, ey - ny * 0.4), (sx - nx * 0.4, sy - ny * 0.4)]
                pygame.draw.polygon(surf, (255, 240, 240), core)


class Enemy:
    def __init__(self, run, kind, x, y, hp_scale=1.0, elite=False):
        d = EDEF[kind]
        run.nid += 1
        self.id = run.nid
        self.kind = kind
        self.x = x
        self.y = y
        self.kx = 0.0
        self.ky = 0.0
        self.sx = 0.0
        self.sy = 0.0
        # un tipo puede ser elite por definicion (minijefes) sin duplicar sus stats
        self.elite = elite or d.get("elite", False)
        self.r = d["r"] * (1.35 if elite else 1.0)
        self.maxhp = d["hp"] * hp_scale * (4.0 if elite else 1.0)
        self.hp = self.maxhp
        self.spd = d["spd"] * (1.12 if elite else 1.0)
        self.dmg = d["dmg"]
        self.xp = d["xp"] * (4 if elite else 1)
        self.sc = d["sc"] * (5 if elite else 1)
        self.col = d["col"]
        self.sides = d["sides"]
        self.rot = rnd() * TAU
        self.t = rnd() * 10.0
        self.st = 0
        self.tt = 1.0 + rnd() * 2.0
        self.flash = 0.0
        self.dead = False
        self.ocd = 0.0
        self.bcd = 0.0
        self.slowt = 0.0
        self.slowf = 0.0
        self.ghost = False
        self.burn_t = 0.0      # quemadura: danio continuo
        self.burn_dps = 0.0
        self.freeze_t = 0.0    # congelacion: mitad de velocidad
        self.orbit_a = rnd() * TAU
        self.ang = 0.0
        self.parent = None
        self.orb_a = 0.0
        self.orb_r = 0.0
        self.dx = 0.0
        self.dy = 0.0
        self.armed = 0.0
        self.burst = 0
        self.march = False   # asedio de La Muralla: avanza en linea hacia el jugador


class Boss:
    def __init__(self, run, idx, x, y, hp_scale):
        d = BOSSES[idx % len(BOSSES)]
        self.idx = idx % len(BOSSES)
        self.d = d
        self.name = d["name"]
        self.sub = d["sub"]
        self.col = d["col"]
        self.r = d["r"]
        self.sides = d["sides"]
        self.maxhp = d["hp"] * hp_scale
        self.hp = self.maxhp
        self.x = x
        self.y = y
        self.vx = 0.0
        self.vy = 0.0
        self.spd = d["spd"]
        self.dist = d["dist"]
        self.dmg = d["dmg"]
        self.phase = 0
        self.nphases = d["phases"]
        self.script = None
        self.wait = 2.4
        self.last = None
        self.t = 0.0
        self.flash = 0.0
        self.rot = 0.0
        self.aim = 0.0
        self.mode = "hover"
        self.dead = False
        self.shielded = False
        self.elite = False   # variante elite (La Muralla en PESADILLA)
        self.wall = False    # jefe invocado por el evento La Muralla
        self.ocd = 0.0
        self.bcd = 0.0
        self.dir = 1 if rnd() < 0.5 else -1
        self.id = -1
        self.hurt_taken = False
        self.amb = []        # ataques de ambiente en paralelo
        self.inv_t = 0.0     # invulnerabilidad (transicion de fase)


class Player:
    def __init__(self, run, cid):
        self.run = run
        self.cid = cid
        self.c = CLASSES[cid]
        self.meta = run.save["meta"]
        self.x = ARENA / 2.0
        self.y = ARENA / 2.0
        self.vx = 0.0
        self.vy = 0.0
        self.r = 11
        self.ang = 0.0
        self.items = {}
        self.level = 1
        self.xp = 0.0
        self.fire_t = 0.0
        self.frenesy = False
        self.dash_t = 0.0
        self.dash_cd = 0.0
        self.dash_dx = 1.0
        self.dash_dy = 0.0
        self.inv = 0.0
        self.special = 0.0
        self.buffs = {"shield": 0.0, "double": 0.0}
        self.shield_ok = True
        self.shield_t = 0.0
        self.trail = []
        self.orbit_a = 0.0
        self.orbs = []
        self.beam_a = 0.0
        self.beams = []
        self.drones = []
        self.aura_t = 0.0
        self.mt = {"rayo": 1.0, "minas": 2.0, "misiles": 2.0, "evo_orbit": 0.5}
        self.revives = self.meta["revive"]
        self.thrust = 0.0
        self.recalc()
        self.hp = self.max_hp

    def L(self, k):
        return self.items.get(k, 0)

    def count_kind(self, kinds):
        n = 0
        for k, v in self.items.items():
            if v > 0 and ITEMS[k]["kind"] in kinds:
                n += 1
        return n

    def recalc(self):
        m = self.meta
        L = self.L
        c = self.c
        g = c["gun"]
        self.max_hp = c["hp"] + 10 * m["hp"] + 22 * L("vida")
        self.speed = c["spd"] * (1 + 0.02 * m["spd"] + 0.07 * L("veloc"))
        self.dmg_mult = 1 + 0.04 * m["dmg"] + 0.12 * L("dano")
        self.rate_mult = 1 + 0.10 * L("cadencia")
        self.crit = c["crit"] + 0.07 * L("critico")
        self.crit_mul = 1.8 + 0.1 * L("critico")
        self.magnet = 95 * (1 + 0.08 * m["magnet"] + 0.30 * L("iman"))
        self.xp_mult = 1 + 0.04 * m["xp"] + 0.12 * L("xpmas")
        self.luck = 0.03 * m["luck"] + 0.15 * L("suerte")
        self.regen = 0.15 * m["regen"] + 0.7 * L("regen")
        self.armor = min(0.6, 0.07 * L("armadura"))
        self.dash_cdmax = c["dash"] * (1 - 0.12 * L("dashcd"))
        self.vamp = 0.02 * L("vampiro")
        self.g_dmg = g["dmg"]
        self.g_rate = g["rate"] / self.rate_mult
        self.g_speed = g["speed"] * (1 + 0.12 * L("velbala"))
        self.g_life = g["life"] * (1 + 0.08 * L("velbala"))
        self.g_count = g["count"] + L("multi")
        self.g_pierce = g["pierce"] + L("perfora")
        self.g_bounce = L("rebote")
        self.g_explode = g["explode"] + ((28 + 14 * L("explosivo")) if L("explosivo") else 0)
        self.g_homing = g["homing"] + 1.8 * L("buscador")
        self.g_side = L("cruzado")
        self.g_spread = g["spread"]
        self.g_size = g["size"]
        self.g_col = g["col"]
        if hasattr(self, "hp") and self.hp > self.max_hp:
            self.hp = self.max_hp

    def add_item(self, iid):
        it = ITEMS[iid]
        self.items[iid] = 1 if it["kind"] == "e" else self.items.get(iid, 0) + 1
        self.recalc()
        if iid == "vida":
            self.hp = min(self.max_hp, self.hp + 22)
        if iid == "escudo":
            self.shield_ok = True


# =====================================================================
#  7. DIBUJO DE NAVES, ENEMIGOS Y JEFES
# =====================================================================
SHIPS = {
    "vanguardia": [(1.6, 0.0), (-1.0, 1.0), (-0.45, 0.0), (-1.0, -1.0)],
    "fantasma": [(2.0, 0.0), (0.1, 0.55), (-1.3, 1.15), (-0.8, 0.0), (-1.3, -1.15), (0.1, -0.55)],
    "artillero": [(1.3, 0.55), (1.3, -0.55), (0.5, -1.2), (-1.0, -1.15), (-1.45, -0.45), (-1.45, 0.45),
                  (-1.0, 1.15), (0.5, 1.2)],
    "singular": [(1.5, 0.0), (0.6, 0.9), (-0.6, 1.0), (-1.3, 0.0), (-0.6, -1.0), (0.6, -0.9)],
    "espejismo": [(1.55, 0.0), (0.62, 0.34), (0.78, 1.0), (-0.12, 0.58), (-0.62, 1.18), (-0.42, 0.34),
                  (-1.18, 0.0), (-0.42, -0.34), (-0.62, -1.18), (-0.12, -0.58), (0.78, -1.0), (0.62, -0.34)],
}


def ship_pts(shape, x, y, ang, s):
    ca = math.cos(ang)
    sa = math.sin(ang)
    return [(x + (px * ca - py * sa) * s, y + (px * sa + py * ca) * s) for px, py in shape]


def draw_ship(surf, cid, x, y, ang, col, s=12.0, t=0.0, thrust=0.0, glow=True, tint=1.0):
    ca = math.cos(ang)
    sa = math.sin(ang)
    if glow:
        add_glow(surf, x, y, s * 3.2, cmul(col, 0.42 * tint))
    if thrust > 0.05:
        fl = (0.8 + 0.5 * thrust) * (0.8 + 0.4 * rnd())
        pygame.draw.polygon(surf, (255, 190, 90), ship_pts([(-0.5, 0.35), (-0.5 - fl, 0.0), (-0.5, -0.35)], x, y, ang, s))
    pts = ship_pts(SHIPS[cid], x, y, ang, s)
    pygame.draw.polygon(surf, cmul(col, 0.22 * tint), pts)
    pygame.draw.polygon(surf, cmul(col, tint), pts, 2)
    pygame.draw.line(surf, cmul(col, 0.7 * tint), (x + ca * s * 1.1, y + sa * s * 1.1), (x - ca * s * 0.4, y - sa * s * 0.4), 1)
    if cid == "artillero":
        pygame.draw.line(surf, cmul(col, tint), (x, y), (x + ca * s * 1.7, y + sa * s * 1.7), 4)
    elif cid == "singular":
        for i in range(3):
            a = t * 2.4 + i * TAU / 3
            pygame.draw.circle(surf, cmul(col, tint), (int(x + math.cos(a) * s * 1.55), int(y + math.sin(a) * s * 1.55)), max(2, int(s * 0.18)))
    pygame.draw.circle(surf, (255, 255, 255), (int(x), int(y)), max(2, int(s * 0.22)))


def draw_enemy(surf, e, x, y, t, gl):
    k = e.kind
    r = e.r
    col = e.col
    fl = e.flash > 0
    if e.ghost:
        col = cmul(col, 0.35)
    if e.freeze_t > 0.0:
        col = cmix(col, (120, 210, 255), 0.6)   # tinte azulado del hielo
    ix = int(x)
    iy = int(y)
    if gl:
        gl(surf, x, y, r * 2.4, cmul(col, 0.34 if (e.elite or k in ("brute", "summoner", "turret", "node")) else 0.26))
    pts = poly(x, y, r, e.sides, e.rot)
    pygame.draw.polygon(surf, (255, 255, 255) if fl else cmul(col, 0.2), pts)
    pygame.draw.polygon(surf, (255, 255, 255) if fl else col, pts, 2)
    if k == "drone":
        pygame.draw.circle(surf, col, (ix, iy), max(2, int(r * 0.25)))
    elif k == "shooter":
        pygame.draw.line(surf, col, (ix, iy), (x + math.cos(e.ang) * r * 1.5, y + math.sin(e.ang) * r * 1.5), 3)
    elif k == "brute":
        pygame.draw.polygon(surf, col, poly(x, y, r * 0.55, 6, -e.rot * 1.3), 2)
    elif k == "charger":
        if e.st == 1:
            c = (255, 255, 255) if int(t * 16) % 2 else (255, 60, 60)
            pygame.draw.line(surf, c, (ix, iy), (x + e.dx * 130, y + e.dy * 130), 2)
        pygame.draw.circle(surf, col, (ix, iy), max(2, int(r * 0.3)))
    elif k == "bomber":
        c = (255, 60, 60) if (e.armed > 0 and int(t * 18) % 2) else col
        pygame.draw.circle(surf, c, (ix, iy), max(2, int(r * 0.5)))
    elif k == "splitter":
        pygame.draw.polygon(surf, col, poly(x, y, r * 0.5, 5, -e.rot), 2)
    elif k == "sniper":
        if e.st == 1:
            c = (255, 70, 70) if e.tt > 0.3 else (255, 255, 255)
            pygame.draw.line(surf, c, (ix, iy), (x + math.cos(e.ang) * 1100, y + math.sin(e.ang) * 1100), 1 if e.tt > 0.3 else 2)
        pygame.draw.circle(surf, col, (ix, iy), max(2, int(r * 0.3)))
    elif k == "healer":
        pygame.draw.rect(surf, col, (ix - 2, iy - int(r * 0.55), 4, int(r * 1.1)))
        pygame.draw.rect(surf, col, (ix - int(r * 0.55), iy - 2, int(r * 1.1), 4))
    elif k == "summoner":
        pygame.draw.polygon(surf, col, poly(x, y, r * 0.6, 3, e.rot * 2), 2)
    elif k == "turret":
        for i in range(4):
            a = e.ang + i * math.pi / 2
            pygame.draw.line(surf, col, (ix, iy), (x + math.cos(a) * r * 1.5, y + math.sin(a) * r * 1.5), 3)
    elif k == "wraith":
        pygame.draw.polygon(surf, col, poly(x + math.sin(t * 4) * 3, y, r * 0.8, 3, e.rot + 1.0), 1)
    elif k == "weaver":
        for j in range(3):
            aa = e.orbit_a + j * TAU / 3
            pygame.draw.circle(surf, col, (int(x + math.cos(aa) * r * 1.4), int(y + math.sin(aa) * r * 1.4)), 3)
        pygame.draw.circle(surf, col, (ix, iy), max(2, int(r * 0.4)), 2)
    elif k == "stalker":
        if e.ghost:
            # silueta discontinua: solo se intuye mientras esta invisible
            for j in range(3):
                aa = e.rot + j * TAU / 3
                pygame.draw.line(surf, cmul(col, 0.45), (x + math.cos(aa) * r * 0.5, y + math.sin(aa) * r * 0.5),
                                 (x + math.cos(aa) * r * 1.45, y + math.sin(aa) * r * 1.45), 1)
            pygame.draw.circle(surf, cmul(col, 0.35), (ix, iy), max(2, int(r * 0.35)), 1)
        else:
            aa = e.ang if e.st else e.rot
            pygame.draw.line(surf, col, (ix, iy), (x + math.cos(aa) * r * 1.6, y + math.sin(aa) * r * 1.6), 2)
            pygame.draw.circle(surf, col, (ix, iy), max(2, int(r * 0.24)))
    elif k == "heavy":
        for j in (-1, 0, 1):
            aa = e.ang + j * 0.19
            pygame.draw.line(surf, col, (ix, iy), (x + math.cos(aa) * r * 1.6, y + math.sin(aa) * r * 1.6), 4)
        if e.st == 1:
            kc = (255, 255, 255) if int(t * 18) % 2 else col
            pygame.draw.circle(surf, kc, (ix, iy), int(r * 0.55), 2)
        else:
            pygame.draw.circle(surf, col, (ix, iy), max(2, int(r * 0.35)))
        for i in range(4):
            aa = e.rot + i * math.pi / 2
            pygame.draw.line(surf, cmul(col, 0.7), (x + math.cos(aa) * r * 0.9, y + math.sin(aa) * r * 0.9),
                             (x + math.cos(aa) * r * 1.25, y + math.sin(aa) * r * 1.25), 2)
    elif k == "hunter":
        for j in range(3):
            aa = e.rot + j * TAU / 3
            pygame.draw.line(surf, col, (x + math.cos(aa) * r * 0.7, y + math.sin(aa) * r * 0.7),
                             (x + math.cos(aa) * r * 1.75, y + math.sin(aa) * r * 1.75), 2)
        pygame.draw.circle(surf, col, (ix, iy), max(2, int(r * 0.28)))
    elif k == "node":
        pygame.draw.circle(surf, col, (ix, iy), int(r * (0.45 + 0.1 * math.sin(t * 6))))
    if e.freeze_t > 0.0:
        pygame.draw.circle(surf, (150, 225, 255), (ix, iy), int(r + 3), 1)
    if e.elite:
        pygame.draw.circle(surf, (255, 215, 80), (ix, iy), int(r + 6 + math.sin(t * 5) * 1.5), 2)
        a = t * 3
        pygame.draw.circle(surf, (255, 240, 160), (int(x + math.cos(a) * (r + 6)), int(y + math.sin(a) * (r + 6))), 3)
    if e.hp < e.maxhp and (e.elite or e.maxhp > 150):
        w = int(r * 2)
        draw_bar(surf, ix - w // 2, iy - int(r) - 12, w, 4, e.hp / e.maxhp, (255, 80, 90), border=None)


def draw_boss(surf, b, x, y, t, gl):
    col = b.col
    k = clamp(b.t / 1.6, 0.0, 1.0)
    r = b.r * (0.35 + 0.65 * (1 - (1 - k) ** 3))
    fl = b.flash > 0
    main = (255, 255, 255) if fl else col
    dark = (255, 215, 215) if fl else cmul(col, 0.16)
    if gl:
        gl(surf, x, y, r * 2.6, cmul(col, 0.55))
    rot = b.rot
    P = pygame.draw.polygon
    C = pygame.draw.circle
    L = pygame.draw.line
    ix = int(x)
    iy = int(y)
    idx = b.idx
    cos = math.cos
    sin = math.sin
    if idx == 0:
        outer = poly(x, y, r, 6, rot)
        P(surf, dark, outer)
        P(surf, main, outer, 4)
        inner = poly(x, y, r * 0.6, 6, -rot * 1.7)
        P(surf, main, inner, 2)
        for i in range(6):
            L(surf, cmul(col, 0.7), inner[i], outer[i], 2)
        C(surf, (235, 250, 255), (ix, iy), int(r * 0.22))
        C(surf, (20, 30, 60), (int(x + cos(b.aim) * r * 0.09), int(y + sin(b.aim) * r * 0.09)), max(2, int(r * 0.11)))
    elif idx == 1:
        for i in range(8):
            a = i * TAU / 8 + rot * 0.3
            wob = sin(t * 5 + i * 1.3) * 0.18
            kx = x + cos(a) * r * 1.35
            ky = y + sin(a) * r * 1.35
            sg = 1 if i % 2 else -1
            fx = x + cos(a + wob + 0.3 * sg) * r * 2.0
            fy = y + sin(a + wob + 0.3 * sg) * r * 2.0
            L(surf, main, (x + cos(a) * r * 0.6, y + sin(a) * r * 0.6), (kx, ky), 3)
            L(surf, main, (kx, ky), (fx, fy), 2)
        body = poly(x, y, r, 8, rot * 0.5)
        P(surf, dark, body)
        P(surf, main, body, 4)
        for i in range(4):
            C(surf, (255, 230, 230), (int(x + (i - 1.5) * r * 0.28), int(y - r * 0.2)), max(2, int(r * 0.08)))
    elif idx == 2:
        pul = 1.0 + 0.08 * sin(t * 7)
        for i in range(5):
            a = rot + i * TAU / 5
            P(surf, main, poly(x + cos(a) * r * 0.62, y + sin(a) * r * 0.62, r * 0.5 * pul, 5, -a), 2)
        C(surf, dark, (ix, iy), int(r * 0.8 * pul))
        C(surf, main, (ix, iy), int(r * 0.8 * pul), 4)
        C(surf, (255, 205, 245), (ix, iy), max(2, int(r * 0.3 * pul)))
        if b.shielded:
            C(surf, (120, 255, 255), (ix, iy), int(r * 1.45), 3)
            C(surf, (60, 160, 200), (ix, iy), int(r * 1.55), 1)
    elif idx == 3:
        for j, (kk, sp) in enumerate(((1.0, 1.0), (0.72, -1.3), (0.46, 2.0))):
            pts = poly(x, y, r * kk * 1.2, 4, rot * sp + math.pi / 4)
            P(surf, dark if j == 0 else cmul(col, 0.1 + 0.08 * j), pts)
            P(surf, main, pts, 4 - j)
        for i in range(4):
            a = rot + math.pi / 4 + i * math.pi / 2
            L(surf, main, (x + cos(a) * r * 1.2, y + sin(a) * r * 1.2), (x + cos(a) * r * 1.65, y + sin(a) * r * 1.65), 6)
        C(surf, (255, 240, 200), (ix, iy), max(2, int(r * 0.16)))
    elif b.d.get("hook") == "omega":
        draw_omega(surf, b, x, y, t, r, fl)
    elif idx == 5:
        # ORÁCULO: anillos cristalinos giratorios y esquirlas en orbita
        pul = 1.0 + 0.06 * sin(t * 4)
        for j, (kk, sp) in enumerate(((1.0, 0.4), (0.74, -0.9), (0.48, 1.5))):
            pts = poly(x, y, r * kk * pul, 7, rot * sp + j * 0.4)
            P(surf, cmul(col, 0.10 + 0.05 * j), pts)
            P(surf, main, pts, 3)
        for i in range(7):
            a = rot * 1.4 + i * TAU / 7
            sx = x + cos(a) * r * 1.35
            sy = y + sin(a) * r * 1.35
            P(surf, main, poly(sx, sy, r * 0.16, 4, -a * 2), 2)
            L(surf, cmul(col, 0.5), (x + cos(a) * r * 0.7, y + sin(a) * r * 0.7), (sx, sy), 1)
        C(surf, (20, 10, 40), (ix, iy), int(r * 0.34))
        C(surf, (235, 225, 255), (ix, iy), int(r * 0.34), 2)
        C(surf, (255, 255, 255), (int(x + cos(b.aim) * r * 0.12), int(y + sin(b.aim) * r * 0.12)),
          max(2, int(r * 0.09)))
    else:
        for j, (kk, sp, cc) in enumerate(((1.0, 0.6, col), (0.78, -0.9, (255, 120, 255)), (0.56, 1.4, (255, 255, 255)))):
            pts = poly(x, y, r * kk, 7, rot * sp)
            P(surf, cmul(cc, 0.12), pts)
            P(surf, (255, 255, 255) if fl else cc, pts, 3)
        C(surf, (0, 0, 0), (ix, iy), int(r * 0.32))
        C(surf, (255, 255, 255), (ix, iy), int(r * 0.32), 2)
        for i in range(5):
            a = t * 1.7 + i * TAU / 5
            C(surf, main, (int(x + cos(a) * r * 1.28), int(y + sin(a) * r * 1.28)), max(2, int(r * 0.07)))
    if b.elite:
        # corona dorada de variante elite
        er = r * 1.85
        P(surf, (255, 205, 80), poly(x, y, er, 12, -rot * 1.6), 2)
        for i in range(0, 12, 2):
            a = -rot * 1.6 + i * TAU / 12
            C(surf, (255, 240, 180), (int(x + cos(a) * er), int(y + sin(a) * er)), 3)


# =====================================================================
#  8. ATAQUES DE JEFES  (generadores: cada yield = segundos de espera)
# =====================================================================
def atk_ring(r, b):
    n = 22 + 6 * b.phase
    for k in range(3 + min(b.phase, 2)):
        r.ring(b.x, b.y, n, 210 + 26 * k, k * (TAU / n) * 0.5, dmg=12, rad=6, col=b.bc)
        r.audio.play("eshoot", 0.5, 0.1)
        yield 0.6


def atk_aimed(r, b):
    n = 4 if b.phase < 2 else 6
    for k in range(5 + b.phase):
        a = r.ang_to_player(b.x, b.y)
        for j in range(n):
            r.ebullet(b.x, b.y, a + (j - (n - 1) / 2.0) * 0.15, 370, 12, 6, b.bc)
        r.audio.play("eshoot", 0.5, 0.1)
        yield 0.38


def atk_spiral(r, b):
    arms = 2 + min(b.phase, 3)
    a = rnd() * TAU
    sg = b.dir
    for k in range(46 + 8 * b.phase):
        for j in range(arms):
            r.ebullet(b.x, b.y, a + j * TAU / arms, 225, 11, 5, b.bc)
        a += 0.22 * sg
        if k % 5 == 0:
            r.audio.play("eshoot", 0.3, 0.1)
        yield 0.065


def atk_web(r, b):
    a = rnd() * TAU
    for k in range(36):
        for j in range(6):
            r.ebullet(b.x, b.y, a + j * TAU / 6, 175 + 40 * ((k + j) % 3), 11, 5, b.bc)
        a += 0.14
        if k % 6 == 0:
            r.audio.play("eshoot", 0.3, 0.1)
        yield 0.09


def atk_summon(r, b):
    n = 4 + 2 * b.phase
    for i in range(n):
        a = i * TAU / n
        r.spawn_enemy(random.choice(("drone", "swarm", "shooter")), b.x + math.cos(a) * (b.r + 30),
                      b.y + math.sin(a) * (b.r + 30))
    r.fx.ring(b.x, b.y, b.r, b.r + 160, 0.5, b.col, 4)
    r.audio.play("nova", 0.4, 0.2)
    yield 1.4


def atk_cross(r, b):
    b.mode = "still"
    n = 3 + b.phase
    a0 = rnd() * TAU
    sp = (0.55 + 0.1 * b.phase) * (1 if rnd() < 0.5 else -1)
    for j in range(n):
        r.hazards.append(Hazard("beam", b.x, b.y, 1.1, 2.8, 22 * r.edmg, ang=a0 + j * TAU / n, length=1700,
                                width=34, spin=sp, col=b.col, follow=b))
    r.audio.play("warn", 0.4, 0.5)
    yield 4.2
    b.mode = "hover"


def atk_pulse(r, b):
    for k in range(4):
        gap = r.ang_to_player(b.x, b.y) + uni(-0.5, 0.5)
        n = 44
        for i in range(n):
            a = i * TAU / n
            if abs(ang_diff(gap, a)) < 0.30:
                continue
            r.ebullet(b.x, b.y, a, 240, 12, 6, b.bc)
        r.audio.play("eshoot", 0.6, 0.1)
        yield 0.95


def atk_missiles(r, b):
    for k in range(6 + 2 * b.phase):
        r.ebullet(b.x, b.y, rnd() * TAU, 140, 12, 7, (255, 150, 80), kind=1, life=5.0, hm=1.7)
        r.audio.play("missile", 0.4, 0.08)
        yield 0.2
    yield 0.8


def atk_slam(r, b):
    for k in range(2 + min(b.phase, 2)):
        b.mode = "still"
        tx = clamp(r.p.x + r.p.vx * 0.35, 80, ARENA - 80)
        ty = clamp(r.p.y + r.p.vy * 0.35, 80, ARENA - 80)
        r.hazards.append(Hazard("circle", tx, ty, 1.0, 0.3, 30 * r.edmg, r=110 + 12 * b.phase, col=(255, 90, 60)))
        yield 0.45
        b.mode = "dash"
        b.vx = (tx - b.x) / 0.5
        b.vy = (ty - b.y) / 0.5
        yield 0.5
        b.vx = b.vy = 0.0
        b.mode = "still"
        r.ring(b.x, b.y, 16, 250, 0.0, dmg=11, rad=6, col=b.bc)
        r.add_shake(8)
        r.audio.play("boom", 0.6, 0.1)
        yield 0.5
    b.mode = "hover"


def atk_dash(r, b):
    for k in range(2 + min(b.phase, 2)):
        b.mode = "still"
        a = r.ang_to_player(b.x, b.y)
        r.hazards.append(Hazard("beam", b.x, b.y, 0.8, 0.05, 0, ang=a, length=950, width=b.r * 1.4,
                                col=(255, 150, 60), harmless=True))
        yield 0.85
        b.mode = "dash"
        b.vx = math.cos(a) * 950
        b.vy = math.sin(a) * 950
        r.audio.play("dash", 0.6, 0.1)
        for _ in range(9):
            r.fx.spark(b.x, b.y, b.col, 6, 120, 0.4, 3)
            yield 0.05
        b.vx = b.vy = 0.0
        b.mode = "still"
        r.ring(b.x, b.y, 14, 240, 0.0, dmg=10, rad=6, col=b.bc)
        yield 0.55
    b.mode = "hover"


def atk_wall(r, b):
    p = r.p
    horizontal = rnd() < 0.5
    gap = (p.y if horizontal else p.x) + uni(-70, 70)
    for k in range(-4, 5):
        if k == 0:
            continue
        off = gap + k * 130
        if horizontal:
            r.hazards.append(Hazard("beam", p.x - 900, off, 1.4, 0.9, 24 * r.edmg, ang=0.0, length=1800, width=48, col=b.col))
        else:
            r.hazards.append(Hazard("beam", off, p.y - 900, 1.4, 0.9, 24 * r.edmg, ang=math.pi / 2, length=1800, width=48, col=b.col))
    r.audio.play("warn", 0.4, 0.5)
    yield 2.8


def atk_blackholes(r, b):
    p = r.p
    for i in range(2 + (1 if b.phase >= 3 else 0)):
        a = rnd() * TAU
        d = uni(160, 320)
        r.wells.append([clamp(p.x + math.cos(a) * d, 150, ARENA - 150), clamp(p.y + math.sin(a) * d, 150, ARENA - 150),
                        0.0, 6.0, True, 0.0])
    r.audio.play("warn", 0.4, 0.5)
    yield 2.0


ATTACKS = {"ring": atk_ring, "aimed": atk_aimed, "spiral": atk_spiral, "web": atk_web, "summon": atk_summon,
           "cross": atk_cross, "pulse": atk_pulse, "missiles": atk_missiles, "slam": atk_slam, "dash": atk_dash,
           "wall": atk_wall, "blackholes": atk_blackholes}


# =====================================================================
#  JEFE SECRETO: OMEGA  -  "El Ultimo Latido"
#  (este bloque va justo debajo del diccionario ATTACKS)
#  Requiere:  import colorsys   (arriba del archivo, con los demas imports)
# =====================================================================
OMEGA_PAL = [
    ((90, 230, 255), (255, 255, 255)),     # fase 1: cian / blanco
    ((255, 90, 230), (120, 200, 255)),     # fase 2: magenta / cian
    ((255, 200, 70), (255, 120, 60)),      # fase 3: oro / naranja
    ((255, 60, 90), (255, 200, 200)),      # fase 4: carmesi
    ((255, 255, 255), (255, 80, 200)),     # fase 5: blanco puro / rosa (furia final)
]


def rainbow(h, s=0.55, v=1.0):
    a, b, c = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (int(a * 255), int(b * 255), int(c * 255))


def _sp(b, v):
    """Las balas van mas rapido en cada fase (+5% por fase)."""
    return v * (1.0 + 0.05 * min(b.phase, 4))


# ---------------------------------------------------------------------
#  Ataques (cada yield = segundos de espera)
# ---------------------------------------------------------------------
def atk_om_rosa(r, b):
    """Rosa de estrellas: espirales que invierten el giro y se cruzan."""
    ph = min(b.phase, 4)
    arms = 5 + min(ph, 3)
    a = rnd() * TAU
    sg = 1.0
    for k in range(60 + 8 * ph):
        if k % 22 == 21:
            sg = -sg
        for j in range(arms):
            r.ebullet(b.x, b.y, a + j * TAU / arms, _sp(b, 185 + 25 * math.sin(k * 0.2 + j)), 14, 6,
                      rainbow(k * 0.02 + j / arms), kind=4, life=5.5)
        a += 0.17 * sg
        if k % 6 == 0:
            r.audio.play("eshoot", 0.25, 0.08)
        yield 0.1 if ph < 3 else 0.085
    yield 0.6


def atk_om_estrellas(r, b):
    """Abanicos que nacen lentos y aceleran: hay que moverse ANTES de que lleguen."""
    ph = min(b.phase, 4)
    for v in range(8 + ph):
        n = 9 + 2 * ph          # impar: siempre hay una bala directa al centro
        base = r.ang_to_player(b.x, b.y)
        for j in range(n):
            a = base + (j - (n - 1) / 2.0) * (2.4 / n)
            r.ebullet(b.x, b.y, a, 70, 14, 6, rainbow(v * 0.11 + j / n * 0.3), kind=5, life=6.0, hm=210 + 20 * ph)
        r.audio.play("eshoot", 0.4, 0.1)
        yield 0.55
    yield 0.8


def atk_om_convergencia(r, b):
    """Un anillo enorme se cierra sobre ti: busca el pasillo y sal por el."""
    p = r.p
    ph = min(b.phase, 4)
    for w in range(3 + (1 if ph >= 2 else 0)):
        cx, cy = p.x, p.y
        R = 560.0
        gaps = [rnd() * TAU for _ in range(2 + (w % 2))]
        r.hazards.append(Hazard("circle", cx, cy, 0.9, 0.05, 0, r=R, col=b.col, harmless=True))
        yield 0.9
        n = 44
        for i in range(n):
            a = i * TAU / n
            if any(abs(ang_diff(g, a)) < 0.17 for g in gaps):
                continue
            r.ebullet(cx + math.cos(a) * R, cy + math.sin(a) * R, a + math.pi, _sp(b, 215), 14, 6,
                      rainbow(i / n), kind=4, life=4.0)
        r.audio.play("warn", 0.3, 0.1)
        yield 1.5
    yield 0.4


def atk_om_tablero(r, b):
    """Tablero de ajedrez: explotan las casillas de un color, luego las del otro."""
    p = r.p
    ph = min(b.phase, 4)
    S = 190
    ox = round(p.x / S) * S
    oy = round(p.y / S) * S
    par = 0 if rnd() < 0.5 else 1
    warn = 1.25 - 0.06 * ph
    for w in range(3 + (1 if ph >= 3 else 0)):
        for i in range(-4, 5):
            for j in range(-4, 5):
                if (i + j) % 2 != par:
                    continue
                x = ox + i * S
                y = oy + j * S
                if 60 < x < ARENA - 60 and 60 < y < ARENA - 60:
                    r.hazards.append(Hazard("circle", x, y, warn, 0.25, 34 * r.edmg, r=92,
                                            col=rainbow(0.55 + 0.4 * par, 0.6)))
        r.audio.play("warn", 0.4, 0.1)
        yield warn + 0.25
        par = 1 - par
    yield 0.4


def atk_om_reloj(r, b):
    """Manecillas de laser que giran; desde la fase 3 hay un segundo juego a contramarcha."""
    ph = min(b.phase, 4)
    b.mode = "still"
    n = 6 + ph
    sp = 0.42 + 0.05 * ph
    a0 = rnd() * TAU
    for j in range(n):
        r.hazards.append(Hazard("beam", b.x, b.y, 1.5, 3.6, 26 * r.edmg, ang=a0 + j * TAU / n, length=1800,
                                width=26, spin=sp, col=rainbow(j / n), follow=b))
    if ph >= 2:
        m = max(3, n // 2)
        for j in range(m):
            r.hazards.append(Hazard("beam", b.x, b.y, 1.5, 3.6, 26 * r.edmg, ang=a0 + (j + 0.5) * TAU / m,
                                    length=1800, width=26, spin=-sp * 0.8, col=(255, 255, 255), follow=b))
    r.audio.play("warn", 0.5, 0.5)
    yield 5.4
    b.mode = "hover"


def atk_om_pulso(r, b):
    """Anillos con hueco que se desplaza como una escalera: hay que ir 'bailando' con el hueco."""
    ph = min(b.phase, 4)
    g = r.ang_to_player(b.x, b.y) + 0.6
    d = 0.45 + 0.05 * ph
    for k in range(8 + ph):
        if k == 4:
            d = -d
        n = 56
        for i in range(n):
            a = i * TAU / n
            if abs(ang_diff(g, a)) < 0.2 or (ph >= 2 and abs(ang_diff(g + math.pi, a)) < 0.2):
                continue
            r.ebullet(b.x, b.y, a, _sp(b, 235), 14, 6, rainbow(k * 0.13 + i / n * 0.2), kind=4, life=6.5)
        g += d
        r.audio.play("eshoot", 0.5, 0.1)
        yield 0.7
    yield 0.5


def atk_om_cometa(r, b):
    """Embestidas relampago que dejan una estela de esporas estaticas (zona vedada unos segundos)."""
    ph = min(b.phase, 4)
    for k in range(3 + (1 if ph >= 3 else 0)):
        b.mode = "still"
        a = r.ang_to_player(b.x, b.y)
        r.hazards.append(Hazard("beam", b.x, b.y, 0.9, 0.05, 0, ang=a, length=1500, width=b.r * 1.5,
                                col=(255, 255, 255), harmless=True))
        yield 0.95
        b.mode = "dash"
        b.vx = math.cos(a) * 1250
        b.vy = math.sin(a) * 1250
        r.audio.play("dash", 0.7, 0.1)
        for i in range(14):
            r.ebullet(b.x, b.y, 0.0, 0.0, 14, 8, rainbow(i / 14 + k * 0.2), kind=6, life=3.2)
            r.fx.spark(b.x, b.y, b.col, 5, 160, 0.4, 3)
            yield 0.045
        b.vx = b.vy = 0.0
        b.mode = "still"
        r.ring(b.x, b.y, 18, 220, rnd() * TAU, 14, 6, rainbow(k * 0.25), kind=4)
        yield 0.7
    b.mode = "hover"


def atk_om_refugio(r, b):
    """Explosion global: solo te salvas dentro de un REFUGIO verde (marcado antes)."""
    p = r.p
    ph = min(b.phase, 4)
    for k in range(2 + (1 if ph >= 3 else 0)):
        b.mode = "still"
        zones = []
        for i in range(3 - (1 if ph >= 3 else 0)):
            a = rnd() * TAU
            d = uni(180, 380)
            zx = clamp(p.x + math.cos(a) * d, 160, ARENA - 160)
            zy = clamp(p.y + math.sin(a) * d, 160, ARENA - 160)
            zones.append((zx, zy))
            r.hazards.append(Hazard("safe", zx, zy, 2.6, 0.35, 0, r=95))
        r.banner("¡BUSCA REFUGIO!", "", (110, 255, 190), 1.8)
        r.audio.play("warn", 0.6, 0.5)
        for s in range(5):
            r.ring(b.x, b.y, 24, 150, rnd() * TAU, 12, 6, rainbow(s * 0.2), kind=4)
            yield 0.5
        yield 0.1
        inside = any(math.hypot(p.x - zx, p.y - zy) < 87 for zx, zy in zones)
        r.wflash = 0.8
        r.add_shake(24)
        r.audio.play("boom", 1.0, 0.1)
        r.fx.ring(b.x, b.y, b.r, 900, 0.7, (255, 255, 255), 8)
        for zx, zy in zones:
            r.fx.ring(zx, zy, 20, 130, 0.5, (110, 255, 190), 4)
        if not inside:
            r.hurt_player(48 * r.edmg, "omega")
        yield 0.9
    b.mode = "hover"


def atk_om_vortice(r, b):
    """Dos agujeros negros hostiles + espiral: te arrastran hacia el centro."""
    p = r.p
    for i in range(2):
        a = rnd() * TAU
        d = uni(200, 340)
        r.wells.append([clamp(p.x + math.cos(a) * d, 150, ARENA - 150),
                        clamp(p.y + math.sin(a) * d, 150, ARENA - 150), 0.0, 7.0, True, 0.0])
    r.audio.play("warn", 0.5, 0.5)
    a = rnd() * TAU
    for k in range(60):
        for j in range(3):
            r.ebullet(b.x, b.y, a + j * TAU / 3, _sp(b, 200), 13, 6, rainbow(k * 0.03), kind=4, life=6.0)
        a += 0.2
        yield 0.1
    yield 0.8


ATTACKS.update({"om_rosa": atk_om_rosa, "om_estrellas": atk_om_estrellas, "om_convergencia": atk_om_convergencia,
                "om_tablero": atk_om_tablero, "om_reloj": atk_om_reloj, "om_pulso": atk_om_pulso,
                "om_cometa": atk_om_cometa, "om_refugio": atk_om_refugio, "om_vortice": atk_om_vortice})


# ---------------------------------------------------------------------
#  Ataques "de ambiente": corren en paralelo al ataque principal segun la fase
# ---------------------------------------------------------------------
def omega_amb_latido(r, b):
    while True:
        r.fx.ring(b.x, b.y, b.r, b.r * 2.8, 0.8, b.col, 3)
        if b.phase >= 4:
            r.fx.spark(b.x, b.y, rainbow(r.ui_t * 0.3), 14, 300, 0.7, 3)
        yield 0.9


def omega_amb_orbes(r, b):
    yield 1.5
    while True:
        a = r.ang_to_player(b.x, b.y)
        for s in (-0.28, 0.28):
            r.ebullet(b.x, b.y, a + s, 165, 13, 7, rainbow(r.ui_t * 0.2), kind=4, life=6.0)
        yield 2.2


def omega_amb_aguja(r, b):
    yield 2.0
    while True:
        r.fx.ring(b.x, b.y, b.r * 0.6, b.r * 1.4, 0.35, (255, 255, 255), 2)
        yield 0.4
        a = r.ang_to_player(b.x, b.y)
        r.ebullet(b.x, b.y, a, 540, 16, 5, (255, 255, 255), kind=3, life=2.5)
        r.audio.play("laser", 0.25, 0.1)
        yield 1.25


def omega_amb_ira(r, b):
    yield 3.0
    p = r.p
    while True:
        for i in range(3):
            r.hazards.append(Hazard("circle", clamp(p.x + uni(-380, 380), 80, ARENA - 80),
                                    clamp(p.y + uni(-380, 380), 80, ARENA - 80), 1.2, 0.3, 30 * r.edmg,
                                    r=uni(60, 85), col=(255, 90, 160)))
        yield 1.5


def omega_amb_combo(r, b, delay):
    """Lanza ataques ligeros EN PARALELO al ataque principal (fases 4 y 5)."""
    yield delay
    while True:
        sub = ATTACKS[random.choice(("om_estrellas", "om_pulso", "om_rosa"))](r, b)
        for w in sub:
            yield w
        yield 2.5


def omega_hook(r, b, ph):
    """Se llama al aparecer (fase 0) y en cada cambio de fase."""
    pal = OMEGA_PAL[min(ph, 4)]
    b.col = pal[0]
    b.bc = cmix(pal[0], (255, 255, 255), 0.35)
    b.amb = [[omega_amb_latido(r, b), 0.0]]
    if ph >= 1:
        b.amb.append([omega_amb_orbes(r, b), 0.0])
    if ph >= 2:
        b.amb.append([omega_amb_aguja(r, b), 0.0])
        b.amb.append([omega_amb_combo(r, b, 4.0), 0.0])
    if ph >= 3:
        b.amb.append([omega_amb_ira(r, b), 0.0])
        b.amb.append([omega_amb_combo(r, b, 7.0), 0.0])
    if ph >= 4:
        b.amb.append([omega_amb_combo(r, b, 10.0), 0.0])
    b.inv_t = 2.2 if ph >= 1 else 0.0
    r.wflash = 1.0 if ph == 0 else 0.7
    if ph == 0:
        for i in range(4):
            r.fx.ring(b.x, b.y, 20, 900, 0.6 + 0.15 * i, rainbow(i * 0.2), 6)


PHASE_HOOKS = {"omega": omega_hook}


# ---------------------------------------------------------------------
#  Dibujo de OMEGA
# ---------------------------------------------------------------------
def draw_omega(surf, b, x, y, t, r, fl):
    ph = min(b.phase, 4)
    c1, c2 = OMEGA_PAL[ph]
    if fl:
        c1 = c2 = (255, 255, 255)
    ix = int(x)
    iy = int(y)
    P = pygame.draw.polygon
    C = pygame.draw.circle
    L = pygame.draw.line
    cos = math.cos
    sin = math.sin
    add_glow(surf, x, y, r * 3.2, cmul(c1, 0.55))
    add_glow(surf, x, y, r * 2.0, cmul(c2, 0.35))
    rot = t * 0.35
    R1 = r * 1.75
    C(surf, cmul(c1, 0.55), (ix, iy), int(R1), 2)
    C(surf, cmul(c2, 0.30), (ix, iy), int(R1 * 1.12), 1)
    for i in range(48):
        a = rot + i * TAU / 48
        major = (i % 4 == 0)
        ln = 6 + (10 if major else 0) + 4 * sin(t * 3 + i)
        L(surf, c1 if major else cmul(c1, 0.5), (x + cos(a) * R1, y + sin(a) * R1),
          (x + cos(a) * (R1 + ln), y + sin(a) * (R1 + ln)), 2 if major else 1)
    for i in range(12):
        a = -rot * 1.6 + i * TAU / 12
        out = r * (1.55 + 0.22 * sin(t * 3 + i * 0.9))
        bs = r * 1.1
        tip = (x + cos(a) * out, y + sin(a) * out)
        lf = (x + cos(a - 0.12) * bs, y + sin(a - 0.12) * bs)
        rt = (x + cos(a + 0.12) * bs, y + sin(a + 0.12) * bs)
        cc = c1 if i % 2 == 0 else c2
        P(surf, cmul(cc, 0.22), [tip, lf, rt])
        P(surf, cc, [tip, lf, rt], 2)
    C(surf, cmul(c1, 0.10), (ix, iy), int(r * 0.98))
    P(surf, c1, poly(x, y, r, 12, t * 0.4), 4)
    P(surf, c2, poly(x, y, r * 0.8, 6, -t * 0.9), 3)
    P(surf, (255, 255, 255), poly(x, y, r * 0.55, 3, t * 1.7), 2)
    P(surf, cmul(c1, 0.8), poly(x, y, r * 0.55, 3, t * 1.7 + math.pi), 1)
    pul = 1.0 + 0.12 * sin(t * 6)
    C(surf, (0, 0, 0), (ix, iy), int(r * 0.30 * pul))
    C(surf, (255, 255, 255), (ix, iy), int(r * 0.30 * pul), 3)
    for i in range(8):
        a = i * TAU / 8 + t * 0.5
        L(surf, c1, (x + cos(a) * r * 0.32, y + sin(a) * r * 0.32), (x + cos(a) * r * 0.42, y + sin(a) * r * 0.42), 2)
    px = x + cos(b.aim) * r * 0.10
    py = y + sin(b.aim) * r * 0.10
    C(surf, c1, (int(px), int(py)), max(3, int(r * 0.12)))
    C(surf, (255, 255, 255), (int(px), int(py)), max(2, int(r * 0.05)))
    for i in range(4):
        a = t * 1.1 + i * TAU / 4
        rad = r * 2.35
        for k in range(1, 7):
            a2 = a - k * 0.07
            C(surf, cmul(c2, 0.6 - k * 0.08), (int(x + cos(a2) * rad), int(y + sin(a2) * rad)), 3)
        sx = x + cos(a) * rad
        sy = y + sin(a) * rad
        P(surf, c2, poly(sx, sy, 9, 4, t * 3), 2)
        add_glow(surf, sx, sy, 26, cmul(c2, 0.5))
    if b.inv_t > 0:
        C(surf, (255, 255, 255), (ix, iy), int(r * 1.3 + sin(t * 20) * 3), 2)
        C(surf, cmul(c1, 0.6), (ix, iy), int(r * 1.38), 1)


# =====================================================================
#  9. INTERFAZ: ENTRADA, BOTONES Y NAVEGACION
# =====================================================================
class Inp:
    """Estado de entrada de un fotograma (lo rellena la App; el bot de pruebas tambien)."""

    def __init__(self):
        self.mx = 0.0
        self.my = 0.0
        self.sx = W / 2.0
        self.sy = H / 2.0
        self.fire = False


class Btn:
    def __init__(self, rect, label, action=None, adj=None, col=(80, 205, 255), size=32, enabled=None, sub=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.action = action
        self.adj = adj
        self.col = col
        self.size = size
        self.enabled = enabled
        self.sub = sub

    def on(self):
        return True if self.enabled is None else bool(self.enabled())

    def text(self):
        return self.label() if callable(self.label) else self.label

    def subtext(self):
        if self.sub is None:
            return None
        return self.sub() if callable(self.sub) else self.sub


def draw_btn(surf, b, selected, t):
    r = b.rect
    en = b.on()
    col = b.col if en else (95, 95, 115)
    pulse = 0.85 + 0.15 * math.sin(t * 8) if selected else 0.6
    pygame.draw.rect(surf, cmul(col, 0.30 if selected else 0.13), r, border_radius=8)
    pygame.draw.rect(surf, cmul(col, pulse), r, 3 if selected else 2, border_radius=8)
    sub = b.subtext()
    cy = r.centery - (9 if sub else 0)
    draw_text(surf, b.text(), b.size, (255, 255, 255) if en else (135, 135, 155), r.centerx, cy, "center")
    if sub:
        draw_text(surf, sub, 20, cmul(col, 1.0), r.centerx, r.centery + 15, "center")
    if b.adj is not None and en:
        for sg in (-1, 1):
            x = r.centerx + sg * (r.w // 2 - 22)
            pygame.draw.polygon(surf, cmul(col, pulse), [(x + sg * 7, r.centery), (x - sg * 5, r.centery - 9), (x - sg * 5, r.centery + 9)])


class ButtonNav:
    """Navegacion por teclado y raton para una lista de botones (self.btns / self.sel)."""

    def nav_init(self):
        self.btns = []
        self.sel = 0

    def nav_press(self, i, mx=None):
        if not (0 <= i < len(self.btns)):
            return
        b = self.btns[i]
        if not b.on():
            return
        self.app.audio.play("click", 0.6)
        if b.adj is not None and b.action is None:
            b.adj(1 if (mx is None or mx >= b.rect.centerx) else -1)
        elif b.action:
            b.action()

    def nav_move(self, d):
        n = len(self.btns)
        if not n:
            return
        for _ in range(n):
            self.sel = (self.sel + d) % n
            if self.btns[self.sel].on():
                break
        self.app.audio.play("select", 0.35)

    def nav_event(self, e):
        if not self.btns:
            return False
        if e.type == pygame.MOUSEMOTION:
            for i, b in enumerate(self.btns):
                if b.rect.collidepoint(e.pos) and b.on() and i != self.sel:
                    self.sel = i
                    self.app.audio.play("select", 0.25)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i, b in enumerate(self.btns):
                if b.rect.collidepoint(e.pos):
                    self.sel = i
                    self.nav_press(i, e.pos[0])
                    return True
        elif e.type == pygame.KEYDOWN:
            k = e.key
            if k in (pygame.K_UP, pygame.K_w):
                self.nav_move(-1)
            elif k in (pygame.K_DOWN, pygame.K_s):
                self.nav_move(1)
            elif k in (pygame.K_LEFT, pygame.K_a):
                if 0 <= self.sel < len(self.btns) and self.btns[self.sel].adj is not None:
                    self.btns[self.sel].adj(-1)
                    self.app.audio.play("select", 0.4)
            elif k in (pygame.K_RIGHT, pygame.K_d):
                if 0 <= self.sel < len(self.btns) and self.btns[self.sel].adj is not None:
                    self.btns[self.sel].adj(1)
                    self.app.audio.play("select", 0.4)
            elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.nav_press(self.sel)
                return True
        return False

    def nav_draw(self, surf, t):
        for i, b in enumerate(self.btns):
            draw_btn(surf, b, i == self.sel, t)


# =====================================================================
#  10. LOGICA DE LA PARTIDA
# =====================================================================
GEM_COL = [(70, 190, 255), (90, 255, 150), (210, 120, 255)]
POWERUPS = [("heart", 3.0), ("magnet", 2.0), ("bomb", 1.5), ("shield", 1.5), ("double", 1.5), ("freeze", 1.0)]


def wchoice(pairs):
    tot = sum(w for _, w in pairs)
    r = rnd() * tot
    acc = 0.0
    for k, w in pairs:
        acc += w
        if r <= acc:
            return k
    return pairs[-1][0]


class RunLogic:
    def __init__(self, app, cid, diff):
        self.app = app
        self.save = app.save
        self.opts = app.save["opts"]
        self.audio = app.audio
        self.fx = FX(app)
        self.cid = cid
        self.diff = diff
        dd = DIFFS[diff]
        self.hpm = dd[1]
        self.edm = dd[2]
        self.fragm = dd[3]
        self.nav_init()
        self.nid = 0
        self.p = Player(self, cid)
        self.enemies = []
        self.bullets = []
        self.ebullets = []
        self.gems = []
        self.drops = []
        self.hazards = []
        self.mines = []
        self.wells = []
        self.bolts = []
        self.grid = {}
        self.boss = None
        self.mode = "play"
        self.t = 0.0
        self.ui_t = 0.0
        self.frame = 0
        self.kills = 0
        # --- Director IA: Nivel de Amenaza ---
        self.threat = 0.0        # 0..100
        self.threat_t = 0.0      # temporizador del evaluador
        self.threat_kills = 0    # bajas en la ventana actual
        self.threat_dmg = 0.0    # dano recibido en la ventana actual
        self.wall_cd = 0.0
        self.alert_t = 0.0       # cuenta atras del aviso de La Muralla
        self.diff_tag = self.read_difficulty()
        self.score = 0
        self.combo = 0
        self.combo_t = 0.0
        self.combo_mult = 1.0
        self.bosses_killed = 0
        self.frags_run = 0
        self.specials_used = 0
        self.endless = False
        self.shake = 0.0
        self.flash_t = 0.0
        self.wflash = 0.0
        self.boss_t = STAGE_TIME
        self.hitstop = 0.0
        self.slowmo_t = 0.0
        self.slow_t = 0.0
        self.slow_f = 1.0
        self.salvo = 0
        self.salvo_t = 0.0
        self.banners = []
        self.pending = self.save["meta"]["start"]
        self.cards = []
        self.card_rects = []
        self.reroll_rect = pygame.Rect(0, 0, 10, 10)
        self.card_sel = 0
        self.rerolls = 2
        self.camx = 0.0
        self.camy = 0.0
        self.gl = 0
        self.clear_t = 0.0
        self.dead_t = 0.0
        self.win = False
        self.win_counted = False
        self.mouse_w = (ARENA / 2, ARENA / 2)
        self.last_move = (0.0, 0.0)
        self.c_kills = 0
        self.c_bosses = 0
        self.c_frag = 0
        self.counted_run = False
        self.earned = 0
        self.edmg = 1.0
        self.inp = Inp()
        self.star_layers = []
        for dep, n, side, br, spd in STAR_LAYERS:
            pts = [(rnd() * W, rnd() * H, rnd() * TAU, br * (0.5 + rnd() * 0.5)) for _ in range(n)]
            self.star_layers.append((dep, side, spd, pts))
        # capa extra de estrellas finas para el modo REALISTA
        self.star_extra = [(rnd() * W, rnd() * H, rnd() * TAU, 0.5 + rnd() * 0.6) for _ in range(300)]
        # campo estelar denso de los sectores de nebulosa
        self.star_dense = [(rnd() * W, rnd() * H, rnd() * TAU, 0.45 + rnd() * 0.75) for _ in range(460)]
        self.anomaly_used = False
        self.anomaly_t = 0.0
        self.anomaly_dur = 10.0
        self.frag_bonus = 1.0
        self.nebulas = []
        self.radar = pygame.Surface((150, 150))
        self.dim = pygame.Surface((W, H), pygame.SRCALPHA)
        self.dim.fill((2, 3, 12, 178))
        self.start_stage(0)

    # ------------------------------------------------------------------
    def start_stage(self, si):
        self.si = si
        self.stage = STAGES[si % len(STAGES)]
        self.frag_bonus = max(self.frag_bonus, self.stage.get("frag_mul", 1.0))
        self.boss_t = self.stage.get("boss_t", STAGE_TIME)
        self.stage_t = 0.0
        self.budget = 6.0
        self.boss = None
        self.boss_spawned = False
        self.clear_t = 0.0
        self.edmg = self.edm * (1 + 0.14 * si)
        self.enemies = []
        self.bullets = []
        self.ebullets = []
        self.gems = []
        self.drops = []
        self.hazards = []
        self.wells = []
        self.mines = []
        self.bolts = []
        self.events = [(25.0, "ring"), (45.0, "elite"), (62.0, "wave"), (78.0, "elite"), (90.0, "ring")]
        if si >= 2:
            self.events += [(35.0, "elite"), (70.0, "ring")]
        if si >= 4:
            self.events += [(15.0, "wave"), (55.0, "elite"), (84.0, "wave")]
        self.events.sort()
        if self.stage.get("calm"):
            self.events = []
        self.met_t = 5.0
        self.beam_t = 8.0
        p = self.p
        p.x = p.y = ARENA / 2.0
        p.vx = p.vy = 0.0
        p.inv = 1.5
        p.trail = []
        self.camx = p.x - W / 2.0
        self.camy = p.y - H / 2.0
        self.fx.clear()
        self.banner(self.stage["name"], self.stage["sub"], self.stage["acc"], 3.2)
        self.audio.set_music(self.stage.get("music", "battle"))
        self.build_nebulas()
        # anomalia gravitatoria: una sola vez por partida, al superar el sector medio
        if not self.anomaly_used and si >= (CAMPAIGN + 1) // 2:
            self.anomaly_used = True
            self.anomaly_t = self.anomaly_dur
            self.banner("ANOMALÍA GRAVITATORIA", "La inercia se invierte", (190, 140, 255), 3.2)
            self.audio.play("warn", 0.8, 0.1)
            self.add_shake(8)

    def hp_scale(self):
        return (1 + 0.55 * self.si) * (1 + 0.45 * min(1.0, self.stage_t / STAGE_TIME)) * self.hpm

    # ------------------------------------------------------------------
    #  utilidades
    # ------------------------------------------------------------------
    def add_shake(self, m):
        self.shake = min(30.0, max(self.shake, m))

    def glow(self, surf, x, y, r, col):
        if self.gl > 0:
            self.gl -= 1
            add_glow(surf, x, y, r, col)

    def banner(self, title, sub, col, dur=2.5):
        self.banners.append([title, sub, col, 0.0, dur])
        if len(self.banners) > 3:
            self.banners.pop(0)

    def build_grid(self):
        g = {}
        for e in self.enemies:
            key = (int(e.x) // CELL, int(e.y) // CELL)
            l = g.get(key)
            if l is None:
                g[key] = [e]
            else:
                l.append(e)
        self.grid = g

    def near(self, x, y, rad):
        g = self.grid
        x0 = int(x - rad) // CELL
        x1 = int(x + rad) // CELL
        y0 = int(y - rad) // CELL
        y1 = int(y + rad) // CELL
        out = []
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                l = g.get((cx, cy))
                if l:
                    out += l
        return out

    def nearest(self, x, y, rad, exclude=None):
        best = None
        bd = rad * rad
        for e in self.near(x, y, rad):
            if e.dead or e.ghost:
                continue
            if exclude and e.id in exclude:
                continue
            d = (e.x - x) ** 2 + (e.y - y) ** 2
            if d < bd:
                bd = d
                best = e
        b = self.boss
        if b is not None and not b.dead and b.t > 2.0 and not (exclude and -1 in exclude):
            dd = math.hypot(b.x - x, b.y - y) - b.r
            if dd < math.sqrt(bd) and dd < rad:
                best = b
        return best

    def ang_to_player(self, x, y):
        return math.atan2(self.p.y - y, self.p.x - x)

    def ebullet(self, x, y, ang, spd, dmg=8, rad=6, col=None, kind=0, life=7.0, hm=0.0):
        if len(self.ebullets) > 700:
            return
        self.ebullets.append(EBullet(x, y, ang, spd, dmg * self.edmg, rad, col or (255, 120, 110), kind, life, hm))

    def ring(self, x, y, n, spd, off=0.0, dmg=8, rad=6, col=None, kind=0):
        for i in range(n):
            self.ebullet(x, y, off + i * TAU / n, spd, dmg, rad, col, kind)

    def spawn_pos(self, dmin=780.0, dmax=900.0):
        p = self.p
        x = y = ARENA / 2.0
        for _ in range(10):
            a = rnd() * TAU
            d = uni(dmin, dmax)
            x = clamp(p.x + math.cos(a) * d, 40, ARENA - 40)
            y = clamp(p.y + math.sin(a) * d, 40, ARENA - 40)
            if abs(x - p.x) > W * 0.5 + 60 or abs(y - p.y) > H * 0.5 + 60:
                break
        return x, y

    def spawn_enemy(self, kind, x=None, y=None, elite=False, hp_mul=1.0):
        if x is None:
            x, y = self.spawn_pos()
        x = clamp(x, 20, ARENA - 20)
        y = clamp(y, 20, ARENA - 20)
        e = Enemy(self, kind, x, y, self.hp_scale() * hp_mul, elite)
        e.xp *= (1 + 0.08 * self.si)
        e.spd *= 1.0 + 0.05 * min(self.si, 8)
        e.spd *= self.stage.get("spd_mul", 1.0)
        if kind == "turret":
            e.ang = rnd() * TAU
        self.enemies.append(e)
        return e

    # ------------------------------------------------------------------
    #  entrada de acciones
    # ------------------------------------------------------------------
    def do_dash(self):
        p = self.p
        if self.mode != "play" or p.dash_cd > 0 or p.dash_t > 0:
            return
        mx, my = self.last_move
        n = math.hypot(mx, my)
        if n < 0.1:
            mx, my = math.cos(p.ang), math.sin(p.ang)
            n = 1.0
        p.dash_dx = mx / n
        p.dash_dy = my / n
        p.dash_t = 0.20
        p.dash_cd = p.dash_cdmax
        p.inv = max(p.inv, 0.30)
        self.audio.play("dash", 0.6, 0.1)
        self.fx.spark(p.x, p.y, p.c["col"], 12, 220, 0.35, 3)

    def do_special(self):
        p = self.p
        if self.mode != "play" or p.special < 100:
            return
        p.special = 0.0
        self.specials_used += 1
        s = p.c["special"]
        name = SPECIALS[s][0]
        self.banner(name, "", p.c["col"], 1.2)
        if s == "nova":
            self.nova(p.x, p.y, 540, (80 + 6 * p.level) * p.dmg_mult)
        elif s == "slow":
            self.slow_t = 5.0
            self.slow_f = 0.28
            self.fx.ring(p.x, p.y, 20, 600, 0.6, p.c["col"], 5)
            self.audio.play("nova", 0.8, 0.1)
        elif s == "missiles":
            self.salvo = 16
            self.salvo_t = 0.0
            self.audio.play("nova", 0.6, 0.1)
        elif s == "blackhole":
            self.wells.append([self.mouse_w[0], self.mouse_w[1], 0.0, 5.0, False, 0.0])
            self.audio.play("nova", 0.8, 0.1)
        elif s == "plasma":
            bx = p.x + math.cos(p.ang) * 92
            by = p.y + math.sin(p.ang) * 92
            rad = 168
            self.fx.ring(bx, by, 12, rad, 0.40, (255, 255, 255), 5)
            self.fx.ring(bx, by, 12, rad * 0.8, 0.32, p.c["col"], 4)
            self.fx.cone(bx, by, p.ang, 0.95, p.c["col"], 26, 620, 0.42, 4)
            self.audio.play("shotgun", 0.9, 0.1)
            self.area_damage(bx, by, rad, (110 + 8 * p.level) * p.dmg_mult, kb=860)
            self.ebullets = [b for b in self.ebullets if (b.x - bx) ** 2 + (b.y - by) ** 2 > rad * rad]
        self.add_shake(10)
        if self.specials_used >= 5:
            self.app.unlock("especiales")

    def nova(self, x, y, rad, dmg):
        self.fx.ring(x, y, 10, rad, 0.55, (255, 255, 255), 6)
        self.fx.ring(x, y, 10, rad * 0.8, 0.45, self.p.c["col"], 4)
        self.fx.spark(x, y, self.p.c["col"], 60, 600, 0.8, 3)
        self.audio.play("nova", 0.9, 0.1)
        self.add_shake(16)
        self.area_damage(x, y, rad, dmg, kb=700)
        self.ebullets = [b for b in self.ebullets if (b.x - x) ** 2 + (b.y - y) ** 2 > rad * rad]

    # ------------------------------------------------------------------
    #  dano y muertes
    # ------------------------------------------------------------------
    def damage_enemy(self, e, dmg, crit=False, kx=0.0, ky=0.0, quiet=False):
        if e.dead or e.ghost:
            return
        if self.p.buffs["double"] > 0:
            dmg *= 2.0
        e.hp -= dmg
        e.flash = 0.07
        m = 18.0 / (e.r + 6.0)
        e.kx += kx * m
        e.ky += ky * m
        if not quiet and self.opts["dmgnum"]:
            self.fx.text(e.x, e.y - e.r, str(int(dmg)), (255, 235, 120) if crit else (255, 255, 255), 26 if crit else 20)
        elif not quiet:
            self.fx.spark(e.x, e.y, e.col, 2, 130, 0.25, 2)
        if e.hp <= 0:
            self.kill_enemy(e)

    def damage_boss(self, dmg, crit=False, quiet=False):
        b = self.boss
        if b is None or b.dead or b.t < 2.0:
            return
        if b.shielded or b.inv_t > 0:
            self.fx.spark(b.x + uni(-b.r, b.r), b.y + uni(-b.r, b.r), (120, 255, 255), 2, 140, 0.25, 2)
            return
        if self.p.buffs["double"] > 0:
            dmg *= 2.0
        b.hp -= dmg
        b.flash = 0.06
        self.p.special = min(100.0, self.p.special + dmg * 0.02)
        if not quiet and self.opts["dmgnum"] and rnd() < 0.6:
            self.fx.text(b.x + uni(-b.r, b.r), b.y - b.r, str(int(dmg)), (255, 235, 120) if crit else (255, 255, 255),
                         28 if crit else 22)
        if b.hp <= 0:
            self.kill_boss()

    def dmg_target(self, t, dmg, crit=False, quiet=False):
        if isinstance(t, Boss):
            self.damage_boss(dmg, crit, quiet)
        else:
            self.damage_enemy(t, dmg, crit, 0.0, 0.0, quiet)

    def area_damage(self, x, y, rad, dmg, kb=260.0, crit=False, quiet=False):
        n = 0
        for e in self.near(x, y, rad + 40):
            if e.dead:
                continue
            dx = e.x - x
            dy = e.y - y
            d = math.hypot(dx, dy)
            if d < rad + e.r:
                if d > 0.01:
                    ux = dx / d
                    uy = dy / d
                else:
                    ux, uy = 1.0, 0.0
                self.damage_enemy(e, dmg, crit, ux * kb, uy * kb, quiet)
                n += 1
        b = self.boss
        if b is not None and not b.dead and math.hypot(b.x - x, b.y - y) < rad + b.r:
            self.damage_boss(dmg, crit, quiet)
            n += 1
        return n

    def explode_bullet(self, b):
        rad = b.explode
        if rad <= 0:
            return
        self.fx.spark(b.x, b.y, b.col, 14, 260, 0.45, 3)
        self.fx.ring(b.x, b.y, rad * 0.3, rad, 0.28, b.col, 3)
        self.audio.play("boom", 0.3, 0.07)
        self.add_shake(2.0 + rad * 0.02)
        self.area_damage(b.x, b.y, rad, b.dmg * 0.6, kb=240, crit=b.crit)
        if b.cl:
            for i in range(5):
                a = rnd() * TAU
                self.bullets.append(Bullet(b.x, b.y, a, 270, b.dmg * 0.35, 4, 1.2, 0, b.col, False, 0, 3.5, 0, "n"))

    def chain_lightning(self, x, y, first, n, dmg, jump):
        pts = [(x, y)]
        cur = first
        hit = []
        for _ in range(n):
            if cur is None:
                break
            pts.append((cur.x, cur.y))
            self.dmg_target(cur, dmg)
            hit.append(cur.id)
            cur = self.nearest(cur.x, cur.y, jump, exclude=hit)
        jag = [pts[0]]
        for i in range(1, len(pts)):
            x0, y0 = pts[i - 1]
            x1, y1 = pts[i]
            for s in (1, 2):
                t = s / 3.0
                jag.append((x0 + (x1 - x0) * t + uni(-10, 10), y0 + (y1 - y0) * t + uni(-10, 10)))
            jag.append((x1, y1))
        self.bolts.append([jag, 0.22])
        self.audio.play("zap", 0.4, 0.06)

    def heal(self, n):
        p = self.p
        before = p.hp
        p.hp = min(p.max_hp, p.hp + n)
        if p.hp - before >= 1:
            self.fx.text(p.x, p.y - 26, "+%d" % int(p.hp - before), (120, 255, 140), 22)

    def hurt_player(self, dmg, src=None):
        p = self.p
        if p.inv > 0 or p.dash_t > 0 or self.mode != "play":
            return False
        if p.buffs["shield"] > 0:
            p.inv = 0.4
            self.fx.ring(p.x, p.y, 14, 50, 0.3, (110, 240, 255), 3)
            self.audio.play("shield", 0.5, 0.1)
            return False
        if p.L("escudo") and p.shield_ok:
            p.shield_ok = False
            p.shield_t = max(5.0, 14.0 - 2.5 * (p.L("escudo") - 1))
            p.inv = 0.6
            self.fx.ring(p.x, p.y, 14, 70, 0.4, (110, 240, 255), 4)
            self.fx.spark(p.x, p.y, (110, 240, 255), 16, 260, 0.5, 3)
            self.audio.play("shield", 0.7, 0.1)
            return False
        dmg = max(1.0, dmg * (1 - p.armor))
        p.hp -= dmg
        self.threat_dmg += dmg
        p.inv = 0.75
        self.flash_t = 0.35
        self.add_shake(6 + min(8.0, dmg * 0.25))
        self.audio.play("hurt", 0.8, 0.15)
        self.combo = 0
        self.combo_t = 0.0
        self.fx.spark(p.x, p.y, (255, 80, 80), 14, 260, 0.5, 3)
        b = self.boss
        if b is not None and not b.dead and b.t > 2.0:
            b.hurt_taken = True
        if p.hp <= 0:
            self.player_down()
        return True

    def player_down(self):
        p = self.p
        if p.revives > 0:
            p.revives -= 1
            p.hp = p.max_hp * 0.5
            p.inv = 3.0
            self.banner("¡SEGUNDA VIDA!", "", (255, 90, 120), 2.0)
            self.nova(p.x, p.y, 600, 150 * p.dmg_mult)
            self.ebullets = []
            return
        p.hp = 0
        self.mode = "dying"
        self.dead_t = 2.0
        self.fx.spark(p.x, p.y, p.c["col"], 80, 520, 1.0, 4)
        self.fx.ring(p.x, p.y, 10, 300, 0.8, (255, 255, 255), 5)
        self.add_shake(22)
        self.audio.play("boom", 1.0, 0.1)
        self.audio.set_music(None)

    def kill_enemy(self, e, silent=False):
        if e.dead:
            return
        e.dead = True
        p = self.p
        fx = self.fx
        fx.spark(e.x, e.y, e.col, 10 if not silent else 4, 260, 0.5, 3)
        if e.elite or e.r > 20:
            fx.ring(e.x, e.y, e.r, e.r * 3, 0.35, e.col, 3)
        self.drop_gems(e.x, e.y, e.xp)
        if silent:
            return
        self.audio.play("kill", 0.45, 0.05)
        self.kills += 1
        self.combo += 1
        self.combo_t = 2.5
        self.combo_mult = 1.0 + min(self.combo, 100) / 40.0
        # FRENESÍ: a partir de x3.5 el combo enciende el modo de poder
        p.frenesy = self.combo_mult >= 3.5
        if self.combo_mult >= 3.0:
            self.app.unlock("combo3")
        self.score += int(e.sc * self.combo_mult)
        p.special = min(100.0, p.special + (8.0 if e.elite else 1.2))
        if p.vamp > 0 and rnd() < p.vamp:
            self.heal(3)
        if self.kills == 1:
            self.app.unlock("primera_sangre")
        if self.kills % 20 == 0:
            total = self.save["stats"]["kills"] + self.kills - self.c_kills
            if total >= 500:
                self.app.unlock("exterminador")
            if total >= 5000:
                self.app.unlock("plaga")
        self.maybe_drop(e)
        if e.kind == "bomber":
            self.bomb_blast(e)
        elif e.kind == "splitter":
            for i in range(3):
                self.spawn_enemy("swarm", e.x + uni(-24, 24), e.y + uni(-24, 24))

    def bomb_blast(self, e):
        p = self.p
        self.fx.spark(e.x, e.y, (255, 200, 60), 24, 340, 0.6, 3)
        self.fx.ring(e.x, e.y, 10, 90, 0.3, (255, 200, 60), 4)
        self.audio.play("boom", 0.35, 0.08)
        self.add_shake(3)
        if math.hypot(p.x - e.x, p.y - e.y) < 90 + p.r:
            self.hurt_player(20 * self.edmg, e)

    def kill_boss(self):
        b = self.boss
        if b is None or b.dead:
            return
        b.dead = True
        p = self.p
        self.bosses_killed += 1
        self.ebullets = []
        self.hazards = []
        self.wells = []
        fx = self.fx
        for i in range(5):
            fx.ring(b.x + uni(-b.r, b.r) * 0.5, b.y + uni(-b.r, b.r) * 0.5, 10, b.r * 2.5, 0.5 + 0.12 * i, b.col, 5)
        fx.spark(b.x, b.y, b.col, 140, 700, 1.2, 4)
        fx.spark(b.x, b.y, (255, 255, 255), 60, 500, 0.9, 3)
        self.add_shake(26)
        self.hitstop = 0.18
        self.slowmo_t = 1.8
        self.audio.play("boom", 1.0, 0.1)
        self.audio.set_music(None)
        for e in self.enemies:
            if not e.dead:
                self.kill_enemy(e, silent=True)
        self.drop_gems(b.x, b.y, 60 + 25 * self.si)
        for i in range(2):
            self.drop_item(b.x + uni(-50, 50), b.y + uni(-50, 50), "chest")
        self.drop_item(b.x, b.y + 40, "heart")
        for i in range(3 + self.si):
            self.drop_item(b.x + uni(-70, 70), b.y + uni(-70, 70), "frag")
        self.score += int(1000 * (1 + self.si) * self.combo_mult)
        for g in self.gems:
            g.pull = True
        self.banner("¡JEFE DERROTADO!", b.name, b.col, 3.0)
        idx = b.idx
        wall = getattr(b, "wall", False)
        if not self.endless and not wall:
            if idx == 0:
                self.app.unlock("jefe1")
            elif idx == 2:
                self.app.unlock("jefe3")
            elif idx == 4:
                self.app.unlock("jefe5")
            elif b.d.get("hook") == "omega":
                self.app.unlock("omega")
                self.frags_run += 300
                self.wflash = 1.0
        if not wall and not b.hurt_taken:
            self.app.unlock("intocable")
        if wall:
            # la muralla no cierra el sector: devuelve la musica de fondo
            self.audio.set_music(self.stage.get("music", "battle"))
            # el evento consume toda la presion: el director vuelve a cero
            self.threat = 0.0
            self.threat_kills = self.kills
            self.threat_dmg = 0.0
            self.alert_t = 0.0
        else:
            self.clear_t = 3.2

    # ------------------------------------------------------------------
    #  botin
    # ------------------------------------------------------------------
    def gain_xp(self, v):
        p = self.p
        p.xp += v * p.xp_mult
        while p.xp >= xp_needed(p.level):
            p.xp -= xp_needed(p.level)
            p.level += 1
            self.pending += 1
            self.fx.ring(p.x, p.y, 10, 90, 0.4, (120, 220, 255), 3)
            if p.level >= 15:
                self.app.unlock("nivel15")
            if p.level >= 30:
                self.app.unlock("nivel30")

    def drop_gems(self, x, y, xp):
        v = xp
        gems = self.gems
        while v >= 20:
            gems.append(Gem(x + uni(-10, 10), y + uni(-10, 10), 20, 2))
            v -= 20
        while v >= 5:
            gems.append(Gem(x + uni(-10, 10), y + uni(-10, 10), 5, 1))
            v -= 5
        if v > 0.01:
            gems.append(Gem(x + uni(-8, 8), y + uni(-8, 8), v, 0))
        while len(gems) > 450:
            self.gain_xp(gems.pop(0).v)

    def drop_item(self, x, y, kind):
        if len(self.drops) < 60:
            self.drops.append(Drop(clamp(x, 30, ARENA - 30), clamp(y, 30, ARENA - 30), kind))

    def maybe_drop(self, e):
        lk = 1.0 + self.p.luck
        if e.elite:
            self.drop_item(e.x, e.y, "chest")
            self.drop_item(e.x + 26, e.y, wchoice(POWERUPS))
            for i in range(2 + random.randint(0, 2)):
                self.drop_item(e.x + uni(-40, 40), e.y + uni(-40, 40), "frag")
            return
        r = rnd()
        if r < 0.008 * lk:
            self.drop_item(e.x, e.y, wchoice(POWERUPS))
        elif r < 0.008 * lk + 0.010 * lk:
            self.drop_item(e.x, e.y, "frag")

    def apply_drop(self, kind):
        p = self.p
        col = DROP_COL[kind]
        names = {"heart": "¡VIDA!", "magnet": "¡IMÁN!", "bomb": "¡BOMBA!", "shield": "¡ESCUDO!", "double": "¡DAÑO x2!",
                 "freeze": "¡TIEMPO CONGELADO!", "chest": "¡COFRE!", "frag": "+FRAGMENTO"}
        self.fx.text(p.x, p.y - 40, names[kind], col, 26)
        self.audio.play("pickup", 0.6, 0.05)
        if kind == "heart":
            self.heal(p.max_hp * 0.30)
        elif kind == "magnet":
            for g in self.gems:
                g.pull = True
        elif kind == "bomb":
            self.nova(p.x, p.y, 760, 160 * p.dmg_mult)
        elif kind == "shield":
            p.buffs["shield"] = 8.0
        elif kind == "double":
            p.buffs["double"] = 12.0
        elif kind == "freeze":
            self.slow_t = 4.5
            self.slow_f = 0.05
        elif kind == "chest":
            self.pending += 1
        elif kind == "frag":
            self.frags_run += int((1 + self.si // 2) * self.frag_bonus)

    # ------------------------------------------------------------------
    #  cartas de mejora
    # ------------------------------------------------------------------
    def roll_cards(self):
        p = self.p
        n = 3 + (1 if rnd() < p.luck * 0.5 else 0)
        mods_full = p.count_kind("m") >= 5
        pass_full = p.count_kind("pg") >= 10
        pool = []
        evos = []
        for iid, it in ITEMS.items():
            k = it["kind"]
            if k == "f":
                continue
            lv = p.L(iid)
            if k == "e":
                if lv > 0:
                    continue
                base, bl, pas, pl = it["req"]
                if p.L(base) >= bl and p.L(pas) >= pl:
                    evos.append(iid)
                continue
            if lv >= it["max"]:
                continue
            if lv == 0:
                if k == "m" and mods_full:
                    continue
                if k in ("p", "g") and pass_full:
                    continue
                w = 1.25 if k == "m" else 1.0
            else:
                w = 1.4
            pool.append((iid, w))
        chosen = []
        if evos:
            chosen.append(random.choice(evos))
        while pool and len(chosen) < n:
            iid = wchoice(pool)
            chosen.append(iid)
            pool = [(k, w) for k, w in pool if k != iid]
        for f in ("f_heal", "f_frag"):
            if len(chosen) < n:
                chosen.append(f)
        return chosen

    def open_cards(self):
        self.cards = self.roll_cards()
        self.card_sel = 0
        self.mode = "levelup"
        self.audio.play("level", 0.8, 0.1)
        n = len(self.cards)
        cw = 300 if n == 3 else 245
        gap = 28
        x0 = (W - (n * cw + (n - 1) * gap)) // 2
        self.card_rects = [pygame.Rect(x0 + i * (cw + gap), 158, cw, 390) for i in range(n)]
        self.reroll_rect = pygame.Rect(W // 2 - 110, 590, 220, 46)

    def pick_card(self, i):
        if not (0 <= i < len(self.cards)):
            return
        iid = self.cards[i]
        p = self.p
        if iid == "f_heal":
            self.heal(p.max_hp * 0.4)
        elif iid == "f_frag":
            self.frags_run += 30
        else:
            p.add_item(iid)
            if ITEMS[iid]["kind"] == "e":
                self.app.unlock("evolucion")
                self.banner("¡EVOLUCIÓN!", ITEMS[iid]["name"], ITEMS[iid]["col"], 2.5)
                self.add_shake(10)
                self.audio.play("win", 0.7, 0.1)
        self.audio.play("pickup", 0.7, 0.05)
        self.pending = max(0, self.pending - 1)
        self.mode = "play"
        p.inv = max(p.inv, 0.5)

    def reroll(self):
        if self.rerolls > 0:
            self.rerolls -= 1
            self.cards = self.roll_cards()
            self.card_sel = 0
            self.audio.play("select", 0.6)

    def cards_event(self, e):
        n = len(self.cards)
        if not n:
            return
        if e.type == pygame.KEYDOWN:
            k = e.key
            if k in (pygame.K_LEFT, pygame.K_a):
                self.card_sel = (self.card_sel - 1) % n
                self.audio.play("select", 0.4)
            elif k in (pygame.K_RIGHT, pygame.K_d):
                self.card_sel = (self.card_sel + 1) % n
                self.audio.play("select", 0.4)
            elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.pick_card(self.card_sel)
            elif pygame.K_1 <= k <= pygame.K_4:
                self.pick_card(k - pygame.K_1)
            elif k == pygame.K_r:
                self.reroll()
        elif e.type == pygame.MOUSEMOTION:
            for i, r in enumerate(self.card_rects):
                if r.collidepoint(e.pos):
                    self.card_sel = i
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i, r in enumerate(self.card_rects):
                if r.collidepoint(e.pos):
                    self.pick_card(i)
                    return
            if self.reroll_rect.collidepoint(e.pos):
                self.reroll()

    # ------------------------------------------------------------------
    #  flujo de sectores / fin de partida
    # ------------------------------------------------------------------
    def spawn_boss(self):
        p = self.p
        self.boss_spawned = True
        idx = self.stage.get("boss", self.si % len(BOSSES))
        a = rnd() * TAU
        x = clamp(p.x + math.cos(a) * 520, 140, ARENA - 140)
        y = clamp(p.y + math.sin(a) * 520, 140, ARENA - 140)
        hs = self.hpm * (1 + 0.45 * max(0, self.si - 5))
        b = Boss(self, idx, x, y, hs)
        b.bc = cmix(b.col, (255, 255, 255), 0.35)
        self.boss = b
        hk = PHASE_HOOKS.get(b.d.get("hook"))
        if hk:
            hk(self, b, 0)
        self.ebullets = []
        self.audio.set_music("omega" if b.d.get("hook") == "omega" else "boss")
        self.audio.play("warn", 0.8, 0.1)
        self.banner("¡ALERTA!", "%s - %s" % (b.name, b.sub), (255, 80, 80), 3.5)
        self.add_shake(10)
        if b.d.get("nodes"):
            self.spawn_nodes(b, 3)

    def spawn_nodes(self, b, n, hp_mul=1.0):
        for i in range(n):
            e = Enemy(self, "node", b.x, b.y, self.hp_scale() * hp_mul)
            e.parent = b
            e.orb_a = i * TAU / n
            e.orb_r = b.r + 85
            self.enemies.append(e)

    def boss_phase(self, b, ph):
        b.phase = ph
        b.script = None
        b.wait = 2.0
        b.mode = "hover"
        self.ebullets = []
        self.hazards = []
        self.banner("FASE %d" % (ph + 1), b.name, b.col, 2.2)
        self.add_shake(14)
        self.audio.play("boom", 0.8, 0.1)
        self.fx.ring(b.x, b.y, b.r, 520, 0.8, b.col, 6)
        self.fx.spark(b.x, b.y, b.col, 40, 420, 0.8, 3)
        if b.d.get("nodes"):
            self.spawn_nodes(b, 3 + ph)
        hk = PHASE_HOOKS.get(b.d.get("hook"))
        if hk:
            hk(self, b, ph)
        self.heal(self.p.max_hp * 0.08)

    def finish_stage(self):
        if not self.endless and self.si == CAMPAIGN - 1:
            self.win = True
            self.mode = "victory"
            self.finish(True)
            self.audio.play("win", 1.0, 0.1)
            self.audio.set_music("menu")
            self.btns = [Btn((W // 2 - 190, 560, 380, 54), "MODO INFINITO", self.go_endless, col=(255, 220, 90), size=28),
                         Btn((W // 2 - 190, 624, 380, 54), "VOLVER AL MENÚ", self.app.to_menu, col=(80, 205, 255), size=28)]
            self.sel = 0
        else:
            self.mode = "stageclear"
            self.audio.play("win", 0.8, 0.1)
            self.audio.set_music("menu")
            self.p.hp = min(self.p.max_hp, self.p.hp + self.p.max_hp * 0.5)
            self.btns = [Btn((W // 2 - 170, 600, 340, 56), "SIGUIENTE SECTOR", self.next_stage, col=self.stage["acc"], size=30)]
            self.sel = 0

    def next_stage(self):
        self.pending += 2
        self.start_stage(self.si + 1)
        self.mode = "play"

    def go_endless(self):
        self.endless = True
        self.next_stage()

    def enter_dead(self):
        self.mode = "dead"
        self.finish(False)
        cid = self.cid
        diff = self.diff
        self.btns = [Btn((W // 2 - 170, 540, 340, 54), "REINTENTAR", lambda: self.app.start_run(cid, diff), col=(255, 220, 90), size=30),
                     Btn((W // 2 - 170, 606, 340, 54), "VOLVER AL MENÚ", self.app.to_menu, col=(80, 205, 255), size=30)]
        self.sel = 0

    def total_frags(self):
        return int((self.kills * 0.10 + self.si * 30 + self.bosses_killed * 40 + (200 if self.win else 0)) * self.fragm * self.frag_bonus) + self.frags_run

    def finish(self, win=False):
        sv = self.save
        st = sv["stats"]
        if not self.counted_run:
            st["runs"] += 1
            self.counted_run = True
        st["kills"] += self.kills - self.c_kills
        self.c_kills = self.kills
        st["bosses"] += self.bosses_killed - self.c_bosses
        self.c_bosses = self.bosses_killed
        if win and not self.win_counted:
            st["wins"] += 1
            self.win_counted = True
            if self.diff == 2:
                self.app.unlock("pesadilla")
        total = self.total_frags()
        sv["frag"] += max(0, total - self.c_frag)
        self.earned = total
        self.c_frag = total
        b = sv["best"]
        b["time"] = max(b["time"], int(self.t))
        b["kills"] = max(b["kills"], self.kills)
        b["score"] = max(b["score"], self.score)
        b["stage"] = max(b["stage"], self.si + 1)
        self.app.save_now()

    def open_pause(self):
        self.mode = "pause"
        o = self.opts

        def vol(key):
            def f(d):
                o[key] = clamp(round(o[key] + 0.05 * d, 2), 0.0, 1.0)
                self.audio.volume_changed()
            return f
        self.btns = [Btn((W // 2 - 200, 300, 400, 54), "REANUDAR", lambda: setattr(self, "mode", "play"), size=30),
                     Btn((W // 2 - 200, 366, 400, 54), lambda: "MÚSICA  %d%%" % int(o["music"] * 100), adj=vol("music"), size=28),
                     Btn((W // 2 - 200, 432, 400, 54), lambda: "EFECTOS  %d%%" % int(o["sfx"] * 100), adj=vol("sfx"), size=28),
                     Btn((W // 2 - 200, 498, 400, 54), "ABANDONAR PARTIDA", self.abandon, col=(255, 90, 110), size=28)]
        self.sel = 0

    def abandon(self):
        self.finish(False)
        self.app.to_menu()

    # ------------------------------------------------------------------
    #  eventos de entrada
    # ------------------------------------------------------------------
    def handle_event(self, e):
        m = self.mode
        if m == "play":
            if e.type == pygame.KEYDOWN:
                k = e.key
                if k in (pygame.K_SPACE, pygame.K_LSHIFT, pygame.K_RSHIFT):
                    self.do_dash()
                elif k in (pygame.K_e, pygame.K_q):
                    self.do_special()
                elif k in (pygame.K_p, pygame.K_ESCAPE):
                    self.open_pause()
                elif k == pygame.K_f:
                    self.opts["autofire"] = not self.opts["autofire"]
                    self.fx.text(self.p.x, self.p.y - 40, "AUTOFUEGO " + ("ACTIVADO" if self.opts["autofire"] else "DESACTIVADO"), (255, 255, 255), 24)
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3:
                self.do_special()
        elif m == "levelup":
            self.cards_event(e)
        elif m == "pause":
            if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_p):
                self.mode = "play"
                return
            self.nav_event(e)
        elif m in ("stageclear", "dead", "victory"):
            self.nav_event(e)

    # ------------------------------------------------------------------
    #  actualizacion
    # ------------------------------------------------------------------
    def update(self, dt, inp):
        self.inp = inp
        self.ui_t += dt
        if self.mode in ("play", "dying"):
            self.update_play(dt, inp)

    def update_play(self, dt, inp):
        self.frame += 1
        if self.hitstop > 0:
            self.hitstop -= dt
            return
        ts = 1.0
        if self.mode == "dying":
            ts = 0.35
        elif self.slowmo_t > 0:
            self.slowmo_t -= dt
            ts = 0.3
        dtp = dt * ts
        sf = 1.0
        if self.slow_t > 0:
            self.slow_t -= dtp
            sf = self.slow_f
        dtw = dtp * sf
        p = self.p
        self.t += dtp
        self.enemies = [e for e in self.enemies if not e.dead]
        self.build_grid()
        if self.mode == "play":
            self.update_player(dtp, inp)
        if not self.boss_spawned:
            self.stage_t += dtp
            # no pisar un jefe de La Muralla que siga vivo
            if self.stage_t >= self.boss_t and (self.boss is None or self.boss.dead):
                self.spawn_boss()
        self.director(dtw)
        self.update_enemies(dtw)
        self.update_boss(dtw)
        self.update_bullets(dtp)
        self.update_ebullets(dtw)
        if self.mode == "play":
            self.update_modules(dtp)
        self.update_misc(dtp, dtw)
        if self.mode == "play":
            self.update_pickups(dtp)
        self.fx.update(dtp)
        self.combo_t -= dtp
        if self.combo_t <= 0:
            self.combo = 0
            self.combo_mult = 1.0
            self.p.frenesy = False
        for b in self.banners:
            b[3] += dt
        self.banners = [b for b in self.banners if b[3] < b[4]]
        self.shake *= max(0.0, 1.0 - 6.0 * dt)
        if self.flash_t > 0:
            self.flash_t -= dt
        if self.wflash > 0:
            self.wflash -= dt
        tx = p.x - W / 2.0 + (inp.sx - W / 2.0) * 0.18
        ty = p.y - H / 2.0 + (inp.sy - H / 2.0) * 0.18
        k = min(1.0, 7.0 * dt)
        self.camx += (tx - self.camx) * k
        self.camy += (ty - self.camy) * k
        self.camx = clamp(self.camx, -60, ARENA - W + 60)
        self.camy = clamp(self.camy, -60, ARENA - H + 60)
        if self.pending > 0 and self.mode == "play":
            self.open_cards()
        if self.clear_t > 0 and self.mode == "play":
            self.clear_t -= dt
            if self.clear_t <= 0:
                self.finish_stage()
        if self.mode == "dying":
            self.dead_t -= dt
            if self.dead_t <= 0:
                self.enter_dead()

    # ------------------------------------------------------------------
    def update_player(self, dt, inp):
        p = self.p
        self.update_threat(dt)
        p.inv = max(0.0, p.inv - dt)
        p.dash_cd = max(0.0, p.dash_cd - dt)
        for k in p.buffs:
            if p.buffs[k] > 0:
                p.buffs[k] -= dt
        if p.regen > 0 and p.hp < p.max_hp:
            p.hp = min(p.max_hp, p.hp + p.regen * dt)
        p.special = min(100.0, p.special + 0.6 * dt)
        if self.anomaly_t > 0:
            self.anomaly_t = max(0.0, self.anomaly_t - dt)
        mx, my = inp.mx, inp.my
        n = math.hypot(mx, my)
        if n > 1.0:
            mx /= n
            my /= n
        self.last_move = (mx, my)
        if p.dash_t > 0:
            p.dash_t -= dt
            p.vx = p.dash_dx * 1150.0
            p.vy = p.dash_dy * 1150.0
            p.trail.append([p.x, p.y, 0.25])
            if p.dash_t <= 0:
                p.inv = max(p.inv, 0.12)
        else:
            a = min(1.0, 16.0 * dt)
            # FRENESÍ: +15% de velocidad de movimiento
            spd = p.speed * (1.15 if p.frenesy else 1.0)
            ovx = p.vx
            ovy = p.vy
            p.vx += (mx * spd - p.vx) * a
            p.vy += (my * spd - p.vy) * a
            if self.anomaly_t > 0:
                # ANOMALÍA: invierte parte del impulso y frena la inercia
                p.vx -= (p.vx - ovx) * 0.45
                p.vy -= (p.vy - ovy) * 0.45
                p.vx -= p.vx * 0.55 * dt
                p.vy -= p.vy * 0.55 * dt
        p.x = clamp(p.x + p.vx * dt, p.r, ARENA - p.r)
        p.y = clamp(p.y + p.vy * dt, p.r, ARENA - p.r)
        p.thrust = min(1.0, math.hypot(p.vx, p.vy) / max(1.0, p.speed))
        self.mouse_w = (inp.sx + self.camx, inp.sy + self.camy)
        p.ang = math.atan2(self.mouse_w[1] - p.y, self.mouse_w[0] - p.x)
        p.fire_t -= dt
        firing = inp.fire or self.opts["autofire"]
        if firing and p.fire_t <= 0:
            self.shoot()
            # FRENESÍ: -20% de espera entre disparos
            p.fire_t += p.g_rate * (0.8 if p.frenesy else 1.0)
            if p.fire_t < -p.g_rate:
                p.fire_t = 0.0
        elif p.fire_t < 0 and not firing:
            p.fire_t = 0.0
        if p.trail:
            for t in p.trail:
                t[2] -= dt
            p.trail = [t for t in p.trail if t[2] > 0]

    def shoot(self):
        p = self.p
        if len(self.bullets) > 700:
            return
        n = p.g_count
        step = p.g_spread
        base = p.ang
        dirs = [base + (i - (n - 1) / 2.0) * step for i in range(n)]
        if n == 1:
            dirs[0] += uni(-1, 1) * step * 0.25
        if p.g_side >= 1:
            dirs.append(base + math.pi)
        if p.g_side >= 2:
            dirs += [base + math.pi / 2, base - math.pi / 2]
        if p.g_side >= 3:
            dirs += [base + math.pi / 4, base - math.pi / 4, base + 3 * math.pi / 4, base - 3 * math.pi / 4]
        cos = math.cos
        sin = math.sin
        # CERO ABSOLUTO: balas base cian que congelan
        evo_ice = p.L("evo_hielo")
        ice_col = (140, 245, 255) if evo_ice else p.g_col
        bkind = "ice" if evo_ice else "n"
        for a in dirs:
            crit = rnd() < p.crit
            dmg = p.g_dmg * p.dmg_mult * (p.crit_mul if crit else 1.0)
            self.bullets.append(Bullet(p.x + cos(a) * 16, p.y + sin(a) * 16, a, p.g_speed, dmg, p.g_size, p.g_life,
                                       p.g_pierce, (255, 240, 150) if crit else ice_col, crit, p.g_bounce,
                                       p.g_homing, p.g_explode, bkind))
        self.audio.play(p.c["gun"]["snd"], 0.45, 0.05)
        self.fx.cone(p.x + cos(base) * 18, p.y + sin(base) * 18, base, 0.35, p.g_col, 3, 260, 0.18, 2)

    # ------------------------------------------------------------------
    #  director de oleadas
    # ------------------------------------------------------------------
    def run_event(self, ev):
        p = self.p
        st = self.stage
        if ev == "ring":
            self.banner("¡OLEADA!", "Te rodean", (255, 120, 80), 2.0)
            self.audio.play("warn", 0.6, 0.2)
            n = 22 + 3 * self.si
            for i in range(n):
                a = i * TAU / n
                self.spawn_enemy("swarm", p.x + math.cos(a) * 640, p.y + math.sin(a) * 640)
        elif ev == "elite":
            pool = [k for (k, mt, w) in st["pool"] if self.stage_t >= mt and k not in ("swarm", "hunter")]
            if pool:
                k = random.choice(pool)
                self.spawn_enemy(k, elite=True)
                self.banner("¡ÉLITE!", EDEF[k]["name"], (255, 215, 80), 1.8)
                self.audio.play("warn", 0.5, 0.2)
        elif ev == "wave":
            self.banner("¡REFUERZOS!", "", (255, 150, 90), 1.8)
            pool = [(k, w) for (k, mt, w) in st["pool"] if self.stage_t >= mt and k not in ("turret", "brute")]
            for i in range(8 + 2 * self.si):
                self.spawn_enemy(wchoice(pool))

    def director(self, dt):
        if self.boss_spawned or self.stage.get("calm"):
            return
        st = self.stage
        t = self.stage_t
        while self.events and t >= self.events[0][0]:
            self.run_event(self.events.pop(0)[1])
        rate = (4.0 + 0.10 * t + 2.4 * min(self.si, 6)) * (1.0 + 0.15 * self.diff) * st.get("rate", 1.0)
        self.budget += rate * dt
        cap = int(min(170 + 30 * self.si, 320) * self.app.capk)
        pool = [(k, w) for (k, mt, w) in st["pool"] if t >= mt]
        guard = 0
        while self.budget > 0 and len(self.enemies) < cap and guard < 12:
            guard += 1
            k = wchoice(pool)
            if k == "turret" and sum(1 for e in self.enemies if e.kind == "turret") >= 5:
                self.budget -= 2.0
                continue
            if k == "swarm":
                n = random.randint(5, 8)
                self.budget -= EDEF[k]["cost"] * n
                bx, by = self.spawn_pos()
                for i in range(n):
                    self.spawn_enemy("swarm", bx + uni(-50, 50), by + uni(-50, 50))
            else:
                self.budget -= EDEF[k]["cost"]
                self.spawn_enemy(k)

    # ------------------------------------------------------------------
    #  Director IA: Nivel de Amenaza / La Muralla
    # ------------------------------------------------------------------
    def read_difficulty(self):
        """Lee self.opts['dificultad'] y lo normaliza a NORMAL/DIFICIL/PESADILLA."""
        raw = self.opts.get("dificultad")
        name = None
        if isinstance(raw, str):
            name = raw
        elif isinstance(raw, int):
            name = DIFFS[raw % len(DIFFS)][0]
        if not name:
            name = DIFFS[self.diff % len(DIFFS)][0]
        n = name.strip().upper()
        for a, b in (("Í", "I"), ("Á", "A"), ("É", "E"), ("Ó", "O"), ("Ú", "U")):
            n = n.replace(a, b)
        if n.startswith("PES"):
            return "PESADILLA"
        if n.startswith("DIF"):
            return "DIFICIL"
        return "NORMAL"

    def update_threat(self, dt):
        if self.alert_t > 0:
            # cuenta atras del aviso: al llegar a cero aparece La Muralla
            if self.mode != "play":
                return
            self.alert_t -= dt
            if self.alert_t <= 0:
                self.alert_t = 0.0
                if not self.spawn_wall():
                    self.wall_cd = 12.0
            return
        # temporizador O(1): el coste solo existe una vez cada THREAT_PERIOD
        if self.wall_cd > 0:
            self.wall_cd = max(0.0, self.wall_cd - dt)
        self.threat_t += dt
        if self.threat_t < THREAT_PERIOD:
            return
        self.threat_t -= THREAT_PERIOD
        self.evaluate_threat()
        if self.threat >= THREAT_CRIT and self.can_wall():
            self.start_alert()

    def can_wall(self):
        """La Muralla solo se permite desde el Sector 3 y sin otro jefe en pantalla."""
        return (self.si >= THREAT_MIN_SECTOR and self.wall_cd <= 0
                and self.mode == "play" and not self.stage.get("calm")
                and not self.boss_spawned and (self.boss is None or self.boss.dead))

    def start_alert(self):
        """Marca el aviso previo; el spawn real ocurre WARN_TIME segundos despues."""
        self.alert_t = WARN_TIME
        self.banner("ALERTA DE CERCO", "La Muralla se aproxima", (255, 190, 70), WARN_TIME)
        self.audio.play("warn", 0.9, 0.2)

    def evaluate_threat(self):
        """Sube si el jugador mata mucho sin recibir dano; baja si sufre."""
        k = max(0, self.kills - self.threat_kills)
        self.threat_kills = self.kills
        dmg = self.threat_dmg
        self.threat_dmg = 0.0
        if k <= 0 and dmg <= 0.1:
            self.threat = max(0.0, self.threat - 1.5)
            return
        # potencia ofensiva: bajas frente a la presion realmente recibida
        perf = k / (1.0 + dmg * 0.12)
        target = clamp(perf / 22.0, 0.0, 1.0)
        before = self.threat
        # subida suave: el avance se frena conforme la amenaza se acerca al maximo
        delta = (target - 0.45) * 24.0
        if delta > 0.0:
            delta *= 1.0 - 0.45 * (self.threat / 100.0)
        self.threat = clamp(self.threat + delta, 0.0, 100.0)
        if self.si < THREAT_MIN_SECTOR:
            # sectores 1 y 2: la amenaza se calcula, pero no alcanza el umbral
            self.threat = min(self.threat, THREAT_CRIT - 5.0)
        if before < THREAT_CRIT <= self.threat:
            self.banner("AMENAZA CRÍTICA", "El Abismo te ha detectado", (255, 90, 80), 2.0)
            self.audio.play("warn", 0.7, 0.15)

    def wall_config(self):
        """Densidad y tipos de La Muralla segun la dificultad de la partida."""
        d = self.diff_tag
        if d == "PESADILLA":
            # impenetrable: tanques y elite, dos filas por lado
            return 13, 2, [("heavy", 4), ("brute", 3), ("hunter", 1)], 2
        if d == "DIFICIL":
            pool = [k for (k, mt, w) in self.stage["pool"]
                    if k in ("drone", "swarm", "shooter", "charger", "bomber", "splitter",
                             "wraith", "sniper", "weaver", "stalker", "heavy", "brute")]
            if not pool:
                pool = ["drone", "shooter", "charger", "brute"]
            return 10, 1, [(k, 1.0) for k in pool], 0
        # NORMAL: solo una advertencia
        return 5, 1, [("swarm", 3), ("drone", 2)], 0

    def spawn_wall(self):
        """Dos lineas verticales que avanzan al centro, con un jefe en medio."""
        if self.si < THREAT_MIN_SECTOR:
            return False   # bloqueo por sector: la muralla nace desde el Sector 3
        if self.boss_spawned or self.stage.get("calm"):
            return False
        b0 = self.boss
        if b0 is not None and not b0.dead:
            return False
        p = self.p
        d = self.diff_tag
        rows, per_side, kinds, elite_every = self.wall_config()
        danger = clamp(self.threat / 100.0, 0.0, 1.0)
        if d == "NORMAL":
            hp_mul = 0.35
        elif d == "DIFICIL":
            hp_mul = 1.0
        else:
            hp_mul = 1.0 + 3.0 * danger
        cap = int(min(170 + 30 * self.si, 320) * self.app.capk)
        cx = p.x
        cy = p.y
        # limites absolutos del mapa: las columnas nacen en los extremos del area
        xl = 40.0
        xr = ARENA - 40.0
        step = (H * 0.84) / max(1.0, rows - 1)
        for i in range(rows):
            y = clamp(cy - H * 0.42 + step * i, 50, ARENA - 50)
            for side, sx in ((0, xl), (1, xr)):
                for j in range(per_side):
                    if len(self.enemies) >= cap:
                        break
                    k = wchoice(kinds)
                    elite = bool(elite_every and i % elite_every == 0)
                    ox = uni(-20, 20) + (j * 38 if side == 0 else -j * 38)
                    e = self.spawn_enemy(k, sx + ox, y + uni(-14, 14), elite=elite, hp_mul=hp_mul)
                    e.march = True      # avanza hacia el jugador desde el borde del mapa
        # jefe aleatorio de un sector ya superado, entre las dos columnas
        upto = min(self.si, len(BOSSES) - 1)
        cands = [i for i in range(upto) if BOSSES[i].get("hook") != "omega"] or [0]
        idx = random.choice(cands)
        if d == "NORMAL":
            hs = self.hpm                      # sin bonificadores
        elif d == "DIFICIL":
            hs = self.hpm * (1.0 + 0.45 * danger)
        else:
            hs = self.hpm * (1.0 + 4.0 * danger)
        bx = clamp(cx, 160, ARENA - 160)
        by = clamp(cy - 210, 160, ARENA - 160)
        b = Boss(self, idx, bx, by, hs)
        b.wall = True
        if d == "PESADILLA":
            b.elite = True
            b.maxhp *= 1.35
            b.hp = b.maxhp
            b.dmg *= 1.25
            b.spd *= 1.08
            b.r *= 1.08
            b.name = b.name + " ÉLITE"
        b.bc = cmix(b.col, (255, 255, 255), 0.35)
        self.boss = b
        if b.d.get("nodes"):
            self.spawn_nodes(b, 3, hp_mul)
        subs = {"NORMAL": "Advertencia del Abismo", "DIFICIL": "El cerco se cierra",
                "PESADILLA": "No hay salida"}
        self.banner("LA MURALLA", subs[d], (255, 80, 80), 3.2)
        self.audio.set_music("boss")
        self.audio.play("warn", 1.0, 0.1)
        self.add_shake(14)
        self.fx.ring(xl, cy, 24, 520, 0.9, (255, 90, 90), 3)
        self.fx.ring(xr, cy, 24, 520, 0.9, (255, 90, 90), 4)
        self.wall_cd = WALL_CD
        return True

    # ------------------------------------------------------------------
    #  IA de enemigos
    # ------------------------------------------------------------------
    def update_enemies(self, dt):
        p = self.p
        px = p.x
        py = p.y
        edmg = self.edmg
        hyp = math.hypot
        sin = math.sin
        cos = math.cos
        atan2 = math.atan2
        for e in self.enemies:
            if e.dead:
                continue
            e.t += dt
            e.rot += dt * 0.9
            if e.flash > 0:
                e.flash -= dt
            if e.ocd > 0:
                e.ocd -= dt
            if e.bcd > 0:
                e.bcd -= dt
            # --- estados: quemadura y congelacion
            if e.burn_t > 0.0:
                e.burn_t -= dt
                e.hp -= e.burn_dps * dt
                if ((e.id + self.frame) % 9) == 0:
                    self.fx.spark(e.x, e.y - e.r * 0.4, (255, 140, 50), 1, 70, 0.35, 2)
                if e.hp <= 0:
                    self.kill_enemy(e)
                    continue
            if e.freeze_t > 0.0:
                e.freeze_t -= dt
            dx = px - e.x
            dy = py - e.y
            d = hyp(dx, dy)
            if d < 0.001:
                d = 0.001
            ux = dx / d
            uy = dy / d
            spd = e.spd
            if e.slowt > 0:
                e.slowt -= dt
                spd *= (1.0 - e.slowf)
                if e.slowt <= 0:
                    e.slowf = 0.0
            if e.freeze_t > 0.0:
                spd *= 0.5          # congelado: mitad de velocidad
            k = e.kind
            vx = vy = 0.0
            sg = 1.0 if e.id % 2 else -1.0
            if e.march and d < 700.0:
                e.march = False      # ya cerca: recupera su comportamiento normal
            if e.march:
                # asedio de La Muralla: cruza el mapa en linea recta hacia el jugador
                e.ang = atan2(dy, dx)
                vx = ux * spd * 1.35
                vy = uy * spd * 1.35
            elif k == "drone" or k == "swarm":
                w = sin(e.t * 3 + e.id) * 0.35
                vx = (ux - uy * w) * spd
                vy = (uy + ux * w) * spd
            elif k == "shooter":
                e.ang = atan2(dy, dx)
                m = 1.0 if d > 380 else (-0.7 if d < 240 else 0.0)
                vx = ux * spd * m - uy * spd * 0.45 * sg
                vy = uy * spd * m + ux * spd * 0.45 * sg
                e.tt -= dt
                if e.tt <= 0:
                    e.tt = 2.2 + rnd() * 0.8
                    self.ebullet(e.x, e.y, e.ang, 280, 7, 5, e.col)
            elif k == "brute":
                vx = ux * spd
                vy = uy * spd
                e.tt -= dt
                if e.tt <= 0:
                    e.tt = 5.0 + rnd() * 2.0
                    self.ring(e.x, e.y, 10, 170, rnd() * TAU, 7, 5, e.col)
            elif k == "charger":
                e.tt -= dt
                if e.st == 0:
                    vx = ux * spd
                    vy = uy * spd
                    if d < 360 and e.tt <= 0:
                        e.st = 1
                        e.tt = 0.75
                        e.dx = ux
                        e.dy = uy
                elif e.st == 1:
                    if e.tt > 0.3:
                        e.dx = ux
                        e.dy = uy
                    if e.tt <= 0:
                        e.st = 2
                        e.tt = 0.55
                elif e.st == 2:
                    vx = e.dx * 620
                    vy = e.dy * 620
                    if e.tt <= 0:
                        e.st = 3
                        e.tt = 0.9
                else:
                    if e.tt <= 0:
                        e.st = 0
                        e.tt = 1.5 + rnd()
            elif k == "bomber":
                vx = ux * spd
                vy = uy * spd
                if e.armed > 0:
                    e.armed -= dt
                    vx *= 0.2
                    vy *= 0.2
                    if e.armed <= 0:
                        e.dead = True
                        self.bomb_blast(e)
                        continue
                elif d < 85:
                    e.armed = 0.45
            elif k == "splitter":
                vx = ux * spd
                vy = uy * spd
            elif k == "sniper":
                e.tt -= dt
                if e.st == 0:
                    m = 1.0 if d > 560 else (-1.0 if d < 420 else 0.0)
                    vx = ux * spd * m
                    vy = uy * spd * m
                    if e.tt <= 0 and d < 820:
                        e.st = 1
                        e.tt = 1.3
                        e.ang = atan2(dy, dx)
                else:
                    if e.tt > 0.35:
                        e.ang = atan2(dy, dx)
                    if e.tt <= 0:
                        self.ebullet(e.x, e.y, e.ang, 820, 15, 5, (150, 220, 255), kind=3, life=2.5)
                        self.audio.play("laser", 0.3, 0.1)
                        e.st = 0
                        e.tt = 3.0 + rnd()
            elif k == "healer":
                m = 1.0 if d > 420 else (-1.0 if d < 280 else 0.0)
                vx = ux * spd * m - uy * spd * 0.4 * sg
                vy = uy * spd * m + ux * spd * 0.4 * sg
                e.tt -= dt
                if e.tt <= 0:
                    e.tt = 3.0
                    self.fx.ring(e.x, e.y, 10, 200, 0.5, e.col, 2)
                    for o in self.near(e.x, e.y, 260):
                        if o is not e and not o.dead and hyp(o.x - e.x, o.y - e.y) < 220:
                            o.hp = min(o.maxhp, o.hp + o.maxhp * 0.18)
                            self.fx.spark(o.x, o.y, e.col, 3, 80, 0.4, 2)
            elif k == "summoner":
                m = 1.0 if d > 480 else (-1.0 if d < 330 else 0.0)
                vx = ux * spd * m - uy * spd * 0.3 * sg
                vy = uy * spd * m + ux * spd * 0.3 * sg
                e.tt -= dt
                if e.tt <= 0 and len(self.enemies) < 230:
                    e.tt = 5.5
                    self.fx.ring(e.x, e.y, 10, 120, 0.4, e.col, 3)
                    for i in range(3):
                        self.spawn_enemy("swarm", e.x + uni(-40, 40), e.y + uni(-40, 40))
            elif k == "turret":
                e.ang += dt * 0.7
                e.tt -= dt
                if e.tt <= 0 and d < 900:
                    e.tt = 3.2
                    self.ring(e.x, e.y, 8, 210, e.ang, 7, 5, e.col)
            elif k == "weaver":
                # control de area: orbita al jugador sin perseguirlo y siembra trampas
                e.orbit_a += dt * 0.55 * sg
                rad = 300.0 + 40.0 * sin(e.t * 0.5)
                ax = px + cos(e.orbit_a) * rad - e.x
                ay = py + sin(e.orbit_a) * rad - e.y
                dd = hyp(ax, ay)
                if dd > 1.0:
                    vx = ax / dd * spd
                    vy = ay / dd * spd
                e.tt -= dt
                if e.tt <= 0:
                    e.tt = 2.0
                    if len(self.hazards) < 90:
                        self.hazards.append(Hazard("zone", e.x, e.y, 0.55, 4.0, 9 * self.edmg, r=64,
                                                   col=(150, 255, 90)))
            elif k == "hunter":
                # flanqueo: rodea al jugador en vez de embestir y mantiene distancia de acecho
                want = 250.0 + 30.0 * sin(e.t * 0.7 + e.id)
                m = 1.0 if d > want + 45 else (-1.0 if d < want - 45 else 0.0)
                tang = 1.15 + 0.35 * sin(e.t * 1.9 + e.id)
                vx = (ux * m - uy * sg * tang) * spd
                vy = (uy * m + ux * sg * tang) * spd
                e.tt -= dt
                if e.tt <= 0:
                    # una mina cada 3 segundos en su posicion
                    e.tt = 3.0
                    if len(self.mines) < 120:
                        self.mines.append([e.x, e.y, 0.0, True])
                        self.fx.ring(e.x, e.y, 5, 44, 0.28, e.col, 2)
                        self.audio.play("warn", 0.22, 0.25)
            elif k == "wraith":
                e.tt -= dt
                if e.st == 0:
                    vx = ux * spd
                    vy = uy * spd
                    if e.tt <= 0:
                        e.st = 1
                        e.tt = 1.3
                        e.ghost = True
                else:
                    vx = ux * spd * 1.5
                    vy = uy * spd * 1.5
                    if e.tt <= 0:
                        e.st = 0
                        e.tt = 3.0 + rnd() * 1.5
                        e.ghost = False
            elif k == "stalker":
                # Merodeador: acecha, se desvanece y reaparece embistiendo por sorpresa
                e.tt -= dt
                if e.st == 0:
                    w = sin(e.t * 4.5 + e.id) * 0.5
                    vx = (ux - uy * w) * spd
                    vy = (uy + ux * w) * spd
                    if e.tt <= 0:
                        e.st = 1
                        e.tt = 0.9
                        e.ghost = True
                        self.fx.ring(e.x, e.y, 6, 42, 0.25, e.col, 2)
                elif e.st == 1:
                    vx = ux * spd * 1.3
                    vy = uy * spd * 1.3
                    if e.tt <= 0:
                        e.st = 2
                        e.tt = 0.55
                        e.ghost = False
                        e.dx = ux
                        e.dy = uy
                        self.fx.spark(e.x, e.y, e.col, 10, 220, 0.4, 2)
                else:
                    vx = e.dx * 720
                    vy = e.dy * 720
                    if e.tt <= 0:
                        e.st = 0
                        e.tt = 2.2 + rnd() * 1.4
            elif k == "heavy":
                # Artillero Pesado: torreta movil que dispara rafagas de 3 en abanico
                e.tt -= dt
                if e.st == 0:
                    m = 1.0 if d > 540 else (-0.6 if d < 380 else 0.0)
                    vx = ux * spd * m - uy * spd * 0.3 * sg
                    vy = uy * spd * m + ux * spd * 0.3 * sg
                    e.ang = atan2(dy, dx)
                    if e.tt <= 0 and d < 1000:
                        e.st = 1
                        e.tt = 0.55
                        e.burst = 0
                else:
                    vx = ux * spd * 0.12
                    vy = uy * spd * 0.12
                    e.ang = atan2(dy, dx)
                    if e.tt <= 0:
                        for j in (-1, 0, 1):
                            self.ebullet(e.x, e.y, e.ang + j * 0.19, 330, 9, 6, e.col)
                        self.audio.play("eshoot", 0.45, 0.08)
                        e.burst += 1
                        e.tt = 0.20
                        if e.burst >= 3:
                            e.st = 0
                            e.tt = 2.4 + rnd() * 1.2
            elif k == "node":
                par = e.parent
                if par is None or par.dead:
                    e.dead = True
                    continue
                e.orb_a += dt * 0.9 * par.dir
                e.x = par.x + cos(e.orb_a) * e.orb_r
                e.y = par.y + sin(e.orb_a) * e.orb_r
                e.tt -= dt
                if e.tt <= 0 and par.t > 2.0:
                    e.tt = 2.4
                    a = atan2(py - e.y, px - e.x)
                    for j in (-1, 0, 1):
                        self.ebullet(e.x, e.y, a + j * 0.18, 300, 8, 5, e.col)
                if d < e.r + p.r + 2 and e.dmg > 0:
                    self.hurt_player(e.dmg * edmg, e)
                continue
            # separacion entre enemigos (cada 4 fotogramas)
            if k != "turret" and ((e.id + self.frame) & 3) == 0:
                sx_ = sy_ = 0.0
                cnt = 0
                for o in self.near(e.x, e.y, e.r * 2.0 + 14):
                    if o is e or o.dead or o.kind == "node":
                        continue
                    ox = e.x - o.x
                    oy = e.y - o.y
                    dd = ox * ox + oy * oy
                    mn = (e.r + o.r) * 0.95
                    if 0.01 < dd < mn * mn:
                        dd = math.sqrt(dd)
                        f = (mn - dd) / mn
                        sx_ += ox / dd * f
                        sy_ += oy / dd * f
                        cnt += 1
                        if cnt > 5:
                            break
                e.sx = sx_ * 120.0
                e.sy = sy_ * 120.0
            e.x += (vx + e.kx + e.sx) * dt
            e.y += (vy + e.ky + e.sy) * dt
            kd = max(0.0, 1.0 - 7.0 * dt)
            e.kx *= kd
            e.ky *= kd
            e.x = clamp(e.x, 8, ARENA - 8)
            e.y = clamp(e.y, 8, ARENA - 8)
            if d > 1700 and k != "turret":
                e.x, e.y = self.spawn_pos()
                continue
            if e.dmg > 0 and k != "bomber" and not e.ghost and d < e.r + p.r + 2:
                if self.hurt_player(e.dmg * edmg, e):
                    e.kx = -ux * 320
                    e.ky = -uy * 320

    # ------------------------------------------------------------------
    #  jefe
    # ------------------------------------------------------------------
    def update_boss(self, dt):
        b = self.boss
        if b is None or b.dead:
            return
        p = self.p
        b.t += dt
        b.rot += dt * 0.5
        if b.flash > 0:
            b.flash -= dt
        if b.ocd > 0:
            b.ocd -= dt
        if b.bcd > 0:
            b.bcd -= dt
        dx = p.x - b.x
        dy = p.y - b.y
        d = math.hypot(dx, dy) or 1.0
        b.aim = math.atan2(dy, dx)
        if b.d.get("nodes"):
            b.shielded = any(e.kind == "node" and not e.dead for e in self.enemies)
        if b.t < 2.0:
            return
        frac = b.hp / b.maxhp
        ph = min(b.nphases - 1, int((1.0 - frac) * b.nphases))
        if ph > b.phase:
            self.boss_phase(b, ph)
        spd = b.spd * (1.0 + 0.15 * b.phase)
        if b.mode == "hover":
            D = b.dist
            m = 1.0 if d > D + 50 else (-0.8 if d < D - 70 else 0.0)
            tx = -dy / d * b.dir
            ty = dx / d * b.dir
            vx = (dx / d * m + tx * 0.55) * spd
            vy = (dy / d * m + ty * 0.55) * spd
            a = min(1.0, 3.0 * dt)
            b.vx += (vx - b.vx) * a
            b.vy += (vy - b.vy) * a
            if rnd() < dt * 0.15:
                b.dir = -b.dir
        elif b.mode == "still":
            kd = max(0.0, 1.0 - 6.0 * dt)
            b.vx *= kd
            b.vy *= kd
        b.x = clamp(b.x + b.vx * dt, b.r, ARENA - b.r)
        b.y = clamp(b.y + b.vy * dt, b.r, ARENA - b.r)
        b.wait -= dt
        if b.script is None:
            if b.wait <= 0:
                opts = [(n, w) for (mp, n, w) in b.d["atk"] if mp <= b.phase and n != b.last]
                name = wchoice(opts)
                b.last = name
                b.script = ATTACKS[name](self, b)
                b.wait = 0.0
        elif b.wait <= 0:
            try:
                b.wait = next(b.script)
            except StopIteration:
                b.script = None
                b.wait = max(0.5, 1.4 - 0.25 * b.phase)
                b.mode = "hover"
        if b.amb:
            for am in b.amb:
                am[1] -= dt
                if am[1] <= 0:
                    try:
                        am[1] = next(am[0])
                    except StopIteration:
                        am[1] = 1e9
        if b.inv_t > 0:
            b.inv_t -= dt
        if d < b.r + p.r:
            self.hurt_player(b.dmg * self.edmg, b)

    # ------------------------------------------------------------------
    #  proyectiles
    # ------------------------------------------------------------------
    def update_bullets(self, dt):
        nb = []
        boss = self.boss
        hyp = math.hypot
        lo = -150
        hi = ARENA + 150
        for b in self.bullets:
            b.life -= dt
            if b.life <= 0:
                if b.explode:
                    self.explode_bullet(b)
                continue
            if b.homing > 0.0:
                b.tt -= dt
                t = b.tgt
                if b.tt <= 0 or t is None or t.dead:
                    b.tt = 0.15
                    b.tgt = t = self.nearest(b.x, b.y, 480)
                if t is not None:
                    want = math.atan2(t.y - b.y, t.x - b.x)
                    cur = math.atan2(b.vy, b.vx)
                    lim = b.homing * dt
                    cur += clamp(ang_diff(cur, want), -lim, lim)
                    sp = hyp(b.vx, b.vy)
                    b.vx = math.cos(cur) * sp
                    b.vy = math.sin(cur) * sp
            b.ox = b.x
            b.oy = b.y
            b.x += b.vx * dt
            b.y += b.vy * dt
            if b.x < lo or b.x > hi or b.y < lo or b.y > hi:
                continue
            alive = True
            rad = hyp(b.vx, b.vy) * dt * 0.5 + b.r + 40
            for e in self.near((b.x + b.ox) * 0.5, (b.y + b.oy) * 0.5, rad):
                if e.dead or e.ghost or e.id in b.hit:
                    continue
                if seg_dist(e.x, e.y, b.ox, b.oy, b.x, b.y) < e.r + b.r:
                    self.damage_enemy(e, b.dmg, b.crit, b.vx * 0.5, b.vy * 0.5)
                    if not e.dead:
                        # hielo (CERO ABSOLUTO) y fuego (balas explosivas)
                        if b.kind == "ice":
                            e.freeze_t = 3.0
                        if b.explode > 0:
                            e.burn_t = max(e.burn_t, 2.5)
                            e.burn_dps = max(e.burn_dps, b.dmg * 0.22)
                    b.hit.append(e.id)
                    if b.bounce > 0:
                        nt = self.nearest(e.x, e.y, 420, exclude=b.hit)
                        if nt is not None:
                            b.bounce -= 1
                            a = math.atan2(nt.y - b.y, nt.x - b.x)
                            sp = hyp(b.vx, b.vy)
                            b.vx = math.cos(a) * sp
                            b.vy = math.sin(a) * sp
                            break
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        if b.explode:
                            self.explode_bullet(b)
                        alive = False
                        break
            if alive and boss is not None and not boss.dead and -1 not in b.hit:
                if seg_dist(boss.x, boss.y, b.ox, b.oy, b.x, b.y) < boss.r + b.r:
                    self.damage_boss(b.dmg, b.crit)
                    b.hit.append(-1)
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        if b.explode:
                            self.explode_bullet(b)
                        alive = False
            if alive:
                nb.append(b)
        self.bullets = nb

    def update_ebullets(self, dt):
        p = self.p
        nb = []
        px = p.x
        py = p.y
        pr = p.r
        for b in self.ebullets:
            b.life -= dt
            if b.life <= 0:
                continue
            b.t += dt
            if b.kind == 5:
                sp0 = math.hypot(b.vx, b.vy)
                if 0.1 < sp0 < 420.0:
                    kk = (sp0 + b.hm * dt) / sp0
                    b.vx *= kk
                    b.vy *= kk
            if b.hm > 0.0 and b.kind == 1 and b.t < 3.5:
                want = math.atan2(py - b.y, px - b.x)
                cur = math.atan2(b.vy, b.vx)
                lim = b.hm * dt
                cur += clamp(ang_diff(cur, want), -lim, lim)
                sp = min(300.0, math.hypot(b.vx, b.vy) + 70.0 * dt)
                b.vx = math.cos(cur) * sp
                b.vy = math.sin(cur) * sp
            b.x += b.vx * dt
            b.y += b.vy * dt
            if b.x < -100 or b.x > ARENA + 100 or b.y < -100 or b.y > ARENA + 100:
                continue
            dx = b.x - px
            dy = b.y - py
            rr = b.r + pr
            if dx * dx + dy * dy < rr * rr and self.mode == "play" and p.dash_t <= 0 and p.inv <= 0:
                self.hurt_player(b.dmg, b)
                self.fx.spark(b.x, b.y, b.col, 5, 160, 0.3, 2)
                continue
            nb.append(b)
        self.ebullets = nb

    # ------------------------------------------------------------------
    #  modulos y mejoras automaticas
    # ------------------------------------------------------------------
    def update_modules(self, dt):
        p = self.p
        L = p.L
        dm = p.dmg_mult
        hyp = math.hypot
        cos = math.cos
        sin = math.sin
        boss = self.boss
        # --- satelites
        lv = L("orbitales")
        p.orbs = []
        if lv:
            evo = L("evo_orbit")
            n = min(lv + 1, 6) + (2 if evo else 0)
            p.orbit_a += dt * (2.2 + 0.25 * lv) * (1.3 if evo else 1.0)
            rad = 72 + 6 * lv + (16 if evo else 0)
            dmg = (9 + 4 * lv) * dm * (2.2 if evo else 1.0)
            orr = 15 if evo else 9
            if evo:
                p.mt["evo_orbit"] -= dt
            fire = evo and p.mt["evo_orbit"] <= 0
            if fire:
                p.mt["evo_orbit"] = 0.6
            for i in range(n):
                a = p.orbit_a + i * TAU / n
                ox = p.x + cos(a) * rad
                oy = p.y + sin(a) * rad
                p.orbs.append((ox, oy, a, orr))
                for e in self.near(ox, oy, orr + 40):
                    if not e.dead and not e.ghost and e.ocd <= 0 and hyp(e.x - ox, e.y - oy) < e.r + orr:
                        e.ocd = 0.3
                        self.damage_enemy(e, dmg, False, cos(a) * 260, sin(a) * 260)
                if boss is not None and not boss.dead and boss.ocd <= 0 and hyp(boss.x - ox, boss.y - oy) < boss.r + orr:
                    boss.ocd = 0.3
                    self.damage_boss(dmg)
                if fire and len(self.bullets) < 600:
                    self.bullets.append(Bullet(ox, oy, a, 560, dmg * 0.4, 4, 0.9, 0, (255, 225, 120), False, 0, 0.0, 0))
        # --- drones
        lv = L("dron")
        if lv:
            evo = L("evo_dron")
            nd = (0, 1, 1, 2, 2, 3)[lv]
            while len(p.drones) < nd:
                p.drones.append([p.x, p.y, rnd() * TAU, 0.0])
            for i, d in enumerate(p.drones):
                # ENJAMBRE LÁSER: los drones orbitan mucho más rápido
                d[2] += dt * (4.6 if evo else 1.6)
                a = d[2] + i * TAU / nd
                d[0] += (p.x + cos(a) * 58 - d[0]) * min(1.0, 6.0 * dt)
                d[1] += (p.y + sin(a) * 58 - d[1]) * min(1.0, 6.0 * dt)
                d[3] -= dt
                if d[3] <= 0:
                    t = self.nearest(d[0], d[1], 520)
                    if t is not None and len(self.bullets) < 650:
                        ang = math.atan2(t.y - d[1], t.x - d[0])
                        if evo:
                            # agujas láser: doble velocidad y triple daño
                            d[3] = max(0.16, 0.46 - 0.05 * lv)
                            self.bullets.append(Bullet(d[0], d[1], ang, 1560, (8 + 3 * lv) * dm * 3.0, 3, 0.55,
                                                       1, (255, 150, 90), False, 0, 0.0, 0, "needle"))
                            self.audio.play("laser", 0.16, 0.08)
                        else:
                            d[3] = max(0.25, 0.75 - 0.08 * lv)
                            self.bullets.append(Bullet(d[0], d[1], ang, 780, (8 + 3 * lv) * dm, 3, 0.9, 0, (255, 235, 130)))
                            self.audio.play("shoot2", 0.2, 0.08)
                    else:
                        d[3] = 0.15
        # --- rayo en cadena
        lv = L("rayo")
        if lv:
            evo = L("evo_rayo")
            p.mt["rayo"] -= dt
            if p.mt["rayo"] <= 0:
                t = self.nearest(p.x, p.y, 560)
                if t is not None:
                    p.mt["rayo"] = 0.5 if evo else max(0.9, 3.0 - 0.35 * lv)
                    n = 10 if evo else 2 + lv
                    self.chain_lightning(p.x, p.y, t, n, (18 + 9 * lv) * dm * (1.6 if evo else 1.0), 230)
                else:
                    p.mt["rayo"] = 0.2
        # --- minas
        lv = L("minas")
        if lv:
            p.mt["minas"] -= dt
            if p.mt["minas"] <= 0 and sum(1 for m in self.mines if len(m) < 4) < 2 + lv:
                p.mt["minas"] = max(1.2, 3.6 - 0.4 * lv)
                self.mines.append([p.x, p.y, 0.0])
        # --- misiles
        lv = L("misiles")
        if lv:
            evo = L("evo_misil")
            p.mt["misiles"] -= dt
            if p.mt["misiles"] <= 0:
                if self.enemies or (boss is not None and not boss.dead):
                    p.mt["misiles"] = max(1.4, 4.4 - 0.45 * lv) * (0.6 if evo else 1.0)
                    n = (1 + lv) * (2 if evo else 1)
                    for i in range(min(n, 14)):
                        a = p.ang + uni(-1.4, 1.4)
                        m = Bullet(p.x, p.y, a, 300, (20 + 9 * lv) * dm, 6, 3.5, 0, (255, 170, 90), False, 0, 5.0, 50 + 4 * lv, "missile")
                        m.cl = bool(evo)
                        self.bullets.append(m)
                    self.audio.play("missile", 0.4, 0.1)
                else:
                    p.mt["misiles"] = 0.3
        # --- aura
        lv = L("aura")
        if lv:
            evo = L("evo_aura")
            rad = 85 + 17 * lv + (60 if evo else 0)
            p.aura_t -= dt
            tick = p.aura_t <= 0
            if tick:
                p.aura_t = 0.3 if evo else 0.45
            slow = 0.2 + 0.06 * lv
            dmg = (5 + 3.2 * lv) * dm * (2.0 if evo else 1.0)
            healed = 0
            for e in self.near(p.x, p.y, rad + 40):
                if e.dead:
                    continue
                d = hyp(e.x - p.x, e.y - p.y)
                if d < rad + e.r:
                    e.slowt = 0.35
                    e.slowf = max(e.slowf, slow)
                    if evo and e.kind not in ("turret", "node") and d > 8:
                        e.x += (p.x - e.x) / d * 150 * dt
                        e.y += (p.y - e.y) / d * 150 * dt
                    if tick:
                        self.damage_enemy(e, dmg, False, 0.0, 0.0, True)
                        healed += 1
            if tick and boss is not None and not boss.dead and hyp(boss.x - p.x, boss.y - p.y) < rad + boss.r:
                self.damage_boss(dmg, False, True)
            if evo and tick and healed:
                p.hp = min(p.max_hp, p.hp + min(3.0, healed * 0.2))
        # --- haz giratorio
        lv = L("haz")
        p.beams = []
        if lv:
            evo = L("evo_haz")
            nb = 5 if evo else (1, 2, 2, 3, 3)[lv - 1]
            length = 230 + 32 * lv + (60 if evo else 0)
            p.beam_a += dt * (1.5 + 0.12 * lv)
            dmg = (8 + 4 * lv) * dm * (1.8 if evo else 1.0)
            for i in range(nb):
                a = p.beam_a + i * TAU / nb
                p.beams.append((a, length))
                ex = p.x + cos(a) * length
                ey = p.y + sin(a) * length
                for e in self.near(p.x + cos(a) * length * 0.5, p.y + sin(a) * length * 0.5, length * 0.5 + 40):
                    if not e.dead and not e.ghost and e.bcd <= 0 and seg_dist(e.x, e.y, p.x, p.y, ex, ey) < e.r + 5:
                        e.bcd = 0.18
                        self.damage_enemy(e, dmg, False, 0.0, 0.0, True)
                if boss is not None and not boss.dead and boss.bcd <= 0 and seg_dist(boss.x, boss.y, p.x, p.y, ex, ey) < boss.r + 5:
                    boss.bcd = 0.18
                    self.damage_boss(dmg * (1.5 if evo and rnd() < 0.3 else 1.0), False, True)
        # --- escudo regenerativo
        if L("escudo") and not p.shield_ok:
            p.shield_t -= dt
            if p.shield_t <= 0:
                p.shield_ok = True
                self.audio.play("shield", 0.4, 0.1)

    # ------------------------------------------------------------------
    def update_misc(self, dtp, dtw):
        p = self.p
        st = self.stage
        hz = []
        for h in self.hazards:
            h.update(self, dtw)
            if not h.dead:
                hz.append(h)
        self.hazards = hz
        # peligros ambientales
        if not self.boss_spawned and self.mode == "play":
            if st["meteors"] > 0:
                self.met_t -= dtw
                if self.met_t <= 0:
                    self.met_t = (1.0 / st["meteors"]) * uni(0.7, 1.3)
                    if rnd() < 0.45:
                        x = p.x + p.vx * 0.6
                        y = p.y + p.vy * 0.6
                    else:
                        x = p.x + uni(-420, 420)
                        y = p.y + uni(-260, 260)
                    self.hazards.append(Hazard("circle", clamp(x, 60, ARENA - 60), clamp(y, 60, ARENA - 60), 1.3, 0.3,
                                               20 * self.edmg, r=uni(55, 85), col=(255, 120, 60)))
            if st["beams"] > 0:
                self.beam_t -= dtw
                if self.beam_t <= 0:
                    self.beam_t = (1.0 / st["beams"]) * uni(0.7, 1.3)
                    if rnd() < 0.5:
                        self.hazards.append(Hazard("beam", p.x + uni(-200, 200), p.y - 900, 1.5, 0.7, 18 * self.edmg,
                                                   ang=math.pi / 2, length=1800, width=44, col=st["acc"]))
                    else:
                        self.hazards.append(Hazard("beam", p.x - 900, p.y + uni(-200, 200), 1.5, 0.7, 18 * self.edmg,
                                                   ang=0.0, length=1800, width=44, col=st["acc"]))
        # minas
        if self.mines:
            keep = []
            lv = p.L("minas")
            b = self.boss
            for m in self.mines:
                m[2] += dtp
                if m[2] > 16.0:
                    continue
                if m[2] > 0.6:
                    if len(m) > 3 and m[3]:
                        # mina del Cazador Estelar: solo daña al jugador
                        if math.hypot(p.x - m[0], p.y - m[1]) < p.r + 34:
                            self.fx.spark(m[0], m[1], (255, 90, 90), 16, 280, 0.45, 3)
                            self.fx.ring(m[0], m[1], 20, 116, 0.3, (255, 90, 90), 3)
                            self.audio.play("boom", 0.35, 0.06)
                            self.add_shake(3)
                            self.hurt_player(26 * self.edmg)
                            continue
                        keep.append(m)
                        continue
                    trig = False
                    for e in self.near(m[0], m[1], 80):
                        if not e.dead and math.hypot(e.x - m[0], e.y - m[1]) < e.r + 30:
                            trig = True
                            break
                    if not trig and b is not None and not b.dead and math.hypot(b.x - m[0], b.y - m[1]) < b.r + 30:
                        trig = True
                    if trig:
                        rad = 80 + 8 * lv
                        self.fx.spark(m[0], m[1], (255, 150, 90), 20, 300, 0.5, 3)
                        self.fx.ring(m[0], m[1], rad * 0.3, rad, 0.3, (255, 150, 90), 3)
                        self.audio.play("boom", 0.4, 0.06)
                        self.add_shake(3)
                        self.area_damage(m[0], m[1], rad, (40 + 22 * lv) * p.dmg_mult, kb=320)
                        continue
                keep.append(m)
            self.mines = keep
        # pozos gravitatorios
        if self.wells:
            keep = []
            for w in self.wells:
                w[2] += dtw if w[4] else dtp
                if w[2] >= w[3]:
                    continue
                if w[4]:
                    d = math.hypot(p.x - w[0], p.y - w[1])
                    if d < 380 and self.mode == "play":
                        pull = 170.0 * (1.0 - d / 380.0) ** 0.5
                        if p.dash_t <= 0 and d > 1:
                            p.x = clamp(p.x + (w[0] - p.x) / d * pull * dtw, p.r, ARENA - p.r)
                            p.y = clamp(p.y + (w[1] - p.y) / d * pull * dtw, p.r, ARENA - p.r)
                        if d < 38:
                            self.hurt_player(24 * self.edmg, "pozo")
                else:
                    for e in self.near(w[0], w[1], 340):
                        if e.dead or e.kind in ("turret", "node"):
                            continue
                        d = math.hypot(w[0] - e.x, w[1] - e.y)
                        if 1 < d < 320:
                            pull = 320.0 * (1.0 - d / 320.0) + 60.0
                            e.x += (w[0] - e.x) / d * pull * dtp
                            e.y += (w[1] - e.y) / d * pull * dtp
                    w[5] += dtp
                    if w[5] >= 0.2:
                        w[5] = 0.0
                        dm = (16 + p.level) * p.dmg_mult
                        self.area_damage(w[0], w[1], 110, dm, kb=0, quiet=True)
                        self.area_damage(w[0], w[1], 45, dm * 3, kb=0, quiet=True)
                keep.append(w)
            self.wells = keep
        # rayos visuales
        if self.bolts:
            self.bolts = [[pts, t - dtp] for pts, t in self.bolts if t - dtp > 0]
        # lluvia de misiles (especial)
        if self.salvo > 0:
            self.salvo_t -= dtp
            if self.salvo_t <= 0:
                self.salvo_t = 0.07
                self.salvo -= 1
                m = Bullet(p.x, p.y, rnd() * TAU, 380, (30 + 3 * p.level) * p.dmg_mult, 6, 3.5, 0, (255, 190, 110), False, 0, 5.5, 60, "missile")
                self.bullets.append(m)
                self.audio.play("missile", 0.3, 0.06)

    def update_pickups(self, dt):
        p = self.p
        px = p.x
        py = p.y
        mag2 = p.magnet * p.magnet
        keep = []
        for g in self.gems:
            dx = px - g.x
            dy = py - g.y
            d2 = dx * dx + dy * dy
            if not g.pull and d2 < mag2:
                g.pull = True
            if g.pull:
                g.t += dt
                d = math.sqrt(d2) or 0.001
                step = (380.0 + g.t * 1400.0) * dt
                if d <= step + 14:
                    self.gain_xp(g.v)
                    self.audio.play("gem", 0.35, 0.05)
                    continue
                g.x += dx / d * step
                g.y += dy / d * step
            keep.append(g)
        self.gems = keep
        if self.drops:
            keep = []
            for dr in self.drops:
                dr.t += dt
                if dr.t > dr.life:
                    continue
                if math.hypot(px - dr.x, py - dr.y) < 30 + p.r:
                    self.apply_drop(dr.kind)
                    continue
                if dr.t > 1.0 and math.hypot(px - dr.x, py - dr.y) < p.magnet * 0.6:
                    d = math.hypot(px - dr.x, py - dr.y) or 1.0
                    dr.x += (px - dr.x) / d * 300 * dt
                    dr.y += (py - dr.y) / d * 300 * dt
                keep.append(dr)
            self.drops = keep


# =====================================================================
#  11. DIBUJO DE LA PARTIDA
# =====================================================================
def fmt_time(s):
    s = int(s)
    return "%d:%02d" % (s // 60, s % 60)


def draw_cursor(surf, x, y, col=(255, 255, 255), s=10):
    x = int(x)
    y = int(y)
    pygame.draw.circle(surf, col, (x, y), s, 1)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        pygame.draw.line(surf, col, (x + dx * (s + 2), y + dy * (s + 2)), (x + dx * (s + 7), y + dy * (s + 7)), 2)
    surf.fill(col, (x - 1, y - 1, 3, 3))


def make_vignette():
    small = pygame.Surface((64, 36))
    for y in range(36):
        for x in range(64):
            dx = (x - 31.5) / 32.0
            dy = (y - 17.5) / 18.0
            d = min(1.0, math.hypot(dx, dy) / 1.25)
            v = int(255 * (1 - 0.6 * d ** 2.2))
            small.set_at((x, y), (v, v, v))
    return pygame.transform.smoothscale(small, (W, H))


_ALERT_BANDS = {}


def alert_band(band):
    """Cinta de precaucion cacheada: se construye una vez por ancho."""
    s = _ALERT_BANDS.get(band)
    if s is None:
        s = pygame.Surface((band, H + 36))
        s.fill((14, 12, 10))
        for y in range(0, H + 36, 36):
            s.fill((255, 190, 60), (0, y, band, 18))
        _ALERT_BANDS[band] = s
    return s


class RunView:
    def draw(self, surf):
        sh = self.shake * self.opts["shake"]
        ox = uni(-sh, sh) if sh > 0.3 else 0.0
        oy = uni(-sh, sh) if sh > 0.3 else 0.0
        cx = self.camx + ox
        cy = self.camy + oy
        self.gl = (14, 130, 300, 460)[self.app.glow_lvl()]
        t = self.ui_t
        self.draw_bg(surf, cx, cy)
        self.draw_world(surf, cx, cy, t)
        self.draw_alert(surf, t)
        self.draw_screen_fx(surf)
        if getattr(self.app, "bloom", False):
            apply_bloom(surf, 0.72, 4)
        self.draw_hud(surf, t)
        m = self.mode
        if m == "levelup":
            self.draw_cards(surf, t)
        elif m == "pause":
            self.draw_panel_screen(surf, "PAUSA", (80, 205, 255), t, 270)
        elif m == "stageclear":
            omega_down = self.boss is not None and self.boss.d.get("hook") == "omega"
            self.draw_result(surf, "¡OMEGA DERROTADO!" if omega_down else "SECTOR SUPERADO", self.stage["acc"], t)
        elif m == "dead":
            self.draw_result(surf, "HAS CAÍDO", (255, 80, 100), t)
        elif m == "victory":
            self.draw_result(surf, "¡VICTORIA!", (255, 225, 90), t)

    # ------------------------------------------------------------------
    def draw_bg(self, surf, cx, cy):
        st = self.stage
        surf.fill(st["void"])
        arena = pygame.Rect(int(-cx), int(-cy), ARENA, ARENA)
        vis = arena.clip(surf.get_rect())
        if vis.w > 0 and vis.h > 0:
            surf.fill(st["bg"], vis)
            gs = 120
            gx0 = int(max(0.0, cx)) // gs * gs
            gx1 = int(min(float(ARENA), cx + W))
            for gx in range(gx0, gx1 + 1, gs):
                sx = int(gx - cx)
                pygame.draw.line(surf, st["grid"], (sx, vis.top), (sx, vis.bottom - 1))
            gy0 = int(max(0.0, cy)) // gs * gs
            gy1 = int(min(float(ARENA), cy + H))
            for gy in range(gy0, gy1 + 1, gs):
                sy = int(gy - cy)
                pygame.draw.line(surf, st["grid"], (vis.left, sy), (vis.right - 1, sy))
        acc = st["acc"]
        # --- fondo parallax: nebulosas lejanas y estrellas por capas
        neb = self.nebulas
        if self.opts["quality"] <= 0:
            neb = neb[:1]
        for dep, tex in neb:
            blit_tiled_add(surf, tex, cx * dep, cy * dep)
        if st.get("rings"):
            ox_ = int(ARENA / 2 - cx)
            oy_ = int(ARENA / 2 - cy)
            for i in range(1, 8):
                rad = int(230 * i + 26 * math.sin(self.ui_t * 0.9 + i))
                pygame.draw.circle(surf, cmul(acc, 0.09 + 0.05 * (i % 2)), (ox_, oy_), rad, 2)
        self.draw_starfield(surf, cx, cy, acc)
        pygame.draw.rect(surf, acc, arena, 4)
        pygame.draw.rect(surf, cmul(acc, 0.3), arena.inflate(16, 16), 2)

    def build_nebulas(self):
        """Genera las capas de nebulosa del sector actual (color y semilla propios)."""
        st = self.stage
        acc = st["acc"]
        hh, ss, vv = colorsys.rgb_to_hsv(acc[0] / 255.0, acc[1] / 255.0, acc[2] / 255.0)
        alt = colorsys.hsv_to_rgb((hh + 0.06) % 1.0, ss * 0.75, vv * 0.8)
        alt = (int(alt[0] * 255), int(alt[1] * 255), int(alt[2] * 255))
        self.nebulas = []
        layers = list(NEB_LAYERS)
        if self.opts["quality"] >= 3:
            # capa extra cercana y mas densa para el modo REALISTA
            layers.append((0.22, 4, 0.18, 0.34, 0.045))
        for i, (dep, blobs, rmin, rmax, inten) in enumerate(layers):
            col = acc if i % 2 == 0 else alt
            tex = make_nebula(W, H, col, 4001 + self.si * 37 + i * 911, blobs, rmin, rmax, inten)
            self.nebulas.append((dep, tex))

    def draw_starfield(self, surf, cx, cy, acc):
        """Estrellas en varias capas: cada una se desplaza a su propia velocidad."""
        t = self.ui_t
        col = cmix((225, 235, 255), acc, 0.5)
        fill = surf.fill
        sin = math.sin
        mult = self.stage.get("stars", 1.0)
        for dep, side, spd, pts in self.star_layers:
            n = len(pts) if mult >= 1.0 else max(1, int(len(pts) * mult))
            for sx, sy, ph, br in pts[:n]:
                k = br * (0.62 + 0.38 * sin(t * spd + ph))
                if k <= 0.03:
                    continue
                x = int((sx - cx * dep) % W)
                y = int((sy - cy * dep) % H)
                fill(cmul(col, k), (x, y, side, side), pygame.BLEND_RGB_ADD)
        if mult > 1.0:
            # campo estelar denso (sectores de nebulosa): capa fina adicional
            dep = 0.42
            n = min(len(self.star_dense), int(len(self.star_dense) * (mult - 1.0) * 0.9))
            for sx, sy, ph, br in self.star_dense[:n]:
                k = br * (0.5 + 0.5 * sin(t * 2.3 + ph))
                if k <= 0.03:
                    continue
                x = int((sx - cx * dep) % W)
                y = int((sy - cy * dep) % H)
                fill(cmul(col, k * 0.85), (x, y, 1, 1), pygame.BLEND_RGB_ADD)
        if self.app.opts["quality"] >= 3:
            dep = 0.70
            for sx, sy, ph, br in self.star_extra:
                k = br * (0.55 + 0.45 * sin(t * 3.1 + ph))
                if k <= 0.03:
                    continue
                x = int((sx - cx * dep) % W)
                y = int((sy - cy * dep) % H)
                fill(cmul(col, k * 0.9), (x, y, 1, 1), pygame.BLEND_RGB_ADD)

    def draw_well(self, surf, w, cx, cy, t):
        x = w[0] - cx
        y = w[1] - cy
        if not (-420 < x < W + 420 and -420 < y < H + 420):
            return
        hostile = w[4]
        col = (255, 60, 90) if hostile else (170, 90, 255)
        k = min(1.0, w[2] / 0.5) * min(1.0, (w[3] - w[2]) / 0.5)
        if k <= 0:
            return
        rng = 380 if hostile else 320
        pygame.draw.circle(surf, cmul(col, 0.22 * k), (int(x), int(y)), int(rng * k), 1)
        for arm in range(3):
            pts = []
            for i in range(18):
                f = i / 17.0
                a = t * 2.5 + arm * TAU / 3 + f * 3.2
                r = (14 + f * 70) * k
                pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
            pygame.draw.lines(surf, cmul(col, 0.9 * k), False, pts, 2)
        pygame.draw.circle(surf, (0, 0, 0), (int(x), int(y)), max(1, int(30 * k)))
        pygame.draw.circle(surf, col, (int(x), int(y)), max(1, int(30 * k)), 3)
        self.glow(surf, x, y, 100, cmul(col, 0.4 * k))

    def draw_world(self, surf, cx, cy, t):
        p = self.p
        cos = math.cos
        sin = math.sin
        circ = pygame.draw.circle
        for w in self.wells:
            self.draw_well(surf, w, cx, cy, t)
        for h in self.hazards:
            h.draw(surf, cx, cy)
        for m in self.mines:
            x = m[0] - cx
            y = m[1] - cy
            if -20 < x < W + 20 and -20 < y < H + 20:
                circ(surf, (255, 70, 70) if len(m) > 3 else (255, 120, 90), (int(x), int(y)), 9, 2)
                if int(t * 4 + m[2] * 4) % 2:
                    circ(surf, (255, 60, 60), (int(x), int(y)), 4)
        for g in self.gems:
            x = g.x - cx
            y = g.y - cy
            if -20 < x < W + 20 and -20 < y < H + 20:
                col = GEM_COL[g.tier]
                s = 3 + g.tier * 2 + sin(t * 6 + g.x) * 0.6
                pygame.draw.polygon(surf, col, [(x, y - s), (x + s * 0.7, y), (x, y + s), (x - s * 0.7, y)])
                if g.tier >= 1:
                    self.glow(surf, x, y, 12 + g.tier * 6, cmul(col, 0.5))
        for d in self.drops:
            x = d.x - cx
            y = d.y - cy + sin(t * 3 + d.x) * 3
            if -30 < x < W + 30 and -30 < y < H + 30:
                if d.life - d.t < 5 and int(t * 8) % 2:
                    continue
                col = DROP_COL[d.kind]
                circ(surf, cmul(col, 0.22), (int(x), int(y)), 15)
                circ(surf, col, (int(x), int(y)), 15, 2)
                draw_icon(surf, DROP_ICON[d.kind], x, y, 8, col)
                self.glow(surf, x, y, 34, cmul(col, 0.5))
        for e in self.enemies:
            x = e.x - cx
            y = e.y - cy
            if -70 < x < W + 70 and -70 < y < H + 70:
                draw_enemy(surf, e, x, y, t, self.glow)
        b = self.boss
        if b is not None and not b.dead:
            draw_boss(surf, b, b.x - cx, b.y - cy, t, self.glow)
        for eb in self.ebullets:
            x = eb.x - cx
            y = eb.y - cy
            if -20 < x < W + 20 and -20 < y < H + 20:
                col = eb.col
                if eb.kind == 1:
                    a = math.atan2(eb.vy, eb.vx)
                    pygame.draw.polygon(surf, col, ship_pts([(1.5, 0), (-1, 0.6), (-1, -0.6)], x, y, a, eb.r))
                    self.glow(surf, x, y, eb.r * 3, cmul(col, 0.5))
                elif eb.kind == 4:
                    pygame.draw.polygon(surf, col, poly(x, y, eb.r * 1.7, 5, eb.t * 3.0, 0.45))
                    circ(surf, (255, 255, 255), (int(x), int(y)), max(1, int(eb.r * 0.4)))
                    self.glow(surf, x, y, eb.r * 3.4, cmul(col, 0.5))
                elif eb.kind == 5:
                    a = math.atan2(eb.vy, eb.vx)
                    tl = min(34.0, math.hypot(eb.vx, eb.vy) * 0.07)
                    pygame.draw.line(surf, cmul(col, 0.6), (x, y), (x - cos(a) * tl, y - sin(a) * tl), max(2, int(eb.r)))
                    circ(surf, col, (int(x), int(y)), int(eb.r))
                    circ(surf, (255, 255, 255), (int(x), int(y)), max(1, int(eb.r * 0.45)))
                    self.glow(surf, x, y, eb.r * 3.6, cmul(col, 0.55))
                elif eb.kind == 6:
                    kf = min(1.0, eb.life / 0.6)
                    pr = eb.r + 2 * math.sin(eb.t * 8)
                    circ(surf, cmul(col, 0.35 * kf), (int(x), int(y)), int(pr + 5))
                    circ(surf, cmul(col, kf), (int(x), int(y)), int(pr), 2)
                    circ(surf, cmul((255, 255, 255), kf), (int(x), int(y)), max(1, int(eb.r * 0.4)))
                    self.glow(surf, x, y, eb.r * 3.2, cmul(col, 0.4 * kf))
                elif eb.kind == 3:
                    a = math.atan2(eb.vy, eb.vx)
                    pygame.draw.line(surf, col, (x, y), (x - cos(a) * 20, y - sin(a) * 20), 3)
                    pygame.draw.line(surf, (255, 255, 255), (x, y), (x - cos(a) * 12, y - sin(a) * 12), 1)
                else:
                    circ(surf, col, (int(x), int(y)), int(eb.r))
                    circ(surf, (255, 255, 255), (int(x), int(y)), max(1, int(eb.r * 0.45)))
                    self.glow(surf, x, y, eb.r * 3.2, cmul(col, 0.45))
        if self.mode != "dying":
            self.draw_player(surf, cx, cy, t)
        for bl in self.bullets:
            x = bl.x - cx
            y = bl.y - cy
            if -20 < x < W + 20 and -20 < y < H + 20:
                col = bl.col
                if bl.kind == "missile":
                    a = math.atan2(bl.vy, bl.vx)
                    pygame.draw.line(surf, (255, 120, 60), (x, y), (x - cos(a) * 16, y - sin(a) * 16), 3)
                    pygame.draw.polygon(surf, col, ship_pts([(1.4, 0), (-1, 0.55), (-1, -0.55)], x, y, a, 6))
                    self.glow(surf, x, y, 20, cmul(col, 0.5))
                elif bl.kind == "needle":
                    # aguja láser del ENJAMBRE: estela larga con filo blanco
                    a = math.atan2(bl.vy, bl.vx)
                    pygame.draw.line(surf, cmul(col, 0.5), (x - cos(a) * 36, y - sin(a) * 36), (x, y), 4)
                    pygame.draw.line(surf, col, (x, y), (x - cos(a) * 22, y - sin(a) * 22), 2)
                    pygame.draw.line(surf, (255, 255, 255), (x, y), (x - cos(a) * 9, y - sin(a) * 9), 1)
                else:
                    pygame.draw.line(surf, cmul(col, 0.6), (x - bl.vx * 0.025, y - bl.vy * 0.025), (x, y), max(1, int(bl.r * 0.9)))
                    circ(surf, col, (int(x), int(y)), max(2, int(bl.r)))
                    circ(surf, (255, 255, 255), (int(x), int(y)), max(1, int(bl.r * 0.45)))
                    self.glow(surf, x, y, bl.r * 3.5, cmul(col, 0.5))
        for pts, tl in self.bolts:
            sp = [(x - cx, y - cy) for x, y in pts]
            if len(sp) > 1:
                f = min(1.0, tl / 0.22)
                pygame.draw.lines(surf, cmul((120, 160, 255), f), False, sp, 5)
                pygame.draw.lines(surf, cmul((230, 240, 255), f), False, sp, 2)
        self.fx.draw(surf, cx, cy)

    def draw_player(self, surf, cx, cy, t):
        p = self.p
        sx = p.x - cx
        sy = p.y - cy
        col = p.c["col"]
        cos = math.cos
        sin = math.sin
        for tr in p.trail:
            k = tr[2] / 0.25
            draw_ship(surf, p.cid, tr[0] - cx, tr[1] - cy, p.ang, col, 12, t, 0.0, False, 0.5 * k)
        lv = p.L("aura")
        if lv:
            evo = p.L("evo_aura")
            rad = 85 + 17 * lv + (60 if evo else 0)
            ac = ITEMS["aura"]["col"]
            pulse = 1.0 + 0.03 * sin(t * 5)
            self.glow(surf, sx, sy, rad * 1.05, cmul(ac, 0.16))
            pygame.draw.circle(surf, cmul(ac, 0.55), (int(sx), int(sy)), int(rad * pulse), 2)
            for i in range(6):
                a = t * 1.5 + i * TAU / 6
                pygame.draw.circle(surf, ac, (int(sx + cos(a) * rad), int(sy + sin(a) * rad)), 3)
        for a, length in p.beams:
            ex = sx + cos(a) * length
            ey = sy + sin(a) * length
            bc = ITEMS["haz"]["col"]
            pygame.draw.line(surf, cmul(bc, 0.4), (sx, sy), (ex, ey), 9)
            pygame.draw.line(surf, bc, (sx, sy), (ex, ey), 4)
            pygame.draw.line(surf, (255, 255, 255), (sx, sy), (ex, ey), 1)
            self.glow(surf, ex, ey, 24, cmul(bc, 0.6))
        evo = p.L("evo_orbit")
        for ox, oy, a, orr in p.orbs:
            x = ox - cx
            y = oy - cy
            oc = (255, 225, 90) if evo else ITEMS["orbitales"]["col"]
            if evo:
                pygame.draw.polygon(surf, oc, poly(x, y, orr, 8, t * 6, 0.5))
            else:
                pygame.draw.circle(surf, oc, (int(x), int(y)), orr)
                pygame.draw.circle(surf, (255, 255, 255), (int(x), int(y)), max(2, orr // 2))
            self.glow(surf, x, y, orr * 3, cmul(oc, 0.5))
        for d in p.drones:
            x = d[0] - cx
            y = d[1] - cy
            pygame.draw.polygon(surf, ITEMS["dron"]["col"], ship_pts([(1, 0), (-0.8, 0.7), (-0.8, -0.7)], x, y, p.ang, 7))
            self.glow(surf, x, y, 22, cmul(ITEMS["dron"]["col"], 0.5))
        tint = 1.0
        if p.inv > 0 and p.dash_t <= 0 and int(t * 18) % 2:
            tint = 0.35
        draw_ship(surf, p.cid, sx, sy, p.ang, col, 12, t, p.thrust, self.gl > 0, tint)
        if p.buffs["shield"] > 0 or (p.L("escudo") and p.shield_ok):
            sc = (110, 240, 255)
            if p.buffs["shield"] > 0 and p.buffs["shield"] < 2 and int(t * 10) % 2:
                sc = (60, 120, 140)
            pygame.draw.circle(surf, sc, (int(sx), int(sy)), 25, 2)
            pygame.draw.circle(surf, cmul(sc, 0.3), (int(sx), int(sy)), 28, 1)
        if p.buffs["double"] > 0:
            pygame.draw.circle(surf, (255, 90, 90), (int(sx), int(sy)), 20, 1)
        if p.frenesy:
            # FRENESÍ: destello naranja/rojo intermitente alrededor de la nave
            kf = 0.5 + 0.5 * sin(t * 17)
            fc = cmix((255, 70, 40), (255, 215, 90), kf)
            add_glow(surf, sx, sy, 64 + 16 * kf, cmul(fc, 0.5))
            pygame.draw.circle(surf, fc, (int(sx), int(sy)), int(24 + 6 * kf), 2)
            if int(t * 13) % 2:
                pygame.draw.circle(surf, (255, 120, 60), (int(sx), int(sy)), 31, 3)

    # ------------------------------------------------------------------
    def draw_screen_fx(self, surf):
        ADD = pygame.BLEND_RGB_ADD
        if self.slow_t > 0:
            k = 0.5 + 0.5 * math.sin(self.ui_t * 6)
            surf.fill((0, 6, 18), special_flags=ADD)
            pygame.draw.rect(surf, (30, 80, 170), (0, 0, W, H), 10 + int(4 * k))
        if self.wflash > 0:
            g_ = int(150 * min(1.0, self.wflash / 0.6))
            surf.fill((g_, g_, g_), special_flags=ADD)
        if self.flash_t > 0:
            k = self.flash_t / 0.35
            surf.fill((int(34 * k), 0, 0), special_flags=ADD)
            c = (int(150 * k), 0, 0)
            for r in ((0, 0, W, 22), (0, H - 22, W, 22), (0, 0, 22, H), (W - 22, 0, 22, H)):
                surf.fill(c, r, ADD)
        p = self.p
        if p.hp < p.max_hp * 0.3 and self.mode == "play":
            k = 0.5 + 0.5 * math.sin(self.ui_t * 7)
            c = (int(70 * k), 0, 0)
            for r in ((0, 0, W, 10), (0, H - 10, W, 10), (0, 0, 10, H), (W - 10, 0, 10, H)):
                surf.fill(c, r, ADD)
        if self.app.glow_lvl() >= 2:
            surf.blit(self.app.vignette, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    # ------------------------------------------------------------------
    def draw_alert(self, surf, t):
        """Franjas de precaucion en los bordes durante el aviso de La Muralla."""
        if self.alert_t <= 0 or self.mode != "play":
            return
        prog = 1.0 - clamp(self.alert_t / WARN_TIME, 0.0, 1.0)
        band = 16 + int(10 * prog)
        off = int((t * 80.0) % 36)
        pulse = 0.55 + 0.45 * abs(math.sin(t * 7.5))
        cinta = alert_band(band)
        for side in (0, 1):
            x0 = 0 if side == 0 else W - band
            surf.blit(cinta, (x0, off - 36))
            ex = x0 + band - 2 if side == 0 else x0
            surf.fill(cmul((255, 60, 60), pulse), (ex, 0, 2, H))
            ec = cmul((255, 150, 60), pulse * 0.6)
            surf.fill(ec, (x0, 0, band, 3))
            surf.fill(ec, (x0, H - 3, band, 3))
        txt = "LA MURALLA EN %d" % max(1, int(math.ceil(self.alert_t)))
        draw_text(surf, txt, 18, cmul((255, 235, 170), 0.75 + 0.25 * pulse), W // 2, 84, "midtop")

    def draw_hud(self, surf, t):
        p = self.p
        st = self.stage
        need = xp_needed(p.level)
        draw_bar(surf, 0, 0, W, 8, p.xp / need, (80, 205, 255), back=(10, 12, 28), border=None)
        draw_text(surf, "NIVEL %d" % p.level, 22, (255, 255, 255), 10, 12)
        low = p.hp < p.max_hp * 0.3
        draw_bar(surf, 12, 40, 260, 20, p.hp / p.max_hp, (255, 70, 90) if low else (80, 255, 140))
        draw_text(surf, "%d / %d" % (int(max(0, p.hp)), int(p.max_hp)), 20, (255, 255, 255), 142, 50, "center")
        dfrac = 1.0 - p.dash_cd / max(0.01, p.dash_cdmax)
        draw_bar(surf, 12, 66, 260, 8, dfrac, (120, 200, 255) if dfrac >= 1 else (70, 110, 150))
        draw_text(surf, "DASH", 16, (170, 200, 230), 280, 62)
        ready = p.special >= 100
        sc = p.c["col"]
        if ready:
            k = 0.7 + 0.3 * math.sin(t * 10)
            sc = cmul((255, 230, 100), k)
        draw_bar(surf, 12, 80, 260, 12, p.special / 100.0, sc)
        draw_text(surf, "¡LISTO! [E]" if ready else "ESPECIAL", 16, (255, 240, 150) if ready else (170, 200, 230), 280, 80)
        # --- Nivel de Amenaza (Director IA) ---
        if self.alert_t > 0:
            tcol = (255, 235, 170)
            bcol = cmul((255, 80, 85), 0.45 + 0.55 * abs(math.sin(t * 7.5)))
        elif self.threat >= THREAT_CRIT:
            tcol = (255, 90, 90)
            bcol = cmul((255, 80, 85), 0.7 + 0.3 * math.sin(t * 9))
        elif self.threat >= THREAT_CRIT * 0.6:
            tcol = bcol = (255, 175, 70)
        else:
            tcol = bcol = (110, 220, 255)
        # medidor de amenaza: debajo del bloque de vida/dash/especial, no en el centro
        draw_text(surf, "AMENAZA %d%%" % int(self.threat), 16, tcol, 12, 100)
        draw_bar(surf, 12, 124, 260, 8, self.threat / 100.0, bcol, border=None)
        if p.buffs["shield"] > 0:
            draw_text(surf, "ESCUDO %ds" % int(p.buffs["shield"] + 1), 18, (110, 240, 255), 12, 142)
        if p.buffs["double"] > 0:
            draw_text(surf, "DAÑO x2 %ds" % int(p.buffs["double"] + 1), 18, (255, 110, 110), 120 if p.buffs["shield"] > 0 else 12, 142)
        if self.slow_t > 0:
            draw_text(surf, "TIEMPO LENTO", 18, (150, 210, 255), 12, 162)
        if self.anomaly_t > 0:
            ay = 182 if self.slow_t > 0 else 162
            on = int(t * 7) % 2 == 0
            ac = (205, 140, 255) if on else (90, 60, 135)
            draw_text(surf, "ANOMALÍA GRAVITATORIA  %ds" % (int(self.anomaly_t) + 1), 18, ac, 12, ay)
        b = self.boss
        if b is not None and not b.dead:
            bw = 640
            bx = (W - bw) // 2
            by = 52
            draw_text(surf, b.name, 30, b.col, W // 2, by - 4, "midbottom")
            draw_bar(surf, bx, by, bw, 18, b.hp / b.maxhp, b.col, border=(255, 255, 255))
            draw_text(surf, "FASE %d/%d" % (b.phase + 1, b.nphases), 18, (230, 230, 255), bx + bw, by - 4, "bottomright")
            for i in range(1, b.nphases):
                x = bx + int(bw * (1 - i / b.nphases))
                pygame.draw.line(surf, (255, 255, 255), (x, by), (x, by + 17), 1)
            if b.shielded:
                draw_text(surf, "ESCUDO ACTIVO: destruye los nodos", 20, (120, 255, 255), W // 2, by + 24, "midtop")
        else:
            if not self.boss_spawned:
                rem = max(0.0, self.boss_t - self.stage_t)
                draw_text(surf, fmt_time(rem), 40, (255, 255, 255), W // 2, 26, "center")
                draw_text(surf, "%s  ·  SECTOR %d" % (st["name"], self.si + 1), 18, st["acc"], W // 2, 52, "midtop")
        draw_text(surf, "PUNTOS %d" % self.score, 26, (255, 255, 255), W - 14, 14, "topright")
        draw_text(surf, "BAJAS %d" % self.kills, 20, (200, 210, 235), W - 14, 42, "topright")
        if self.combo >= 5:
            ct = "COMBO x%.1f" % self.combo_mult
            if self.combo_mult > 2.5:
                # FURIA: tiembla y el color cicla por el arcoiris
                jx = uni(-2.5, 2.5)
                jy = uni(-2.5, 2.5)
                rc = colorsys.hsv_to_rgb((t * 0.55) % 1.0, 0.85, 1.0)
                colr = (int(rc[0] * 255), int(rc[1] * 255), int(rc[2] * 255))
                # render directo: el cache de render_text no debe crecer con cada color
                s = get_font(30).render(ct, True, colr)
                r = s.get_rect(topright=(int(W - 14 + jx), int(66 + jy)))
                surf.blit(render_text(ct, 30, (0, 0, 0)), (r.x + 2, r.y + 2))
                surf.blit(s, r)
            else:
                draw_text(surf, ct, 24, (255, 215, 90), W - 14, 66, "topright")
        if self.frags_run:
            draw_text(surf, "FRAGMENTOS +%d" % self.frags_run, 18, (120, 240, 255), W - 14, 94, "topright")
        if self.app.show_fps:
            draw_text(surf, "%d FPS  e:%d b:%d" % (self.app.fps, len(self.enemies), len(self.bullets) + len(self.ebullets)), 18, (150, 255, 150), W - 14, 118, "topright")
        # objetos
        order = {"m": 0, "g": 1, "p": 2}
        its = sorted([k for k, v in p.items.items() if v > 0 and ITEMS[k]["kind"] != "e"], key=lambda k: (order[ITEMS[k]["kind"]], k))
        for i, k in enumerate(its):
            it = ITEMS[k]
            row = i // 9
            col_i = i % 9
            x = 12 + col_i * 40
            y = H - 48 - row * 42
            pygame.draw.rect(surf, cmul(it["col"], 0.15), (x, y, 36, 36), border_radius=5)
            evo = {"orbitales": "evo_orbit", "rayo": "evo_rayo", "misiles": "evo_misil", "aura": "evo_aura", "haz": "evo_haz"}.get(k)
            bc = (255, 225, 90) if (evo and p.L(evo)) else cmul(it["col"], 0.8)
            pygame.draw.rect(surf, bc, (x, y, 36, 36), 2, border_radius=5)
            draw_icon(surf, it["icon"], x + 18, y + 17, 10, it["col"])
            draw_text(surf, str(p.items[k]), 16, (255, 255, 255), x + 33, y + 33, "bottomright")
        # radar
        r = self.radar
        r.fill((6, 8, 20))
        sc_ = 150.0 / ARENA
        for e in self.enemies:
            r.fill((255, 215, 80) if e.elite else (255, 80, 80), (int(e.x * sc_), int(e.y * sc_), 2, 2))
        if b is not None and not b.dead:
            pygame.draw.circle(r, b.col, (int(b.x * sc_), int(b.y * sc_)), 5)
        pygame.draw.rect(r, (60, 90, 160), (int(self.camx * sc_), int(self.camy * sc_), int(W * sc_), int(H * sc_)), 1)
        r.fill((255, 255, 255), (int(p.x * sc_) - 1, int(p.y * sc_) - 1, 3, 3))
        pygame.draw.rect(r, st["acc"], (0, 0, 150, 150), 1)
        surf.blit(r, (W - 162, H - 162))
        # carteles
        y = 175
        for title, sub, col, tt, dur in (self.banners if self.mode in ("play", "dying") else []):
            a = min(1.0, tt / 0.3) * min(1.0, (dur - tt) / 0.5)
            s = render_text(title, 74, col).copy()
            s.set_alpha(int(255 * a))
            surf.blit(s, s.get_rect(center=(W // 2, y)))
            if sub:
                s2 = render_text(sub, 34, (230, 230, 255)).copy()
                s2.set_alpha(int(255 * a))
                surf.blit(s2, s2.get_rect(center=(W // 2, y + 48)))
                y += 110
            else:
                y += 80
        if self.mode == "play":
            draw_cursor(surf, self.inp.sx, self.inp.sy, (255, 255, 255) if self.p.fire_t > 0 else (200, 230, 255))

    # ------------------------------------------------------------------
    def draw_cards(self, surf, t):
        p = self.p
        surf.blit(self.dim, (0, 0))
        draw_text(surf, "¡NIVEL %d!" % p.level, 64, (255, 255, 255), W // 2, 70, "center")
        txt = "Elige una mejora   (teclas 1-%d, flechas + Enter, o clic)" % len(self.cards)
        draw_text(surf, txt, 24, (180, 200, 235), W // 2, 118, "center")
        if self.pending > 1:
            draw_text(surf, "Mejoras pendientes: %d" % self.pending, 22, (255, 220, 120), W // 2, 138, "center")
        tags = {"p": "MEJORA", "g": "ARMA", "m": "MÓDULO", "e": "¡EVOLUCIÓN!", "f": "EXTRA"}
        for i, (iid, r) in enumerate(zip(self.cards, self.card_rects)):
            it = ITEMS[iid]
            sel = i == self.card_sel
            col = it["col"]
            kind = it["kind"]
            lv = p.L(iid)
            pulse = 0.75 + 0.25 * math.sin(t * 8)
            bg = pygame.Rect(r)
            if sel:
                bg.y -= 8
            pygame.draw.rect(surf, cmul(col, 0.30 if sel else 0.15), bg, border_radius=12)
            pygame.draw.rect(surf, cmul(col, pulse if sel else 0.55), bg, 4 if sel else 2, border_radius=12)
            draw_text(surf, tags[kind], 22, col, bg.centerx, bg.y + 24, "center")
            cy = bg.y + 108
            pygame.draw.circle(surf, cmul(col, 0.2), (bg.centerx, cy), 52)
            pygame.draw.circle(surf, col, (bg.centerx, cy), 52, 2)
            draw_icon(surf, it["icon"], bg.centerx, cy, 30, col)
            y = bg.y + 182
            for ln in wrap_text(it["name"], 30, bg.w - 24):
                draw_text(surf, ln, 30, (255, 255, 255), bg.centerx, y, "center")
                y += 28
            y += 6
            if kind in ("p", "g", "m"):
                draw_text(surf, "NIVEL %d  >  %d" % (lv, lv + 1) if lv else "¡NUEVO!", 22, col, bg.centerx, y, "center")
                y += 22
                mx = it["max"]
                pw = 14
                x0 = bg.centerx - (mx * (pw + 3)) // 2
                for j in range(mx):
                    c = col if j < lv else (cmul(col, 0.35) if j != lv else (255, 255, 255))
                    pygame.draw.rect(surf, c, (x0 + j * (pw + 3), y, pw, 7))
                y += 20
            else:
                y += 10
            for ln in wrap_text(item_text(iid, lv + 1), 24, bg.w - 34):
                draw_text(surf, ln, 24, (215, 225, 245), bg.centerx, y, "center")
                y += 24
            draw_text(surf, "[%d]" % (i + 1), 22, cmul(col, 0.8), bg.centerx, bg.bottom - 20, "center")
        rr = self.reroll_rect
        en = self.rerolls > 0
        c = (255, 220, 120) if en else (90, 90, 110)
        pygame.draw.rect(surf, cmul(c, 0.15), rr, border_radius=8)
        pygame.draw.rect(surf, c, rr, 2, border_radius=8)
        draw_text(surf, "REPETIR [R]  (%d)" % self.rerolls, 24, c if en else (120, 120, 140), rr.centerx, rr.centery, "center")
        draw_cursor(surf, *pygame.mouse.get_pos())

    def draw_panel_screen(self, surf, title, col, t, y0):
        surf.blit(self.dim, (0, 0))
        draw_text(surf, title, 80, col, W // 2, 190, "center")
        self.nav_draw(surf, t)
        draw_cursor(surf, *pygame.mouse.get_pos())

    def draw_result(self, surf, title, col, t):
        p = self.p
        surf.blit(self.dim, (0, 0))
        draw_text(surf, title, 84, col, W // 2, 110, "center")
        if self.mode == "stageclear":
            nxt = STAGES[(self.si + 1) % len(STAGES)]
            draw_text(surf, "Siguiente: %s - %s" % (nxt["name"], nxt["sub"]), 28, nxt["acc"], W // 2, 175, "center")
            draw_text(surf, "Recompensa: 2 mejoras gratis y 50% de vida", 24, (200, 220, 255), W // 2, 205, "center")
        rows = [("Tiempo", fmt_time(self.t)), ("Sector alcanzado", str(self.si + 1)), ("Nivel", str(p.level)),
                ("Bajas", str(self.kills)), ("Puntos", str(self.score)), ("Jefes derrotados", str(self.bosses_killed))]
        if self.mode != "stageclear":
            rows.append(("Fragmentos ganados", "+%d" % self.earned))
        x0 = W // 2 - 220
        y = 250
        pygame.draw.rect(surf, (10, 14, 34), (x0 - 20, y - 16, 480, len(rows) * 40 + 20), border_radius=10)
        pygame.draw.rect(surf, cmul(col, 0.7), (x0 - 20, y - 16, 480, len(rows) * 40 + 20), 2, border_radius=10)
        for k, v in rows:
            draw_text(surf, k, 28, (180, 200, 235), x0, y)
            draw_text(surf, v, 28, (255, 255, 255), x0 + 440, y, "topright")
            y += 40
        self.nav_draw(surf, t)
        draw_cursor(surf, *pygame.mouse.get_pos())


class Run(RunLogic, RunView, ButtonNav):
    pass


# =====================================================================
#  12. FONDO ANIMADO Y TITULO
# =====================================================================
class MenuBG:
    def __init__(self):
        self.t = 0.0
        self.shapes = [[rnd() * W, rnd() * H, uni(18, 60), random.randint(3, 8), rnd() * TAU,
                        uni(-0.7, 0.7), uni(-18, 18), uni(-14, 14)] for _ in range(16)]
        self.dust = [(rnd() * W, rnd() * H, 0.2 + rnd() * 0.8) for _ in range(70)]
        R = 150
        self.sun = pygame.Surface((R * 2, R), pygame.SRCALPHA)
        for yy in range(R):
            dy = yy - R
            half = math.sqrt(max(0.0, R * R - dy * dy))
            f = yy / float(R)
            if yy > R * 0.45 and int(yy / 7) % 2 == 0 and f > 0.5 + 0.0:
                if (yy % 14) < 7 * (f - 0.4) * 1.6:
                    continue
            c = cmix((255, 190, 70), (255, 50, 150), f)
            pygame.draw.line(self.sun, c, (R - half, yy), (R + half, yy))

    def update(self, dt):
        self.t += dt
        for s in self.shapes:
            s[0] += s[6] * dt
            s[1] += s[7] * dt
            s[4] += s[5] * dt
            if s[0] < -90:
                s[0] = W + 90
            elif s[0] > W + 90:
                s[0] = -90
            if s[1] < -90:
                s[1] = H + 90
            elif s[1] > H + 90:
                s[1] = -90

    def draw(self, surf, acc=(70, 205, 255), sun=False):
        t = self.t
        surf.fill((6, 7, 18))
        hy = int(H * 0.56)
        for x, y, d in self.dust:
            surf.fill(cmul(acc, 0.5 * d), (int((x - t * 6 * d) % W), int(y), 2, 2), pygame.BLEND_RGB_ADD)
        if sun:
            surf.blit(self.sun, (W // 2 - 150, hy - 150))
        pygame.draw.rect(surf, (10, 5, 24), (0, hy, W, H - hy))
        for i in range(15):
            f = (i + (t * 0.45) % 1.0) / 15.0
            y = hy + (H - hy) * f ** 2.2
            pygame.draw.line(surf, cmul(acc, 0.10 + 0.65 * f), (0, y), (W, y))
        for i in range(-15, 16):
            pygame.draw.line(surf, cmul(acc, 0.32), (W / 2 + i * 22, hy), (W / 2 + i * 200, H))
        pygame.draw.line(surf, acc, (0, hy), (W, hy), 2)
        add_glow(surf, W // 2, hy, 260, cmul(acc, 0.22))
        for x, y, r, n, rot, _, _, _ in self.shapes:
            pygame.draw.polygon(surf, cmul(acc, 0.32), poly(x, y, r, n, rot), 1)


def draw_title(surf, t, cy=120):
    txt = "ABISMO NEÓN"
    add_glow(surf, W // 2, cy, 230, (50, 16, 100))
    base = render_text(txt, 150, (255, 255, 255))
    r = base.get_rect(center=(W // 2, cy))
    off = 4 + int(math.sin(t * 2) * 2)
    for dx, col in ((-off, (255, 40, 120)), (off, (40, 220, 255))):
        surf.blit(render_text(txt, 150, col), (r.x + dx, r.y))
    surf.blit(base, r)


# =====================================================================
#  13. PANTALLAS
# =====================================================================
class Screen(ButtonNav):
    def __init__(self, app):
        self.app = app
        self.nav_init()
        self.t = 0.0

    def enter(self):
        pass

    def back(self):
        self.app.goto("menu")

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.audio.play("back", 0.5)
            self.back()
            return
        self.nav_event(e)

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        pass


class MainMenu(Screen):
    def enter(self):
        a = self.app
        x = W // 2 - 190
        self.btns = [
            Btn((x, 285, 380, 56), "JUGAR", a.go_select, col=(255, 220, 90), size=38),
            Btn((x, 351, 380, 54), "LA FORJA", lambda: a.goto("forge"), sub=lambda: "%d fragmentos" % a.save["frag"]),
            Btn((x, 415, 380, 54), "LOGROS", lambda: a.goto("ach"), sub=lambda: "%d / %d" % (len(a.save["ach"]), len(ACH))),
            Btn((x, 479, 380, 48), "OPCIONES", lambda: a.goto("options")),
            Btn((x, 537, 380, 48), "CÓMO JUGAR", lambda: a.goto("help")),
            Btn((x, 595, 380, 48), "SALIR", a.quit, col=(255, 90, 110)),
        ]
        self.sel = 0

    def event(self, e):
        self.nav_event(e)

    def draw(self, surf):
        a = self.app
        a.bg.draw(surf, (70, 205, 255), True)
        draw_title(surf, self.t, 120)
        draw_text(surf, "ROGUELITE DE DISPAROS  ·  SOBREVIVE  ·  EVOLUCIONA", 24, (170, 190, 235), W // 2, 205, "center")
        self.nav_draw(surf, self.t)
        b = a.save["best"]
        draw_text(surf, "MEJOR PUNTUACIÓN %d     MEJOR TIEMPO %s     SECTOR MÁXIMO %d" % (b["score"], fmt_time(b["time"]), b["stage"]),
                  20, (140, 160, 205), W // 2, H - 34, "center")
        draw_text(surf, "F11 pantalla completa", 18, (110, 125, 165), 14, H - 24)


class ClassSelect(Screen):
    def enter(self):
        a = self.app
        o = a.opts
        self.cls = CLASS_ORDER.index(o["last"]) if o["last"] in CLASS_ORDER and o["last"] in a.save["unlocked"] else 0
        self.diff = o["diff"]
        n = len(CLASS_ORDER)
        ch, gap = 380, 20
        cw = min(280, (W - 40 - (n - 1) * gap) // n)
        x0 = (W - (n * cw + (n - 1) * gap)) // 2
        self.rects = [pygame.Rect(x0 + i * (cw + gap), 96, cw, ch) for i in range(n)]
        self.btns = [
            Btn((W // 2 - 210, 520, 420, 50), lambda: "DIFICULTAD:  %s" % DIFFS[self.diff][0], adj=self.adj_diff,
                col=(255, 150, 90), size=28,
                sub=lambda: "Fragmentos x%.1f" % DIFFS[self.diff][3]),
            Btn((W // 2 - 210, 580, 420, 62), self.start_label, self.start, col=(255, 220, 90), size=34,
                enabled=self.start_enabled),
            Btn((24, H - 62, 150, 44), "VOLVER", self.back, col=(120, 140, 200), size=26),
        ]
        self.sel = 1

    def adj_diff(self, d):
        self.diff = (self.diff + d) % len(DIFFS)

    def cur_id(self):
        return CLASS_ORDER[self.cls]

    def locked(self):
        return self.cur_id() not in self.app.save["unlocked"]

    def start_label(self):
        if self.locked():
            return "DESBLOQUEAR  (%d fragmentos)" % CLASSES[self.cur_id()]["cost"]
        return "¡COMENZAR!"

    def start_enabled(self):
        return (not self.locked()) or self.app.save["frag"] >= CLASSES[self.cur_id()]["cost"]

    def start(self):
        a = self.app
        cid = self.cur_id()
        if self.locked():
            cost = CLASSES[cid]["cost"]
            if a.save["frag"] >= cost:
                a.save["frag"] -= cost
                a.save["unlocked"].append(cid)
                a.audio.play("buy", 0.8)
                if len(a.save["unlocked"]) >= len(CLASS_ORDER):
                    a.unlock("maestro")
                a.save_now()
            return
        a.start_run(cid, self.diff)

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.back()
            return
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d):
            if self.btns[self.sel].adj is None:
                self.cls = (self.cls + (1 if e.key in (pygame.K_RIGHT, pygame.K_d) else -1)) % len(CLASS_ORDER)
                self.app.audio.play("select", 0.5)
                return
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i, r in enumerate(self.rects):
                if r.collidepoint(e.pos):
                    if self.cls != i:
                        self.app.audio.play("select", 0.5)
                    self.cls = i
                    return
        self.nav_event(e)

    def draw(self, surf):
        a = self.app
        c0 = CLASSES[self.cur_id()]["col"]
        a.bg.draw(surf, c0)
        draw_text(surf, "ELIGE TU NAVE", 54, (255, 255, 255), W // 2, 50, "center")
        draw_text(surf, "FRAGMENTOS: %d" % a.save["frag"], 24, (120, 240, 255), W - 24, 22, "topright")
        for i, cid in enumerate(CLASS_ORDER):
            c = CLASSES[cid]
            locked = cid not in a.save["unlocked"]
            sel = i == self.cls
            col = (115, 115, 135) if locked else c["col"]
            r = self.rects[i].move(0, -10 if sel else 0)
            pygame.draw.rect(surf, cmul(col, 0.22 if sel else 0.10), r, border_radius=12)
            pygame.draw.rect(surf, cmul(col, (0.75 + 0.25 * math.sin(self.t * 8)) if sel else 0.5), r, 4 if sel else 2, border_radius=12)
            draw_ship(surf, cid, r.centerx, r.y + 80, self.t * 0.8, col, 30, self.t, 0.7 if sel else 0.2, not locked, 0.5 if locked else 1.0)
            draw_text(surf, c["name"], 34, (255, 255, 255) if not locked else (150, 150, 170), r.centerx, r.y + 152, "center")
            draw_text(surf, c["tag"], 22, col, r.centerx, r.y + 180, "center")
            y = r.y + 204
            for ln in wrap_text(c["desc"], 20, r.w - 28)[:3]:
                draw_text(surf, ln, 20, (200, 210, 235) if not locked else (130, 130, 150), r.centerx, y, "center", False)
                y += 21
            g = c["gun"]
            dps = g["dmg"] * g["count"] / g["rate"] * (1.35 if g["explode"] else 1.0)
            bars = (("VIDA", c["hp"] / 150.0), ("VELOCIDAD", c["spd"] / 400.0), ("FUEGO", dps / 100.0))
            for j, (lab, v) in enumerate(bars):
                by = r.y + 284 + j * 20
                draw_text(surf, lab, 16, (170, 185, 220), r.x + 14, by - 1, "topleft", False)
                draw_bar(surf, r.x + 104, by, r.w - 122, 11, v, col, border=None)
            draw_text(surf, "ARMA: %s" % g["name"], 20, (230, 235, 255) if not locked else (140, 140, 160), r.centerx, r.y + 350, "center", False)
            draw_text(surf, "ESPECIAL: %s" % SPECIALS[c["special"]][0], 18, col, r.centerx, r.y + 368, "center", False)
            if locked:
                draw_text(surf, "BLOQUEADA", 20, (255, 90, 110), r.x + 12, r.y + 10)
                draw_text(surf, "%d" % c["cost"], 22, (120, 240, 255), r.right - 34, r.y + 9, "topright")
                draw_icon(surf, "diamond", r.right - 20, r.y + 20, 8, (120, 240, 255))
        sp = SPECIALS[CLASSES[self.cur_id()]["special"]]
        draw_text(surf, "%s: %s" % (sp[0], sp[1]), 22, (255, 235, 150), W // 2, 492, "center")
        self.nav_draw(surf, self.t)


class Forge(Screen):
    def enter(self):
        a = self.app
        self.btns = []
        for i, m in enumerate(META):
            r = pygame.Rect(80 + (i % 3) * 380, 118 + (i // 3) * 168, 360, 150)
            self.btns.append(Btn(r, m["name"], (lambda k=i: self.buy(k)), col=m["col"]))
        self.btns.append(Btn((W // 2 - 100, 640, 200, 48), "VOLVER", self.back, col=(120, 140, 200), size=28))
        self.sel = 0

    def buy(self, i):
        a = self.app
        m = META[i]
        lv = a.save["meta"][m["id"]]
        if lv >= m["max"]:
            return
        cost = meta_cost(m, lv)
        if a.save["frag"] < cost:
            a.audio.play("hit", 0.6)
            return
        a.save["frag"] -= cost
        a.save["meta"][m["id"]] = lv + 1
        a.save["stats"]["buys"] += 1
        a.audio.play("buy", 0.8)
        if a.save["stats"]["buys"] >= 10:
            a.unlock("forjador")
        a.save_now()

    def event(self, e):
        if e.type == pygame.KEYDOWN:
            k = e.key
            n = len(self.btns)
            s = self.sel
            if k == pygame.K_ESCAPE:
                self.back()
            elif k in (pygame.K_LEFT, pygame.K_a):
                self.sel = (s - 1) % n
            elif k in (pygame.K_RIGHT, pygame.K_d):
                self.sel = (s + 1) % n
            elif k in (pygame.K_UP, pygame.K_w):
                self.sel = s - 3 if 3 <= s < 9 else (7 if s == 9 else s)
            elif k in (pygame.K_DOWN, pygame.K_s):
                self.sel = s + 3 if s < 6 else 9
            elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.nav_press(self.sel)
            return
        self.nav_event(e)

    def draw(self, surf):
        a = self.app
        a.bg.draw(surf, (255, 170, 70))
        draw_text(surf, "LA FORJA", 60, (255, 255, 255), W // 2, 46, "center")
        draw_text(surf, "Mejoras permanentes", 22, (190, 200, 230), W // 2, 84, "center")
        draw_text(surf, "FRAGMENTOS: %d" % a.save["frag"], 28, (120, 240, 255), W - 24, 22, "topright")
        for i, m in enumerate(META):
            r = self.btns[i].rect
            sel = i == self.sel
            lv = a.save["meta"][m["id"]]
            maxed = lv >= m["max"]
            cost = meta_cost(m, lv)
            can = (not maxed) and a.save["frag"] >= cost
            col = m["col"]
            pygame.draw.rect(surf, cmul(col, 0.22 if sel else 0.10), r, border_radius=10)
            pygame.draw.rect(surf, cmul(col, (0.8 + 0.2 * math.sin(self.t * 8)) if sel else 0.5), r, 3 if sel else 2, border_radius=10)
            pygame.draw.circle(surf, cmul(col, 0.2), (r.x + 52, r.y + 62), 36)
            pygame.draw.circle(surf, col, (r.x + 52, r.y + 62), 36, 2)
            draw_icon(surf, m["icon"], r.x + 52, r.y + 62, 20, col)
            draw_text(surf, m["name"], 26, (255, 255, 255), r.x + 104, r.y + 14)
            draw_text(surf, m["desc"], 20, (190, 205, 235), r.x + 104, r.y + 44, "topleft", False)
            pw = max(8, min(20, 220 // m["max"] - 3))
            for j in range(m["max"]):
                pygame.draw.rect(surf, col if j < lv else cmul(col, 0.25), (r.x + 104 + j * (pw + 3), r.y + 78, pw, 8))
            if maxed:
                draw_text(surf, "MÁXIMO", 26, (255, 225, 90), r.x + 104, r.y + 104)
            else:
                draw_text(surf, "COSTE %d" % cost, 26, (110, 255, 140) if can else (255, 100, 110), r.x + 104, r.y + 104)
        draw_btn(surf, self.btns[9], self.sel == 9, self.t)


class Achievements(Screen):
    def enter(self):
        self.btns = [Btn((W // 2 - 100, 656, 200, 46), "VOLVER", self.back, col=(120, 140, 200), size=28)]
        self.sel = 0

    def draw(self, surf):
        a = self.app
        a.bg.draw(surf, (255, 225, 90))
        draw_text(surf, "LOGROS", 60, (255, 255, 255), W // 2, 46, "center")
        draw_text(surf, "%d / %d desbloqueados" % (len(a.save["ach"]), len(ACH)), 22, (190, 200, 230), W // 2, 86, "center")
        for i, (aid, name, desc, rew) in enumerate(ACH):
            col_i = 0 if i < 8 else 1
            row = i if i < 8 else i - 8
            r = pygame.Rect(50 + col_i * 600, 118 + row * 66, 580, 58)
            got = aid in a.save["ach"]
            col = (255, 225, 90) if got else (100, 105, 130)
            pygame.draw.rect(surf, cmul(col, 0.16 if got else 0.08), r, border_radius=8)
            pygame.draw.rect(surf, cmul(col, 0.8 if got else 0.5), r, 2, border_radius=8)
            draw_icon(surf, "star", r.x + 32, r.centery, 16, col)
            draw_text(surf, name, 24, (255, 255, 255) if got else (150, 155, 180), r.x + 64, r.y + 7)
            draw_text(surf, desc, 19, (200, 210, 235) if got else (120, 125, 150), r.x + 64, r.y + 33, "topleft", False)
            draw_text(surf, "+%d" % rew, 22, (120, 240, 255) if got else (90, 110, 130), r.right - 14, r.centery, "midright")
        self.nav_draw(surf, self.t)


class Options(Screen):
    def enter(self):
        a = self.app
        o = a.opts
        self.confirm = False

        def vol(key):
            def f(d):
                o[key] = clamp(round(o[key] + 0.05 * d, 2), 0.0, 1.0)
                a.audio.volume_changed()
            return f

        def quality(d):
            o["quality"] = (int(clamp(o["quality"], 0, 3)) + d) % 4
            a.adapt = 1.0
            a.apply_quality()

        def force_gfx(d):
            o["force_gfx"] = not o["force_gfx"]
            a.adapt = 1.0
            a.apply_quality()

        def shake(d):
            o["shake"] = clamp(round(o["shake"] + 0.25 * d, 2), 0.0, 1.0)

        def flip(key):
            def f(d):
                o[key] = not o[key]
            return f

        def full(d):
            a.toggle_fullscreen()

        def wipe():
            if not self.confirm:
                self.confirm = True
            else:
                a.reset_save()
                self.confirm = False
                self.enter()

        yn = lambda v: "SÍ" if v else "NO"
        rows = [
            (lambda: "MÚSICA:  %d%%" % int(o["music"] * 100), vol("music")),
            (lambda: "EFECTOS:  %d%%" % int(o["sfx"] * 100), vol("sfx")),
            (lambda: "CALIDAD GRÁFICA:  %s" % ("BAJA", "MEDIA", "ALTA", "REALISTA")[int(clamp(o["quality"], 0, 3))], quality),
            (lambda: "FORZAR GRÁFICOS:  %s" % yn(o["force_gfx"]), force_gfx),
            (lambda: "SACUDIDA DE PANTALLA:  %d%%" % int(o["shake"] * 100), shake),
            (lambda: "NÚMEROS DE DAÑO:  %s" % yn(o["dmgnum"]), flip("dmgnum")),
            (lambda: "DISPARO AUTOMÁTICO:  %s" % yn(o["autofire"]), flip("autofire")),
            (lambda: "PANTALLA COMPLETA:  %s" % yn(o["fullscreen"]), full),
        ]
        self.btns = [Btn((W // 2 - 270, 112 + i * 54, 540, 46), lab, adj=fn, size=26) for i, (lab, fn) in enumerate(rows)]
        self.btns.append(Btn((W // 2 - 270, 112 + 8 * 54, 540, 46),
                             lambda: "¿SEGURO? PULSA DE NUEVO" if self.confirm else "BORRAR TODO EL PROGRESO",
                             wipe, col=(255, 90, 110), size=24))
        self.btns.append(Btn((W // 2 - 270, 112 + 9 * 54, 540, 46), "VOLVER", self.back, col=(120, 140, 200), size=28))
        self.sel = 0

    def draw(self, surf):
        a = self.app
        a.bg.draw(surf, (140, 160, 255))
        draw_text(surf, "OPCIONES", 60, (255, 255, 255), W // 2, 52, "center")
        self.nav_draw(surf, self.t)
        draw_text(surf, "Izquierda / derecha o clic en los lados para cambiar valores", 20, (150, 165, 205), W // 2, H - 22, "center")


class HowTo(Screen):
    def enter(self):
        self.btns = [Btn((W // 2 - 100, 660, 200, 46), "VOLVER", self.back, col=(120, 140, 200), size=28)]
        self.sel = 0

    def draw(self, surf):
        a = self.app
        a.bg.draw(surf, (90, 255, 170))
        draw_text(surf, "CÓMO JUGAR", 56, (255, 255, 255), W // 2, 44, "center")
        left = [("WASD / FLECHAS", "mover"), ("RATÓN", "apuntar"), ("CLIC IZQ. / J", "disparar"),
                ("ESPACIO / SHIFT", "dash (invulnerable un instante)"), ("E / Q / CLIC DER.", "habilidad especial"),
                ("F", "disparo automático"), ("P / ESC", "pausa"), ("F3 / F11 / F12", "FPS / pantalla completa / captura")]
        draw_panel(surf, (40, 90, 600, 330), 200, (90, 255, 170))
        draw_text(surf, "CONTROLES", 30, (90, 255, 170), 60, 102)
        y = 146
        for k, v in left:
            draw_text(surf, k, 22, (255, 235, 150), 62, y)
            draw_text(surf, v, 22, (210, 220, 245), 300, y, "topleft", False)
            y += 33
        right = ["Sobrevive 100 s en cada sector y derrota al jefe.",
                 "Recoge gemas para subir de nivel y elegir mejoras.",
                 "Combina módulos y mejoras para lograr EVOLUCIONES.",
                 "Los círculos y rayos rojos avisan antes de dañar.",
                 "Los élites dorados sueltan cofres (mejora gratis).",
                 "Mata rápido para subir el multiplicador de combo.",
                 "Los fragmentos se gastan en La Forja (permanente)."]
        draw_panel(surf, (660, 90, 580, 330), 200, (255, 180, 90))
        draw_text(surf, "CONSEJOS", 30, (255, 180, 90), 680, 102)
        y = 146
        for ln in right:
            for sub in wrap_text(ln, 22, 540):
                draw_text(surf, sub, 22, (215, 225, 245), 682, y, "topleft", False)
                y += 29
            y += 6
        draw_panel(surf, (40, 440, 1200, 200), 200, (120, 200, 255))
        draw_text(surf, "OBJETOS QUE SUELTAN LOS ENEMIGOS", 28, (120, 200, 255), 60, 452)
        legend = [("heart", "Corazón: cura 30% de vida"), ("magnet", "Imán: atrae todas las gemas"),
                  ("bomb", "Bomba: onda destructiva"), ("shield", "Escudo: 8 s de inmunidad"),
                  ("double", "Doble daño: 12 s"), ("freeze", "Reloj: congela el tiempo"),
                  ("chest", "Cofre: mejora gratis"), ("frag", "Fragmento: moneda de La Forja")]
        for i, (k, txt) in enumerate(legend):
            x = 70 + (i % 2) * 590
            y = 506 + (i // 2) * 32
            pygame.draw.circle(surf, cmul(DROP_COL[k], 0.25), (x + 14, y + 11), 14)
            pygame.draw.circle(surf, DROP_COL[k], (x + 14, y + 11), 14, 2)
            draw_icon(surf, DROP_ICON[k], x + 14, y + 11, 8, DROP_COL[k])
            draw_text(surf, txt, 22, (215, 225, 245), x + 40, y, "topleft", False)
        self.nav_draw(surf, self.t)


# =====================================================================
#  14. APLICACION
# =====================================================================
class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("ABISMO NEÓN")
        self.save = load_save()
        self.opts = self.save["opts"]
        flags = pygame.SCALED | pygame.RESIZABLE
        if self.opts["fullscreen"]:
            flags |= pygame.FULLSCREEN
        try:
            self.screen = pygame.display.set_mode((W, H), flags, vsync=1)
        except Exception:
            try:
                self.screen = pygame.display.set_mode((W, H), flags)
            except Exception:
                self.screen = pygame.display.set_mode((W, H))
        pygame.mouse.set_visible(False)
        self.audio = Audio(self.opts)
        self.adapt = 1.0
        self.fxk = 1.0
        self.capk = 1.0
        self.apply_quality()
        self.vignette = make_vignette()
        self.show_fps = False
        self.fps = 60
        self.toasts = []
        self.bg = MenuBG()
        self.screens = {"menu": MainMenu(self), "select": ClassSelect(self), "forge": Forge(self),
                        "ach": Achievements(self), "options": Options(self), "help": HowTo(self)}
        self.run = None
        self.cur = None
        self.fade = 1.0
        self.fade_dir = -1
        self.fade_fn = None
        self.fade_surf = pygame.Surface((W, H))
        self.fade_surf.fill((0, 0, 0))
        self.running = True
        self.t = 0.0
        self.perf_acc = 0.0
        self.perf_n = 0
        self.inp = Inp()
        self._switch("menu")

    # ------------------------------------------------------------------
    def apply_quality(self):
        global GFX_HI
        # indice acotado: la tabla de calidades solo tiene 4 entradas
        q = int(clamp(self.opts["quality"], 0, 3))
        # FORZAR GRÁFICOS: se ignoran las reducciones automaticas de la calidad
        k = 1.0 if self.opts["force_gfx"] else self.adapt
        self.fxk = (0.45, 0.8, 1.0, 1.75)[q] * k
        self.capk = (0.6, 0.85, 1.0, 1.3)[q] * (0.55 + 0.45 * k)
        hi = q >= 3
        if hi != GFX_HI:
            GFX_HI = hi
            _glows.clear()
        self.bloom = hi and k > 0.55

    def glow_lvl(self):
        q = int(clamp(self.opts["quality"], 0, 3))
        if self.opts["force_gfx"]:
            return q
        return q if self.adapt > 0.6 else max(0, q - 1)

    def save_now(self):
        save_game(self.save)

    def reset_save(self):
        self.save = json.loads(json.dumps(DEFAULT_SAVE))
        self.opts = self.save["opts"]
        self.audio.opts = self.opts
        self.save_now()

    def unlock(self, aid):
        if aid in self.save["ach"]:
            return
        a = ACH_BY_ID.get(aid)
        if a is None:
            return
        self.save["ach"].append(aid)
        self.save["frag"] += a[3]
        self.toasts.append([a[1], a[2], a[3], 0.0])
        self.audio.play("win", 0.5, 0.2)
        self.save_now()

    def toggle_fullscreen(self):
        try:
            res = pygame.display.toggle_fullscreen()
        except Exception as e:
            print("No se pudo alternar la pantalla completa: %s" % e)
            return
        # solo se cambia el estado del menu si el cambio de modo fue real
        if res == -1:
            print("No se pudo alternar la pantalla completa (pygame devolvio -1)")
            return
        self.opts["fullscreen"] = not self.opts["fullscreen"]

    def screenshot(self):
        try:
            name = "captura_%s.png" % time.strftime("%Y%m%d_%H%M%S")
            pygame.image.save(self.screen, os.path.join(os.path.dirname(SAVE_FILE), name))
        except Exception:
            pass

    def quit(self):
        self.running = False

    # ------------------------------------------------------------------
    def transition(self, fn):
        if self.fade_fn is None:
            self.fade_fn = fn
            self.fade_dir = 1

    def goto(self, name):
        self.transition(lambda: self._switch(name))

    def go_select(self):
        self.goto("select")

    def to_menu(self):
        self.goto("menu")

    def _switch(self, name):
        self.run = None
        self.cur = self.screens[name]
        self.cur.enter()
        self.audio.set_music("menu")

    def start_run(self, cid, diff):
        self.transition(lambda: self._start_run(cid, diff))

    def _start_run(self, cid, diff):
        self.opts["last"] = cid
        self.opts["diff"] = diff
        self.save_now()
        self.cur = None
        self.run = Run(self, cid, diff)

    # ------------------------------------------------------------------
    def handle(self, e):
        if e.type == pygame.QUIT:
            self.quit()
            return
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_F11:
                self.toggle_fullscreen()
                return
            if e.key == pygame.K_F3:
                self.show_fps = not self.show_fps
                return
            if e.key == pygame.K_F12:
                self.screenshot()
                return
            if DEBUG and self.run is not None and self.run.mode == "play":
                self.debug_key(e.key)
        if e.type == getattr(pygame, "WINDOWFOCUSLOST", -1) and self.run is not None and self.run.mode == "play":
            self.run.open_pause()
        if self.fade_dir != 0 and self.fade > 0.3:
            return
        if self.run is not None:
            self.run.handle_event(e)
        elif self.cur is not None:
            self.cur.event(e)

    def debug_key(self, k):
        r = self.run
        p = r.p
        if k == pygame.K_F5:
            r.pending += 1
        elif k == pygame.K_F6:
            r.stage_t = r.boss_t - 0.5
        elif k == pygame.K_F10:
            r.start_stage(5)
        elif k == pygame.K_F7 and r.boss is not None:
            r.damage_boss(r.boss.hp + 1)
        elif k == pygame.K_F8:
            p.special = 100.0
        elif k == pygame.K_F9:
            for iid in ("orbitales", "dron", "rayo", "minas", "misiles", "aura", "haz", "escudo"):
                if p.count_kind("m") < 5 and ITEMS[iid]["kind"] == "m" or p.L(iid):
                    p.items[iid] = min(ITEMS[iid]["max"], p.L(iid) + 1)
            p.recalc()

    def make_input(self):
        k = pygame.key.get_pressed()
        i = self.inp
        i.mx = float((k[pygame.K_d] or k[pygame.K_RIGHT]) - (k[pygame.K_a] or k[pygame.K_LEFT]))
        i.my = float((k[pygame.K_s] or k[pygame.K_DOWN]) - (k[pygame.K_w] or k[pygame.K_UP]))
        i.sx, i.sy = pygame.mouse.get_pos()
        i.fire = bool(pygame.mouse.get_pressed()[0] or k[pygame.K_j])
        return i

    def update(self, dt):
        self.t += dt
        self.audio.update()
        if self.fade_dir != 0:
            self.fade += self.fade_dir * dt * 4.0
            if self.fade_dir > 0 and self.fade >= 1.0:
                self.fade = 1.0
                fn = self.fade_fn
                self.fade_fn = None
                if fn:
                    fn()
                self.fade_dir = -1
            elif self.fade_dir < 0 and self.fade <= 0.0:
                self.fade = 0.0
                self.fade_dir = 0
        for t in self.toasts:
            t[3] += dt
        self.toasts = [t for t in self.toasts if t[3] < 4.0]
        if self.run is not None:
            self.run.update(dt, self.make_input())
        elif self.cur is not None:
            self.bg.update(dt)
            self.cur.update(dt)

    def draw(self):
        s = self.screen
        if self.run is not None:
            self.run.draw(s)
        elif self.cur is not None:
            self.cur.draw(s)
            draw_cursor(s, *pygame.mouse.get_pos())
        y = 14
        for name, desc, rew, t in self.toasts[:3]:
            k = min(1.0, t / 0.35) * min(1.0, (4.0 - t) / 0.4)
            r = pygame.Rect(W // 2 - 240, int(y - 70 * (1 - k)), 480, 62)
            pygame.draw.rect(s, (24, 20, 6), r, border_radius=8)
            pygame.draw.rect(s, (255, 225, 90), r, 2, border_radius=8)
            draw_icon(s, "star", r.x + 34, r.centery, 17, (255, 225, 90))
            draw_text(s, "LOGRO DESBLOQUEADO", 18, (255, 225, 90), r.x + 66, r.y + 6, "topleft", False)
            draw_text(s, name, 26, (255, 255, 255), r.x + 66, r.y + 26)
            draw_text(s, "+%d" % rew, 24, (120, 240, 255), r.right - 14, r.centery, "midright")
            y += 70
        if self.fade > 0.0:
            self.fade_surf.set_alpha(int(255 * min(1.0, self.fade)))
            s.blit(self.fade_surf, (0, 0))
        if self.show_fps and self.run is None:
            draw_text(s, "%d FPS" % self.fps, 20, (150, 255, 150), W - 12, 8, "topright")

    def perf(self, dt):
        self.perf_acc += dt
        self.perf_n += 1
        if self.perf_acc >= 2.0:
            avg = self.perf_acc / self.perf_n
            self.fps = int(self.perf_n / self.perf_acc)
            if self.run is not None and self.run.mode == "play":
                if self.opts["force_gfx"]:
                    # modo realista forzado: el rendimiento nunca recorta el glow ni el bloom
                    if self.adapt != 1.0:
                        self.adapt = 1.0
                        self.apply_quality()
                elif avg > 0.0225 and self.adapt > 0.35:
                    self.adapt = max(0.35, self.adapt - 0.15)
                    self.apply_quality()
                elif avg < 0.0175 and self.adapt < 1.0:
                    self.adapt = min(1.0, self.adapt + 0.05)
                    self.apply_quality()
            self.perf_acc = 0.0
            self.perf_n = 0

    def loop(self):
        clock = pygame.time.Clock()
        while self.running:
            dt = min(clock.tick(FPS) / 1000.0, 0.05)
            for e in pygame.event.get():
                self.handle(e)
            self.update(dt)
            self.draw()
            pygame.display.flip()
            self.perf(dt)
        self.save_now()
        pygame.quit()


def main():
    try:
        App().loop()
    except Exception:
        import traceback
        try:
            with open(os.path.join(os.path.dirname(SAVE_FILE), "abismo_neon_error.log"), "w", encoding="utf-8") as f:
                f.write(traceback.format_exc())
        except Exception:
            pass
        pygame.quit()
        raise


if __name__ == "__main__":
    main()