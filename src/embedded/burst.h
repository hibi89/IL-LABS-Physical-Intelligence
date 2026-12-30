#ifndef PI_BURST_H
#define PI_BURST_H
#include "charge.h"
/* Single foreground consumer. No pending request crosses a release boundary. */
typedef struct {
    const int16_t *data;
    uint32_t first, length, used, fault;
} Burst;
extern Burst burst;
static inline void send_until(uint32_t n) {
    uint32_t end=n-burst.first;
    if (burst.fault || end==burst.used) return;
    if (end>burst.length || end<burst.used) {burst.fault=1;return;}
    uint32_t count=end-burst.used;
    __asm__ volatile("dmb" ::: "memory");
    CELL->sample=(int32_t)(uintptr_t)(burst.data+burst.used);
    CELL->cmd=(int32_t)(256+count);
    if(CELL->winner!=(int32_t)count) burst.fault=1;
    burst.used=end;
}
#endif
