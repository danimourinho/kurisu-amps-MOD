// The small parts of the signal path: smoothing, filters, gate, compressor, delay lines.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

static inline float dbToGain(float db) { return std::pow(10.0f, db * 0.05f); }
static inline float onePole(float seconds, float sr) { return 1.0f - std::exp(-1.0f / (seconds * sr)); }

// log2/exp2 for the compressor's per-sample gain curve: within 0.01 dB, no libm calls.
static inline float fastLog2(float x)
{
    union { float f; int32_t i; } u = { x };
    const float e = (float)((u.i >> 23) - 127);
    u.i = (u.i & 0x7fffff) | 0x3f800000;
    const float m = u.f;
    return e + (m - 1.0f) * (2.524674f + (-1.578455f + (0.576653f - 0.084321f * m) * m) * m);
}
static inline float fastExp2(float x)
{
    const float fl = std::floor(x), f = x - fl;
    union { int32_t i; float f; } u = { ((int32_t)std::max(fl, -126.0f) + 127) << 23 };
    return u.f * (1.0f + f * (0.695976f + f * (0.224940f + f * 0.079020f)));
}

// A control value gliding to its target (one-pole), landing exactly on it.
struct Glide {
    float now = 0.0f, target = 0.0f, coef = 1.0f;
    void setTime(float seconds, float sr) { coef = onePole(seconds, sr); }
    void snap() { now = target; }
    float next() { return now += coef * (target - now); }
    void land(float eps = 1e-4f) { if (std::fabs(target - now) < eps) now = target; }   // once per chunk
    bool still() const { return now == target; }
};

// The shelving and peak filters of the original (RBJ forms, as in JUCE).
struct Biquad {
    enum Type { LowShelf, Peak, HighShelf };
    float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, s1 = 0, s2 = 0;

    void set(Type type, float sr, float hz, float q, float db)
    {
        const float A = dbToGain(0.5f * db), w = 6.2831853f * std::min(hz, 0.49f * sr) / sr;
        const float c = std::cos(w), s = std::sin(w);
        float a0;
        if (type == Peak) {
            const float alpha = 0.5f * s / q;
            b0 = 1 + alpha * A; b1 = -2 * c; b2 = 1 - alpha * A;
            a0 = 1 + alpha / A; a1 = -2 * c; a2 = 1 - alpha / A;
        } else {
            const float k = type == LowShelf ? c : -c, beta = s * std::sqrt(A) / q;   // a high shelf is a low shelf mirrored
            const float sign = type == LowShelf ? 1.0f : -1.0f;
            b0 = A * ((A + 1) - (A - 1) * k + beta);
            b1 = sign * 2 * A * ((A - 1) - (A + 1) * k);
            b2 = A * ((A + 1) - (A - 1) * k - beta);
            a0 = (A + 1) + (A - 1) * k + beta;
            a1 = sign * -2 * ((A - 1) + (A + 1) * k);
            a2 = (A + 1) + (A - 1) * k - beta;
        }
        const float g = 1.0f / a0;
        b0 *= g; b1 *= g; b2 *= g; a1 *= g; a2 *= g;
    }
    void process(float* x, int n)
    {
        float z1 = s1, z2 = s2;
        for (int i = 0; i < n; ++i) {
            const float in = x[i], y = b0 * in + z1;
            z1 = b1 * in - a1 * y + z2;
            z2 = b2 * in - a2 * y;
            x[i] = y;
        }
        s1 = z1; s2 = z2;
    }
    void reset() { s1 = s2 = 0.0f; }
};

// Peak follower with a 30 ms hold; opens in 0.5 ms, closes in 10 ms.
struct Gate {
    float env = 0.0f, gain = 1.0f, decay = 0.0f, open = 0.0f, close = 0.0f;
    void prepare(float sr)
    {
        decay = std::exp(-1.0f / (0.030f * sr));
        open = onePole(0.0005f, sr); close = onePole(0.010f, sr);
        env = 0.0f; gain = 1.0f;
    }
    // threshold 0 = never closes
    void process(float* x, int n, float threshold)
    {
        for (int i = 0; i < n; ++i) {
            env = std::max(std::fabs(x[i]), env * decay);
            const float t = env >= threshold ? 1.0f : 0.0f;
            gain += (t - gain) * (t > gain ? open : close);
            x[i] *= gain;
        }
    }
};

// Feed-forward, hard knee; the gain itself is smoothed with the same times as the detector.
struct Compressor {
    float env = 0.0f, gain = 1.0f;
    void process(float* x, int n, float thrDb, float ratio, float attack, float release, float makeup, Glide& on)
    {
        const float thr = dbToGain(thrDb), invThr = 1.0f / thr, slope = 1.0f / ratio - 1.0f;
        for (int i = 0; i < n; ++i) {
            const float a = std::fabs(x[i]);
            env += (a - env) * (a > env ? attack : release);
            const float t = env > thr && slope < 0.0f ? fastExp2(slope * fastLog2(env * invThr)) : 1.0f;
            gain += (t - gain) * (t < gain ? attack : release);
            x[i] *= 1.0f + on.next() * (gain * makeup - 1.0f);
        }
    }
};

// Ring buffer with linear interpolation. Allocated once, in the constructor.
class DelayLine {
public:
    explicit DelayLine(float seconds, float sr)
    {
        size_t n = 1;
        while (n < (size_t)(seconds * sr) + 4) n <<= 1;
        fBuf.assign(n, 0.0f);
        fMask = (uint32_t)n - 1;
    }
    void clear() { std::fill(fBuf.begin(), fBuf.end(), 0.0f); }
    void write(float x) { fPos = (fPos + 1) & fMask; fBuf[fPos] = x; }
    // 0 = the sample written last
    float read(float samples) const
    {
        const uint32_t i = (uint32_t)samples;
        const float t = samples - (float)i, a = fBuf[(fPos - i) & fMask], b = fBuf[(fPos - i - 1) & fMask];
        return a + t * (b - a);
    }
private:
    std::vector<float> fBuf;
    uint32_t fMask = 0, fPos = 0;
};

// Sine for the slow modulators, one step per sample without calling sin().
struct SineLfo {
    float s = 0.0f, c = 1.0f;
    void reset() { s = 0.0f; c = 1.0f; }
    void setRate(float hz, float sr) { const float w = 6.2831853f * hz / sr; ds = std::sin(w); dc = std::cos(w); }
    float next()
    {
        const float s0 = s;
        s = s * dc + c * ds;
        c = c * dc - s0 * ds;
        return s0;
    }
    void renormalise() { const float g = 1.5f - 0.5f * (s * s + c * c); s *= g; c *= g; }   // once per chunk
    float ds = 0.0f, dc = 1.0f;
};
