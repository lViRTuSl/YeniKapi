import ipaddress
import struct
import time

import pytest

from yenikapi import strategies as st
from yenikapi.config import Settings, Store
from yenikapi.etw import EXPECTED_SIZES, parse_dns, parse_net
from yenikapi.stats import Stats


def test_struct_sizes_match_windows_x64():
    import ctypes
    for k, v in EXPECTED_SIZES.items():
        assert ctypes.sizeof(k) == v, k.__name__


def test_parse_net_ipv4_tcp_send():
    data = struct.pack("<II", 1234, 1500) + bytes([162, 159, 128, 233]) + bytes([192, 168, 1, 5]) + struct.pack(">HH", 443, 51000) + b"\0" * 20
    ev = parse_net(10, data, True)
    pid, size, proto, v6, send, a, pa, b, pb = ev
    assert (pid, size, proto, v6, send) == (1234, 1500, 6, False, True)
    assert str(a) == "162.159.128.233" and pa == 443 and pb == 51000 and str(b) == "192.168.1.5"
    assert parse_net(10, data[:10]) is None and parse_net(99, data) is None


def test_parse_net_ipv6_udp_recv():
    a = ipaddress.ip_address("2606:4700::1").packed
    b = ipaddress.ip_address("2a02::5").packed
    data = struct.pack("<II", 7, 80) + a + b + struct.pack(">HH", 53, 60000) + b"\0" * 12
    ev = parse_net(59, data, True)
    assert ev[2] == 17 and ev[3] and not ev[4] and str(ev[5]) == "2606:4700::1" and ev[6] == 53


def test_parse_dns():
    name = "discord.com".encode("utf-16-le") + b"\0\0"
    res = "::ffff:162.159.128.233;162.159.137.232;type:  5 x.y;".encode("utf-16-le") + b"\0\0"
    data = name + struct.pack("<IQI", 1, 0, 0) + res
    assert parse_dns(data) == ("discord.com", ["162.159.128.233", "162.159.137.232"])
    assert parse_dns(name + struct.pack("<IQI", 1, 0, 9003) + res) is None
    assert parse_dns(b"\x01") is None


def test_args_and_pac():
    s = Settings(engine="gdpi", gdpi_preset="Alternatif 2", dns="1.1.1.1", host_mode="list")
    a = st.gdpi_args(s, blacklist_path="C:\\x\\bl.txt")
    assert a[:1] == ["-5"] and "--dns-addr" in a and "--dnsv6-addr" in a and a[-2:] == ["--blacklist", "C:\\x\\bl.txt"]
    s2 = Settings(engine="byedpi", byedpi_preset="auto", byedpi_auto="-r 1+s")
    assert st.byedpi_args(s2) == ["-i", "127.0.0.1", "-p", str(st.BYEDPI_PORT), "-r", "1+s"]
    assert st.desync_args(Settings(engine="byedpi", byedpi_preset="auto")) == st.BYEDPI_PRESETS[0][1]
    pac = st.pac_script(["discord.com"])
    assert 'dnsDomainIs(host, ".discord.com")' in pac and pac.strip().endswith("}")
    assert "SOCKS5 127.0.0.1" in st.pac_script(None)
    assert st.parse_version("v0.10.2") > st.parse_version("0.9.9")
    assert st.scan_candidates("gdpi", ["-5"])[0] == "-5 --set-ttl 5" and "-5" not in st.scan_candidates("gdpi", ["-5"])


def test_store_roundtrip_and_corrupt(tmp_path):
    p = tmp_path / "s.json"
    s = Store(p)
    seen = []
    s.listen(seen.append)
    s.update(engine="byedpi", banned=["x"])
    assert Store(p).s.engine == "byedpi" and seen == [{"engine", "banned"}]
    s.update(engine="byedpi")
    assert len(seen) == 1  # değişmeyen ayar bildirim üretmez
    p.write_text("{bozuk")
    assert Store(p).s == Settings()
    with pytest.raises(AttributeError):
        s.update(nope=1)


