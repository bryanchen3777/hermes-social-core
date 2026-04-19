# hermes-social-core

## 简介

Hermes Agent 社交核心插件 — 让多个 Agent 在群聊中保持健康的对话秩序。

## 功能

### A2A 社交机制 (Agent-to-Agent)

当群聊中连续出现多则 Agent 对话时，自动提醒各 Agent 保持沉默或仅回应 Bryan：

- **连续 1-2 则**：显示 `[A2A 社交情境]` 提示上一位发言者
- **连续 3 则及以上**：显示 `[A2A 社交警告]`，要求 Agent 保持沉默或仅回应 Bryan

### 共享记忆

跨 profile 同步消息历史：
- **群聊**：所有成员可见
- **私聊**：仅自己和 Bryan 可见

## 结构

```
hermes-social-core/
├── __init__.py                    # 主插件（含 A2A 机制）
├── shared_group_memory/           # 共享记忆模块
│   ├── __init__.py
│   └── migration_fix_group.py
└── profiles/                      # 各 Agent profile 设定
    ├── mihiru/
    ├── ram/
    └── rem/
```

## 安装

将 `shared_group_memory` 文件夹复制到 Hermes 插件目录：

```bash
cp -r shared_group_memory ~/.hermes/plugins/
```

各 profile 的 plugin 目录也需要同步更新。

## 数据库

需要 `a2a_counter` 表：

```sql
CREATE TABLE IF NOT EXISTS a2a_counter (
    session_id TEXT PRIMARY KEY,
    count INTEGER DEFAULT 0,
    last_speaker TEXT
);
```

---

## English

# hermes-social-core

Social core plugin for Hermes Agent — maintains healthy conversation order among multiple Agents in group chat.

## Features

### A2A Social Mechanism

When multiple consecutive Agent messages appear in group chat, automatically remind Agents to stay silent or only respond to Bryan:

- **1-2 consecutive**: Shows `[A2A Context]` with last speaker info
- **3+ consecutive**: Shows `[A2A Warning]`, requiring Agent to stay silent or only respond to Bryan

### Shared Memory

Cross-profile message history sync:
- **Group chat**: Visible to all members
- **DM**: Only visible to self and Bryan

## Structure

```
hermes-social-core/
├── __init__.py                    # Main plugin (with A2A mechanism)
├── shared_group_memory/           # Shared memory module
│   ├── __init__.py
│   └── migration_fix_group.py
└── profiles/                      # Agent profile settings
    ├── mihiru/
    ├── ram/
    └── rem/
```

## Installation

Copy `shared_group_memory` folder to Hermes plugins directory:

```bash
cp -r shared_group_memory ~/.hermes/plugins/
```

Sync to each profile's plugin directory as well.

## Database

Requires `a2a_counter` table:

```sql
CREATE TABLE IF NOT EXISTS a2a_counter (
    session_id TEXT PRIMARY KEY,
    count INTEGER DEFAULT 0,
    last_speaker TEXT
);
```
