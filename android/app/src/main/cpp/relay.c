/*
 * YeniKapi paket aktarim katmani (TUN <-> hev-socks5-tunnel).
 * Tek thread, poll tabanli, olay gelmedikce uyanmaz (pil dostu).
 *  - QUIC (UDP 443) engelleme
 *  - DNS sorgularini Java'daki DoH istemcisine yonlendirme
 *  - Istege bagli akis takibi: uc nokta, bayt, SNI/HTTP Host
 */
#include <errno.h>
#include <fcntl.h>
#include <jni.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <strings.h>
#include <android/log.h>

#define TAG "YeniKapiRelay"
#define F_DOH   1
#define F_QUIC  2
#define F_TRACK 4
#define F_FW    8
#define MAX_RULES 512
#define MAX_BLOCK 1024

#define FT_SIZE 2048
#define FT_MASK (FT_SIZE - 1)
#define PROBE   48
#define K_EMPTY 0ULL
#define K_TOMB  1ULL
#define HOST_LEN 96
#define REC_SIZE 184
#define BUF_SIZE 65536

typedef struct {
    uint64_t key, rx, tx;
    int64_t first, last;
    uint8_t proto, v6, closed, tries, blocked, checked;
    uint16_t lport, rport;
    int32_t uid;
    uint8_t lip[16], rip[16];
    char host[HOST_LEN];
} flow_t;

/* Güvenlik duvarı kuralları: uid -1 = tüm uygulamalar; IP ya da alan adı (alt alan adları dahil) */
typedef struct { int32_t uid; uint8_t is_ip, v6; uint8_t ip[16]; char dom[HOST_LEN]; } rule_t;
static rule_t rules[MAX_RULES];
static int n_rules;
static int32_t blocked_uids[MAX_BLOCK];
static int n_blocked;
/* Hız testi: geçici olarak tüm uygulamaların trafiği bekletilir (DNS hariç) */
static volatile int paused;
static JavaVM *jvm;
static jclass relay_cls;
static jmethodID uid_mid;
static JNIEnv *loop_env;

static struct {
    int tun, pair_c, pair_h, side_c, side_j, ctl[2];
    int flags;
    volatile int running;
    pthread_t th;
    pthread_mutex_t lock;
    flow_t *ft;
} R = { .lock = PTHREAD_MUTEX_INITIALIZER, .tun = -1, .pair_c = -1, .pair_h = -1, .side_c = -1, .side_j = -1, .ctl = {-1, -1} };

static int64_t now_ms(void) {
    struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
static inline unsigned u16(const uint8_t *b) { return ((unsigned)b[0] << 8) | b[1]; }
static void nonblock(int fd) { fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK); }

static void wr(int fd, const uint8_t *b, int n) {
    if (write(fd, b, n) >= 0 || errno != EAGAIN) return;
    struct pollfd p = { fd, POLLOUT, 0 };
    if (poll(&p, 1, 20) > 0) (void)write(fd, b, n); /* tekrar denenir, olmazsa dusurulur */
}

/* ---- SNI / Host ---- */
static int parse_sni(const uint8_t *b, int n, char *out) {
    if (n < 48 || b[0] != 0x16 || b[5] != 0x01) return 0;
    int p = 5 + 4 + 2 + 32;
    if (p >= n) return 0;
    p += 1 + b[p];                 /* session id */
    if (p + 2 > n) return 0;
    p += 2 + u16(b + p);           /* cipher suites */
    if (p >= n) return 0;
    p += 1 + b[p];                 /* compression */
    if (p + 2 > n) return 0;
    int end = p + 2 + u16(b + p); if (end > n) end = n; p += 2;
    while (p + 4 <= end) {
        unsigned type = u16(b + p), len = u16(b + p + 2); p += 4;
        if (type == 0 && p + 5 <= end) {
            unsigned nl = u16(b + p + 3);
            if (nl > 0 && nl < HOST_LEN && p + 5 + (int)nl <= n) { memcpy(out, b + p + 5, nl); out[nl] = 0; return 1; }
            return 0;
        }
        p += len;
    }
    return 0;
}

