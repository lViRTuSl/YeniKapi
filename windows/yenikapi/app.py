"""Uygulama denetleyicisi: motor, izleme, güncelleme, tepsi ve pencere arasındaki bağ."""
from __future__ import annotations

import logging
import threading
import time
import webbrowser

import psutil
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import VERSION, autostart, updater
from . import strategies as st
from .config import Store
from .ui import nowheel
from .engine import ERROR, IDLE, RUNNING, Engine, cleanup_system
from .stats import Stats
from .ui.theme import apply_theme, qss
from .ui.widgets import app_icon, fmt_speed
from .ui.window import MainWindow, ScanDialog
from .winutil import conflicts, is_admin, stop_conflicts

log = logging.getLogger("app")
ENGINE_KEYS = {"voice_udp", "engine", "gdpi_preset", "gdpi_auto", "byedpi_preset", "byedpi_auto", "custom_args", "use_custom",
               "host_mode", "hosts", "dns", "byedpi_scope"}


class Controller(QObject):
    state_sig = Signal(str, str)
    update_sig = Signal(str, object)   # metin, ilerleme
    update_found = Signal(object)
    settings_sig = Signal(object)      # ayar değişiklikleri her iş parçacığından GUI'ye taşınır
    quit_sig = Signal()
    tune_sig = Signal()
    notify_sig = Signal(str, str)

    def __init__(self, app: QApplication, args):
        super().__init__()
        self.app = app
        self.args = args
        self.store = Store()
        cleanup_system(self.store)  # önceki çökmeden kalan proxy/DNS değişikliklerini geri al
        self.stats = Stats()
        self.engine = Engine(self.store, lambda s, e: self.state_sig.emit(s, e))
        self.netmon = None
        self.netmon_error = ""
        self.scanning = False
        self._scan_stop = False
        self._conflicts: list[str] = []
        self._update_info = None
        self._io = None
        self._hidden_since = None
        self._busy = False

        self._base_pt = app.font().pointSizeF()
        apply_theme(app, self.store.s.theme, self._base_pt)
        self._nowheel = nowheel.install(app)
        from .ui.firewall_page import Firewall
        self.firewall = Firewall(self)
        self.window = MainWindow(self)
        nowheel.guard_focus(self.window)
        self.window.apply_visibility(self.store.s)
        self.tray = QSystemTrayIcon(app_icon(64, on=False), self)
        self.tray.setToolTip("YeniKapı — kapalı")
        m = QMenu()
        self.act_toggle = QAction("Aç", self, triggered=self.toggle)
        m.addAction(self.act_toggle)
        m.addAction(QAction("Pencereyi göster", self, triggered=self.show_window))
        m.addAction(QAction("Güncellemeleri denetle", self, triggered=lambda: self.check_update(manual=True)))
        m.addSeparator()
        m.addAction(QAction("Çıkış", self, triggered=self.quit_confirm))
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.show_window() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()

        self.state_sig.connect(self._on_state)
        self.update_sig.connect(lambda t, p: self.window.pages["settings"].set_update(t, p))
        self.update_found.connect(self._on_update_found)
        self.settings_sig.connect(self._on_settings)
        self.quit_sig.connect(self._quit_now)
        self.tune_sig.connect(lambda: self.window.pages["settings"].show_tune(self.tuner.info))
        self.notify_sig.connect(lambda t, m: self.tray.showMessage(t, m, QSystemTrayIcon.Information, 8000))
        from .autotune import Tuner
        self.tuner = Tuner(self)
        self.store.listen(self.settings_sig.emit)
        self._n = 0

        self.timer = QTimer(self, timeout=self._tick)
        self.timer.start(1000)
        QTimer.singleShot(60_000 if not args.after_update else 5_000, lambda: self.check_update(manual=False))
        self.upd_timer = QTimer(self, timeout=lambda: self.check_update(manual=False))
        self.upd_timer.start(6 * 3600 * 1000)
        threading.Thread(target=lambda: (self.stats.purge(), self._check_conflicts()), daemon=True).start()

        self._start_monitor()
        if self.store.s.autostart:
            threading.Thread(target=autostart.enable, daemon=True).start()
        if (args.autostart or args.after_update) and self.store.s.want_running:
            self.start_engine()
        if not ((args.autostart or args.after_update) and self.store.s.start_minimized):
            self.show_window()
        if not is_admin():
            QTimer.singleShot(500, lambda: QMessageBox.warning(self.window, "YeniKapı",
                              "Yönetici yetkisi yok. GoodbyeDPI ve trafik izleme çalışmaz. Uygulamayı yönetici olarak açın."))

    # ---- motor ----
    def toggle(self):
        if self.scanning or self._busy:
            return
        if self.engine.running:
            self.store.update(want_running=False)
            self._bg(self.engine.stop)
        else:
            self.start_engine()

    def start_engine(self):
        if self._conflicts:
            ans = QMessageBox.question(self.window, "YeniKapı", "Çakışabilecek programlar çalışıyor:\n\n" + "\n".join(self._conflicts) +
                                       "\n\nBunlar durdurulsun mu? (Hayır derseniz yine de başlatılır.)")
            if ans == QMessageBox.Yes:
                stop_conflicts()
            self._conflicts = []
        self.store.update(want_running=True)
        self._bg(self.engine.start)

    def _bg(self, fn):
        def run():
            self._busy = True
            try:
                fn()
            finally:
                self._busy = False
        threading.Thread(target=run, daemon=True).start()

    def _on_state(self, state, error):
        on = state == RUNNING
        self.tray.setIcon(app_icon(64, on=on))
        self.tray.setToolTip("YeniKapı — " + {"running": "açık", "starting": "bağlanıyor", "error": "hata"}.get(state, "kapalı"))
        self.act_toggle.setText("Kapat" if self.engine.running else "Aç")
        if state == ERROR:
            self.tray.showMessage("YeniKapı", error, QSystemTrayIcon.Warning, 8000)
        self.refresh_page()

    def _on_settings(self, changed: set):
        s = self.store.s
        if "theme" in changed:
            apply_theme(self.app, s.theme, self._base_pt)
        if changed & {"usage_stats", "monitor"}:
            self._start_monitor()
            self.window.apply_visibility(s)
        hot = changed <= {"gdpi_auto", "byedpi_auto"} and getattr(self.engine, "hot_desync", None) == st.desync_args(s)
        if changed & ENGINE_KEYS and self.engine.running and not self.scanning and not hot:
            self._bg(self.engine.restart)
        self.window.pages["settings"].load()
        self.refresh_page()

    def ban_current(self):
        s = self.store.s
        cur = st.desync_args(s)
        key = "gdpi_auto" if s.engine == "gdpi" else "byedpi_auto"
        upd = {"banned": list(dict.fromkeys(s.banned + [cur]))}
        if getattr(s, key) == cur:
            upd[key] = ""
        self.store.update(**upd)
        self.open_scan()

    # ---- izleme ----
    def _start_monitor(self):
        s = self.store.s
        if self.netmon:
            self.netmon.stop()
            self.netmon = None
        self.netmon_error = ""
        if (s.usage_stats or s.monitor) and not is_admin():
            self.netmon_error = "İzleme için yönetici yetkisi gerekli"
        elif s.usage_stats or s.monitor:
            from .netmon import NetMonitor
            m = NetMonitor(self.stats, track_endpoints=s.monitor, save_usage=s.usage_stats)
            if m.start():
                self.netmon = m
            else:
                self.netmon_error = m.error or "İzleme başlatılamadı"
                log.warning(m.error)

    def _tick(self):
        self._n += 1
        visible = self.window.isVisible() and not self.window.isMinimized()
        # Pencere gizliyken ekran işi yapılmaz; izleme sayaçları 30 sn'de bir toplanır
        if not visible:
            self._io = None
            if self._n % 30 == 0 and self.netmon:
                self.netmon.tick()
            return
        if self.netmon:
            self.netmon.tick()
        io = psutil.net_io_counters()
        if self._io:
            down, up = max(io.bytes_recv - self._io.bytes_recv, 0), max(io.bytes_sent - self._io.bytes_sent, 0)
            self.window.pages["home"].set_speed(down, up)
            if self.engine.state == RUNNING:
                self.tray.setToolTip(f"YeniKapı — açık\n↓ {fmt_speed(down)}  ↑ {fmt_speed(up)}")
        self._io = io
        cur = self.window.current
        if cur == "home":
            self.window.pages["home"].refresh()
            if self._n % 30 == 1 and self.store.s.usage_stats:
                if self.netmon:
                    self.netmon.flush_if_stale(5)
                start, end = self.stats.range("day")
                rows = self.stats.summary(start, end)
                self.window.pages["home"].set_today(sum(r[2] for r in rows), sum(r[3] for r in rows))
        elif cur == "apps":
            p = self.window.pages["apps"]
            if p.period == "live" or self._n % 15 == 0:
                p.refresh()
        elif cur == "conns" and self._n % 2 == 0:
            self.window.pages["conns"].refresh()

    def refresh_page(self):
        w = getattr(self, "window", None)
        if w is None:
            return
        page = w.pages.get(getattr(w, "current", "home"))
        if page and hasattr(page, "refresh"):
            page.refresh()

    def _check_conflicts(self):
        self._conflicts = conflicts()

    def banner(self):
        if self._update_info:
            v = self._update_info["version"]
            return (f"Yeni sürüm: {v}", (self._update_info.get("notes") or "").strip()[:200], "Şimdi güncelle",
                    lambda: self.install_update(self._update_info))
        if self._conflicts and not self.engine.running:
            return ("Çakışabilecek programlar", ", ".join(self._conflicts), "Durdur", self._stop_conflicts)
        return None

    def _stop_conflicts(self):
        stop_conflicts()
        self._conflicts = conflicts()
        self.refresh_page()

    # ---- tarama ----
    def open_scan(self):
        if not hasattr(self, "_scan_dlg"):
            self._scan_dlg = ScanDialog(self.window, self)
        self.show_window()
        self._scan_dlg.show()
        self._scan_dlg.raise_()

    def cancel_scan(self):
        self._scan_stop = True

    def run_scan(self, all_, on_step, on_done):
        if self.scanning:
            return
        self.scanning = True
        self._scan_stop = False
        was_on = self.engine.running

        def work():
            found = None
            try:
                if was_on:
                    self.engine.stop()
                from . import probe
                found = probe.scan(self.store.s, all_, on_step, lambda: self._scan_stop)
                if found:
                    s = self.store.s
                    if s.engine == "gdpi":
                        self.store.update(gdpi_auto=found, gdpi_preset="auto", use_custom=False)
                    else:
                        self.store.update(byedpi_auto=found, byedpi_preset="auto", use_custom=False)
            except Exception as e:
                log.exception("scan")
                on_step(0, 0, ("", False, 0, f"Tarama hatası: {e}"))
            finally:
                self.scanning = False
                if was_on:
                    self.engine.start()
                on_done(found)
        threading.Thread(target=work, daemon=True).start()

    # ---- güncelleme ----
    def check_update(self, manual: bool):
        s = self.store.s
        if not manual and time.time() - s.last_update_check < 6 * 3600:
            return

        def work():
            try:
                self.update_sig.emit("Denetleniyor…", None)
                info = updater.fetch_latest()
                self.store.update(last_update_check=time.time())
                if updater.newer(info):
                    self.update_found.emit(info)
                else:
                    self.update_sig.emit(f"Güncel ({VERSION}).", None)
            except Exception as e:
                self.update_sig.emit(f"Denetlenemedi: {e}", None)
        threading.Thread(target=work, daemon=True).start()

    def _on_update_found(self, info):
        self._update_info = info
        self.update_sig.emit(f"Yeni sürüm hazır: {info['version']}", None)
        if self.store.s.auto_update and updater.is_installed():
            self.install_update(info)
        else:
            self.tray.showMessage("YeniKapı", f"Yeni sürüm: {info['version']}", QSystemTrayIcon.Information, 8000)
        self.refresh_page()

    def install_update(self, info):
        if not updater.is_installed():
            webbrowser.open(updater.PAGE)
            return

        def work():
            try:
                path = updater.download(info, lambda f: self.update_sig.emit("İndiriliyor…", f))
                self.update_sig.emit("Kuruluyor… uygulama yeniden açılacak.", None)
                self.engine.stop()  # want_running korunur: güncellemeden sonra motor kendiliğinden açılır
                updater.launch_installer(path)
                self.quit_sig.emit()
            except Exception as e:
                self.update_sig.emit(f"Güncelleme başarısız: {e}", None)
        threading.Thread(target=work, daemon=True).start()

    # ---- pencere / çıkış ----
    def show_window(self):
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self._io = None
        self._n = 0
        self.refresh_page()

    # Otomatik strateji kontrolü (arka plan iş parçacığından güvenle çağrılır)
    def tune_changed(self):
        self.tune_sig.emit()

    def notify(self, title: str, text: str):
        self.notify_sig.emit(title, text)

    def on_window_shown(self):
        """Pencere ilk kez görününce (tepside başlasa bile) yenilikler bir kez gösterilir."""
        if getattr(self, "_whatsnew_checked", False):
            return
        self._whatsnew_checked = True
        from .ui.guide import _read_changelog
        from .ui.whatsnew import WhatsNewDialog, pending
        try:
            items = pending(self.store, _read_changelog(), self.store.fresh)
        except Exception:
            log.exception("yenilikler")
            return
        if items:
            def show():
                self.whatsnew = WhatsNewDialog(self.window, items, lambda: self.store.update(seen_version=VERSION))
                self.whatsnew.open()
            QTimer.singleShot(350, show)

    def on_hidden(self):
        if not getattr(self, "_hint_shown", False):
            self._hint_shown = True
            self.tray.showMessage("YeniKapı", "Arka planda çalışmaya devam ediyor. Kapatmak için tepsi simgesine sağ tıklayın.",
                                  QSystemTrayIcon.Information, 4000)

    def apply_autostart(self):
        threading.Thread(target=autostart.enable if self.store.s.autostart else autostart.disable, daemon=True).start()

    def quit_confirm(self):
        if self.engine.running and QMessageBox.question(
                self.window, "YeniKapı", "Çıkarsanız DPI aşımı durur. Çıkılsın mı?") != QMessageBox.Yes:
            return
        self._quit_now()

    def _quit_now(self):
        try:
            self.window.pages["home"].speed.stop_now()
        except Exception:
            log.exception("hız testi durdurulamadı")
        try:
            self.engine._want = False
            self.engine._stop_locked()
        except Exception:
            log.exception("quit")
        if self.netmon:
            self.netmon.stop()
        self.tray.hide()
        self.app.quit()
