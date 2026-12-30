#include "pages.h"
_Static_assert(PAD<PAGE && PAD%4==0 && PAD+sizeof(Record)<=SLOT,"placement");
static const Record *at(const Medium *m,unsigned i) {
    return (const Record*)(const void*)(m->mapped+i*SLOT+PAD);
}

int page_boot(Runtime *r,const Medium *m,uint32_t job,uint32_t *cursor) {
    return journal_boot(r,at(m,0),at(m,1),job,cursor);
}

#ifndef PI_STREAM_PAGE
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
#else
/* The caller must freeze Runtime until this synchronous operation returns. */
#ifdef PI_CHUNKS
/* Contiguous spans in the serialized payload, excluding derived values. */
static int span(const Runtime *r,const uint32_t header[4],unsigned offset,
                uint8_t *dst,const uint8_t *readback,unsigned n) {
    const uint8_t *raw=(const uint8_t*)r;
    const uint8_t zeros[2]={0,0};
    while(n) {
        const uint8_t *src;
        unsigned size;
        if(offset<16) {
            src=(const uint8_t*)header+offset;
            size=16-offset;
        } else if(offset<16+LUT_BEGIN) {
            src=raw+(offset-16);
            size=16+LUT_BEGIN-offset;
        } else if(offset<offsetof(Record,reserved)) {
            src=raw+(offset-16+LUT_END-LUT_BEGIN);
            size=offsetof(Record,reserved)-offset;
        } else {
            src=zeros+(offset-offsetof(Record,reserved));
            size=offsetof(Record,crc)-offset;
        }
        if(size>n)size=n;
        unsigned i=0;
        if(dst) {
            for(;i+4<=size;i+=4) __builtin_memcpy(dst+i,src+i,4);
            for(;i<size;i++) dst[i]=src[i];
            dst+=size;
        } else {
            for(;i+4<=size;i+=4) {
                uint32_t a,b;
                __builtin_memcpy(&a,src+i,4);
                __builtin_memcpy(&b,readback+i,4);
                if(a!=b)return 1;
            }
            for(;i<size;i++) if(readback[i]!=src[i])return 1;
            readback+=size;
        }
        offset+=size;
        n-=size;
    }
    return 0;
}
#else
static uint8_t payload_byte(const Runtime *r,const uint32_t header[4],unsigned i) {
    const uint8_t *src=(const uint8_t*)r;
    if (i<16) return ((const uint8_t*)header)[i];
    i-=16;
    if (i<LUT_BEGIN) return src[i];
    i+=LUT_END-LUT_BEGIN;
    return i<sizeof(*r)?src[i]:0;
}
#endif
int page_save(Runtime *r,const Medium *m,Scratch *tmp,uint32_t job,uint32_t cursor) {
    uint32_t header[4],commit,crc=0xffffffffu;
    int k=journal_plan(at(m,0),at(m,1),job,cursor,header,&commit);
    if(k>1) return k;
    unsigned slot=(unsigned)k*SLOT, start=slot+PAD;
    const unsigned limit=offsetof(Record,crc),body=offsetof(Record,commit);
    for(unsigned i=0;i<SLOT;i+=SECTOR)
        if(m->erase(m->context,slot+i)) return 21;
    for(unsigned i=0;i<SLOT;i++) if(m->mapped[slot+i]!=255) return 22;
    for(unsigned i=0;i<body;) {
        unsigned n=PAGE-((start+i)%PAGE);
        if(n>body-i)n=body-i;
#ifdef PI_CHUNKS
        unsigned data=n<limit-i?n:limit-i;
        span(r,header,i,*tmp,0,data);
        for(unsigned j=0;j<data;j++) crc=crc_step(crc,(*tmp)[j]);
        if(data!=n) {
            uint32_t sum=~crc;
            __builtin_memcpy(*tmp+data,&sum,4);
        }
#else
        for(unsigned j=0;j<n;j++) {
            if(i+j<limit) {
                uint8_t v=payload_byte(r,header,i+j);
                (*tmp)[j]=v;
#ifdef PI_CRC_TABLE
                crc=crc_step(crc,v);
#else
                crc^=v;
                for(int b=0;b<8;b++) crc=(crc>>1)^((0u-(crc&1u))&0xedb88320u);
#endif
            } else (*tmp)[j]=(uint8_t)((~crc)>>(8*(i+j-limit)));
        }
#endif
        if(m->program(m->context,start+i,*tmp,n)) return 23;
        i+=n;
    }
#ifdef PI_CHUNKS
    if(span(r,header,0,0,m->mapped+start,limit))return 24;
#else
    for(unsigned i=0;i<limit;i++)
        if(m->mapped[start+i]!=payload_byte(r,header,i)) return 24;
#endif
    if(at(m,k)->crc!=~crc) return 24;
    if(m->program(m->context,start+body,(const uint8_t*)&commit,4)) return 25;
    if(at(m,k)->commit!=commit) return 26;
    return k;
}
#endif
