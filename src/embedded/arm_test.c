/* Test harness for the freestanding Cortex-M4 image. Not a board boot image. */
#include "pulse.h"

_Static_assert(sizeof(PIState)==136, "state layout");
_Static_assert(sizeof(PIModel)==400, "fixed model layout");
_Static_assert(sizeof(PIEvent)==56, "event layout");

typedef struct {
    PIState state;
    PIModel model;
    uint32_t q, n, finish;
    int16_t samples[256];
    PIEvent events[257];
} Fixture;

_Static_assert(__builtin_offsetof(Fixture,events)==1064, "fixture layout");

int pi_batch(Fixture *test) {
    if (test->n>256)return -1;
    unsigned used=0;
    for(unsigned k=0;k<test->n;++k) {
        int rc=pi_sample(&test->state,&test->model,test->samples[k],
                         test->q,&test->events[used]);
        if(rc<0)return -1;
        used+=(unsigned)rc;
    }
    if(test->finish)used+=(unsigned)pi_flush(&test->state,&test->events[used]);
    return (int)used;
}
