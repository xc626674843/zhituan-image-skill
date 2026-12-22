# Image Desk · 在 Codex 对话里生图、生成 AI 视频

**CC Switch 负责首次安装和基础包更新；运行模块可选自动更新。** 安装后在 Codex 桌面端说出想要的画面，再接着说“把刚才那张发给智团做成 3 秒视频”。不需要把图片搬到另一个程序，也不需要手动运行命令。面向 Windows 10/11 x64，随技能内置 Python。本项目为第三方工具。

## 安装一次

1. CC Switch → Skills → 仓库管理。添加 `xc626674843/zhituan-image-skill`，分支 `main`，技能路径留空。
2. 搜索 `image-desk`，选择安装到 **Codex**。已安装的用户在原技能上检查更新，不用再导入一个供应商或复制脚本。
3. 在 Codex 新开会话，发送下面这句话。若未识别技能，重启 Codex 后再试。

```text
$image-desk 检查生图和云端视频配置。未配置时帮我打开本机设置；已配置就查询视频分组可用模型。不要提交生成任务。
```

每个人使用自己的智团密钥和额度。只在本机设置页输入密钥，不发给聊天或仓库。保存后回到 Codex。

- 一个密钥同时有生图和视频权限：默认共用，已有智团版生图配置自动沿用。
- 分组不同：在「云端 AI 视频」选择「独立视频分组密钥」并保存。只做视频可留空生图栏。改回共用会删除独立视频密钥，恢复历史任务需要原密钥。
- 设置页与生图共用 127.0.0.1:17866。请勿与旧通用版 ImageDesk 同时启动；旧通用版和 ZhituanImageDesk 配置独立。原生视频请求由随附客户端直接向智团发起，不向持有本地生图令牌的其他应用开放。

## 自动更新 · 只需每位用户授权一次

旧版用户先在 CC Switch 更新一次 `image-desk` 并新开 Codex 会话。然后直接发送：

```text
$image-desk 我同意开启 Image Desk 自动更新。请开启并确认开关；只检查设置，不生成图片或视频。
```

默认关闭。启用后，每个 Windows 用户每 24 小时首次正常调用时，客户端访问本仓库的 GitHub Raw 签名清单。没有后台常驻更新器或定时任务。不会把智团密钥、提示词、图片或项目路径发给更新源。无网络或验证失败继续使用原版；失败也会间隔 24 小时再自动检查。

- **问版本**：“查看 Image Desk 自动更新状态和当前版本。” 只读远端检查可说“检查有没有新版，不安装”。
- **停用**：“关闭 Image Desk 自动更新。” 保留当前版本。**回退**：“回退上一个 Image Desk 运行版本并暂停更新。” 仅可回退独立运行模块，最低为当前安装包。在更高版本发布前不会自动重新安装刚回退的版本。
- **更新内容**：生图、云视频、任务管理、本地运镜及设置页。已启动的本地服务在下次正常启动时才加载新版，不强制关闭进程。技能说明、启动器、验签公钥、更新器和 Python 仍由 CC Switch 更新。
- **存储**：`%LOCALAPPDATA%\ZhituanImageDesk\updates-v1`。下载到临时目录，使用内置公钥验证 ECDSA P-256 签名、逐文件核对 SHA-256 后运行隔离启动测试，通过后原子切换，保留旧版本。启动前再次验证；内容损坏或未捕获异常时回退，不自动重放生成请求。更新不会迁移密钥、修改任务库或作品。
- **命令**：随附客户端单独使用 `--update-status`、`--auto-update on`、`--auto-update off`、`--check-update` 或 `--rollback-update`。更新可产生独立的 `event=update` 事件，客户端应继续读取媒体事件。

### 维护者发布流程

仅推送普通源码不会让已安装客户端自动执行新代码。变更运行模块时，递增 `image-desk/scripts/release_channel.py` 的 BUILD，保持启动协议和密钥/任务数据向后兼容。审查并提交代码，运行原有测试。只在持有原 Windows CNG 签名密钥的发布账户中执行：

```powershell
python -B -X utf8 tools/sign_release.py --reviewed-commit (git rev-parse HEAD)
.\image-desk\runtime\python.exe -I -B -X utf8 tests/check_updates.py
git add releases/channel-v1.json
git commit -m "Publish signed runtime channel"
git push origin HEAD:main
```

以上命令逐条执行，任一步失败即停止发布。清单固定到已审查源提交，不要在签名后压缩合并或改写该提交。私钥不进仓库；更换签名密钥须先通过 CC Switch 分发新公钥及新通道。签名账户丢失时按此方式换代。

## 日常直接在 Codex 说

