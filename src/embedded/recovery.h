#ifndef PI_RECOVERY_H
#define PI_RECOVERY_H
#include "pulse.h"
#ifndef PI_FIXED
#error fixed-point model required
#endif

typedef struct {
    uint32_t stream, training, calibration, q;
    PIModel model;
} PIConfig;

typedef struct {
    uint32_t magic, sequence;
    PIConfig config;
    PIState state;
    PIEvent event;
    uint32_t pending, crc, commit, tail;
} PIRecord;

enum { PI_EMPTY=-1, PI_CONFLICT=-2, PI_CONFIG=-3, PI_OFFSET=-4,
       PI_BUSY=-5, PI_INVALID=-6 };

/* Input and output must not overlap. Caller owns flash transport and ordering.
   Write bytes through commit (inclusive) only; tail is alignment padding. */
#define PI_BYTES (__builtin_offsetof(PIRecord,tail))
int pi_boot(const PIRecord *a,const PIRecord *b,const PIConfig *wanted);
int pi_next(const PIRecord *old,PIRecord *out,const PIConfig *cfg,
            uint64_t offset,const int16_t *x,unsigned n,int acknowledged);
#endif
