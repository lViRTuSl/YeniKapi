#include "../../main/cpp/relay.c"
#include <stdio.h>
#include <assert.h>
static jint ia[2];
static jintArray NewIntArray(JNIEnv*e,jsize n){return (jintArray)ia;}
static void SetIntArrayRegion(JNIEnv*e,jintArray a,jsize s,jsize l,const jint*b){memcpy(ia,b,l*4);}
static void* GDBA(JNIEnv*e,jobject b){return b;}
static jlong GDBC(JNIEnv*e,jobject b){return 2048*REC_SIZE;}
typedef struct { int n; int *v; } FakeInts;
typedef struct { int n; const char **v; } FakeStrs;
static jint GetJavaVM(JNIEnv*e,JavaVM**vm){return -1;}
static jclass GetObjectClass(JNIEnv*e,jobject o){return NULL;}
static jobject NewGlobalRef(JNIEnv*e,jobject o){return o;}
static jmethodID GetStaticMethodID(JNIEnv*e,jclass c,const char*n,const char*s){return NULL;}
static void ExceptionClear(JNIEnv*e){}
static jsize GetArrayLength(JNIEnv*e,jarray a){return ((FakeInts*)a)->n;}
static void GetIntArrayRegion(JNIEnv*e,jintArray a,jsize s,jsize l,jint*b){memcpy(b,((FakeInts*)a)->v+s,l*4);}
static jint* GetIntArrayElements(JNIEnv*e,jintArray a,jboolean*c){return (jint*)((FakeInts*)a)->v;}
static void ReleaseIntArrayElements(JNIEnv*e,jintArray a,jint*p,jint m){}
static jobject GetObjectArrayElement(JNIEnv*e,jobjectArray a,jsize i){return (jobject)((FakeStrs*)a)->v[i];}
static const char* GetStringUTFChars(JNIEnv*e,jstring s,jboolean*c){return (const char*)s;}
static void ReleaseStringUTFChars(JNIEnv*e,jstring s,const char*c){}
static void DeleteLocalRef(JNIEnv*e,jobject o){}
static uint16_t csum(uint8_t*b,int n){uint32_t s=0;for(int i=0;i+1<n;i+=2)s+=(b[i]<<8)|b[i+1];while(s>>16)s=(s&0xffff)+(s>>16);return ~s;}
static int mk4(uint8_t*p,int proto,const char*src,const char*dst,int sp,int dp,const uint8_t*pay,int pl,int flags){
  memset(p,0,60); p[0]=0x45; int l4=20; int hl= proto==6?20:8; int tot=20+hl+pl; p[2]=tot>>8;p[3]=tot; p[8]=64;p[9]=proto;
  uint8_t s[4],d[4]; sscanf(src,"%hhu.%hhu.%hhu.%hhu",&s[0],&s[1],&s[2],&s[3]); sscanf(dst,"%hhu.%hhu.%hhu.%hhu",&d[0],&d[1],&d[2],&d[3]);
  memcpy(p+12,s,4);memcpy(p+16,d,4); p[l4]=sp>>8;p[l4+1]=sp;p[l4+2]=dp>>8;p[l4+3]=dp;
  if(proto==6){p[l4+12]=5<<4;p[l4+13]=flags;} else {p[l4+4]=(8+pl)>>8;p[l4+5]=8+pl;}
  memcpy(p+l4+hl,pay,pl); return tot;}
