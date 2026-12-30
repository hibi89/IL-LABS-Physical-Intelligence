#include "learner.h"
#include "basis.h"
#ifdef PI_CELL
#include "charge.h"
#ifdef PI_AUDIT_RACE
uint32_t race_seen, race_index, race_fault;
#endif
#ifdef PI_BURST
#include "burst.h"
#endif
#endif

/* Only the inactive slot is modified before validation. */
int begin_fit(Learner *l, int extend) {
    if (l->phase || (extend && !l->revision)) return 1;
    Fit *f=&l->models[1-l->active];
    if (extend) {
        const uint8_t *p=(const uint8_t*)&l->models[l->active];
        for (unsigned i=0;i<sizeof(*f);i++) ((uint8_t*)f)[i]=p[i];
    } else {
        for (unsigned i=0;i<sizeof(*f);i++) ((uint8_t*)f)[i]=0;
        for (int i=0;i<16;i++) f->qr[i][i]=.1f;
    }
    l->backup=0;
    l->phase=1;
    l->tested=l->yes=l->wrong=l->mask=0;
    return 0;
}

static void insert(Fit *f,const float *m,unsigned y) {
    float v[21];
    for (int i=0;i<16;i++) v[i]=m[i];
    v[16]=1;
    for (unsigned k=0;k<4;k++) v[17+k]=(k==y);
    for (int j=0;j<17;j++) {
        float *r=f->qr[j], a=r[j], b=v[j];
        float h=__builtin_sqrtf(a*a+b*b);
        if (!h) continue;
        float c=a/h,s=b/h;
        r[j]=h;
        for (int k=j+1;k<21;k++) {
            float t=r[k];
            r[k]=c*t+s*v[k];
            v[k]=c*v[k]-s*t;
        }
    }
    f->train_mask|=1u<<y;
    f->trained++;
}

int solve_fit(Learner *l) {
    Fit *f=&l->models[1-l->active];
    if (l->phase!=1 || f->train_mask!=15) return 1;
    for (int k=0;k<4;k++) for (int j=16;j>=0;j--) {
        float sum=f->qr[j][17+k];
        for (int i=j+1;i<17;i++) sum-=f->qr[j][i]*f->w[i][k];
        if (!(f->qr[j][j]>0)) return 1;
        f->w[j][k]=sum/f->qr[j][j];
    }
    l->phase=2;
    return 0;
}

static int read_current(const float *m,const Fit *f,int32_t *ticks) {
    int best=-1, least=10000,next=10000;
    for (int k=0;k<4;k++) {
        float pos=0,neg=0;
        for (int i=0;i<16;i++) {
            float w=f->w[i][k];
            if (w>=0) pos+=w*m[i]; else neg-=w*m[i];
        }
        float current=4+f->w[16][k]+pos-neg;
        if (!(current>=1 && current<=9)) {
            for (int i=0;i<4;i++) ticks[i]=-1;
            return -1;
        }
        float x=.2f/current;
        /* -log(1-x), x <= .2 */
        float p=0;
        for (int i=12;i>=1;i--) p=x*(1.0f/i+p);
        float value=8000*p;
        int t=(int)value;
        float rest=value-t;
        if (rest>.5f || (rest==.5f && (t&1))) t++;
        ticks[k]=t;
        if (t<least) {next=least; least=t; best=k;}
        else if (t<next) next=t;
    }
    return next-least>=10 ? best : -1;
}

int label_event(Learner *l, const Decision *r, unsigned y) {
    if (y>=4 || r->reason || !l->phase) return 1;
    Fit *f=&l->models[1-l->active];
    if (l->phase==1) insert(f,r->memory,y);
    else {
        int32_t ticks[4];
        int k=read_current(r->memory,f,ticks);
        l->tested++;
        l->mask|=1u<<y;
        if (k>=0) {l->yes++; l->wrong+=((unsigned)k!=y);}
    }
    return 0;
}

int promote(Learner *l) {
    if (l->phase!=2) return 1;
    l->phase=0;
    if (l->mask!=15 || l->yes*2<l->tested || l->wrong*100>l->yes) return 2;
    l->backup=l->revision;
    l->active=1-l->active;
    l->revision++;
    return 0;
}

