#ifndef PI_JOURNAL_H
#define PI_JOURNAL_H
#include "station.h"
#include <stddef.h>
typedef struct {
    Port io;
    Station state;
    int16_t probe[128];
} Runtime;
#ifdef PI_CRC_TABLE
extern const uint32_t crc_table[256];
static inline uint32_t crc_step(uint32_t crc,uint8_t byte) {
    return (crc>>8)^crc_table[(crc^byte)&255u];
}
#endif
#define LUT_BEGIN offsetof(Runtime,state.input.lut)
#define LUT_END (LUT_BEGIN+sizeof(((Input*)0)->lut))
typedef struct {
    uint32_t format, job, sequence, cursor;
    uint8_t head[LUT_BEGIN], tail[sizeof(Runtime)-LUT_END];
    uint8_t reserved[2];
    uint32_t crc, commit;
} Record;
int journal_boot(Runtime *r, const Record *a,const Record *b,uint32_t job,uint32_t *cursor);
int journal_stage(const Runtime *r,const Record *a,const Record *b,uint32_t job,
                  uint32_t cursor,Record *out);
int journal_plan(const Record *a,const Record *b,uint32_t job,uint32_t cursor,
                 uint32_t header[4],uint32_t *commit);
int journal_command(Runtime *r);
#endif
