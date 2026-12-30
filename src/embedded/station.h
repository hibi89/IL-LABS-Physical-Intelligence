#ifndef PI_STATION_H
#define PI_STATION_H
#include "learner.h"
#include "auto_echo.h"
typedef struct {
    Reader reader;
    AutoEcho echo;
    uint16_t lut[PI_WORDS];
    int16_t raw[384], corrected[399];
    uint8_t hold[384];
    uint32_t buffered, offset, previous, request, tail, ended;
    uint32_t last_hold, held, intervals, attempts;
} Input;
typedef struct {
    Learner learner;
    Input input;
} Station;
/* Single caller, zero-initialized storage. The caller provides fresh output
   space for up to four events per command and handles labels separately. */
typedef struct {
    uint32_t op,n,ready,offset,split,released,bytes,code;
    int16_t data[128],samples[64];
    Decision out[4];
    uint32_t metadata[8];
} Port;
int process(Station *s,Port *p);
#endif
