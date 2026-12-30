#include "station.h"
typedef struct {Port io;Station state;} Job;
_Static_assert(sizeof(Port)==896 && sizeof(Job)<29000,"mailbox or stack");
int _start(Job *j) {
    int code=process(&j->state,&j->io);
    const Learner *l=&j->state.learner;
    uint32_t *m=j->io.metadata;
    m[0]=l->active;m[1]=l->revision;m[2]=l->phase;
    m[3]=l->tested;m[4]=l->yes;m[5]=l->wrong;
    m[6]=j->state.input.ended;
    m[7]=j->state.input.offset;
    return code;
}
