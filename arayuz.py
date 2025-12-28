# arayuz.py  (Smooth Orbit + Zoom)  -- başlık yazıları kaldırıldı
import os
import sys
import math
import requests

from PyQt6.QtWidgets import (
    QMainWindow, QMessageBox, QApplication, QPushButton, QWidget, QGroupBox,
    QVBoxLayout, QHBoxLayout, QLabel, QLineEdit
)
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QTimer

from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.ticker import MaxNLocator, FormatStrFormatter


def latlon_to_local_m(lat_deg, lon_deg, lat0_deg, lon0_deg):
    """Yerel düzlem (metre): x=Doğu, y=Kuzey (basit yaklaşım)"""
    R = 6371000.0
    lat0 = math.radians(lat0_deg)
    x = (math.radians(lon_deg) - math.radians(lon0_deg)) * math.cos(lat0) * R
    y = (math.radians(lat_deg) - math.radians(lat0_deg)) * R
    return x, y


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Uçuş Programı")
        self.setGeometry(520, 200, 1100, 720)

        base_dir = os.path.dirname(os.path.abspath(__file__))
        icon_path = os.path.join(base_dir, "logo.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.ax = None

        # Orbit state
        self._dragging = False
        self._last_xy = None

        self._cur_azim = (-55.0) % 360.0
        self._cur_elev = 22.0
        self._target_azim = self._cur_azim
        self._target_elev = self._cur_elev

        # Smooth anim timer
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._anim_tick)

        # Limits + zoom
        self._xlim0 = (-1, 1)
        self._ylim0 = (-1, 1)
        self._zlim0 = (-1, 1)
        self._zoom = 1.0

        self._ui()

    def _ui(self):
        orta = QWidget()
        self.setCentralWidget(orta)
        ana = QVBoxLayout()
        orta.setLayout(ana)

        ust = QGroupBox("ID Sorgulama")
        ust_l = QHBoxLayout()
        self.lbl = QLabel("Uçuş ID:")
        self.giris = QLineEdit()
        self.btn = QPushButton("Sorgula")
        self.btn.clicked.connect(self.ucus_sorgu)
        ust_l.addWidget(self.lbl)
        ust_l.addWidget(self.giris)
        ust_l.addWidget(self.btn)
        ust.setLayout(ust_l)
        ana.addWidget(ust)

        kontrol = QGroupBox("Kontroller")
        k_l = QHBoxLayout()
        self.btn_reset = QPushButton("Görünümü Sıfırla")
        self.btn_reset.clicked.connect(self.reset_view)
        k_l.addWidget(self.btn_reset)
        kontrol.setLayout(k_l)
        ana.addWidget(kontrol)

        info = QGroupBox("Uçuş Bilgileri")
        info_l = QVBoxLayout()
        self.lblNokta = QLabel("-")
        self.lblBas = QLabel("-")
        self.lblBit = QLabel("-")
        self.lblYol = QLabel("-")
        info_l.addWidget(self.lblNokta)
        info_l.addWidget(self.lblBas)
        info_l.addWidget(self.lblBit)
        info_l.addWidget(self.lblYol)
        info.setLayout(info_l)
        ana.addWidget(info)

        graf = QGroupBox("3B Görüntü")
        graf_l = QVBoxLayout()
        self.figure = Figure()
        self.canvas = FigureCanvas(self.figure)
        graf_l.addWidget(self.canvas)
        graf.setLayout(graf_l)
        ana.addWidget(graf)

        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("motion_notify_event", self._on_move)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)

    def ucus_sorgu(self):
        takim = self.giris.text().strip()
        if not takim:
            QMessageBox.warning(self, "Uyarı", "Lütfen bir takım numarası girin.")
            return

        try:
            r = requests.post(
                "http://127.0.0.1:5000/ucusYolu",
                json={"takim_numarasi": takim},
                timeout=6
            )
        except requests.exceptions.ConnectionError:
            QMessageBox.critical(self, "Bağlantı Hatası", "Flask sunucusu çalışmıyor. (Önce server.py)")
            return
        except requests.exceptions.Timeout:
            QMessageBox.critical(self, "Timeout", "Sunucu cevap vermedi.")
            return

        if r.status_code != 200:
            if r.status_code == 404:
                QMessageBox.warning(self, "Bulunamadı", f"{takim} ID bulunamadı.")
            else:
                QMessageBox.critical(self, "Hata", f"Sunucu hatası: {r.status_code}")
            return

        try:
            data = r.json()
        except Exception:
            QMessageBox.critical(self, "Hata", "Sunucudan geçersiz JSON geldi.")
            return

        koor = data.get("coordinates", [])
        self.draw_3d(koor, takim)

    def draw_3d(self, koor, takim):
        if not koor:
            self.lblNokta.setText("Veri boş.")
            return

        lats = [float(p["x"]) for p in koor]
        lons = [float(p["y"]) for p in koor]
        alts = [float(p["z"]) for p in koor]

        lat0, lon0, alt0 = lats[0], lons[0], alts[0]

        xs, ys, zs = [], [], []
        for lat, lon, alt in zip(lats, lons, alts):
            x, y = latlon_to_local_m(lat, lon, lat0, lon0)
            xs.append(x)
            ys.append(y)
            zs.append(alt - alt0)

        yol = 0.0
        for i in range(1, len(xs)):
            dx = xs[i] - xs[i - 1]
            dy = ys[i] - ys[i - 1]
            dz = zs[i] - zs[i - 1]
            yol += math.sqrt(dx * dx + dy * dy + dz * dz)

        self.lblNokta.setText(f"Nokta Sayısı: {len(xs)}")
        self.lblBas.setText(f"Başlangıç (lat,lon,alt): {lat0:.6f}, {lon0:.6f}, {alt0:.2f}")
        self.lblBit.setText(f"Bitiş (lat,lon,alt): {lats[-1]:.6f}, {lons[-1]:.6f}, {alts[-1]:.2f}")
        self.lblYol.setText(f"Toplam Yol (yaklaşık): {yol:.2f} m")

        x_min, x_max = min(xs), max(xs)
        y_min, y_max = min(ys), max(ys)
        z_min, z_max = min(zs), max(zs)

        xr = max(1e-9, x_max - x_min)
        yr = max(1e-9, y_max - y_min)
        zr = max(1e-9, z_max - z_min)
        xy_span = max(xr, yr)

        z_exag = xy_span / zr
        z_exag = max(0.7, min(2.0, z_exag))
        zs_vis = [z * z_exag for z in zs]

        cx = (x_min + x_max) / 2.0
        cy = (y_min + y_max) / 2.0
        zv_min, zv_max = min(zs_vis), max(zs_vis)
        cz = (zv_min + zv_max) / 2.0

        zr_vis = max(1e-9, zv_max - zv_min)
        max_range = max(xr, yr, zr_vis)
        half = (max_range / 2.0) * 1.30
        if half < 1.0:
            half = 1.0

        self._xlim0 = (cx - half, cx + half)
        self._ylim0 = (cy - half, cy + half)
        self._zlim0 = (cz - half, cz + half)
        self._zoom = 1.0

        self.figure.clear()
        self.ax = self.figure.add_subplot(111, projection="3d")

        try:
            self.ax.set_proj_type("persp")
        except Exception:
            pass

        self.ax.plot(xs, ys, zs_vis, marker="o", markersize=4, linewidth=2.6, label=f"Takım {takim}")
        self.ax.scatter(xs[0], ys[0], zs_vis[0], marker="s", s=90, label="Başlangıç")
        self.ax.scatter(xs[-1], ys[-1], zs_vis[-1], marker="X", s=110, label="Bitiş")

        self.ax.set_xlabel("Doğu (m)")
        self.ax.set_ylabel("Kuzey (m)")
        self.ax.set_zlabel("İrtifa Δ (m)")

        self.ax.xaxis.set_major_locator(MaxNLocator(5))
        self.ax.yaxis.set_major_locator(MaxNLocator(5))
        self.ax.zaxis.set_major_locator(MaxNLocator(5))
        self.ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        self.ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        self.ax.zaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        self.ax.tick_params(labelsize=9)

        try:
            self.ax.set_box_aspect((2 * half, 2 * half, 2 * half))
        except Exception:
            pass

        # View reset
        self._cur_azim = (-55.0) % 360.0
        self._cur_elev = 22.0
        self._target_azim = self._cur_azim
        self._target_elev = self._cur_elev

        self._apply_view(force=True)
        self._apply_zoom_limits()

        self.ax.grid(True)
        self.ax.legend(loc="upper left")

        self.figure.subplots_adjust(left=0.06, right=0.98, bottom=0.06, top=0.98)
        self.canvas.draw()

    # ---------- Orbit ----------
    def _on_press(self, event):
        if self.ax is None or event.inaxes != self.ax:
            return
        if event.button == 1:
            self._dragging = True
            self._last_xy = (event.x, event.y)
            if not self._anim_timer.isActive():
                self._anim_timer.start()

    def _on_release(self, event):
        self._dragging = False
        self._last_xy = None

    def _on_move(self, event):
        if not self._dragging or self.ax is None or self._last_xy is None:
            return
        if event.x is None or event.y is None:
            return

        lx, ly = self._last_xy
        dx = event.x - lx
        dy = event.y - ly
        self._last_xy = (event.x, event.y)

        w, h = self.canvas.get_width_height()
        base = max(1, min(w, h))
        deg_per_px = 220.0 / base

        # sağ/sol invert düzeltilmiş
        self._target_azim -= dx * deg_per_px
        self._target_elev += (-dy) * deg_per_px

        self._target_elev = max(-80.0, min(80.0, self._target_elev))
        self._target_azim = (self._target_azim + 360.0) % 360.0

        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _anim_tick(self):
        if self.ax is None:
            self._anim_timer.stop()
            return

        alpha = 0.22
        diff_az = (self._target_azim - self._cur_azim + 540.0) % 360.0 - 180.0
        self._cur_azim = (self._cur_azim + diff_az * alpha + 360.0) % 360.0

        diff_el = (self._target_elev - self._cur_elev)
        self._cur_elev = self._cur_elev + diff_el * alpha

        self._apply_view(force=False)
        self.canvas.draw_idle()

        if (not self._dragging) and (abs(diff_az) < 0.08) and (abs(diff_el) < 0.08):
            self._anim_timer.stop()

    def _apply_view(self, force=False):
        if self.ax is None:
            return
        self.ax.view_init(elev=float(self._cur_elev), azim=float(self._cur_azim))
        if force:
            self._apply_zoom_limits()

    # ---------- Zoom ----------
    def _on_scroll(self, event):
        if self.ax is None or event.inaxes != self.ax:
            return
        if event.button == "up":
            self._zoom *= 0.90
        elif event.button == "down":
            self._zoom *= 1.10

        self._zoom = max(0.25, min(6.0, self._zoom))
        self._apply_zoom_limits()
        self.canvas.draw_idle()

    def _apply_zoom_limits(self):
        if self.ax is None:
            return

        def scale(lim, z):
            a, b = lim
            c = (a + b) / 2.0
            half = (b - a) / 2.0
            half *= z
            return c - half, c + half

        self.ax.set_xlim(*scale(self._xlim0, self._zoom))
        self.ax.set_ylim(*scale(self._ylim0, self._zoom))
        self.ax.set_zlim(*scale(self._zlim0, self._zoom))

    # ---------- Reset ----------
    def reset_view(self):
        if self.ax is None:
            return
        self._dragging = False
        self._last_xy = None
        self._zoom = 1.0

        self._target_azim = (-55.0) % 360.0
        self._target_elev = 22.0

        if not self._anim_timer.isActive():
            self._anim_timer.start()

        self._apply_zoom_limits()
        self.canvas.draw_idle()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = Window()
    w.show()
    sys.exit(app.exec())
