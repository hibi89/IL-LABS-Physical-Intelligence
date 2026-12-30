#include "recovery.h"
#define MAGIC 0x50493037u
#define COMMIT 0x5ac33ca5u

static uint32_t checksum(const PIRecord *r) {
    const unsigned char *p=(const unsigned char*)r;
    uint32_t c=0xffffffffu;
    for (unsigned i=0;i<__builtin_offsetof(PIRecord,crc);++i) {
        c^=p[i];
        for(unsigned b=0;b<8;++b)c=(c>>1)^((0u-(c&1u))&0xedb88320u);
    }
    return ~c;
}
static void copy_bytes(void *dest,const void *src,unsigned n) {
    unsigned char *d=dest;
    const unsigned char *s=src;
    for(unsigned i=0;i<n;++i)d[i]=s[i];
}
static int same(const void *x,const void *y,unsigned n) {
    const unsigned char *a=x,*b=y;
    for(unsigned i=0;i<n;++i) if(a[i]!=b[i])return 0;
    return 1;
}
static int valid(const PIRecord *r) {
    return r && r->magic==MAGIC && r->sequence && r->commit==COMMIT &&
        r->pending<=1 && r->state.cursor<24 && r->state.count<=3 &&
        r->crc==checksum(r);
}
int pi_boot(const PIRecord *a,const PIRecord *b,const PIConfig *wanted) {
    int va=valid(a),vb=valid(b);
    if(!va&&!vb)return PI_EMPTY;
    if(va&&vb&&a->sequence==b->sequence&&!same(a,b,PI_BYTES))return PI_CONFLICT;
    int take_b=vb&&(!va||b->sequence>a->sequence);
    const PIRecord *latest=take_b?b:a;
    if(!wanted||!same(&latest->config,wanted,sizeof(*wanted)))return PI_CONFIG;
    return take_b;
}
int pi_next(const PIRecord *old,PIRecord *out,const PIConfig *cfg,
            uint64_t offset,const int16_t *x,unsigned n,int acknowledged) {
    if(!out||!cfg||out==old||n>15||(n&&!x)||!cfg->stream||!cfg->training||
       !cfg->calibration||(cfg->q!=1&&cfg->q!=4&&cfg->q!=16))return PI_INVALID;
    if(old) {
        if(!valid(old)||old->sequence==UINT32_MAX)return PI_INVALID;
        if(old->pending&&!acknowledged)return PI_BUSY;
        if(old->state.index!=offset || offset>UINT64_MAX-n)return PI_OFFSET;
        if(old->config.stream!=cfg->stream)return PI_CONFIG;
        if(!same(&old->config,cfg,sizeof(*cfg))&&(old->state.count||n))return PI_BUSY;
    } else if(offset||n) return PI_INVALID;
    unsigned char *dst=(unsigned char*)out;
    for(unsigned i=0;i<sizeof(*out);++i)dst[i]=0;
    out->magic=MAGIC;
    out->sequence=old?old->sequence+1:1;
    copy_bytes(&out->config,cfg,sizeof(*cfg));
    if(old)copy_bytes(&out->state,&old->state,sizeof(out->state));
    for(unsigned i=0;i<n;++i) {
        int rc=pi_sample(&out->state,&cfg->model,x[i],(int)cfg->q,&out->event);
        if(rc<0)return PI_INVALID;
        if(rc){out->pending=1;break;}
    }
    out->crc=checksum(out);
    out->commit=COMMIT;
    return (int)(out->state.index-offset);
}
