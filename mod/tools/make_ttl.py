#!/usr/bin/env python3
"""Write the bundle's TTL files from plugins/kurisu/Parameters.hpp and the original's presets.

    python3 tools/make_ttl.py <kurisu-amps checkout>

Parameters.hpp is the only place a port is described, so the plugin and the TTL can't drift.
"""
import glob, os, re, sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLE = os.path.join(ROOT, 'bundle', 'kurisu.lv2')
URI = 'urn:mod-cookbook:kurisu'
AUDIO_AND_EVENTS = 5            # in, out_l, out_r, events in and out: controls are numbered after these
UNITS = {'dB': 'db', 'ms': 'ms', 'Hz': 'hz', '%': 'pc'}

PREFIXES = '''@prefix atom:   <http://lv2plug.in/ns/ext/atom#> .
@prefix doap:   <http://usefulinc.com/ns/doap#> .
@prefix foaf:   <http://xmlns.com/foaf/0.1/> .
@prefix lv2:    <http://lv2plug.in/ns/lv2core#> .
@prefix mod:    <http://moddevices.com/ns/mod#> .
@prefix modgui: <http://moddevices.com/ns/modgui#> .
@prefix patch:  <http://lv2plug.in/ns/ext/patch#> .
@prefix pg:     <http://lv2plug.in/ns/ext/port-groups#> .
@prefix pprops: <http://lv2plug.in/ns/ext/port-props#> .
@prefix pset:   <http://lv2plug.in/ns/ext/presets#> .
@prefix rdf:    <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs:   <http://www.w3.org/2000/01/rdf-schema#> .
@prefix rsz:    <http://lv2plug.in/ns/ext/resize-port#> .
@prefix state:  <http://lv2plug.in/ns/ext/state#> .
@prefix time:   <http://lv2plug.in/ns/ext/time#> .
@prefix units:  <http://lv2plug.in/ns/extensions/units#> .
@prefix work:   <http://lv2plug.in/ns/ext/worker#> .
'''

# The original's preset ids -> our ports. Left out: power, and master (loading a preset keeps your volume).
PRESET_PORTS = {
    'iron': 'cab', 'gateon': 'gate_on', 'channel': 'channel', 'doubon': 'doubler_on', 'doubtime': 'doubler_time',
    'booston': 'boost_on', 'boostdrive': 'boost_drive', 'boosttone': 'boost_tone', 'boostlevel': 'boost_level',
    'compon': 'comp_on', 'compthr': 'comp_threshold', 'compratio': 'comp_ratio', 'compattack': 'comp_attack',
    'comprelease': 'comp_release', 'compmakeup': 'comp_makeup',
    'choruson': 'chorus_on', 'chorusrate': 'chorus_rate', 'chorusdepth': 'chorus_depth', 'chorusmix': 'chorus_mix',
    'delayon': 'delay_on', 'delaytime': 'delay_time', 'delayfb': 'delay_feedback', 'delaymix': 'delay_mix',
    'delaysync': 'delay_sync', 'delaydiv': 'delay_division',
    'reverbon': 'reverb_on', 'reverb': 'reverb_level', 'reverbdecay': 'reverb_decay', 'reverbtone': 'reverb_tone',
    'reverbpredelay': 'reverb_predelay',
}
CHANNEL_KNOBS = ['gain', 'low', 'mid', 'high', 'resonance', 'presence', 'gate']


def read_parameters():
    text = open(os.path.join(ROOT, 'plugins', 'kurisu', 'Parameters.hpp')).read()
    row = re.compile(r'P\((\w+),\s*"(\w+)",\s*"([^"]+)",\s*(\w+),\s*(\w+),\s*"([^"]*)",\s*'
                     r'([-\d.]+),\s*([-\d.]+),\s*([-\d.]+),\s*"([^"]*)"\)')
    keys = ('id', 'symbol', 'name', 'group', 'kind', 'unit', 'min', 'max', 'def', 'labels')
    params = [dict(zip(keys, m)) for m in row.findall(text)]
    ids = re.findall(r'\bg[A-Z]\w+', re.search(r'enum Group \{(.*?)\}', text).group(1))
    names = re.findall(r'"([^"]+)"', re.search(r'kGroupName\[.*?=\s*\{(.*?)\}', text).group(1))
    symbols = re.findall(r'"([^"]+)"', re.search(r'kGroupSymbol\[.*?=\s*\{(.*?)\}', text).group(1))
    return params, dict(zip(ids, zip(symbols, names)))