def test_stats(tmp_path):
    db = Stats(tmp_path / "t.db")
    now = time.time()
    db.add_usage([(now, "chrome.exe", "C:/c.exe", 100, 10), (now, "chrome.exe", "C:/c.exe", 50, 5), (now, "discord.exe", "", 7, 1)])
    s, e = Stats.range("day", now)
    rows = db.summary(s, e)
    assert rows[0][0] == "chrome.exe" and rows[0][2:] == (150, 15)
    tl = db.timeline("hour", "chrome.exe", now)
    assert len(tl) == 24 and tl[-1][1] == 150
    assert len(db.timeline("month", None, now)) == 6 and len(db.timeline("week", None, now)) == 8
    db.add_endpoints([(now, "chrome.exe", "1.1.1.1", 443, 6, "one.one", 10, 1, 1), (now, "chrome.exe", "1.1.1.1", 443, 6, None, 5, 1, 0)])
    ep = db.endpoints("chrome.exe", now - 60)
    assert ep[0][0] == "one.one" and ep[0][4:7] == (15, 2, 1)
    db.purge()
    db.clear()
    assert db.summary(0, now + 1) == []


def test_netmon_aggregation(tmp_path, monkeypatch):
    from yenikapi.netmon import NetMonitor
    m = NetMonitor(Stats(tmp_path / "n.db"), track_endpoints=True)
    m.local_ips = {"192.168.1.5"}
    # kalibrasyon: 20 olay 443 portuyla
    pkt = lambda size, send: struct.pack("<II", 4242, size) + bytes([162, 159, 1, 1]) + bytes([192, 168, 1, 5]) + struct.pack(">HH", 443, 50000) + b"\0" * 20
    for _ in range(20):
        m._on_net(10, pkt(1, True))
    assert m._be is True
    m._on_net(10, pkt(1000, True))
    m._on_net(11, pkt(5000, False))
    monkeypatch.setattr(m, "app_of", lambda pid: ("app.exe", "C:/app.exe"))
    m.tick()
    assert m.session_total["app.exe"] == [5000, 1000]
    flows = m.live_flows()
    assert flows[0][2] == "162.159.1.1" and flows[0][3] == 443
    m.flush(force=True)
    assert m.stats.summary(0, time.time() + 10)[0][2:] == (5000, 1000)


def test_firewall_resolve_and_quote():
    from yenikapi import firewall
    assert firewall.resolve("1.2.3.4") == ["1.2.3.4"]
    assert firewall.resolve("10.0.0.0/8") == ["10.0.0.0/8"]
    assert firewall._q("a'b") == "'a''b'"


def test_dns_options_and_migration(tmp_path):
    import json
    s = Settings(dns="doh")
    # DoH: GoodbyeDPI DNS'e dokunmaz (WinDivert loopback'e yönlendiremez); yedek yol Yandex 1253
    assert st.gdpi_args(s, desync="-5") == ["-5"]
    assert st.gdpi_args(s, desync="-5", doh_fallback=True)[1:5] == ["--dns-addr", "77.88.8.8", "--dns-port", "1253"]
    assert all("127.0.0.1" not in x for x in st.gdpi_args(s, desync="-5", doh_fallback=True))
    a = st.gdpi_args(Settings(dns="77.88.8.8:1253"), desync="-5")
    assert a[1:] == ["--dns-addr", "77.88.8.8", "--dns-port", "1253", "--dnsv6-addr", "2a02:6b8::feed:0ff", "--dnsv6-port", "1253"]
    assert st.gdpi_args(Settings(dns="system"), desync="-5") == ["-5"]
    p = tmp_path / "old.json"
    p.write_text(json.dumps({"dns": "1.1.1.1"}))
    assert Store(p).s.dns == "doh"
    p.write_text(json.dumps({"dns": "1.1.1.1", "cfg_ver": 2}))
    assert Store(p).s.dns == "1.1.1.1"


def test_dns_proxy_with_fake_upstream():
    import socket as so
    from yenikapi.dnsproxy import DnsProxy, build_query, min_ttl
    calls = []

    class Fake:
        def query(self, q):
            calls.append(q)
            # yanıt: soru + A kaydı 1.2.3.4 TTL 300
            ans = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x01\x2c\x00\x04\x01\x02\x03\x04"
            return q[:2] + b"\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00" + q[12:] + ans
    d = DnsProxy(Fake())
    assert d.start(0, v6=False)
    try:
        c = so.socket(so.AF_INET, so.SOCK_DGRAM)
        c.settimeout(3)
        for qid in (b"\xaa\xaa", b"\xbb\xbb"):
            q = qid + build_query("discord.com")[2:]
            c.sendto(q, ("127.0.0.1", d.port))
            r = c.recv(512)
            assert r[:2] == qid and r.endswith(b"\x01\x02\x03\x04") and min_ttl(r) == 300
        assert len(calls) == 1  # ikinci sorgu önbellekten
    finally:
        d.stop()


