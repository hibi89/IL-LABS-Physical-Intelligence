#ifndef PI_PAGES_H
#define PI_PAGES_H
#include "journal.h"
#define SECTOR 4096u
#define PAGE 256u
#define SLOT (2u*SECTOR)
#define PAD (28u*PAGE - offsetof(Record,commit))
typedef struct {
    const uint8_t *mapped;
    void *context;
    int (*erase)(void *ctx, unsigned offset);
    int (*program)(void *ctx, unsigned offset,const uint8_t *src,unsigned length);
} Medium;
int page_boot(Runtime *r,const Medium *m,uint32_t job,uint32_t *cursor);
#ifdef PI_STREAM_PAGE
typedef uint8_t Scratch[PAGE];
#else
typedef Record Scratch;
#endif
int page_save(Runtime *r,const Medium *m,Scratch *scratch,uint32_t job,uint32_t cursor);
#endif
