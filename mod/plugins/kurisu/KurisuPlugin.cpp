// Kurisu for MOD: a port of Chris Hale's Kurisu 1.4.1 amp sim (JUCE) to LV2.
// Ported by HLG Audio Labs.
// https://github.com/retr0type/kurisu-amps   GPL-3.0, like the original.
//
//   in -> trim -> gate -> Boost (capture) -> Comp -> gain -> amp capture (Lead or Clean)
//      -> tone stack -> cab -> doubler -> Chorus -> Delay -> Reverb -> mono/stereo -> Master -> out
//
// Made light for the MOD units, whose processor cache is small: the captures' small networks,
// a shorter cab response and an algorithmic reverb in place of the original's recorded one.
//
// Mono up to the cab, stereo after it. No added latency. Constants with a "measured"
// or "calibrated" note come from the original and are explained in its source.
#include "DistrhoPlugin.hpp"
#include "DistrhoPluginUtils.hpp"
#include "extra/ScopedDenormalDisable.hpp"

#include <cstring>
#include <mutex>
#include "Parameters.hpp"
#include "Captures.hpp"
#include "Resources.hpp"
#include "Cab.hpp"
#include "Reverb.hpp"
#include "Stages.hpp"

START_NAMESPACE_DISTRHO

enum { kLead, kClean, kChannels };
enum Tone { tLow, tMid, tHigh, tRes, tPres, kToneBands };

// The knob positions each amp was captured at: a tone knob there does nothing (0 dB).
static const float kCaptured[kChannels][kToneBands] = {
    { 5.9f, 3.7f, 5.9f, 8.2f, 8.3f },    // Peavey 6505+, lead channel
    { 3.0f, 2.0f, 7.0f, 5.0f, 3.0f },    // Mesa Boogie Mark V, clean channel
};
static const float kToneDbPerUnit  = 1.5f;
static const float kCapturedGain   = 6.2f;     // unity; 3 dB per unit either side
static const float kGainDbPerUnit  = 3.0f;
static const float kCleanTrimDb    = 10.2f;    // measured: palm mutes as loud as on Lead
static const float kOutputTrimDb   = -13.0f;   // calibrated: the cab response runs hot
static const char* const kBuiltInCab = "Kurisu-cab.wav";
static const char* const kCabFile    = "cab_ir";      // the state that holds the user's file
static const uint32_t    kStateCount = 1;
static const int   kChunk          = 128;      // most frames the chain takes at once
static const float kReverbMaxWet   = 0.194f;   // calibrated: wet as loud as dry at 100 %
static const float kChorusCentreMs = 7.0f, kChorusSwingMs = 10.0f;   // JUCE's chorus at full depth
static const float kMaxDelayMs     = 2000.0f;
static const float kCabSeconds     = 0.04267f;    // 2048 samples at 48 kHz
static const int   kControlStep    = 32;       // samples between tone-filter updates while a knob moves

class KurisuPlugin : public Plugin
{
public:
    KurisuPlugin()
        : Plugin(kParameterCount, 0, kStateCount),
          fSr((float)getSampleRate()),
          fCab(fSr),
          fDoubler(0.045f, fSr),
          fChorus{ DelayLine(0.025f, fSr), DelayLine(0.025f, fSr) },
          fDelay{ DelayLine(0.001f * kMaxDelayMs + 0.01f, fSr), DelayLine(0.001f * kMaxDelayMs + 0.01f, fSr) },
          fPreDelay{ DelayLine(0.11f, fSr), DelayLine(0.11f, fSr) },
          fReverb(fSr)
    {
        for (int i = 0; i < kParameterCount; ++i) fParams[i] = kParams[i].def;

        fBuiltInCab = cabResponse(resourceDir() + kBuiltInCab);
        fLoaded = !fBuiltInCab.empty();
        if (fLoaded) fCab.set(fBuiltInCab);
        else         d_stderr2("Kurisu: could not read the cab response in %s", resourceDir().c_str());
    }

protected:
    const char* getLabel()       const override { return "Kurisu"; }
    const char* getDescription() const override { return "Two-channel tube amp with five pedals, from Neural Amp Modeler captures. Ported by HLG Audio Labs from Kurisu 1.4.1 by Chris Hale."; }
    const char* getMaker()       const override { return DISTRHO_PLUGIN_BRAND; }
    const char* getLicense()     const override { return "GPL-3.0-only"; }
    uint32_t    getVersion()     const override { return d_version(1, 0, 4); }
    int64_t     getUniqueId()    const override { return d_cconst('K', 'u', 'r', 'i'); }

