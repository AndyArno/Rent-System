# 房租管理系统

家庭内部专用、双端自适应（PC 仿 Excel 宽表 + 手机纯数字键盘抄表与速查）的私有房租与水电管理系统。

## 核心特性

- **家庭多账号与永久操作审计**：支持 `admin`（系统管理员）与 `member`（父母日常管理），所有抄表、收款、入住退租、改单价均永久记录在 `audit_logs` 中；全库 `ON DELETE RESTRICT` 零物理级联删除。
- **月初后付制 & 仿 Excel 实时同步**：无“生成账单”按钮，切到活跃月份自动沿用租金、杂费与上月表底，首次写入整栋一次性快照落库，支持已收款锁定、换表解锁与跨月读数自动联动。
- **原生 Excel 一键迁移与活公式导出**：支持 `1号楼 2026.xlsx` 等原生多页账本一键对账迁移，并支持单月打印版（默认忽略空房）与全年 12 页活公式 `.xlsx` 账本导出。
- **A4 分户裁切打印**：调用浏览器原生打印直连 USB/局域网打印机，支持 `A4 纵向紧凑 / A4 横向大字` 切换、每户自带表头与 `✂` 裁切虚线。
- **独立 AI 手写本识表助手**：可选配置任意外部 OpenAI 兼容视觉大模型 API，拍照压缩上传并人工核对后一键入账。

## 本地开发与启动（Windows）

1. 复制 `config.example.yaml` 为 `config.yaml` 并填入随机 `secret_key`（本地调试保持 `https_enabled: false`）。
2. 双击或运行 `run.bat` 启动服务（首次运行会自动建 `.venv` 并执行 `alembic upgrade head`）。
3. 创建初始管理员账号（仅支持命令行创建）：
   ```powershell
   cd backend
   ..\.venv\Scripts\python.exe -m app.cli create-admin --username admin --display-name Admin
   ```
4. 浏览器访问 `http://127.0.0.1:8080`。
5. 修改前端后，在本机运行 `scripts\build_frontend.bat` 将静态产物编译至 `backend/app/static/` 并提交至 GitHub 仓库。

## 生产部署（Debian 13 + systemd + Nginx + Cloudflare）

1. 在服务器配置只读 GitHub Deploy Key 并克隆仓库至 `/opt/rent/`。
2. 以 `root` 执行 `bash /opt/rent/deploy/install.sh`。
3. 以 `rent` 用户创建初始管理员：
   ```bash
   runuser -u rent -- bash -c 'cd /opt/rent/backend && RENT_CONFIG_FILE=/opt/rent/config.yaml /opt/rent/.venv/bin/python -m app.cli create-admin --username admin --display-name Admin'
   ```
4. 参考 `deploy/nginx-rent.conf` 配置子域名 Nginx 反代与 ACME ECC 证书，并在 Cloudflare 开启橙云代理（`Full Strict`，关闭 `Rocket Loader`）。
5. 日常更新只需本地编译 `backend/app/static/` 推送 GitHub 后，在服务器执行 `sudo /opt/rent/deploy/update.sh`。
6. 本地异地容灾备份：执行 `powershell -File scripts\pull_backup.ps1`。

## 开源协议

Copyright (c) 2026 AndyArno

本项目基于 **[GNU Affero General Public License v3.0 (AGPL-3.0)](./LICENSE)** 开源发布。你可以自由学习、使用与修改本系统；但若基于本项目修改并对外分发或部署提供网络服务，须遵守 AGPL-3.0 条款公开完整修改后的源代码。
