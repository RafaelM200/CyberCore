import sys
import os
import time
import platform
import shutil
import subprocess
import json
import csv
import re
from pathlib import Path
from datetime import datetime
from collections import deque

import psutil

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QTabWidget, QProgressBar, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QMessageBox, QGroupBox, QFormLayout,
    QComboBox, QTextEdit
)

CYAN = "#00eaff"
PINK = "#ff3cac"
BG = "#090d16"
PANEL = "#111927"
TEXT = "#e5f4ff"


def run_command(args, timeout=15):
    """Executa um comando sem shell e devolve o resultado."""
    try:
        result = subprocess.run(
            args, capture_output=True, text=True,
            timeout=timeout, check=False
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


class HistoryGraph(QWidget):
    """Gráfico simples, sem dependências externas."""
    def __init__(self, title, color, parent=None):
        super().__init__(parent)
        self.title = title
        self.color = color
        self.values = deque(maxlen=90)
        self.setMinimumHeight(150)

    def add_value(self, value):
        self.values.append(max(0, min(100, float(value))))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)

        area = self.rect().adjusted(12, 30, -12, -18)
        painter.setPen(QPen(Qt.GlobalColor.darkGray, 1))
        for n in range(5):
            y = area.top() + n * area.height() / 4
            painter.drawLine(area.left(), int(y), area.right(), int(y))

        painter.setPen(QPen(Qt.GlobalColor.white))
        painter.drawText(12, 20, self.title)

        if not self.values or area.width() <= 0 or area.height() <= 0:
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter,
                             "A recolher dados...")
            return

        points = list(self.values)
        painter.setPen(QPen(Qt.GlobalColor.white, 1))
        painter.drawText(area.left(), area.bottom() + 15,
                         f"{min(points):.0f}%")
        painter.drawText(area.right() - 35, area.bottom() + 15,
                         f"{max(points):.0f}%")

        pen_color = self.palette().color(self.palette().ColorRole.WindowText)
        from PySide6.QtGui import QColor
        pen = QPen(QColor(self.color), 2)
        painter.setPen(pen)

        if len(points) == 1:
            x = area.left()
            y = area.bottom() - points[0] / 100 * area.height()
            painter.drawPoint(int(x), int(y))
        else:
            for i in range(1, len(points)):
                x1 = area.left() + (i - 1) * area.width() / (len(points) - 1)
                x2 = area.left() + i * area.width() / (len(points) - 1)
                y1 = area.bottom() - points[i - 1] / 100 * area.height()
                y2 = area.bottom() - points[i] / 100 * area.height()
                painter.drawLine(int(x1), int(y1), int(x2), int(y2))


class TemperatureGraph(QWidget):
    def __init__(self, title, color, parent=None):
        super().__init__(parent)
        self.title = title
        self.color = color
        self.values = deque(maxlen=180)
        self.setMinimumHeight(170)

    def add_value(self, value):
        if value is not None:
            self.values.append(float(value))
            self.update()

    def paintEvent(self, event):
        from PySide6.QtGui import QColor
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = self.rect().adjusted(45, 32, -15, -25)

        painter.setPen(QPen(Qt.GlobalColor.darkGray, 1))
        for n in range(5):
            y = area.top() + n * area.height() / 4
            painter.drawLine(area.left(), int(y), area.right(), int(y))

        painter.setPen(QPen(QColor(self.color), 1))
        painter.drawText(12, 20, self.title)

        if not self.values or area.height() <= 0 or area.width() <= 0:
            painter.setPen(QPen(Qt.GlobalColor.white))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter,
                             "A aguardar leituras...")
            return

        low = min(0.0, min(self.values) - 5)
        high = max(100.0, max(self.values) + 5)
        span = max(1.0, high - low)

        painter.setPen(QPen(Qt.GlobalColor.white))
        painter.drawText(3, area.top() + 5, f"{high:.0f}°")
        painter.drawText(3, area.bottom(), f"{low:.0f}°")

        points = list(self.values)
        pen = QPen(QColor(self.color), 2)
        painter.setPen(pen)

        for i in range(1, len(points)):
            x1 = area.left() + (i - 1) * area.width() / max(1, len(points) - 1)
            x2 = area.left() + i * area.width() / max(1, len(points) - 1)
            y1 = area.bottom() - (points[i - 1] - low) / span * area.height()
            y2 = area.bottom() - (points[i] - low) / span * area.height()
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))

        painter.setPen(QPen(Qt.GlobalColor.white))
        painter.drawText(area.left(), area.bottom() + 18,
                         f"Atual: {points[-1]:.1f} °C")


