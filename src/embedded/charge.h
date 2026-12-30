#ifndef PI_CHARGE_H
#define PI_CHARGE_H
#include "learner.h"
/* Blocking peripheral transactions in the virtual board address space. */
typedef struct {
    int32_t cmd,sample,winner,ticks[4];
    float memory[16],held[16],weight[17][4];
} Charge;
#define CELL ((volatile Charge*)0x40000800u)
enum { LOAD_CELL=1,HOLD_CELL,READ_CELL,SAVE_CELL };
#ifdef PI_AUDIT_RACE
extern uint32_t race_seen, race_index, race_fault;
#endif
static inline void cell_load(const Learner *l,const Reader *r) {
#ifdef PI_AUDIT_RACE
    race_seen=race_index=race_fault=0;
#endif
    if(!l->revision)return;
    for(int i=0;i<17;i++) for(int k=0;k<4;k++)
        CELL->weight[i][k]=l->models[l->active].w[i][k];
    for(int i=0;i<16;i++) {
        CELL->memory[i]=r->memory[i];
#ifndef PI_LATCH
        CELL->held[i]=r->snapshot[i];
#endif
    }
    CELL->cmd=LOAD_CELL;
#ifdef PI_TRIM
    /* Measure 4 uA. Invert the RC crossing to nearest nA. */
    CELL->cmd=5;
    for(unsigned i=0;i<4;i++) {
        int t=CELL->ticks[i];
        int correction=1024; /* outside signed 10-bit trim, inhibit */
        if (t>=365 && t<=460) {
            int current=(1600000+t/2)/t+101;
            correction=t==410?0:4000-current;
            if(correction < -511 || correction > 511) correction=1024;
        }
        CELL->ticks[i]=correction;
    }
    CELL->cmd=6;
#endif
}
static inline void cell_save(Reader *r) {
    CELL->cmd=SAVE_CELL;
    for(int i=0;i<16;i++) {
        r->memory[i]=CELL->memory[i];
#ifndef PI_LATCH
        r->snapshot[i]=CELL->held[i];
#endif
    }
}
#endif