int rollback(Learner *l) {
    if (l->phase || !l->backup) return 1;
    l->active=1-l->active;
    l->revision=l->backup;
    l->backup=0;
    return 0;
}

/* If a single pulse fits within .08, neither double can win by .08. */
static int overlap(const Reader *r) {
    float v[15], single=1e6f;
    if (r->start<7) return -1;
    for (int i=0;i<15;i++) v[i]=r->ring[(r->start-7+i)%64]/4096.f;
    for (int j=0;j<36;j++) {
        float a=0,b=0;
        for (int i=0;i<15;i++) {
            float p=v[i]-strong[j][i],q=v[i]-.55f*strong[j][i];
            a+=p*p; b+=q*q;
        }
        if (a<single) single=a;
        if (b<single) single=b;
        if (single<.08f) return -1;
    }
#ifdef PI_FAST_SHAPE
    /* Expand ||v-a-b||^2. The cross term is shared by both directions. */
    float dot[2][60],norm=0;
    for (int i=0;i<15;i++) norm+=v[i]*v[i];
    for (int t=0;t<60;t++) for (int k=0;k<2;k++) {
        float e=norm;
        for (int i=0;i<15;i++) e+=weak[t][i]*(weak[t][i]-2*v[k?14-i:i]);
        dot[k][t]=e;
    }
    float best[2]={1e6f,1e6f};
    for (int j=0;j<36;j++) for (int k=0;k<2;k++) {
        float sum=0;
        for (int i=0;i<15;i++) sum+=strong[j][i]*(strong[j][i]-2*v[k?14-i:i]);
        for (int t=0;t<60;t++) {
            float e=sum+dot[k][t]+cross_terms[j][t];
            if (e<best[k]) best[k]=e;
        }
    }
#else
    float best[2]={1e6f,1e6f};
    for (int k=0;k<2;k++) for (int j=0;j<36;j++) for (int t=0;t<60;t++) {
        float e=0;
        for (int i=0;i<15;i++) {
            float p=v[k?14-i:i]-(strong[j][i]+weak[t][i]);
            e+=p*p;
            if (e>=best[k]) break;
        }
        if (e<best[k]) best[k]=e;
    }
#endif
    int k=best[1]<best[0];
    return best[k]<=.12f && single-best[k]>=.08f && best[1-k]-best[k]>=.08f?1-k:-1;
}

