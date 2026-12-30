/* PD34 virtual peripherals. No physical flash or ADC driver. */
#include "capture.h"
#include "pages.h"

typedef struct {
    uint32_t kind,stream,at,cursor,count,answer,job;
    int16_t data[128];
    uint8_t output[4][48];
} Bus;
#define BUS ((volatile Bus*)0x40000000u)
#define STORE ((uint8_t*)0x60000000u)
enum { PROBE=1, FRAME, EVENT, FINISHED, FAILED };
enum { BEGIN, RESET_INPUT, CAL, FEED, LABEL, SOLVE, PROMOTE, DONE };
static Runtime r;
static Capture capture;
static Scratch scratch;
static uint32_t pos,job;
static int16_t frame[64];

static int erase(void *ctx,unsigned off) {
    (void)ctx;
    if (off%SECTOR || off>=2*SLOT) return 1;
    for(unsigned i=0;i<SECTOR;i++) STORE[off+i]=255;
    return 0;
}
static int program(void *ctx,unsigned off,const uint8_t *src,unsigned n) {
    (void)ctx;
    if (!n || n>PAGE-off%PAGE || off>=2*SLOT) return 1;
    for(unsigned i=0;i<n;i++) STORE[off+i]&=src[i];
    return 0;
}
static const Medium media={STORE,0,erase,program};

__attribute__((noinline)) static uint32_t exchange(unsigned kind,unsigned stream,unsigned count) {
    BUS->stream=stream;
    BUS->at=r.state.input.offset;
    BUS->cursor=pos;
    BUS->count=count;
    BUS->kind=kind;
    __asm__ volatile(".global bus_wait\nbus_wait:" ::: "memory");
    while (BUS->kind) {}
    return BUS->answer;
}
__attribute__((noreturn)) static void trap(void) {
    exchange(FAILED,0,99);
    for (;;) {}
}
__attribute__((noreturn)) static void fail(unsigned why) {
    exchange(FAILED,r.io.code&255,why);
    for (;;) {}
}
static void checkpoint(void) {
    int k=page_save(&r,&media,&scratch,job,pos);
    if (k!=0 && k!=1) fail(100+k);
}
static void run(void) {
    job=BUS->job;
    if (!job) fail(10);
    int boot=page_boot(&r,&media,job,&pos);
    if (boot==10) {
        for(unsigned i=0;i<2*SLOT;i++) if(STORE[i]!=255) fail(11);
        checkpoint();
    } else if (boot!=0 && boot!=1) fail(12);
    Input *in=&r.state.input;
    Port *p=&r.io;
    if(in->offset%64) fail(13);
    capture.head=capture.tail=in->offset/64;
    for (;;) {
        unsigned stream=p->code&255,op=p->code>>8,next=FEED;
        if (stream>3 || pos==UINT32_MAX) fail(14);
        if (op==DONE) {
            exchange(FINISHED,stream,r.state.learner.revision);
            for (;;) {}
        }
        p->offset=in->offset;
        p->n=0;
        switch(op) {
        case BEGIN: p->op=4; next=RESET_INPUT; break;
        case RESET_INPUT: p->op=0; next=CAL; break;
        case CAL:
            if (exchange(PROBE,stream,128)!=128) fail(15);
            p->op=2; p->n=128;
            for(unsigned i=0;i<128;i++) p->data[i]=BUS->data[i];
            break;
        case FEED: {
            unsigned n=exchange(FRAME,stream,64);
            if (!n) {p->op=3; break;}
            if (n!=64) fail(16);
            for(unsigned i=0;i<64;i++) frame[i]=BUS->data[i];
            if(capture_push(&capture,in->offset/64,frame)) fail(17);
            p->op=1; p->n=64;
            break;
        }
        case LABEL: p->op=5; p->n=p->ready; break;
        case SOLVE: p->op=6; stream=1; next=RESET_INPUT; break;
        case PROMOTE: p->op=7; stream=2; next=RESET_INPUT; break;
        default: fail(18);
        }
        int code=capture_command(&capture,&r);
        if(code==1 && p->op==1) next=CAL;
        else if(code) fail(200+code);
        if(p->ready) {
            for(unsigned i=0;i<p->ready;i++)
                for(unsigned j=0;j<48;j++) BUS->output[i][j]=((uint8_t*)&p->out[i])[j];
            if(exchange(EVENT,stream,p->ready)!=p->ready) fail(19);
            if(stream<2) {
                for(unsigned i=0;i<p->ready;i++) p->data[i]=BUS->data[i];
                next=LABEL;
            }
        }
        if(next==FEED && in->ended) {
            if(stream==0) next=SOLVE;
            if(stream==1) next=PROMOTE;
            if(stream==2) {next=RESET_INPUT;stream=3;}
            else if(stream==3) next=DONE;
        }
        p->code=stream|(next<<8);
        pos++;
        if(pos%128==0 || next>=SOLVE || op==SOLVE || op==PROMOTE) checkpoint();
    }
}

extern uint32_t _zero[],_end[],_top[];
__attribute__((noreturn)) void _start(void) {
    *(volatile uint32_t*)0xe000ed88u |= 0xfu<<20;
    __asm__ volatile("dsb\nisb" ::: "memory");
    for(volatile uint32_t *p=_zero;p<_end;p++) *p=0;
    run();
    trap();
}
__attribute__((section(".vectors"),used)) const uintptr_t vectors[16]={
    (uintptr_t)_top,(uintptr_t)_start,[2 ... 15]=(uintptr_t)trap
};
