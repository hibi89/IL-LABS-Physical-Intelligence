#ifndef PI_FIXED_H
#define PI_FIXED_H
#include <stdint.h>

/* The host rejects out-of-range coefficients before programming. */
typedef struct {
    int32_t taps[24][4];
    int32_t bias[4];
} PIFixed;

static inline int pi_ticks(const int16_t *window, const PIFixed *m, int q, int32_t *ticks) {
    if (q!=1 && q!=4 && q!=16) return -1;
    int32_t result[4];
    for (int j=0;j<4;++j) {
        int64_t acc=(int64_t)m->bias[j]*4096;
        for (int k=0;k<24;++k)
            acc+=(int64_t)m->taps[k][j]*window[k];
        if(acc<=0)return -1;
        int64_t rounded=(acc+8192)>>14;
        if(rounded<262144 || rounded>9*262144)return -1;
        uint32_t den=(uint32_t)rounded*(uint32_t)q;
        uint32_t t=419430400u/den;
        uint32_t twice=(419430400u-t*den)*2;
        result[j]=(int32_t)(t+(twice>den || (twice==den && (t&1))));
    }
    for(int j=0;j<4;++j)ticks[j]=result[j];
    return 0;
}
#endif
