package com.virtus.yenikapi.core

import java.net.InetAddress

/** Saf paket yardımcıları (birim testli). */
object Packets {
    fun u16(b: ByteArray, o: Int) = ((b[o].toInt() and 0xFF) shl 8) or (b[o + 1].toInt() and 0xFF)

    /** IP/UDP paketindeki DNS yükünün [başlangıç, bitiş) aralığı. */
    fun dnsPayload(b: ByteArray, off: Int, end: Int): Pair<Int, Int>? {
        if (end - off < 28) return null
        val v = (b[off].toInt() shr 4) and 0xF
        val l4 = off + when (v) { 4 -> (b[off].toInt() and 0xF) * 4; 6 -> 40; else -> return null }
        return if (l4 + 8 < end) (l4 + 8) to end else null
    }

    /** İstek paketinin adres/portlarını ters çevirerek UDP yanıtı üretir (IPv4/IPv6, sağlama toplamları dahil). */
    fun buildReply(req: ByteArray, l4: Int, payload: ByteArray): ByteArray {
        val v6 = (req[0].toInt() shr 4) == 6
        val hl = if (v6) 40 else 20
        val udpLen = 8 + payload.size
        val p = ByteArray(hl + udpLen)
        if (v6) {
            p[0] = 0x60; p[4] = (udpLen shr 8).toByte(); p[5] = udpLen.toByte(); p[6] = 17; p[7] = 64
            System.arraycopy(req, 24, p, 8, 16); System.arraycopy(req, 8, p, 24, 16)
        } else {
            val tot = hl + udpLen
            p[0] = 0x45; p[2] = (tot shr 8).toByte(); p[3] = tot.toByte(); p[8] = 64; p[9] = 17
            System.arraycopy(req, 16, p, 12, 4); System.arraycopy(req, 12, p, 16, 4)
            val cs = checksum(p, 0, 20, 0); p[10] = (cs shr 8).toByte(); p[11] = cs.toByte()
        }
        p[hl] = req[l4 + 2]; p[hl + 1] = req[l4 + 3]; p[hl + 2] = req[l4]; p[hl + 3] = req[l4 + 1]
        p[hl + 4] = (udpLen shr 8).toByte(); p[hl + 5] = udpLen.toByte()
        System.arraycopy(payload, 0, p, hl + 8, payload.size)
        var pseudo = 17L + udpLen
        val aOff = if (v6) 8 else 12; val aEnd = aOff + if (v6) 32 else 8
        var i = aOff
        while (i < aEnd) { pseudo += u16(p, i); i += 2 }
        var cs = checksum(p, hl, udpLen, pseudo); if (cs == 0) cs = 0xFFFF
        p[hl + 6] = (cs shr 8).toByte(); p[hl + 7] = cs.toByte()
        return p
    }

    fun checksum(b: ByteArray, off: Int, len: Int, init: Long): Int {
        var sum = init; var i = off
        while (i + 1 < off + len) { sum += u16(b, i); i += 2 }
        if (i < off + len) sum += (b[i].toInt() and 0xFF) shl 8
        while (sum shr 16 != 0L) sum = (sum and 0xFFFF) + (sum shr 16)
        return (sum.inv() and 0xFFFF).toInt()
    }

    /** DNS yanıtındaki A/AAAA kayıtlarını (ip, sorgulanan ad) olarak bildirir. Bozuk veride sessizce durur. */
    fun parseDns(b: ByteArray, off: Int, end: Int, out: (String, String) -> Unit) {
        try {
            if (end - off < 12) return
            val qd = u16(b, off + 4); val an = u16(b, off + 6)
            var p = off + 12
            var qname: String? = null
            repeat(qd) { val (name, np) = readName(b, p, off, end); if (qname == null) qname = name; p = np + 4 }
            val name = qname?.takeIf { it.isNotEmpty() } ?: return
            repeat(an) {
                val (_, np) = readName(b, p, off, end); p = np
                if (p + 10 > end) return
                val type = u16(b, p); val rdl = u16(b, p + 8); p += 10
                if (p + rdl > end) return
                if ((type == 1 && rdl == 4) || (type == 28 && rdl == 16))
                    InetAddress.getByAddress(b.copyOfRange(p, p + rdl)).hostAddress?.let { out(it, name) }
                p += rdl
            }
        } catch (_: Exception) {}
    }

    private fun readName(b: ByteArray, start: Int, base: Int, end: Int): Pair<String, Int> {
        val sb = StringBuilder(); var p = start; var next = -1; var hops = 0
        while (p < end && hops < 16) {
            val l = b[p].toInt() and 0xFF
            if (l == 0) { p++; break }
            if (l and 0xC0 == 0xC0) {
                if (p + 1 >= end) break
                if (next < 0) next = p + 2
                p = base + (((l and 0x3F) shl 8) or (b[p + 1].toInt() and 0xFF)); hops++; continue
            }
            if (p + 1 + l > end) break
            if (sb.isNotEmpty()) sb.append('.')
            sb.append(String(b, p + 1, l, Charsets.US_ASCII)); p += l + 1
        }
        return sb.toString() to (if (next >= 0) next else p)
    }

    /** DNS yanıtındaki en küçük TTL (sn); bulunamazsa 60. */
    fun minTtl(r: ByteArray): Int = runCatching {
        fun skip(p0: Int): Int { var p = p0
            while (true) { val l = r[p].toInt() and 0xFF
                if (l == 0) return p + 1; if (l and 0xC0 == 0xC0) return p + 2; p += l + 1 } }
        var p = 12; repeat(u16(r, 4)) { p = skip(p) + 4 }
        var min = Int.MAX_VALUE
        repeat(u16(r, 6)) { p = skip(p); val ttl = (u16(r, p + 4) shl 16) or u16(r, p + 6); min = minOf(min, ttl); p += 10 + u16(r, p + 8) }
        if (min == Int.MAX_VALUE || min < 0) 60 else min
    }.getOrDefault(60)
}
