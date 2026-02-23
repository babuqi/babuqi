"""基于 PyQt6 的车联网资源分配仿真平台（初步设计版）。

功能范围（当前版本）：
1. 登录欢迎界面（含账号密码输入 + MySQL 身份验证）。
2. 主界面结构：
   - 场景配置
   - 环境监测（地图/干扰图、车辆状态、实时性能监测）
3. 预留后续强化学习仿真脚本与可视化脚本的 TODO 接口。

运行前说明：
- 需要安装 PyQt6 和 mysql-connector-python。
- 请先准备 MySQL 数据库并创建 users 表（可使用 initialize_user_table 自动创建）。
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

try:
    import mysql.connector
    from mysql.connector import Error as MySQLError
except Exception:  # noqa: BLE001
    mysql = None
    MySQLError = Exception


@dataclass
class MySQLConfig:
    host: str = os.getenv("SIM_MYSQL_HOST", "127.0.0.1")
    port: int = int(os.getenv("SIM_MYSQL_PORT", "3306"))
    user: str = os.getenv("SIM_MYSQL_USER", "root")
    password: str = os.getenv("SIM_MYSQL_PASSWORD", "root")
    database: str = os.getenv("SIM_MYSQL_DB", "v2x_sim")


class AuthService:
    """用户身份验证服务（MySQL）"""

    def __init__(self, config: MySQLConfig):
        self.config = config

    def _connect(self):
        if mysql is None:
            raise RuntimeError("mysql-connector-python 未安装，请先执行: pip install mysql-connector-python")
        return mysql.connector.connect(
            host=self.config.host,
            port=self.config.port,
            user=self.config.user,
            password=self.config.password,
            database=self.config.database,
        )

    def initialize_user_table(self) -> None:
        """初始化用户表示例，便于本地开发调试。"""
        with self._connect() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(64) UNIQUE NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        role VARCHAR(32) DEFAULT 'user',
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    );
                    """
                )
                cursor.execute(
                    """
                    INSERT IGNORE INTO users(username, password_hash, role)
                    VALUES ('admin', 'admin123', 'admin');
                    """
                )
            conn.commit()

    def verify_user(self, username: str, password: str) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id FROM users WHERE username=%s AND password_hash=%s LIMIT 1",
                    (username, password),
                )
                row = cursor.fetchone()
                return row is not None


class LoginWindow(QMainWindow):
    def __init__(self, auth_service: AuthService):
        super().__init__()
        self.auth_service = auth_service
        self.setWindowTitle("欢迎进入车联网资源分配仿真系统")
        self.resize(860, 520)

        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)

        left = QVBoxLayout()
        image_label = QLabel("\n车联网资源分配仿真系统\n")
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image_label.setStyleSheet("font-size: 22px; font-weight: 600; color: #2d3e50;")

        # 简约占位图（后续可替换为真实图片）
        placeholder = QLabel()
        px = QPixmap(360, 260)
        px.fill(Qt.GlobalColor.lightGray)
        placeholder.setPixmap(px)
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.setToolTip("TODO: 替换为品牌欢迎图片")

        left.addWidget(image_label)
        left.addWidget(placeholder)

        right_group = QGroupBox("账号登录")
        right_layout = QFormLayout(right_group)
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("请输入账号")
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("请输入密码")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)

        login_btn = QPushButton("登录")
        quit_btn = QPushButton("退出")
        login_btn.clicked.connect(self.handle_login)
        quit_btn.clicked.connect(self.close)

        btn_layout = QHBoxLayout()
        btn_layout.addWidget(login_btn)
        btn_layout.addWidget(quit_btn)

        right_layout.addRow("账号:", self.username_edit)
        right_layout.addRow("密码:", self.password_edit)
        right_layout.addRow(btn_layout)

        root_layout.addLayout(left, stretch=3)
        root_layout.addWidget(right_group, stretch=2)

    def handle_login(self) -> None:
        username = self.username_edit.text().strip()
        password = self.password_edit.text().strip()
        if not username or not password:
            QMessageBox.warning(self, "提示", "请填写账号和密码。")
            return
        try:
            ok = self.auth_service.verify_user(username, password)
        except (RuntimeError, MySQLError) as exc:
            QMessageBox.critical(self, "数据库连接失败", f"无法完成登录验证：\n{exc}")
            return

        if not ok:
            QMessageBox.warning(self, "登录失败", "账号或密码错误。")
            return

        self.main_window = MainWindow(current_user=username)
        self.main_window.show()
        self.close()


