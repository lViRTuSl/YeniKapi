from __future__ import annotations

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import VERSION
from .. import strategies as st
from ..stats import PERIODS, TITLES, Stats
from .theme import AMBER, INDIGO, ROSE, TEAL
from .flow import FlowLayout
from .widgets import BarChart, PowerButton, Sparkline, ToggleRow, card, exe_icon, fmt_bytes, fmt_speed, label, proto_name


def scroll(widget: QWidget) -> QScrollArea:
    from PySide6.QtWidgets import QSizePolicy
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # yatay taşma yok: içerik genişliğe uyar
    widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    widget.setObjectName("root")
    sa.setWidget(widget)
    sa.viewport().setObjectName("root")
    return sa


class Chips(QWidget):
    changed = Signal(str)

    def __init__(self, items: list[tuple[str, str]], current: str):
        super().__init__()
        lay = FlowLayout(self)
        self.group = QButtonGroup(self)
        self.btns = {}
        for key, text in items:
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(key == current)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self.group.addButton(b)
            self.btns[key] = b
            lay.addWidget(b)

    def set_visible_keys(self, keys):
        for k, b in self.btns.items():
            b.setVisible(k in keys)

    def select(self, key):
        if key in self.btns:
            self.btns[key].setChecked(True)


class HomePage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        outer.addWidget(scroll(inner))
        head = QHBoxLayout()
        t = QVBoxLayout()
        t.addWidget(label("YeniKapı", "h1"))
        t.addWidget(label("DPI aşımı • GoodbyeDPI / ByeDPI", "sub", True))
        head.addLayout(t)
        head.addStretch()
        self.pill = label("Kapalı", "h2")
        head.addWidget(self.pill)
        root.addLayout(head)

        self.banner = card(label("", "h2"), label("", "sub", True))
        self.banner_btn = QPushButton()
        self.banner_btn.setObjectName("primary")
        self.banner.layout().addWidget(self.banner_btn, 0, Qt.AlignLeft)
        self.banner.hide()
        root.addWidget(self.banner)

        mid = QHBoxLayout()
        self.mid = mid
        col = QVBoxLayout()
        col.setAlignment(Qt.AlignHCenter)
        self.power = PowerButton()
        self.power.clicked.connect(ctl.toggle)
        col.addWidget(self.power, 0, Qt.AlignHCenter)
        self.status = label("Başlatmak için tıkla", "sub")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(200)
        self.status.setMaximumWidth(340)
        col.addSpacing(8)
        col.addWidget(self.status, 0, Qt.AlignHCenter)
        from .speed_card import SpeedCard
        self.speed = SpeedCard(ctl)
        col.addSpacing(10)
        col.addWidget(self.speed)
        col.addStretch()
        mid.addLayout(col, 1)

        right = QVBoxLayout()
        self.down, self.up = label("0 B/s", "big"), label("0 B/s", "big")
        sp = QGridLayout()
        sp.addWidget(label("● İndirme", "sub"), 0, 0)
        sp.addWidget(label("● Yükleme", "sub"), 0, 1)
        sp.addWidget(self.down, 1, 0)
        sp.addWidget(self.up, 1, 1)
        self.spark = Sparkline()
        right.addWidget(card(sp, self.spark))
        self.strategy = label("", "h2")
        self.mode = label("", "sub", True)
        btns = FlowLayout()
        b1 = QPushButton("Strateji taraması")
        b1.clicked.connect(ctl.open_scan)
        b2 = QPushButton("Ayarlar")
        b2.clicked.connect(lambda: ctl.window.go("settings"))
        btns.addWidget(b1)
        btns.addWidget(b2)
        right.addWidget(card(label("Etkin strateji", "sub"), self.strategy, self.mode, btns))
        self.today = label("0 B", "big")
        self.today_sub = label("", "sub")
        self.today_card = card(label("Bugün", "sub"), self.today, self.today_sub)
        right.addWidget(self.today_card)
        right.addStretch()
        mid.addLayout(right, 2)
        root.addLayout(mid)
        root.addStretch()

    def resizeEvent(self, e):
        # Dar pencerede / büyük yazıda düğme üstte, kartlar altta
        from PySide6.QtWidgets import QBoxLayout
        narrow = self.width() < self.fontMetrics().averageCharWidth() * 95
        self.mid.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        super().resizeEvent(e)

    def refresh(self):
        s = self.ctl.store.s
        e = self.ctl.engine
        self.power.set_state(e.state)
        text = {"running": "Korumalı", "starting": "Bağlanıyor", "error": "Hata"}.get(e.state, "Kapalı")
        col = {"running": TEAL, "starting": AMBER, "error": ROSE}.get(e.state, "#94A3B8")
        self.pill.setText(f"● {text}")
        self.pill.setStyleSheet(f"color:{col}")
        if e.state == "running":
            secs = int(time.time() - e.since)
            self.status.setText(f"Açık • {secs // 3600:02d}:{secs // 60 % 60:02d}:{secs % 60:02d}")
        elif e.state == "error":
            self.status.setText(e.error)
        elif e.state == "starting":
            self.status.setText("Bağlanıyor…")
        else:
            self.status.setText("Başlatmak için tıkla")
        self.strategy.setText(st.display_name(s))
        scope = ("Tüm sistem (WinDivert)" if s.engine == "gdpi" else
                 ("Tarayıcılar ve sistem proxy'sini kullananlar" + (" • yalnızca listedeki alan adları" if s.byedpi_scope == "list" else "")))
        dns = "DNS: " + next((v for k, v in st.DNS_OPTIONS if k == s.dns), s.dns)
        self.mode.setText(f"{scope}\n{dns}" + ("  •  Alan adı listesi" if s.engine == "gdpi" and s.host_mode == "list" else ""))
        self.today_card.setVisible(s.usage_stats)
        b = self.ctl.banner()
        if b:
            title, text, btn, fn = b
            self.banner.layout().itemAt(0).widget().setText(title)
            self.banner.layout().itemAt(1).widget().setText(text)
            self.banner_btn.setText(btn)
            try:
                self.banner_btn.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            self.banner_btn.clicked.connect(fn)
            self.banner.show()
        else:
            self.banner.hide()

    def set_speed(self, down, up):
        self.down.setText(fmt_speed(down))
        self.up.setText(fmt_speed(up))
        self.spark.push(down, up)

    def set_today(self, rx, tx):
        self.today.setText(fmt_bytes(rx + tx))
        self.today_sub.setText(f"↓ {fmt_bytes(rx)}   ↑ {fmt_bytes(tx)}")


