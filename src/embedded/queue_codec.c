/* PD60, single-owner sensor queue. Prepare never frees a byte before ACK. */
#include <stdint.h>
#include <stddef.h>
#ifdef PI_WIDE
#define CAP (17u * 1024u)
#else
#define CAP (13u * 1024u)
#endif
#define FRAME 132u
typedef struct {
    uint32_t used,head,count,prepared,mode;
    uint8_t input[FRAME],output[16*FRAME],ring[CAP];
#ifdef PI_SLICE
    uint32_t index;
#endif
} Queue;
#ifdef PI_SLICE
_Static_assert(sizeof(Queue)==2268+CAP,"recorder layout");
#else
_Static_assert(sizeof(Queue)==15576,"recorder layout");
#endif

static unsigned next(unsigned p,unsigned n) {
    p+=n;
    return p<CAP?p:p-CAP;
}
static void put(Queue *q,unsigned *p,uint8_t b) {
    q->ring[*p]=b;
    *p=next(*p,1);
}
static uint8_t get(const Queue *q,unsigned *p) {
    uint8_t b=q->ring[*p];
    *p=next(*p,1);
    return b;
}
static unsigned sample(const uint8_t *p) {
    return p[0]|((unsigned)p[1]<<8);
}
static unsigned push(Queue *q) {
    unsigned w[8],size=9;
#ifdef PI_SLICE
    if(q->mode==2 && q->count<16) size=133;
    else
#endif
    if(q->mode) {
        for(unsigned j=0;j<8;j++) {
            unsigned peak=0;
            for(unsigned i=0;i<8;i++) {
                unsigned v=sample(q->input+16*j+2*i);
                peak|=v&32768?65535u-v:v;
            }
            w[j]=peak?33u-__builtin_clz(peak):1;
            size+=w[j];
        }
        if(size>133) size=133;
    } else size=132;
    if(size>CAP-q->used) return 1;
    unsigned p=next(q->head,q->used);
    if(q->mode) put(q,&p,(uint8_t)size);
    if(!q->mode || size==133) {
        for(unsigned i=0;i<FRAME;i++) put(q,&p,q->input[i]);
    } else {
        for(unsigned j=0;j<8;j+=2)
            put(q,&p,(uint8_t)((w[j]-1)|((w[j+1]-1)<<4)));
        for(unsigned j=0;j<8;j++) {
            unsigned bits=0,n=0,mask=(1u<<w[j])-1;
            for(unsigned i=0;i<8;i++) {
                bits|=(sample(q->input+16*j+2*i)&mask)<<n;
                n+=w[j];
                while(n>=8) { put(q,&p,(uint8_t)bits); bits>>=8; n-=8; }
            }
        }
        for(unsigned i=128;i<FRAME;i++) put(q,&p,q->input[i]);
    }
    q->used+=size;
    q->count++;
    return 0;
}
static unsigned prepare(Queue *q) {
#ifdef PI_SLICE
    if(q->count<16 || q->index>=16) return 2;
    unsigned consumed=q->prepared,p=next(q->head,consumed);
    {
        unsigned k=q->index;
#else
    if(q->count<16 || q->prepared) return 2;
    unsigned p=q->head,consumed=0;
    for(unsigned k=0;k<16;k++) {
#endif
        uint8_t *out=q->output+k*FRAME;
        unsigned size=q->mode?get(q,&p):132;
        if(size<17 || size>133 || consumed+size>q->used) return 3;
        consumed+=size;
        if(!q->mode || size==133) {
            for(unsigned i=0;i<FRAME;i++) out[i]=get(q,&p);
        } else {
            unsigned widths[8],total=9;
            for(unsigned j=0;j<8;j+=2) {
                unsigned v=get(q,&p);
                widths[j]=(v&15)+1;
                widths[j+1]=(v>>4)+1;
                total+=widths[j]+widths[j+1];
            }
            if(size!=total) return 3;
            for(unsigned j=0;j<8;j++) {
                unsigned bits=0,n=0,w=widths[j],sign=1u<<(w-1);
                for(unsigned i=0;i<8;i++) {
                    while(n<w) { bits|=(unsigned)get(q,&p)<<n; n+=8; }
                    unsigned v=((bits&(2*sign-1))^sign)-sign;
                    *out++=(uint8_t)v;
                    *out++=(uint8_t)(v>>8);
                    bits>>=w; n-=w;
                }
            }
            for(unsigned i=0;i<4;i++) *out++=get(q,&p);
        }
    }
#ifdef PI_SLICE
    q->index++;
#endif
    q->prepared=consumed;
    return 0;
}
unsigned _start(Queue *q,unsigned op) {
#ifdef PI_SLICE
    if(q->mode>2 || q->index>16 || (op==3 && q->index!=16)) return 4;
    if(q->head>=CAP || q->used>CAP ||
#else
    if(q->head>=CAP || q->used>CAP || q->mode>1 ||
#endif
       q->prepared>q->used || q->count>q->used/17) return 4;
    if(op==1) return push(q);
    if(op==2) return prepare(q);
    if(op==3 && q->prepared && q->count>=16) {
        q->head=next(q->head,q->prepared);
        q->used-=q->prepared;
        q->prepared=0;
#ifdef PI_SLICE
        q->index=0;
#endif
        q->count-=16;
        return 0;
    }
    return 4;
}
