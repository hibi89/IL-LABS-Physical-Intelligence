#include "compact.h"
#define BANK_DONE 0x41584938u
#define SNAP_DONE 0x5ac33ca5u
_Static_assert(PI_BYTES==628,"journal ABI");
_Static_assert(__builtin_offsetof(PIRecord,config.model)==24,"model offset");
_Static_assert(sizeof(PIBank)==416,"bank ABI");

static void bytes(void *out,const void *in,unsigned n) {
    unsigned char *d=out;
    const unsigned char *s=in;
    for(unsigned i=0;i<n;++i)d[i]=s[i];
}
static uint32_t checksum(const PIBank *bank) {
    const unsigned char *d=(const unsigned char*)bank;
    uint32_t v=0xffffffffu;
    for(unsigned i=0;i<408;++i) {
        v^=d[i];
        for(unsigned b=0;b<8;++b)v=(v>>1)^((0u-(v&1u))&0xedb88320u);
    }
    return ~v;
}
static int matches(const PIBank *bank,const PIConfig *c) {
    return bank && bank->commit==BANK_DONE && bank->training==c->training &&
        bank->calibration==c->calibration && bank->crc==checksum(bank);
}
int pi_make_bank(PIBank *out,const PIConfig *cfg) {
    if(!out||!cfg||!cfg->training||!cfg->calibration)return PI_INVALID;
    out->training=cfg->training;
    out->calibration=cfg->calibration;
    bytes(&out->model,&cfg->model,sizeof(PIModel));
    out->crc=checksum(out);
    out->commit=BANK_DONE;
    return 0;
}
int pi_shorten(PIShort *out,const PIRecord *r,const PIBank *bank) {
    if(!out||!r||!matches(bank,&r->config))return PI_CONFIG;
    const unsigned char *src=(const unsigned char*)r;
    const unsigned char *model=(const unsigned char*)&bank->model;
    for(unsigned i=0;i<400;++i) if(src[24+i]!=model[i])return PI_CONFIG;
    bytes(out->data,src,24);
    bytes(out->data+24,src+424,204);
    return 0;
}
int pi_expand(PIRecord *r,const PIShort *s,const PIBank *a,const PIBank *b) {
    if(!r||!s)return PI_INVALID;
    unsigned char *dst=(unsigned char*)r;
    bytes(dst,s->data,24);
    bytes(dst+424,s->data+24,204);
    if(r->commit!=SNAP_DONE)return PI_EMPTY;
    int ma=matches(a,&r->config),mb=matches(b,&r->config);
    if(ma&&mb)return PI_CONFLICT;
    if(!ma&&!mb)return PI_CONFIG;
    bytes(&r->config.model,ma?&a->model:&b->model,400);
    r->tail=0;
    return pi_boot(r,0,&r->config)==0?0:PI_INVALID;
}
int pi_reclaimable(const PIBank *bank,const PIShort *a,const PIShort *b) {
    if(!bank||!a||!b)return PI_INVALID;
    /* Require caller to validate both committed snapshots first. */
    for(int i=0;i<2;++i){
        const unsigned char *p=(i?b:a)->data;
        uint32_t done,t,c;
        bytes(&done,p+224,4);
        bytes(&t,p+12,4);
        bytes(&c,p+16,4);
        if(done==SNAP_DONE&&bank->training==t&&bank->calibration==c)return PI_BUSY;
    }
    return 0;
}