#ifdef PI_GROUP_MODE
__attribute__((noinline))
#endif
static void decide(const Reader *r,const Learner *l,Decision *o) {
    o->start=r->start; o->end=r->end; o->at=r->n;
    o->pair=o->race=o->final=-1;
    o->cpu=0;
    for (int i=0;i<4;i++) o->ticks[i]=-1;
    for (int i=0;i<16;i++) o->memory[i]=0;
    int g=r->end-r->start;
    o->reason=r->clip?4:r->count!=2?1:((g>=2&&g<=6)||(g>=10&&g<=14))?0:2;
    if (o->reason==1 && r->count==1) {
        o->final=overlap(r);
        o->cpu=(o->final>=0);
    }
    if (!o->reason) {
#ifdef PI_DIRECT
        (void)l;
        o->final=2*(g>=8)+(r->first>r->last);
#else
#ifdef PI_CELL
        if (!l->revision)
#endif
        for (int i=0;i<16;i++) o->memory[i]=r->snapshot[i];
        if (!l->revision) return;
#ifndef PI_RACE_FIRST
        float dt=clock_gap[g], dv=(amp_gap[g]*r->first-1.03f*r->last)/4096.f-.007f;
        if (__builtin_fabsf(dt)>.05f && __builtin_fabsf(dv)>.08f)
            o->pair=2*(dt<0)+(dv>0);
#endif
#ifdef PI_CELL
#ifdef PI_LATCH
        for(int k=0;k<4;k++) o->ticks[k]=(int32_t)r->snapshot[k];
        o->race=(int32_t)r->snapshot[4];
#ifdef PI_LANE_TAG
        /* The converter attaches the physical lane before digital routing. */
        unsigned bad=0;
        for(unsigned i=0;i<4;i++) {
            unsigned word=(unsigned)o->ticks[i];
#ifdef PI_PILOT
            /* 24 bits fit the exact integer range of the float latch. */
            static const unsigned reference[4]={552,410,296,203};
            unsigned pilot=(word>>12)&1023u;
            bad|=(word>>22)^i;
            bad|=(pilot+12u-reference[i])>24u;
#else
            bad|=(word>>12)^(i+1);
#endif
            o->ticks[i]=(word&4095u)==4095u?-1:(int32_t)(word&4095u);
        }
        if(bad) o->race=-1;
#endif
#else
        CELL->cmd=READ_CELL;
        for(int k=0;k<4;k++) o->ticks[k]=CELL->ticks[k];
        o->race=CELL->winner;
#endif
#else
        o->race=read_current(o->memory,&l->models[l->active],o->ticks);
#endif
#ifdef PI_RACE_FIRST
        /* Leave pair unset. Only an absent/invalid winner needs the CPU. */
        o->cpu=(unsigned)o->race>=4u;
#ifdef PI_AUDIT_RACE
        if (!o->cpu) {
            unsigned bit=1u<<o->race;
            unsigned audit=(race_index++ & 15u)==0;
            if (race_fault || !(race_seen & bit) || audit) {
                o->pair=2*(g>=8)+(r->first>r->last);
                if (o->pair!=o->race) race_fault=1;
                race_seen|=bit;
                o->cpu=race_fault;
            }
        }
#endif
        o->final=o->cpu?2*(g>=8)+(r->first>r->last):o->race;
#else
        o->cpu=o->pair<0 || o->pair!=o->race;
        o->final=o->cpu?2*(g>=8)+(r->first>r->last):o->pair;
#endif
#endif
    }
    if (o->final>=0) {
        for (uint32_t i=r->end>30?r->end-30:0;i<=r->end+15;i++)
            if (r->ring[i%64]<-696) {o->final=-1; o->reason=5; break;}
    }
}

void veto(Decision *o,uint32_t a,uint32_t b) {
    if (a<=o->end && o->start<b) {o->final=-1; o->reason=6;}
}

#ifdef PI_GROUP_MODE
#define PI_LIVE live
int advance_group(Reader *r,const Learner *l,int16_t x,Decision *o,
                  unsigned live,uint32_t last_hold,uint32_t *held) {
    (void)live;
#else
#define PI_LIVE l->revision
int advance(Reader *r,const Learner *l,int16_t x,Decision *o) {
#endif
    uint32_t k=r->n-1;
    int v=r->prev,ready=0;
    if ((v>=1147 && r->left<v && v>=x) || v< -6144) {
        if (!r->count) {r->start=k; r->first=v;}
        r->end=k; r->last=v;
        ++r->count;
#ifdef PI_GROUP_MODE
        /* Equivalent to testing end == n-2 just after this sample. */
        if (last_hold>r->start) *held=1;
#endif
#ifndef PI_DIRECT
#ifdef PI_CELL
        if (PI_LIVE) {
            if (r->count==2) {
#ifdef PI_BURST
                send_until(r->n);
#endif
                CELL->cmd=HOLD_CELL;
#ifdef PI_LATCH
                CELL->cmd=READ_CELL;
                for(int i=0;i<4;i++) r->snapshot[i]=(float)CELL->ticks[i];
                r->snapshot[4]=(float)CELL->winner;
#endif
            }
        } else
#endif
        if (r->count==2) for (int i=0;i<16;i++) r->snapshot[i]=r->memory[i];
#endif
    }
    if (r->count) {
        if (v>6144 || v< -6144) r->clip=1;
        if (k-r->end>=15) {
            decide(r,l,o); ready=1;
            r->count=r->clip=0;
        }
    }
    r->ring[r->n++%64]=x;
#ifndef PI_DIRECT
#ifdef PI_CELL
#ifdef PI_BURST
    if (PI_LIVE) { /* The caller submits this interval. */ }
#else
    if (PI_LIVE) CELL->sample=x;
#endif
    else
#endif
    for (int i=0;i<16;i++) r->memory[i]=r->memory[i]*decay[i]+x/4096.f;
#endif
    r->left=v; r->prev=x;
    return ready;
}

#undef PI_LIVE