int main(){ setvbuf(stdout,0,_IONBF,0);
  struct JNINativeInterface_ fn={0}; fn.NewIntArray=NewIntArray; fn.SetIntArrayRegion=SetIntArrayRegion; fn.GetDirectBufferAddress=GDBA; fn.GetDirectBufferCapacity=GDBC;
  fn.GetJavaVM=GetJavaVM; fn.GetObjectClass=GetObjectClass; fn.NewGlobalRef=NewGlobalRef; fn.GetStaticMethodID=GetStaticMethodID; fn.ExceptionClear=ExceptionClear;
  fn.GetArrayLength=GetArrayLength; fn.GetIntArrayRegion=GetIntArrayRegion; fn.GetIntArrayElements=GetIntArrayElements; fn.ReleaseIntArrayElements=ReleaseIntArrayElements;
  fn.GetObjectArrayElement=GetObjectArrayElement; fn.GetStringUTFChars=GetStringUTFChars; fn.ReleaseStringUTFChars=ReleaseStringUTFChars; fn.DeleteLocalRef=DeleteLocalRef;
  const struct JNINativeInterface_*fp=&fn; JNIEnv*env=(JNIEnv*)&fp;
  int t[2]; socketpair(AF_UNIX,SOCK_DGRAM,0,t); /* t[0]=relay tun, t[1]=apps side */
jintArray r=Java_com_virtus_yenikapi_core_Relay_nativeStart(env,0,t[0],7);
  int hev=ia[0], side=ia[1]; assert(r);
  uint8_t p[4096], q[4096]; int n;
  /* 1) TLS ClientHello with SNI discord.com -> should reach hev, SNI recorded */
  uint8_t ch[200]={0x16,3,1,0,0,1,0,0,0,3,3}; int o=11+32; ch[o++]=0; ch[o++]=0;ch[o++]=2;ch[o++]=0x13;ch[o++]=1; ch[o++]=1;ch[o++]=0;
  const char*h="discord.com"; int hl=strlen(h); int el=4+5+hl; ch[o++]=0;ch[o++]=el; ch[o++]=0;ch[o++]=0;ch[o++]=0;ch[o++]=5+hl; ch[o++]=0;ch[o++]=3+hl;ch[o++]=0;ch[o++]=0;ch[o++]=hl; memcpy(ch+o,h,hl); o+=hl;
  n=mk4(p,6,"10.10.10.10","162.159.128.233",40000,443,ch,o,0x18); write(t[1],p,n);
  usleep(200000); fcntl(hev,F_SETFL,O_NONBLOCK); n=read(hev,q,sizeof q); printf("tls forwarded to hev: %d bytes (sent %d) %s\n",n, mk4(p,6,"10.10.10.10","162.159.128.233",40000,443,ch,o,0x18), n>0?"OK":"FAIL");
  /* 2) QUIC dropped */
  n=mk4(p,17,"10.10.10.10","142.250.1.1",50000,443,(uint8_t*)"quic",4,0); write(t[1],p,n);
  /* 3) DNS to 10.10.10.53 -> side tag 1 */
  n=mk4(p,17,"10.10.10.10","10.10.10.53",50001,53,(uint8_t*)"\x12\x34\1\0\0\1\0\0\0\0\0\0",12,0); write(t[1],p,n);
  usleep(100000);
  fcntl(hev,F_SETFL,O_NONBLOCK); int extra=read(hev,q,sizeof q); printf("quic dropped (hev got nothing more): %s\n", extra<0?"OK":"FAIL");
  n=read(side,q,sizeof q); printf("dns diverted to java: tag=%d len=%d %s\n",q[0],n,(q[0]==1&&n==1+20+8+12)?"OK":"FAIL");
  /* 4) reply from hev -> tun, counted rx */
  n=mk4(p,6,"162.159.128.233","10.10.10.10",443,40000,(uint8_t*)"hello",5,0x18); write(hev,p,n);
  /* 5) java injects packet -> tun */
  uint8_t inj[128]; int ni=mk4(inj,17,"10.10.10.53","10.10.10.10",53,50001,(uint8_t*)"ans",3,0); write(side,inj,ni);
  usleep(100000);
  int got=0; fcntl(t[1],F_SETFL,O_NONBLOCK); while(read(t[1],q,sizeof q)>0) got++;
  printf("packets delivered to apps: %d %s\n",got,got==2?"OK":"FAIL");
  /* 6) snapshot */
  static uint8_t snap[2048*REC_SIZE]; int c=Java_com_virtus_yenikapi_core_Relay_nativeSnapshot(env,0,(jobject)snap);
  uint64_t rx,tx; memcpy(&rx,snap+8,8);memcpy(&tx,snap+16,8); uint16_t rp; memcpy(&rp,snap+46,2);
  printf("snapshot count=%d host=%s rport=%u rx=%llu tx=%llu %s\n",c,snap+80,rp,(unsigned long long)rx,(unsigned long long)tx,(c==1&&!strcmp((char*)snap+80,"discord.com")&&rx>0&&tx>0)?"OK":"FAIL");
  /* 7) FIN closes, reported dead then removed */
  n=mk4(p,6,"10.10.10.10","162.159.128.233",40000,443,0,0,0x11); write(t[1],p,n); usleep(50000);
  c=Java_com_virtus_yenikapi_core_Relay_nativeSnapshot(env,0,(jobject)snap); int dead=snap[42];
  int c2=Java_com_virtus_yenikapi_core_Relay_nativeSnapshot(env,0,(jobject)snap);
  printf("fin: reported dead=%d then count=%d %s\n",dead,c2,(dead&&c2==0)?"OK":"FAIL");
  /* 8) flood 5000 flows -> no crash, bounded */
  for(int i=0;i<5000;i++){ char ip[32]; sprintf(ip,"1.2.%d.%d",i/250,i%250); n=mk4(p,17,"10.10.10.10",ip,10000+i%50000,8080,(uint8_t*)"x",1,0); write(t[1],p,n); if(i%200==0){usleep(2000); while(read(hev,q,sizeof q)>0);} }
  usleep(100000); while(read(hev,q,sizeof q)>0);
  c=Java_com_virtus_yenikapi_core_Relay_nativeSnapshot(env,0,(jobject)snap); printf("flood: table entries=%d (<=2048) %s\n",c,c<=2048&&c>0?"OK":"FAIL");
  /* 9) stop wakes java reader */
  Java_com_virtus_yenikapi_core_Relay_nativeStop(env,0);
  fcntl(side,F_SETFL,0); n=read(side,q,sizeof q); printf("stop -> java side read returns %d %s\n",n,n<=0?"OK":"FAIL");
  /* 10) guvenlik duvari: IP kurali -> SYN engellenir, uygulamaya gecerli RST doner; alan adi kurali -> SNI ile RST */
  { int t3[2]; socketpair(AF_UNIX,SOCK_DGRAM,0,t3); Java_com_virtus_yenikapi_core_Relay_nativeStart(env,0,t3[0],4|8);
    int hv=ia[0]; fcntl(hv,F_SETFL,O_NONBLOCK); fcntl(t3[1],F_SETFL,O_NONBLOCK);
    int u[2]={-1,-1}; const char* tg[2]={"9.9.9.9","discord.com"}; FakeInts fu={2,u}; FakeStrs fs={2,tg}; FakeInts fb={0,u};
    Java_com_virtus_yenikapi_core_Relay_nativeSetRules(env,0,(jintArray)&fb,(jintArray)&fu,(jobjectArray)&fs);
    n=mk4(p,6,"10.10.10.10","9.9.9.9",41000,443,0,0,0x02); /* SYN */ p[24]=0;p[25]=0;p[26]=0x10;p[27]=0; write(t3[1],p,n); usleep(80000);
    int tohev=read(hv,q,sizeof q); int r=read(t3[1],q,sizeof q);
    int rstok = r==40 && (q[33]&0x14)==0x14 && q[20]==443>>8 && q[21]==(443&255) && ((q[22]<<8)|q[23])==41000 && csum(q,20)==0
      && ((q[28]<<24)|(q[29]<<16)|(q[30]<<8)|q[31])==0x1001;
    uint32_t ps=6+20; for(int i=12;i<20;i+=2) ps+=(q[i]<<8)|q[i+1]; uint32_t sm=ps; for(int i=20;i<40;i+=2) sm+=(q[i]<<8)|q[i+1]; while(sm>>16) sm=(sm&0xffff)+(sm>>16);
    printf("fw ip: hev'e gitmedi=%s rst=%s tcpcsum=%s %s\n", tohev<0?"evet":"HAYIR", rstok?"evet":"HAYIR", sm==0xffff?"evet":"HAYIR", (tohev<0&&rstok&&sm==0xffff)?"OK":"FAIL");
    n=mk4(p,6,"10.10.10.10","162.159.128.233",41001,443,ch,o,0x18); write(t3[1],p,n); usleep(80000);
    tohev=read(hv,q,sizeof q); r=read(t3[1],q,sizeof q);
    printf("fw alan adi (SNI): %s\n", (tohev<0 && r==40 && (q[33]&0x04))?"OK":"FAIL");
    n=mk4(p,6,"10.10.10.10","1.1.1.1",41002,443,(uint8_t*)"x",1,0x18); write(t3[1],p,n); usleep(50000);
    printf("fw izinli trafik gecer: %s\n", read(hv,q,sizeof q)>0?"OK":"FAIL");
    c=Java_com_virtus_yenikapi_core_Relay_nativeSnapshot(env,0,(jobject)snap); int nb=0; for(int i=0;i<c;i++) nb+=snap[i*REC_SIZE+43];
    printf("fw snapshot engelli=%d %s\n", nb, nb==2?"OK":"FAIL");
    FakeInts f0={0,u}; Java_com_virtus_yenikapi_core_Relay_nativeSetRules(env,0,(jintArray)&f0,(jintArray)&f0,(jobjectArray)&fs);
    n=mk4(p,6,"10.10.10.10","9.9.9.9",41000,443,(uint8_t*)"y",1,0x18); write(t3[1],p,n); usleep(50000);
    printf("fw kural kaldirilinca akis acilir: %s\n", read(hv,q,sizeof q)>0?"OK":"FAIL");
    Java_com_virtus_yenikapi_core_Relay_nativeStop(env,0); }
  /* 10b) hiz testi duraklatmasi: TCP bekletilir, DNS gecer, kaldirilinca akar */
  { int t4[2]; socketpair(AF_UNIX,SOCK_DGRAM,0,t4); Java_com_virtus_yenikapi_core_Relay_nativeStart(env,0,t4[0],2);
    int hv=ia[0]; fcntl(hv,F_SETFL,O_NONBLOCK); fcntl(t4[1],F_SETFL,O_NONBLOCK);
    Java_com_virtus_yenikapi_core_Relay_nativeSetPaused(env,0,1);
    n=mk4(p,6,"10.10.10.10","1.1.1.1",42000,443,(uint8_t*)"x",1,0x18); write(t4[1],p,n); usleep(50000);
    int a1=read(hv,q,sizeof q);
    n=mk4(p,17,"10.10.10.10","8.8.8.8",42001,53,(uint8_t*)"\x12\x34\1\0\0\1\0\0\0\0\0\0",12,0); write(t4[1],p,n); usleep(50000);
    int a2=read(hv,q,sizeof q);
    n=mk4(p,6,"1.1.1.1","10.10.10.10",443,42000,(uint8_t*)"y",1,0x18); write(hv,p,n); usleep(50000);
    int a3=read(t4[1],q,sizeof q);
    Java_com_virtus_yenikapi_core_Relay_nativeSetPaused(env,0,0);
    n=mk4(p,6,"10.10.10.10","1.1.1.1",42000,443,(uint8_t*)"x",1,0x18); write(t4[1],p,n); usleep(50000);
    int a4=read(hv,q,sizeof q);
    printf("pause: tcp bekledi=%s dns gecti=%s indirme bekledi=%s sonra akti=%s %s\n", a1<0?"evet":"HAYIR", a2>0?"evet":"HAYIR", a3<0?"evet":"HAYIR", a4>0?"evet":"HAYIR", (a1<0&&a2>0&&a3<0&&a4>0)?"OK":"FAIL");
    Java_com_virtus_yenikapi_core_Relay_nativeStop(env,0); }
  /* 11) restart works */
  int t2[2]; socketpair(AF_UNIX,SOCK_DGRAM,0,t2); r=Java_com_virtus_yenikapi_core_Relay_nativeStart(env,0,t2[0],2); printf("restart (no track) %s\n", r?"OK":"FAIL");
  Java_com_virtus_yenikapi_core_Relay_nativeStop(env,0);
  return 0;}
