cmake_minimum_required(VERSION 3.22.1)
project(yenikapi_native C)

file(GLOB BYEDPI_SRC byedpi/*.c)
list(REMOVE_ITEM BYEDPI_SRC ${CMAKE_CURRENT_SOURCE_DIR}/byedpi/win_service.c)

add_library(yenikapi SHARED ${BYEDPI_SRC} byedpi-jni.c relay.c)
target_include_directories(yenikapi PRIVATE byedpi)
target_compile_options(yenikapi PRIVATE -std=gnu99 -O2 -Wno-unused -Wno-unused-parameter)
target_compile_definitions(yenikapi PRIVATE ANDROID_APP)
target_link_libraries(yenikapi PRIVATE android log)
target_link_options(yenikapi PRIVATE "-Wl,--wrap=daemon" "-Wl,-z,max-page-size=16384")
