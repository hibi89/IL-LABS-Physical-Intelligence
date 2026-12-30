#include "echo.h"

_Static_assert(sizeof(EchoState) == 32, "state layout");

int echo_filter(EchoState *s, int16_t *x, uint32_t n, const uint16_t table[PI_WORDS],
                uint16_t delay, uint16_t gain) {
    if (delay < 2 || delay > 15 || s->cursor >= delay || gain > 11500)
        return 1;
    for (uint32_t i = 0; i < n; ++i) {
        int v = x[i];
        if (v < -8192 || v > 8192)
            return 2;
#ifdef PI_INLINE_INVERSE
        int restored = restored_value(table,v);
#else
        int restored = v < 0 ? -(int)table[-v] : (int)table[v];
#endif
        int reflection = s->previous[s->cursor] * (int)gain;
        int magnitude = reflection < 0 ? -reflection : reflection;
        int rounded = (magnitude + 8192) >> 14;
        restored -= reflection < 0 ? -rounded : rounded;
        if (restored < -32767 || restored > 32767)
            return 3;
        x[i] = (int16_t)restored;
        s->previous[s->cursor] = x[i];
        if (++s->cursor == delay)
            s->cursor = 0;
    }
    return 0;
}
