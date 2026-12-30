#ifndef PI_COMPACT_H
#define PI_COMPACT_H
#include "recovery.h"
typedef struct {
    uint32_t training, calibration;
    PIModel model;
    uint32_t crc, commit;
} PIBank;
typedef struct { unsigned char data[228]; } PIShort;
int pi_make_bank(PIBank *,const PIConfig *);
int pi_shorten(PIShort *,const PIRecord *,const PIBank *);
int pi_expand(PIRecord *,const PIShort *,const PIBank *,const PIBank *);
int pi_reclaimable(const PIBank *,const PIShort *,const PIShort *);
#endif
