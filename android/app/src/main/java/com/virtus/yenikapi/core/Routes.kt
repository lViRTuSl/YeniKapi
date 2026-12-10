package com.virtus.yenikapi.core

/** IPv4 rota hesabı: 0.0.0.0/0 içinden verilen ağları çıkarır (API 33 öncesi excludeRoute yerine). */
object Routes {
    data class Cidr(val addr: Long, val len: Int) {
        override fun toString() = "${(addr shr 24) and 255}.${(addr shr 16) and 255}.${(addr shr 8) and 255}.${addr and 255}/$len"
    }

    fun parse(s: String): Cidr {
        val (ip, l) = s.split('/')
        val a = ip.split('.').fold(0L) { acc, x -> (acc shl 8) or x.toLong() }
        return Cidr(a, l.toInt())
    }

    /** Yerel ve özel ağlar (tünel dışında kalır). */
    val LAN = listOf("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "224.0.0.0/3").map(::parse)

    fun exclude(excl: List<Cidr>): List<Cidr> {
        val out = ArrayList<Cidr>()
        fun walk(c: Cidr) {
            if (excl.any { e -> e.len <= c.len && overlaps(e, c) }) return              // tamamen dışlanan
            if (excl.none { e -> overlaps(e, c) }) { out += c; return }                 // hiç kesişmeyen
            val half = 1L shl (31 - c.len)
            walk(Cidr(c.addr, c.len + 1)); walk(Cidr(c.addr + half, c.len + 1))
        }
        walk(Cidr(0, 0))
        return out
    }

    private fun overlaps(a: Cidr, b: Cidr): Boolean {
        val l = minOf(a.len, b.len)
        if (l == 0) return true
        val mask = (0xFFFFFFFFL shl (32 - l)) and 0xFFFFFFFFL
        return (a.addr and mask) == (b.addr and mask)
    }
}
