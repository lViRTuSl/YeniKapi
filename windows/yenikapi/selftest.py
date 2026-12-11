"""CI ve kullanıcı için kendi kendini sınama: python -m yenikapi --selftest / YeniKapi.exe --selftest
Sonuçları %APPDATA%\\YeniKapi\\selftest.json dosyasına ve stdout'a yazar; başarısızsa 1 döner."""
from __future__ import annotations

import ctypes
import json
import subprocess
import sys
import time
import traceback
import urllib.request

from . import VERSION
from . import strategies as st
from .paths import bin_dir, data_dir
from .winutil import CREATE_NO_WINDOW, IS_WIN, is_admin


def run() -> int:
    res = {"version": VERSION, "admin": is_admin(), "checks": {}}
    ok_all = True

    def check(name, fn):
        nonlocal ok_all
        try:
            v = fn()
            res["checks"][name] = {"ok": True, "info": v}
        except Exception as e:
            ok_all = False
            res["checks"][name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-800:]}

    def files():
        need = ["ciadpi.exe", "goodbyedpi.exe", "WinDivert.dll", "WinDivert64.sys", "winws.exe", "cygwin1.dll", "discord_udp.bin"]
        missing = [f for f in need if not (bin_dir() / f).exists()]
        assert not missing, f"eksik: {missing}"
        return str(bin_dir())

    def bundle():
        """Paketlenmiş veriler: yenilikler ve Türkçe Qt çevirisi."""
        from PySide6.QtWidgets import QApplication
        from .ui.guide import _read_changelog
        from .ui.theme import install_translator
        assert f"## {VERSION}" in _read_changelog(), "CHANGELOG.md paketlenmemiş"
        app = QApplication.instance() or QApplication(["x"])
        assert install_translator(app), "qtbase_tr.qm bulunamadı"
        return "yenilikler + Türkçe çeviri"

    def structs():
        from . import etw
        bad = {k.__name__: ctypes.sizeof(k) for k, v in etw.EXPECTED_SIZES.items() if ctypes.sizeof(k) != v}
        assert not bad, bad
        return "ok"

    def byedpi_proxy():
        """ciadpi.exe açılır ve SOCKS5 üzerinden gerçek bir HTTPS isteği geçer."""
        from . import probe
        exe = bin_dir() / "ciadpi.exe"
        p = subprocess.Popen([str(exe)] + st.byedpi_args(type("S", (), {"use_custom": False, "custom_args": "", "engine": "byedpi",
                                                                       "byedpi_preset": "Standart", "byedpi_auto": ""})(), st.BYEDPI_TEST_PORT),
                             cwd=str(exe.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        try:
            assert probe._wait_port(st.BYEDPI_TEST_PORT, p, 5), "port açılmadı"
            return f"{probe.via_socks(st.BYEDPI_TEST_PORT, host='github.com') * 1000:.0f} ms"
        finally:
            p.kill()

    def gdpi():
        """goodbyedpi.exe WinDivert sürücüsünü yükleyip çalışır durumda kalır, bu sırada HTTPS çalışır."""
        exe = bin_dir() / "goodbyedpi.exe"
        p = subprocess.Popen([str(exe), "-5", "--set-ttl", "5"], cwd=str(exe.parent), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        try:
            time.sleep(3)
            assert p.poll() is None, "kapandı: " + (p.stdout.read() or b"").decode(errors="replace")[-400:]
            last = None
            # CI ağında sahte paketler (TTL 5) bazı yakın sunuculara ulaşıp TLS'i bozabiliyor; birden çok hedef denenir
            for url in ("https://github.com", "https://www.cloudflare.com", "https://www.google.com", "https://github.com"):
                try:
                    with urllib.request.urlopen(url, timeout=10) as r:
                        return f"{url} HTTP {r.status}"
                except Exception as e:
                    last = e
                    time.sleep(2)
            raise last
        finally:
            p.kill()

    def voice():
        """winws.exe (ses UDP eşliği) GoodbyeDPI ile aynı anda, ortak WinDivert sürücüsüyle çalışır."""
        b = bin_dir()
        g = subprocess.Popen([str(b / "goodbyedpi.exe"), "-5"], cwd=str(b), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        w = subprocess.Popen([str(b / "winws.exe")] + st.winws_voice_args(str(b)), cwd=str(b), stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        try:
            time.sleep(4)
            assert g.poll() is None, "goodbyedpi kapandı"
            assert w.poll() is None, "winws kapandı: " + (w.stdout.read() or b"").decode(errors="replace")[-500:]
            import socket
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # STUN isteği: winws araya girer, istek yine çıkar
            s.settimeout(3)
            s.sendto(bytes.fromhex("000100002112a442") + bytes(12), ("74.125.250.129", 19302))
            try:
                return f"STUN yanıtı {len(s.recvfrom(512)[0])} B"
            except OSError:
                return "çalışıyor (STUN yanıtı yok)"
        finally:
            w.kill()
            g.kill()

    def speed(prov):
        """Gerçek sunucularla kısa hız testi (bekletmesiz). Dış servis kaynaklı hata sınamayı düşürmez."""
        from . import speedtest as spt
        old = spt.PHASE_S
        spt.PHASE_S = 4.0
        try:
            r = spt.SpeedTest(prov).run()
            return f"↓{r.down_mbps:.0f} ↑{r.up_mbps:.0f} Mbps, {r.ping_ms} ms, {r.server}, {r.isp}"
        except Exception as e:
            return f"UYARI (dış servis): {type(e).__name__}: {e}"
        finally:
            spt.PHASE_S = old

    def net_pause():
        """Bekletme: başka süreç (curl) çıkamaz, YeniKapı çıkar; sonra her şey eski haline döner (çökme sonrası dahil)."""
        import socket
        from types import SimpleNamespace
        from . import netpause
        from . import speedtest as spt

        class St:
            def __init__(self):
                self.s = SimpleNamespace(pause_backup=None)

            def update(self, **kw):
                for k, v in kw.items():
                    setattr(self.s, k, v)
        st_ = St()
        ip = socket.getaddrinfo("github.com", 443, type=socket.SOCK_STREAM)[0][4][0]

        def curl():
            r = subprocess.run(["curl.exe", "-s", "-o", "NUL", "-w", "%{http_code}", "--max-time", "6", "--resolve", f"github.com:443:{ip}",
                                "https://github.com"], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
            return r.stdout.strip() not in ("", "000")

        def own():
            c = spt._Conn("github.com", 443, ip, timeout=8)
            try:
                c.request("HEAD", "/")
                return c.getresponse().status
            finally:
                c.close()
        before = netpause._profiles()
        assert curl(), "curl başlangıçta çalışmadı"
        out = []
        for crash in (False, True):
            assert netpause.pause(st_), "bekletme başlatılamadı"
            assert st_.s.pause_backup, "yedek yazılmadı"
            blocked = not curl()
            status = own()
            if crash:
                netpause.active = False          # çökme benzetimi: açılışta geri yükleme
                netpause.restore_leftover(st_)
            else:
                netpause.resume(st_)
            after = netpause._profiles()
            assert blocked, "başka süreç bekletilmedi"
            assert st_.s.pause_backup is None, "yedek temizlenmedi"
            assert [(p["name"], p["out"]) for p in after] == [(p["name"], p["out"]) for p in before], f"geri yüklenmedi: {after}"
            assert curl(), "bekletme sonrası curl çalışmadı"
            out.append(f"{'çökme' if crash else 'normal'}: diğerleri engellendi, YeniKapı HTTP {status}")
        return "; ".join(out)

    def etw_net():
        """ETW oturumu açılır, bu sürecin HTTPS trafiği doğru PID ve 443 portuyla görülür."""
        import os
        from .netmon import NetMonitor
        from .stats import Stats
        m = NetMonitor(Stats(data_dir() / "selftest.db"), track_endpoints=True)
        assert m.start(), m.error
        try:
            for _ in range(6):
                urllib.request.urlopen("https://github.com", timeout=10).read()
                time.sleep(0.5)
            time.sleep(2)
            me = os.getpid()
            with m.lock:
                mine = m.app_tick.get(me, [0, 0])
                flows = [k for k in m.flows if k[0] == me]
            assert m._be is not None, "port bayt sırası belirlenemedi"
            assert sum(mine) > 0, "bu sürecin trafiği görülmedi"
            assert any(k[3] == 443 for k in flows), f"443 portu bulunamadı: {flows[:5]}"
            return {"bytes": mine, "flows": len(flows), "big_endian": m._be}
        finally:
            m.stop()

    def proxy_roundtrip():
        from . import sysproxy
        before = sysproxy.read()
        srv = sysproxy.PacServer()
        url = srv.start(st.pac_script(None))
        body = urllib.request.urlopen(url, timeout=5).read().decode()
        srv.stop()
        assert "FindProxyForURL" in body
        sysproxy.write(before)
        assert sysproxy.read() == before
        return "ok"

    def dns_doh():
        """Yerel DoH DNS sunucusu discord.com'u gerçek adresine çözer."""
        import socket
        from .dnsproxy import DnsProxy, build_query
        d = DnsProxy()
        assert d.start(0), "dinlenemedi"
        try:
            c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            c.settimeout(6)
            c.sendto(build_query("discord.com"), ("127.0.0.1", d.port))
            r = c.recv(1024)
            assert len(r) > 12 and (r[3] & 0x0F) == 0 and r[7] > 0, "yanıt yok/hatalı"
            return f"{len(r)} bayt, {r[7]} kayıt"
        finally:
            d.stop()

    def gdpi_doh_e2e():
        """Gerçek kullanım yolu: GoodbyeDPI + sistem DNS'i -> yerel DoH sunucusu; sistem çözücüsüyle discord.com'a bağlanılır."""
        import socket
        from . import probe, sysdns
        from .dnsproxy import DnsProxy, flush_system_cache
        d = DnsProxy()
        assert d.start(53), "127.0.0.1:53 dinlenemedi"
        exe = bin_dir() / "goodbyedpi.exe"
        p = subprocess.Popen([str(exe), "-5", "--set-ttl", "5"], cwd=str(exe.parent), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        before = None
        try:
            before = sysdns.apply("127.0.0.1", "::1" if len(d.ports) > 1 else None)
            flush_system_cache()
            time.sleep(2)
            assert p.poll() is None, "goodbyedpi kapandı"
            ip = socket.getaddrinfo("discord.com", 443, socket.AF_INET)[0][4][0]
            ms = probe.direct("discord.com", ip=ip) * 1000
            return f"discord.com -> {ip}, TLS {ms:.0f} ms"
        finally:
            if before is not None:
                sysdns.restore(before)
            p.kill()
            d.stop()
            flush_system_cache()

    def autotune_e2e():
        """Gerçek motorla: sıcak değişim süreç dışında hiçbir şeyi bozmaz, ölçüm turu sonrası motor çalışır durumda kalır."""
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from . import autotune, probe
        from .config import Store
        from .engine import Engine
        out = []
        for eng_name in ("gdpi", "byedpi"):
            stt = Store(Path(tempfile.mkdtemp()) / "s.json")
            stt.update(engine=eng_name, dns="system", voice_udp=False, auto_tune_min=60)
            e = Engine(stt)
            e.start()
            for _ in range(100):
                if e.running:
                    break
                time.sleep(0.1)
            try:
                assert e.running, f"{eng_name} başlamadı: {e.error}"
                cands = st.scan_candidates(eng_name, [])
                assert e.hot_swap(cands[1]) and e.running and e.proc.poll() is None, "sıcak değişim"
                ip = probe.resolve(probe.TARGET)
                if eng_name == "gdpi":
                    r = e.with_gdpi_paused(lambda: [probe.try_gdpi(stt.s, a, ip) for a in cands[:2]])
                    assert len(r) == 2 and e.proc and e.proc.poll() is None, "ölçüm sonrası motor dönmedi"
                ctl = SimpleNamespace(engine=e, store=stt, scanning=False, tune_changed=lambda: None, notify=lambda *a: None)
                t = autotune.Tuner.__new__(autotune.Tuner)
                t.ctl, t.info, t._lock, t._stop = ctl, "", __import__("threading").Lock(), __import__("threading").Event()
                autotune.IDLE_S = 0          # CI'da kullanıcı yok: boş say
                t.run_once(periodic=True)
                assert e.running and e.proc.poll() is None, "tur sonrası motor çalışmıyor"
                out.append(f"{eng_name}: {t.info or 'bilgi yok'}")
            finally:
                e.stop()
        return "; ".join(out)

    def fw():
        """Güvenlik duvarı kuralı gerçekten engeller, kaldırılınca bağlantı geri gelir."""
        import socket
        from . import firewall
        from .winutil import powershell
        ip = socket.gethostbyname("github.com")

        def reach() -> bool:
            try:
                socket.create_connection((ip, 443), timeout=5).close()
                return True
            except OSError:
                return False
        assert reach(), "github.com başlangıçta erişilemiyor"
        name = firewall.add(target=ip)
        try:
            assert any(r["name"] == name for r in firewall.list_rules()), "kural listede yok"
            on = "True" in powershell("(Get-NetFirewallProfile | Where-Object Enabled).Count -gt 0").stdout
            if on:
                assert not reach(), "engellenen adrese bağlanılabildi"
        finally:
            firewall.remove(name)
        assert not any(r["name"] == name for r in firewall.list_rules()), "kural silinmedi"
        assert reach(), "kural kaldırılınca bağlantı geri gelmedi"
        return f"engelleme {'doğrulandı' if on else 'profil kapalı, yalnızca kural'}"

    check("files", files)
    check("structs", structs)
    check("bundle", bundle)
    check("pac_proxy_roundtrip", proxy_roundtrip)
    check("byedpi_proxy", byedpi_proxy)
    check("dns_doh", dns_doh)
    if is_admin():
        check("goodbyedpi", gdpi)
        check("etw_network", etw_net)
        check("gdpi_doh_e2e", gdpi_doh_e2e)
        check("voice_udp", voice)
        check("net_pause", net_pause)
        check("autotune_e2e", autotune_e2e)
        check("firewall", fw)
    else:
        res["checks"]["admin_required"] = {"ok": False, "error": "yönetici değil; GoodbyeDPI ve ETW sınanmadı"}
        ok_all = False
    check("speedtest_ookla", lambda: speed("speedtest"))
    check("speedtest_fast", lambda: speed("fast"))
    res["ok"] = ok_all
    out = json.dumps(res, ensure_ascii=False, indent=2)
    (data_dir() / "selftest.json").write_text(out, encoding="utf-8")
    try:
        sys.stdout.write(out + "\n")
    except Exception:
        pass
    return 0 if ok_all else 1
