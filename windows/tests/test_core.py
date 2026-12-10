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
