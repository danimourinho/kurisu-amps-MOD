// Neural Amp Modeler "A2" WaveNet, the "lite" size: 23 dilated convolution layers of 3 channels.
//
// Same maths as NeuralAmpModelerCore's NAM/standard/a2 (MIT), rewritten without
// Eigen, JSON or C++20 so it builds with MOD's toolchain.
//
// Layout: one ring buffer per layer and channel ("planar"), so every multiply
// works on four consecutive samples. The first samples of a ring are repeated
// after its end, so reads never have to wrap.
#pragma once
#include "Simd.hpp"
#include <algorithm>
#include <vector>

static const int kNamLayers   = 23;
static const int kNamHeadTaps = 16;
static const int kNamKernel[kNamLayers]   = { 6,6,6,6,6,6,6, 6,6,6,6,6,6,6, 15,15, 6,6,6,6,6,6,6 };
static const int kNamDilation[kNamLayers] = { 1,3,7,17,41,101,239, 1,3,7,17,41,101,239, 1,13, 1,3,7,17,41,101,239 };
static const int kNamWeights  = 1871;

class NamLite {
public:
    explicit NamLite(const float (&weights)[kNamWeights])
    {
        const float* w = weights;
        for (int i = 0; i < C; ++i) fIn[i] = *w++;
        for (int l = 0; l < kNamLayers; ++l) {
            Layer& L = fLayer[l];
            const int K = kNamKernel[l];
            for (int i = 0; i < C; ++i)
                for (int j = 0; j < C; ++j)
                    for (int k = 0; k < K; ++k)
                        L.conv[k][j][i] = *w++;
            for (int i = 0; i < C; ++i) L.bias[i] = *w++;
            for (int i = 0; i < C; ++i) L.mix[i] = *w++;
            for (int i = 0; i < C; ++i)
                for (int j = 0; j < C; ++j)
                    L.res[j][i] = *w++;
            for (int i = 0; i < C; ++i) L.resBias[i] = *w++;
            L.ring.init((K - 1) * kNamDilation[l]);
        }
        for (int j = 0; j < C; ++j)
            for (int k = 0; k < kNamHeadTaps; ++k)
                fHead[k][j] = *w++;
        fHeadBias  = *w++;
        fHeadScale = *w++;
        fHeadRing.init(kNamHeadTaps - 1);
        settle();
    }

    void process(const float* in, float* out, int n)
    {
        for (; n > 0; in += kBlock, out += kBlock, n -= kBlock) block(in, out, std::min(n, kBlock));
    }

private:
    static const int C = 3;            // channels
    static const int kBlock = 64;      // most frames at once: short blocks need less history, and so less cache
    // Vectors per tile: as many as the registers hold (32 on the Dwarf and Duo X, 16 on the Duo).
#if defined(__aarch64__)
    static const int kVec = 4;
#else
    static const int kVec = 2;
#endif
    static const int kTile = 4 * kVec;
    static const int kSpan = kBlock + 16;      // a block, and room for its last tile

    void block(const float* in, float* out, int n)
    {
        const int padded = (n + kTile - 1) & ~(kTile - 1);   // whole tiles; the extra frames are thrown away
        for (int f = 0; f < n; ++f) fCond[f] = in[f];
        for (int f = n; f < padded; ++f) fCond[f] = 0.0f;
        for (int c = 0; c < C; ++c) {
            for (int f = 0; f < padded; ++f) fX[c][f] = fIn[c] * fCond[f];
            std::memset(fSum[c], 0, sizeof(float) * padded);
        }
        for (int l = 0; l < kNamLayers; ++l) {
            fLayer[l].ring.write(fX, n);
            if (kNamKernel[l] == 6) layer<6>(fLayer[l], kNamDilation[l], n);
            else                    layer<15>(fLayer[l], kNamDilation[l], n);
        }
        head(out, n);
    }

    struct Ring {
        std::vector<half> data;
        int size = 0, pos = 0;

        void init(int lookback)
        {
            size = (lookback + 2 * kBlock - 1) / kBlock * kBlock;   // no longer than it has to be: the cache is small
            data.assign((size_t)C * stride(), half(0));
        }
        int stride() const { return size + kSpan; }
        const half* plane(int c) const { return &data[(size_t)c * stride()]; }
        // start of the block just written, `back` samples earlier
        int at(int n, int back) const { const int i = pos - n - back; return i < 0 ? i + size : i; }

