# Changelog

## 1.0.4 (2026-12-26)

- Your own cab IRs: pick a WAV from the MOD's "Speaker Cabinets IRs" folder in the new CAB box on the amp. `Kurisu-cab.wav` is the built-in one.
- The valves glow on all three skins, a little brighter as you play, and go dark with POWER off. Only the browser draws this; the audio side does nothing for it.
- The HLG Audio Labs credit is now a metal plate under the badge, print in the pedals' title bar, and its own section on the About screen.
- Simulated load is the same as 1.0.3.

## 1.0.3 (2026-12-26)

- "Ported by HLG Audio Labs" and the HLG logo on every view of the panel; the credit is in the plugin's info too.

## 1.0.2 (2026-12-26)

- Fixed: the Effects and About screens did not open on a unit, and the skins, the calibration bar and the Stereo lighting did not change. The face's script set its classes on MOD's wrapper instead of on the face. The panel test now has that wrapper too.
- Fixed: the Power light could start dark on a plugin that was running.
- Only the small network of each capture is in the plugin. The original's capture files, which also hold the large ones, are no longer downloaded or installed.
- The capture engine needs fewer instructions and less cache: about a quarter less load in simulation with every pedal on.

## 1.0.1 (2026-12-25)

A much lighter version, because 1.0.0 went over 100 % CPU on the Dwarf when presets were selected.

- The reverb is now an algorithm (feedback delay network) tuned to the original's recorded room. It replaces the 1.9 second stereo convolution, which was the heaviest part.
- The amp and Boost networks keep their history in half precision and in exactly the length they need.
- The cab response is cut to 43 ms; what is left out is 33 dB down.
- The Full amp model and its control are gone. Lite is the only one.

## 1.0.0 (2026-12-24)

First MOD version, ported from Kurisu 1.4.1 (commit e972e4a).
