# TG Activation Code Bot (v2.0)

基于 **FastAPI + SQLite (WAL) + 独立 Bot 进程 + Vue 3 (Naive UI)** 重构的 Telegram 激活码发放与管理后台。

## 核心特性

- **进程解耦**：Web 服务（FastAPI）与 Telegram Bot 进程完全分离，彻底解决多 Worker 冲突，支持后台实时查看心跳、日志与一键热重启。
- **多分组与限领策略**：支持多个激活码分组/类型，每个分组可独立配置启用状态与每人限领次数（0 为不限）。
- **完善的激活码管理**：分页、搜索、批量导入（去重预览）、单条/批量勾选删除、导出 TXT / CSV。
- **领取记录与风控**：支持搜索、单条撤销（可选退回库存）、用户黑名单封禁/解封。
- **通知与低库存告警**：支持配置通知机器人、后台一键发送测试通知、分组剩余库存低水位预警。
- **可配置文案与安全加固**：Bot 欢迎语、教程、帮助与注册地址均可在后台自定义；支持深浅色主题切换、PBKDF2 密码哈希、登录限流、修改密码校验原密码、HTML 安全转义。

## 本地开发 / 手动启动

```bash
# 1. 启动 Web 后台 (默认端口 5600)
./venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 5600

# 2. 启动独立 Bot 进程
./venv/bin/python -m backend.bot_runner
```

## 前端构建

```bash
cd frontend
npm install
npm run build
```

## 默认登录信息

- 访问地址：`http://YOUR_IP:5600/login`
- 默认密码：`admin`（登录后请在「系统安全」中修改）
