# 智团生图 · Image Desk

Windows 上的 Codex 图片技能。只需配置自己的智团图像密钥，不用更改 Codex 的对话供应商。使用 `https://zhituan.club/v1`、`gpt-image-2`，每次生成一张图。非智团官方产品。

## 安装到 CC Switch

前提：Windows 10/11，已安装 Python 3.11 或更高版本（含 pythonw.exe），无需额外 Python 包。请在个人电脑上使用。

1. CC Switch → Skills → 仓库管理，添加 `xc626674843/zhituan-image-skill`，分支 `main`，技能路径留空。
2. 在仓库列表找到 `image-desk`，安装并启用 Codex。重启 Codex 或新开会话。如已有同名技能，请先备份再决定是否替换。
3. 在 Codex 发送：`$image-desk 打开控制台，先不要生成图片。`
4. 在本机网页粘贴**自己的智团生图密钥**并保存。无需在聊天里填写。分组要有 `gpt-image-2` 权限，保存和检查不会发起付费生成。
5. 需要出图时发送：`$image-desk 生成一张 1024x1536 的写实山湖晨景，日出，松林，湖面薄雾。` 调用消耗自己的智团额度。图片在当前项目 `output/imagegen`。也可以直接在网页中输入提示词、确认生成并下载。

## 命令行

在本仓库根目录执行：

```powershell
python -B -X utf8 image-desk/scripts/client.py --setup
python -B -X utf8 image-desk/scripts/client.py --status
```

控制台仅监听 `http://127.0.0.1:17866/`，可按需启动，不注册系统服务。已有旧版占用端口时，请勿将个人密钥输入未知页面。重启电脑后只启动一个版本。

其他兼容同步 Images API 的本机工具：Base URL `http://127.0.0.1:17866/v1`，模型 `default`，凭据使用控制台复制的本地令牌，不要将此地址用作 Codex 主模型供应商。更换密钥后，本地令牌也会更新。

## 隐私和移除

服务商密钥使用 Windows DPAPI，保存在当前用户 `%LOCALAPPDATA%\ZhituanImageDesk`，不随 Git 同步。运行生成时提示词及密钥发送至智团，返回图片链接时另外下载图片，不向下载地址发送智团密钥。仅在可信个人电脑使用，其他本机进程可能访问本地服务。本地令牌可消费账户额度，勿共享。超时请先核对用量，不要反复提交。

卸载时先在控制台清除配置，再从 CC Switch 移除技能。已运行的本地进程不会因删除文件自动退出，重启后生效。已有图片保留。

离线测试：`python -B -X utf8 tests/check.py`，使用临时配置和模拟上游，无需 API 密钥。
