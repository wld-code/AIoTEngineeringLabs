// Features of data contract v0.3, in float32, for the Nano.
// Reference: src/aiot_motion/features.py (float64). The two are compared through the
// golden vectors (firmware REPLAY mode).
//
// Window of N = 256 samples x[n] (g) of the ax axis, timestamped t_us[n] (us).
//   fs      = (N - 1) / ((t[N-1] - t[0]) * 1e-6)                 (Hz)
//   c[n]    = x[n] - mean(x)
//   rms     = sqrt(mean(c^2))                                    (g)
//   crest   = max|c| / rms; if rms < 1e-6 g: crest = dominant_hz = band_power = 0
//   X[k]    = sum c[n]*w[n]*e^(-2i*pi*k*n/N), w = periodic Hann
//   P[k]    = a_k*|X[k]|^2 / (fs*sum(w^2)), a_k = 1 if k in {0, N/2}, 2 otherwise   (g^2/Hz)
//   band B  = {k : 0.5 <= k*fs/N <= 10 Hz}
//   dominant_hz = f[argmax_{k in B} P[k]] (smallest index on a tie)
//   band_power  = sum_{k in B} P[k] * fs/N                       (g^2)
//
// The FFT is kissfft (real FFT kiss_fftr), shipped with the official
// Arduino_TensorFlowLite library (third_party/kissfft folder). It is compiled in
// float by kissfft_float.cpp, in this sketch folder.
#pragma once

#include <math.h>
#include <stdint.h>

#include "third_party/kissfft/kiss_fft.h"
#include "third_party/kissfft/tools/kiss_fftr.h"

namespace motion {

constexpr int kN = 256;
constexpr int kLog2N = 8;
constexpr float kBandLowHz = 0.5f;
constexpr float kBandHighHz = 10.0f;
constexpr float kRmsEps = 1e-6f;  // contract v0.3

struct Features {
  float fs_hz;
  float rms_g;
  float crest;
  float dominant_hz;
  float band_power_g2;
  bool rms_zero;
};

class Extractor {
 public:
  void begin() {
    sum_w2_ = 0.0f;
    for (int n = 0; n < kN; ++n) {
      window_[n] = 0.5f - 0.5f * cosf(2.0f * static_cast<float>(M_PI) * n / kN);
      sum_w2_ += window_[n] * window_[n];
    }
    size_t len = sizeof(fft_mem_);
    cfg_ = kiss_fftr_alloc(kN, 0, fft_mem_, &len);  // nullptr if fft_mem_ is too small
  }

  bool ready() const { return cfg_ != nullptr; }

  // x: N accelerations (g); t_us: N instants (us), increasing.
  Features compute(const float* x, const uint32_t* t_us) {
    Features f;
    f.fs_hz = (kN - 1) / ((t_us[kN - 1] - t_us[0]) * 1e-6f);

    float mean = 0.0f;
    for (int n = 0; n < kN; ++n) mean += x[n];
    mean /= kN;

    float sum_c2 = 0.0f, max_abs = 0.0f;
    for (int n = 0; n < kN; ++n) {
      const float c = x[n] - mean;
      sum_c2 += c * c;
      if (fabsf(c) > max_abs) max_abs = fabsf(c);
      xw_[n] = c * window_[n];
    }
    f.rms_g = sqrtf(sum_c2 / kN);
    f.rms_zero = f.rms_g < kRmsEps;
    if (f.rms_zero) {  // constant window up to rounding noise: no usable spectrum
      f.crest = f.dominant_hz = f.band_power_g2 = 0.0f;
      return f;
    }
    f.crest = max_abs / f.rms_g;

    kiss_fftr(cfg_, xw_, spec_);  // X[k], k = 0..N/2

    const float df = f.fs_hz / kN;
    const float scale = 1.0f / (f.fs_hz * sum_w2_);
    float best = -1.0f, band = 0.0f;
    int best_k = -1;
    for (int k = 0; k <= kN / 2; ++k) {
      const float fk = k * df;
      if (fk < kBandLowHz || fk > kBandHighHz) continue;
      const float a = (k == 0 || k == kN / 2) ? 1.0f : 2.0f;
      const float p = a * (spec_[k].r * spec_[k].r + spec_[k].i * spec_[k].i) * scale;
      band += p;
      if (p > best) {  // strictly greater: keeps the smallest index on a tie
        best = p;
        best_k = k;
      }
    }
    f.dominant_hz = best_k < 0 ? 0.0f : best_k * df;
    f.band_power_g2 = band * df;
    return f;
  }

 private:
  float window_[kN];
  float sum_w2_ = 0.0f;
  float xw_[kN];                 // centred, windowed signal
  kiss_fft_cpx spec_[kN / 2 + 1];  // one-sided spectrum
  alignas(8) uint8_t fft_mem_[3072];  // 2,848 bytes measured on a 64-bit Mac, less on the Nano (32-bit pointers)
  kiss_fftr_cfg cfg_ = nullptr;
};

}  // namespace motion
