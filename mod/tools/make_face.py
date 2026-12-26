#!/usr/bin/env python3
"""Write the face's HTML and CSS. The layout follows the original's PluginEditor.cpp,
moved up 41 px because its first header row (preset and IR files) isn't needed on a MOD.

    python3 tools/make_face.py

The images come from tools/make_face_art.py; the behaviour is in modgui/script-kurisu.js.
"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_ttl import URI, read_parameters

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'bundle', 'kurisu.lv2', 'modgui')

PANEL_Y = 298 - 41
OVERLAY_Y = 58
BOARD = (8, OVERLAY_Y + 46)
KNOB_ART = 160 / 72             # image size per knob radius (tools/make_face_art.py)

AMP_KNOBS = [('GAIN', 'gain', 274), ('LOW', 'low', 368), ('MID', 'mid', 461), ('HIGH', 'high', 555),
             ('RESONANCE', 'resonance', 649), ('PRESENCE', 'presence', 743), ('GATE', 'gate', 836), ('MASTER', None, 930)]

# name, art box on the board (x, y, w, h), [(port, disc x, decimals)], disc y, disc diameter, label bottom, light y, stomp (x, y, diameter)
PEDALS = [
    ('boost', (8, 40, 170, 258), [('boost_drive', .194, 1), ('boost_tone', .5, 1), ('boost_level', .805, 1)],
     .165, .262, .322, (.498, .699), (.496, .863, .15)),
    ('comp', (210, 8, 209, 290), [('comp_threshold', .123, 1), ('comp_ratio', .310, 1), ('comp_attack', .495, 1), ('comp_release', .680, 0), ('comp_makeup', .866, 1)],
     .187, .145, .298, (.498, .691), (.495, .841, .15)),
    ('chorus', (452, 45, 170, 253), [('chorus_rate', .196, 2), ('chorus_depth', .5, 2), ('chorus_mix', .808, 2)],
     .172, .255, .317, (.5, .675), (.495, .842, .15)),
    ('delay', (635, 8, 198, 290), [('delay_time', .198, 0), ('delay_feedback', .524, 2), ('delay_mix', .821, 2)],
     .188, .21, .322, (.499, .659), (.498, .838, .2)),
    ('reverb', (847, 8, 211, 290), [('reverb_level', .156, 1), ('reverb_decay', .388, 1), ('reverb_tone', .615, 1), ('reverb_predelay', .846, 0)],
     .181, .228, .320, (.495, .661), (.494, .839, .17)),
]
SHOW_0_TO_10 = ('boost_drive', 'boost_level')      # the original shows these dB knobs as 0-10
SKINS = ['Stealth Blackout', 'Seigaiha Indigo', 'Classic']
# on the 616 x 150 px of .ku-valves: a soft oval around each valve to cut the picture to, and the ember inside it
def ovals(w, h, inside):
    return ', '.join('radial-gradient(ellipse %dpx %dpx at %dpx 78px, %s, transparent)' % (w, h, x, inside) for x in (57, 154, 450, 535))


VALVES = ovals(52, 72, '#000 45%')
COLD = ovals(64, 74, '#000 60%')
EMBER = ovals(34, 56, 'rgba(255,80,10,.22)')

PARAMS = {p['symbol']: p for p in read_parameters()[0]}


def box(x, y, w, h):
    return 'left:%gpx;top:%gpx;width:%gpx;height:%gpx' % (x, y, w, h)


def position(p, v):
    lo, hi = float(p['min']), float(p['max'])
    return math.log(v / lo) / math.log(hi / lo) if p['kind'] == 'LogKnob' else (v - lo) / (hi - lo)


def knob(symbol, cx, cy, radius, decimals, readout, unit='', cls=''):
    """A knob and its readout. mod-ui's film widget does the dragging on an invisible strip;
    the script turns the fin and writes the readout."""
    p = PARAMS[symbol]
    size = int(round(radius * KNOB_ART / 2)) * 2
    value = float(p['def'])
    turn = -144 + 288 * position(p, value)
    shown = 10 * position(p, value) if symbol in SHOW_0_TO_10 else value
    kind = ' ku-log="1"' if p['kind'] == 'LogKnob' else ' ku-scaled="1"' if symbol in SHOW_0_TO_10 else ''
    turned = '-webkit-transform:rotate(%.1fdeg);transform:rotate(%.1fdeg)' % (turn, turn)
    return ('<div class="ku-knob %s" style="%s;background-size:auto %dpx" title="%s" mod-role="input-control-port" mod-port-symbol="%s">'
            '<i class="ku-body"></i><i class="ku-fin" style="%s"></i><i class="ku-hub"></i></div>\n'
            '<div class="ku-value %s" style="%s" ku-value="%s" ku-min="%s" ku-max="%s" ku-decimals="%d" ku-unit="%s"%s>%.*f%s</div>\n'
            % (cls, box(int(round(cx - size / 2)), int(round(cy - size / 2)), size, size), size, p['name'], symbol, turned,
               cls, box(*readout), symbol, p['min'], p['max'], decimals, unit, kind, decimals, shown, unit))


def switch(symbol, cls, style='', inner=''):
    return '<div class="%s" style="%s" title="%s" mod-widget="switch" mod-role="input-control-port" mod-port-symbol="%s">%s</div>\n' % (cls, style, PARAMS[symbol]['name'], symbol, inner)


def text(cls, x, y, w, h, words):
    return '<div class="%s" style="%s">%s</div>\n' % (cls, box(x, y, w, h), words)


def hlg_logo(height):
    """HLG Audio Labs' mark: four slanted bars, redrawn as a vector from the logo file (left, right, top right corner)."""
    bars = ''.join('M%g %gL%g %gV%gL%g %gZ' % (l, t + 44, r, t, t + 225.5, l, t + 269.5)
                   for l, r, t in ((231, 323, 42), (68, 160, 182), (389, 481, 239), (231, 323, 322)))
    return '<svg class="ku-hlg" width="%g" height="%g" viewBox="68 42 413 550"><path d="%s"/></svg>' % (round(height * 413 / 550.), height, bars)


