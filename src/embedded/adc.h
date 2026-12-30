#ifndef PI_ADC_H
#define PI_ADC_H
#include "capture.h"
/* Virtual DMA bank is immutable from IRQ assertion until ack. */
typedef struct {
    volatile uint32_t stream,number,length,ack;
    int16_t samples[64];
#ifdef PI_FRAME_CRC
    uint32_t check;
#endif
} Bank;
#define ADC ((Bank*)0x40000400u)
static uint32_t armed,channel,frames;
static int trouble(void) {
    return __atomic_load_n(&capture.fault,__ATOMIC_ACQUIRE);
}
#ifdef PI_FRAME_CRC
static int frame_ok(void) {
    const volatile uint8_t *header=(const volatile uint8_t *)ADC;
    const volatile uint8_t *data=(const volatile uint8_t *)ADC->samples;
    uint32_t crc=0xffffffffu;
    for(unsigned i=0;i<8;i++) crc=crc_step(crc,header[i]);
    for(unsigned i=0;i<128;i++) crc=crc_step(crc,data[i]);
    return (~crc)==ADC->check;
}
#endif
static void sensor_irq(void) {
    int rc=31;
    if (__atomic_load_n(&armed,__ATOMIC_ACQUIRE) &&
        ADC->stream==channel && ADC->number<frames && ADC->length==64
#ifdef PI_FRAME_CRC
        && frame_ok()
#endif
        )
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
