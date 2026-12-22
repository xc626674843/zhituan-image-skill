# Image Desk · 智团生图与本地短片

Windows 10/11 x64，内置 Python 3.14.11。安装或更新技能时一次性取得运行环境，之后启动控制台无需联网、安装 Python 或修改 PATH。**生成图片仍需联网，使用自己的智团密钥和额度。** 本项目为第三方工具，不是智团官方产品。

## 第一次使用

1. CC Switch → Skills → 仓库管理，添加 `xc626674843/zhituan-image-skill`，分支 `main`，技能路径留空。搜索 `image-desk`，安装到 Codex。如果已安装，在「已安装」里检查更新。重启 Codex 或新建会话。
2. 在 Codex 输入：`$image-desk 打开生图控制台，先不要生成图片。` 也可直接双击技能目录的 **启动生图工具.cmd**。常见位置：`%USERPROFILE%\.cc-switch\skills\image-desk`。如果使用自定义目录，请打开 CC Switch 所显示的实际技能目录。
3. 在弹出的本机网页保存自己的智团生图密钥。地址和模型已预填：`https://zhituan.club/v1`、`gpt-image-2`。需要有相应图像权限的分组。不要把密钥发到对话或上传仓库。
4. 打开控制台时会尝试创建「智团生图工具」桌面快捷方式，已有同名文件会保留。创建快捷方式使用 Windows PowerShell；若受限，可直接双击原启动文件。重启后可通过快捷方式再次打开。
5. 需要出图时在网页中填写描述并点击生成，下载原图。或在 Codex 输入：`$image-desk 请生成一张 1024x1536 的写实山湖晨景。` 图片保存到项目的 output/imagegen。请求超时请先核对智团用量。

## 把图片做成短片

两种入口共用一个视频组件。**第一次在「制作 3 秒短片」里点击「安装视频组件」并确认**。以后就能离线制作，不需要另配视频 API。

- **已有图片**：打开控制台 → 从电脑选图 → 选择「震撼推进」或「舒缓推近」→ 勾选或关闭环境音效 → 制作 → 下载 MP4。无需填写密钥，不消耗智团额度。
- **从文字开始**：用自己的密钥生成一张竖图，点击「用这张图做短片」。仅生图消耗额度；重复制作视频不会重新生图。关闭页面或换图前，请先下载要保留的文件。

支持小于等于 24 MB、2500 万像素的 PNG、JPEG、静态 WebP。输出为 3 秒、9:16、1080×1920、30 fps 的 H.264 MP4。图片按中心裁切后做镜头推近，可叠加本地合成的音效。这是单图动画，不会让人物说话或自动生成新场景。请将主体放在画面中央。

### 可直接发给同事

安装或更新 CC Switch 的 `xc626674843/zhituan-image-skill`（分支 `main`）里的 `image-desk`，然后在新会话里发：

```text
$image-desk 打开生图和短片控制台。先检查视频组件，缺少时问我是否安装。只做配置，不要生图或扣费。
```

有图片时，可附图并发：`$image-desk 用我提供的图片做 3 秒竖屏短片，震撼推进，带音效，不重新生图。`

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

## 常见问题

- 更新后看不到「制作 3 秒短片」：旧服务可能还在运行。重启电脑，再从 CC Switch 显示的新版技能目录双击「启动生图工具.cmd」。如果老快捷方式指向其他目录，应使用新版入口。
- 首次安装组件需要访问 PyPI 的 files.pythonhosted.org，下载约 39 MB，预留 160 MB 空间。安装失败不影响生图。仅显式安装时下载固定的 [imageio-ffmpeg Windows x64 包](https://pypi.org/project/imageio-ffmpeg/0.8.2/)，分别校验压缩包及 FFmpeg 的 SHA-256，只提取视频程序，不运行 pip。校验值见 [motion.py](image-desk/scripts/motion.py)。不上传图片，未将 FFmpeg 打包进仓库。
- 本地选图只发送至本机控制台。浏览器关闭后不会保留下载链接；命令行输出文件会保留。组件位于 `%LOCALAPPDATA%\ZhituanImageDesk\video`，关闭工具后可单独移除该子目录，不要删除同级密钥文件。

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
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_motion.py
# 选做，需已安装视频组件：输出真实 MP4 并检查帧数、分辨率和音轨
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_motion.py --encode
```

使用隔离配置和模拟响应，不调用智团。运行环境来源、文件校验和许可见 [运行环境说明](image-desk/RUNTIME.md)。