    void initParameter(uint32_t index, Parameter& p) override
    {
        const ParamInfo& info = kParams[index];
        p.hints = kParameterIsAutomatable;
        if (info.kind == Enabled) { p.initDesignation(kParameterDesignationBypass); return; }
        if (info.kind == LogKnob) p.hints |= kParameterIsLogarithmic;
        if (info.kind == Toggle)  p.hints |= kParameterIsBoolean | kParameterIsInteger;
        if (info.kind == Choice)  p.hints |= kParameterIsInteger;
        if (info.kind == Meter)   p.hints  = kParameterIsOutput;
        p.name = info.name; p.symbol = info.symbol; p.unit = info.unit;
        p.ranges.min = info.min; p.ranges.max = info.max; p.ranges.def = info.def;
        if (info.group != gNone) p.groupId = info.group;
        if (info.kind == Choice) {
            const int count = (int)info.max + 1;
            p.enumValues.count = (uint8_t)count;
            p.enumValues.restrictedMode = true;
            p.enumValues.values = new ParameterEnumerationValue[count];
            const std::string labels = info.labels;
            for (int i = 0, at = 0; i < count; ++i) {
                const int end = (int)std::min(labels.find('|', at), labels.size());
                p.enumValues.values[i].label = labels.substr(at, end - at).c_str();
                p.enumValues.values[i].value = (float)i;
                at = end + 1;
            }
        }
    }

    void initPortGroup(uint32_t id, PortGroup& group) override
    {
        if (id < (uint32_t)kGroupCount) { group.name = kGroupName[id]; group.symbol = kGroupSymbol[id]; }
    }

    void initState(uint32_t, State& state) override
    {
        state.hints       = kStateIsFilenamePath;
        state.key         = kCabFile;
        state.label       = "Cab IR";
        state.description = "A WAV file to use instead of the built-in cab";
       #ifdef __MOD_DEVICES__
        state.fileTypes   = "cabsim";
       #endif
    }

    // The host calls this from its worker thread, or while it loads a pedalboard.
    void setState(const char* key, const char* path) override
    {
        if (!fLoaded || std::strcmp(key, kCabFile) != 0) return;
        const std::lock_guard<std::mutex> oneAtATime(fCabLoading);
        if (fCabPath == path) return;
        fCabPath = path;

        std::vector<float> response;
        if (!fCabPath.empty()) {
            response = cabResponse(fCabPath);
            if (response.empty()) d_stderr2("Kurisu: can't use %s, playing the built-in cab", path);
        }
        if (response.empty()) {
            fCab.set(fBuiltInCab);
            return;
        }
        // As loud as the built-in one, whatever level the file was saved at
        const float gain = std::sqrt(energy(fBuiltInCab) / energy(response));
        for (float& v : response) v *= gain;
        fCab.set(response);
    }

    float getParameterValue(uint32_t i) const override { return i < kParameterCount ? fParams[i] : 0.0f; }
    void  setParameterValue(uint32_t i, float v) override { if (i < kParameterCount) fParams[i] = v; }

    void activate() override
    {
        for (Glide* g : { &fDry, &fBoostOn, &fCompOn, &fCabOn, &fWide, &fChorusMix, &fDelayWet, &fReverbIn, &fReverbWet, &fMonoSum, &fMaster, &fTrim })
            g->setTime(0.010f, fSr);
        for (Glide& g : fEqDb) g.setTime(0.015f, fSr / kControlStep);
        fChorusDepth.setTime(0.050f, fSr);
        fDoublerTime.setTime(0.050f, fSr);
        fDelayTime.setTime(0.100f, fSr);      // glides like tape
        fPreDelayTime.setTime(0.050f, fSr);
        fGate.prepare(fSr);
        fComp = Compressor();
        for (Biquad& b : fEq) b.reset();
        fTiltLow.reset(); fTiltHigh.reset();
        fDoubler.clear();
        for (int c = 0; c < 2; ++c) { fChorus[c].clear(); fDelay[c].clear(); fPreDelay[c].clear(); fReverbLp[c] = 0.0f; }
        fReverb.clear();
        fChorusLfo.reset(); fDoublerLfo.reset();
        fDoublerLfo.setRate(0.13f, fSr);
        fMeter = 0.0f; fMeterHold = 0; fReverbTail = 0; fFade = 0;
        fFirst = true;
    }

