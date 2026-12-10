package com.virtus.yenikapi.data

import android.content.Context
import androidx.room.*
import kotlinx.coroutines.flow.Flow

/** Bir uygulamanın bir gün içinde bağlandığı uç nokta (IP:port) ve trafiği. */
@Entity(tableName = "endpoint", primaryKeys = ["day", "uid", "ip", "port", "proto"], indices = [Index("uid"), Index("lastSeen")])
data class EndpointStat(
    val day: Long, val uid: Int, val ip: String, val port: Int, val proto: Int,
    val host: String?, val rx: Long, val tx: Long, val conns: Int, val firstSeen: Long, val lastSeen: Long,
)

/** Motorun izlediği trafiğin uygulama bazında saatlik özeti (tam saat çözünürlüğü). */
@Entity(tableName = "uid_hour", primaryKeys = ["hour", "uid"])
data class UidHour(val hour: Long, val uid: Int, val rx: Long, val tx: Long)

data class HostAgg(val host: String?, val ip: String, val port: Int, val proto: Int, val rx: Long, val tx: Long, val conns: Int, val lastSeen: Long)

@Dao
interface StatDao {
    @Query("UPDATE endpoint SET rx = rx + :rx, tx = tx + :tx, conns = conns + :conns, lastSeen = :last, host = COALESCE(:host, host) WHERE day=:day AND uid=:uid AND ip=:ip AND port=:port AND proto=:proto")
    fun bump(day: Long, uid: Int, ip: String, port: Int, proto: Int, host: String?, rx: Long, tx: Long, conns: Int, last: Long): Int

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    fun insert(e: EndpointStat)

    @Query("UPDATE uid_hour SET rx = rx + :rx, tx = tx + :tx WHERE hour=:hour AND uid=:uid")
    fun bumpHour(hour: Long, uid: Int, rx: Long, tx: Long): Int

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    fun insertHour(h: UidHour)

    fun add(e: EndpointStat) {
        if (bump(e.day, e.uid, e.ip, e.port, e.proto, e.host, e.rx, e.tx, e.conns, e.lastSeen) == 0) insert(e)
        val hour = e.lastSeen / 3_600_000L
        if (bumpHour(hour, e.uid, e.rx, e.tx) == 0) insertHour(UidHour(hour, e.uid, e.rx, e.tx))
    }

    @Transaction
    fun addAll(list: List<EndpointStat>) { list.forEach { add(it) } }

    @Query("SELECT host, ip, port, proto, SUM(rx) rx, SUM(tx) tx, SUM(conns) conns, MAX(lastSeen) lastSeen FROM endpoint WHERE uid=:uid AND lastSeen>=:since GROUP BY ip, port, proto ORDER BY (SUM(rx)+SUM(tx)) DESC LIMIT 500")
    fun hostsForUid(uid: Int, since: Long): Flow<List<HostAgg>>

    @Query("SELECT * FROM endpoint WHERE lastSeen>=:since ORDER BY lastSeen DESC LIMIT 1000")
    fun recent(since: Long): Flow<List<EndpointStat>>

    @Query("SELECT * FROM uid_hour WHERE hour>=:fromHour")
    suspend fun hours(fromHour: Long): List<UidHour>

    @Query("DELETE FROM endpoint")
    suspend fun clearEndpoints()

    @Query("DELETE FROM uid_hour")
    suspend fun clearHours()

    @Query("DELETE FROM endpoint WHERE lastSeen < :before")
    fun purge(before: Long)

    @Query("DELETE FROM uid_hour WHERE hour < :beforeHour")
    fun purgeHours(beforeHour: Long)
}

@Database(entities = [EndpointStat::class, UidHour::class], version = 1, exportSchema = false)
abstract class AppDb : RoomDatabase() {
    abstract fun dao(): StatDao

    companion object {
        @Volatile private var inst: AppDb? = null
        fun get(ctx: Context): AppDb = inst ?: synchronized(this) {
            inst ?: Room.databaseBuilder(ctx.applicationContext, AppDb::class.java, "yenikapi.db")
                .fallbackToDestructiveMigration(true).build().also { inst = it }
        }
    }
}
