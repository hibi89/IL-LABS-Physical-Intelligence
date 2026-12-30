#include "journal.h"
typedef struct {
    uint32_t action,job,cursor,bytes;
} Request;

int _start(Runtime *r) {
    Request *q=(Request*)0x20006000u;
    const Record *a=(const Record*)0x60000000u,*b=(const Record*)0x60002000u;
    Record *staged=(Record*)0x60004000u;
    q->bytes=sizeof(Record);
    if(q->action==1) return journal_stage(r,a,b,q->job,q->cursor,staged);
    if(q->action==2) return journal_boot(r,a,b,q->job,&q->cursor);
    int code=journal_command(r);
    const Learner *l=&r->state.learner;
    uint32_t *m=r->io.metadata;
    m[0]=l->active;m[1]=l->revision;m[2]=l->phase;
    m[3]=l->tested;m[4]=l->yes;m[5]=l->wrong;
    m[6]=r->state.input.ended;m[7]=r->state.input.offset;
    return code;
}
