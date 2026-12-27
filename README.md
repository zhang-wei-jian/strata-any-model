# strata-any-model

> 让 [Strata](https://github.com/Niko1221/Strata) 能使用微调版、第三方 GGUF 模型（例如 abliterated 版本）。

新版 Strata 会拿模型文件和官方发布文件的 SHA 比对，对不上就提示“与发布的文件不同”，不让用。其实引擎本身能加载这些文件，拦截的只是 Control 层的校验。本项目只给 Control 打一个小补丁，前端和引擎都不改。

## 功能

- 文件结构和官方版本一致（分片数、PLE、mmproj 对得上）时，即使 SHA 不同也能放行微调模型。
- 已经装好的微调模型可以直接用“已保存的设置”启动，不用每次重新验证、重新准备 trunk。
- 重新安装时优先用你自己模型目录里的图片组件（mmproj），不会被旧配置里的路径（例如 LM Studio 目录下的副本）覆盖。
- 安装前会核对官方原版的 SHA256，并自动备份原文件，可以一键还原。

## 支持的版本

自动读取 `active.json` 定位当前活动的 Control 版本并按代码特征打补丁，已实测通过：

| Strata Control | 状态 |
|---|---|
| 0.1.75.2 | ✅ 支持 |
| 0.1.96 | ✅ 支持 |
| 后续新版本 | ✅ 只要这三处代码结构没大改，更新后重跑 `bash install.sh` 即可自动适配（或用 `python patch_control.py`） |

## 环境要求

- Windows，已安装 Strata
- [Git for Windows](https://git-scm.com/download/win)（需要用到 Git Bash，Strata 自带的 `setup.sh` 也要用它）

## 安装

在 Git Bash 里运行：

```bash
git clone https://github.com/zhang-wei-jian/strata-any-model.git
cd strata-any-model
bash install.sh
```

安装完后**完全退出 Strata**（托盘图标也要退出），然后重新打开。

脚本会核对 `%LOCALAPPDATA%\Strata\components\control\0.1.75.2\` 里的文件。和官方原版 SHA256 一致才会替换，替换前会把原文件备份成 `.orig`。

## 使用

装好后，照常在 Strata 里选择你的模型目录。界面上仍然会显示官方版本名，比如“Qwen4-35B-A3B UD-IQ4_XS”，这个名字只是量化格式的分类标签。实际加载的是你自己的文件，启动参数里能看到你的路径。

## 更新

```bash
git pull
bash install.sh
```

## 卸载

```bash
bash restore.sh
```

官方 Control 更新时会覆盖被修改的文件。更新之后，需要等本仓库出了对应版本的补丁再装。

## 原理

只改 Control 组件里的三个 Python 文件：

| 文件 | 改动 |
|---|---|
| `strata_control/model_scan.py` | 文件结构和官方版本一致时，第 1 部分 SHA 不同也照常放行；没有可直接启动的官方组合时，按 GGUF 文件头识别第三方模型 |
| `strata_control/discovery.py` | `run_config_for` 同时比对配置里的 `own_gguf_files`，这样已装好的微调模型能直接启动 |
| `setup.py` | 重新安装时，本次找到的 mmproj 优先于旧配置里的路径 |

完整的改动见 [`patches/strata-allow-finetune.patch`](patches/strata-allow-finetune.patch)，基于上游提交 `209be8e61`（Control 0.1.75.2）。

## 常见问题

**安装时提示“与官方原版不一致，停止”？**
说明安装目录里的文件既不是官方原版，也不是本仓库的修改版。可能是 Strata 已经更新到别的版本，或者你手动改过这些文件。先运行 `bash restore.sh`，或者重新安装 Strata，然后再装。

**图片组件还是指向别的目录（比如 LM Studio）？**
确认补丁已经装上，再在 Strata 里把模型重新安装一遍。

## 贡献

欢迎提 Issue 和 PR。维护说明、踩过的坑和固定流程见 [AGENT.md](AGENT.md)。

## 免责声明

这是非官方修改，与 Strata 原作者无关。使用第三方模型的风险由你自己承担。

## 许可证

沿用上游的 MIT 许可证，见 [LICENSE](LICENSE)。
