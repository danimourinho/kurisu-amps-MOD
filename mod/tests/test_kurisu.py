#!/usr/bin/env python3
"""Sound tests, run by the playbook's tools/check.sh on the native and the Duo build.

tests/reference/*.wav are renders of the original Kurisu 1.4.1 (48 kHz, output halved, 16 bit)
of harmonic_pluck_train(48000, 1.5, level=0.3, every=0.5): the Lead channel at its defaults, and
Clean with Low 8 and Presence 6, with the Boost, and with the reverb at 50 %. The original runs the
captures' large networks and a recorded reverb, so the port comes close but cannot be identical.
"""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get('PB_TOOLS', ''))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import numpy as np
from scipy.io import wavfile
from lv2test import Plugin, check, done, db, rms, harmonic_pluck_train, tick_count, max_step
from make_ttl import read_parameters

PARAMS = read_parameters()[0]
DEFAULTS = {p['symbol']: float(p['def']) for p in PARAMS}
DEFAULTS['lv2_enabled'] = 1
CAB_FILE = 'urn:mod-cookbook:kurisu#cab_ir'
TEMP = tempfile.TemporaryDirectory()


def file_host():
    """The playbook's host has no worker, which a plugin that takes files requires: compile ours for the same machine."""
    command = os.environ['PB_HOST'].split()
    machine = next((m for m in ('aarch64', 'arm') if m in command[0]), '')
    compiler = {'aarch64': 'aarch64-linux-gnu-gcc', 'arm': 'arm-linux-gnueabihf-gcc'}.get(machine, 'gcc')
    src = os.path.join(os.environ.get('PB_CACHE', os.path.expanduser('~/.cache/mod-playbook')), 'dpf', 'distrho', 'src')
    command[-1] = os.path.join(TEMP.name, 'lv2host')
    subprocess.run([compiler, '-O2', '-I' + src, '-I' + src + '/lv2', os.path.join(HERE, 'lv2host.c'), '-o', command[-1], '-ldl'], check=True)
    return ' '.join(command)


p = Plugin([q['symbol'] for q in PARAMS], DEFAULTS, n_in=1, n_out=2, atom_in=1, atom_out=1, host=file_host())
sr = 48000
WARM = sr // 2                      # silence first, so the captures settle


def play(x, rate=sr, files=(), restore=None, **k):
    """files: [(sample, path)], picked while playing; restore: the path saved with the pedalboard."""
    events = [(s + WARM, symbol, v) for s, symbol, v in k.pop('events', ())]
    os.environ['PB_FILES'] = '|'.join([CAB_FILE] + ['%d=%s' % (s + WARM, path) for s, path in files])
    os.environ.pop('PB_RESTORE', None)
    if restore is not None:
        os.environ['PB_RESTORE'] = CAB_FILE + '=' + restore
    return p.run(np.concatenate([np.zeros(WARM), x]), rate, events=events, **k)[WARM:]