class AppsPage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.period = "day"
        self.selected: str | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        root = QVBoxLayout(inner)
        outer.addWidget(scroll(inner))
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        root.addWidget(label("Uygulamalar", "h1"))
        self.chips = Chips([(p, TITLES[p]) for p in PERIODS], self.period)
        self.chips.changed.connect(self.set_period)
        root.addWidget(self.chips)
        self.info = label("", "sub", True)
        root.addWidget(self.info)
        body = QHBoxLayout()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Uygulama", "Toplam", "↓ İndirme", "↑ Yükleme"])
        self._setup(self.table)
        self.table.setMinimumHeight(260)
        self.table.itemSelectionChanged.connect(self._sel)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        body.addWidget(self.table, 3)
        self.detail = QWidget()
        d = QVBoxLayout(self.detail)
        d.setContentsMargins(0, 0, 0, 0)
        self.d_title = label("", "h2")
        self.d_total = label("", "sub")
        self.chart = BarChart()
        self.eps = QTableWidget(0, 4)
        self.eps.setHorizontalHeaderLabels(["Uç nokta", "Port", "↓", "↑"])
        self._setup(self.eps)
        self.eps.setMinimumHeight(160)
        d.addWidget(card(self.d_title, self.d_total, self.chart))
        d.addWidget(label("Bağlandığı uç noktalar", "sub"))
        d.addWidget(self.eps, 1)
        body.addWidget(self.detail, 2)
        root.addLayout(body, 1)

    @staticmethod
    def _setup(t: QTableWidget):
        t.verticalHeader().hide()
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setShowGrid(False)
        t.setAlternatingRowColors(True)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        t.horizontalHeader().setMinimumSectionSize(t.fontMetrics().horizontalAdvance("Uygulama") + 24)
        t.setTextElideMode(Qt.ElideRight)
        t.setWordWrap(False)
        for i in range(1, t.columnCount()):
            t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)

    def set_period(self, p):
        self.period = p
        self.chips.select(p)
        self.refresh()

    def _menu(self, pos):
        it = self.table.itemAt(pos)
        if not it:
            return
        app = self.table.item(it.row(), 0).data(Qt.UserRole)
        mon = self.ctl.netmon
        path = (mon.paths.get(app) if mon else "") or self.ctl.stats.path_of(app)
        self.ctl.firewall.app_menu(self.table, pos, app, path)

    def _sel(self):
        rows = self.table.selectedItems()
        if rows:
            self.selected = self.table.item(rows[0].row(), 0).data(Qt.UserRole)
            self.refresh_detail()

    def refresh(self):
        s = self.ctl.store.s
        keys = (["live"] if s.monitor or s.usage_stats else []) + ([p for p in PERIODS if p != "live"] if s.usage_stats else [])
        self.chips.set_visible_keys(keys)
        if self.period not in keys and keys:
            self.period = keys[0] if "day" not in keys else "day"
            self.chips.select(self.period)
        mon = self.ctl.netmon
        if self.period == "live":
            rows = []
            if mon:
                for app, (d, u) in sorted(mon.live.items(), key=lambda x: -(x[1][0] + x[1][1])):
                    tot = mon.session_total.get(app, [0, 0])
                    rows.append((app, mon.paths.get(app, ""), d + u, d, u, tot))
            self.info.setText("Anlık hızlar • son açılıştan beri toplam ipucunda" if mon else
                              (f"⚠ {self.ctl.netmon_error}" if self.ctl.netmon_error else "İzleme kapalı"))
            self._fill(rows, live=True)
        else:
            if mon:
                mon.flush_if_stale(5)   # henüz yazılmamış son veriler de görünsün
            start, end = Stats.range(self.period)
            data = self.ctl.stats.summary(start, end)
            total = sum(r + t for _, _, r, t in data)
            self.info.setText(f"{'Son 1 saat' if self.period == 'hour' else TITLES[self.period]} • {fmt_bytes(total)} • {len(data)} uygulama"
                              + (f"   ⚠ {self.ctl.netmon_error}" if self.ctl.netmon_error else
                                 ("   • veriler birikiyor, ilk kayıt 1 dk içinde" if not data else "")))
            self._fill([(a, p, r + t, r, t, None) for a, p, r, t in data], live=False)
        self.refresh_detail()

    def _fill(self, rows, live):
        sel = self.selected
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for i, (app, path, tot, r, t, sess) in enumerate(rows):
            it = QTableWidgetItem(exe_icon(path), app)
            it.setData(Qt.UserRole, app)
            if sess:
                it.setToolTip(f"Bu oturum: {fmt_bytes(sess[0] + sess[1])}")
            self.table.setItem(i, 0, it)
            f = fmt_speed if live else fmt_bytes
            for c, v in ((1, tot), (2, r), (3, t)):
                x = QTableWidgetItem(f(v))
                x.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i, c, x)
            if app == sel:
                self.table.selectRow(i)
        self.table.blockSignals(False)

    def refresh_detail(self):
        app = self.selected
        s = self.ctl.store.s
        self.detail.setVisible(bool(app))
        if not app:
            return
        self.d_title.setText(app)
        per = self.period if self.period != "live" else "hour"
        if s.usage_stats:
            bins = self.ctl.stats.timeline(per, app)
            self.chart.set_bins(bins)
            start, end = Stats.range(per)
            tot = next(((r, t) for a, _, r, t in self.ctl.stats.summary(start, end) if a == app), (0, 0))
            self.d_total.setText(f"{TITLES[per]}: {fmt_bytes(tot[0] + tot[1])}  (↓ {fmt_bytes(tot[0])}  ↑ {fmt_bytes(tot[1])})")
        self.chart.setVisible(s.usage_stats)
        since = time.time() - {"live": 3600, "hour": 3600, "day": 86400, "week": 7 * 86400, "month": 31 * 86400}[self.period]
        eps = self.ctl.stats.endpoints(app, since) if s.monitor else []
        self.eps.setRowCount(len(eps))
        for i, (host, ip, port, proto, rx, tx, conns, last) in enumerate(eps):
            it = QTableWidgetItem(host or ip)
            it.setToolTip(f"{ip} • {conns} bağlantı")
            self.eps.setItem(i, 0, it)
            for c, v in ((1, f"{proto_name(proto)} {port}"), (2, fmt_bytes(rx)), (3, fmt_bytes(tx))):
                self.eps.setItem(i, c, QTableWidgetItem(v))