def credit(cls, x, y, w, h, logo):
    """Who ported it, on every view."""
    return '<div class="ku-credit %s" style="%s;line-height:%dpx">%s<span>Ported by <b>HLG Audio Labs</b></span></div>\n' % (cls, box(x, y, w, h), h, hlg_logo(logo))


def cab_file(x, y, w, h):
    """The user's cab file. mod-ui's own file list does the work: folders, selection, telling the plugin."""
    parameter = 'mod-role="%%s" mod-parameter-uri="%s#cab_ir"' % URI
    return ('<div class="ku-cab mod-enumerated" style="%s;line-height:%dpx" title="Cab IR: your WAV files from Speaker Cabinets IRs in the file manager" %s mod-widget="custom-select-path">'
            '<span>CAB</span><b %s>Kurisu-cab.wav</b><u></u>\n<div class="ku-files mod-enumerated-list" style="bottom:%dpx">\n'
            '{{#effect.parameters}}{{#path}}{{#files}}<div mod-role="enumeration-option" mod-parameter-value="{{fullname}}">{{basename}}</div>\n{{/files}}{{/path}}{{/effect.parameters}}'
            '</div>\n</div>\n' % (box(x, y, w, h), h, parameter % 'input-parameter', parameter % 'input-parameter-value', h + 2))


