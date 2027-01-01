/* PD99. Packed int16 windows, optional second opinion within a wake. */
#include <stdint.h>
#define API __declspec(dllexport)
#define CORE(N) \
static inline int pick##N(const int16_t *x,const float *w,float margin){ \
    float a[N],s[5]; \
    for(int j=0;j<N;j++)a[j]=w[22*N+j]; \
    for(int i=0;i<22;i++){float v=x[i]/4096.f; \
        for(int j=0;j<N;j++)a[j]+=v*w[i*N+j];} \
    for(int k=0;k<5;k++)s[k]=w[28*N+k]; \
    for(int j=0;j<N;j++){float v=a[j]>0?a[j]:0; \
        for(int k=0;k<5;k++)s[k]+=v*w[23*N+j*5+k];} \
    int b=0;float second=-1e30f; \
    for(int k=1;k<5;k++){if(s[k]>s[b]){second=s[b];b=k;}else if(s[k]>second)second=s[k];} \
    return s[b]<.4225f||s[b]-second<margin ? -1:b; \
}
CORE(12)
CORE(32)
static __attribute__((noinline)) int group(const int16_t *x,const float *w,const float *v,int mode,uint8_t *out,int n){
    int again=0;
    for(int i=0;i<n;i++,x+=22){
        int ans=-1;
        if(mode!=1&&mode!=2)ans=pick12(x,w,mode==0?.1f:(mode==3?.25f:.5f));
        if(ans<0 && mode!=0){
            again+=(mode>=3);
            ans=pick32(x,v,mode==1?0:.1f);
        }
        out[i]=(uint8_t)(ans<0?4:ans);
    }
    return again;
}
API int dispatch(const int16_t *x,const float *w,const float *v,int mode,uint8_t *out,const int32_t *sizes,int n){
    int again=0;
    for(int i=0;i<n;i++){
        again+=group(x,w,v,mode,out,sizes[i]);
        x+=22*sizes[i]; out+=sizes[i];
    }
    return again;
}
