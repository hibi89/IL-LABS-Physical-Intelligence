#ifndef PI_ADC_H
#define PI_ADC_H
#include "capture.h"
/* Virtual DMA bank is immutable from IRQ assertion until ack. */
typedef struct {
    volatile uint32_t stream,number,length,ack;
    int16_t samples[64];
} Bank;
#define ADC ((Bank*)0x40000400u)
static uint32_t armed,channel,frames;
static int trouble(void) {
    return __atomic_load_n(&capture.fault,__ATOMIC_ACQUIRE);
}
static void sensor_irq(void) {
    int rc=31;
    if (__atomic_load_n(&armed,__ATOMIC_ACQUIRE) &&
        ADC->stream==channel && ADC->number<frames && ADC->length==64)
        rc=capture_push(&capture,ADC->number,ADC->samples);
    if(rc) __atomic_store_n(&capture.fault,1,__ATOMIC_RELEASE);
    ADC->ack=rc;
}
__attribute__((noinline)) static void wait_frame(void) {
    while (__atomic_load_n(&capture.tail,__ATOMIC_ACQUIRE)==
           __atomic_load_n(&capture.head,__ATOMIC_ACQUIRE) && !trouble()) {
        __asm__ volatile(".global adc_idle\nadc_idle: nop" ::: "memory");
    }
}
#endif
