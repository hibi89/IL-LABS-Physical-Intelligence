#include "capture.h"
#define get(p) __atomic_load_n((p),__ATOMIC_ACQUIRE)
#define put(p,v) __atomic_store_n((p),(v),__ATOMIC_RELEASE)
_Static_assert(__atomic_always_lock_free(4,0),"atomic counters");
int capture_push(Capture *c,uint32_t frame,const int16_t *data) {
    if (get(&c->fault)) return 31;
    uint32_t h=get(&c->head);
    if (frame!=h || h>=0x3fffff8u || h-get(&c->tail)>=BLOCKS) {
        put(&c->fault,1);
        return 31;
    }
    for (unsigned i=0;i<64;i++) c->data[h%BLOCKS][i]=data[i];
    put(&c->head,h+1);
    return 0;
}

int capture_command(Capture *c,Runtime *r) {
    Port *p=&r->io;
    if (get(&c->fault)) return 31;
    uint32_t t=get(&c->tail),h=get(&c->head);
    if (p->op==1) {
        if (t==h) return 30;
        if (p->offset!=64*t || p->n!=64) return 32;
        for (unsigned i=0;i<64;i++) p->data[i]=c->data[t%BLOCKS][i];
    } else if ((p->op==3 || !p->op) && t!=h) return 32;
    int code=journal_command(r);
    if (p->op==1 && code<=1) put(&c->tail,t+1);
    if (!p->op && !code) {
        put(&c->tail,0);
        put(&c->head,0);
    }
    return get(&c->fault)?31:code;
}
