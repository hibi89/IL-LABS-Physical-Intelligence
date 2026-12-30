#include "journal.h"
#define FORMAT 0x50492501u
#define COMMITTED 0x3c795aa5u
_Static_assert(sizeof(Record)==6940 && offsetof(Record,commit)+4==sizeof(Record),"record");

static void copy(void *to,const void *from,unsigned n) {
    uint8_t *d=to;
    const uint8_t *s=from;
    for(unsigned i=0;i<n;i++) d[i]=s[i];
}

static int equal(const void *a,const void *b,unsigned n) {
    const uint8_t *x=a,*y=b;
    for(unsigned i=0;i<n;i++) if(x[i]!=y[i]) return 0;
    return 1;
}

static uint32_t checksum(const Record *r) {
    const uint8_t *p=(const uint8_t*)r;
    uint32_t result=0xffffffffu;
    for(unsigned i=0;i<offsetof(Record,crc);i++) {
        result^=p[i];
        for(int j=0;j<8;j++) result=(result>>1)^((0u-(result&1u))&0xedb88320u);
    }
    return ~result;
}

static int valid(const Record *r) {
    return r->format==FORMAT && r->job && r->sequence &&
           r->commit==COMMITTED && checksum(r)==r->crc;
}

static int newest(const Record *a,const Record *b,uint32_t job) {
    if(!job) return 11;
    int x=valid(a),y=valid(b);
    if(!x && !y) return 10;
    if(x && y && a->sequence==b->sequence && !equal(a,b,sizeof(*a))) return 12;
    int use_b=y && (!x || b->sequence>a->sequence);
    if((use_b?b:a)->job!=job) return 11;
    return use_b;
}

int journal_boot(Runtime *r,const Record *a,const Record *b,uint32_t job,uint32_t *cursor) {
    int k=newest(a,b,job);
    if(k>1) return k;
    const Record *in=k?b:a;
    copy(r,in->head,LUT_BEGIN);
    copy((uint8_t*)r+LUT_END,in->tail,sizeof(in->tail));
    Input *s=&r->state.input;
    if(s->buffered>384 || s->previous>s->offset || s->reader.n+s->buffered!=s->offset ||
       r->io.ready>4 || r->io.released>64 || r->state.learner.active>1 ||
       r->state.learner.phase>2) return 13;
    if(s->echo.ready) {
        AutoEcho check=s->echo;
        if(auto_calibrate(&check,s->lut,r->probe) || !equal(&check,&s->echo,sizeof(check)))
            return 13;
    } else {
        for(unsigned i=0;i<8193;i++) s->lut[i]=0;
    }
    *cursor=in->cursor;
    return k;
}

int journal_plan(const Record *a,const Record *b,uint32_t job,uint32_t cursor,
                 uint32_t header[4],uint32_t *commit) {
    int k=newest(a,b,job);
    if(k>1 && k!=10) return k;
    const Record *prev=k?b:a;
    if(k!=10 && (cursor<=prev->cursor || prev->sequence==UINT32_MAX)) return 14;
    if(k==10 && cursor!=0) return 15;
    header[0]=FORMAT;
    header[1]=job;
    header[2]=k==10?1:prev->sequence+1;
    header[3]=cursor;
    *commit=COMMITTED;
    return k==0?1:0;
}

/* Stage into a separate buffer. Media adapter erases the returned inactive
   slot and writes the staged bytes in order, committing the last word last. */
int journal_stage(const Runtime *r,const Record *a,const Record *b,uint32_t job,
                  uint32_t cursor,Record *out) {
    uint32_t header[4];
    int k=journal_plan(a,b,job,cursor,header,&out->commit);
    if(k>1) return k;
    copy(out,header,sizeof(header));
    copy(out->head,r,LUT_BEGIN);
    copy(out->tail,(const uint8_t*)r+LUT_END,sizeof(out->tail));
    out->reserved[0]=out->reserved[1]=0;
    out->crc=checksum(out);
    return k;
}

int journal_command(Runtime *r) {
    int code=process(&r->state,&r->io);
    if(r->io.op==2 && !code) copy(r->probe,r->io.data,sizeof(r->probe));
    if(!r->io.op) for(unsigned i=0;i<128;i++) r->probe[i]=0;
    return code;
}