class ConnsPage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.mode = "live"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        root = QVBoxLayout(inner)
        outer.addWidget(scroll(inner))
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        root.addWidget(label("Bağlantılar", "h1"))
        top = QHBoxLayout()
        self.chips = Chips([("live", "Canlı"), ("history", "Son 24 saat")], "live")
        self.chips.changed.connect(self._mode)
        top.addWidget(self.chips)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Alan adı, IP veya uygulama ara")
        self.search.textChanged.connect(lambda _: self.refresh())
        top.addWidget(self.search, 1)
        root.addLayout(top)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Uygulama", "Uç nokta", "IP", "Port", "↓", "↑"])
        AppsPage._setup(self.table)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setMinimumHeight(300)
        self.table.cellDoubleClicked.connect(self._copy)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        root.addWidget(self.table, 1)
        self.note = label("Çift tık: uç noktayı panoya kopyala • Sağ tık: engelle", "sub")
        root.addWidget(self.note)

    def _mode(self, m):
        self.mode = m
        self.refresh()

    def _menu(self, pos):
        it = self.table.itemAt(pos)
        if not it:
            return
        r = it.row()
        app = self.table.item(r, 0).text()
        host = self.table.item(r, 1).text()
        mon = self.ctl.netmon
        path = (mon.paths.get(app) if mon else "") or self.ctl.stats.path_of(app)
        self.ctl.firewall.conn_menu(self.table, pos, app, path, host)

    def _copy(self, r, c):
        from PySide6.QtGui import QGuiApplication
        it = self.table.item(r, 1)
        if it:
            QGuiApplication.clipboard().setText(it.text())

    def refresh(self):
        q = self.search.text().strip().lower()
        mon = self.ctl.netmon
        if self.mode == "live":
            rows = [(a, h, ip, f"{proto_name(pr)} {port}", rx, tx) for a, pr, ip, port, h, rx, tx, first, last in (mon.live_flows() if mon else [])]
        else:
            rows = [(a, h, ip, f"{proto_name(pr)} {port}", rx, tx) for a, h, ip, port, pr, rx, tx, last in self.ctl.stats.recent(time.time() - 86400)]
        if q:
            rows = [r for r in rows if any(q in (str(x) or "").lower() for x in r[:3])]
        self.table.setRowCount(len(rows))
        for i, (a, h, ip, port, rx, tx) in enumerate(rows):
            vals = (a, h or ip, ip, port, fmt_bytes(rx), fmt_bytes(tx))
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 0 and mon:
                    it.setIcon(exe_icon(mon.paths.get(a, "")))
                self.table.setItem(i, c, it)


