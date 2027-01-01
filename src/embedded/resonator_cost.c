/* PD90. Host benchmark, same direct firmware on every path. */
#include "station.h"
#include <math.h>
#include <string.h>
#define API __declspec(dllexport)

static int16_t adc(double v) {
    return (int16_t)nearbyint(fmax(-8192.,fmin(8192.,v)));
}

static void template(double *wave, const int16_t *x, int p, const double *basis, int mode) {
    double dc=0, c[6]={0};
    for(int j=0;j<p;j++) {
        if(mode==3) {
            int a[8];
            for(int k=0;k<8;k++) {
                int v=x[j+k*p], i=k;
                while(i && a[i-1]>v) { a[i]=a[i-1]; i--; }
                a[i]=v;
            }
            wave[j]=.5*(a[3]+a[4]);
        } else {
            wave[j]=.25*(x[j]+x[j+p]+x[j+2*p]+x[j+3*p]);
        }
        dc+=wave[j];
        if(mode!=1) for(int k=0;k<6;k++) c[k]+=wave[j]*basis[j*6+k];
    }
    for(int j=0;j<p;j++) {
        double v=0;
        if(mode==1) v=wave[j]-dc/p;
        else for(int k=0;k<6;k++) v+=c[k]*(2./p)*basis[j*6+k];
        wave[j]=nearbyint(v);
    }
}

API int filter_stream(int mode,int n,int p,const int16_t *input,const double *coef,int16_t *out) {
    if(n<=0 || n>24576 || (p!=37 && p!=48) || mode<0 || mode>5) return -1;
    const int16_t *x=input+8*p;
    if(mode==0) { memcpy(out,x,n*2); return 0; }
    if(mode>=4) {
        double z[3][2]={{0}};
        for(int i=-8*p;i<n;i++) {
            double v=x[i];
            for(int k=0;k<3;k++) {
                const double *b=coef+5*k;
                double y=v*b[0]+z[k][0];
                z[k][0]=v*b[1]-y*b[3]+z[k][1];
                z[k][1]=v*b[2]-y*b[4];
                v=y;
            }
            if(i>=0) out[i]=adc(mode==5 ? x[n+i]-(x[i]-v) : v);
        }
        return 0;
    }
    double wave[48];
    if(mode!=3) template(wave,x-4*p,p,coef,mode);
    for(int i=0;i<n;i+=p) {
        if(mode==3) template(wave,x+i-8*p,p,coef,mode);
        for(int j=0;j<p && i+j<n;j++) out[i+j]=adc(x[i+j]-wave[j]);
    }
    return 0;
}

API int bench(int mode,int n,int p,const int16_t *input,const double *coef,
              int16_t *out,const int16_t *probes,int32_t *rows,int *count) {
    if(filter_stream(mode,n,p,input,coef,out) || n%64) return -1;
    Station s={0};
    Port port={0};
    unsigned total=0;
    *count=0;
    while(!s.input.ended) {
        unsigned pos=s.input.offset;
        port.offset=pos;
        if(!s.input.echo.ready || s.input.request) {
            port.op=2;
            port.n=128;
            memcpy(port.data,probes+(pos/64)*128,256);
            ++*count;
        } else if(pos<(unsigned)n) {
            port.op=1;
            port.n=64;
            memcpy(port.data,out+pos,128);
        } else port.op=3;
        int rc=process(&s,&port);
        if(rc==1 && port.op==1) continue;
        if(rc || port.ready>4 || total+port.ready>2048) return -2;
        for(unsigned i=0;i<port.ready;i++) {
            memcpy(rows+12*total,&port.out[i],48);
            total++;
        }
    }
    return (int)total;
}
API int state_size(void) {return sizeof(Station)+sizeof(Port);}
