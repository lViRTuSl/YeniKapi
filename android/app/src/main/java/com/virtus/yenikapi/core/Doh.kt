package com.virtus.yenikapi.core

import android.util.Log
import android.util.LruCache
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.URL

/**
 * DNS-over-HTTPS istemcisi (SplitCord-Turkey sağlayıcı zinciri).
 * - İstekler önce byedpi üzerinden (DPI aşımlı), olmazsa doğrudan gönderilir.
 * - Yanıtlar TTL'e göre önbelleğe alınır (pil ve gecikme tasarrufu).
 */
class Doh(private val chain: List<String>, private val viaProxy: Boolean) {
    @Volatile private var good = 0
    @Volatile private var proxyOk = viaProxy
    private val proxy = Proxy(Proxy.Type.SOCKS, InetSocketAddress("127.0.0.1", Strategies.PORT))
    private class Entry(val data: ByteArray, val expires: Long)
    private val cache = LruCache<String, Entry>(1024)

    fun query(q: ByteArray): ByteArray? {
        if (q.size < 12) return null
        val key = String(q, 2, q.size - 2, Charsets.ISO_8859_1) // ID hariç
        val now = System.currentTimeMillis()
        cache.get(key)?.let { if (it.expires > now) return withId(it.data, q) }
        val wire = q.copyOf().also { it[0] = 0; it[1] = 0 } // RFC 8484: ID 0
        for (i in chain.indices) {
            val idx = (good + i) % chain.size
            val r = send(chain[idx], wire) ?: continue
            good = idx
            val ttl = Packets.minTtl(r).coerceIn(30, 600)
            cache.put(key, Entry(r, now + ttl * 1000L))
            return withId(r, q)
        }
        return null
    }

    private fun send(url: String, q: ByteArray): ByteArray? {
        if (proxyOk) runCatching { return post(url, q, proxy) }.onFailure { Log.w(TAG, "proxy $url: $it") }
        return runCatching { post(url, q, Proxy.NO_PROXY) }.onFailure { Log.w(TAG, "direct $url: $it") }.getOrNull()
    }

    private fun post(url: String, q: ByteArray, p: Proxy): ByteArray {
        val c = URL(url).openConnection(p) as HttpURLConnection
        try {
            c.connectTimeout = 2500; c.readTimeout = 3000
            c.requestMethod = "POST"; c.doOutput = true; c.useCaches = false
            c.setRequestProperty("Content-Type", "application/dns-message")
            c.setRequestProperty("Accept", "application/dns-message")
            c.setFixedLengthStreamingMode(q.size)
            c.outputStream.use { it.write(q) }
            if (c.responseCode != 200) error("HTTP ${c.responseCode}")
            return c.inputStream.use { it.readBytes() }
        } catch (e: Exception) { c.disconnect(); throw e }
    }

    private fun withId(r: ByteArray, q: ByteArray) = r.copyOf().also { it[0] = q[0]; it[1] = q[1] }

    companion object { private const val TAG = "Doh" }
}