def control_port(index, p, groups):
    out = p['kind'] == 'Meter'
    default, name = ('1', 'Enabled') if p['kind'] == 'Enabled' else (p['def'], p['name'])
    lines = ['a lv2:%s , lv2:ControlPort' % ('OutputPort' if out else 'InputPort'),
             'lv2:index %d' % index, 'lv2:symbol "%s"' % p['symbol'], 'lv2:name "%s"' % name,
             'lv2:minimum %s' % p['min'], 'lv2:maximum %s' % p['max']]
    if not out:
        lines.insert(4, 'lv2:default %s' % default)
    props = {'Toggle': 'lv2:integer , lv2:toggled', 'Enabled': 'lv2:integer , lv2:toggled',
             'Choice': 'lv2:integer , lv2:enumeration', 'LogKnob': 'pprops:logarithmic'}.get(p['kind'])
    if props:
        lines.append('lv2:portProperty ' + props)
    if p['kind'] == 'Choice':
        lines.append('lv2:scalePoint ' + ' , '.join('[ rdfs:label "%s" ; rdf:value %d ]' % (label, i)
                                                    for i, label in enumerate(p['labels'].split('|'))))
    if p['unit']:
        lines.append('units:unit units:' + UNITS[p['unit']])
    if p['kind'] == 'Enabled':
        lines.append('lv2:designation lv2:enabled')
    if p['group'] in groups:
        lines.append('pg:group <%s#portGroup_%s>' % (URI, groups[p['group']][0]))
    return '[\n        ' + ' ;\n        '.join(lines) + '\n    ]'


def plugin_ttl(params, groups):
    ports = ['[\n        a lv2:%s , lv2:AudioPort ;\n        lv2:index %d ;\n        lv2:symbol "%s" ;\n        lv2:name "%s"\n    ]' % t
             for t in (('InputPort', 0, 'in', 'In'), ('OutputPort', 1, 'out_l', 'Out L'), ('OutputPort', 2, 'out_r', 'Out R'))]
    ports.append('''[
        a lv2:InputPort , atom:AtomPort ;
        lv2:index 3 ;
        lv2:symbol "lv2_events_in" ;
        lv2:name "Events Input" ;
        atom:bufferType atom:Sequence ;
        atom:supports time:Position , patch:Message ;
        lv2:designation lv2:control ;
        rsz:minimumSize 2048
    ]''')
    ports.append('''[
        a lv2:OutputPort , atom:AtomPort ;
        lv2:index 4 ;
        lv2:symbol "lv2_events_out" ;
        lv2:name "Events Output" ;
        atom:bufferType atom:Sequence ;
        atom:supports patch:Message ;
        lv2:designation lv2:control ;
        rsz:minimumSize 2048
    ]''')
    ports += [control_port(AUDIO_AND_EVENTS + i, p, groups) for i, p in enumerate(params)]
    text = PREFIXES
    for i, (symbol, name) in enumerate(groups.values()):
        text += '\n<%s#portGroup_%s>\n    a pg:InputGroup ;\n    lv2:index %d ;\n    lv2:name "%s" ;\n    lv2:symbol "%s" .\n' % (URI, symbol, i, name, symbol)
    # The user's cab file. The built-in cab is its default, which puts it in MOD's list next to the user's files.
    text += '''
<%s#cab_ir>
    a lv2:Parameter ;
    rdfs:label "Cab IR" ;
    rdfs:comment "A WAV file to use instead of the built-in cab" ;
    rdfs:range atom:Path ;
    mod:fileTypes "cabsim" .
''' % URI
    return text + '''
<%s>
    a lv2:Plugin , lv2:SimulatorPlugin ;
    doap:name "Kurisu" ;
    doap:license <http://spdx.org/licenses/GPL-3.0-only.html> ;
    doap:maintainer [ foaf:name "Kurisu Amps" ; foaf:homepage <https://github.com/retr0type/kurisu-amps> ] ;
    rdfs:comment """Two-channel tube amp with five pedals: Boost, Comp, Chorus, Delay and Reverb.

Lead is a capture of a Peavey 6505+, Clean a capture of a Mesa Boogie Mark V, both from Chris Hale's own amps. Each channel keeps its own knobs. Press Calibrate on the panel once per channel and play hard for five seconds, so the amp hears the level it was captured at.

Made light for the MOD's processor: it runs the small network of each capture, a shortened cab response and an algorithmic reverb, so it sounds close to the original but not identical.

The built-in cab is part of the sound. To use another one, copy a WAV file to Speaker Cabinets IRs in MOD's file manager and pick it at the bottom left of the panel. Or turn Cab IR off and put a cabinet plugin after this one.

Ported by HLG Audio Labs from Kurisu 1.4.1 by Chris Hale, GPL-3.0. This is a modified version, not the original.""" ;
    lv2:minorVersion 2 ;
    lv2:microVersion 4 ;
    lv2:optionalFeature lv2:hardRTCapable ;
    lv2:requiredFeature <http://lv2plug.in/ns/ext/options#options> ,
                        <http://lv2plug.in/ns/ext/urid#map> , work:schedule ;
    lv2:extensionData <http://lv2plug.in/ns/ext/options#interface> , state:interface , work:interface ;
    patch:writable <%s#cab_ir> ;
    state:state [ <%s#cab_ir> <resources/Kurisu-cab.wav> ] ;
    lv2:port %s .
''' % (URI, URI, URI, ' , '.join(ports))