    void run(const float** inputs, float** outputs, uint32_t frames) override
    {
        const ScopedDenormalDisable flushDenormals;
        const float* in = inputs[0];
        for (uint32_t at = 0; at < frames; at += kChunk) {
            const int n = (int)std::min(frames - at, (uint32_t)kChunk);
            float dry[kChunk];                     // the host may give us one buffer for in and out
            std::copy(in + at, in + at + n, dry);
            meter(dry, n);
            if (fLoaded) {
                readControls();
                processChunk(dry, outputs[0] + at, outputs[1] + at, n);
            } else {
                std::copy(dry, dry + n, outputs[0] + at);
                std::copy(dry, dry + n, outputs[1] + at);
            }
        }
    }

private:
    // The bundle's folder from the host or, failing that, from where this binary was loaded.
    std::string resourceDir() const
    {
        const char* const bundle = getBundlePath();
        std::string dir = bundle != nullptr ? bundle : "";
        if (dir.empty()) {
            dir = getBinaryFilename();
            dir.erase(dir.find_last_of('/') + 1);
        }
        return dir + "/resources/";
    }

    // A cab response cut to the length the unit can afford, with a fade at the end.
    // The built-in one has all but 1/2000 of its energy in there.
    std::vector<float> cabResponse(const std::string& path) const
    {
        std::vector<float> x = loadWav(path, fSr);
        const int most = (int)(kCabSeconds * fSr);
        if ((int)x.size() > most) {
            x.resize(most);
            for (int i = most - most / 4; i < most; ++i) x[i] *= (float)(most - i) / (float)(most / 4);
        }
        if (energy(x) < 1e-9f) x.clear();
        return x;
    }

    static float energy(const std::vector<float>& x)
    {
        float sum = 0.0f;
        for (float v : x) sum += v * v;
        return sum;
    }

    // ---- controls -------------------------------------------------------------------

    bool  on(Param p) const { return fParams[p] > 0.5f; }
    float channelKnob(int channel, Param lead) const { return fParams[lead + channel * (kCleanGain - kLeadGain)]; }

    void readControls()
    {
        const int channel = on(kChannel) ? kClean : kLead;
        fDry.target       = on(kBypass) ? 1.0f : 0.0f;
        fTrim.target      = dbToGainCached(0, channelKnob(channel, kLeadTrim));
        fBoostOn.target   = on(kBoostOn);
        fCompOn.target    = on(kCompOn);
        fCabOn.target     = on(kCab);
        fWide.target      = on(kStereo) && on(kDoublerOn);
        fMonoSum.target   = !on(kStereo);
        fDoublerTime.target = fParams[kDoublerTime] * 0.001f * fSr;
        fChorusMix.target   = on(kChorusOn) ? fParams[kChorusMix] : 0.0f;
        fChorusDepth.target = fParams[kChorusDepth];
        fDelayWet.target    = on(kDelayOn) ? fParams[kDelayMix] : 0.0f;
        fDelayTime.target   = delayMs() * 0.001f * fSr;
        fReverbIn.target    = on(kReverbOn);
        fReverbWet.target   = on(kReverbOn) ? kReverbMaxWet * fParams[kReverbLevel] * 0.01f : 0.0f;
        fPreDelayTime.target = fParams[kReverbPre] * 0.001f * fSr;
        const float m = fParams[kMaster] / 5.0f;
        fMaster.target    = m * m * dbToGainCached(1, kOutputTrimDb);
        for (int b = 0; b < kToneBands; ++b)
            fEqDb[b].target = (channelKnob(fChannel, (Param)(kLeadLow + b)) - kCaptured[fChannel][b]) * kToneDbPerUnit;

        if (fFirst) {                      // the first controls arrive with the first run(): no glide
            fFirst = false;
            for (Glide* g : { &fDry, &fTrim, &fBoostOn, &fCompOn, &fCabOn, &fWide, &fMonoSum, &fDoublerTime, &fChorusMix, &fChorusDepth,
                              &fDelayWet, &fDelayTime, &fReverbIn, &fReverbWet, &fPreDelayTime, &fMaster })
                g->snap();
            fChannel = wantedChannel();
            for (int b = 0; b < kToneBands; ++b)
                fEqDb[b].target = (channelKnob(fChannel, (Param)(kLeadLow + b)) - kCaptured[fChannel][b]) * kToneDbPerUnit;
            for (Glide& g : fEqDb) g.snap();
            fEqStale = true;
        }
    }

