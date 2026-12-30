#include "pages.h"
_Static_assert(PAD<PAGE && PAD%4==0 && PAD+sizeof(Record)<=SLOT,"placement");
static const Record *at(const Medium *m,unsigned i) {
    return (const Record*)(const void*)(m->mapped+i*SLOT+PAD);
}

int page_boot(Runtime *r,const Medium *m,uint32_t job,uint32_t *cursor) {
    return journal_boot(r,at(m,0),at(m,1),job,cursor);
}

int page_save(Runtime *r,const Medium *m,Record *tmp,uint32_t job,uint32_t cursor) {
    int k=journal_stage(r,at(m,0),at(m,1),job,cursor,tmp);
    if(k>1) return k;
    unsigned slot=(unsigned)k*SLOT;
    for(unsigned i=0;i<SLOT;i+=SECTOR)
        if(m->erase(m->context,slot+i)) return 21;
    for(unsigned i=0;i<SLOT;i++) if(m->mapped[slot+i]!=255) return 22;
    const uint8_t *src=(const uint8_t*)tmp;
    unsigned start=slot+PAD, body=offsetof(Record,commit);
    for(unsigned i=0;i<body;) {
        unsigned n=PAGE-((start+i)%PAGE);
        if(n>body-i) n=body-i;
        if(m->program(m->context,start+i,src+i,n)) return 23;
        i+=n;
    }
    for(unsigned i=0;i<body;i++) if(m->mapped[start+i]!=src[i]) return 24;
    if(m->program(m->context,start+body,src+body,4)) return 25;
    for(unsigned i=0;i<sizeof(Record);i++) if(m->mapped[start+i]!=src[i]) return 26;
    return k;
}