static int parse_host(const uint8_t *b, int n, char *out) {
    static const char *m[] = { "GET ", "POST ", "HEAD ", "PUT ", "OPTIONS ", "DELETE ", "PATCH " };
    int ok = 0;
    for (unsigned i = 0; i < sizeof(m) / sizeof(*m); i++) if (n > 8 && !strncmp((const char *)b, m[i], strlen(m[i]))) { ok = 1; break; }
    if (!ok) return 0;
    int lim = n < 2048 ? n : 2048;
    for (int i = 0; i + 7 < lim; i++) {
        if (b[i] == '\n' && (b[i+1] | 32) == 'h' && (b[i+2] | 32) == 'o' && (b[i+3] | 32) == 's' && (b[i+4] | 32) == 't' && b[i+5] == ':') {
            int s = i + 6; while (s < lim && b[s] == ' ') s++;
            int e = s; while (e < lim && b[e] != '\r' && b[e] != '\n' && b[e] != ':') e++;
            int l = e - s; if (l <= 0 || l >= HOST_LEN) return 0;
            memcpy(out, b + s, l); out[l] = 0; return 1;
        }
    }
    return 0;
}

/* ---- Guvenlik duvari ---- */
static int uid_blocked(int32_t uid) {
    for (int i = 0; i < n_blocked; i++) if (blocked_uids[i] == uid) return 1;
    return 0;
}

static int dom_match(const char *host, const char *dom) {
    size_t hl = strlen(host), dl = strlen(dom);
    if (!dl || hl < dl) return 0;
    if (strcasecmp(host + hl - dl, dom)) return 0;
    return hl == dl || host[hl - dl - 1] == '.';
}

static int rule_hit(int32_t uid, int v6, const uint8_t *rip, const char *host) {
    for (int i = 0; i < n_rules; i++) {
        rule_t *r = &rules[i];
        if (r->uid != -1 && r->uid != uid) continue;
        if (r->is_ip) { if (r->v6 == v6 && !memcmp(r->ip, rip, v6 ? 16 : 4)) return 1; }
        else if (host && host[0] && dom_match(host, r->dom)) return 1;
    }
    return 0;
}

static int32_t resolve_uid(int proto, int v6, const uint8_t *lip, unsigned lport, const uint8_t *rip, unsigned rport) {
    if (!loop_env || !uid_mid) return -2;
    JNIEnv *e = loop_env;
    int alen = v6 ? 16 : 4;
    jbyteArray a = (*e)->NewByteArray(e, alen), b = (*e)->NewByteArray(e, alen);
    if (!a || !b) { (*e)->ExceptionClear(e); return -2; }
    (*e)->SetByteArrayRegion(e, a, 0, alen, (const jbyte *)lip);
    (*e)->SetByteArrayRegion(e, b, 0, alen, (const jbyte *)rip);
    jint u = (*e)->CallStaticIntMethod(e, relay_cls, uid_mid, proto, a, (jint)lport, b, (jint)rport);
    if ((*e)->ExceptionCheck(e)) { (*e)->ExceptionClear(e); u = -2; }
    (*e)->DeleteLocalRef(e, a); (*e)->DeleteLocalRef(e, b);
    return u;
}

static uint16_t csum16(const uint8_t *b, int n, uint32_t sum) {
    for (int i = 0; i + 1 < n; i += 2) sum += (b[i] << 8) | b[i + 1];
    if (n & 1) sum += b[n - 1] << 8;
    while (sum >> 16) sum = (sum & 0xFFFF) + (sum >> 16);
    return (uint16_t)~sum;
}

