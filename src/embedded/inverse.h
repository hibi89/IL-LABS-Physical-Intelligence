#ifndef PI_INVERSE_H
#define PI_INVERSE_H
#include <stdint.h>
#ifdef PI_INLINE_INVERSE
#define PI_WORDS 3
/* Two calibration coefficients plus padding to keep the journal layout.
   x <= 8192. The calibration gates bound g >= 13107 and c <= 5735,
   so the shifted divisor stays positive even at the largest x. */
static inline int restored_value(const uint16_t *p,int v) {
    uint32_t x=(uint32_t)(v<0?-v:v);
    uint32_t denom=4096u*p[0]-p[1]*x;
    uint32_t q=(x<<16)/(denom>>10);
    uint64_t n=(uint64_t)x<<26;
    uint64_t prod=(uint64_t)q*denom;
    while (prod>n) {--q; prod-=denom;}
    q+=2*(n-prod)>=denom;
    int m=(int)(q>65535?65535:q);
    return v<0?-m:m;
}
#else
#define PI_WORDS 8193
#endif
#endif
