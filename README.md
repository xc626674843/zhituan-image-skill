# Image Desk · 在 Codex 里用智团图片 API 生图、做短片

**只填一次自己的「GPT 图像全能组」图片密钥。** 发送文字或附上参考图，智团生成动态 GIF，电脑把 GIF 转成静音 MP4。无需视频密钥、切换分组或更换 Codex 对话供应商。每人使用自己的智团额度。适用于 Windows 10/11 x64，已内置 Python。本项目为第三方工具。

## 新用户：安装和配置一次

1. CC Switch → Skills → 仓库管理，添加 `xc626674843/zhituan-image-skill`，分支 `main`，技能路径留空。搜索 `image-desk`，安装到 **Codex**。
2. 在 Codex 桌面端新开会话，直接描述作品，不需要先发初始化口令。例如：

```text
$image-desk 做一段 3 秒雪山日出短片，金色阳光扫过山脊，云雾缓缓流动。
```

3. 首次缺密钥时，在自动打开的本机页填写自己的「GPT 图像全能组」图片密钥，点击「保存并验证本机配置」或按回车。看到「已配置」和「本机回读通过」后回到 Codex 即可，等待窗口为 3 分钟。若已超时且未提交，说“继续刚才的创作”。不要把密钥发到聊天、项目或仓库。首次做短片需同意安装约 39 MB 的转码组件。保存不计费，但继续生成作品会使用自己的智团额度。只想检查时请说“检查图片动画配置，不生成作品”。
4. 以后直接在对话里描述作品。若技能未识别，重启 Codex 再试。CC Switch 仅负责安装和更新，无需在网页制作。

**已经安装？** 在 CC Switch 更新原技能并新开 Codex 会话，让“做视频”默认使用图片 API。新版智团技能沿用已有智团版配置。若 17866 被旧通用版 ImageDesk 占用，请正常重启电脑后先用新版技能；两版独立存储，需要在新版设置页重新填写，不自动复制密钥。

## 日常直接在 Codex 说

| 需求 | 消息示例 |
| --- | --- |
| 检查 | 检查图片密钥和动画组件，不生成作品。 |
| 生图 | 生成一张竖版日照金山，真实摄影质感。 |
| 文字做短片 | 做一段 3 秒汽车宣传片，汽车驶过雨后街道，霓虹倒影平滑掠过车身。 |
| 图片做短片 | 把刚才那张图做成 3 秒视频，雪雾掠过山脊，镜头固定。 |
| 只转码 | 将这个 GIF 转成 3 秒 MP4，不上传、不重新生成。 |

图片保存到当前项目的 `output/imagegen`，GIF 和 MP4 保存到 `output/video`。短片默认 3 秒，可选 1–6 秒。云端返回的画面数和尺寸可能与请求不同。MP4 的 30 fps 是播放帧率，不是每秒 30 张 AI 原创画面。只有一张静图或重复画面时停止，不用本地运镜替代。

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

### 图片 API 默认短片 · Build 102

- 保持静态生图默认模型不变。动画通过 17866 的受本地令牌保护的 `/v1/images/animation`，仅使用图片密钥请求 `gpt-image-2.6`。图转动画将指定原图发往智团图片编辑接口，文字动画请求图片生成接口。两者都可能消耗图片额度，不切换分组、不调用视频接口、不自动重试。
- 只接受解码出至少 2 个不同画面的 GIF。原 GIF 和静音 MP4 存在 `output/video`。FFmpeg 按所选时长转码，保留原图尺寸（奇数边补 1 像素），不生成新内容。实际返回帧数、尺寸和时长可能不同。曾用智团图片编辑获得 9 个不同画面、309×553、2.97 秒的 GIF；文字生成曾获得 9 个不同画面、388×439、2.97 秒的 GIF，高帧数、尺寸选项以实际返回为准。
- 输入 PNG、JPEG 或静态 WebP，最大 24 MB。时长 1–6 秒，默认 3 秒。请求帧数 2–30，最多每秒 20 帧；尺寸 auto、1024x1024、1024x1536、1536x1024。若转码失败且已有 GIF，只需重新转码；上游超时或返回静图先核对用量。

