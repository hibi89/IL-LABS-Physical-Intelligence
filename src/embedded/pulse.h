/* PD-05: one sample per call, no heap, no global state. */
#ifndef PI_PULSE_H
#define PI_PULSE_H
#include <stdint.h>

#ifdef PI_FIXED
#include "fixed.h"
typedef PIFixed PIModel;
#else
typedef struct {
    double decay[16], gain[16][4], offset[4];
} PIModel;
#endif

enum PIReason { PI_OK=0, PI_COUNT=1, PI_GAP=2, PI_TRUNCATED=3,
                PI_RANGE=4, PI_CURRENT=5 };

typedef struct {
    uint64_t start, end, emitted;
    int reason, first, final;
    int32_t ticks[4];
} PIEvent;

typedef struct {
    uint64_t index, start, last;
    int16_t history[24], window[24];
    unsigned count, cursor;
    int clipped;
} PIState;

/* Zero-initialize state. ADC samples in units of 1/4096. Positive tick size
   expressed as quarters of a model time unit: 1, 4 or 16. Returns 1 when
   an event was emitted, 0 otherwise, -1 on invalid configuration. */
int pi_sample(PIState *, const PIModel *, int16_t, int, PIEvent *);
int pi_flush(PIState *, PIEvent *);
#endif