class ScenarioConfigTab(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)

        self.table = QTableWidget(8, 2)
        self.table.setHorizontalHeaderLabels(["参数", "值"])
        fields = [
            ("道路长度(m)", "1000"),
            ("道路宽度(m)", "200"),
            ("车辆数量", "20"),
            ("时间步长(s)", "0.1"),
            ("最大速度(m/s)", "30"),
            ("资源块数量", "16"),
            ("链路通信半径(m)", "200"),
            ("随机种子", "42"),
        ]
        for i, (k, v) in enumerate(fields):
            self.table.setItem(i, 0, QTableWidgetItem(k))
            self.table.setItem(i, 1, QTableWidgetItem(v))

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)

        gen_btn = QPushButton("生成场景地图")
        run_btn = QPushButton("运行")
        run_btn.setEnabled(False)

        gen_btn.clicked.connect(lambda: self.generate_scenario(run_btn))
        run_btn.clicked.connect(self.on_run_clicked)

        row = QHBoxLayout()
        row.addWidget(gen_btn)
        row.addWidget(run_btn)

        layout.addWidget(QLabel("请先完成参数设定，再生成场景地图："))
        layout.addWidget(self.table)
        layout.addLayout(row)
        layout.addWidget(QLabel("日志输出："))
        layout.addWidget(self.log_text)

    def _collect_config(self) -> dict[str, Any]:
        config = {}
        for row in range(self.table.rowCount()):
            k_item = self.table.item(row, 0)
            v_item = self.table.item(row, 1)
            if not k_item or not v_item:
                continue
            key = k_item.text().strip()
            val = v_item.text().strip()
            if not key or not val:
                raise ValueError(f"参数第 {row + 1} 行未填写完整")
            config[key] = val
        return config

    def generate_scenario(self, run_btn: QPushButton) -> None:
        try:
            config = self._collect_config()
        except ValueError as exc:
            QMessageBox.warning(self, "参数错误", str(exc))
            return

        output_dir = Path("outputs")
        output_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = output_dir / f"scenario_config_{stamp}.json"

        with output_path.open("w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)

        self.log_text.append(f"✅ 场景参数已写入: {output_path}")
        self.log_text.append("TODO: 调用强化学习环境脚本，按参数绘制场景地图并渲染到 UI。")
        run_btn.setEnabled(True)

    def on_run_clicked(self) -> None:
        QMessageBox.information(self, "运行", "已进入“环境监测”流程（当前为初版 UI，后续接入仿真执行）。")


class EnvironmentMonitorTab(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        sub_tabs = QTabWidget()

        sub_tabs.addTab(self._build_map_interference_tab(), "地图/干扰图")
        sub_tabs.addTab(self._build_vehicle_status_tab(), "车辆状态")
        sub_tabs.addTab(self._build_realtime_perf_tab(), "实时性能监测")

        layout.addWidget(sub_tabs)

    def _build_map_interference_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        btn = QPushButton("生成链路和干扰图")
        text = QTextEdit()
        text.setReadOnly(True)
        text.setPlaceholderText("图形结果显示区域（后续可嵌入 Matplotlib / PyQtGraph）")

        def gen():
            text.append("TODO: 调用干扰图脚本，完成链路配置与图像绘制。")
            text.append("TODO: 将 graph 渲染到该页签。")

        btn.clicked.connect(gen)
        v.addWidget(btn)
        v.addWidget(text)
        return w

    def _build_vehicle_status_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)

        table = QTableWidget(5, 6)
        table.setHorizontalHeaderLabels(["车辆编号", "坐标", "速度", "相关链路", "链路选择", "操作"])
        dummy = [
            ("V001", "(10,50)", "12.3", "L01,L03"),
            ("V002", "(18,42)", "10.8", "L02"),
            ("V003", "(55,32)", "20.1", "L04,L05"),
            ("V004", "(76,18)", "15.7", "L02,L06"),
            ("V005", "(89,67)", "8.5", "L03"),
        ]
        for r, (vid, pos, spd, links) in enumerate(dummy):
            table.setItem(r, 0, QTableWidgetItem(vid))
            table.setItem(r, 1, QTableWidgetItem(pos))
            table.setItem(r, 2, QTableWidgetItem(spd))
            table.setItem(r, 3, QTableWidgetItem(links))

            combo = QComboBox()
            combo.addItems(links.split(","))
            table.setCellWidget(r, 4, combo)

            btn = QPushButton("查看链路")

            def _show_link_info(row=r):
                QMessageBox.information(
                    self,
                    "链路详情",
                    (
                        f"车辆 {table.item(row, 0).text()} 的链路信息：\n"
                        "- 链路编号: TODO\n"
                        "- 资源块编号: TODO\n"
                        "- 发射功率: TODO\n"
                        "- 发射信道增益: TODO\n"
                        "- 接收干扰: TODO\n"
                        "- 任务状态: TODO\n\n"
                        "TODO: 增加邻居链路信息查看能力。"
                    ),
                )

            btn.clicked.connect(_show_link_info)
            table.setCellWidget(r, 5, btn)

        v.addWidget(table)
        return w

    def _build_realtime_perf_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        todo = QTextEdit()
        todo.setReadOnly(True)
        todo.setText(
            "TODO: 在该页面接入实时性能监测图表，展示决策向量、表征向量、\n"
            "吞吐量、时延、成功率、奖励值曲线等指标。"
        )
        v.addWidget(todo)
        return w


class MainWindow(QMainWindow):
    def __init__(self, current_user: str):
        super().__init__()
        self.setWindowTitle(f"车联网资源分配仿真系统 - 当前用户: {current_user}")
        self.resize(1200, 760)

        tabs = QTabWidget()
        tabs.addTab(ScenarioConfigTab(), "场景配置")
        tabs.addTab(EnvironmentMonitorTab(), "环境监测")
        self.setCentralWidget(tabs)


def main() -> None:
    app = QApplication(sys.argv)

    auth = AuthService(MySQLConfig())
    # 可按需注释掉，避免每次启动都触发建表逻辑。
    try:
        auth.initialize_user_table()
    except Exception:
        pass

    window = LoginWindow(auth)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