    float delayMs() const
    {
        if (!on(kDelaySync)) return fParams[kDelayTime];
        static const float beats[5] = { 1.0f, 0.5f, 0.75f, 0.25f, 2.0f };    // 1/4, 1/8, dotted 1/8, 1/16, 1/2
        const TimePosition& t = getTimePosition();
        const double bpm = t.bbt.valid && t.bbt.beatsPerMinute > 0.0 ? t.bbt.beatsPerMinute : 120.0;
        const int d = std::max(0, std::min(4, (int)(fParams[kDelayDiv] + 0.5f)));
        return std::max(1.0f, std::min(kMaxDelayMs, (float)(60000.0 / bpm) * beats[d]));
    }

    // pow() only when the knob has moved
    float dbToGainCached(int slot, float db)
    {
        if (db != fDb[slot]) { fDb[slot] = db; fGain[slot] = dbToGain(db); }
        return fGain[slot];
    }

    // ---- signal path ----------------------------------------------------------------

    void processChunk(const float* dry, float* outL, float* outR, int n)
    {
        float x[kChunk], R[kChunk];
        fDry.land();
        const bool resting = fDry.still() && fDry.now == 1.0f;       // bypassed and faded: rest the expensive half
        if (resting) {
            std::fill(x, x + n, 0.0f);
        } else {
            std::copy(dry, dry + n, x);
            frontEnd(x, n);
            amp(x, n);
            toneStack(x, n);
        }
        cab(x, n);
        doubler(x, R, n);
        chorus(x, R, n);
        delay(x, R, n);
        reverb(x, R, n);

        fMonoSum.land(); fMaster.land();
        for (int i = 0; i < n; ++i) {
            const float half = 0.5f * fMonoSum.next() * (R[i] - x[i]), g = fMaster.next(), d = fDry.next();
            outL[i] = d * dry[i] + (1.0f - d) * g * (x[i] + half);
            outR[i] = d * dry[i] + (1.0f - d) * g * (R[i] - half);
        }
    }

    // Trim, gate, Boost and Comp: everything before the amp.
    void frontEnd(float* x, int n)
    {
        const int channel = on(kChannel) ? kClean : kLead;
        for (int i = 0; i < n; ++i) x[i] *= fTrim.next();
        fTrim.land();
        const float amount = channelKnob(channel, kLeadGate);
        fGate.process(x, n, on(kGateOn) && amount > 0.0f ? dbToGainCached(2, -80.0f + 0.35f * amount) : 0.0f);

        if (fBoostOn.now > 0.0f || fBoostOn.target > 0.0f) {
            float y[kChunk];
            const float drive = dbToGainCached(3, fParams[kBoostDrive]), level = dbToGainCached(4, fParams[kBoostLevel]);
            for (int i = 0; i < n; ++i) y[i] = x[i] * drive;
            fBoost.process(y, y, n);
            const float tilt = fParams[kBoostTone] - 5.0f;
            if (tilt != fTilt) {
                fTilt = tilt;
                fTiltLow.set(Biquad::LowShelf, fSr, 250.0f, 0.7f, -tilt);
                fTiltHigh.set(Biquad::HighShelf, fSr, 2500.0f, 0.7f, tilt);
            }
            fTiltLow.process(y, n);
            fTiltHigh.process(y, n);
            for (int i = 0; i < n; ++i) x[i] += fBoostOn.next() * (y[i] * level - x[i]);
        }
        fBoostOn.land();

        if (fCompOn.now > 0.0f || fCompOn.target > 0.0f) {
            for (int k = 0; k < 2; ++k) {
                const float ms = fParams[k == 0 ? kCompAttack : kCompRelease];
                if (ms != fCompMs[k]) { fCompMs[k] = ms; fCompCoef[k] = onePole(0.001f * ms, fSr); }
            }
            fComp.process(x, n, fParams[kCompThr], std::max(1.0f, fParams[kCompRatio]), fCompCoef[0], fCompCoef[1],
                          dbToGainCached(5, fParams[kCompMakeup]), fCompOn);
        }
        fCompOn.land();
    }

    int wantedChannel() const { return on(kChannel) ? kClean : kLead; }

