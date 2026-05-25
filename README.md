# 桌面日程小组件

这是一个 Windows 11 可用的本地桌面日程小组件，使用 Python 自带的 Tkinter 编写，不需要安装第三方依赖。

## 运行

双击 `desktop_schedule_widget.pyw`。

如果双击没有反应，可以在 PowerShell 中运行：

```powershell
pythonw.exe .\desktop_schedule_widget.pyw
```

## 开机自启动

在 PowerShell 中运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install_startup.ps1
```

这会在当前用户的 Windows 启动文件夹中创建快捷方式，不需要管理员权限。

取消自启动：

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall_startup.ps1
```

## 使用

- `+`：添加日程
- 添加时可选择 `普通` 或 `重要`
- `锁`：锁定窗口位置，避免误拖动
- `顶`：切换是否置顶
- `_`：最小化
- `x`：退出
- 默认显示今天起 7 天内的日程
- 点击 `✓` 会把任务移到下方“已完成”，不会删除
- 点击已完成任务的 `↺` 可恢复为未完成

日程数据保存在：

```text
%APPDATA%\DesktopScheduleWidget\schedule.json
```

窗口位置和置顶/锁定设置保存在：

```text
%APPDATA%\DesktopScheduleWidget\config.json
```
