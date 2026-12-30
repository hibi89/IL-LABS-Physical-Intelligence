#include "auto_echo.h"
typedef struct {
    AutoEcho state;
    uint16_t table[8193];
    uint16_t command,length;
    int16_t probe[128],raw[64],out[64];
} Job;
_Static_assert(sizeof(AutoEcho)==40 && sizeof(Job)==16942,"layout");
int _start(Job *j) {
    if (j->command==0) return auto_calibrate(&j->state,j->table,j->probe);
    if (j->command>2) return 5;
    return auto_process(&j->state,j->table,j->raw,j->out,j->length,j->command==2);
}
