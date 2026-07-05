import sys
import os
from datetime import datetime
import serial
import serial.tools.list_ports
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QLineEdit, QPushButton, QComboBox, 
                             QGroupBox, QFrame, QGridLayout, QFileDialog, QMessageBox)
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QFont
import pyqtgraph as pg
import pyqtgraph.exporters 

# --- NGÔN NGỮ THIẾT KẾ SÁNG - XANH LỤC (LIGHT EMERALD) ---
LIGHT_EMERALD_STYLE = """
QMainWindow {
    background-color: #F4F6F8;
}
QGroupBox {
    color: #065F46;
    font-weight: bold;
    font-size: 10.5pt;
    font-family: 'Segoe UI', Arial;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    margin-top: 12px;
    padding-top: 12px;
    background-color: #FFFFFF;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 5px;
}
QLabel {
    color: #334155;
    font-family: 'Segoe UI';
    font-size: 9.5pt;
}
QLineEdit {
    background-color: #F8FAFC;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 10pt;
    font-family: 'Consolas', monospace;
}
QLineEdit:focus {
    border: 2px solid #10B981;
    background-color: #FFFFFF;
}
QComboBox {
    background-color: #F8FAFC;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 5px 10px;
    min-height: 25px;
}
QPushButton {
    background-color: #E2E8F0;
    color: #334155;
    border: none;
    border-radius: 6px;
    padding: 8px;
    font-weight: bold;
    font-family: 'Segoe UI';
    font-size: 10pt;
}
QPushButton:hover {
    background-color: #CBD5E1;
}
QPushButton:pressed {
    background-color: #94A3B8;
}
QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
}
"""

