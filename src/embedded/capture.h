#ifndef PI_CAPTURE_H
#define PI_CAPTURE_H
#include "journal.h"
#define BLOCKS 32u
typedef struct {
    uint32_t head,tail,fault;
    int16_t data[BLOCKS][64];
} Capture;
/* One producer, one consumer. Reset only with both stopped. Frame numbers
   start at zero per stream. Any failure requires a new acquisition epoch. */
int capture_push(Capture *c,uint32_t frame,const int16_t *data);
int capture_command(Capture *c,Runtime *r);
#endif