        void write(const float (*x)[kSpan], int n)
        {
            const int first = std::min(n, size - pos);
            for (int c = 0; c < C; ++c) {
                half* d = &data[(size_t)c * stride()];
                half y[kSpan];
                for (int f = 0; f < n; f += 4) storeHalf(y + f, loadu(x[c] + f));
                std::memcpy(d + pos, y, sizeof(half) * first);
                std::memcpy(d, y + first, sizeof(half) * (n - first));
                if (pos < kSpan || first < n)
                    std::memcpy(d + size, d, sizeof(half) * std::min(size, kSpan));
            }
            pos += n;
            if (pos >= size) pos -= size;
        }
    };

    struct Layer {
        float conv[15][C][C], res[C][C];   // [tap][in][out], oldest tap first; read four at a time
        float bias[C], mix[C], resBias[C];
        Ring  ring;
    };

    template <int K>
    void layer(const Layer& L, int dilation, int n)
    {
        const half* src[K][C];
        for (int k = 0; k < K; ++k) {
            const int at = L.ring.at(n, (K - 1 - k) * dilation);
            for (int j = 0; j < C; ++j) src[k][j] = L.ring.plane(j) + at;
        }
        for (int f = 0; f < n; f += kTile) {
            v4f z[C][kVec];
            for (int i = 0; i < C; ++i)
                for (int v = 0; v < kVec; ++v)
                    z[i][v] = L.bias[i] + loadu(fCond + f + 4 * v) * L.mix[i];
            for (int k = 0; k < K; ++k)
                for (int j = 0; j < C; ++j) {
                    const v4f w = loadu(L.conv[k][j]);
                    const half* s = src[k][j] + f;
                    for (int v = 0; v < kVec; ++v) {
                        const v4f x = loadHalf(s + 4 * v);
                        z[0][v] = mulAdd<0>(z[0][v], x, w);
                        z[1][v] = mulAdd<1>(z[1][v], x, w);
                        z[2][v] = mulAdd<2>(z[2][v], x, w);
                    }
                }
            for (int i = 0; i < C; ++i)            // leaky ReLU, then into the head's sum
                for (int v = 0; v < kVec; ++v) {
                    z[i][v] = larger(z[i][v], z[i][v] * 0.01f);
                    storeu(fSum[i] + f + 4 * v, loadu(fSum[i] + f + 4 * v) + z[i][v]);
                }
            const v4f r0 = loadu(L.res[0]), r1 = loadu(L.res[1]), r2 = loadu(L.res[2]);
            for (int v = 0; v < kVec; ++v) {       // 1x1 convolution, added to the layer's input
                mix<0>(L, f + 4 * v, z[0][v], z[1][v], z[2][v], r0, r1, r2);
                mix<1>(L, f + 4 * v, z[0][v], z[1][v], z[2][v], r0, r1, r2);
                mix<2>(L, f + 4 * v, z[0][v], z[1][v], z[2][v], r0, r1, r2);
            }
        }
    }

    template <int i>
    void mix(const Layer& L, int f, v4f z0, v4f z1, v4f z2, v4f r0, v4f r1, v4f r2)
    {
        const v4f x = loadu(fX[i] + f) + L.resBias[i];
        storeu(fX[i] + f, mulAdd<i>(mulAdd<i>(mulAdd<i>(x, z0, r0), z1, r1), z2, r2));
    }

    void head(float* out, int n)
    {
        fHeadRing.write(fSum, n);
        float y[kSpan];
        for (int f = 0; f < n; f += kTile) {
            v4f sum[kVec];
            for (int v = 0; v < kVec; ++v) sum[v] = splat(fHeadBias);
            for (int j = 0; j < C; ++j)
                for (int k = 0; k < kNamHeadTaps; ++k) {
                    const half* s = fHeadRing.plane(j) + fHeadRing.at(n, kNamHeadTaps - 1 - k) + f;
                    for (int v = 0; v < kVec; ++v) sum[v] += loadHalf(s + 4 * v) * fHead[k][j];
                }
            for (int v = 0; v < kVec; ++v) storeu(y + f + 4 * v, sum[v] * fHeadScale);
        }
        std::memcpy(out, y, sizeof(float) * n);
    }

    // Run silence through the whole receptive field, so the first note isn't a thump.
    void settle()
    {
        int left = kNamHeadTaps;
        for (int l = 0; l < kNamLayers; ++l) left += (kNamKernel[l] - 1) * kNamDilation[l];
        const float zero[kBlock] = {};
        float out[kBlock];
        for (; left > 0; left -= kBlock) block(zero, out, kBlock);
    }

    Layer fLayer[kNamLayers];
    float fIn[C];
    float fHead[kNamHeadTaps][C], fHeadBias, fHeadScale;
    Ring  fHeadRing;
    float fCond[kSpan];
    float fX[C][kSpan], fSum[C][kSpan];
};
