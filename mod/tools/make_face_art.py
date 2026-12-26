#!/usr/bin/env python3
"""Build the face's images from the original plugin's artwork.

    python3 tools/make_face_art.py <kurisu-amps checkout>

The original draws its knobs, switches and lights in code (PluginEditor.cpp); the same
shapes, colours and proportions are drawn here as SVG and rendered with headless Chrome.
Needs: pip install pillow numpy playwright, and Google Chrome.
"""
import io, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'bundle', 'kurisu.lv2', 'modgui')
SCALE = 1.25                    # image pixels per face pixel for the photographic art
KNOB = 160                      # body image size; the knob's own radius is 72 of its 80
BG, BOARD, MUTED = (0x17, 0x14, 0x10), (0x0d, 0x0a, 0x07), (0xa6, 0x8f, 0x76)
SURFACE_HI = (0x33, 0x27, 0x1b)

GRILLE, GAP, PANEL = 180, 12, 135              # heights of the two plate pieces and the gap between them
PLATE_W = 1072
PEDALS = [('boost', 170), ('comp', 258), ('chorus', 170), ('delay', 208), ('reverb', 214)]
PEDAL_X, PEDAL_Y, PEDAL_H, PEDAL_GAP = 8, 8, 290, 8     # inside the 1084 x 298 board


def art(path, size=None):
    im = Image.open(path).convert('RGBA')
    return im.resize(size, Image.LANCZOS) if size else im


def px(v):
    return int(round(v * SCALE))


def plate(res, name):
    """Grille and panel as the original lays them out: the panel squeezed, the badge on top."""
    src = Image.open(os.path.join(res, name[0])).convert('RGB')
    split = round(src.height * 391 / 768)
    out = Image.new('RGB', (px(PLATE_W), px(GRILLE + GAP + PANEL)), BG)
    grille = src.crop((0, 0, src.width, split)).resize((px(PLATE_W), px(GRILLE)), Image.LANCZOS)
    panel = src.crop((0, split, src.width, src.height)).resize((px(PLATE_W), px(PANEL)), Image.LANCZOS)
    kx, ky = PLATE_W / src.width, GRILLE / split
    badge = art(os.path.join(res, name[1]), (px(452 * kx), px(264 * ky)))
    grille.paste(badge, (px(898 * kx), px(58 * ky)), badge)
    out.paste(grille, (0, 0))
    out.paste(panel, (0, px(GRILLE + GAP)))
    line = Image.new('RGBA', out.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(line)
    for y, h, r in ((0, GRILLE, 6), (GRILLE + GAP, PANEL, 10)):
        d.rounded_rectangle((0, px(y), px(PLATE_W) - 1, px(y + h) - 1), px(r), outline=MUTED + (89,), width=px(1))
    return Image.alpha_composite(out.convert('RGBA'), line).convert('RGB')


def tint(im, lit):
    """The original's two versions of each pedal: brightened when on, greyed and dark when off."""
    a = np.asarray(im).astype(np.float32)
    rgb, alpha = a[..., :3], a[..., 3:]
    lum = (rgb @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
    rgb = (lum + (rgb - lum) * 1.08) * 1.28 if lit else (rgb + (lum - rgb) * 0.45) / 1.55
    return Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), alpha], -1).astype(np.uint8), 'RGBA')


