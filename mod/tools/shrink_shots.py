#!/usr/bin/env python3
"""Save the rendered screenshot and thumbnail with a 256-colour palette (run after render_face.py)."""
import os
from PIL import Image

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bundle', 'kurisu.lv2', 'modgui')
for name in ('screenshot', 'thumbnail'):
    path = os.path.join(FOLDER, name + '-kurisu.png')
    im = Image.open(path).convert('RGBA')
    im.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG).save(path, optimize=True)
    print(path, os.path.getsize(path))
