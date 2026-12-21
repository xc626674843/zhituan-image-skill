# 智团生图 · Image Desk 离线启动版

Windows 10/11 x64，内置 Python 3.14.11。安装或更新技能时一次性取得运行环境，之后启动控制台无需联网、安装 Python 或修改 PATH。**生成图片仍需联网，使用自己的智团密钥和额度。** 本项目为第三方工具，不是智团官方产品。

## 第一次使用

1. CC Switch → Skills → 仓库管理，添加 `xc626674843/zhituan-image-skill`，分支 `main`，技能路径留空。搜索 `image-desk`，安装到 Codex。如果已安装，在「已安装」里检查更新。重启 Codex 或新建会话。
2. 在 Codex 输入：`$image-desk 打开生图控制台，先不要生成图片。` 也可直接双击技能目录的 **启动生图工具.cmd**。常见位置：`%USERPROFILE%\.cc-switch\skills\image-desk`。如果使用自定义目录，请打开 CC Switch 所显示的实际技能目录。
3. 在弹出的本机网页保存自己的智团生图密钥。地址和模型已预填：`https://zhituan.club/v1`、`gpt-image-2`。需要有相应图像权限的分组。不要把密钥发到对话或上传仓库。
4. 打开控制台时会尝试创建「智团生图工具」桌面快捷方式，已有同名文件会保留。创建快捷方式使用 Windows PowerShell；若受限，可直接双击原启动文件。重启后可通过快捷方式再次打开。
5. 需要出图时在网页中填写描述并点击生成，下载原图。或在 Codex 输入：`$image-desk 请生成一张 1024x1536 的写实山湖晨景。` 图片保存到项目的 output/imagegen。请求超时请先核对智团用量。

## 常见问题

- 仍提示下载 Python：检查实际使用的技能目录是否有「启动生图工具.cmd」、runtime/python.exe 和 runtime/python314.zip。确认同步的是新版而非同名旧副本。旧版已保存的 ZhituanImageDesk 密钥可以沿用。
- 运行中更新可能遇到文件占用。重启 Windows 后，先在 CC Switch 更新再打开控制台。保留已有配置，不需要改动 Codex 的对话供应商。
- 控制台只监听 `http://127.0.0.1:17866/`。关闭网页不会停止本地服务。端口被其他程序占用时，请确认服务来源后再填写密钥。
- 如果系统提示文件不完整或被拦截，请核对下载来源、运行环境清单及安全软件提示。不要关闭系统防护。
- 其他兼容同步 Images 接口的本机工具可以使用 `http://127.0.0.1:17866/v1`、模型 `default` 及控制台右侧的本地令牌，不是用作 Codex 主模型接口。

## 隐私和移除

Windows DPAPI 将凭据保存在当前用户的 `%LOCALAPPDATA%\ZhituanImageDesk` 下，不写入技能目录。发起生成时，密钥和描述发送到智团；下载图片链接时不向图片地址转发密钥。请仅在可信个人电脑上使用，其他本机程序可能访问本地服务。本地令牌也能消耗额度，更换密钥后需重新复制。卸载前可在页面点击清除配置，重启后移除技能和桌面快捷方式。生成的图片不会被删除。

## 离线自检

在仓库根目录的 PowerShell 中运行：

```powershell
& .\image-desk\launch.cmd --check-runtime
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check.py
```

使用隔离配置和模拟响应，不调用智团。运行环境来源、文件校验和许可见 [运行环境说明](image-desk/RUNTIME.md)。