def main_view():
    s = '<div class="ku-plate"></div>\n' + cab_file(24, 208, 220, 28) + credit('ku-maker', 437, 215, 212, 24, 16)
    s += switch('gate_on', 'ku-push ku-gate', box(39, PANEL_Y, 64, 105))
    s += switch('channel', 'ku-push ku-channel', box(105, PANEL_Y, 64, 105))      # the .on/.off class picks the knob set below
    s += '<div class="ku-pill" style="%s"><b class="ku-for-lead">LEAD</b><b class="ku-for-clean">CLEAN</b></div>\n' % box(106, PANEL_Y + 111, 62, 14)
    for label, port, cx in AMP_KNOBS:
        s += text('ku-label', cx - 60, PANEL_Y + 2, 120, 16, label)
        for channel in ('lead', 'clean') if port else ('',):
            s += knob('%s_%s' % (channel, port) if port else 'master', cx, PANEL_Y + 63, 37, 1, (cx - 28, PANEL_Y + 106, 56, 18), '', 'ku-for-' + channel if channel else '')
    s += '<div class="ku-power" style="%s" title="Power" mod-role="bypass"></div>\n' % box(981, PANEL_Y, 76, 105)
    # the valves: the plate's own picture again, once cold and once hot, cut to the valves; POWER and the input level fade them
    s += '<div class="ku-valves ku-cold"></div>\n<div class="ku-valves ku-hot"></div>\n'
    # not drawn: without a bypass-light in the face, mod-ui starts the switch above as bypassed
    s += '<i mod-role="bypass-light"></i>\n'
    # header: these follow the channel switch in the page so they can follow its class too
    s += text('ku-caption', 14, 4, 120, 12, 'CALIBRATION')
    s += '<div class="ku-button ku-calibrate ku-wanted" style="%s" title="Play hard for five seconds: sets this channel\'s input trim">Calibrate</div>\n' % box(14, 19, 92, 27)
    for channel in ('lead', 'clean'):
        p = PARAMS[channel + '_trim']
        s += '<div class="ku-value ku-trim ku-for-%s" style="%s" title="%s" ku-value="%s_trim" ku-min="%s" ku-max="%s" ku-decimals="1" ku-unit=" dB">0.0 dB</div>\n' % (channel, box(112, 19, 78, 27), p['name'], channel, p['min'], p['max'])
    s += '<div class="ku-progress" style="%s"><i></i></div>\n' % box(14, 49, 176, 5)
    s += '<div class="ku-meter" style="%s" title="Input level; click to reset the peak"><span>INPUT</span><div class="ku-bar"><i class="ku-level"></i><i class="ku-peak"></i><i class="ku-target"></i></div><b>PEAK ---</b></div>\n' % box(239, 9, 134, 40)
    s += text('ku-caption', 420, 4, 160, 12, 'OUTPUT MODE')
    s += '<div class="ku-button ku-selected" style="%s" ku-set="stereo" ku-to="0">MONO</div>\n' % box(420, 19, 72, 27)
    s += '<div class="ku-button" style="%s" ku-set="stereo" ku-to="1">STEREO</div>\n' % box(492, 19, 84, 27)
    s += text('ku-caption', 602, 4, 160, 12, 'DOUBLER')
    s += switch('doubler_on', 'ku-button ku-stereo-only', box(602, 19, 62, 27), '<span class="ku-if-on">ON</span><span class="ku-if-off">OFF</span>')
    s += knob('doubler_time', 692, 32.5, 11.5, 1, (716, 21, 54, 22), ' ms', 'ku-stereo-only')
    s += text('ku-caption', 802, 4, 90, 12, 'CAB IR')
    s += switch('cab', 'ku-button', box(802, 19, 76, 27), '<span class="ku-if-on">IR ON</span><span class="ku-if-off">IR OFF</span>')
    s += '<div class="ku-button ku-open-effects" style="%s">EFFECTS</div>\n' % box(896, 19, 100, 27)
    s += '<div class="ku-button ku-open-about" style="%s">ABOUT</div>\n' % box(1004, 19, 82, 27)
    return s


def effects_view():
    s = '<div class="ku-overlay ku-effects">\n<div class="ku-title">PEDALS</div><div class="ku-button ku-close" style="%s">CLOSE</div>\n%s<div class="ku-board">\n' % (box(996, 6, 88, 28), credit('ku-printed', 780, 0, 200, 40, 18))
    for name, (x, y, w, h), knobs, disc_y, disc, label_bottom, light, stomp in PEDALS:
        s += '<div class="ku-pedal" style="%s">\n' % box(x, y, w, h)
        d = round(stomp[2] * w)
        s += switch(name + '_on', 'ku-stomp', box(round(stomp[0] * w - d / 2) - 6, round(stomp[1] * h - d / 2) - 6, d + 12, d + 12))
        s += '<div class="ku-lit" style="background-position:%dpx %dpx"></div>\n' % (-x, -y)
        s += '<div class="ku-light" style="left:%.1fpx;top:%.1fpx"></div>\n' % (light[0] * w - 10, light[1] * h - 10)
        width = round(disc * w * 1.12)
        radius = (width - 2) / 2 - 5
        value_w = min(46, width)
        for symbol, disc_x, decimals in knobs:
            s += knob(symbol, disc_x * w, disc_y * h, radius, decimals, (round(disc_x * w - value_w / 2), round(label_bottom * h) + 4, value_w, 14))
        if name == 'delay':
            row = int(.562 * h)
            s += '<div class="ku-button ku-tap" style="%s" title="Tap tempo">TAP</div>\n' % box(1, row, 52, 24)
            s += switch('delay_sync', 'ku-check', box(59, row, 64, 24), '<i></i>SYNC')
            s += '<div class="ku-select" style="%s" title="Delay Division"><span>1/4</span><i></i></div>\n<div class="ku-list" style="%s">' % (box(127, row, 66, 24), box(127, row - 112, 66, 112))
            for i, label in enumerate(PARAMS['delay_division']['labels'].split('|')):
                s += '<div ku-set="delay_division" ku-to="%d"%s>%s</div>' % (i, ' class="ku-selected"' if i == 0 else '', label)
            s += '</div>\n' + text('ku-synced', 0, int(.700 * h), w, 14, 'Synced to the pedalboard tempo')
        s += '</div>\n'
    return s + '</div>\n</div>\n'


