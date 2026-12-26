# Kurisu for MOD

Chris Hale's amp sim [Kurisu 1.4.1](https://github.com/retr0type/kurisu-amps) as an LV2 plugin for the MOD Dwarf, Duo X and Duo. Two channels (Lead: Peavey 6505+, Clean: Mesa Boogie Mark V), five pedals (Boost, Comp, Chorus, Delay, Reverb), cab, doubler, and the original's panel with its three skins.

![Kurisu on MOD, Classic skin](mod/images/1-classic.jpg)

Ported by HLG Audio Labs. This is a modified version of Kurisu, not the original. GPL-3.0, like the original.

## Install

1. Connect the MOD over USB.
2. Open https://builder.mod.audio/buildroot in Chrome and upload [`mod/kurisu.mk`](mod/kurisu.mk). Keep the file name.
3. Wait for the build, then click Install. The build downloads the cab response from the original's repository.
4. Add the plugin, press Calibrate and play hard for five seconds. Do it once per channel.

## Your own cab IRs

1. In the MOD's file manager, put WAV files into "Speaker Cabinets IRs". Folders are fine.
2. Pick one in the CAB box at the bottom left of the amp, or in the plugin's settings. The pedalboard remembers it.
3. `Kurisu-cab.wav` in the same list is the built-in cab.

The plugin reads WAV only (16, 24 or 32 bit, any sample rate); with any other file it plays the built-in cab. It uses the left channel and the first 43 ms, and matches the loudness to the built-in cab. Presets leave the chosen file alone. The Cab IR button switches either cab off.

![The pedals](mod/images/4-pedals.jpg)

## What differs from the original

- **Lighter inside**, to fit the unit's processor. The amps and the Boost run the small ("lite") network of each capture where the original runs the large one; the large ones are not in the plugin at all. The cab response is cut to 43 ms, and the reverb is an algorithm tuned to the original's recorded room instead of a 1.9 second convolution.
- Lead and Clean each have their own knobs as separate controls; the panel shows the active channel's.
- POWER is the MOD's bypass.
- Delay Sync follows the pedalboard's tempo. TAP sets the delay time while Sync is off.
- Presets, MIDI control, tuner and tempo are the MOD's own, so the original's are gone. Its 8 factory presets are included; they leave Master alone.
- Not ported: Japanese texts, update check.

The plugin runs on a Dwarf and is still very heavy on the CPU: use it with its own effects as the whole rig. The Duo and Duo X builds have not been tried on real units. In a simulation of the Dwarf's processor the heaviest preset went from 72 % (1.0.0) to 12 % (1.0.1) to 9 % (1.0.2 to 1.0.4); a real unit reads higher.

## Sources

This repository holds only the MOD port. The paths below are inside `mod/`; run everything from there. The tools read the original's captures, presets and artwork, so give them a copy of it:

```sh
git clone https://github.com/retr0type/kurisu-amps
git -C kurisu-amps checkout e972e4a
```

| Path | What |
| --- | --- |
| `plugins/kurisu/` | The DSP (C++, DPF). `Parameters.hpp` is the one list of controls. |
| `bundle/kurisu.lv2/` | TTL files and the face. All written by the tools below, except `script-kurisu.js` and `FETCH.txt`. |
| `tools/make_captures.py <kurisu-amps>` | `Captures.hpp`: the small networks, taken from the original's capture files |
| `tools/make_ttl.py <kurisu-amps>` | TTL files and factory presets |
| `tools/make_face_art.py <kurisu-amps>`, `tools/make_face.py` | The face's images, HTML and CSS |
| `tests/test_kurisu.py`, `tests/test_face.py` | Sound (compared with renders of the original) and panel |

Built with the [MOD plugin playbook](https://github.com/Kiwooky/MOD-plugin-playbook):

```sh
<playbook>/tools/check.sh --src plugins/kurisu --bundle bundle/kurisu.lv2 --test tests/test_kurisu.py
PB_TOOLS=<playbook>/tools python3 tests/test_face.py
```

After changing the face, run the playbook's `render_face.py bundle/kurisu.lv2`, then `tools/shrink_shots.py`. Before every upload to a unit that already has the plugin, raise `getVersion()` in `KurisuPlugin.cpp` and `lv2:microVersion` in `make_ttl.py` together, or the MOD shows the old face.

## Credits

Amps, captures, artwork and original plugin: Chris Hale ([original project](https://github.com/retr0type/kurisu-amps), [Ko-fi](https://ko-fi.com/kurisuamps)). The capture engine (`NamA2.hpp`) follows the A2 network of [NeuralAmpModelerCore](https://github.com/sdatkinson/NeuralAmpModelerCore) by Steven Atkinson (MIT). Framework: [DPF](https://github.com/DISTRHO/DPF) (ISC).

## License

[GPL-3.0](LICENSE), like the original.
