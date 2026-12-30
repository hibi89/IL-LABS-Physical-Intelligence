#include "auto_echo.h"
#include "echo.h"
#define S 16384u

/* 16-bit saturated quotient, no runtime 64-bit division. */
static uint16_t ratio(uint64_t n, uint32_t d, int even) {
    uint32_t q = 0;
    uint64_t scaled = (uint64_t)d << 15;
    for (uint32_t bit = 32768; bit; bit >>= 1, scaled >>= 1) {
        if (n >= scaled) { n -= scaled; q |= bit; }
    }
    if (q < 65535 && (2*n > d || (2*n == d && (!even || (q&1))))) ++q;
    return (uint16_t)q;
}

int auto_calibrate(AutoEcho *s, uint16_t lut[PI_WORDS], const int16_t p[128]) {
    int32_t high[16], low = 0;
    for (int i=0; i<128; i++) if (p[i]<-6144 || p[i]>6144) return 2;
    for (int j=0; j<16; j++)
        high[j]=p[16+j]+p[48+j]+p[80+j]+p[112+j];
    for (int i=0; i<128; i+=32) low+=p[i];
    int32_t h=high[0], diff=h-low, b=2*low-h;
    if (low<=4096 || low*10>=7*16384 || diff<=0 || h*10>=13*16384 ||
        b<0 || b*20>7*diff) return 2;
    int d=2;
    for (int j=3; j<16; j++) if (high[j]>high[d]) d=j;
    int32_t e=high[d], hl=h*low, den=hl-b*e;
    if (5LL*hl<4LL*diff*S || 5LL*hl>6LL*diff*S || e<=0 || den<=0 ||
        4LL*e*diff<den || 10LL*e*diff>7LL*den) return 2;
    for (int i=0; i<128; i++) {
        int j=i%16, full=(i/16)&1;
        int64_t n=0, q=4;
        if (!j) n=full?h:low;
        if (j==d) {
            if (full) n=e;
            else { n=(int64_t)e*hl; q=4LL*(hl+den); }
        }
        int64_t err=q*p[i]-n;
        if (5*err>512*q || 5*err< -512*q) return 2;
    }
    uint16_t g=ratio(hl,diff,1), c=ratio((uint64_t)b*S,diff,1);
    uint16_t a=ratio((uint64_t)e*diff*S,den,1);
#ifdef PI_INLINE_INVERSE
    lut[0]=g; lut[1]=c; lut[2]=0;
#elif defined(PI_FAST_TABLE)
    /* n is divisible by 1024. Truncating d gives an upper quotient.
       Correct it before rounding, without a 64-bit division. */
    for (uint32_t x=0; x<=8192; x++) {
        uint32_t denom=4096u*g-c*x;
        uint32_t q=(x<<16)/(denom>>10);
        uint64_t n=(uint64_t)x<<26;
        uint64_t prod=(uint64_t)q*denom;
        while (prod>n) {--q; prod-=denom;}
        q+=2*(n-prod)>=denom;
        lut[x]=(uint16_t)(q>65535?65535:q);
    }
#else
    for (uint32_t x=0; x<=8192; x++)
        lut[x]=ratio((uint64_t)x*S*4096,4096u*g-c*x,0);
#endif
    s->delay=(uint16_t)d; s->gain=g; s->compression=c; s->reflection=a;
    s->ready=1;
    return 0;
}

int auto_process(AutoEcho *s, const uint16_t lut[PI_WORDS], const int16_t *x,
                 int16_t *y, uint16_t n, int retry) {
    if (s->ready!=1 || s->delay<2 || s->delay>15 || n==0 || n>64) return 3;
    EchoState work;
    work.cursor=0;
    for (int i=0;i<s->delay;i++) work.previous[i]=s->history[15-s->delay+i];
    for (int j=0;j<n;j++) y[j]=x[j];
    if (echo_filter(&work,y,n,lut,s->delay,s->reflection)) return 4;
    if (!retry) for (int j=0;j<n;j++) if (y[j]<-540) return 1;
    for (int j=0;j<15;j++) {
        int idx=n+j-15;
        s->history[j]=idx<0?s->history[15+idx]:y[idx];
    }
    return 0;
}