| 需求 | 消息示例 |
| --- | --- |
| 分组检查 | 查询智团视频分组模型和可用档位，只检查，不生成。 |
| 生图 | 生成一张竖版日照金山，真实摄影质感。 |
| 图片分组做动画 | 把这张图发给智团图片分组做 3 秒动图，山顶雪雾飘起，镜头固定，返回 GIF 和 MP4，不调用视频接口。 |
| 文字直接做动图 | 用智团图片分组根据文字生成 3 秒竖版动图：晨光中一片树叶缓缓落下。 |
| 仅转码 | 将这个 GIF 转成 3 秒 MP4，不上传、不重新生成。 |
| 云端文生视频 | 用智团生成 3 秒横屏珠峰航拍视频，雪雾掠过镜头，日光越过山脊。 |
| 云端图生视频 | 使用刚才那张图作为参考发给智团，生成 5 秒竖屏视频，云海翻涌。 |
| 断点恢复 | 继续查询刚才的视频任务并下载，不重新生成。 |
| 本地后期 | 只用这张图做本地运镜，3 秒竖屏，不上传。 |

图片保存到项目的 `output/imagegen`，视频保存到 `output/video`。未识别时在消息开头加 `$image-desk`。在同一项目、同一 Windows 用户、同一视频密钥下可查询和恢复已取得回执的任务。

### 图片分组做动画 · Build 101

通过 CC Switch 更新一次技能说明并新开 Codex 会话。已开启自动更新的旧版可以收到运行代码，但新口令说明由 CC Switch 分发。生图栏填自己的智团图片密钥即可，不用另开视频密钥。初次确认安装视频组件后再生成。旧版 17866 服务若已在运行，请正常重启后使用新版。

- 保持静态生图默认模型不变。动画通过 17866 的受本地令牌保护的 `/v1/images/animation`，仅使用图片密钥请求 `gpt-image-2.6`。图转动画将指定原图发往智团图片编辑接口，文字动画请求图片生成接口。两者都可能消耗图片额度，不切换分组、不调用视频接口、不自动重试。
- 只接受解码出至少 2 个不同画面的 GIF。原 GIF 和静音 MP4 存在 `output/video`。FFmpeg 按所选时长转码，保留原图尺寸（奇数边补 1 像素），不生成新内容。实际返回帧数、尺寸和时长可能不同。曾用智团图片编辑获得 9 个不同画面、309×553、2.97 秒的 GIF；文字生成仅做模拟测试，高帧数、尺寸选项以实际返回为准。
- 输入 PNG、JPEG 或静态 WebP，最大 24 MB。时长 1–6 秒，默认 3 秒。请求帧数 2–30，最多每秒 20 帧；尺寸 auto、1024x1024、1024x1536、1536x1024。若转码失败且已有 GIF，只需重新转码；上游超时或返回静图先核对用量。

### 云端视频支持范围