def board(res, lit):
    out = Image.new('RGBA', (px(1084), px(298)), BOARD + (255,))
    x = PEDAL_X
    for name, w in PEDALS:
        src = art(os.path.join(res, 'pedal-%s.png' % name))
        k = min(w / src.width, PEDAL_H / src.height)
        dw, dh = round(src.width * k), round(src.height * k)
        left, top = x + (w - dw) // 2, PEDAL_Y + PEDAL_H - dh
        shadow = Image.new('RGBA', out.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle((px(left - 2), px(top + 3), px(left + dw + 2), px(top + dh + 7)), px(12), fill=(0, 0, 0, 115))
        out = Image.alpha_composite(out, shadow)
        pedal = tint(src.resize((px(dw), px(dh)), Image.LANCZOS), lit)
        # The original paints its shadow at 45 % and the pedal inherits that opacity: its moody look.
        pedal.putalpha(pedal.getchannel('A').point(lambda v: round(v * 0.45)))
        out.alpha_composite(pedal, (px(left), px(top)))
        print('  %-6s %dx%d at board (%d, %d)' % (name, dw, dh, left, top) if lit else '', end='\n' if lit else '')
        x += w + PEDAL_GAP
    return out.convert('RGB')


# ---- controls drawn in code by the original -------------------------------------------------

def rgb(c, alpha=1.0):
    return 'rgba(%d,%d,%d,%.3f)' % (*c, alpha)


def brighter(c, a):
    return tuple(round(255 - (255 - v) / (1 + a)) for v in c)


def darker(c, a):
    return tuple(round(v / (1 + a)) for v in c)


def svg(w, h, body, defs=''):
    return '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%d" height="%d"><defs>%s</defs>%s</svg>' % (w, h, defs, body)


def knob_layers(sprite_uri):
    c, R = KNOB / 2, KNOB * 0.45
    u = R / 37.0                                                    # one of the original's pixels at this size
    shadow = ''.join('<ellipse cx="%g" cy="%g" rx="%g" ry="%g" fill="rgba(0,0,0,%g)"/>'
                     % (c, c + (2 + i * 0.6) * u, R + i * u, R + i * u, 0.08 * (4 - i) / 3 + 0.03) for i in (3, 2, 1))
    half = R * 1.015
    body = svg(KNOB, KNOB, shadow + '<image x="%g" y="%g" width="%g" height="%g" xlink:href="%s"/>' % (c - half, c - half, 2 * half, 2 * half, sprite_uri))
    pts = [(c - 0.30 * R, c + 0.10 * R), (c - 0.09 * R, c - 0.98 * R), (c + 0.09 * R, c - 0.98 * R), (c + 0.30 * R, c + 0.10 * R)]
    poly = lambda dx, dy: ' '.join('%g,%g' % (x + dx, y + dy) for x, y in pts)
    fin = svg(KNOB, KNOB,
              '<polygon points="%s" fill="rgba(0,0,0,.35)"/>' % poly(1.4 * u, 2 * u)
              + '<polygon points="%s" fill="url(#g)" stroke="%s" stroke-width="%g"/>' % (poly(0, 0), rgb(MUTED, 0.85), 0.9 * u)
              + '<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="rgba(245,240,232,.4)" stroke-width="%g" stroke-linecap="round"/>'
              % (c - 0.285 * R, c + 0.09 * R, c - 0.085 * R, c - 0.96 * R, 1.2 * u)
              + '<rect x="%g" y="%g" width="%g" height="%g" fill="#f5f0e8"/>' % (c - 1.7 * u, c - 0.97 * R, 3.4 * u, 0.36 * R),
              '<linearGradient id="g" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="%g" y2="%g"><stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient>'
              % (c - R, c + 0.3 * R, rgb(brighter(SURFACE_HI, 0.75)), rgb(darker(SURFACE_HI, 0.45))))
    h = 0.55 * R
    hub = svg(KNOB, KNOB,
              '<circle cx="%g" cy="%g" r="%g" fill="url(#h)" stroke="%s" stroke-width="%g"/>' % (c, c, h, rgb(MUTED, 0.55), 0.9 * u)
              + '<circle cx="%g" cy="%g" r="%g" fill="rgba(245,240,232,.3)"/>' % (c - 0.0725 * R, c - 0.1025 * R, 0.0275 * R),
              '<radialGradient id="h" gradientUnits="userSpaceOnUse" cx="%g" cy="%g" r="%g"><stop offset="0" stop-color="%s"/><stop offset="1" stop-color="#0d0a07"/></radialGradient>'
              % (c - 0.4 * h, c - 0.4 * h, h * np.hypot(0.7, 1.2), rgb(brighter(SURFACE_HI, 0.30))))
    return body, fin, hub


def led(cx, y, state):
    """A 26 x 10 window with its bezel; lit ones spill a halo."""
    s = '<rect x="%g" y="%g" width="30" height="14" rx="3" fill="#0a0705" stroke="%s" stroke-width=".75"/>' % (cx - 15, y - 2, rgb(MUTED, 0.35))
    x = cx - 12
    if state == 'off':
        return s + '<rect x="%g" y="%g" width="24" height="8" rx="2" fill="#471009"/><rect x="%g" y="%g" width="20" height="1" fill="rgba(0,0,0,.35)"/>' % (x, y + 1, x + 2, y + 2)
    halo = '#2eff6a' if state == 'green' else '#ff3524'
    fleck = '#d2ffc2' if state == 'green' else '#ffd9c2'
    return (s + '<rect x="%g" y="%g" width="44" height="23" rx="7" fill="%s" fill-opacity=".13"/>' % (cx - 22, y - 6.5, halo)
            + '<rect x="%g" y="%g" width="36" height="18" rx="5" fill="%s" fill-opacity=".3"/>' % (cx - 18, y - 4, halo)
            + '<rect x="%g" y="%g" width="24" height="8" rx="2" fill="url(#%s)"/>' % (x, y + 1, state)
            + '<ellipse cx="%g" cy="%g" rx="4" ry="1.8" fill="%s" fill-opacity=".55"/>' % (cx, y + 5, fleck)
            + '<ellipse cx="%g" cy="%g" rx="2.5" ry="1.1" fill="#fff" fill-opacity=".75"/>' % (x + 5.5, y + 3.6))


LED_DEFS = ('<linearGradient id="red" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#ff8a5f"/><stop offset="1" stop-color="#e82507"/></linearGradient>'
            '<linearGradient id="green" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#8affa0"/><stop offset="1" stop-color="#07c825"/></linearGradient>')


def grad(name, *stops):
    return '<linearGradient id="%s" x1="0" x2="0" y1="0" y2="1">%s</linearGradient>' % (name, ''.join('<stop offset="%g" stop-color="%s"/>' % s for s in stops))


def shadow(x, y, w, h, r):
    return ('<rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="rgba(0,0,0,.16)"/><rect x="%g" y="%g" width="%g" height="%g" rx="%g" fill="rgba(0,0,0,.4)"/>'
            % (x - 2.5, y + 2, w + 5, h + 3, r + 2, x, y + 2.5, w, h, r))


def bar(x, y, w, h, fill):
    return '<rect x="%g" y="%g" width="%g" height="%g" fill="%s"/>' % (x, y - h / 2, w, h, fill)


def push_button(ox, state, pressed):
    """One 64 x 96 frame: light, then the square cream button."""
    x, y = ox + 18, 54
    p = 'p' if pressed else 'r'
    s = led(ox + 32, 11, state) + shadow(x, y, 28, 28, 4)
    s += '<rect x="%g" y="%g" width="28" height="28" rx="4" fill="url(#cream-%s)"/>' % (x, y, p)
    s += '<rect x="%g" y="%g" width="28" height="28" rx="4" fill="url(#sheen-%s)"/>' % (x, y, p)
    s += '<rect x="%g" y="%g" width="28" height="28" rx="4" fill="none" stroke="rgba(107,86,54,.85)"/>' % (x, y)
    s += bar(x + 5, y + 2, 18, 2, 'rgba(0,0,0,.18)') if pressed else bar(x + 5, y + 2, 18, 1.5, 'rgba(255,255,255,.35)')
    return s + bar(x + 5, y + 26, 18, 2, 'rgba(0,0,0,%g)' % (0.28 if pressed else 0.22)) + bar(x + 5, y + 23.5, 18, 1, 'rgba(255,255,255,%g)' % (0.05 if pressed else 0.12))


def rocker(ox, on):
    """One 76 x 96 frame: light, then the POWER rocker, its engaged half sunk."""
    x, y = ox + 20, 41
    s = led(ox + 38, 11, 'red' if on else 'off') + shadow(x, y, 36, 56, 5)
    s += '<rect x="%g" y="%g" width="36" height="56" rx="5" fill="url(#rock)"/><rect x="%g" y="%g" width="36" height="56" rx="5" fill="url(#rocksheen)" stroke="%s"/>' % (x, y, x, y, rgb(MUTED, 0.55))
    s += bar(x + 5, y + 2, 26, 1.5, 'rgba(255,255,255,.22)') + bar(x + 5, y + 54, 26, 2, 'rgba(0,0,0,.45)')
    s += '<rect x="%g" y="%g" width="30" height="22" rx="4" fill="rgba(0,0,0,.3)"/>' % (x + 3, y + 3 + (28 if on else 0))
    s += bar(x + 4, y + 28, 28, 1.2, 'rgba(0,0,0,.5)') + bar(x + 4, y + 29.4, 28, 1, 'rgba(255,255,255,.08)')
    s += '<rect x="%g" y="%g" width="2" height="9" fill="rgba(245,240,232,.9)"/>' % (x + 17, y + 10.5)
    return s + '<circle cx="%g" cy="%g" r="5" fill="none" stroke="rgba(245,240,232,.9)" stroke-width="1.6"/>' % (x + 18, y + 39)


def switches():
    """Push button: off+up, red+down, red+up (Lead), green+down (Clean). Then the rocker: off, on.
    Drawn 9 px lower than the original's component so the halo has room."""
    defs = LED_DEFS + grad('cream-r', (0, '#f6ecd6'), (1, '#d8c5a2')) + grad('cream-p', (0, '#e9dcc0'), (1, '#c9b18a'))
    for p, top in (('r', 0.22), ('p', 0.10)):
        defs += grad('sheen-' + p, (0, 'rgba(255,255,255,%g)' % top), (0.5, 'rgba(255,255,255,0)'), (0.5, 'rgba(0,0,0,0)'), (1, 'rgba(0,0,0,.18)'))
    defs += grad('rock', (0, '#2b2119'), (1, '#171008')) + grad('rocksheen', (0, 'rgba(255,255,255,.14)'), (0.5, 'rgba(255,255,255,0)'), (0.5, 'rgba(0,0,0,0)'), (1, 'rgba(0,0,0,.3)'))
    buttons = push_button(0, 'off', False) + push_button(64, 'red', True) + push_button(128, 'red', False) + push_button(192, 'green', True)
    return svg(256, 105, buttons, defs), svg(152, 105, rocker(0, False) + rocker(76, True), defs)


def pedal_light():
    return svg(20, 20, '<circle cx="10" cy="10" r="10" fill="#ff2015" fill-opacity=".3"/><circle cx="10" cy="10" r="6" fill="#ff3524"/><ellipse cx="10" cy="8.5" rx="2" ry="1.5" fill="#fff" fill-opacity=".75"/>')


def save_png(im, name, palette=True):
    im = im.convert('RGBA')
    if palette:
        im = im.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG)
    im.save(os.path.join(OUT, name), optimize=True)


