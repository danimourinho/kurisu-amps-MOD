// Four floats at a time, with the compiler's vector types: the same source gives
// NEON on the Duo (armv7), Duo X and Dwarf (aarch64), and SSE on a PC.
#pragma once
#include <cstring>

typedef float v4f __attribute__((vector_size(16)));

static inline v4f  loadu(const float* p)     { v4f v; std::memcpy(&v, p, sizeof(v)); return v; }
static inline void storeu(float* p, v4f v)   { std::memcpy(p, &v, sizeof(v)); }
static inline v4f  splat(float x)            { return v4f{x, x, x, x}; }

// sum + x * w[lane], and the larger of two: spelled out for ARM, where the compiler's own versions are slow
#if defined(__ARM_NEON)
#include <arm_neon.h>
static inline v4f larger(v4f a, v4f b)       { return (v4f)vmaxq_f32((float32x4_t)a, (float32x4_t)b); }
#else
static inline v4f larger(v4f a, v4f b)       { return a > b ? a : b; }
#endif
#if defined(__aarch64__)
template <int lane> static inline v4f mulAdd(v4f sum, v4f x, v4f w) { return (v4f)vfmaq_laneq_f32((float32x4_t)sum, (float32x4_t)x, (float32x4_t)w, lane); }
#else
template <int lane> static inline v4f mulAdd(v4f sum, v4f x, v4f w) { return sum + x * w[lane]; }
#endif

// History is kept in half precision where the hardware converts it (all MOD units): half
// the memory, which matters more than the conversions, since their L2 cache is small.
#if defined(__ARM_NEON) && (defined(__aarch64__) || (defined(__ARM_FP16_FORMAT_IEEE) && (__ARM_FP & 2)))
typedef uint16_t half;
static inline v4f  loadHalf(const half* p)    { return (v4f)vcvt_f32_f16(vreinterpret_f16_u16(vld1_u16(p))); }
static inline void storeHalf(half* p, v4f v)    // held inside the format's range, or a huge input would turn into infinity
{
    const float32x4_t top = vdupq_n_f32(65504.0f);
    vst1_u16(p, vreinterpret_u16_f16(vcvt_f16_f32(vmaxq_f32(vnegq_f32(top), vminq_f32(top, (float32x4_t)v)))));
}
#else
typedef float half;
static inline v4f  loadHalf(const half* p)    { return loadu(p); }
static inline void storeHalf(half* p, v4f v)  { storeu(p, v); }
#endif