<details>
<summary>高级选项 · 仅明确要求原生视频接口或恢复历史任务时使用</summary>

普通短片不使用以下功能。原生视频可在设置页展开高级选项，使用共用或独立视频密钥。改回共用会删除独立视频密钥，恢复旧任务需要原密钥。

按[智团视频工作台](https://zhituan.club/creative/video)的模型分类和调用方式实现。已用模拟服务测试，尚未做真实付费出片验证。查询的是当前密钥对应的 `GET /v1/models`，不是本机静态列表。仅显示已适配模型；清单可见不保证余额、时长、参数或实际生成权限。无匹配项时请在智团选择视频分组对应的密钥，不会自动换账户或拿本地素材代替。

| 模型系列（具体 ID 取自分组） | 文生视频 | 本机单图上传 | 请求档位 |
| --- | --- | --- | --- |
| Muse | 是，1–10 秒 | 是 | 标准 |
| Grok Imagine Video | 是 | 是 | 标准 |
| Sora 兼容协议 | 仅协议适配 | 首帧字段 | 不代表有原生 Sora 服务 |
| Seedance（带分辨率的渠道 ID） | 是 | 否，不自动上传到公共图床 | 从模型 ID 读取 |

经济、标准、旗舰分别是 480p、720p、1080p 请求档位，不是报价或质量保证。横屏 16:9 或竖屏 9:16。图生视频只读取指定的 PNG、JPEG、WebP，最大 24 MB。只从智团任务的 content 接口接收 MP4（最大 512 MB），不跟随重定向或第三方下载地址。若仅返回外链，需在智团核对任务，不要重新生成。

</details>

**本地运镜不是 AI 视频。** 仅明确选择这种后期时才使用 FFmpeg 将单张图片居中裁切、推进、配可选音效，导出 3 秒 1080×1920、30 fps MP4。此模式不上传已有图片。

<details>
<summary>开发者：命令行参数</summary>

在随附客户端参数中加入 `--desktop` 可逐行读取 JSON 事件。成功的文件返回 `event=media`、`kind=image|gif|video` 和绝对路径 `path`。普通任务不打开页面；`--desktop --setup` 用于显式配置，不会创建桌面快捷方式。

### 命令行

以下示例在仓库根目录执行。不同电脑独立安装组件，密钥与作品不在仓库中同步。

```powershell
# 本机检查：0 就绪，1 端口或接口异常，2 缺图片密钥，3 缺转码组件
.\image-desk\launch.cmd --desktop --animation-status
# 图片动画：前两条为不同的计费示例，二选一；第三条仅转码
.\image-desk\launch.cmd --desktop --animate-image $imagePath --animation-prompt $promptPath --gif-seconds 3
.\image-desk\launch.cmd --desktop --animate-text $promptPath --gif-frames 20 --gif-size 1024x1536
.\image-desk\launch.cmd --desktop --gif-to-mp4 $gifPath --gif-seconds 3
# 仅明确要求原生视频任务时
.\image-desk\launch.cmd --desktop --cloud-status
.\image-desk\launch.cmd --desktop --cloud-models
.\image-desk\launch.cmd --desktop --jobs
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

- **密钥保存失败（Build 103）**：不要把密钥、配置文件或令牌发给别人。只需提供红字中的失败步骤及 Windows 错误码。首次加密失败时，保存工作并重新登录日常 Windows 账户，先从技能目录双击「启动生图工具.cmd」重试。旧配置解密失败时，使用原 Windows 账户且保留原配置。写入失败时检查当前用户目录权限和可用空间；写入后回读失败时先刷新核对。不会改用明文保存。以上步骤不请求智团，不验证 API 权限。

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