def read_presets(folder, params):
    known = {p['symbol']: p for p in params}
    presets = []
    for path in sorted(glob.glob(os.path.join(folder, 'presets', '*.xml'))):
        root = ET.parse(path).getroot()
        values = {PRESET_PORTS[e.get('id')]: float(e.get('value')) for e in root.iter('PARAM') if e.get('id') in PRESET_PORTS}
        for channel, attribute in (('lead', 'fix20LeadSet'), ('clean', 'fix20CleanSet')):
            for knob, v in zip(CHANNEL_KNOBS, root.get(attribute).split(',')):
                values['%s_%s' % (channel, knob)] = float(v)
        for symbol, v in values.items():
            assert float(known[symbol]['min']) <= v <= float(known[symbol]['max']), (path, symbol, v)
        order = [p['symbol'] for p in params if p['symbol'] in values]
        presets.append((root.get('presetName'), [(s, values[s]) for s in order]))
    return presets


def preset_uri(name):
    return '%s#preset_%s' % (URI, re.sub(r'\W+', '_', name))


def presets_ttl(presets):
    text = PREFIXES
    for name, values in presets:
        ports = ' ,\n        '.join('[ lv2:symbol "%s" ; pset:value %g ]' % v for v in values)
        text += '\n<%s>\n    a pset:Preset ;\n    lv2:appliesTo <%s> ;\n    rdfs:label "%s" ;\n    lv2:port\n        %s .\n' % (preset_uri(name), URI, name, ports)
    return text


def manifest_ttl(presets):
    text = PREFIXES + '''
<%s>
    a lv2:Plugin , lv2:SimulatorPlugin ;
    lv2:binary <kurisu_dsp.so> ;
    rdfs:seeAlso <kurisu.ttl> , <modgui.ttl> .
''' % URI
    for name, _ in presets:
        text += '\n<%s>\n    a pset:Preset ;\n    lv2:appliesTo <%s> ;\n    rdfs:label "%s" ;\n    rdfs:seeAlso <presets.ttl> .\n' % (preset_uri(name), URI, name)
    return text


def modgui_ttl(params):
    controls = [p for p in params if p['kind'] not in ('Meter', 'Enabled')]
    ports = ' ,\n        '.join('[ lv2:index %d ; lv2:symbol "%s" ; lv2:name "%s" ]' % (i, p['symbol'], p['name']) for i, p in enumerate(controls))
    return PREFIXES + '''
<%s>
    modgui:gui [
        modgui:resourcesDirectory <modgui> ;
        modgui:iconTemplate <modgui/icon-kurisu.html> ;
        modgui:stylesheet <modgui/stylesheet-kurisu.css> ;
        modgui:javascript <modgui/script-kurisu.js> ;
        modgui:screenshot <modgui/screenshot-kurisu.png> ;
        modgui:thumbnail <modgui/thumbnail-kurisu.png> ;
        modgui:brand "Kurisu Amps" ;
        modgui:label "Kurisu" ;
        modgui:monitoredOutputs [ lv2:symbol "in_level" ] ;
        modgui:port
        %s
    ] .
''' % (URI, ports)


def main():
    params, groups = read_parameters()
    presets = read_presets(sys.argv[1], params)
    os.makedirs(BUNDLE, exist_ok=True)
    for name, text in (('kurisu.ttl', plugin_ttl(params, groups)), ('presets.ttl', presets_ttl(presets)),
                       ('manifest.ttl', manifest_ttl(presets)), ('modgui.ttl', modgui_ttl(params))):
        body = text[len(PREFIXES):]
        used = [line for line in PREFIXES.splitlines(True) if line.split()[1] in body]
        open(os.path.join(BUNDLE, name), 'w').write(''.join(used) + body)
    print('%d control ports, %d groups, %d presets' % (len(params), len(groups), len(presets)))


if __name__ == '__main__':
    main()
