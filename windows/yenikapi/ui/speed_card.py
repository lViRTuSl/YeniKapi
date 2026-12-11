"""Ana sayfadaki küçük hız testi kartı (ayrı pencere açmaz)."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout, QWidget

from .. import netpause
from .. import speedtest as spt
from .flow import FlowLayout
from .theme import INDIGO, ROSE, TEAL
from .widgets import fmt_bytes, label

log = logging.getLogger("speed")


class SpeedCard(QFrame):
    progress_sig = Signal(str, float, float)
    done_sig = Signal(object, str)     # Result | None, hata

    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.test: spt.SpeedTest | None = None
        self.setObjectName("card")
        self.setMaximumWidth(380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(label("Hız testi", "h2"))
        head.addStretch()
        self.close_btn = QPushButton("✕")
        self.close_btn.setToolTip("Sonucu kapat")
        self.close_btn.setFlat(True)
        self.close_btn.clicked.connect(self._reset)
        head.addWidget(self.close_btn)
        lay.addLayout(head)

        # seçim + düğme
        self.pick = QWidget()
        pl = FlowLayout(self.pick)
        self.prov = {}
        cur = ctl.store.s.speed_provider
        for key, text in spt.PROVIDERS:
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setChecked(key == cur)
            b.clicked.connect(lambda _=False, k=key: ctl.store.update(speed_provider=k))
            self.prov[key] = b
            pl.addWidget(b)
        self.start_btn = QPushButton("Testi başlat")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._start)
        pl.addWidget(self.start_btn)
        lay.addWidget(self.pick)

        # ölçüm
        self.live = QWidget()
        ll = QVBoxLayout(self.live)
        ll.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.live_val = label("0.0 Mbps", "big")
        self.live_phase = label("", "sub")
        row.addWidget(self.live_val)
        row.addStretch()
        row.addWidget(self.live_phase)
        ll.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        ll.addWidget(self.bar)
        stop = QPushButton("Durdur")
        stop.clicked.connect(self._cancel)
        ll.addWidget(stop, 0, Qt.AlignLeft)
        lay.addWidget(self.live)

        # sonuç
        self.res = QWidget()
        g = QGridLayout(self.res)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(14)
        self.r_down, self.r_up = label("", "big"), label("", "big")
        self.r_down.setStyleSheet(f"color: {TEAL};")
        self.r_up.setStyleSheet(f"color: {INDIGO};")
        self.r_ping, self.r_jit, self.r_data = label(), label(), label()
        for c, (t, w) in enumerate((("İndirme (Mbps)", self.r_down), ("Yükleme (Mbps)", self.r_up))):
            g.addWidget(label(t, "sub"), 0, c)
            g.addWidget(w, 1, c)
        small = QHBoxLayout()
        for t, w in (("Gecikme", self.r_ping), ("Titreşim", self.r_jit), ("Veri", self.r_data)):
            v = QVBoxLayout()
            v.addWidget(label(t, "sub"))
            v.addWidget(w)
            small.addLayout(v)
        g.addLayout(small, 2, 0, 1, 2)
        self.r_info = label("", "sub", True)
        g.addWidget(self.r_info, 3, 0, 1, 2)
        lay.addWidget(self.res)

        self.err = label("", None, True)
        self.err.setStyleSheet(f"color: {ROSE};")
        lay.addWidget(self.err)
        self.hint = label("Test süresince diğer uygulamaların interneti geçici olarak bekletilir.", "sub", True)
        lay.addWidget(self.hint)

        self.progress_sig.connect(self._on_progress)
        self.done_sig.connect(self._on_done)
        self._show("idle")

    # ---- durum ----
    def _show(self, mode: str):
        self.pick.setVisible(mode != "run")
        self.live.setVisible(mode == "run")
        self.res.setVisible(mode == "done")
        self.err.setVisible(mode == "err")
        self.hint.setVisible(mode == "idle")
        self.close_btn.setVisible(mode in ("done", "err"))
        self.start_btn.setText("Testi başlat" if mode == "idle" else "Yeniden test et")

    def _reset(self):
        self._show("idle")

    @property
    def running(self) -> bool:
        return self.test is not None

    def _start(self):
        if self.test:
            return
        prov = next((k for k, b in self.prov.items() if b.isChecked()), "speedtest")
        store = self.ctl.store
        self.test = spt.SpeedTest(prov, on_progress=self.progress_sig.emit,
                                  pause=lambda on: netpause.pause(store) if on else (netpause.resume(store) or True))
        self.live_val.setText("0.0 Mbps")
        self.live_phase.setText("Hazırlanıyor")
        self.bar.setValue(0)
        self._show("run")
        t = self.test

        def work():
            try:
                self.done_sig.emit(t.run(), "")
            except spt.Cancelled:
                self.done_sig.emit(None, "")
            except Exception as e:
                log.exception("hız testi")
                self.done_sig.emit(None, str(e) or "Bağlantı hatası")
        threading.Thread(target=work, name="speedtest", daemon=True).start()

    def _cancel(self):
        if self.test:
            self.test.cancel()
            self.live_phase.setText("Durduruluyor…")

    def stop_now(self):
        """Uygulama kapanırken: testi durdur ve bekletmeyi hemen geri al."""
        if self.test:
            self.test.cancel()
        netpause.resume(self.ctl.store)

    def _on_progress(self, phase: str, mbps: float, prog: float):
        if not self.test:
            return
        self.live_val.setText(f"{mbps:.1f} Mbps")
        if not self.test._stop.is_set():
            self.live_phase.setText(phase)
        self.bar.setValue(int(prog * 1000))

    def _on_done(self, r, err: str):
        self.test = None
        if r is None and not err:
            self._show("idle")
            return
        if r is None:
            self.err.setText(err)
            self._show("err")
            return
        self.r_down.setText(f"{r.down_mbps:.1f}")
        self.r_up.setText(f"{r.up_mbps:.1f}")
        self.r_ping.setText(f"{r.ping_ms} ms")
        self.r_jit.setText(f"{r.jitter_ms} ms")
        self.r_data.setText(fmt_bytes(r.down_bytes + r.up_bytes))
        name = dict(spt.PROVIDERS).get(r.provider, r.provider)
        lines = [f"{name} • {r.server}" if r.server else name]
        isp = " • ".join(x for x in (r.isp, r.ip) if x)
        if isp:
            lines.append(isp)
        lines.append("Diğer uygulamalar test süresince bekletildi" if r.paused
                     else "Diğer uygulamalar bekletilemedi (güvenlik duvarı kapalı)")
        self.r_info.setText("\n".join(lines))
        self._show("done")