    // One amp runs at a time; a change of channel crossfades over 10 ms.
    void amp(float* x, int n)
    {
        if (fFade == 0 && wantedChannel() != fChannel) {
            fPrevious = fChannel; fChannel = wantedChannel();
            fFade = fFadeLength = std::max(1, (int)(0.010f * fSr));
        }
        float old[kChunk];
        if (fFade > 0) runAmp(fPrevious, x, old, n);
        runAmp(fChannel, x, x, n);
        if (fFade > 0)
            for (int i = 0; i < n && fFade > 0; ++i, --fFade)
                x[i] += (old[i] - x[i]) * (float)fFade / (float)fFadeLength;
    }

    void runAmp(int channel, const float* in, float* out, int n)
    {
        const float drive = dbToGainCached(6 + channel, (channelKnob(channel, kLeadGain) - kCapturedGain) * kGainDbPerUnit);
        const float level = channel == kClean ? dbToGainCached(8, kCleanTrimDb) : 1.0f;
        float driven[kChunk] = {};
        for (int i = 0; i < n; ++i) driven[i] = in[i] * drive;
        fAmp[channel].process(driven, out, n);
        for (int i = 0; i < n; ++i) out[i] *= level;
    }

    void toneStack(float* x, int n)
    {
        static const struct { Biquad::Type type; float hz, q; } spec[kToneBands] = {
            { Biquad::LowShelf, 200.0f, 0.707f }, { Biquad::Peak, 800.0f, 0.9f }, { Biquad::HighShelf, 3200.0f, 0.707f },
            { Biquad::LowShelf, 120.0f, 0.707f }, { Biquad::HighShelf, 4500.0f, 0.707f },
        };
        for (int at = 0; at < n; at += kControlStep) {
            const int m = std::min(kControlStep, n - at);
            for (int b = 0; b < kToneBands; ++b) {
                if (fEqStale || !fEqDb[b].still()) {
                    fEqDb[b].next();
                    fEqDb[b].land(0.005f);
                    fEq[b].set(spec[b].type, fSr, spec[b].hz, spec[b].q, fEqDb[b].now);
                }
                fEq[b].process(x + at, m);
            }
            fEqStale = false;
        }
    }

    void cab(float* x, int n)
    {
        float wet[kChunk];
        fCab.process(x, wet, n);           // always fed, so switching it on never replays old sound
        for (int i = 0; i < n; ++i) x[i] += fCabOn.next() * (wet[i] - x[i]);
        fCabOn.land();
    }

    // Left stays as it is; right is the same signal a few ms later, drifting slowly by 0.25 ms.
    void doubler(const float* L, float* R, int n)
    {
        const float depth = 0.00025f * fSr;
        for (int i = 0; i < n; ++i) {
            fDoubler.write(L[i]);
            const float late = fDoubler.read(std::max(0.0f, fDoublerTime.next() + depth * fDoublerLfo.next()));
            R[i] = L[i] + fWide.next() * (late - L[i]);
        }
        fWide.land(); fDoublerTime.land(0.01f);
        fDoublerLfo.renormalise();
    }

    void chorus(float* L, float* R, int n)
    {
        if (fParams[kChorusRate] != fChorusHz) {
            fChorusHz = fParams[kChorusRate];
            fChorusLfo.setRate(fChorusHz, fSr);
        }
        const float ms = 0.001f * fSr;
        const bool active = fChorusMix.now > 0.0f || fChorusMix.target > 0.0f;
        for (int i = 0; i < n; ++i) {
            fChorus[0].write(L[i]); fChorus[1].write(R[i]);
            if (!active) continue;
            const float d = ms * std::max(1.0f, kChorusCentreMs + kChorusSwingMs * fChorusDepth.next() * fChorusLfo.next());
            const float mix = fChorusMix.next();
            L[i] += mix * (fChorus[0].read(d) - L[i]);
            R[i] += mix * (fChorus[1].read(d) - R[i]);
        }
        fChorusMix.land(); fChorusDepth.land();
        fChorusLfo.renormalise();
    }

    // The lines keep running while the pedal is off, so switching on never replays old sound.
    void delay(float* L, float* R, int n)
    {
        const float fb = fParams[kDelayFb];
        for (int i = 0; i < n; ++i) {
            const float d = fDelayTime.next() - 1.0f, mix = fDelayWet.next();    // read before write: one sample less
            const float l = fDelay[0].read(d), r = fDelay[1].read(d);
            fDelay[0].write(L[i] + fb * l); fDelay[1].write(R[i] + fb * r);
            L[i] += mix * l; R[i] += mix * r;
        }
        fDelayWet.land(); fDelayTime.land(0.01f);
    }