按[智团视频工作台](https://zhituan.club/creative/video)的模型分类和调用方式实现。已用模拟服务测试，尚未做真实付费出片验证。查询的是当前密钥对应的 `GET /v1/models`，不是本机静态列表。仅显示已适配模型；清单可见不保证余额、时长、参数或实际生成权限。无匹配项时请在智团选择视频分组对应的密钥，不会自动换账户或拿本地素材代替。

| 模型系列（具体 ID 取自分组） | 文生视频 | 本机单图上传 | 请求档位 |
| --- | --- | --- | --- |
| Muse | 是，1–10 秒 | 是 | 标准 |
| Grok Imagine Video | 是 | 是 | 标准 |
| Sora 兼容协议 | 仅协议适配 | 首帧字段 | 不代表有原生 Sora 服务 |
| Seedance（带分辨率的渠道 ID） | 是 | 否，不自动上传到公共图床 | 从模型 ID 读取 |

经济、标准、旗舰分别是 480p、720p、1080p 请求档位，不是报价或质量保证。横屏 16:9 或竖屏 9:16。图生视频只读取指定的 PNG、JPEG、WebP，最大 24 MB。只从智团任务的 content 接口接收 MP4（最大 512 MB），不跟随重定向或第三方下载地址。若仅返回外链，需在智团核对任务，不要重新生成。

**本地运镜不是 AI 视频。** 仅明确选择这种后期时才使用 FFmpeg 将单张图片居中裁切、推进、配可选音效，导出 3 秒 1080×1920、30 fps MP4。此模式不上传已有图片。

<details>
<summary>开发者：命令行参数</summary>

在随附客户端参数中加入 `--desktop` 可逐行读取 JSON 事件。成功的文件返回 `event=media`、`kind=image|gif|video` 和绝对路径 `path`。普通任务不打开页面；`--desktop --setup` 用于显式配置，不会创建桌面快捷方式。

### 命令行

以下示例在仓库根目录执行。不同电脑独立安装组件，密钥与作品不在仓库中同步。

```powershell
.\image-desk\launch.cmd --desktop --cloud-status
.\image-desk\launch.cmd --desktop --cloud-models
.\image-desk\launch.cmd --desktop --jobs
# 图片动画：前两条为不同的计费示例，二选一；第三条仅转码
.\image-desk\launch.cmd --desktop --animate-image $imagePath --animation-prompt $promptPath --gif-seconds 3
.\image-desk\launch.cmd --desktop --animate-text $promptPath --gif-frames 20 --gif-size 1024x1536
.\image-desk\launch.cmd --desktop --gif-to-mp4 $gifPath --gif-seconds 3
# 以下为计费示例，将 $model 替换为分组实际提供的模型；图生视频追加 --reference $imagePath
.\image-desk\launch.cmd --desktop --cloud-video-file $promptPath --seconds 3 --ratio 16:9 --video-model $model --wait 60
# 用 job 事件中的本地编号恢复，仅查询和下载
.\image-desk\launch.cmd --desktop --resume $id --wait 60
# 以下仅用于显式本地运镜
.\image-desk\launch.cmd --video-status
# 仅首次、确认下载后执行
.\image-desk\launch.cmd --install-video
.\image-desk\launch.cmd --video "D:\图片\风景.jpg" --motion impact
.\image-desk\launch.cmd --video "D:\图片\风景.jpg" --motion gentle --silent
# 以下命令将使用智团额度生成一张图，并在本机做成视频
.\image-desk\launch.cmd --prompt-file "D:\图片\画面描述.txt" --clip
```

视频退出码：2 表示未配置或参数错误，4 表示等待中，5 表示无匹配视频模型。可用 `--tier economy|standard|flagship` 筛选。轮询超时后继续恢复，不要再提交。回执未知（unknown/submitting）时先核对智团记录；相同未结束请求会被拦截。

原图和视频分别保存在当前目录的 `output/imagegen` 与 `output/video`。如果合成失败而原图已保存，直接用 `--video` 处理原图，不要重复提交付费请求。

</details>

## 常见问题

- 更新后如果仍被引导去网页制作，检查 CC Switch 的安装目标是否为 Codex。新开会话后使用 `$image-desk` 明确选中技能。如果旧版本占用端口，可重启电脑后再试。
- 图片动画与本地运镜首次安装组件需要访问 PyPI 的 files.pythonhosted.org，下载约 39 MB，预留 160 MB 空间。安装失败不影响生图。仅显式安装时下载固定的 [imageio-ffmpeg Windows x64 包](https://pypi.org/project/imageio-ffmpeg/0.8.2/)，分别校验压缩包及 FFmpeg 的 SHA-256，只提取视频程序，不运行 pip。校验值见 [motion.py](image-desk/scripts/motion.py)。安装过程不上传图片，未将 FFmpeg 打包进仓库。
- 本地运镜和已有 GIF 转码不调用智团；图片编辑动画、云端图生视频会上传指定图片。组件位于 `%LOCALAPPDATA%\ZhituanImageDesk\video`，关闭工具后可单独移除该子目录，不要删除同级密钥文件。

- 仍提示下载 Python：检查实际使用的技能目录是否有「启动生图工具.cmd」、runtime/python.exe 和 runtime/python314.zip。确认同步的是新版而非同名旧副本。旧版已保存的 ZhituanImageDesk 密钥可以沿用。
- 运行中更新可能遇到文件占用。重启 Windows 后，先在 CC Switch 更新再打开控制台。保留已有配置，不需要改动 Codex 的对话供应商。
- 控制台只监听 `http://127.0.0.1:17866/`。关闭网页不会停止本地服务。端口被其他程序占用时，请确认服务来源后再填写密钥。
- 如果系统提示文件不完整或被拦截，请核对下载来源、运行环境清单及安全软件提示。不要关闭系统防护。
- 其他兼容同步 Images 接口的本机工具可以使用 `http://127.0.0.1:17866/v1`、模型 `default` 及控制台右侧的本地令牌，不是用作 Codex 主模型接口。

## 隐私和移除

Windows DPAPI 将凭据保存在当前用户的 `%LOCALAPPDATA%\ZhituanImageDesk` 下，不写入技能目录。发起生成时，密钥和描述发送到智团；下载图片链接时不向图片地址转发密钥。请仅在可信个人电脑上使用，其他本机程序可能访问本地服务。本地令牌也能消耗额度，更换密钥后需重新复制。卸载前可在页面点击清除配置，重启后移除技能和桌面快捷方式。清除配置不会删除作品和任务记录。任务库 cloud-jobs.sqlite3 位于同一用户配置目录，保存模型、时长、时间、状态、任务指纹和加密回执，不保存提示词正文或源图片。移除记录将失去本地恢复能力。

## 离线自检

在仓库根目录的 PowerShell 中运行：

```powershell
& .\image-desk\launch.cmd --check-runtime
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check.py
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_cloud.py
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_updates.py
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_desktop.py
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_motion.py
# 选做，需已安装视频组件：输出真实 MP4 并检查帧数、分辨率和音轨
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_motion.py --encode
& .\image-desk\runtime\python.exe -I -B -X utf8 tests/check_animation.py
```

使用隔离配置和模拟响应，不调用智团。运行环境来源、文件校验和许可见 [运行环境说明](image-desk/RUNTIME.md)。
