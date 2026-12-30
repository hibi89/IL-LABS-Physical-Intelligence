#include "pulse.h"
#include <stdio.h>
#include <inttypes.h>

static void emit(PIEvent e) {
    printf("%" PRIu64 " %" PRIu64 " %" PRIu64 " %d %d %d",
           e.start,e.end,e.emitted,e.reason,e.first,e.final);
    for(int j=0;j<4;++j) printf(" %" PRId32,e.ticks[j]);
    puts("");
}
int main(void) {
    PIState state={0};
    PIModel m;
    PIEvent e;
    int q,x;
    if(scanf("%d",&q)!=1) return 2;
#ifdef PI_FIXED
    for(int i=0;i<24;++i) for(int j=0;j<4;++j)
        if(scanf("%" SCNd32,&m.taps[i][j])!=1)return 2;
    for(int j=0;j<4;++j) if(scanf("%" SCNd32,&m.bias[j])!=1)return 2;
#else
    for(int i=0;i<16;++i) if(scanf("%lf",&m.decay[i])!=1)return 2;
    for(int i=0;i<16;++i) for(int j=0;j<4;++j)
        if(scanf("%lf",&m.gain[i][j])!=1)return 2;
    for(int j=0;j<4;++j) if(scanf("%lf",&m.offset[j])!=1)return 2;
#endif
    while(scanf("%d",&x)==1){
        if(x < -32768 || x > 32767)return 2;
        int rc=pi_sample(&state,&m,(int16_t)x,q,&e);
        if(rc<0)return 3;
        if(rc)emit(e);
    }
    if(!feof(stdin))return 2;
    if(pi_flush(&state,&e))emit(e);
    fprintf(stderr,"state=%zu model=%zu event=%zu\n",sizeof(state),sizeof(m),sizeof(e));
    return 0;
}
