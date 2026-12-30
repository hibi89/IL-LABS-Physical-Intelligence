#ifndef PI_ECHO_H
#define PI_ECHO_H
#include <stdint.h>
typedef struct {
    int16_t previous[15];
    uint16_t cursor;
} EchoState;
/* Process a disposable block and a working copy of the state. Commit only on 0.
   Table, delay and gain must belong to the same fixed calibration. */
int echo_filter(EchoState *state, int16_t *samples, uint32_t n,
                const uint16_t table[8193], uint16_t delay, uint16_t gain);
#endif