/* Uygulamaya TCP RST gonderir: baglanti beklemeden hemen kapanir. */
static void send_rst(const uint8_t *b, int n, int l4, int v6) {
    uint8_t p[60]; int hl = v6 ? 40 : 20; int tot = hl + 20;
    if (n < l4 + 20 || (b[l4 + 13] & 0x04)) return; /* RST'ye RST yok */
    memset(p, 0, sizeof(p));
    if (v6) { p[0] = 0x60; p[4] = 0; p[5] = 20; p[6] = 6; p[7] = 64; memcpy(p + 8, b + 24, 16); memcpy(p + 24, b + 8, 16); }
    else { p[0] = 0x45; p[2] = 0; p[3] = tot; p[8] = 64; p[9] = 6; memcpy(p + 12, b + 16, 4); memcpy(p + 16, b + 12, 4); }
    uint8_t *t = p + hl; const uint8_t *q = b + l4;
    memcpy(t, q + 2, 2); memcpy(t + 2, q, 2);
    uint32_t seq = ((uint32_t)q[4] << 24) | (q[5] << 16) | (q[6] << 8) | q[7];
    uint32_t ack = ((uint32_t)q[8] << 24) | (q[9] << 16) | (q[10] << 8) | q[11];
    int pay = n - (l4 + ((q[12] >> 4) & 0xF) * 4); if (pay < 0) pay = 0;
    uint32_t rack = seq + pay + ((q[13] & 0x02) ? 1 : 0) + ((q[13] & 0x01) ? 1 : 0);
    uint32_t rseq = (q[13] & 0x10) ? ack : 0;
    t[4] = rseq >> 24; t[5] = rseq >> 16; t[6] = rseq >> 8; t[7] = rseq;
    t[8] = rack >> 24; t[9] = rack >> 16; t[10] = rack >> 8; t[11] = rack;
    t[12] = 5 << 4; t[13] = 0x14; /* RST|ACK */
    uint32_t ps = 6 + 20; int ao = v6 ? 8 : 12, al = v6 ? 32 : 8;
    for (int i = ao; i < ao + al; i += 2) ps += (p[i] << 8) | p[i + 1];
    uint16_t c = csum16(t, 20, ps); t[16] = c >> 8; t[17] = c;
    if (!v6) { c = csum16(p, 20, 0); p[10] = c >> 8; p[11] = c; }
    wr(R.tun, p, tot);
}

/* ---- Akis tablosu ---- */
static uint64_t mkkey(int proto, unsigned lport, const uint8_t *ip, int alen) {
    uint64_t h = 1469598103934665603ULL;
    for (int i = 0; i < alen; i++) { h ^= ip[i]; h *= 1099511628211ULL; }
    return (1ULL << 63) | ((uint64_t)proto << 56) | ((uint64_t)lport << 40) | (h & 0xFFFFFFFFFFULL);
}

static flow_t *lookup(uint64_t key, int create) {
    unsigned i = (unsigned)(key ^ (key >> 29)) & FT_MASK;
    flow_t *free_slot = NULL, *oldest = NULL;
    for (int k = 0; k < PROBE; k++, i = (i + 1) & FT_MASK) {
        flow_t *f = &R.ft[i];
        if (f->key == key) return f;
        if (f->key == K_EMPTY) { if (!free_slot) free_slot = f; break; }
        if (f->key == K_TOMB) { if (!free_slot) free_slot = f; continue; }
        if (!oldest || f->last < oldest->last) oldest = f;
    }
    if (!create) return NULL;
    flow_t *f = free_slot ? free_slot : oldest; /* tablo doluysa en eski akis yerine yazilir */
    if (!f) return NULL;
    memset(f, 0, sizeof(*f));
    f->key = key;
    return f;
}

/* Doner: 1 = paket engellenmeli */
static int track(const uint8_t *b, int n, int out, int proto, int l4, int v6) {
    int alen = v6 ? 16 : 4, so = v6 ? 8 : 12, dO = v6 ? 24 : 16;
    unsigned sport = u16(b + l4), dport = u16(b + l4 + 2);
    const uint8_t *lip = b + (out ? so : dO), *rip = b + (out ? dO : so);
    unsigned lport = out ? sport : dport, rport = out ? dport : sport;
    uint64_t key = mkkey(proto, lport, rip, alen);
    int64_t t = now_ms();
    int drop = 0;
    pthread_mutex_lock(&R.lock);
    flow_t *f = lookup(key, out);
    if (f) {
        if (!f->first) {
            f->first = t; f->proto = proto; f->v6 = v6; f->lport = lport; f->rport = rport;
            memcpy(f->lip, lip, alen); memcpy(f->rip, rip, alen);
            f->uid = resolve_uid(proto, v6, lip, lport, rip, rport);
        }
        if (!f->checked && (R.flags & F_FW)) {
            f->checked = 1;
            f->blocked = uid_blocked(f->uid) || rule_hit(f->uid, v6, f->rip, f->host);
        }
        if (out) f->tx += n; else f->rx += n;
        f->last = t;
        int pay = l4 + 8;
        if (proto == 6) {
            if (b[l4 + 13] & 0x05) f->closed = 1; /* FIN/RST */
            pay = l4 + ((b[l4 + 12] >> 4) & 0xF) * 4;
        }
        if (out && proto == 6 && pay < n && !f->host[0] && f->tries < 3) {
            f->tries++;
            if (!parse_sni(b + pay, n - pay, f->host)) parse_host(b + pay, n - pay, f->host);
            if (f->host[0] && (R.flags & F_FW) && !f->blocked && rule_hit(f->uid, v6, f->rip, f->host)) f->blocked = 1;
        }
        drop = f->blocked;
    }
    pthread_mutex_unlock(&R.lock);
    return drop;
}

