#include <stdint.h>
#include <string.h>
#define API __declspec(dllexport)
API int weight_count(void){
#ifdef HIDDEN
    return 901;
#else
    return 225;
#endif
}
API void receive(const uint8_t *src,uint8_t *out,int n){ memcpy(out,src,n); }
API int classify(const int16_t *x,int n,const double *w,int *at,uint8_t *out){
    int count=0;
    for(int i=2;i+19<n;i++){
        if(x[i]<1229 || x[i]<=x[i-1] || x[i]<x[i+1]) continue;
        double s[5];
#ifdef HIDDEN
        double h[32];
        for(int k=0;k<32;k++) h[k]=w[22*32+k];
        for(int j=0;j<22;j++){
            double a=x[i+j-2]/4096.;
            for(int k=0;k<32;k++) h[k]+=a*w[j*32+k];
        }
        for(int k=0;k<5;k++) s[k]=w[896+k];
        for(int j=0;j<32;j++){
            double a=h[j]>0?h[j]:0;
            for(int k=0;k<5;k++) s[k]+=a*w[736+j*5+k];
        }
#else
        for(int k=0;k<5;k++) s[k]=w[44*5+k];
        for(int j=0;j<22;j++){
            double a=x[i+j-2]/4096.;
            for(int k=0;k<5;k++) s[k]+=a*w[j*5+k]+a*a*w[(j+22)*5+k];
        }
#endif
        int b=0;
        for(int k=1;k<5;k++) if(s[k]>s[b]) b=k;
        at[count]=i;
        out[count++]=s[b]<.4225 ? 4 : b;
        i+=29;
    }
    return count;
}
