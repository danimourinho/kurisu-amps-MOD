#!/usr/bin/env python3
"""Writes plugins/kurisu/Captures.hpp: the small ("lite") network of each of the original's captures.

    python3 tools/make_captures.py <kurisu-amps>

A .nam file holds two networks, told apart by how many weights they have. The large one never leaves this script.
"""
import json, os, sys

LITE = 1871      # kNamWeights in NamA2.hpp
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'plugins', 'kurisu', 'Captures.hpp')


def weight_lists(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == 'weights':
                yield value
            else:
                yield from weight_lists(value)
    elif isinstance(node, list):
        for value in node:
            yield from weight_lists(value)


def short(x):
    text = '%.6g' % x
    if 'e' not in text and '.' not in text:
        text += '.'
    return text.replace('-0.', '-.', 1) if text.startswith('-0.') else text[1:] if text.startswith('0.') else text


text = '''// Written by tools/make_captures.py from the original's Amp.nam, Clean.nam and Boost.nam (Chris Hale, GPL-3.0).
// Only the small network of each: the large ones are not part of this plugin.
#pragma once
#include "NamA2.hpp"
'''
for name in ('Amp', 'Clean', 'Boost'):
    model = json.load(open(os.path.join(sys.argv[1], 'Resources', name + '.nam')))
    lite, = [w for w in weight_lists(model) if len(w) == LITE]
    text += '\nstatic const float k%sCapture[kNamWeights] = {' % name
    for i in range(0, LITE, 16):
        text += '\n' + ','.join(short(x) + 'f' for x in lite[i:i + 16]) + ','
    text += '\n};\n'
open(OUT, 'w').write(text)
print(OUT, len(text), 'bytes')
