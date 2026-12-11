package com.virtus.yenikapi.core

/** Araç ve ekran yansıtma uygulamaları: araç ünitesine yerel Wi‑Fi/USB üzerinden bağlanırlar, DPI aşımına ihtiyaçları yoktur. */
object Projection {
    val PKGS = setOf(
        "com.google.android.projection.gearhead",          // Android Auto
        "com.google.android.apps.automotive.templates.host", // Android Auto uygulama şablonları
        "com.huawei.hicar",                                // Huawei HiCar
        "com.baidu.carlife",                               // CarLife
        "com.zjinnova.zlink",                              // ZLink (kablosuz CarPlay/AA adaptörleri)
        "cn.manstep.phonemirrorBox",                       // AutoKit
        "net.easyconn",                                    // EasyConnection
        "com.samsung.android.smartmirroring",              // Samsung Smart View
    )
}
