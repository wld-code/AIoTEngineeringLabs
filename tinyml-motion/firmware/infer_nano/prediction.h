// Result of one classification: everything printed or compared with the golden vectors.
#pragma once
#include <stdint.h>
#include "features.h"
#include "model_params.h"

struct Prediction {
  motion::Features f;
  float x[4];              // standardized inputs
  int8_t xq[4];            // quantized inputs
  int8_t yq[kNumClasses];  // int8 outputs of the network
  float p[kNumClasses];    // dequantized scores (~ softmax probabilities)
  int label;
  uint32_t feat_us, invoke_us;
  bool ok;
};