class CyberCore(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CYBERCORE // SYSTEM CONTROL")
        self.resize(1120, 800)
        self.setMinimumSize(850, 600)

        self.last_net = psutil.net_io_counters()
        self.last_net_time = time.monotonic()
        self.last_rx = 0
        self.last_tx = 0
        self.cpu_history = deque(maxlen=90)
        self.ram_history = deque(maxlen=90)

        self.thermal_csv = Path.home() / "CyberCore" / "thermal_history.csv"
        self.last_sensor_values = {}
        self.last_fan_rpm = None
        self.last_alert = {}

        central = QWidget()
        self.setCentralWidget(central)
        main = QVBoxLayout(central)
        main.setContentsMargins(22, 18, 22, 18)
        main.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("CYBERCORE")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel("ARCH LINUX // SYSTEM CONTROL"))

        from PySide6.QtWidgets import QMenu
        self.power_button = QPushButton("⏻")
        self.power_button.setToolTip("Energia: desligar, reiniciar ou suspender")
        self.power_button.setFixedSize(42, 34)
        self.power_button.setStyleSheet("""
            QPushButton {
                color: #ff3cac;
                background: #111827;
                border: 1px solid #ff3cac;
                border-radius: 6px;
                font-size: 22px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #251329;
            }
        """)

        power_menu = QMenu(self)
        power_menu.addAction(
            "Desligar", lambda: self.execute_power_action("poweroff")
        )
        power_menu.addAction(
            "Reiniciar", lambda: self.execute_power_action("reboot")
        )
        power_menu.addAction(
            "Suspender", lambda: self.execute_power_action("suspend")
        )
        self.power_button.setMenu(power_menu)
        header.addWidget(self.power_button)
        main.addLayout(header)

        self.status = QLabel("SYSTEM ONLINE")
        self.status.setObjectName("status")
        main.addWidget(self.status)

        self.tabs = QTabWidget()
        main.addWidget(self.tabs)

        self.make_overview_tab()
        self.make_graphs_tab()
        self.make_hardware_tab()
        self.make_network_tab()
        self.make_process_tab()
        self.make_updates_tab()
        self.make_services_tab()
        self.make_thermals_tab()

        self.setStyleSheet("""
            QWidget {
                background: #090d16;
                color: #e5f4ff;
                font-family: 'Noto Sans', sans-serif;
                font-size: 12px;
            }
            QLabel#title {
                color: #00eaff;
                font-size: 29px;
                font-weight: bold;
            }
            QLabel#status { color: #00eaff; }
            QGroupBox {
                border: 1px solid #24364b;
                border-radius: 8px;
                margin-top: 12px;
                padding: 12px;
                font-weight: bold;
                color: #00eaff;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; }
            QTabWidget::pane {
                border: 1px solid #00eaff;
                border-radius: 7px;
            }
            QTabBar::tab {
                background: #111927;
                padding: 10px 13px;
                margin-right: 3px;
            }
            QTabBar::tab:selected {
                color: #00eaff;
                border-bottom: 2px solid #ff3cac;
            }
            QProgressBar {
                border: 1px solid #24364b;
                border-radius: 5px;
                height: 21px;
                text-align: center;
                background: #111927;
            }
            QProgressBar::chunk {
                background: #00eaff;
                border-radius: 4px;
            }
            QPushButton, QComboBox {
                background: #111927;
                border: 1px solid #00eaff;
                border-radius: 5px;
                padding: 8px;
            }
            QPushButton:hover {
                color: #ff3cac;
                border-color: #ff3cac;
            }
            QTableWidget, QTextEdit {
                background: #0d1420;
                gridline-color: #24364b;
                selection-background-color: #193747;
            }
            QHeaderView::section {
                background: #111927;
                color: #00eaff;
                padding: 7px;
                border: none;
            }
        """)

        psutil.cpu_percent(interval=None)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_live_data)
        self.timer.start(1000)

        self.update_live_data()
        self.refresh_processes()
        self.refresh_services()
        self.refresh_updates()

    def make_overview_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.cpu_bar = self.add_metric(layout, "CPU")
        self.ram_bar = self.add_metric(layout, "RAM")
        self.disk_bar = self.add_metric(layout, "DISCO /")
        self.overview_info = QLabel()
        self.overview_info.setObjectName("info")
        layout.addWidget(self.overview_info)
        layout.addStretch()
        self.tabs.addTab(tab, "OVERVIEW")

    def add_metric(self, layout, name):
        label = QLabel(name)
        label.setStyleSheet("color:#00eaff;font-weight:bold;margin-top:8px")
        layout.addWidget(label)
        bar = QProgressBar()
        bar.setRange(0, 100)
        layout.addWidget(bar)
        return bar

    def make_graphs_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.cpu_graph = HistoryGraph("CPU USAGE — LAST 90 SAMPLES", CYAN)
        self.ram_graph = HistoryGraph("RAM USAGE — LAST 90 SAMPLES", PINK)
        layout.addWidget(self.cpu_graph)
        layout.addWidget(self.ram_graph)
        self.tabs.addTab(tab, "HISTORY")

    def make_hardware_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.hardware_info = QTextEdit()
        self.hardware_info.setReadOnly(True)
        layout.addWidget(self.hardware_info)
        button = QPushButton("REFRESH HARDWARE")
        button.clicked.connect(self.refresh_hardware)
        layout.addWidget(button)
        self.tabs.addTab(tab, "HARDWARE")
        self.refresh_hardware()

    def refresh_hardware(self):
        mem = psutil.virtual_memory()
        freq = psutil.cpu_freq()
        lines = [
            f"HOST: {platform.node()}",
            f"OS: {platform.platform()}",
            f"KERNEL: {platform.release()}",
            f"ARCHITECTURE: {platform.machine()}",
            f"PYTHON: {platform.python_version()}",
            f"CPU CORES: {psutil.cpu_count(logical=False)} physical / "
            f"{psutil.cpu_count()} logical",
            f"CPU FREQUENCY: {freq.current:.0f} MHz" if freq else
            "CPU FREQUENCY: unavailable",
            f"RAM TOTAL: {mem.total / 1024**3:.2f} GiB",
            "",
            "TEMPERATURE SENSORS"
        ]

        try:
            sensors = psutil.sensors_temperatures()
            found = False
            for name, readings in sensors.items():
                for reading in readings:
                    if reading.current is not None:
                        label = reading.label or name
                        lines.append(f"{label}: {reading.current:.1f} °C")
                        found = True
            if not found:
                lines.append("No temperature readings exposed by the system.")
        except (AttributeError, OSError):
            lines.append("Temperature sensors are unavailable on this system.")

        lines += [
            "",
            "Temperature availability depends on hardware, kernel drivers "
            "and sensor permissions."
        ]
        self.hardware_info.setPlainText("\n".join(lines))

    def make_network_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.network_info = QLabel()
        self.network_info.setObjectName("info")
        layout.addWidget(self.network_info)

        self.interfaces = QTableWidget(0, 4)
        self.interfaces.setHorizontalHeaderLabels(
            ["INTERFACE", "STATE", "SPEED", "ADDRESS"]
        )
        self.interfaces.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self.interfaces)
        self.tabs.addTab(tab, "NETWORK")

    def refresh_network(self, rx_speed, tx_speed):
        counters = psutil.net_io_counters(pernic=True)
        addresses = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        self.network_info.setText(
            f"DOWNLOAD: {self.format_rate(rx_speed)}\n"
            f"UPLOAD: {self.format_rate(tx_speed)}"
        )
        self.interfaces.setRowCount(len(counters))

        for row, (name, counter) in enumerate(counters.items()):
            stat = stats.get(name)
            state = "UP" if stat and stat.isup else "DOWN"
            speed = f"{stat.speed} Mbps" if stat and stat.speed else "—"
            ip = "—"
            for addr in addresses.get(name, []):
                if addr.family == __import__("socket").AF_INET:
                    ip = addr.address
                    break
            for col, value in enumerate([name, state, speed, ip]):
                self.interfaces.setItem(row, col, QTableWidgetItem(str(value)))

    @staticmethod
    def format_rate(value):
        units = ["B/s", "KB/s", "MB/s", "GB/s"]
        value = float(value)
        for unit in units:
            if value < 1024 or unit == units[-1]:
                return f"{value:.1f} {unit}"
            value /= 1024

    def make_process_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        refresh = QPushButton("REFRESH")
        refresh.clicked.connect(self.refresh_processes)
        kill = QPushButton("TERMINATE SELECTED")
        kill.clicked.connect(self.terminate_process)
        row.addWidget(refresh)
        row.addWidget(kill)
        layout.addLayout(row)

        self.process_table = QTableWidget(0, 5)
        self.process_table.setHorizontalHeaderLabels(
            ["PID", "PROCESS", "USER", "CPU %", "RAM %"]
        )
        self.process_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self.process_table)
        self.tabs.addTab(tab, "PROCESSES")

    def refresh_processes(self):
        entries = []
        for proc in psutil.process_iter(
            ["pid", "name", "username", "memory_percent"]
        ):
            try:
                entries.append((
                    proc.info["pid"], proc.info["name"] or "?",
                    proc.info["username"] or "?",
                    proc.cpu_percent(),
                    proc.info["memory_percent"] or 0
                ))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        entries.sort(key=lambda item: item[4], reverse=True)
        self.process_table.setRowCount(min(100, len(entries)))
        for row, entry in enumerate(entries[:100]):
            for col, value in enumerate(entry):
                text = f"{value:.1f}" if isinstance(value, float) else str(value)
                self.process_table.setItem(row, col, QTableWidgetItem(text))

    def terminate_process(self):
        row = self.process_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "CyberCore", "Select a process first.")
            return

        pid_item = self.process_table.item(row, 0)
        name_item = self.process_table.item(row, 1)
        if not pid_item or not name_item:
            return

        pid = int(pid_item.text())
        name = name_item.text()

        if pid == os.getpid() or pid == 1:
            QMessageBox.warning(self, "Blocked", "This process cannot be terminated here.")
            return

        answer = QMessageBox.question(
            self, "Confirm termination",
            f"Terminate {name} (PID {pid})?\nUnsaved work in that process may be lost.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            proc = psutil.Process(pid)
            proc.terminate()
            QMessageBox.information(self, "CyberCore", f"Termination requested for PID {pid}.")
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            QMessageBox.warning(self, "Could not terminate", str(exc))
        self.refresh_processes()

    def make_updates_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        note = QLabel(
            "This checks available package updates only. It does not install them."
        )
        layout.addWidget(note)
        button = QPushButton("CHECK UPDATES (pacman -Qu)")
        button.clicked.connect(self.refresh_updates)
        layout.addWidget(button)
        self.updates_output = QTextEdit()
        self.updates_output.setReadOnly(True)
        layout.addWidget(self.updates_output)
        self.tabs.addTab(tab, "UPDATES")

    def refresh_updates(self):
        if not shutil.which("pacman"):
            self.updates_output.setPlainText("pacman was not found.")
            return
        code, out, err = run_command(["pacman", "-Qu"], timeout=30)
        if code == 0:
            self.updates_output.setPlainText(
                out if out else "No available updates reported by pacman."
            )
        else:
            self.updates_output.setPlainText(
                f"Could not check updates.\n{err or out}\n"
                "The local package database may need a normal system update."
            )

    def make_services_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel(
            "System services: starting/stopping may require administrator authorization."
        ))

        row = QHBoxLayout()
        refresh = QPushButton("REFRESH SERVICES")
        refresh.clicked.connect(self.refresh_services)
        start = QPushButton("START SELECTED")
        start.clicked.connect(lambda: self.change_service("start"))
        stop = QPushButton("STOP SELECTED")
        stop.clicked.connect(lambda: self.change_service("stop"))
        row.addWidget(refresh)
        row.addWidget(start)
        row.addWidget(stop)
        layout.addLayout(row)

        self.services_table = QTableWidget(0, 3)
        self.services_table.setHorizontalHeaderLabels(
            ["SERVICE", "LOAD", "ACTIVE"]
        )
        self.services_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self.services_table)

        self.service_output = QLabel("No service selected.")
        self.service_output.setWordWrap(True)
        layout.addWidget(self.service_output)
        self.tabs.addTab(tab, "SERVICES")

    def refresh_services(self):
        code, out, err = run_command([
            "systemctl", "list-units", "--type=service", "--all",
            "--no-legend", "--no-pager"
        ], timeout=20)
        if code != 0:
            self.service_output.setText(err or out or "Could not list services.")
            return

        rows = []
        for line in out.splitlines():
            parts = line.split(None, 4)
            if len(parts) >= 4:
                rows.append((parts[0], parts[1], parts[3]))

        self.services_table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for col, value in enumerate(values):
                self.services_table.setItem(row, col, QTableWidgetItem(value))

    def change_service(self, action):
        row = self.services_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "CyberCore", "Select a service first.")
            return

        item = self.services_table.item(row, 0)
        if not item:
            return
        service = item.text()

        answer = QMessageBox.question(
            self, "Confirm service action",
            f"Run systemctl {action} {service}?\n"
            "Stopping a system service can interrupt applications or networking.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        code, out, err = run_command(
            ["systemctl", action, service], timeout=20
        )
        if code == 0:
            self.service_output.setText(f"{action} requested for {service}.")
            QTimer.singleShot(1000, self.refresh_services)
        else:
            self.service_output.setText(
                f"Could not {action} {service}.\n"
                f"{err or out}\n"
                "Permission may be required. This app does not request root access."
            )


    def make_thermals_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        self.thermal_status = QLabel("A iniciar leitura dos sensores...")
        self.thermal_status.setWordWrap(True)
        layout.addWidget(self.thermal_status)

        self.cpu_temp_graph = TemperatureGraph("CPU PACKAGE", CYAN)
        self.ssd_temp_graph = TemperatureGraph("SSD NVMe", PINK)
        layout.addWidget(self.cpu_temp_graph)
        layout.addWidget(self.ssd_temp_graph)

        self.thermal_info = QTextEdit()
        self.thermal_info.setReadOnly(True)
        self.thermal_info.setMaximumHeight(160)
        layout.addWidget(self.thermal_info)

        row = QHBoxLayout()
        refresh = QPushButton("LER SENSORES")
        refresh.clicked.connect(self.refresh_thermals)
        row.addWidget(refresh)

        open_history = QPushButton("ABRIR HISTÓRICO CSV")
        open_history.clicked.connect(self.open_thermal_history)
        row.addWidget(open_history)
        layout.addLayout(row)

        self.tabs.addTab(tab, "THERMALS")

        self.thermal_csv.parent.mkdir(parents=True, exist_ok=True)
        if not self.thermal_csv.exists():
            with self.thermal_csv.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(
                    ["timestamp", "sensor", "temperature_c", "fan_rpm"]
                )

        self.refresh_thermals()

    def refresh_thermals(self):
        values = {}
        fan_rpm = None
        lines = ["TEMPERATURE SENSORS", ""]

        try:
            sensors = psutil.sensors_temperatures()
            for chip, readings in sensors.items():
                for reading in readings:
                    if reading.current is None:
                        continue
                    label = reading.label or chip
                    key = f"{chip} / {label}"
                    value = float(reading.current)
                    values[key] = value
                    lines.append(f"{key}: {value:.1f} °C")
        except (AttributeError, OSError) as exc:
            lines.append(f"Não foi possível ler temperaturas: {exc}")

        # Encontrar o pacote do CPU e a temperatura composta do NVMe
        cpu_temp = None
        ssd_temp = None

        for key, value in values.items():
            low = key.lower()
            if cpu_temp is None and (
                "package id 0" in low or "package" in low
            ):
                cpu_temp = value
            if ssd_temp is None and (
                "nvme" in low and "composite" in low
            ):
                ssd_temp = value

        # Fallback para nomes de sensores que variem entre sistemas
        if cpu_temp is None:
            for key, value in values.items():
                if "coretemp" in key.lower():
                    cpu_temp = value
                    break

        # A ventoinha nem sempre é exposta pelo psutil
        if shutil.which("sensors"):
            code, out, err = run_command(["sensors"], timeout=5)
            if code == 0:
                match = re.search(
                    r"(?im)^\s*cpu_fan:\s*([0-9]+)\s*RPM", out
                )
                if match:
                    fan_rpm = int(match.group(1))

        self.last_sensor_values = values
        self.last_fan_rpm = fan_rpm

        if cpu_temp is not None:
            self.cpu_temp_graph.add_value(cpu_temp)
        if ssd_temp is not None:
            self.ssd_temp_graph.add_value(ssd_temp)

        lines += ["", "VENTOINHA"]
        lines.append(
            f"CPU fan: {fan_rpm} RPM" if fan_rpm is not None
            else "RPM da ventoinha não disponível"
        )

        self.thermal_info.setPlainText("\n".join(lines))

        alerts = []
        if cpu_temp is not None and cpu_temp >= 90:
            alerts.append(f"CPU muito quente: {cpu_temp:.1f} °C")
        if ssd_temp is not None and ssd_temp >= 80:
            alerts.append(f"SSD muito quente: {ssd_temp:.1f} °C")

        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        if ram.percent >= 90:
            alerts.append(f"RAM muito ocupada: {ram.percent:.0f}%")
        if disk.percent >= 90:
            alerts.append(f"Disco quase cheio: {disk.percent:.0f}%")

        if alerts:
            self.thermal_status.setText("⚠ ALERTA  //  " + "  |  ".join(alerts))
            self.thermal_status.setStyleSheet("color:#ff3cac;font-weight:bold")
        else:
            self.thermal_status.setText(
                "SENSORES ONLINE  //  "
                + (f"CPU {cpu_temp:.1f} °C" if cpu_temp is not None
                   else "Temperatura do CPU indisponível")
            )
            self.thermal_status.setStyleSheet("color:#00eaff")

        # Guardar medições reais para consulta posterior
        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        try:
            with self.thermal_csv.open(
                "a", newline="", encoding="utf-8"
            ) as f:
                writer = csv.writer(f)
                for key, value in values.items():
                    writer.writerow([timestamp, key, value, fan_rpm or ""])
        except OSError as exc:
            self.thermal_status.setText(
                f"Não foi possível guardar o histórico: {exc}"
            )

    def open_thermal_history(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.thermal_csv))
        )


    def execute_power_action(self, action):
        import shutil
        import subprocess
        from PySide6.QtWidgets import QMessageBox

        labels = {
            "poweroff": "desligar o computador",
            "reboot": "reiniciar o computador",
            "suspend": "suspender o computador",
        }
        if action not in labels:
            return

        answer = QMessageBox.question(
            self,
            "Confirmar ação",
            f"Queres realmente {labels[action]}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        if not shutil.which("systemctl"):
            QMessageBox.warning(self, "Erro", "Não foi encontrado systemctl.")
            return

        try:
            result = subprocess.run(
                ["systemctl", action],
                capture_output=True, text=True, timeout=10
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            QMessageBox.warning(self, "Erro", str(exc))
            return

        if result.returncode != 0:
            message = result.stderr.strip() or result.stdout.strip()
            QMessageBox.warning(
                self, "Ação não executada",
                message or "O sistema recusou a operação."
            )

    def make_power_tab(self):
        from PySide6.QtWidgets import QMessageBox, QFrame

        tab = QWidget()
        layout = QVBoxLayout(tab)

        title = QLabel("POWER // SYSTEM CONTROL")
        title.setStyleSheet(
            "font-size:22px; font-weight:bold; color:#00eaff;"
        )
        layout.addWidget(title)

        description = QLabel(
            "Escolhe uma ação para o teu computador. "
            "Será pedida confirmação antes de continuar."
        )
        description.setWordWrap(True)
        layout.addWidget(description)

        def power_button(text, color, action, explanation):
            card = QFrame()
            card_layout = QVBoxLayout(card)

            button = QPushButton(text)
            button.setMinimumHeight(55)
            button.setStyleSheet(
                f"font-size:16px; font-weight:bold; color:{color};"
            )
            detail = QLabel(explanation)
            detail.setWordWrap(True)

            def confirm_action():
                answer = QMessageBox.question(
                    self,
                    "Confirmar ação",
                    f"Queres realmente {action} o computador?",
                    QMessageBox.StandardButton.Yes
                    | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return

                import shutil
                import subprocess

                if not shutil.which("systemctl"):
                    QMessageBox.warning(
                        self, "Erro",
                        "Não foi encontrado o comando systemctl."
                    )
                    return

                result = subprocess.run(
                    ["systemctl", action],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result.returncode != 0:
                    message = result.stderr.strip() or result.stdout.strip()
                    QMessageBox.warning(
                        self,
                        "Ação não executada",
                        message or "O sistema recusou a operação."
                    )

            button.clicked.connect(confirm_action)
            card_layout.addWidget(button)
            card_layout.addWidget(detail)
            layout.addWidget(card)

        power_button(
            "⏻  DESLIGAR",
            "#ff3cac",
            "poweroff",
            "Fecha a sessão e desliga o computador."
        )
        power_button(
            "↻  REINICIAR",
            "#ffb347",
            "reboot",
            "Fecha a sessão e reinicia o computador."
        )
        power_button(
            "☾  SUSPENDER",
            "#00eaff",
            "suspend",
            "Coloca o computador em suspensão."
        )

        layout.addStretch()
        self.tabs.addTab(tab, "POWER")

    def update_live_data(self):
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        for bar, value in [
            (self.cpu_bar, cpu), (self.ram_bar, ram.percent),
            (self.disk_bar, disk.percent)
        ]:
            bar.setValue(round(value))
            bar.setFormat(f"{value:.1f}%")

        self.cpu_graph.add_value(cpu)
        self.ram_graph.add_value(ram.percent)

        self.overview_info.setText(
            f"HOST: {platform.node()}\n"
            f"OS: {platform.system()} {platform.release()}\n"
            f"CPU CORES: {psutil.cpu_count(logical=False)} physical / "
            f"{psutil.cpu_count()} logical\n"
            f"RAM: {ram.used / 1024**3:.2f} / "
            f"{ram.total / 1024**3:.2f} GiB\n"
            f"ROOT DISK: {disk.free / 1024**3:.1f} GiB free of "
            f"{disk.total / 1024**3:.1f} GiB"
        )

        now = time.monotonic()
        counters = psutil.net_io_counters()
        elapsed = max(now - self.last_net_time, 0.001)
        rx_speed = (counters.bytes_recv - self.last_net.bytes_recv) / elapsed
        tx_speed = (counters.bytes_sent - self.last_net.bytes_sent) / elapsed
        self.last_net = counters
        self.last_net_time = now
        self.refresh_network(rx_speed, tx_speed)

        if not hasattr(self, "_thermal_tick"):
            self._thermal_tick = 0
        self._thermal_tick += 1
        if self._thermal_tick >= 5:
            self._thermal_tick = 0
            self.refresh_thermals()

        self.status.setText(
            f"SYSTEM ONLINE  //  CPU {cpu:.0f}%  //  RAM {ram.percent:.0f}%"
        )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = CyberCore()
    window.show()
    sys.exit(app.exec())
