#include "recovery.h"
_Static_assert(sizeof(PIConfig)==416,"config ABI");
_Static_assert(sizeof(PIRecord)==632,"record ABI");
_Static_assert(PI_BYTES==628,"payload ABI");

typedef struct {
    PIRecord slots[2], output;
    PIConfig cfg;
    uint64_t offset;
    uint32_t n, ack, command;
    int16_t samples[15];
} Test;
_Static_assert(__builtin_offsetof(Test,offset)==2312,"input ABI");

int _start(Test *t) {
    if(t->command==0)return pi_boot(t->slots,t->slots+1,&t->cfg);
    if(t->command>3)return PI_INVALID;
    const PIRecord *old=t->command==3?0:&t->slots[t->command-1];
    return pi_next(old,&t->output,&t->cfg,t->offset,t->samples,t->n,t->ack);
}