class SettingsPage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        outer.addWidget(scroll(inner))
        root.addWidget(label("Ayarlar", "h1"))
        s = ctl.store.s

        # Motor
        self.engine = QComboBox()
        self.engine.addItem("GoodbyeDPI — tüm sistem (önerilen)", "gdpi")
        self.engine.addItem("ByeDPI — tarayıcılar / proxy kullanan uygulamalar", "byedpi")
        self.preset = QComboBox()
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("Özel argümanlar (boş = ön ayar kullanılır)")
        self.dns = QComboBox()
        for k, v in st.DNS_OPTIONS:
            self.dns.addItem(v, k)
        self.scope = QComboBox()
        self.scope.addItem("Tüm proxy trafiği", "all")
        self.scope.addItem("Yalnızca listedeki alan adları", "list")
        self.hostmode = ToggleRow("Yalnızca listedeki alan adlarına uygula (blacklist)")
        self.voice = ToggleRow("Discord sesli kanal desteği (UDP)")
        self.tune = QComboBox()
        for t, m in (("Saatte bir ve ağ değişince", 60), ("30 dakikada bir ve ağ değişince", 30), ("Kapalı", 0)):
            self.tune.addItem(t, m)
        self.tune_info = label("", "sub", True)
        self.hosts = QPlainTextEdit()
        self.hosts.setFixedHeight(130)
        save_hosts = QPushButton("Listeyi kaydet")
        save_hosts.clicked.connect(lambda: self._set(hosts=self.hosts.toPlainText().strip()))
        scan = QPushButton("Otomatik strateji taraması")
        scan.clicked.connect(ctl.open_scan)
        ban = QPushButton("Mevcut stratejiyi yasakla")
        ban.clicked.connect(ctl.ban_current)
        self.unban = QPushButton()
        self.unban.clicked.connect(lambda: self._set(banned=[]))
        row = FlowLayout()
        for b in (scan, ban, self.unban):
            row.addWidget(b)
        for cb in (self.engine, self.preset, self.dns, self.scope, self.tune):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(10)
            cb.view().setTextElideMode(Qt.ElideNone)
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        for i, (t, w) in enumerate((("Motor", self.engine), ("Strateji", self.preset), ("Özel", self.custom), ("DNS", self.dns),
                                     ("ByeDPI kapsamı", self.scope), ("Otomatik kontrol", self.tune))):
            lb = label(t, "sub")
            lb.setMinimumWidth(lb.sizeHint().width())   # etiket asla kırpılmaz
            g.addWidget(lb, i, 0)
            g.addWidget(w, i, 1)
        root.addWidget(label("DPI aşımı", "h2"))
        root.addWidget(card(g, self.tune_info, row, self.voice, self.hostmode, self.hosts, save_hosts))

        # İstatistik
        self.usage = ToggleRow("Veri sayacı (uygulama başına kullanım)")
        self.monitor = ToggleRow("Uygulama izleme (uç noktalar ve alan adları)")
        clear = QPushButton("İzleme geçmişini sil")
        clear.clicked.connect(self._clear)
        root.addWidget(label("İstatistik ve performans", "h2"))
        root.addWidget(card(self.usage, self.monitor, label("İkisi de kapalıyken izleme hiç çalışmaz; en düşük kaynak kullanımı.", "sub", True), clear))

        # Genel
        self.autostart = ToggleRow("Windows açılınca başlat (yönetici, UAC sormadan)")
        self.minimized = ToggleRow("Simge durumunda başlat")
        self.theme = QComboBox()
        self.theme.addItem("Koyu", "dark")
        self.theme.addItem("Açık", "light")
        tg = QHBoxLayout()
        tg.addWidget(label("Tema", "sub"))
        tg.addWidget(self.theme)
        tg.addStretch()
        root.addWidget(label("Genel", "h2"))
        root.addWidget(card(self.autostart, self.minimized, tg))

        # Güncelleme
        self.auto_update = ToggleRow("Otomatik güncelle")
        self.upd_label = label("", "sub", True)
        self.upd_bar = QProgressBar()
        self.upd_bar.hide()
        chk = QPushButton("Güncellemeleri denetle")
        chk.clicked.connect(lambda: ctl.check_update(manual=True))
        root.addWidget(label("Güncelleme", "h2"))
        root.addWidget(card(label(f"Sürüm {VERSION}", "h2"), self.upd_label, self.upd_bar, self.auto_update, chk))
        root.addWidget(label("YeniKapı • GoodbyeDPI (WinDivert), ByeDPI. GoodbyeDPI-Turkey, SplitWire-Turkey ve SplitCord-Turkey'den esinlenmiştir.", "sub", True))
        root.addStretch()

        self.engine.currentIndexChanged.connect(lambda _: self._set(engine=self.engine.currentData()))
        self.preset.currentIndexChanged.connect(self._preset_changed)
        self.custom.editingFinished.connect(lambda: self._set(custom_args=self.custom.text().strip(), use_custom=bool(self.custom.text().strip())))
        self.dns.currentIndexChanged.connect(lambda _: self._set(dns=self.dns.currentData()))
        self.scope.currentIndexChanged.connect(lambda _: self._set(byedpi_scope=self.scope.currentData()))
        self.voice.toggled.connect(lambda v: self._set(voice_udp=v))
        self.tune.currentIndexChanged.connect(lambda _: self._set(auto_tune_min=self.tune.currentData()))
        self.hostmode.toggled.connect(lambda v: self._set(host_mode="list" if v else "all"))
        self.usage.toggled.connect(lambda v: self._set(usage_stats=v))
        self.monitor.toggled.connect(lambda v: self._set(monitor=v))
        self.autostart.toggled.connect(lambda v: (self._set(autostart=v), ctl.apply_autostart()))
        self.minimized.toggled.connect(lambda v: self._set(start_minimized=v))
        self.theme.currentIndexChanged.connect(lambda _: self._set(theme=self.theme.currentData()))
        self.auto_update.toggled.connect(lambda v: self._set(auto_update=v))
        self.load()

    def show_tune(self, info: str):
        on = self.ctl.store.s.auto_tune_min > 0
        self.tune_info.setText("En hızlı ve sorunsuz strateji bağlantı kesilmeden seçilir (strateji \"Otomatik\" iken). " + (info if on else ""))

    def _set(self, **kw):
        if not self._loading:
            self.ctl.store.update(**kw)

    def _preset_changed(self, _):
        if self._loading:
            return
        key = "gdpi_preset" if self.ctl.store.s.engine == "gdpi" else "byedpi_preset"
        self._set(**{key: self.preset.currentData()})

    def _clear(self):
        if QMessageBox.question(self, "YeniKapı", "Kaydedilen tüm kullanım ve uç nokta verileri silinsin mi?") == QMessageBox.Yes:
            self.ctl.stats.clear()

    def load(self):
        self._loading = True
        s = self.ctl.store.s
        self.engine.setCurrentIndex(self.engine.findData(s.engine))
        self.preset.clear()
        auto = s.gdpi_auto if s.engine == "gdpi" else s.byedpi_auto
        self.preset.addItem("Otomatik (tarama sonucu)" + (f": {auto}" if auto else ""), "auto")
        for name, args in st.presets(s.engine):
            self.preset.addItem(f"{name}  —  {args}", name)
        cur = s.gdpi_preset if s.engine == "gdpi" else s.byedpi_preset
        self.preset.setCurrentIndex(max(0, self.preset.findData(cur)))
        self.custom.setText(s.custom_args if s.use_custom else "")
        self.dns.setCurrentIndex(max(0, self.dns.findData(s.dns)))
        self.scope.setCurrentIndex(max(0, self.scope.findData(s.byedpi_scope)))
        self.scope.setEnabled(s.engine == "byedpi")
        self.voice.setChecked(s.voice_udp)
        self.tune.setCurrentIndex(max(0, self.tune.findData(s.auto_tune_min)))
        self.show_tune(getattr(getattr(self.ctl, "tuner", None), "info", ""))
        self.hostmode.setChecked(s.host_mode == "list")
        self.hostmode.setVisible(s.engine == "gdpi")
        if self.hosts.toPlainText().strip() != s.hosts.strip():
            self.hosts.setPlainText(s.hosts)
        self.unban.setText(f"Yasakları temizle ({len(s.banned)})")
        self.unban.setEnabled(bool(s.banned))
        self.usage.setChecked(s.usage_stats)
        self.monitor.setChecked(s.monitor)
        self.autostart.setChecked(s.autostart)
        self.minimized.setChecked(s.start_minimized)
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.theme)))
        self.auto_update.setChecked(s.auto_update)
        self._loading = False

    def set_update(self, text: str, progress: float | None = None):
        self.upd_label.setText(text)
        self.upd_bar.setVisible(progress is not None)
        if progress is not None:
            self.upd_bar.setValue(int(progress * 100))
