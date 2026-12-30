/* PD73. Single owner, one pinned transfer. Time is in 10 ns slots. */
#include <stdint.h>
#include <stddef.h>

#define ROWS 200u
#define OBS 160u
#define EVENTS 128u
#define PERIOD 32000u

typedef struct {
    uint32_t stream, arg, time, input[12];
    uint32_t channel, head, rows, front, obs, count, last, events;
    uint32_t lock, token, selected, readings, first, cursor, peak, pressure;
    uint32_t header[4];
    uint32_t reserved[5];
    uint32_t row[ROWS][12], raw[OBS][6];
    uint32_t stamp[ROWS], seen[OBS], changes[EVENTS][2];
} Output;
_Static_assert(offsetof(Output,row)==160 && sizeof(Output)==16064,"output layout");

static unsigned at(unsigned i,unsigned n) { return i<n?i:i-n; }
#ifdef PI_BISECT
/* The common case is that the entire ring is ready at the cutoff. */
static unsigned ready(const uint32_t *stamp,unsigned start,unsigned count,
                      unsigned capacity,uint32_t t) {
    if(!count || stamp[at(start+count-1,capacity)]<=t) return count;
    unsigned lo=0,hi=count-1;
    while(lo<hi) {
        unsigned mid=lo+(hi-lo)/2;
        if(stamp[at(start+mid,capacity)]<=t) lo=mid+1;
        else hi=mid;
    }
    return lo;
}
#endif
static void usage(Output *q) {
    unsigned n=q->rows*48+q->obs*24;
    if(n>q->peak) q->peak=n;
    q->pressure=n>=8192;
}

unsigned _start(Output *q,unsigned op) {
    unsigned s=q->stream,t=q->time,a=q->arg;
    if(s>3 || q->rows>ROWS || q->obs>OBS || q->events>EVENTS ||
       q->head>=ROWS || q->front>=OBS || q->lock>2 ||
       q->selected>q->rows || q->readings>q->obs) return 4;
    if(op==7) {
        if(q->rows || q->obs || q->events || q->lock) return 4;
        if(q->count && (q->count!=384 || s!=q->channel+1)) return 4;
        q->channel=s;
        q->count=q->last=0;
        return 0;
    }
    if(s!=q->channel) return 4;
    if(op==6) {
        if(q->lock!=2 || a!=q->token) return 4;
        if((q->header[1]&255u)==4) q->cursor=q->header[3]&4095u;
        q->head=at(q->head+q->selected,ROWS);
        q->front=at(q->front+q->readings,OBS);
        q->rows-=q->selected;
        q->obs-=q->readings;
        q->selected=q->readings=q->events=q->lock=0;
        usage(q);
        return 0;
    }
    if(q->lock==2) return 4;
    if(op==1 || op==2) {
        if(op==1) {
            if(q->rows==ROWS) return 1;
            if(q->rows && t<q->stamp[at(q->head+q->rows-1,ROWS)]) return 4;
            unsigned i=at(q->head+q->rows++,ROWS);
            q->stamp[i]=t;
            for(unsigned j=0;j<12;j++) q->row[i][j]=q->input[j];
        } else {
            if(q->obs==OBS) return 1;
            if(q->obs && t<q->seen[at(q->front+q->obs-1,OBS)]) return 4;
            unsigned i=at(q->front+q->obs++,OBS);
            q->seen[i]=t;
            for(unsigned j=0;j<6;j++) q->raw[i][j]=q->input[j];
        }
        usage(q);
        return 0;
    }
    if(op==3) {
        if(a!=q->count || a>=(s==3?96u:384u) || t<=q->last) return 4;
        if(t-q->last!=PERIOD) {
            if(q->events==EVENTS) return 1;
            q->changes[q->events][0]=a;
            q->changes[q->events++][1]=t;
        }
        q->last=t;
        q->count++;
        return 0;
    }
    if(op==4) {
        if(q->lock || q->token==UINT32_MAX) return 4;
        q->first=q->rows?q->stamp[q->head]:0;
#ifdef PI_BISECT
        q->selected=ready(q->stamp,q->head,q->rows,ROWS,t);
        q->readings=ready(q->seen,q->front,q->obs,OBS,t);
#else
        while(q->selected<q->rows && q->stamp[at(q->head+q->selected,ROWS)]<=t)
            q->selected++;
        while(q->readings<q->obs && q->seen[at(q->front+q->readings,OBS)]<=t)
            q->readings++;
#endif
        q->token++;
        q->lock=1;
        return 0;
    }
    if(op==5) {
        if(q->lock!=1 || a<2 || a>4 || t>4095 || (a!=4 && t)) return 4;
        if(a==4 && t<q->cursor) return 4;
        q->header[0]=0x39364950u;
        q->header[1]=a|(s<<8)|((a==2?16u:0u)<<16);
        q->header[2]=q->selected|(q->readings<<16);
        q->header[3]=t|(q->count<<12)|(q->events<<22);
        q->lock=2;
        return 0;
    }
    return 4;
}
