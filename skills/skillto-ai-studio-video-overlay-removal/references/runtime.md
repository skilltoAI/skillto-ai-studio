# MiniMax-Remover 本机运行

已验证路径为 Windows x64、Python 3.11、NVIDIA CUDA。需要能运行 CUDA 12.8 的驱动、Git、uv、curl、FFmpeg 和 FFprobe。FFmpeg 需带 libx264。安装从固定的官方 GitHub 提交拉取推理代码，从 Hugging Face 拉取约 2.76 GB 官方权重并核对 SHA-256。代码、依赖和权重装在单独目录。模型许可见[权重说明](https://huggingface.co/zibojia/minimax-remover)。

在子技能目录执行下面的 PowerShell 命令。默认运行目录为 `%LOCALAPPDATA%\Skillto.ai\Models\minimax-remover`。空间不足时可先设定以下环境变量，并在安装和运行中沿用。

```powershell
$env:MINIMAX_REMOVER_HOME = 'E:\AI Models\minimax-remover'
python -B .\scripts\runtime.py
python -B .\scripts\remove.py doctor
```

也可为两个入口显式传 `--root`。`remove.py` 的 `--root` 要放在子命令之前。正常推理只读取本机权重和本地输入。

## 蒙版和导出

坐标以视频显示方向下的左上角为原点。矩形格式为 `X,Y,宽,高[,起始帧,结束帧]`。帧从 0 开始，区间含起始帧、不含结束帧。省略区间时应用于整段。同一命令中可重复传入矩形。

```powershell
python -B .\scripts\remove.py preview --input '.\source.mp4' --output '.\mask-preview.mp4' --rect 24,30,160,46 --rect 90,120,180,52,20,70
python -B .\scripts\remove.py run --input '.\source.mp4' --output '.\clean.mp4' --rect 24,30,160,46 --rect 90,120,180,52,20,70
python -B .\scripts\remove.py run --input '.\source.mp4' --output '.\clean-tracked.mp4' --mask-video '.\mask.mp4'
```

- 蒙版使用黑底白前景。静态图要求显示尺寸相同；蒙版视频还要求恒定帧率、帧数及帧序对齐。脚本接收 8 位 SDR 视频，VFR 需先转成 CFR，再按转换后的帧序制作蒙版。
- `--padding` 默认在原始像素空间外扩 4 像素。预览显示回贴区域。模型只在有目标的窗口调用，输出回贴进蒙版区域，全片以源显示尺寸和帧率编码。输出为 H.264 MP4，源音轨以 AAC 重新编码。
- 参数默认 33 帧、内部最长边 640、12 步。遇到显存不足可用 `--window 17 --max-edge 480`。窗口必须为 9 至 81 范围内的 `4n+1`。大标题长时间遮挡或效果对细节敏感时，用源素材先验证一小段。
- 输出目录必须存在。成功完成并核对视频尺寸、帧率和帧数后才写入目标文件，目标文件名须未被使用。
