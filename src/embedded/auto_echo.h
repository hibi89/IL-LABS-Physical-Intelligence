#ifndef PI_AUTO_ECHO_H
#define PI_AUTO_ECHO_H
#include "inverse.h"
typedef struct {
    uint16_t delay, gain, compression, reflection;
    int16_t history[15];
    uint16_t ready;
} AutoEcho;
/* 8 alternating half/full scale calibration impulses, 16 samples each.
   A rejected probe leaves both the calibration and table untouched. */
int auto_calibrate(AutoEcho *state, uint16_t table[PI_WORDS], const int16_t probe[128]);
/* Returns 0 on commit, 1 to request calibration and retry this block.
   Other codes require rejection. Caller keeps original input until commit. */
int auto_process(AutoEcho *state, const uint16_t table[PI_WORDS],
                 const int16_t *raw, int16_t *output, uint16_t length, int retry);
#endif
