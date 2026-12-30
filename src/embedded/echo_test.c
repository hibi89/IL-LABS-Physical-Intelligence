#include "echo.h"
typedef struct {
    EchoState state;
    uint16_t table[8193];
    uint16_t delay, gain, n;
    int16_t data[256];
} Fixture;
_Static_assert(sizeof(Fixture)==16936,"fixture layout");
int _start(Fixture *f) {
    if (f->n > 256) return 4;
    return echo_filter(&f->state, f->data, f->n, f->table, f->delay, f->gain);
}
