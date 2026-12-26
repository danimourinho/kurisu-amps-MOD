// The light reverb. The original convolves with a recorded response that is, measured, close to
// plain white noise fading by 60 dB in 1.5 s at every frequency, different on each side. A
// feedback delay network makes the same thing for a small part of the memory and work:
// four allpasses per side blur the input, eight delay lines feed each other.
//
// Every delay is longer than a chunk, so each step works on whole blocks.
#pragma once
#include "Simd.hpp"
#include <algorithm>
#include <cmath>
#include <vector>

class Reverb {
public:
    static const int kChunk = 128, kLines = 8, kBlurs = 4;

    explicit Reverb(float sr) : fSr(sr)
    {
        static const int line[kLines] = { 1031, 1181, 1367, 1511, 1709, 1931, 2203, 2477 };      // samples at 48 kHz
        static const int blur[2][kBlurs] = { { 149, 271, 457, 811 }, { 163, 293, 491, 769 } };
        for (int i = 0; i < kLines; ++i) fLine[i].init(line[i], sr);
        for (int c = 0; c < 2; ++c)
            for (int i = 0; i < kBlurs; ++i) fBlur[c][i].init(blur[c][i], sr);
        setDecay(10.0f);
    }

    void clear()
    {
        for (Loop& l : fLine) l.clear();
        for (int c = 0; c < 2; ++c) for (Loop& b : fBlur[c]) b.clear();
    }

    // 0 to 10 as on the original, which multiplies its response with (1 - t / 1.9 s) ^ (1.5 * (10 - knob)).
    void setDecay(float knob)
    {
        const float perSecond = 6.9078f / kSeconds + 1.5f * (10.0f - knob) / kRoomSeconds;
        for (int i = 0; i < kLines; ++i) fGain[i] = std::exp(-perSecond * (float)fLine[i].size() / fSr);
    }

    // Seconds until the tail is 90 dB down at full Decay.
    static float tailSeconds() { return 1.5f * kSeconds + 0.1f; }

    void process(float* L, float* R, int n)                 // n <= kChunk; replaces the signal with the reverb
    {
        float early[2][kPad], x[kLines][kPad];
        std::copy(L, L + n, early[0]);
        std::copy(R, R + n, early[1]);
        for (int c = 0; c < 2; ++c)
            for (Loop& b : fBlur[c]) allpass(b, early[c], n);
        for (int i = 0; i < kLines; ++i) fLine[i].read(x[i], n);

        for (int f = 0; f < n; f += 4) {
            v4f v[kLines];
            for (int i = 0; i < kLines; ++i) v[i] = loadu(x[i] + f) * fGain[i];
            const v4f l = loadu(early[0] + f), r = loadu(early[1] + f);
            storeu(early[0] + f, kEarly * l + kLate * (v[0] - v[1] + v[2] - v[3] + v[4] - v[5] + v[6] - v[7]));
            storeu(early[1] + f, kEarly * r + kLate * (v[0] + v[1] - v[2] - v[3] + v[4] + v[5] - v[6] - v[7]));
            for (int h = 4; h > 0; h >>= 1)                 // Hadamard matrix: every line into every line, no energy lost
                for (int i = 0; i < kLines; ++i)
                    if ((i & h) == 0) { const v4f a = v[i], b = v[i + h]; v[i] = a + b; v[i + h] = a - b; }
            for (int i = 0; i < kLines; ++i)
                storeu(x[i] + f, v[i] * 0.35355339f + ((i & 1) ? r : l) * ((i & 2) ? -0.5f : 0.5f));
        }
        for (int i = 0; i < kLines; ++i) fLine[i].replace(x[i], n);
        std::copy(early[0], early[0] + n, L);
        std::copy(early[1], early[1] + n, R);
    }

private:
    static constexpr float kSeconds = 1.53f, kRoomSeconds = 1.895f;
    static constexpr float kEarly = 2.6f, kLate = 1.85f;     // set so the whole is as loud as the original's response
    static const int kPad = kChunk + 4;

    // A delay as long as its buffer: read a block, then put the new one in its place.
    struct Loop {
        std::vector<float> data;
        int pos = 0;
        int  size() const { return (int)data.size(); }
        void init(int samples, float sr) { data.assign(std::max(kChunk + 1, (int)((float)samples * sr / 48000.0f)), 0.0f); }
        void clear() { std::fill(data.begin(), data.end(), 0.0f); }
        void read(float* out, int n) const
        {
            const int first = std::min(n, size() - pos);
            std::copy(data.begin() + pos, data.begin() + pos + first, out);
            std::copy(data.begin(), data.begin() + (n - first), out + first);
        }
        void replace(const float* in, int n)
        {
            const int first = std::min(n, size() - pos);
            std::copy(in, in + first, data.begin() + pos);
            std::copy(in + first, in + n, data.begin());
            pos += n;
            if (pos >= size()) pos -= size();
        }
    };

    static void allpass(Loop& b, float* x, int n)
    {
        float d[kPad];
        b.read(d, n);
        for (int f = 0; f < n; f += 4) {
            const v4f in = loadu(x + f), old = loadu(d + f), out = old - 0.6f * in;
            storeu(x + f, out);
            storeu(d + f, in + 0.6f * out);
        }
        b.replace(d, n);
    }

    const float fSr;
    Loop  fLine[kLines], fBlur[2][kBlurs];
    float fGain[kLines];
};
