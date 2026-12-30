// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
#include <stdio.h>
#include <time.h>
#include <stdint.h>
#include <stdlib.h>
#include <dlfcn.h>
#include <openssl/evp.h>
typedef _Bool (*Fn)(unsigned char*,uint64_t,unsigned char*,uint64_t,unsigned char*,uint64_t);
extern _Bool zebra(unsigned char*,uint64_t,unsigned char*,uint64_t,unsigned char*,uint64_t);
extern int openssl_verify(const unsigned char*,const unsigned char*,const unsigned char*,size_t);
// Include raw key parsing in each OpenSSL operation.
static _Bool ossl(unsigned char *k,uint64_t kl,unsigned char *s,uint64_t sl,unsigned char *m,uint64_t ml){
 return kl==32 && sl==64 && openssl_verify(k,s,m,ml)==1;
}
// Generate deterministic valid test data outside measurements. Vary order each round.
int main(int argc,char **argv){
 Fn f[32]={ossl,zebra};
 const char *names[32]={"openssl","zebra"};
 unsigned char pk[64][32],sig[64][64],msg[64][1025]={0};
 for(int i=1;i<argc;i++){
  void *lib=dlopen(argv[i],RTLD_NOW|RTLD_LOCAL);
  if(!lib){puts(dlerror());return 2;}
  names[i+1]=argv[i];f[i+1]=dlsym(lib,"rx_ed25519");if(!f[i+1])return 2;
 }
 int lengths[]={0,32,128,1024};
 for(int z=0;z<4;z++){
 int len=lengths[z];
 for(int i=0;i<64;i++){
 unsigned char seed[32]={0};seed[0]=i;msg[i][0]=i;
 EVP_PKEY*k=EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519,0,seed,32);size_t l=32;
 if(!k|| EVP_PKEY_get_raw_public_key(k,pk[i],&l)!=1) return 3;
 EVP_MD_CTX *ctx=EVP_MD_CTX_new();l=64;
 if(EVP_DigestSignInit(ctx,0,0,0,k)!=1||EVP_DigestSign(ctx,sig[i],&l,msg[i],len)!=1)return 4;
 EVP_MD_CTX_free(ctx);EVP_PKEY_free(k);
 // All paths must accept the signed message and reject a different one.
 for(int j=0;j<=argc;j++) if(!f[j](pk[i],32,sig[i],64,msg[i],len)||f[j](pk[i],32,sig[i],64,msg[i],len+1))return 5;
 }
 for(int r=0;r<=12;r++)for(int a=0;a<=argc;a++){
 int j=(a+r)%(argc+1);struct timespec t,u;
 clock_gettime(CLOCK_MONOTONIC,&t);
 for(int k=0;k<384;k++){int i=k%64;if(!f[j](pk[i],32,sig[i],64,msg[i],len))return 6;}
 clock_gettime(CLOCK_MONOTONIC,&u);
 if(r)printf("%d %d %s %.4f\n",len,r,names[j],((u.tv_sec-t.tv_sec)*1e9+u.tv_nsec-t.tv_nsec)/384000.);
 }
 }
}
