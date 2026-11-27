# ABISMO NEON

Roguelite twin-stick de disparos, hecho en **Python + pygame**. Sin imágenes, sin sonidos y
sin archivos externos: **todo el arte se dibuja por código y toda la música se sintetiza en
tiempo real**, en un único archivo de ~6.000 líneas.

Sobrevive a oleadas de enemigos, sube de nivel eligiendo cartas de mejora, derrota a los
jefes de cada sector y llega hasta **OMEGA**, el último latido del universo.

![Python](https://img.shields.io/badge/Python-3.8%2B-blue)
![pygame](https://img.shields.io/badge/pygame-2.x-green)
![Licencia](https://img.shields.io/badge/licencia-MIT-yellow)

---

## Ejecutar

### Opción 1 — Ejecutable (Windows, sin instalar nada)

Descarga o clona el repositorio y ejecuta:

```
dist\Abismo neon.exe
```

También puedes mover el `.exe` a donde quieras (Escritorio, USB...): es un archivo único y
autocontenido, no necesita Python instalado.

### Opción 2 — Desde el código fuente

```bash
pip install pygame
python "Abismo neon.py"
```

Modo de pruebas (trucos de teclado):

```bash
python "Abismo neon.py" --debug
```

---

## Controles

| Acción | Tecla |
| --- | --- |
| Mover | `WASD` o flechas |
| Apuntar | Ratón |
| Disparar | Clic izquierdo o `J` |
| Disparo automático | `F` |
| Dash (invulnerable un instante) | `Espacio` o `Shift` |
| Habilidad especial | `E`, `Q` o clic derecho |
| Pausa | `P` o `Esc` |
| Pantalla completa | `F11` |
| FPS | `F3` |
| Captura de pantalla | `F12` |

Teclas de depuración con `--debug`: `F5` mejora gratis · `F6` llamar al jefe · `F7` matar al
jefe · `F8` especial listo · `F9` subir módulos · `F10` saltar al Sector Nébula.

---

## Contenido

**5 naves** desbloqueables en la Forja:

- **VANGUARDIA** — equilibrada, fuego rápido y fiable.
- **FANTASMA** — frágil y veloz, con riel perforante y críticos altos.
- **ESPEJISMO** — escopeta de plasma, devastadora de cerca.
- **ARTILLERO** — tanque lento con obuses explosivos.
- **SINGULAR** — orbes teledirigidos y agujero negro.

**7 sectores** con estética, paleta y pista musical propias: Sector Alfa, Beta, Gamma, Delta,
El Abismo, Sector Nébula y El Vacío Cósmico, cada uno con su jefe (7 jefes, el último OMEGA
con 5 fases).

**Progresión**:

- ~30 cartas de mejora entre pasivas, armas, módulos (satélites, drones, rayos, minas,
  misiles, aura, haces, escudo) y **evoluciones** que transforman un módulo en algo nuevo.
- **Forja** con mejoras permanentes compradas con fragmentos entre partidas.
- **Logros** que dan fragmentos extra.
- **Director IA**: mide tu nivel de amenaza cada 15 segundos y responde con eventos como
  *La Muralla*.
- 3 dificultades (Normal, Difícil, Pesadilla) y tabla de récords.

**Técnico**: fondo parallax con nebulosas horneadas por código, glows aditivos, bloom,
calidad gráfica adaptativa según FPS, audio 100% procedural (efectos y 11 pistas generadas
en un hilo aparte) y guardado JSON con fusión segura de valores por defecto.

---

## Guardado

La partida se guarda fuera de la carpeta del juego:

```
%LOCALAPPDATA%\AbismoNeon\abismo_neon_save.json
```

Si algo falla al arrancar, el error completo se escribe en
`%LOCALAPPDATA%\AbismoNeon\abismo_neon_error.log`.

---

## Compilar tu propio ejecutable

El repositorio incluye `Abismo neon.spec`, así que basta con:

```bash
pip install pygame pyinstaller
pyinstaller --noconfirm "Abismo neon.spec"
```

El resultado aparece en `dist/Abismo neon.exe` (un solo archivo, sin consola).

---

## Licencia

Distribuido bajo licencia **MIT**. Consulta [LICENSE](LICENSE).

---
---

# ABISMO NEON (English)

A twin-stick roguelite shooter made with **Python + pygame**. No images, no sound files and
no external assets: **all the art is drawn by code and all the music is synthesized in real
time**, in a single ~6,000-line file.

Survive endless waves, level up by picking upgrade cards, defeat each sector's boss and
reach **OMEGA**, the universe's last heartbeat.

---

## Run it

### Option 1 — Prebuilt executable (Windows, nothing to install)

Clone or download the repository and run:

```
dist\Abismo neon.exe
```

You can also move the `.exe` anywhere (Desktop, USB stick...): it is a single,
self-contained file and does not need Python installed.

### Option 2 — From source

```bash
pip install pygame
python "Abismo neon.py"
```

Debug mode (keyboard cheats):

```bash
python "Abismo neon.py" --debug
```

---

## Controls

| Action | Key |
| --- | --- |
| Move | `WASD` or arrow keys |
| Aim | Mouse |
| Shoot | Left click or `J` |
| Auto-fire | `F` |
| Dash (brief invulnerability) | `Space` or `Shift` |
| Special ability | `E`, `Q` or right click |
| Pause | `P` or `Esc` |
| Fullscreen | `F11` |
| FPS counter | `F3` |
| Screenshot | `F12` |

Debug keys with `--debug`: `F5` free upgrade · `F6` summon boss · `F7` kill boss ·
`F8` special ready · `F9` level up modules · `F10` jump to the Nebula Sector.

---

## Content

**5 ships** unlocked in the Forge:

- **VANGUARD** — balanced, fast and reliable fire.
- **PHANTOM** — fragile and fast, with a piercing rail and high crit chance.
- **MIRAGE** — plasma shotgun, devastating up close.
- **GUNNER** — slow tank with explosive shells.
- **SINGULAR** — homing orbs and a black hole.

**7 sectors**, each with its own look, palette and soundtrack: Alpha, Beta, Gamma, Delta,
The Abyss, Nebula Sector and Cosmic Void, each with a boss (7 bosses; the last one, OMEGA,
has 5 phases).

**Progression**:

- ~30 upgrade cards across passives, weapons, modules (satellites, drones, chain lightning,
  mines, missiles, aura, beams, shield) and **evolutions** that transform a module into
  something new.
- A **Forge** with permanent upgrades bought with shards between runs.
- **Achievements** that grant extra shards.
- An **AI director** that measures your threat level every 15 seconds and answers with
  events such as *The Wall*.
- 3 difficulties (Normal, Hard, Nightmare) and a records table.

**Under the hood**: parallax background with code-baked nebulae, additive glows, bloom,
adaptive graphics quality based on FPS, fully procedural audio (sound effects plus 11
tracks generated on a background thread) and JSON saving with safe default merging.

---

## Save data

The game saves outside its own folder:

```
%LOCALAPPDATA%\AbismoNeon\abismo_neon_save.json
```

If anything fails on startup, the full error is written to
`%LOCALAPPDATA%\AbismoNeon\abismo_neon_error.log`.

---

## Build your own executable

The repository includes `Abismo neon.spec`, so all you need is:

```bash
pip install pygame pyinstaller
pyinstaller --noconfirm "Abismo neon.spec"
```

The result is `dist/Abismo neon.exe` (a single file, no console).

---

## License

Released under the **MIT** license. See [LICENSE](LICENSE).