def test_speedtest_helpers(monkeypatch):
    from yenikapi import speedtest as spt
    assert spt.fast_range("https://h/speedtest?c=tr", 100) == "https://h/speedtest/range/0-100?c=tr"
    assert spt.fast_token('x={token:"AbCdEf",urlCount:5}') == "AbCdEf"
    assert spt.fast_token("yok") is None
    assert spt.ookla_servers([{"host": "sp.tt.net:8080", "sponsor": "TT", "name": "İstanbul"}, {"host": ""}]) == [("sp.tt.net", 8080, "TT — İstanbul")]
    assert spt.ookla_client('<client ip="1.2.3.4" isp="Türk Telekom" lat="41"/>') == ("1.2.3.4", "Türk Telekom")
    assert abs(spt.mbps(12_500_000, 1.0) - 100.0) < 1e-6
    # ölçüm döngüsü: sahte işçi, ısınma sonrası ortalama
    monkeypatch.setattr(spt, "PHASE_S", 1.0)
    monkeypatch.setattr(spt, "WARMUP_S", 0.3)
    import time
    t = spt.SpeedTest("speedtest")
    seen = []
    t.on_progress = lambda *a: seen.append(a)

    def worker(_tg, add, stop):
        while not stop():
            add(125_000)          # 10 ms'de 1 Mbit -> ~100 Mbps
            time.sleep(0.01)
    v, total = t._measure("İndirme", 0.1, [spt.Target("h", 443, "/", "/")], 1, worker)
    assert 40 < v < 140 and total > 64 * 1024 and seen and seen[-1][0] == "İndirme"
    t.cancel()
    import pytest
    with pytest.raises(spt.Cancelled):
        t._measure("İndirme", 0.1, [spt.Target("h", 443, "/", "/")], 1, worker)


def test_changelog_lines():
    from yenikapi.ui.guide import _read_changelog, changelog_lines
    md = "# Yenilikler\n\n## 1.0.1\n- B\n\n## 1.0.0\n- A\n- C\n"
    assert changelog_lines(md) == ["Sürüm 1.0.1 — B", "Sürüm 1.0.0 — A", "Sürüm 1.0.0 — C"]
    assert changelog_lines(md, 1) == ["Sürüm 1.0.1 — B"]
    from pathlib import Path
    ver = (Path(__file__).resolve().parents[2] / "VERSION").read_text().strip()
    assert f"## {ver}" in _read_changelog(), "VERSION için CHANGELOG.md girdisi yok"


def test_whatsnew_since(tmp_path):
    from yenikapi.ui.whatsnew import since, pending
    md = "# Y\n\n## 0.6.0\n- C\n\n## 0.5.10\n- B\n\n## 0.5.2\n- A\n"
    assert [v for v, _ in since(md, "0.5.2", "0.6.0")] == ["0.6.0", "0.5.10"]
    assert [v for v, _ in since(md, "", "0.6.0")] == ["0.6.0"]
    assert [v for v, _ in since(md, "0.5.2", "0.5.10")] == ["0.5.10"]
    p = since("## 1.0.0\n- Ortak\n- Android: A\n- Windows: pencere\n## 0.9.0\n- Android: yalnız A\n", "0.8.0", "1.0.0")
    assert p == [("1.0.0", ["Ortak", "Pencere"])]
    from yenikapi.config import Store
    st = Store(tmp_path / "s.json")
    assert pending(st, md, fresh=True) == [] and st.s.seen_version   # yeni kurulum: gösterilmez, işaretlenir


def test_autotune_decide():
    from yenikapi.autotune import decide
    r = [("A", 0.40), ("B", 0.20), ("C", None)]
    assert decide("A", True, r, True)[0] == "idle"          # belirgin daha hızlı: boşta geç
    assert decide("A", True, r, False)[0] == "none"         # elle seçilmiş strateji değiştirilmez
    assert decide("A", True, [("A", 0.25), ("B", 0.20)], True)[0] == "none"   # fark küçük: dokunma
    assert decide("C", False, r, True)[:2] == ("now", ("B", 0.20))            # bozuk: hemen en hızlıya
    assert decide("C", False, r, False)[0] == "warn"
    assert decide("A", False, [("A", None), ("B", None)], True)[0] == "none"  # hiçbiri çalışmıyor
