APP_OPTIM := release
APP_PLATFORM := android-29
APP_ABI := arm64-v8a armeabi-v7a x86_64
APP_CFLAGS := -O3 -DPKGNAME=com/virtus/yenikapi/core -DCLSNAME=TProxyService
NDK_TOOLCHAIN_VERSION := clang
APP_LDFLAGS := -Wl,-z,max-page-size=16384