/* Paket ozeti: 0 = gecersiz, aksi halde l4 ofseti */
static int parse(const uint8_t *b, int n, int *proto, int *v6) {
    if (n < 20) return 0;
    int ver = b[0] >> 4;
    if (ver == 4) { int l4 = (b[0] & 0xF) * 4; *proto = b[9]; *v6 = 0; return (n >= l4 + 8) ? l4 : 0; }
    if (ver == 6 && n >= 48) { *proto = b[6]; *v6 = 1; return 40; }
    return 0;
}

/* buf[0] etiket icin ayrilir; paket buf+1'dedir */
static void handle_up(uint8_t *buf, int n) {
    uint8_t *b = buf + 1; int proto = 0, v6 = 0;
    int l4 = parse(b, n, &proto, &v6);
    if (l4 && proto == 17) {
        unsigned dport = u16(b + l4 + 2);
        if ((R.flags & F_QUIC) && dport == 443) return;
        if ((R.flags & F_DOH) && dport == 53) { buf[0] = 1; (void)send(R.side_c, buf, n + 1, MSG_DONTWAIT); return; }
        if (paused && dport == 53) { wr(R.pair_c, b, n); return; }
    }
    if (paused) return;
    if (l4 && (R.flags & (F_TRACK | F_FW)) && (proto == 6 || proto == 17) && track(b, n, 1, proto, l4, v6)) {
        if (proto == 6) send_rst(b, n, l4, v6);
        return; /* guvenlik duvari: engellendi */
    }
    wr(R.pair_c, b, n);
}

static void handle_down(uint8_t *buf, int n) {
    uint8_t *b = buf + 1; int proto = 0, v6 = 0;
    if (paused) {
        int l4 = parse(b, n, &proto, &v6);
        if (!(l4 && proto == 17 && u16(b + l4) == 53)) return;
    }
    if (R.flags & (F_TRACK | F_FW)) {
        int l4 = parse(b, n, &proto, &v6);
        if (l4 && (proto == 6 || proto == 17)) {
            if (track(b, n, 0, proto, l4, v6)) return;
            if (proto == 17 && u16(b + l4) == 53) { buf[0] = 2; (void)send(R.side_c, buf, n + 1, MSG_DONTWAIT); }
        }
    }
    wr(R.tun, b, n);
}

static void *loop(void *arg) {
    loop_env = NULL;
#ifdef __ANDROID__
    if (jvm) (*jvm)->AttachCurrentThread(jvm, &loop_env, NULL);
#else
    if (jvm) (*jvm)->AttachCurrentThread(jvm, (void **)&loop_env, NULL);  /* masaüstü JDK imzası */
#endif
    uint8_t *buf = malloc(BUF_SIZE + 1);
    struct pollfd p[4] = { { R.tun, POLLIN, 0 }, { R.pair_c, POLLIN, 0 }, { R.side_c, POLLIN, 0 }, { R.ctl[0], POLLIN, 0 } };
    while (R.running) {
        int r = poll(p, 4, -1);
        if (r < 0) { if (errno == EINTR) continue; break; }
        if (p[3].revents) break;
        if ((p[0].revents | p[1].revents) & (POLLERR | POLLNVAL)) { __android_log_print(ANDROID_LOG_WARN, TAG, "fd hatasi"); break; }
        if (p[0].revents & POLLIN)
            for (int i = 0; i < 64; i++) { int n = read(R.tun, buf + 1, BUF_SIZE); if (n <= 0) break; handle_up(buf, n); }
        if (p[1].revents & POLLIN)
            for (int i = 0; i < 64; i++) { int n = read(R.pair_c, buf + 1, BUF_SIZE); if (n <= 0) break; handle_down(buf, n); }
        if (p[2].revents & POLLIN)
            for (int i = 0; i < 16; i++) { int n = read(R.side_c, buf, BUF_SIZE); if (n <= 0) break; wr(R.tun, buf, n); }
    }
    free(buf);
    if (jvm && loop_env) (*jvm)->DetachCurrentThread(jvm);
    loop_env = NULL;
    return NULL;
}