    void reverb(float* L, float* R, int n)
    {
        // Switched off, it keeps running on silence until its tail is spent, then rests.
        if (on(kReverbOn)) fReverbTail = (int)((0.11f + Reverb::tailSeconds()) * fSr);
        else if (fReverbTail > 0) fReverbTail -= n;
        if (fReverbTail <= 0) return;

        if (fParams[kReverbDecay] != fDecayKnob) {
            fDecayKnob = fParams[kReverbDecay];
            fReverb.setDecay(fDecayKnob);
        }
        if (fParams[kReverbTone] != fToneKnob) {
            fToneKnob = fParams[kReverbTone];
            fToneCoef = fToneKnob >= 10.0f ? 1.0f : 1.0f - std::exp(-6.2831853f * 800.0f * std::pow(22.5f, fToneKnob * 0.1f) / fSr);
        }
        float l[kChunk], r[kChunk];
        for (int i = 0; i < n; ++i) {
            const float in = fReverbIn.next(), pre = fPreDelayTime.next();
            fPreDelay[0].write(in * L[i]); fPreDelay[1].write(in * R[i]);
            l[i] = fPreDelay[0].read(pre); r[i] = fPreDelay[1].read(pre);
        }
        fReverb.process(l, r, n);
        for (int i = 0; i < n; ++i) {
            const float wet = fReverbWet.next();
            fReverbLp[0] += fToneCoef * (l[i] - fReverbLp[0]);
            fReverbLp[1] += fToneCoef * (r[i] - fReverbLp[1]);
            L[i] += wet * fReverbLp[0];
            R[i] += wet * fReverbLp[1];
        }
        fReverbIn.land(); fReverbWet.land(1e-5f); fPreDelayTime.land(0.01f);
    }

    // Raw input peak for the face's meter: held for 100 ms so the browser can't miss it, then falling.
    void meter(const float* x, int n)
    {
        float peak = 0.0f;
        for (int i = 0; i < n; ++i) peak = std::max(peak, std::fabs(x[i]));
        if (peak >= fMeter) { fMeter = peak; fMeterHold = (int)(0.100f * fSr); }
        else if (fMeterHold > 0) fMeterHold -= n;
        else fMeter = std::max(peak, fMeter * std::exp(-(float)n / (0.110f * fSr)));
        const float db = fMeter > 1e-3f ? 20.0f * std::log10(fMeter) : -60.0f;
        fParams[kInLevel] = std::min(12.0f, std::floor(db * 10.0f + 0.5f) * 0.1f);
    }

    // ---- state ----------------------------------------------------------------------

    float fParams[kParameterCount];
    const float fSr;
    bool  fLoaded = false, fFirst = true;

    NamLite fAmp[kChannels] = { NamLite(kAmpCapture), NamLite(kCleanCapture) }, fBoost{ kBoostCapture };
    int fChannel = kLead, fPrevious = kLead, fFade = 0, fFadeLength = 1;

    Gate       fGate;
    Compressor fComp;
    float      fCompMs[2] = { -1.0f, -1.0f }, fCompCoef[2] = {};
    Biquad     fTiltLow, fTiltHigh, fEq[kToneBands];
    float      fTilt = 0.0f;
    Glide      fEqDb[kToneBands];
    bool       fEqStale = true;

    Cab fCab;
    std::vector<float> fBuiltInCab;
    std::string fCabPath;              // the user's file, or empty
    std::mutex  fCabLoading;

    float fDecayKnob = -1.0f, fToneKnob = -1.0f, fToneCoef = 1.0f, fReverbLp[2] = {};
    int   fReverbTail = 0;

    DelayLine fDoubler, fChorus[2], fDelay[2], fPreDelay[2];
    Reverb    fReverb;
    SineLfo   fChorusLfo, fDoublerLfo;
    float     fChorusHz = -1.0f;

    Glide fDry, fTrim, fBoostOn, fCompOn, fCabOn, fWide, fDoublerTime, fMonoSum, fChorusMix, fChorusDepth,
          fDelayWet, fDelayTime, fReverbIn, fReverbWet, fPreDelayTime, fMaster;
    float fDb[9] = {}, fGain[9] = { 1, 1, 1, 1, 1, 1, 1, 1, 1 };
    float fMeter = 0.0f;
    int   fMeterHold = 0;

    DISTRHO_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(KurisuPlugin)
};

Plugin* createPlugin() { return new KurisuPlugin(); }

END_NAMESPACE_DISTRHO
