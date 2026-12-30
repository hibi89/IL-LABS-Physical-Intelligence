#include "station.h"
#ifdef PI_BURST
#include "burst.h"
Burst burst;
#endif

static void clear_input(Input *s) {
    for (unsigned i=0;i<sizeof(*s);i++) ((uint8_t*)s)[i]=0;
}

static uint64_t loss(int v) {
    v+=200;
    return v<0?(uint64_t)((int64_t)v*v):0;
}

/* Exact previous-history initialization for each candidate. */
static int fit_cut(Input *s, int start, int end) {
    int d=s->echo.delay, gain=s->echo.reflection;
    int16_t *y=s->corrected+15;
    int32_t mag[256];
    uint16_t ties[257];
    int count=0;
    uint64_t best=UINT64_MAX,prefix=0;
    for (int j=start;j<end;j++) {
        int v=s->raw[j];
#ifdef PI_INLINE_INVERSE
        mag[j-start]=restored_value(s->lut,v);
#else
        mag[j-start]=v<0?-(int)s->lut[-v]:s->lut[v];
#endif
    }
#ifdef PI_LANES
    /* A cut activates d independent chains, one per residue. Advancing
       the cut replaces only the oldest chain. Never subtract a saturated
       sum: an invalid chain has a finite, reversible penalty. */
    uint64_t lane[15],suffix=0;
    int head=0;
    for (int first=start;first<end+d;first++) {
        if (first>=start+d) suffix-=lane[head];
        uint64_t part=0;
        if (first<end) {
            int prev=y[first-d];
            for (int j=first;j<end;j+=d) {
                int v=prev*gain;
                int delta=((v<0?-v:v)+8192)>>14;
                prev=mag[j-start]-(v<0?-delta:delta);
                if (prev>150000 || prev< -150000) {part=UINT64_C(1)<<52; break;}
                part+=loss(prev);
            }
        }
        lane[head]=part;
        suffix+=part;
        if (++head==d) head=0;
        int cut=first-d+1;
        if (cut<start) continue;
        uint64_t score=prefix+suffix;
#else
    for (int cut=start;cut<=end;cut++) {
        int32_t buf[15];
        for (int k=0;k<d;k++) buf[k]=y[cut-d+k];
        int head=0;
        uint64_t score=prefix;
        for (int j=cut;j<end && score<=best;j++) {
            int v=buf[head]*gain;
            int delta=((v<0?-v:v)+8192)>>14;
            int next=mag[j-start]-(v<0?-delta:delta);
            if (next>150000 || next< -150000) {score=UINT64_MAX; break;}
            buf[head]=next;
            if (++head==d) head=0;
            score+=loss(next);
        }
#endif
        if (score<best) {best=score; count=0;}
        if (score==best) ties[count++]=(uint16_t)cut;
        if (cut<end) prefix+=loss(y[cut]);
    }
    return ties[count/2];
}

static int patch(Input *s,Port *p) {
    int end=s->buffered;
    uint32_t span=s->offset-s->previous;
    if (span>256) span=256;
    int cut=fit_cut(s,end-(int)span,end);
    int16_t *y=s->corrected+15;
    p->split=s->offset-s->buffered+cut;
    for (int i=0;i<15;i++) s->echo.history[i]=y[cut-15+i];
    for (int i=cut;i<end;i+=64) {
        int len=end-i<64?end-i:64;
        if (auto_process(&s->echo,s->lut,s->raw+i,y+i,len,1)) return 7;
    }
    for (int j=cut-8;j<cut+16;j++)
        if (j>=0 && j<384) s->hold[j]=1;
    s->previous=s->offset;
    s->intervals++;
    s->request=0;
    return 0;
}

#ifdef PI_CHUNKS
/* Each local copy is disjoint. Forward order preserves overlapping ranges. */
static void shift_bytes(void *storage,unsigned gap,unsigned n) {
    uint8_t *p=storage;
    unsigned i=0;
    for(;i+4<=n;i+=4) __builtin_memcpy(p+i,p+i+gap,4);
    for(;i<n;i++) p[i]=p[i+gap];
}
#endif
static void release(Station *station,Port *p,unsigned n) {
    Input *s=&station->input;
    Reader *r=&s->reader;
#ifdef PI_BURST
    if (station->learner.revision) {
        burst.data=s->corrected+15;
        burst.first=r->n;
        burst.length=n;
        burst.used=0;
    }
#endif
#ifdef PI_GROUP_MODE
    /* No command can promote a learner in the middle of a release. */
    unsigned live=station->learner.revision!=0;
#endif
    for (unsigned j=0;j<n;j++) {
        Decision *o=&p->out[p->ready];
        p->samples[j]=s->corrected[15+j];
#ifdef PI_GROUP_MODE
        if (advance_group(r,&station->learner,p->samples[j],o,live,s->last_hold,&s->held)) {
#else
        if (advance(r,&station->learner,p->samples[j],o)) {
#endif
            if (s->held) veto(o,o->start,o->end+1);
            p->ready++;
            s->held=0;
        }
#ifndef PI_GROUP_MODE
        if (r->count && r->end==r->n-2 && s->last_hold>r->start) s->held=1;
#endif
        if (s->hold[j]) s->last_hold=r->n;
    }
#ifdef PI_BURST
    if (station->learner.revision) send_until(r->n);
#endif
    s->buffered-=n;
#ifdef PI_CHUNKS
    if(n==64) {
        shift_bytes(s->raw,128,2*s->buffered);
        shift_bytes(s->corrected,128,2*(s->buffered+15));
        shift_bytes(s->hold,64,320);
        for(unsigned i=320;i<384;i++) s->hold[i]=0;
        p->released=n;
        return;
    }
#endif
    for (unsigned i=0;i<s->buffered;i++) s->raw[i]=s->raw[n+i];
    for (unsigned i=0;i<s->buffered+15;i++) s->corrected[i]=s->corrected[n+i];
    for (unsigned i=0;i<384;i++) s->hold[i]=i+n<384?s->hold[i+n]:0;
    p->released=n;
}

static void terminal(Input *s,Port *p) {
    Reader *r=&s->reader;
    if (r->prev>=1147 || r->prev< -6144) {
        if (!r->count) r->start=r->n-1;
        r->end=r->n-1;
        r->count=1;
    }
    if (r->count) {
        Decision *o=&p->out[p->ready++];
        for (unsigned i=0;i<sizeof(*o);i++) ((uint8_t*)o)[i]=0;
        o->start=r->start; o->end=r->end; o->at=r->n-1;
        o->reason=3; o->pair=o->race=o->final=-1;
        for (int i=0;i<4;i++) o->ticks[i]=-1;
    }
    s->ended=1;
}

int process(Station *station,Port *p) {
    Input *s=&station->input;
    Learner *l=&station->learner;
    if (p->op==5) {
        if (!l->phase || !p->ready || p->ready>4 || p->n!=p->ready) return 9;
        for (unsigned i=0;i<p->ready;i++)
            if (p->data[i]!=-1 && ((unsigned)p->data[i]>=4 || p->out[i].reason)) return 9;
        for (unsigned i=0;i<p->ready;i++) if (p->data[i]>=0)
            label_event(l,&p->out[i],p->data[i]);
        p->ready=0;
        return 0;
    }
    p->ready=p->released=0;
    p->split=UINT32_MAX;
    p->bytes=sizeof(*station);
    if (!p->op) {clear_input(s);return 0;}
    if (p->op>=4) {
        if (s->offset && !s->ended) return 8;
        switch (p->op) {
        case 4:return begin_fit(l,p->n);
        case 6:return solve_fit(l);
        case 7:return promote(l);
        case 8:return rollback(l);
        default:return 8;
        }
    }
    if (s->ended || p->offset!=s->offset) return 3;
    if (p->op==2) {
        if (p->n!=128 || (s->echo.ready && !s->request)) return 3;
        if (auto_calibrate(&s->echo,s->lut,p->data)) return 2;
        if (s->request && patch(s,p)) return 7;
    } else if (p->op==1) {
        if (s->request || s->tail || !s->echo.ready || !p->n || p->n>64 ||
            s->offset>0xfffffe00u) return 3;
        int16_t *y=s->corrected+15+s->buffered;
        int rc=auto_process(&s->echo,s->lut,p->data,y,p->n,0);
        if (rc>1) return 4;
        for (unsigned i=0;i<p->n;i++) s->raw[s->buffered+i]=p->data[i];
        s->offset+=p->n;
        s->buffered+=p->n;
        s->tail=p->n<64;
        if (rc) {s->request=1;return 1;}
    } else if (p->op==3) {
        if (s->request || !s->echo.ready) return 3;
        if (s->buffered) release(station,p,s->buffered<64?s->buffered:64);
        else terminal(s,p);
        return 0;
    } else return 3;
    if (s->buffered>320) release(station,p,64);
    return 0;
}

#ifdef PI_CUT_TEST
int _start(int16_t *p) {
    Input s;
    int d=p[0],n=p[1],start=p[2];
    s.echo.delay=(uint16_t)d;
    s.echo.reflection=(uint16_t)p[3];
    s.lut[0]=(uint16_t)p[4];
    s.lut[1]=(uint16_t)p[5];
    for(int i=0;i<n;i++) s.raw[start+i]=p[6+i];
    for(int i=0;i<n+15;i++) s.corrected[start+i]=p[6+n+i];
    return fit_cut(&s,start,start+n);
}
#endif
