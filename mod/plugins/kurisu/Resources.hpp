// Reads cab responses: the original plugin's from the bundle, or one of the user's files.
// Slow, so never called from run().
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

static inline bool readFile(const std::string& path, std::string& data)
{
    const size_t kMost = 32 << 20;                 // a cab response is far smaller; don't fill the unit's memory
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) return false;
    char buf[16384];
    size_t n;
    data.clear();
    while (data.size() < kMost && (n = std::fread(buf, 1, sizeof(buf), f)) > 0) data.append(buf, n);
    std::fclose(f);
    return true;
}

// The first second of a WAV file's first channel (16, 24 or 32-bit PCM, or 32-bit float),
// without the silence before it, at the unit's sample rate. Empty if the file can't be used.
static inline std::vector<float> loadWav(const std::string& path, float sampleRate)
{
    std::string d;
    std::vector<float> x;
    if (!readFile(path, d) || d.size() < 44 || d.compare(0, 4, "RIFF") != 0) return x;
    const uint8_t* b = (const uint8_t*)d.data();
    auto u16 = [b](size_t i) { return (uint32_t)b[i] | (uint32_t)b[i + 1] << 8; };
    auto u32 = [&](size_t i) { return u16(i) | u16(i + 2) << 16; };

    enum { kPcm = 1, kFloat = 3, kExtensible = 0xFFFE };
    uint32_t format = 0, channels = 0, bits = 0, rate = 0;
    size_t data = 0, bytes = 0;
    for (size_t i = 12; i + 8 <= d.size(); i += (size_t)8 + u32(i + 4) + (u32(i + 4) & 1)) {
        if (d.compare(i, 4, "fmt ") == 0 && i + 24 <= d.size()) {
            format = u16(i + 8); channels = u16(i + 10); rate = u32(i + 12); bits = u16(i + 22);
            if (format == kExtensible && i + 34 <= d.size()) format = u16(i + 32);
        } else if (d.compare(i, 4, "data") == 0) {
            data = i + 8; bytes = std::min((size_t)u32(i + 4), d.size() - data);
            break;
        }
    }
    const bool pcm = format == kPcm && (bits == 16 || bits == 24 || bits == 32), real = format == kFloat && bits == 32;
    if (data == 0 || channels < 1 || rate < 8000 || rate > 768000 || !(pcm || real)) return x;

    const size_t step = bits / 8;
    auto sample = [&](size_t frame) {
        const size_t i = data + frame * channels * step;
        float v;
        if (real)            std::memcpy(&v, b + i, 4);
        else if (bits == 16) v = (float)(int16_t)u16(i) / 32768.0f;
        else if (bits == 24) v = (float)((int32_t)(u16(i) << 8 | (uint32_t)b[i + 2] << 24) >> 8) / 8388608.0f;
        else                 v = (float)(int32_t)u32(i) / 2147483648.0f;
        return v;
    };
    // drop anything under -80 dB at either end, as the original's convolution does
    size_t first = 0, end = bytes / (step * channels);
    while (first < end && std::fabs(sample(first)) < 1e-4f) ++first;
    end = std::min(end, first + rate);
    while (end > first && std::fabs(sample(end - 1)) < 1e-4f) --end;

    const size_t frames = end - first;
    x.resize(frames);
    for (size_t n = 0; n < frames; ++n) {
        x[n] = sample(first + n);
        if (!(std::fabs(x[n]) < 1e6f)) return std::vector<float>();      // not a number, or not audio
    }
    const double ratio = (double)rate / sampleRate;
    if (std::fabs(ratio - 1.0) < 1e-6) return x;

    // windowed-sinc resampling; the ratio keeps the filter's gain the same at the new rate
    const double cut = std::min(1.0, 1.0 / ratio), half = 16.0 / cut;
    std::vector<float> y((size_t)(frames / ratio));
    for (size_t n = 0; n < y.size(); ++n) {
        const double t = n * ratio;
        double sum = 0.0;
        for (long k = std::max(0L, (long)std::ceil(t - half)); k <= std::min((long)frames - 1, (long)(t + half)); ++k) {
            const double u = t - k, a = M_PI * cut * u;
            sum += x[(size_t)k] * (std::fabs(a) < 1e-9 ? 1.0 : std::sin(a) / a) * (0.5 + 0.5 * std::cos(M_PI * u / half));
        }
        y[n] = (float)(sum * cut * ratio);
    }
    return y;
}
