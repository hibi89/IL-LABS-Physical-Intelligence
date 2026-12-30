/* PD65: one owner, one outstanding write. Head stays pinned until commit. */
#include "journal.h"
typedef struct {
    uint8_t samples[128];
    uint32_t crc;
} Frame;

typedef struct {
    uint32_t used, head, count, checked, stream;
    Frame input;
    uint32_t origin;
    Frame ring[SLOTS];
} Queue;

_Static_assert(sizeof(Frame)==132 && offsetof(Queue,ring)==156,"ring ABI");

#ifndef HOST_CRC
static uint32_t checksum(uint32_t stream, uint32_t number, const Frame *f) {
    uint32_t v=~0u;
    for(unsigned k=0;k<32;k+=8) v=crc_step(v,stream>>k);
    for(unsigned k=0;k<32;k+=8) v=crc_step(v,number>>k);
    for(unsigned k=0;k<128;k++) v=crc_step(v,f->samples[k]);
    return ~v;
}
#endif

static unsigned slot(unsigned n) { return n<SLOTS?n:n-SLOTS; }

unsigned _start(Queue *q,unsigned op) {
    if(q->head>=SLOTS || q->count>SLOTS || q->used!=132*q->count ||
       q->checked>16 || q->stream>=4 || q->origin>384 ||
       q->origin%16 || q->head!=q->origin%SLOTS ||
       q->count>384-q->origin || (q->checked && q->count<16)) return 4;
    if(op==1) {
        if(q->count==SLOTS || q->origin+q->count==384) return 1;
        Frame *f=&q->ring[slot(q->head+q->count)];
        for(unsigned i=0;i<128;i++) f->samples[i]=q->input.samples[i];
#ifdef HOST_CRC
        f->crc=q->input.crc;
#else
        f->crc=checksum(q->stream,q->origin+q->count,&q->input);
#endif
        q->count++;
        q->used+=132;
        return 0;
    }
    if(op==2) {
        if(q->count<16 || q->checked==16) return 2;
#ifndef HOST_CRC
        Frame *f=&q->ring[slot(q->head+q->checked)];
        if(f->crc!=checksum(q->stream,q->origin+q->checked,f)) return 3;
#endif
        q->checked++;
        return 0;
    }
    if(op==3 && q->checked==16) {
        q->head=slot(q->head+16);
        q->count-=16;
        q->used-=2112;
        q->origin+=16;
        q->checked=0;
        return 0;
    }
    return 4;
}