def about_view():
    s = '<div class="ku-overlay ku-about">\n<div class="ku-title">ABOUT</div><div class="ku-button ku-close" style="%s">CLOSE</div>\n' % box(996, 6, 88, 28)
    s += '<div class="ku-wordmark">KURISU</div>\n'
    s += text('ku-small ku-bold', 37, 112, 400, 18, 'Version 1.4.1 for MOD')
    s += text('ku-story', 37, 136, 660, 20, 'Built by Chris Hale, from captures of his own amps.')
    s += text('ku-small', 37, 158, 660, 18, 'Modified port of github.com/retr0type/kurisu-amps, GPL-3.0. Captures made with Neural Amp Modeler.')
    s += text('ku-heading', 475, 200, 250, 12, 'PORTED TO MOD BY')
    s += '<div class="ku-porter" style="%s">%s<b>HLG Audio Labs</b></div>\n' % (box(475, 218, 250, 46), hlg_logo(44))
    s += text('ku-heading', 32, 200, 400, 12, 'MADE LIGHT FOR MOD')
    s += text('ku-small', 37, 220, 660, 18, 'Small amp networks, a shorter cab response and its own reverb, to fit the unit\'s processor.')
    s += text('ku-heading', 32, 266, 400, 12, 'SKIN')
    for i, name in enumerate(SKINS):
        chosen = ' ku-selected' if i == 0 else ''
        s += '<div class="ku-skin%s" style="%s" ku-set="skin" ku-to="%d"><div class="ku-thumb ku-thumb-%d"></div>%s</div>\n' % (chosen, box(32 + i * 145, 284, 137, 62), i, i, name)
    s += '<a class="ku-kofi" style="%s" href="https://ko-fi.com/kurisuamps" target="_blank">Support Kurisu on Ko-fi</a>\n' % box(475, 298, 250, 30)
    s += '<div class="ku-kuri"></div>\n' + text('ku-nameplate', 918, 328, 110, 14, '&#12463;&#12522; &middot; KURI')
    return s + '</div>\n'


def jacks(kind, ports):
    return '''<div class="mod-pedal-%s">
    {{#effect.ports.audio.%s}}
    <div class="mod-%s mod-%s-disconnected" title="{{name}}" mod-role="%s-audio-port" mod-port-symbol="{{symbol}}">
        <div class="mod-pedal-%s-image"></div>
    </div>
    {{/effect.ports.audio.%s}}
</div>
''' % ((kind,) * 7)


