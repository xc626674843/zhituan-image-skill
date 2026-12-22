# Image Desk · 在 Codex 对话里生图、做短片

**CC Switch 只负责安装和更新。** 安装后在 Codex 桌面端说出想要的画面，再接着说“把刚才那张做成视频”。不需要把图片搬到另一个程序，也不需要手动运行命令。面向 Windows 10/11 x64，随技能内置 Python。本项目为第三方工具。

## 安装一次

1. CC Switch → Skills → 仓库管理。添加 `xc626674843/zhituan-image-skill`，分支 `main`，技能路径留空。
2. 搜索 `image-desk`，选择安装到 **Codex**。已安装的用户在原技能上检查更新，不用再导入一个供应商或复制脚本。
3. 在 Codex 新开会话，发送下面这句话。若未识别技能，重启 Codex 后再试。

```text
$image-desk 检查生图和短片功能。没有配置时帮我打开本机密钥设置，已配置就不要打开网页。只做准备，不生成图片。
```

每个人使用自己的智团生图密钥。首次需要配置时，仅在本机设置页填写；保存后回到对话。使用支持图像权限的分组，接口和模型已预设。不要把密钥发送到聊天里。已有配置不必重复填写。单纯检查不会验证额度或产生生图费用。

## 日常直接在 Codex 说

| 想做什么 | 在同一会话里发 |
| --- | --- |
| 生图 | 生成一张竖版日照金山，真实摄影质感。 |
| 复用上图 | 把刚才那张做成 3 秒短片，震撼推进，带音效。 |
| 换一种运镜 | 用同一张原图再做一版舒缓推近，静音。 |
| 使用已有图片 | 附上图片后说：只用这张图片做短片，不重新生图。 |

没有自动选中时，在消息开头加 `$image-desk`。图片会保存到当前项目的 `output/imagegen`，MP4 到 `output/video`。技能会在对话中返回文件；预览取决于客户端的媒体支持。

- **生图**：通过本机 17866 服务访问智团，消耗自己的生图额度。请求超时先核对用量，避免重复扣费。
- **做视频**：首次需要用户同意由技能下载并校验约 39 MB 的 FFmpeg 组件；无需另外安装技能、手动下载或填写视频 API。此后复用原图在本机离线合成，不再扣生图额度。
- **规格**：PNG、JPEG、静态 WebP，最大 24 MB 和 2500 万像素。居中裁切、单图运镜及可选合成音效；导出 3 秒、9:16、1080×1920、30 fps 的 H.264 MP4。不是原生多帧视频生成。

<details>
<summary>开发者：命令行参数</summary>

在随附客户端参数中加入 `--desktop` 可逐行读取 JSON 事件。成功的文件返回 `event=media`、`kind=image|video` 和绝对路径 `path`。普通任务不打开页面；`--desktop --setup` 用于显式配置，不会创建桌面快捷方式。

### 命令行

以下示例在仓库根目录执行。不同电脑独立安装组件，密钥与作品不在仓库中同步。

```powershell
.\image-desk\launch.cmd --video-status
# 仅首次、确认下载后执行
.\image-desk\launch.cmd --install-video
.\image-desk\launch.cmd --video "D:\图片\风景.jpg" --motion impact
.\image-desk\launch.cmd --video "D:\图片\风景.jpg" --motion gentle --silent
# 以下命令将使用智团额度生成一张图，并在本机做成视频
.\image-desk\launch.cmd --prompt-file "D:\图片\画面描述.txt" --clip
```

原图和视频分别保存在当前目录的 `output/imagegen` 与 `output/video`。如果合成失败而原图已保存，直接用 `--video` 处理原图，不要重复提交付费请求。

</details>

## 常见问题

- 更新后如果仍被引导去网页制作，检查 CC Switch 的安装目标是否为 Codex。新开会话后使用 `$image-desk` 明确选中技能。如果旧版本占用端口，可重启电脑后再试。
- 首次安装组件需要访问 PyPI 的 files.pythonhosted.org，下载约 39 MB，预留 160 MB 空间。安装失败不影响生图。仅显式安装时下载固定的 [imageio-ffmpeg Windows x64 包](https://pypi.org/project/imageio-ffmpeg/0.8.2/)，分别校验压缩包及 FFmpeg 的 SHA-256，只提取视频程序，不运行 pip。校验值见 [motion.py](image-desk/scripts/motion.py)。不上传图片，未将 FFmpeg 打包进仓库。
- 在对话中复用原图时，技能直接读取本地文件进行合成，不再调用智团。组件位于 `%LOCALAPPDATA%\ZhituanImageDesk\video`，关闭工具后可单独移除该子目录，不要删除同级密钥文件。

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
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_desktop.py
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_motion.py
# 选做，需已安装视频组件：输出真实 MP4 并检查帧数、分辨率和音轨
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_motion.py --encode
```

使用隔离配置和模拟响应，不调用智团。运行环境来源、文件校验和许可见 [运行环境说明](image-desk/RUNTIME.md)。
