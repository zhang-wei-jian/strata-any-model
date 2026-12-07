# strata-any-model

让 [Strata](https://github.com/Niko1221/Strata) 能使用微调版或第三方 GGUF 模型，比如 abliterated 版本。

新版 Strata 会拿模型文件和官方发布文件的 SHA 比对，对不上就提示“与发布的文件不同”，不让用。其实引擎本身能加载这些文件，拦截的只是 Control 层的校验。

## 改了什么

只改 Control 组件里的三个 Python 文件，不动前端和引擎：

| 文件 | 改动 |
|---|---|
| `strata_control/model_scan.py` | 文件结构和官方版本一致（分片数、PLE、mmproj 对得上）时，第 1 部分 SHA 不同也照常放行 |
| `strata_control/discovery.py` | `run_config_for` 同时比对配置里的 `own_gguf_files`，这样已经装好的微调模型下次能直接用“已保存的设置”启动，不会每次重新验证、重新准备 trunk |
| `setup.py` | 重新安装时，本次在你自己模型目录里找到的图片组件（mmproj）优先，不再被旧配置里的路径（例如 LM Studio 目录下的副本）覆盖 |

完整的改动见 [`patches/strata-allow-finetune.patch`](patches/strata-allow-finetune.patch)，它基于上游提交 `209be8e61`（Control 0.1.75.2）。

界面上仍然显示官方版本名，比如“Qwen4-35B-A3B UD-IQ4_XS”。这个名字只是量化格式的分类标签，实际加载的是你自己的文件，启动参数里能看到你的路径。

## 支持的版本

- Strata Control **0.1.75.2**

其他版本的文件内容不一样，安装脚本会拒绝替换。

## 安装

在 Git Bash 里运行（Strata 自带的 `setup.sh` 也需要 Git Bash）：

```bash
git clone https://github.com/zhang-wei-jian/strata-any-model.git
cd strata-any-model
bash install.sh
```

脚本会先核对安装目录 `%LOCALAPPDATA%\Strata\components\control\0.1.75.2\strata_control\` 里的文件，和官方原版的 SHA256 一致才会替换，替换前把原文件备份成 `.orig`。装完后要完全退出 Strata（托盘图标也要退出），再重新打开。

以后要更新，在仓库目录里拉取最新代码，再重新安装：

```bash
git pull
bash install.sh
```

## 还原

```bash
bash restore.sh
```

官方的 Control 更新会覆盖这三个文件。更新之后，需要等这里出了对应新版本的补丁再装。

## 免责

这是非官方修改，与 Strata 原作者无关。使用第三方模型的风险由你自己承担。许可证沿用上游的 MIT，见 [LICENSE](LICENSE)。