CSS = '''
ROOT { position: absolute; width: 1100px; height: 410px; background: #171410; border-radius: 6px; color: #f5f0e8;
  -webkit-user-select: none; -moz-user-select: none; user-select: none; }
ROOT, ROOT div, ROOT span, ROOT b, ROOT a, ROOT input { font-family: "Liberation Sans", Helvetica, Arial, sans-serif !important; }
ROOT:before { content: ""; position: absolute; left: 10px; right: 10px; height: 1px; top: 57px; background: rgba(208,96,63,.55); }
ROOT i { font-style: normal; display: block; }

ROOT .ku-plate { position: absolute; left: 14px; top: 65px; width: 1072px; height: 327px; background: url(/resources/plate-0.jpg{{{ns}}}) 0 0 / 1072px 327px no-repeat; }
ROOT.ku-skin-1 .ku-plate { background-image: url(/resources/plate-1.jpg{{{ns}}}); }
ROOT.ku-skin-2 .ku-plate { background-image: url(/resources/plate-2.jpg{{{ns}}}); }

/* text */
ROOT .ku-caption, ROOT .ku-heading { position: absolute; font-size: 8px; line-height: 12px; font-weight: bold; color: #a68f76; padding-left: 5px; }
ROOT .ku-heading { font-size: 9px; padding-left: 0; }
ROOT .ku-label { position: absolute; font-size: 12px; line-height: 16px; font-weight: bold; text-align: center; }

/* the porter's credit: a maker's plate in the badge's metal on the amp, printed in the title bar over the pedals */
ROOT .ku-credit { position: absolute; font-size: 11px; text-align: center; white-space: nowrap; }
ROOT .ku-hlg { display: inline-block; margin-right: 8px; vertical-align: middle; fill: currentColor; }
ROOT .ku-maker { box-sizing: border-box; border-radius: 4px; border: 1px solid #0b0a09; color: #b9b5ae; text-shadow: 0 -1px 0 #000;
  background: #2b2a29 linear-gradient(#3b3a38, #242322 55%, #1b1a19); box-shadow: inset 0 1px 0 rgba(255,255,255,.22), inset 0 0 0 1px rgba(255,255,255,.07), 0 2px 6px rgba(0,0,0,.8); }
ROOT.ku-skin-1 .ku-maker, ROOT.ku-skin-2 .ku-maker { border-color: #1c0f06; color: #e9c48c; text-shadow: 0 -1px 0 #1c0f06;
  background: #57351c linear-gradient(#7d5230, #55331b 55%, #3d2412); box-shadow: inset 0 1px 0 rgba(255,214,160,.4), inset 0 0 0 1px rgba(255,190,120,.14), 0 2px 6px rgba(0,0,0,.8); }
ROOT .ku-maker .ku-hlg { margin-top: -3px; }
ROOT .ku-maker:before, ROOT .ku-maker:after { content: ""; position: absolute; top: 9px; width: 4px; height: 4px; border-radius: 50%; background: rgba(0,0,0,.65); box-shadow: 0 1px 0 rgba(255,255,255,.25); }
ROOT .ku-maker:before { left: 7px; }
ROOT .ku-maker:after { right: 7px; }
ROOT .ku-printed { color: #a68f76; text-align: right; }
ROOT .ku-porter { position: absolute; font-size: 20px; line-height: 46px; white-space: nowrap; }
ROOT .ku-porter .ku-hlg { margin-right: 14px; margin-top: -4px; }

/* the valves glow with POWER, and a little more as you play; only the browser draws this.
   .on on the POWER switch means bypassed */
ROOT .ku-valves { position: absolute; left: 234px; top: 75px; width: 616px; height: 150px; opacity: 0; pointer-events: none; will-change: opacity;
  background: EMBER 0 0 / 616px 150px no-repeat, url(/resources/plate-0.jpg{{{ns}}}) -220px -10px / 1072px 327px no-repeat; -webkit-transition: opacity .9s; transition: opacity .9s;
  -webkit-mask-image: VALVES; mask-image: VALVES; }
ROOT.ku-skin-1 .ku-valves { background-image: EMBER, url(/resources/plate-1.jpg{{{ns}}}); }
ROOT.ku-skin-2 .ku-valves { background-image: EMBER, url(/resources/plate-2.jpg{{{ns}}}); }
ROOT .ku-cold { -webkit-mask-image: COLD; mask-image: COLD; -webkit-filter: brightness(.35) saturate(.25); filter: brightness(.35) saturate(.25); }
ROOT .ku-hot { opacity: .6; -webkit-filter: brightness(2.1) saturate(1.25); filter: brightness(2.1) saturate(1.25); }
ROOT .ku-power.on ~ .ku-cold { opacity: 1; }
ROOT.ku-loud-1 .ku-hot { opacity: .8; -webkit-transition-duration: .15s; transition-duration: .15s; }
ROOT.ku-loud-2 .ku-hot { opacity: 1; -webkit-transition-duration: .15s; transition-duration: .15s; }
ROOT .ku-power.on ~ .ku-hot { opacity: 0; }

/* the cab file picker */
ROOT .ku-cab { position: absolute; z-index: 22; background: rgba(13,10,7,.8); border: 1px solid rgba(166,143,118,.35); border-radius: 3px; font-size: 12px; cursor: pointer; }
ROOT .ku-cab span { position: absolute; left: 10px; top: 0; color: #a68f76; font-size: 9px; font-weight: bold; }
ROOT .ku-cab b { position: absolute; left: 40px; right: 24px; top: 0; height: 100%; overflow: hidden; font-weight: normal; text-overflow: ellipsis; white-space: nowrap; }
ROOT .ku-cab u { position: absolute; right: 9px; top: 13px; border: 4px solid transparent; border-top: 5px solid #f5f0e8; }
ROOT .ku-files { display: none; position: absolute; left: -1px; width: 290px; max-height: 138px; overflow-x: hidden; overflow-y: auto; background: #171410; border: 1px solid rgba(166,143,118,.5); border-radius: 3px; }
ROOT .ku-files > div { box-sizing: border-box; height: 23px; padding: 0 8px; overflow: hidden; font-size: 12px; line-height: 23px; text-overflow: ellipsis; white-space: nowrap; }
ROOT .ku-files > div:hover { background: #3a322c; }
ROOT .ku-files > div.selected { background: #3d4a66; }
ROOT .ku-files > div.mod-hidden { display: none; }
ROOT .ku-files i { display: inline-block; margin-right: 6px; }
ROOT .ku-pill { position: absolute; background: #0d0a07; font-size: 9px; line-height: 14px; text-align: center; }

/* buttons */
ROOT .ku-button { position: absolute; z-index: 21; background: #241c15; border: 1px solid rgba(166,143,118,.35); border-radius: 4px; font-size: 14px; line-height: 25px;
  text-align: center; cursor: pointer; }
ROOT .ku-button:hover { background: #2f2721; }
ROOT .ku-button.on, ROOT .ku-button.ku-selected { background: #3d4a63; }
ROOT .ku-if-on, ROOT .on > .ku-if-off { display: none; }
ROOT .on > .ku-if-on { display: inline; }
ROOT .ku-calibrate.ku-wanted { border: 2px solid #d0603f; line-height: 23px; }
ROOT .ku-stereo-only { opacity: .5; }
ROOT.ku-stereo .ku-stereo-only { opacity: 1; }

/* knobs: an invisible film strip takes the drag, the fin turns between body and hub */
ROOT .ku-knob { position: absolute; z-index: 21; cursor: pointer; background-image: url(/resources/film.png{{{ns}}}); background-repeat: no-repeat; }
ROOT .ku-knob i { position: absolute; left: 0; top: 0; width: 100%; height: 100%; background-repeat: no-repeat; background-size: 100% 100%; }
ROOT .ku-body { background-image: url(/resources/knob-body.png{{{ns}}}); }
ROOT .ku-fin { background-image: url(/resources/knob-fin.png{{{ns}}}); }
ROOT .ku-hub { background-image: url(/resources/knob-hub.png{{{ns}}}); }
ROOT .ku-value { position: absolute; z-index: 22; background: #241c15; border: 1px solid rgba(166,143,118,.5); font-size: 13px; line-height: 16px; text-align: center; cursor: text; white-space: nowrap; }
ROOT .ku-value input { position: absolute; left: 0; top: 0; width: 100%; height: 100%; margin: 0; padding: 0; border: 0; border-radius: 0; outline: 1px solid #d0603f; box-shadow: none;
  background: #0d0a07; color: #f5f0e8; font-size: inherit; line-height: inherit; text-align: center; }
ROOT .ku-trim { font-size: 10.5px; font-weight: bold; line-height: 25px; }
ROOT .ku-value.ku-stereo-only { font-size: 13px; line-height: 20px; }

/* each channel has its own knobs; the CHANNEL switch shows one set */
ROOT .ku-channel.on ~ .ku-for-lead, ROOT .ku-channel.on ~ .ku-pill .ku-for-lead,
ROOT .ku-channel.off ~ .ku-for-clean, ROOT .ku-channel.off ~ .ku-pill .ku-for-clean { visibility: hidden; }
ROOT .ku-pill b { position: absolute; left: 0; right: 0; }

/* switches */
ROOT .ku-push { position: absolute; z-index: 21; cursor: pointer; background: url(/resources/buttons.png{{{ns}}}) 0 0 / 256px 105px no-repeat; }
ROOT .ku-gate.on { background-position: -64px 0; }
ROOT .ku-channel { background-position: -128px 0; }
ROOT .ku-channel.on { background-position: -192px 0; }
ROOT .ku-power { position: absolute; z-index: 21; cursor: pointer; background: url(/resources/power.png{{{ns}}}) -76px 0 / 152px 105px no-repeat; }
ROOT .ku-power.on { background-position: 0 0; }

/* input meter */
ROOT .ku-meter { position: absolute; z-index: 21; cursor: pointer; font-size: 8px; font-weight: bold; }
ROOT .ku-meter span { position: absolute; left: 0; top: 4px; line-height: 11px; }
ROOT .ku-bar { position: absolute; left: 40px; top: 4px; width: 92px; height: 11px; background: #241c15; border: 1px solid rgba(166,143,118,.35); border-radius: 2px; }
ROOT .ku-bar i { position: absolute; }
ROOT .ku-level { left: 0; top: 0; width: 0; height: 9px; background: #5a6c8f; -webkit-transition: width .1s linear; transition: width .1s linear; }
ROOT .ku-peak { display: none !important; top: -3px; width: 2px; height: 15px; background: #f5f0e8; }
ROOT .ku-held .ku-peak { display: block !important; }
ROOT .ku-target { left: 75px; top: -4px; width: 2px; height: 17px; background: #d0603f; }
ROOT .ku-meter b { position: absolute; left: 20px; right: -18px; top: 27px; font-size: 10px; line-height: 12px; text-align: center; }
ROOT .ku-good b { color: #54b260; }
ROOT .ku-clip b { color: #ff2015; }
ROOT .ku-clip .ku-level, ROOT .ku-clip .ku-peak { background: #ff2015; }
ROOT .ku-progress { position: absolute; background: #241c15; visibility: hidden; }
ROOT .ku-progress i { width: 0; height: 5px; background: #d0603f; }
ROOT.ku-calibrating .ku-progress { visibility: visible; }

/* overlays (hidden with visibility, so mod-ui can still measure the knobs in them) */
ROOT .ku-overlay { position: absolute; z-index: 25; left: 0; top: 58px; width: 1100px; height: 352px; background: #171410; border-radius: 0 0 6px 6px; visibility: hidden; opacity: 0;
  -webkit-transition: opacity .15s; transition: opacity .15s; }
ROOT.ku-show-effects .ku-effects, ROOT.ku-show-about .ku-about { visibility: visible; opacity: 1; }
ROOT.ku-show-effects .ku-open-effects, ROOT.ku-show-about .ku-open-about { background: #3a322c; }
ROOT .ku-title { position: absolute; left: 0; top: 0; width: 1100px; height: 40px; padding-left: 16px; background: #241c15; color: #d0603f; font-size: 13px; font-weight: bold; line-height: 40px; }
ROOT .ku-board { position: absolute; left: 8px; top: 46px; width: 1084px; height: 298px; border-radius: 8px; background: #0d0a07 url(/resources/board-off.jpg{{{ns}}}) 0 0 / 1084px 298px no-repeat; }
ROOT .ku-board:after { content: ""; position: absolute; left: 0; top: 0; right: 0; bottom: 0; border: 1px solid rgba(166,143,118,.25); border-radius: 8px; pointer-events: none; }
ROOT .ku-pedal { position: absolute; }
ROOT .ku-lit { position: absolute; left: 0; top: 0; width: 100%; height: 100%; border-radius: 9px; opacity: 0; pointer-events: none; will-change: opacity; -webkit-backface-visibility: hidden; backface-visibility: hidden;
  -webkit-transition: opacity .08s; transition: opacity .08s; background: url(/resources/board-on.jpg{{{ns}}}) 0 0 / 1084px 298px no-repeat; }
ROOT .ku-light { position: absolute; width: 20px; height: 20px; opacity: 0; pointer-events: none; background: url(/resources/light.png{{{ns}}}) 0 0 / 20px 20px no-repeat; }
ROOT .ku-stomp { position: absolute; z-index: 21; cursor: pointer; border-radius: 50%; }
ROOT .ku-stomp.on ~ .ku-lit, ROOT .ku-stomp.on ~ .ku-light { opacity: 1; }
ROOT .ku-stomp.off ~ .ku-knob, ROOT .ku-stomp.off ~ .ku-value { opacity: .55; }
ROOT .ku-pedal .ku-value { font-size: 12px; line-height: 12px; background: rgba(36,28,21,.85); }

/* delay extras */
ROOT .ku-tap { font-size: 12px; line-height: 22px; }
ROOT .ku-check { position: absolute; z-index: 21; padding-left: 21px; font-size: 11px; line-height: 24px; cursor: pointer; }
ROOT .ku-check i { position: absolute; left: 0; top: 4px; width: 15px; height: 15px; background: #241c15; border: 1px solid rgba(166,143,118,.5); border-radius: 3px; }
ROOT .ku-check.on i:after { content: ""; position: absolute; left: 4px; top: 0; width: 5px; height: 10px; border: solid #d0603f; border-width: 0 2px 2px 0; -webkit-transform: rotate(40deg); transform: rotate(40deg); }
ROOT .ku-check.on ~ .ku-tap, ROOT .ku-synced { opacity: .4; }
ROOT .ku-select { position: absolute; z-index: 21; padding-left: 6px; background: #0d0a07; border: 1px solid rgba(166,143,118,.4); border-radius: 4px; font-size: 13px; line-height: 22px; cursor: pointer; }
ROOT .ku-select i { position: absolute; right: 9px; top: 9px; border: solid transparent; border-width: 5px 4.5px 0; border-top-color: #f5f0e8; }
ROOT .ku-list { position: absolute; z-index: 23; background: #241c15; border: 1px solid rgba(166,143,118,.5); visibility: hidden; }
ROOT .ku-list.ku-open { visibility: inherit; }
ROOT .ku-list div { height: 22px; padding-left: 8px; font-size: 13px; line-height: 22px; cursor: pointer; }
ROOT .ku-list div:hover { background: #33271b; }
ROOT .ku-list div.ku-selected { color: #d0603f; }
ROOT .ku-synced { position: absolute; font-size: 9.5px; line-height: 14px; color: #a68f76; text-align: center; visibility: hidden; }
ROOT .ku-check.on ~ .ku-synced { visibility: inherit; opacity: 1; }

/* about */
ROOT .ku-wordmark { position: absolute; left: 32px; top: 48px; height: 60px; border-bottom: 2px solid #d0603f; font-size: 40px; font-weight: bold; line-height: 54px; }
ROOT .ku-story { position: absolute; font-size: 12.5px; line-height: 20px; }
ROOT .ku-small { position: absolute; font-size: 10.5px; line-height: 18px; color: #a68f76; }
ROOT .ku-bold { font-weight: bold; }
ROOT .ku-skin { position: absolute; z-index: 21; padding-top: 47px; font-size: 9.5px; line-height: 14px; text-align: center; cursor: pointer; }
ROOT .ku-skin.ku-selected { color: #d0603f; }
ROOT .ku-thumb { position: absolute; left: 0; top: 0; width: 137px; height: 46px; border: 1px solid rgba(166,143,118,.55); background: url(/resources/plate-0.jpg{{{ns}}}) 0 0 / 100% 100% no-repeat; }
ROOT .ku-thumb-1 { background-image: url(/resources/plate-1.jpg{{{ns}}}); }
ROOT .ku-thumb-2 { background-image: url(/resources/plate-2.jpg{{{ns}}}); }
ROOT .ku-skin.ku-selected .ku-thumb { border: 2px solid #d0603f; }
ROOT .ku-kofi { position: absolute; z-index: 21; background: #d0603f; border-radius: 4px; color: #f5f0e8; font-size: 13px; line-height: 30px; text-align: center; text-decoration: none; }
ROOT .ku-kuri { position: absolute; left: 861px; top: 104px; width: 225px; height: 220px; background: url(/resources/kuri.png{{{ns}}}) 0 0 / 225px 220px no-repeat; }
ROOT .ku-nameplate { position: absolute; background: #0d0a07; font-size: 9.5px; font-weight: bold; line-height: 14px; text-align: center; }

ROOT .mod-pedal-input { top: 130px; }
ROOT .mod-pedal-output { top: 130px; }
'''


def main():
    html = '<div class="mod-pedal kurisu{{{cns}}}">\n<div mod-role="drag-handle" class="mod-drag-handle"></div>\n'
    html += main_view() + effects_view() + about_view() + jacks('input', 1) + jacks('output', 2) + '</div>\n'
    open(os.path.join(OUT, 'icon-kurisu.html'), 'w').write(html)
    css = '/* Written by tools/make_face.py. Layout and colours from the original Kurisu 1.4.1. */' + CSS.replace('VALVES', VALVES).replace('COLD', COLD).replace('EMBER', EMBER).replace('ROOT', '.kurisu{{{cns}}}')
    open(os.path.join(OUT, 'stylesheet-kurisu.css'), 'w').write(css)


if __name__ == '__main__':
    main()
