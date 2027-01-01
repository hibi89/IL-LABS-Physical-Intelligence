/* PD101. Reuse PD99 arithmetic with the host export attribute removed. */
#define __declspec(x)
#include "rescue.c"
#ifdef PI_FINAL
#define FIRST .25f
#define SECOND .20f
#elif defined(PI_SAFE)
#define FIRST .50f
#define SECOND .20f
#else
#define FIRST .25f
#define SECOND .10f
#endif
typedef struct {
    float small[341],large[901];
    int16_t samples[256][22];
    uint8_t out[256];
} Field;

void _start(Field *f,unsigned n){
    if(n>256)return;
    for(unsigned j=0;j<n;j++){
        const int16_t *x=f->samples[j];
        int y=pick12(x,f->small,FIRST);
        if(y<0){
            y=pick32(x,f->large,SECOND);
            f->out[j]=(uint8_t)(8+(y<0?4:y));
        } else f->out[j]=(uint8_t)y;
    }
}
