/* PD98. int16 windows, double resident coefficients. */
#include <stdint.h>
#define API __declspec(dllexport)
#define DEFINE(W) \
API void read##W(const int16_t *x,const double *w,int n,double margin,uint8_t *out){ \
 for(int i=0;i<n;i++){ \
    double h[W],s[5]; \
    for(int j=0;j<W;j++) h[j]=w[22*W+j]; \
    for(int k=0;k<22;k++){double a=x[22*i+k]/4096.; \
        for(int j=0;j<W;j++) h[j]+=a*w[k*W+j];} \
    for(int k=0;k<5;k++)s[k]=w[28*W+k]; \
    for(int j=0;j<W;j++){double a=h[j]>0?h[j]:0; \
        for(int k=0;k<5;k++)s[k]+=a*w[23*W+j*5+k];} \
    int b=0;double second=-1e30; \
    for(int k=1;k<5;k++){if(s[k]>s[b]){second=s[b];b=k;}else if(s[k]>second)second=s[k];} \
    out[i]=s[b]<.4225||s[b]-second<margin?4:b; \
 }}
DEFINE(12)
DEFINE(32)
API uint32_t repeat_read(const int16_t *x,const double *w,int width,int n,int runs){
    uint8_t out[26];uint32_t sum=0;
    if(n<1||n>26) return 0;
    void (*volatile call)(const int16_t*,const double*,int,double,uint8_t*)=width==12?read12:read32;
    for(int i=0;i<runs;i++){
        call(x+22*((i*13)%450),w,n,.2,out);
        sum+=out[i%n];
    }
    return sum;
}