static void closefd(int *fd) { if (*fd >= 0) { close(*fd); *fd = -1; } }

/* Doner: [hevFd, javaSideFd] veya null */
JNIEXPORT jintArray JNICALL
Java_com_virtus_yenikapi_core_Relay_nativeStart(JNIEnv *env, jobject thiz, jint tun, jint flags) {
    paused = 0;
    if (R.running) return NULL;
    if (!jvm) {
        (*env)->GetJavaVM(env, &jvm);
        jclass c = (*env)->GetObjectClass(env, thiz);
        relay_cls = (*env)->NewGlobalRef(env, c);
        uid_mid = (*env)->GetStaticMethodID(env, relay_cls, "uidOf", "(I[BI[BI)I");
        if (!uid_mid) (*env)->ExceptionClear(env);
    }
    int pair[2], side[2];
    if (socketpair(AF_UNIX, SOCK_DGRAM, 0, pair) < 0) return NULL;
    if (socketpair(AF_UNIX, SOCK_SEQPACKET, 0, side) < 0) { close(pair[0]); close(pair[1]); return NULL; }
    if (pipe(R.ctl) < 0) { close(pair[0]); close(pair[1]); close(side[0]); close(side[1]); return NULL; }
    int sz = 1 << 20;
    for (int i = 0; i < 2; i++) {
        setsockopt(pair[i], SOL_SOCKET, SO_SNDBUF, &sz, sizeof(sz));
        setsockopt(pair[i], SOL_SOCKET, SO_RCVBUF, &sz, sizeof(sz));
    }
    R.tun = tun; R.pair_c = pair[0]; R.pair_h = pair[1]; R.side_c = side[0]; R.side_j = side[1];
    R.flags = flags;
    nonblock(R.tun); nonblock(R.pair_c); nonblock(R.side_c);
    pthread_mutex_lock(&R.lock);
    if (flags & (F_TRACK | F_FW)) { if (!R.ft) R.ft = calloc(FT_SIZE, sizeof(flow_t)); else memset(R.ft, 0, FT_SIZE * sizeof(flow_t)); }
    else { free(R.ft); R.ft = NULL; } /* izleme kapaliyken tablo icin bellek ayrilmaz */
    pthread_mutex_unlock(&R.lock);
    R.running = 1;
    if (pthread_create(&R.th, NULL, loop, NULL)) {
        R.running = 0;
        closefd(&R.pair_c); closefd(&R.pair_h); closefd(&R.side_c); closefd(&R.side_j); closefd(&R.ctl[0]); closefd(&R.ctl[1]);
        return NULL;
    }
    jintArray a = (*env)->NewIntArray(env, 2);
    jint v[2] = { R.pair_h, R.side_j };
    (*env)->SetIntArrayRegion(env, a, 0, 2, v);
    return a;
}

JNIEXPORT void JNICALL
Java_com_virtus_yenikapi_core_Relay_nativeStop(JNIEnv *env, jobject thiz) {
    if (!R.running) return;
    R.running = 0;
    char c = 1; (void)write(R.ctl[1], &c, 1);
    pthread_join(R.th, NULL);
    shutdown(R.side_c, SHUT_RDWR); /* Java okuyucusunu uyandirir */
    closefd(&R.pair_c); closefd(&R.pair_h); closefd(&R.side_c); closefd(&R.ctl[0]); closefd(&R.ctl[1]);
    R.side_j = -1; /* Java kapatir */
    R.tun = -1;    /* Java kapatir */
}

