#include "pulse.h"

static void reset_group(PIState *s) {
    s->count = 0;
    s->clipped = 0;
}

static void blank(const PIState *s, PIEvent *out) {
    out->start = s->start;
    out->end = s->last;
    out->emitted = s->index;
    out->reason = PI_OK;
    out->first = out->final = -1;
    for (int j = 0; j < 4; ++j) out->ticks[j] = -1;
}

#ifndef PI_FIXED
static int32_t rounded(double x) {
    int32_t a = (int32_t)x;
    double tail = x - a;
    return a + (tail > 0.5 || (tail == 0.5 && (a & 1)));
}

#endif

static void read_pair(const PIState *s, const PIModel *m, int q, PIEvent *out) {
    unsigned gap = (unsigned)(s->last - s->start);
#ifdef PI_FIXED
    if (pi_ticks(s->window,m,q,out->ticks)) {
        out->reason = PI_CURRENT;
        return;
    }
#else
    double current[4];
    for (int j = 0; j < 4; ++j) current[j] = m->offset[j];
    for (int i = 0; i < 16; ++i) {
        double v = 0;
        for (int k = 0; k < 24; ++k)
            v = m->decay[i] * v + (double)s->window[k] / 4096.0;
        for (int j = 0; j < 4; ++j) current[j] += v * m->gain[i][j];
    }
    for (int j = 0; j < 4; ++j) {
        if (!(current[j] > 0.000001 && current[j] < 10.0)) {
            out->reason = PI_CURRENT;
            return;
        }
    }
#endif
    int winner = -1;
    int32_t low = INT32_MAX, second = INT32_MAX;
    for (int j = 0; j < 4; ++j) {
#ifdef PI_FIXED
        int32_t t = out->ticks[j];
#else
        int32_t t = rounded(1600.0 / (current[j] * q));
        out->ticks[j] = t;
#endif
        if (t < low) {
            second = low; low = t; winner = j;
        } else if (t < second) second = t;
    }
#ifdef PI_FIXED
    /* Gap in quarter units. Threshold = 2 + q/4 + 0.017. */
    if ((int64_t)(second-low)*q*1000 > 8068+1000*q) out->first = winner;
#else
    if ((int64_t)(second-low)*q > 8) out->first = winner;
#endif
    out->final = out->first;
    if (out->first < 0)
        out->final = 2*(gap >= 8) + (s->window[23-gap] > s->window[23]);
}

int pi_sample(PIState *s, const PIModel *m, int16_t x, int q, PIEvent *out) {
    if (!s || !m || !out || (q != 1 && q != 4 && q != 16)) return -1;
    s->history[s->cursor] = x;
    s->cursor = (s->cursor + 1) % 24;
    int emitted = 0;
    if (x >= 1434 || x < -6144) {
        if (!s->count) s->start = s->index;
        s->last = s->index;
        if (s->count < 3) ++s->count;
        if (x > 6144 || x < -6144) s->clipped = 1;
        if (s->count == 2) {
            for (unsigned j = 0; j < 24; ++j) {
                int16_t v = s->history[(s->cursor+j)%24];
                s->window[j] = v;
                if (v > 6144 || v < -6144) s->clipped = 1;
            }
        }
    } else if (s->count && s->index-s->last >= 15) {
        blank(s,out);
        uint64_t d = s->last-s->start;
        if (s->clipped) out->reason = PI_RANGE;
        else if (s->count != 2) out->reason = PI_COUNT;
        else if (!((d>=3 && d<=5) || (d>=11 && d<=13))) out->reason = PI_GAP;
        else read_pair(s,m,q,out);
        reset_group(s);
        emitted = 1;
    }
    ++s->index;
    return emitted;
}

int pi_flush(PIState *s, PIEvent *out) {
    if (!s || !out) return -1;
    if (!s->count) return 0;
    blank(s,out);
    out->reason = PI_TRUNCATED;
    reset_group(s);
    return 1;
}
