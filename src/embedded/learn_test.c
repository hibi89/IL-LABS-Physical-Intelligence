#include "learner.h"
typedef struct {
    Learner l;
    Reader r;
    uint32_t op, count, ready, intervals;
    uint32_t spans[16][2];
    int16_t data[128];
    Decision events[8];
} Test;
_Static_assert(sizeof(Learner)==3448 && sizeof(Reader)==284 &&
               sizeof(Decision)==112 && sizeof(Test)==5028,"layout");

int _start(Test *t) {
    switch (t->op) {
    case 0:
        for (unsigned i=0;i<sizeof(t->r);i++) ((uint8_t*)&t->r)[i]=0;
        t->ready=0;
        return 0;
    case 1:
        if (t->count>128 || t->intervals>16 || t->r.n>0xfffffe00u) return 3;
        t->ready=0;
        for (unsigned i=0;i<t->count;i++) {
            if (t->ready>=8) return 4;
            Decision *o=&t->events[t->ready];
            if (advance(&t->r,&t->l,t->data[i],o)) {
                for (unsigned j=0;j<t->intervals;j++) veto(o,t->spans[j][0],t->spans[j][1]);
                t->ready++;
            }
        }
        return 0;
    case 2: return begin_fit(&t->l,t->count);
    case 3:
        if (t->ready>8 || t->count!=t->ready) return 5;
        for (unsigned i=0;i<t->ready;i++)
            if (t->data[i]!=-1 && (t->events[i].reason || (unsigned)t->data[i]>=4))
                return 5;
        for (unsigned i=0;i<t->ready;i++)
            if (t->data[i]!=-1 && label_event(&t->l,&t->events[i],t->data[i])) return 6;
        t->ready=0;
        return 0;
    case 4: return solve_fit(&t->l);
    case 5: return promote(&t->l);
    case 6: return rollback(&t->l);
    default:return 7;
    }
}
