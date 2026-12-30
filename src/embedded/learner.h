#ifndef PI_LEARNER_H
#define PI_LEARNER_H
#include <stdint.h>
typedef struct {
    float qr[17][21], w[17][4];
    uint32_t trained, train_mask;
} Fit;
typedef struct {
    Fit models[2];
    uint32_t active, revision, phase, tested, yes, wrong, mask, backup;
} Learner;
typedef struct {
    float memory[16], snapshot[16];
    uint32_t n, start, end, count, clip;
    int16_t first, last, left, prev, ring[64];
} Reader;
typedef struct {
    uint32_t start,end,at;
    int32_t reason, pair, race, final, cpu, ticks[4];
    float memory[16];
} Decision;
int begin_fit(Learner *l, int extend);
int label_event(Learner *l, const Decision *r, unsigned y);
int solve_fit(Learner *l);
int promote(Learner *l);
int rollback(Learner *l);
#ifdef PI_GROUP_MODE
int advance_group(Reader *r,const Learner *l,int16_t x,Decision *o,
                  unsigned live,uint32_t last_hold,uint32_t *held);
#else
int advance(Reader *r, const Learner *l, int16_t x, Decision *out);
#endif
void veto(Decision *o, uint32_t start, uint32_t end);
#endif
