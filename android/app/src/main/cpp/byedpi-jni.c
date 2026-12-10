// YeniKapi <-> byedpi (ciadpi) JNI kopru katmani.
// byedpi'nin main() fonksiyonu ayri bir thread'de SOCKS5 proxy olarak calistirilir.
#include <errno.h>
#include <jni.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <android/log.h>

#include "params.h"
#define TAG "YeniKapiNative"
extern int server_fd;
extern int optind, opterr;
int main(int argc, char **argv);

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static volatile int running = 0;
/* byedpi global params; her calistirmada temiz kopyaya dondurulur (tekrar baslatma guvenligi). */
static struct params pristine;
static int have_pristine = 0;

int __wrap_daemon(int a, int b) { errno = EPERM; return -1; }

JNIEXPORT jint JNICALL
Java_com_virtus_yenikapi_core_ByeDpi_nativeStart(JNIEnv *env, jobject thiz, jobjectArray args)
{
    pthread_mutex_lock(&lock);
    if (running) { pthread_mutex_unlock(&lock); return -2; }
    running = 1;
    server_fd = -1;
    pthread_mutex_unlock(&lock);

    int argc = (*env)->GetArrayLength(env, args);
    char **argv = calloc(argc + 1, sizeof(char *));
    for (int i = 0; i < argc; i++) {
        jstring s = (jstring)(*env)->GetObjectArrayElement(env, args, i);
        const char *c = (*env)->GetStringUTFChars(env, s, NULL);
        argv[i] = strdup(c);
        (*env)->ReleaseStringUTFChars(env, s, c);
        (*env)->DeleteLocalRef(env, s);
    }
    if (!have_pristine) { pristine = params; have_pristine = 1; } else params = pristine;
    optind = 1; opterr = 1;
    __android_log_print(ANDROID_LOG_INFO, TAG, "byedpi start, argc=%d", argc);
    int res = main(argc, argv);
    __android_log_print(ANDROID_LOG_INFO, TAG, "byedpi exit=%d", res);
    for (int i = 0; i < argc; i++) free(argv[i]);
    free(argv);

    pthread_mutex_lock(&lock);
    running = 0;
    server_fd = -1;
    pthread_mutex_unlock(&lock);
    return res;
}

JNIEXPORT jint JNICALL
Java_com_virtus_yenikapi_core_ByeDpi_nativeStop(JNIEnv *env, jobject thiz)
{
    pthread_mutex_lock(&lock);
    int r = (running && server_fd >= 0) ? shutdown(server_fd, SHUT_RDWR) : -1;
    pthread_mutex_unlock(&lock);
    return r;
}

JNIEXPORT jboolean JNICALL
Java_com_virtus_yenikapi_core_ByeDpi_nativeIsRunning(JNIEnv *env, jobject thiz)
{
    return running ? JNI_TRUE : JNI_FALSE;
}
