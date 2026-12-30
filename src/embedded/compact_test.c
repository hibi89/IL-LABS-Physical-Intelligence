/* Host fixture extends PD-07 ABI, not a board startup vector. */
#include "compact.h"
typedef struct {
    PIRecord slots[2], output;
    PIConfig cfg;
    uint64_t offset;
    uint32_t n, ack, command;
    int16_t samples[15];
    PIBank banks[2];
    PIShort records[2];
} Fixture;
_Static_assert(__builtin_offsetof(Fixture,banks)==2364,"bank address");
_Static_assert(__builtin_offsetof(Fixture,records)==3196,"journal address");

int _start(Fixture *f) {
    switch(f->command){
    case 0:return pi_boot(f->slots,f->slots+1,&f->cfg);
    case 1:case 2:case 3:
        return pi_next(f->command==3?0:&f->slots[f->command-1],&f->output,
                       &f->cfg,f->offset,f->samples,f->n,f->ack);
    case 4:return pi_make_bank(f->banks,&f->cfg);
    case 5:return pi_expand(&f->output,f->records,f->banks,f->banks+1);
    case 6:return pi_reclaimable(f->banks,f->records,f->records+1);
    case 7:return pi_shorten(f->records,f->slots,f->banks);
    default:return PI_INVALID;
    }
}