def main():
    import base64
    res = os.path.join(sys.argv[1], 'Resources')
    os.makedirs(OUT, exist_ok=True)

    for i, name in enumerate((('plate-blackout.png', 'badge-blackout.png'), ('plate-seigaiha.png', 'badge-seigaiha.png'), ('plate.png', 'badge-classic.png'))):
        plate(res, name).save(os.path.join(OUT, 'plate-%d.jpg' % i), quality=70, optimize=True, progressive=True)
    for lit in (True, False):
        board(res, lit).save(os.path.join(OUT, 'board-%s.jpg' % ('on' if lit else 'off')), quality=78, optimize=True, progressive=True)
    save_png(art(os.path.join(res, 'kuri.png'), (px(225), px(220))), 'kuri.png')
    Image.new('LA', (201, 1), (0, 0)).save(os.path.join(OUT, 'film.png'))          # 201 knob positions, nothing to see

    sprite = io.BytesIO()
    art(os.path.join(res, 'knob-sprite.png'), (256, 256)).save(sprite, 'PNG')
    body, fin, hub = knob_layers('data:image/png;base64,' + base64.b64encode(sprite.getvalue()).decode())
    buttons, power = switches()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/google-chrome')
        for name, picture, scale in (('knob-body', body, 1), ('knob-fin', fin, 1), ('knob-hub', hub, 1),
                                     ('buttons', buttons, 2), ('power', power, 2), ('light', pedal_light(), 2)):
            page = browser.new_page(device_scale_factor=scale)
            page.set_content('<style>body{margin:0}svg{display:block}</style>' + picture)
            shot = page.locator('body > svg').screenshot(omit_background=True)
            save_png(Image.open(io.BytesIO(shot)), name + '.png', palette=not name.startswith('knob'))     # 256 colours band on the dark knob
            page.close()
        browser.close()
    total = 0
    for f in sorted(os.listdir(OUT)):
        n = os.path.getsize(os.path.join(OUT, f)); total += n
        print('  %7d  %s' % (n, f))
    print('  %7d  total' % total)


if __name__ == '__main__':
    main()
