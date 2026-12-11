package com.virtus.yenikapi.core

/** byedpi (ciadpi) motoru: yerel SOCKS5 proxy olarak DPI aşımı yapar. */
object ByeDpi {
    init { System.loadLibrary("yenikapi") }
    private external fun nativeStart(args: Array<String>): Int
    private external fun nativeStop(): Int
    private external fun nativeIsRunning(): Boolean

    /** Bloklar; proxy kapanınca döner. Ayrı thread'de çağır. */
    fun run(args: List<String>): Int = nativeStart(args.toTypedArray())
    fun stop(): Int = nativeStop()
    val isRunning: Boolean get() = nativeIsRunning()
}

/** hev-socks5-tunnel (tun2socks): TUN paketlerini yerel SOCKS5'e aktarır. JNI_OnLoad bu sınıfa kayıt yapar. */
object TProxyService {
    init { System.loadLibrary("hev-socks5-tunnel") }
    @JvmStatic external fun TProxyStartService(configPath: String, fd: Int): Boolean
    @JvmStatic external fun TProxyStopService(): Boolean
    @JvmStatic external fun TProxyIsRunning(): Boolean
    /** [txPackets, txBytes, rxPackets, rxBytes] */
    @JvmStatic external fun TProxyGetStats(): LongArray?
}

/** C aktarım katmanı (relay.c): TUN <-> tun2socks arası, DoH yönlendirme, QUIC engelleme, akış takibi. */
object Relay {
    const val F_DOH = 1
    const val F_QUIC = 2
    const val F_TRACK = 4
    const val F_FW = 8
    const val REC_SIZE = 184
    init { ByeDpi.isRunning } // libyenikapi yüklensin

    @Volatile var cm: android.net.ConnectivityManager? = null

    /** C aktarım katmanı her yeni bağlantıda çağırır (yalnızca kendi iş parçacığından). */
    @JvmStatic
    fun uidOf(proto: Int, lip: ByteArray, lport: Int, rip: ByteArray, rport: Int): Int = try {
        cm?.getConnectionOwnerUid(proto, java.net.InetSocketAddress(java.net.InetAddress.getByAddress(lip), lport),
            java.net.InetSocketAddress(java.net.InetAddress.getByAddress(rip), rport)) ?: -2
    } catch (e: Exception) { -1 }

    /** Hız testi sırasında VPN'deki tüm uygulamaların trafiğini bekletir (DNS hariç). */
    external fun nativeSetPaused(on: Boolean)
    external fun nativeSetRules(blockedUids: IntArray, ruleUids: IntArray, targets: Array<String>)
    /** [hevFd, javaSideFd] */
    external fun nativeStart(tunFd: Int, flags: Int): IntArray?
    external fun nativeStop()
    external fun nativeSnapshot(buf: java.nio.ByteBuffer): Int
}
