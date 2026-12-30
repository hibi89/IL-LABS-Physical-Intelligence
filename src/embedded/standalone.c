/* PD34 virtual peripherals. No physical flash or ADC driver. */
#include "capture.h"
#include "pages.h"
#ifdef PI_CELL
#include "charge.h"
#ifdef PI_BURST
#include "burst.h"
#endif
#endif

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
#ifdef PI_IRQ
#include "adc.h"
#else
static int16_t frame[64];
#endif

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
#if defined(PI_EARLY_SAMPLE) && defined(PI_CELL)
    /* Snapshot the volatile voltages before the blocking storage fence. */
    if(r.state.learner.revision && (r.io.code>>8)!=RESET_INPUT)
        cell_save(&r.state.input.reader);
#endif
#ifdef PI_SYNC
    /* EVENT acknowledges staging only. Persist the group before the cursor. */
    if(exchange(7,r.io.code&255,pos)!=pos || trouble()) fail(42);
#endif
#if defined(PI_CELL) && !defined(PI_EARLY_SAMPLE)
    if(r.state.learner.revision && (r.io.code>>8)!=RESET_INPUT)
        cell_save(&r.state.input.reader);
#endif
    int k=page_save(&r,&media,&scratch,job,pos);
    if (k!=0 && k!=1) fail(100+k);
}
static void run(void) {
    job=BUS->job;
    if (!job) fail(10);
    int boot=page_boot(&r,&media,job,&pos);
    if (boot==10) {
        for(unsigned i=0;i<2*SLOT;i++) if(STORE[i]!=255) fail(11);
#ifdef PI_DIRECT
        r.io.code=2u|(RESET_INPUT<<8);
#endif
        checkpoint();
    } else if (boot!=0 && boot!=1) fail(12);
#ifdef PI_SYNC
    if(exchange(8,r.io.code&255,pos)!=1) fail(43);
#endif
#if defined(PI_DIRECT) && defined(PI_PIPELINE)
    if ((r.io.code>>8)!=RESET_INPUT && (r.io.code>>8)!=DONE) fail(44);
#endif
    Input *in=&r.state.input;
    Port *p=&r.io;
    if(in->offset%64) fail(13);
    capture.head=capture.tail=in->offset/64;
#ifdef PI_WINDOW
#ifndef PI_PIPELINE
    unsigned deferred=0;
#endif
#endif
#ifdef PI_CELL
    if ((p->code>>8)!=RESET_INPUT) cell_load(&r.state.learner,&in->reader);
#endif
    for (;;) {
        unsigned stream=p->code&255,op=p->code>>8,next=FEED;
#ifdef PI_IRQ
        if (trouble()) fail(31);
#endif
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
#ifdef PI_IRQ
            if (!__atomic_load_n(&armed,__ATOMIC_ACQUIRE)) {
                unsigned length=exchange(6,stream,64);
                if (!length || length%64 || length<in->offset || length>0xfffffe00u) fail(16);
                channel=stream;
                frames=length/64;
                __atomic_store_n(&armed,1,__ATOMIC_RELEASE);
                ADC->ack=1;
            }
            if (in->offset/64==frames) {p->op=3; break;}
            wait_frame();
            if(trouble()) fail(31);
#else
            unsigned n=exchange(FRAME,stream,64);
            if (!n) {p->op=3; break;}
            if (n!=64) fail(16);
            for(unsigned i=0;i<64;i++) frame[i]=BUS->data[i];
            if(capture_push(&capture,in->offset/64,frame)) fail(17);
#endif
            p->op=1; p->n=64;
            break;
        }
        case LABEL: p->op=5; p->n=p->ready; break;
        case SOLVE: p->op=6; stream=1; next=RESET_INPUT; break;
        case PROMOTE: p->op=7; stream=2; next=RESET_INPUT; break;
        default: fail(18);
        }
        int code=capture_command(&capture,&r);
#ifdef PI_GAP_CODE
        if(code==31 && trouble()) fail(31);
#endif
#ifdef PI_BURST
        if(burst.fault) fail(41);
#endif
#ifdef PI_CELL
        if(!code && op==RESET_INPUT) cell_load(&r.state.learner,&in->reader);
#endif
        if(code==1 && p->op==1) next=CAL;
        else if(code) fail(200+code);
        if(p->ready) {
            for(unsigned i=0;i<p->ready;i++)
                for(unsigned j=0;j<48;j++) BUS->output[i][j]=((uint8_t*)&p->out[i])[j];
#ifdef PI_IRQ
            if(trouble()) fail(31);
#endif
            if(exchange(EVENT,stream,p->ready)!=p->ready) fail(19);
            if(stream<2) {
                for(unsigned i=0;i<p->ready;i++) p->data[i]=BUS->data[i];
                next=LABEL;
            }
        }
        if(next==FEED && in->ended) {
#ifdef PI_IRQ
            __atomic_store_n(&armed,0,__ATOMIC_RELEASE);
#endif
            if(stream==0) next=SOLVE;
            if(stream==1) next=PROMOTE;
            if(stream==2) {next=RESET_INPUT;stream=3;}
            else if(stream==3) next=DONE;
        }
        p->code=stream|(next<<8);
        pos++;
#ifdef PI_IRQ
        if(trouble()) fail(31);
#endif
#ifdef PI_WINDOW
#ifdef PI_PIPELINE
        if(next>=SOLVE || op==SOLVE || op==PROMOTE || (op==FEED && next==RESET_INPUT)) checkpoint();
#else
        if (deferred || next>=SOLVE || op==SOLVE || op==PROMOTE) {
            checkpoint();
            deferred=0;
        } else if (pos%128==0) {
            if (stream>=2 && in->reader.count==1) deferred=1;
            else checkpoint();
        }
#endif
#else
        if(pos%128==0 || next>=SOLVE || op==SOLVE || op==PROMOTE) checkpoint();
#endif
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
__attribute__((section(".vectors"),used)) const uintptr_t vectors[]={
    (uintptr_t)_top,(uintptr_t)_start,[2 ... 15]=(uintptr_t)trap
#ifdef PI_IRQ
    ,[16]=(uintptr_t)sensor_irq
#endif
};