/* Akis ozetini ByteBuffer'a yazar; kapanan/120 sn bosta kalanlar bildirildikten sonra silinir. */
JNIEXPORT jint JNICALL
Java_com_virtus_yenikapi_core_Relay_nativeSnapshot(JNIEnv *env, jobject thiz, jobject bb) {
    uint8_t *out = (*env)->GetDirectBufferAddress(env, bb);
    jlong cap = (*env)->GetDirectBufferCapacity(env, bb);
    if (!out) return 0;
    int max = (int)(cap / REC_SIZE), cnt = 0;
    int64_t t = now_ms();
    pthread_mutex_lock(&R.lock);
    for (int i = 0; R.ft && i < FT_SIZE && cnt < max; i++) {
        flow_t *f = &R.ft[i];
        if (f->key <= K_TOMB || !f->first) continue;
        uint8_t *r = out + cnt * REC_SIZE;
        memcpy(r, &f->key, 8); memcpy(r + 8, &f->rx, 8); memcpy(r + 16, &f->tx, 8);
        memcpy(r + 24, &f->first, 8); memcpy(r + 32, &f->last, 8);
        int dead = f->closed || (t - f->last > 120000);
        r[40] = f->proto; r[41] = f->v6; r[42] = (uint8_t)dead; r[43] = f->blocked;
        memcpy(r + 44, &f->lport, 2); memcpy(r + 46, &f->rport, 2);
        memcpy(r + 48, f->lip, 16); memcpy(r + 64, f->rip, 16);
        memcpy(r + 80, f->host, HOST_LEN); r[80 + HOST_LEN - 1] = 0;
        memcpy(r + 176, &f->uid, 4);
        cnt++;
        if (dead) f->key = K_TOMB;
    }
    pthread_mutex_unlock(&R.lock);
    return cnt;
}

JNIEXPORT void JNICALL
Java_com_virtus_yenikapi_core_Relay_nativeSetPaused(JNIEnv *env, jobject thiz, jboolean on) { paused = on ? 1 : 0; }

/* Guvenlik duvari kurallarini gunceller; mevcut akislar bir sonraki pakette yeniden degerlendirilir. */
JNIEXPORT void JNICALL
Java_com_virtus_yenikapi_core_Relay_nativeSetRules(JNIEnv *env, jobject thiz, jintArray blocked, jintArray ruleUids, jobjectArray targets) {
    pthread_mutex_lock(&R.lock);
    n_blocked = 0;
    if (blocked) {
        jsize n = (*env)->GetArrayLength(env, blocked);
        if (n > MAX_BLOCK) n = MAX_BLOCK;
        (*env)->GetIntArrayRegion(env, blocked, 0, n, (jint *)blocked_uids);
        n_blocked = n;
    }
    n_rules = 0;
    if (ruleUids && targets) {
        jsize n = (*env)->GetArrayLength(env, ruleUids);
        if (n > MAX_RULES) n = MAX_RULES;
        jint *u = (*env)->GetIntArrayElements(env, ruleUids, NULL);
        for (jsize i = 0; i < n; i++) {
            jstring js = (jstring)(*env)->GetObjectArrayElement(env, targets, i);
            const char *c = js ? (*env)->GetStringUTFChars(env, js, NULL) : NULL;
            if (c) {
                rule_t *r = &rules[n_rules];
                memset(r, 0, sizeof(*r));
                r->uid = u[i];
                if (inet_pton(AF_INET, c, r->ip) == 1) { r->is_ip = 1; r->v6 = 0; n_rules++; }
                else if (inet_pton(AF_INET6, c, r->ip) == 1) { r->is_ip = 1; r->v6 = 1; n_rules++; }
                else if (strlen(c) < HOST_LEN && c[0]) { strcpy(r->dom, c); n_rules++; }
                (*env)->ReleaseStringUTFChars(env, js, c);
            }
            if (js) (*env)->DeleteLocalRef(env, js);
        }
        (*env)->ReleaseIntArrayElements(env, ruleUids, u, JNI_ABORT);
    }
    if (R.ft) for (int i = 0; i < FT_SIZE; i++) R.ft[i].checked = 0;
    pthread_mutex_unlock(&R.lock);
}
