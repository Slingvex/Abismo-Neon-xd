#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera icon.ico (y icon.png) para ABISMO NEON dibujando la nave con pygame,
sin imágenes externas. Uso:  python make_icon.py
"""
import io
import os
import random
import struct

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

S = 1024                      # lienzo maestro (luego se reduce: antialiasing)
CYAN = (70, 205, 255)
CYAN_HI = (185, 245, 255)
MAGENTA = (255, 90, 235)
VOID = (6, 8, 20)
SIZES = (16, 24, 32, 48, 64, 128, 256)

pygame.init()


def radial_background(size, inner, outer, power=1.6):
    """Degradado radial horneado en pequeño y escalado (rápido y suave)."""
    n = 64
    low = pygame.Surface((n, n))
    c = n / 2.0
    for y in range(n):
        for x in range(n):
            d = min(1.0, (((x - c + 0.5) ** 2 + (y - c + 0.5) ** 2) ** 0.5) / c)
            k = d ** power
            low.set_at((x, y), (
                int(inner[0] + (outer[0] - inner[0]) * k),
                int(inner[1] + (outer[1] - inner[1]) * k),
                int(inner[2] + (outer[2] - inner[2]) * k),
            ))
    return pygame.transform.smoothscale(low, (size, size))


def soft_disc(radius, color, rings=18):
    r = max(4, int(radius))
    s = pygame.Surface((r * 2, r * 2))
    s.fill((0, 0, 0))
    for i in range(rings, 0, -1):
        f = i / float(rings)
        k = (1.0 - f) ** 2.4
        pygame.draw.circle(s, (int(color[0] * k), int(color[1] * k), int(color[2] * k)), (r, r), max(1, int(r * f)))
    return s


def glow(surf, color, amount, div=12):
    """Copia desenfocada de surf, teñida y sumada (bloom)."""
    w, h = surf.get_size()
    small = pygame.transform.smoothscale(surf, (max(2, w // div), max(2, h // div)))
    back = pygame.transform.smoothscale(small, (w, h))
    k = int(amount * 255)
    back.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
    surf.blit(back, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


def build_master():
    icon = pygame.Surface((S, S), pygame.SRCALPHA)
    icon.blit(radial_background(S, (16, 22, 52), (3, 4, 12), 1.5), (0, 0))

    # nebulosa magenta/violeta tenue detrás de la nave
    neb = pygame.Surface((S, S), pygame.SRCALPHA)
    g = random.Random(7)
    for _ in range(5):
        rad = int(S * g.uniform(0.22, 0.38))
        blob = soft_disc(rad, (int(58 * g.uniform(0.7, 1.3)), int(26 * g.uniform(0.7, 1.3)),
                               int(92 * g.uniform(0.7, 1.3))))
        bx = int(S * 0.5 + g.uniform(-S * 0.16, S * 0.16)) - rad
        by = int(S * 0.46 + g.uniform(-S * 0.16, S * 0.16)) - rad
        neb.blit(blob, (bx, by), special_flags=pygame.BLEND_RGB_ADD)
    icon.blit(neb, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    # estrellas
    stars = pygame.Surface((S, S), pygame.SRCALPHA)
    for _ in range(150):
        x = int(g.uniform(0, S))
        y = int(g.uniform(0, S))
        b = int(g.uniform(90, 255))
        r = 1 if g.random() < 0.80 else 2
        pygame.draw.circle(stars, (b, b, min(255, int(b * 1.05))), (x, y), r)
    icon.blit(stars, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    # ---- nave ----
    cx, cy = S * 0.5, S * 0.5
    ship = pygame.Surface((S, S), pygame.SRCALPHA)
    pts = [
        (cx,                cy - 0.335 * S),   # proa
        (cx + 0.145 * S,    cy - 0.020 * S),   # hombro derecho
        (cx + 0.320 * S,    cy + 0.215 * S),   # punta ala derecha
        (cx + 0.105 * S,    cy + 0.130 * S),   # muesca derecha
        (cx,                cy + 0.205 * S),   # cola central
        (cx - 0.105 * S,    cy + 0.130 * S),
        (cx - 0.320 * S,    cy + 0.215 * S),
        (cx - 0.145 * S,    cy - 0.020 * S),
    ]
    # llama del motor
    flame = [
        (cx - 0.058 * S, cy + 0.150 * S),
        (cx + 0.058 * S, cy + 0.150 * S),
        (cx,             cy + 0.395 * S),
    ]
    pygame.draw.polygon(ship, (255, 170, 80), flame)
    pygame.draw.polygon(ship, (255, 240, 190), [
        (cx - 0.028 * S, cy + 0.155 * S),
        (cx + 0.028 * S, cy + 0.155 * S),
        (cx,             cy + 0.300 * S),
    ])

    # halo de la nave
    halo = pygame.Surface((S, S), pygame.SRCALPHA)
    pygame.draw.polygon(halo, CYAN, pts)
    ship_halo = halo.copy()
    glow(ship_halo, CYAN, 1.0, 10)
    icon.blit(ship_halo, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    # cuerpo
    pygame.draw.polygon(ship, (18, 40, 66), pts)
    pygame.draw.polygon(ship, CYAN, pts, 11)
    inner = [(cx + (x - cx) * 0.62, cy + (y - cy) * 0.62) for x, y in pts]
    pygame.draw.polygon(ship, (14, 30, 52), inner)
    pygame.draw.polygon(ship, (110, 225, 255), inner, 6)

    # cabina
    pygame.draw.polygon(ship, CYAN_HI, [
        (cx,             cy - 0.190 * S),
        (cx + 0.050 * S, cy - 0.045 * S),
        (cx - 0.050 * S, cy - 0.045 * S),
    ])
    pygame.draw.circle(ship, (255, 255, 255), (int(cx), int(cy - 0.115 * S)), int(0.017 * S))

    # núcleo magenta bajo la cabina
    pygame.draw.circle(ship, MAGENTA, (int(cx), int(cy + 0.070 * S)), int(0.030 * S))
    pygame.draw.circle(ship, (255, 210, 250), (int(cx), int(cy + 0.070 * S)), int(0.013 * S))

    icon.blit(ship, (0, 0))

    # brillo aditivo de la nave (solo la parte luminosa)
    core = pygame.Surface((S, S), pygame.SRCALPHA)
    pygame.draw.polygon(core, CYAN, pts, 11)
    glow(core, CYAN, 0.5, 8)
    icon.blit(core, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    return icon


def png_bytes(surf):
    buf = io.BytesIO()
    pygame.image.save(surf, buf, "icon.png")
    return buf.getvalue()


def main():
    master = build_master()
    frames = []
    for n in SIZES:
        small = pygame.transform.smoothscale(master, (n, n)) if n != S else master
        frames.append((n, png_bytes(small)))

    # el PNG grande también sirve de previsualización / retrato del repo
    with open("icon.png", "wb") as f:
        f.write(frames[-1][1])

    # contenedor ICO con entradas PNG (soportado por Windows Vista+)
    head = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries, blobs = b"", b""
    for n, data in frames:
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    with open("icon.ico", "wb") as f:
        f.write(head + entries + blobs)

    pygame.quit()
    print("OK: icon.ico (%d tamaños: %s) e icon.png" % (len(SIZES), ", ".join(str(n) for n in SIZES)))


if __name__ == "__main__":
    main()
