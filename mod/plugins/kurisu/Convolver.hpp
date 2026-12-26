// Zero-latency convolution for short responses (a cab), in partitions of 128 samples.
#pragma once
#include "Simd.hpp"
#include <algorithm>
#include <cmath>
#include <vector>

// Real FFT of N samples (power of two) through a complex Stockham FFT of N/2.
// Spectra are split re[]/im[] of N/2 floats; im[0] carries the Nyquist bin.
class RealFft {
public:
    explicit RealFft(int size) : N(size), H(size / 2), fCos(H), fSin(H), fA(2 * H), fB(2 * H)
    {
        for (int i = 0; i < H; ++i) {
            fCos[i] = (float)std::cos(2.0 * M_PI * i / N);
            fSin[i] = (float)std::sin(2.0 * M_PI * i / N);
        }
    }

    void forward(const float* x, float* re, float* im)
    {
        float* ar = fA.data(); float* ai = ar + H;
        for (int i = 0; i < H; ++i) { ar[i] = x[2 * i]; ai[i] = x[2 * i + 1]; }
        const float* z = transform();
        const float* zr = z; const float* zi = z + H;
        re[0] = zr[0] + zi[0];
        im[0] = zr[0] - zi[0];
        for (int k = 1; k < H; ++k) {
            const int m = H - k;
            const float er = 0.5f * (zr[k] + zr[m]), ei = 0.5f * (zi[k] - zi[m]);
            const float dr = 0.5f * (zi[k] + zi[m]), di = 0.5f * (zr[m] - zr[k]);
            re[k] = er + fCos[k] * dr + fSin[k] * di;
            im[k] = ei + fCos[k] * di - fSin[k] * dr;
        }
    }

    // Scaled by 1/N, so inverse(forward(x)) == x.
    void inverse(const float* re, const float* im, float* x)
    {
        float* ar = fA.data(); float* ai = ar + H;
        const float g = 1.0f / (float)N;
        // conjugate in, conjugate out: the same forward transform does the inverse
        ar[0] = g * (re[0] + im[0]);
        ai[0] = -g * (re[0] - im[0]);
        for (int k = 1; k < H; ++k) {
            const int m = H - k;
            const float er = re[k] + re[m], ei = im[k] - im[m];
            const float dr = re[k] - re[m], di = im[k] + im[m];
            const float or_ = fCos[k] * dr - fSin[k] * di, oi = fCos[k] * di + fSin[k] * dr;
            ar[k] = g * (er - oi);
            ai[k] = -g * (ei + or_);
        }
        const float* z = transform();
        for (int i = 0; i < H; ++i) { x[2 * i] = z[i]; x[2 * i + 1] = -z[H + i]; }
    }

    const int N, H;

private:
    const float* transform()
    {
        float* a = fA.data(); float* b = fB.data();
        for (int n = H, s = 1; n > 1; n >>= 1, s <<= 1) {
            const int m = n / 2;
            for (int p = 0; p < m; ++p) {
                const float wr = fCos[2 * p * s], wi = -fSin[2 * p * s];
                const float* __restrict ar = a + s * p;       const float* __restrict ai = ar + H;
                const float* __restrict br = a + s * (p + m); const float* __restrict bi = br + H;
                float* __restrict cr = b + s * 2 * p;         float* __restrict ci = cr + H;
                float* __restrict dr = b + s * (2 * p + 1);   float* __restrict di = dr + H;
                if (s >= 4) {
                    for (int q = 0; q < s; q += 4) {
                        const v4f xr = loadu(ar + q), xi = loadu(ai + q), yr = loadu(br + q), yi = loadu(bi + q);
                        const v4f tr = xr - yr, ti = xi - yi;
                        storeu(cr + q, xr + yr); storeu(ci + q, xi + yi);
                        storeu(dr + q, tr * wr - ti * wi); storeu(di + q, tr * wi + ti * wr);
                    }
                } else {
                    for (int q = 0; q < s; ++q) {
                        const float tr = ar[q] - br[q], ti = ai[q] - bi[q];
                        cr[q] = ar[q] + br[q]; ci[q] = ai[q] + bi[q];
                        dr[q] = tr * wr - ti * wi; di[q] = tr * wi + ti * wr;
                    }
                }
            }
            std::swap(a, b);
        }
        return a;
    }

    std::vector<float> fCos, fSin, fA, fB;
};

class Convolver {
public:
    static const int B = 128;                      // partition length

    explicit Convolver(const std::vector<float>& response)
        : fFft(2 * B), fCount(((int)response.size() + B - 1) / B),
          fH((size_t)fCount * 2 * B, 0.0f), fX((size_t)fCount * 2 * B, 0.0f)
    {
        for (int p = 0; p < fCount; ++p) {
            float h[2 * B] = {};
            std::copy(response.begin() + p * B, response.begin() + std::min((p + 1) * B, (int)response.size()), h);
            fFft.forward(h, &fH[(size_t)p * 2 * B], &fH[(size_t)p * 2 * B + B]);
        }
    }

    void process(const float* in, float* out, int n)
    {
        while (n > 0) {
            if (fPos == 0) sumPastPartitions();
            const int m = std::min(n, B - fPos);
            std::copy(in, in + m, fIn + B + fPos);

            // The current partition so far, zeros after it: exact for the samples we have.
            float now[2 * B], sum[2 * B], time[2 * B];
            fFft.forward(fIn, now, now + B);
            std::copy(fPast, fPast + 2 * B, sum);
            multiplyAdd(sum, now, fH.data());
            fFft.inverse(sum, sum + B, time);
            std::copy(time + B + fPos, time + B + fPos + m, out);

            fPos += m; in += m; out += m; n -= m;
            if (fPos == B) {
                fNewest = fNewest == 0 ? fCount - 1 : fNewest - 1;
                std::copy(now, now + 2 * B, fX.begin() + (size_t)fNewest * 2 * B);
                std::copy(fIn + B, fIn + 2 * B, fIn);
                std::fill(fIn + B, fIn + 2 * B, 0.0f);
                fPos = 0;
            }
        }
    }

private:
    void sumPastPartitions()
    {
        std::fill(fPast, fPast + 2 * B, 0.0f);
        for (int p = 1; p < fCount; ++p) {
            int x = fNewest + p - 1;
            if (x >= fCount) x -= fCount;
            multiplyAdd(fPast, &fX[(size_t)x * 2 * B], &fH[(size_t)p * 2 * B]);
        }
    }

    // sum += X * H, for spectra laid out as re[B] im[B] with the Nyquist bin in im[0]
    static void multiplyAdd(float* a, const float* X, const float* H)
    {
        const float dc = a[0] + X[0] * H[0], nyquist = a[B] + X[B] * H[B];
        for (int i = 0; i < B; i += 4) {
            const v4f xr = loadu(X + i), xi = loadu(X + B + i), hr = loadu(H + i), hi = loadu(H + B + i);
            storeu(a + i,     loadu(a + i)     + xr * hr - xi * hi);
            storeu(a + B + i, loadu(a + B + i) + xr * hi + xi * hr);
        }
        a[0] = dc; a[B] = nyquist;
    }

    RealFft fFft;
    const int fCount;
    std::vector<float> fH, fX;                     // spectra of the response, and of the past input
    float fIn[2 * B] = {}, fPast[2 * B] = {};
    int   fPos = 0, fNewest = 0;
};