class PIDTuner(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Bộ Giám Sát và Tinh Chỉnh PID Động Cơ 775 - Light Emerald Edition")
        self.resize(1150, 780) 
        
        self.ser = None
        self.max_points = 200  
        self.data_target = []
        self.data_current = []
        self.last_ports = [] # Lưu danh sách cổng cũ để so sánh thay đổi
        
        if getattr(sys, 'frozen', False):
            self.default_dir = os.path.dirname(sys.executable)
        else:
            self.default_dir = os.path.dirname(os.path.abspath(__file__))
        self.save_directory = os.path.join(self.default_dir, "PID_Records")
        
        self.initUI()
        
        # Timer 1: Cập nhật dữ liệu từ Serial (Chu kỳ nhanh 10ms)
        self.timer = QTimer()
        self.timer.timeout.connect(self.read_serial)
        
        # BỔ SUNG - Timer 2: Tự động quét cổng COM ngầm (Chu kỳ 1000ms = 1 giây)
        self.port_scanner_timer = QTimer()
        self.port_scanner_timer.timeout.connect(self.auto_refresh_ports)
        self.port_scanner_timer.start(1000)
        
    def initUI(self):
        self.setStyleSheet(LIGHT_EMERALD_STYLE)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(15)
        
        # ==================== 1. KHỐI ĐIỀU KHIỂN BÊN TRÁI ====================
        left_panel = QWidget()
        left_panel.setFixedWidth(280)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)
        
        # Khối kết nối
        conn_box = QGroupBox("Cấu hình kết nối")
        conn_grid = QGridLayout(conn_box)
        conn_grid.setSpacing(10)
        
        self.cb_port = QComboBox()
        self.refresh_ports()
        self.cb_baud = QComboBox()
        self.cb_baud.addItems(["9600", "57600", "115200", "230400"])
        self.cb_baud.setCurrentText("115200")
        
        self.btn_connect = QPushButton("Kết Nối")
        self.btn_connect.setCursor(Qt.PointingHandCursor)
        self.btn_connect.clicked.connect(self.toggle_connection)
        
        conn_grid.addWidget(QLabel("Cổng COM:"), 0, 0)
        conn_grid.addWidget(self.cb_port, 0, 1)
        conn_grid.addWidget(QLabel("Baudrate:"), 1, 0)
        conn_grid.addWidget(self.cb_baud, 1, 1)
        conn_grid.addWidget(self.btn_connect, 2, 0, 1, 2)
        left_layout.addWidget(conn_box)
        
        # Khối cấu hình thư mục lưu ảnh đồ thị
        folder_box = QGroupBox("Thư mục lưu lịch sử")
        folder_grid = QVBoxLayout(folder_box)
        folder_grid.setSpacing(8)
        
        self.txt_folder_path = QLineEdit(self.save_directory)
        self.txt_folder_path.setReadOnly(True)  
        self.txt_folder_path.setStyleSheet("background-color: #F1F5F9; color: #475569; font-size: 8.5pt;")
        
        self.btn_choose_folder = QPushButton("📁 Chọn thư mục lưu...")
        self.btn_choose_folder.setCursor(Qt.PointingHandCursor)
        self.btn_choose_folder.clicked.connect(self.choose_save_folder)
        
        folder_grid.addWidget(self.txt_folder_path)
        folder_grid.addWidget(self.btn_choose_folder)
        left_layout.addWidget(folder_box)
        
        # Khối tham số PID & Tốc độ
        param_box = QGroupBox("Cài đặt Tham số & Tốc độ")
        param_grid = QGridLayout(param_box)
        param_grid.setSpacing(10)
        
        self.txt_target = QLineEdit("16.7")
        self.txt_kp = QLineEdit("0.15")
        self.txt_ki = QLineEdit("0.45")
        self.txt_kd = QLineEdit("0.005")
        
        preset_label = QLabel("Chọn nhanh cấp tốc độ (vòng/giây):")
        
        preset_layout = QGridLayout()
        preset_layout.setSpacing(5)
        speeds = ["5", "10", "15", "20", "25", "30"]
        self.preset_buttons = []
        
        for i, speed in enumerate(speeds):
            btn = QPushButton(speed)
            btn.setFont(QFont("Segoe UI", 9, QFont.Bold))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked, s=speed: self.txt_target.setText(s))
            row = i // 3
            col = i % 3
            preset_layout.addWidget(btn, row, col)
            self.preset_buttons.append(btn)
        
        self.btn_send = QPushButton("Gửi Tham Số")
        self.btn_send.setEnabled(False)
        self.btn_send.setCursor(Qt.PointingHandCursor)
        self.btn_send.clicked.connect(self.send_parameters)
        self.btn_send.setStyleSheet("background-color: #10B981; color: white;") 
        
        self.btn_save_graph = QPushButton("📸 Chụp & Lưu Đồ Thị")
        self.btn_save_graph.setCursor(Qt.PointingHandCursor)
        self.btn_save_graph.clicked.connect(self.quick_save_image)
        self.btn_save_graph.setStyleSheet("background-color: #0284C7; color: white; font-weight: bold;")

        param_grid.addWidget(QLabel("Tốc độ đặt (vòng/giây):"), 0, 0)
        param_grid.addWidget(self.txt_target, 0, 1)
        
        param_grid.addWidget(preset_label, 1, 0, 1, 2)
        param_grid.addLayout(preset_layout, 2, 0, 1, 2)
        
        param_grid.addWidget(QLabel("Hằng số Kp:"), 3, 0)
        param_grid.addWidget(self.txt_kp, 3, 1)
        param_grid.addWidget(QLabel("Hằng số Ki:"), 4, 0)
        param_grid.addWidget(self.txt_ki, 4, 1)
        param_grid.addWidget(QLabel("Hằng số Kd:"), 5, 0)
        param_grid.addWidget(self.txt_kd, 5, 1)
        param_grid.addWidget(self.btn_send, 6, 0, 1, 2)
        param_grid.addWidget(self.btn_save_graph, 7, 0, 1, 2)
        left_layout.addWidget(param_box)
        
        # Nút khẩn cấp
        self.btn_stop = QPushButton("DỪNG KHẨN CẤP")
        self.btn_stop.setEnabled(False)
        self.btn_stop.setMinimumHeight(40)
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setStyleSheet("background-color: #EF4444; color: white; font-size: 10.5pt;")
        self.btn_stop.clicked.connect(self.emergency_stop)
        left_layout.addWidget(self.btn_stop)
        
        left_layout.addStretch()
        main_layout.addWidget(left_panel, 0)
        
        # ==================== 2. KHỐI TRỰC QUAN BÊN PHẢI ====================
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(15)
        
        # --- Khối hiển thị số ---
        dash_widget = QWidget()
        dash_layout = QHBoxLayout(dash_widget)
        dash_layout.setContentsMargins(0, 0, 0, 0)
        dash_layout.setSpacing(15)
        
        self.lbl_num_target = self.create_card_display("MỤC TIÊU (VÒNG/GIÂY)", "#2563EB")  
        self.lbl_num_current = self.create_card_display("PHẢN HỒI (VÒNG/GIÂY)", "#DC2626") 
        self.lbl_num_rpm = self.create_card_display("VÒNG/PHÚT", "#0F766E")
        self.lbl_num_pwm = self.create_card_display("ĐẦU RA (PWM)", "#059669")     
        
        dash_layout.addWidget(self.lbl_num_target)
        dash_layout.addWidget(self.lbl_num_current)
        dash_layout.addWidget(self.lbl_num_rpm)
        dash_layout.addWidget(self.lbl_num_pwm)
        right_layout.addWidget(dash_widget, 0)
        
        # --- Khối Đồ thị Nền sáng ---
        self.graphWidget = pg.PlotWidget()
        self.graphWidget.setBackground('#FFFFFF') 
        self.graphWidget.showGrid(x=True, y=True, alpha=0.4)
        
        styles = {'color': '#475569', 'font-size': '10pt', 'font-family': 'Segoe UI'}
        self.graphWidget.setLabel('left', 'Tốc độ (Vòng / Giây)', **styles)
        self.graphWidget.setLabel('bottom', 'Thời gian (Mẫu)', **styles)
        self.graphWidget.getAxis('left').setPen(pg.mkPen('#94A3B8'))
        self.graphWidget.getAxis('bottom').setPen(pg.mkPen('#94A3B8'))
        
        # KHÓA CỨNG TRỤC TỌA ĐỘ
        self.graphWidget.setXRange(0, self.max_points, padding=0)
        self.graphWidget.setYRange(0, 120, padding=0) 
        self.graphWidget.setMouseEnabled(x=True, y=True) 
        
        self.legend = self.graphWidget.addLegend(offset=(-20, 20), labelTextColor='#334155')
        
        self.curve_target = self.graphWidget.plot(pen=pg.mkPen('#2563EB', width=2.5, style=Qt.DashLine), name="Tốc độ đặt (Target)")
        self.curve_current = self.graphWidget.plot(pen=pg.mkPen('#DC2626', width=2), name="Tốc độ thực tế (Current)")
        
        right_layout.addWidget(self.graphWidget, 1)
        main_layout.addWidget(right_panel, 1)

    def create_card_display(self, title, color):
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
            }
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(15, 10, 15, 10)
        layout.setSpacing(2)
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: #64748B; font-weight: bold; font-size: 8.5pt;")
        lbl_title.setAlignment(Qt.AlignLeft)
        
        lbl_value = QLabel("0.0")
        lbl_value.setFont(QFont("Consolas", 22, QFont.Bold))
        lbl_value.setStyleSheet(f"color: {color}; border: none; background: transparent;")
        lbl_value.setAlignment(Qt.AlignRight)
        
        layout.addWidget(lbl_title)
        layout.addWidget(lbl_value)
        card.lbl_val = lbl_value 
        return card

    def refresh_ports(self):
        """Hàm quét danh sách cổng COM thô"""
        ports = serial.tools.list_ports.comports()
        self.last_ports = [p.device for p in ports]
        self.cb_port.clear()
        for p in ports:
            self.cb_port.addItem(p.device)

    def auto_refresh_ports(self):
        """BỔ SUNG - Cơ chế quét tự động thông minh ngầm mỗi 1 giây"""
        # Nếu đang kết nối cổng COM để chạy động cơ, hoặc người dùng đang bấm mở danh sách xổ xuống, tạm thời không quét để tránh lag viền
        if (self.ser and self.ser.is_open) or self.cb_port.view().isVisible():
            return
            
        current_ports = [p.device for p in serial.tools.list_ports.comports()]
        
        # Nếu danh sách cổng phần cứng có sự thay đổi (rút ra hoặc cắm thêm)
        if current_ports != self.last_ports:
            # Lưu lại vị trí cổng người dùng đang chọn trước đó (để không bị nhảy mất nếu trùng)
            selected_text = self.cb_port.currentText()
            
            self.cb_port.clear()
            self.cb_port.addItems(current_ports)
            
            # Đặt lại vị trí chọn cũ nếu cổng đó vẫn tồn tại
            if selected_text in current_ports:
                self.cb_port.setCurrentText(selected_text)
                
            self.last_ports = current_ports

    def choose_save_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu ảnh đồ thị", self.save_directory)
        if folder:
            self.save_directory = folder
            self.txt_folder_path.setText(folder)

    def toggle_connection(self):
        if self.ser is None or not self.ser.is_open:
            port = self.cb_port.currentText()
            baud = int(self.cb_baud.currentText())
            if not port:
                return # Tránh kết nối khi không có cổng nào được cắm
            try:
                self.ser = serial.Serial(port, baud, timeout=0.1)
                self.btn_connect.setText("Ngắt Kết Nối")
                self.btn_connect.setStyleSheet("background-color: #EA580C; color: white;")
                self.cb_port.setEnabled(False) # Khóa ô chọn cổng khi đang chạy
                self.cb_baud.setEnabled(False)
                self.btn_send.setEnabled(True)
                self.btn_stop.setEnabled(True)
                self.timer.start(10)
            except Exception as e:
                self.ser = None
                self.btn_connect.setText("Kết Nối")
                self.btn_connect.setStyleSheet("")
                self.cb_port.setEnabled(True)
                self.cb_baud.setEnabled(True)
                self.btn_send.setEnabled(False)
                self.btn_stop.setEnabled(False)
                QMessageBox.critical(self, "Lỗi kết nối", f"Không thể mở cổng {port} ở baudrate {baud}.\n\nChi tiết: {e}")
        else:
            self.timer.stop()
            if self.ser and self.ser.is_open:
                self.ser.close()
            self.ser = None
            self.btn_connect.setText("Kết Nối")
            self.btn_connect.setStyleSheet("")
            self.cb_port.setEnabled(True) # Mở khóa lại ô chọn cổng khi ngắt kết nối
            self.cb_baud.setEnabled(True)
            self.btn_send.setEnabled(False)
            self.btn_stop.setEnabled(False)

    def send_parameters(self):
        if self.ser and self.ser.is_open:
            try:
                target_rps = float(self.txt_target.text())
                target_rpm = target_rps * 60.0
                kp = self.txt_kp.text()
                ki = self.txt_ki.text()
                kd = self.txt_kd.text()
                cmd = f"SET,{target_rpm},{kp},{ki},{kd}\n"
                self.ser.write(cmd.encode('utf-8'))
            except Exception as e:
                print(f"Lỗi gửi dữ liệu: {e}")

    def emergency_stop(self):
        self.txt_target.setText("0")
        self.send_parameters()

    def quick_save_image(self):
        try:
            if not os.path.exists(self.save_directory):
                os.makedirs(self.save_directory)
                
            time_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_name = f"PID_Response_{time_str}.png"
            full_path = os.path.join(self.save_directory, file_name)
            
            exporter = pg.exporters.ImageExporter(self.graphWidget.plotItem)
            exporter.parameters()['width'] = 1200 
            exporter.export(full_path)
            
            print(f"Đã lưu đồ thị thành công tại: {full_path}")
        except Exception as e:
            print(f"Lỗi lưu ảnh nhanh: {e}")

    def read_serial(self):
        if self.ser and self.ser.is_open:
            try:
                while self.ser.in_waiting > 0:
                    line = self.ser.readline().decode('utf-8', errors='ignore').strip()
                    if ("Target_RPM:" in line and "Current_RPM:" in line) or ("Target_RPS:" in line and "Current_RPS:" in line):
                        parts = line.split(',')
                        if len(parts) >= 3:
                            target_val = float(parts[0].split(':')[1])
                            current_val = float(parts[1].split(':')[1])
                            pwm_val = float(parts[2].split(':')[1])
                        else:
                            return

                        if "Target_RPS:" in line and "Current_RPS:" in line:
                            target_rps = target_val
                            current_rps = current_val
                            target_rpm = target_rps * 60.0
                            current_rpm = current_rps * 60.0
                        else:
                            target_rps = target_val / 60.0
                            current_rps = current_val / 60.0
                            target_rpm = target_val
                            current_rpm = current_val
                        
                        self.lbl_num_target.lbl_val.setText(f"{target_rps:.2f}")
                        self.lbl_num_current.lbl_val.setText(f"{current_rps:.2f}")
                        self.lbl_num_rpm.lbl_val.setText(f"{current_rpm:.1f}")
                        self.lbl_num_pwm.lbl_val.setText(f"{int(pwm_val)}")
                        
                        self.data_target.append(target_rps)
                        self.data_current.append(current_rps)
                        
                        if len(self.data_target) > self.max_points:
                            self.data_target.pop(0)
                            self.data_current.pop(0)
                            
                        self.curve_target.setData(self.data_target)
                        self.curve_current.setData(self.data_current)
            except Exception as e:
                # BỔ SUNG: Xử lý an toàn nếu đang chạy mà người dùng đột ngột rút cáp USB ra
                print(f"Mất kết nối phần cứng đột ngột: {e}")
                self.toggle_connection()

    def closeEvent(self, event):
        self.timer.stop()
        self.port_scanner_timer.stop()
        if self.ser and self.ser.is_open:
            self.ser.close()
        event.accept()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    ex = PIDTuner()
    ex.show()
    sys.exit(app.exec_())