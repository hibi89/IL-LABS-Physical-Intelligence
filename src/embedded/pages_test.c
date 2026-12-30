#include "pages.h"
typedef struct {
    uint32_t action,job,cursor,bytes,stop,mode,calls,programmed;
} Request;
#ifdef PI_CAPTURE
#include "capture.h"
typedef struct {
    Runtime r; Request q; Scratch scratch;
    int16_t incoming[64]; Capture capture;
} Test;
#else
typedef struct { Runtime r; Request q; Scratch scratch; } Test;
#endif
_Static_assert(sizeof(Test)<=30300 && offsetof(Test,q)==23300,"RAM");
#define STORE ((uint8_t*)0x60000000u)

static unsigned available(Request *q,unsigned n) {
    q->calls++;
    if (q->calls!=q->stop) return n;
    if (q->mode==1) return 0;
    if (q->mode==2) return n/2;
    return n;
}
static int erase(void *ctx,unsigned offset) {
    Request *q=ctx;
    if (offset>=2*SLOT || offset%SECTOR) return 1;
    unsigned n=available(q,SECTOR);
    for(unsigned j=0;j<n;j++) STORE[offset+j]=255;
    if (q->calls==q->stop && q->mode==4) STORE[offset]=0;
    return q->calls==q->stop && q->mode<=3;
}
static int program(void *ctx,unsigned offset,const uint8_t *src,unsigned len) {
    Request *q=ctx;
    if (!len || offset+len>2*SLOT || offset%PAGE+len>PAGE) return 1;
    unsigned base=offset-offset%PAGE;
    for(unsigned i=0;i<PAGE;i++) if(STORE[base+i]!=255) return 1;
    unsigned n=available(q,len);
    for(unsigned j=0;j<n;j++) STORE[offset+j]&=src[j];
    q->programmed+=n;
    if (q->calls==q->stop && q->mode==4) STORE[offset]^=1;
    return q->calls==q->stop && q->mode<=3;
}
int _start(Test *t) {
    Request *q=&t->q;
    Runtime *r=&t->r;
    Medium m={STORE,q,erase,program};
    q->bytes=sizeof(*t);
#ifdef PI_CAPTURE
    if (q->action==3) return capture_push(&t->capture,q->cursor,t->incoming);
    if (__atomic_load_n(&t->capture.fault,__ATOMIC_ACQUIRE)) return 31;
    if (q->action==2) {
        if(t->capture.head || t->capture.tail) return 32;
        int k=page_boot(r,&m,q->job,&q->cursor);
        if(k==0 || k==1) t->capture.head=t->capture.tail=r->state.input.offset/64;
        return k;
    }
    if (!q->action && r->io.op==1 && r->state.input.request) return 32;
#endif
    if (q->action==1) return page_save(r,&m,&t->scratch,q->job,q->cursor);
    if (q->action==2) return page_boot(r,&m,q->job,&q->cursor);
#ifdef PI_CAPTURE
    int code=capture_command(&t->capture,r);
    if (code>=30) return code;
#else
    int code=journal_command(r);
#endif
    const Learner *l=&r->state.learner;
    uint32_t *v=r->io.metadata;
    v[0]=l->active;v[1]=l->revision;v[2]=l->phase;
    v[3]=l->tested;v[4]=l->yes;v[5]=l->wrong;
    v[6]=r->state.input.ended;v[7]=r->state.input.offset;
    return code;
}
