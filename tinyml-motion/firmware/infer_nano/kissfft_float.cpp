// Compiles in float the kissfft FFT shipped with the official Arduino_TensorFlowLite
// library (third_party/kissfft). The library does the same for its integer version
// (tensorflow/lite/experimental/microfrontend/lib/kiss_fft_int16.cpp).
// No FFT code is written here: the official sources are included as they are.
#include "third_party/kissfft/kiss_fft.c"
#include "third_party/kissfft/tools/kiss_fftr.c"