# The original's sound
x = harmonic_pluck_train(sr, 1.5, level=0.3, every=0.5)
x = x[:len(x) // 128 * 128]


def octaves(y):
    power, hz = np.abs(np.fft.rfft(y)) ** 2, np.fft.rfftfreq(len(y), 1 / sr)
    return np.array([10 * np.log10(power[(hz >= f) & (hz < 2 * f)].sum()) for f in (125, 250, 500, 1000, 2000, 4000)])


for name, limit, knobs in (('lead', -15, {}), ('clean', -20, dict(channel=1, clean_low=8, clean_presence=6)),
                           ('boost', -14, dict(channel=1, boost_on=1)), ('reverb', None, dict(channel=1, reverb_on=1, reverb_level=50))):
    want = wavfile.read(os.path.join(HERE, 'reference', name + '.wav'))[1] / 32767.0 * 2
    s = slice(sr // 10, None)
    got, want = play(x, **knobs)[s, 0], want[s]
    null, level = db(rms(got - want) / rms(want)), db(rms(got) / rms(want))
    tone = np.abs(octaves(got) - octaves(want)).max()
    check('%s: close to the original' % name, (limit is None or null < limit) and abs(level) < 1 and tone < 3,
          'null %.1f dB, level %+.1f dB, worst octave %.1f dB' % (null, level, tone))

# Bypass: dry at unity on both outputs, and no click on the way
x = 0.05 * np.sin(2 * np.pi * 196 * np.arange(int(1.6 * sr)) / sr)
y = play(x, channel=1, gate_on=0, events=[(int(0.5 * sr), 'lv2_enabled', 0), (int(1.2 * sr), 'lv2_enabled', 1)])
part = slice(int(0.6 * sr), int(1.19 * sr))
check('bypass is the dry signal', np.abs(y[part] - x[part, None]).max() < 1e-6)
check('bypass does not click', tick_count(y[:, 0], sr) == 0, '%d ticks' % tick_count(y[:, 0], sr))

# Switching anything while playing: no ticks. A held note, so there is nothing to hide behind.
t = np.arange(int(1.2 * sr)) / sr
tone = 0.05 * np.sin(2 * np.pi * 196 * t) * np.minimum(1, t / 0.05)
for name, knobs, events in (
        ('channel',    dict(gate_on=0), [(0.4, 'channel', 1), (0.8, 'channel', 0)]),
        ('pedals',     dict(gate_on=0, channel=1), [(0.3, 'boost_on', 1), (0.45, 'comp_on', 1), (0.6, 'chorus_on', 1), (0.75, 'delay_on', 1), (0.9, 'reverb_on', 1)]),
        ('cab, stereo, doubler', dict(gate_on=0, channel=1), [(0.3, 'stereo', 1), (0.5, 'doubler_on', 1), (0.7, 'cab', 0), (0.9, 'cab', 1)]),
        ('knobs',      dict(gate_on=0, channel=1, reverb_on=1, delay_on=1), [(0.3, 'clean_low', 9), (0.45, 'master', 2), (0.6, 'reverb_decay', 3), (0.75, 'delay_time', 500), (0.9, 'clean_trim', 6)])):
    y = play(tone, events=[(int(at * sr), s, v) for at, s, v in events], **knobs)
    n = max(tick_count(y[:, c], sr) for c in (0, 1))
    check('no ticks: %s' % name, n == 0 and np.isfinite(y).all(), '%d' % n)

# Delay: repeats where Time says, and where the pedalboard's tempo says with Sync on
click = np.zeros(int(1.3 * sr)); click[2400:2448] = 0.3 * np.hanning(48)
clean = dict(channel=1, gate_on=0, delay_on=1, delay_mix=0.5, delay_feedback=0)
for name, knobs, transport, want in (('Time', dict(delay_time=300), None, 300),
                                     ('Sync, 1/8. at 100 bpm', dict(delay_sync=1, delay_division=2), dict(bpm=100), 450)):
    y = play(click, transport=transport, **clean, **knobs)[:, 0]
    first = np.argmax(np.abs(y[:9600]))
    after = first + 4800 + np.argmax(np.abs(y[first + 4800:]))
    check('delay: ' + name, abs((after - first) / sr * 1000 - want) < 1.0, '%.1f ms' % ((after - first) / sr * 1000))

# Reverb tail: Decay shortens it, and mono output is the same on both sides
burst = np.concatenate([tone[:sr // 4] * np.hanning(sr // 4), np.zeros(sr)])
tails = [rms(play(burst, channel=1, gate_on=0, reverb_on=1, reverb_level=100, reverb_decay=d)[int(0.7 * sr):]) for d in (10, 3)]
check('reverb Decay shortens the tail', tails[1] < 0.5 * tails[0], '%.1f dB, %.1f dB' % (db(tails[0]), db(tails[1])))
y = play(burst, channel=1, reverb_on=1, chorus_on=1)
check('mono output: both sides equal', np.abs(y[:, 0] - y[:, 1]).max() < 1e-6)
y = play(burst, channel=1, reverb_on=1, stereo=1, doubler_on=1)
check('stereo output: sides differ', rms(y[:, 0] - y[:, 1]) > 0.1 * rms(y[:, 0]))

# The user's own cab file
def wav(name, data, rate=48000):
    path = os.path.join(TEMP.name, name)
    wavfile.write(path, rate, data)
    return path


rng = np.random.default_rng(3)
ir = rng.standard_normal(1200) * np.exp(-np.arange(1200) / 150.0)
ir[0] = 3
ir *= 0.5 / np.abs(ir).max()
built_in = os.path.join(os.path.dirname(os.environ['PB_SO']), 'resources', 'Kurisu-cab.wav')
quiet = dict(channel=1, gate_on=0)
x = harmonic_pluck_train(sr, 1.5, level=0.1, every=0.5)
x = x[:len(x) // 256 * 256]
stock = play(x, **quiet)[:, 0]
naked = play(x, cab=0, **quiet)[:, 0]
mine = play(x, restore=wav('float.wav', ir.astype('f4')), **quiet)[:, 0]
want = np.convolve(naked, ir)[:len(naked)]
s = slice(sr // 5, None)
want *= np.dot(want[s], mine[s]) / np.dot(want[s], want[s])
check('cab file: the amp through exactly that response', db(rms(mine[s] - want[s]) / rms(want[s])) < -60, 'null %.1f dB' % db(rms(mine[s] - want[s]) / rms(want[s])))
loud = [db(rms(play(x, restore=wav('gain.wav', (g * ir).astype('f4')), **quiet)[s, 0]) / rms(mine[s])) for g in (0.05, 1.9)]
check('cab file: same loudness however the file was saved', max(map(abs, loud)) < 0.1, '%+.2f, %+.2f dB' % tuple(loud))
stereo = np.stack([ir, rng.standard_normal(1200) * 0.1], 1)
formats = {'16 bit': (ir * 32767).round().astype('i2'), '32 bit': (ir * 2147483000).astype('i4'), 'stereo, left used': stereo.astype('f4'), '4 s long': np.concatenate([ir, np.zeros(4 * sr)]).astype('f4')}
for name, data in formats.items():
    null = db(rms(play(x, restore=wav('format.wav', data), **quiet)[s, 0] - mine[s]) / rms(mine[s]))
    check('cab file: %s' % name, null < -50, 'null %.1f dB' % null)
smooth = np.sin(2 * np.pi * 700 * np.arange(4410) / 44100) * np.exp(-np.arange(4410) / 200.0) * 0.5
as48 = np.sin(2 * np.pi * 700 * np.arange(4800) / 48000) * np.exp(-np.arange(4800) / 200.0 * 44100 / 48000) * 0.5
a, b = (play(x, restore=wav('rate.wav', v.astype('f4'), r), **quiet)[s, 0] for v, r in ((smooth, 44100), (as48, 48000)))
a, b = a[:-64], b[:-64]
null = min(db(rms(np.roll(a, k) - b) / rms(b)) for k in (-1, 0, 1))
check('cab file: recorded at 44.1 kHz', null < -25, 'null %.1f dB' % null)
y = play(x, files=[(0, wav('gone.wav', ir.astype('f4')) + '.missing')], **quiet)[:, 0]
check('cab file: missing, plays the built-in cab', np.abs(y - stock).max() < 1e-6)
open(os.path.join(TEMP.name, 'text.wav'), 'w').write('not a wav file, but long enough to be read as one ' * 9)
y = play(x, restore=os.path.join(TEMP.name, 'text.wav'), **quiet)[:, 0]
check('cab file: not a WAV, plays the built-in cab', np.abs(y - stock).max() < 1e-6)
y = play(x, files=[(0, wav('float.wav', ir.astype('f4'))), (sr // 2, built_in)], **quiet)[:, 0]
late = slice(int(0.7 * sr), None)
check('cab file: picking the built-in one brings it back', db(rms(y[late] - stock[late]) / rms(stock[late])) < -80)
y = play(tone, files=[(int(at * sr), path) for at, path in ((0.3, wav('float.wav', ir.astype('f4'))), (0.5, built_in), (0.7, wav('b.wav', smooth.astype('f4'), 44100)), (0.72, built_in), (0.74, wav('float.wav', ir.astype('f4'))))], **quiet)
check('no ticks: cab files', tick_count(y[:, 0], sr) == 0 and np.isfinite(y).all(), '%d' % tick_count(y[:, 0], sr))

# Silence, meter, torture
y = p.run(np.zeros(2 * sr), sr, lead_gain=10, boost_on=1, reverb_on=1)
check('silence in, silence out (gate on)', db(np.abs(y[sr:]).max()) < -80, '%.1f dBFS' % db(np.abs(y[sr:]).max()))
_, level = p.run(0.5 * np.sin(2 * np.pi * 200 * np.arange(sr) / sr), sr, trace='in_level')
check('input meter reads the peak', abs(level[-1] + 6.0) < 0.2, '%.1f dB' % level[-1])
top = {q['symbol']: float(q['max']) for q in PARAMS if q['kind'] in ('Knob', 'LogKnob', 'Toggle')}
top.update(comp_threshold=-40, delay_feedback=0.9, lead_trim=24)
noise = 0.9 * np.random.default_rng(1).standard_normal(sr)
for rate in (44100, 48000, 96000):
    y = p.run(noise, rate, stereo=1, **top)
    check('everything at maximum, %d Hz: finite' % rate, np.isfinite(y).all(), 'peak %.0f' % np.abs(y).max())

done()
