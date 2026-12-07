# AGENT.md — 维护笔记（给接手的 agent / 维护者看）

这里记录维护本仓库时踩过的坑和固定做法。面向用户的说明在 README.md。

## 仓库结构

- `files/<Control版本>/` 存放修改后的完整文件，路径和安装目录 `%LOCALAPPDATA%/Strata/components/control/<版本>/` 一一对应。
  - `strata_control/model_scan.py`、`strata_control/discovery.py`
  - `setup.py` 在 `strata_control` 的**上一层**，所以脚本里写成 `../setup.py`。
- `files/<版本>/SHA256SUMS.orig` 记录官方原版的 SHA，每行格式是 `hash *文件名`（中间有星号）。
- `patches/strata-allow-finetune.patch` 是对官方原版的 diff，基于上游 `209be8e61`（Control 0.1.75.2）。

## 踩过的坑

1. **sha256sum 遇到反斜杠路径会在 hash 前加 `\`。** `$LOCALAPPDATA` 是 `C:\Users\...`，`sha256sum "$path"` 输出的是 `\<hash> *...`，比较永远不相等。用标准输入：`sha256sum < "$path" | cut -d' ' -f1`。
2. **SHA256SUMS.orig 的匹配。** 行格式是 ` *name`，要用 `grep -F " *$(basename "$f")"`。原来写的 `grep " $f$"` 永远匹配不上，会拿到空值。拿到空值必须报错退出，不能继续往下走。
3. **换行符。** `core.autocrlf=true`，`.gitattributes` 里必须保留 `files/** -text` 和 `patches/** -text`，否则克隆下来的文件 SHA 会变，install.sh 会一直报“不一致”。`*.sh` 必须是 `eol=lf`。
4. **别直接改安装目录里的文件。** 曾经在安装目录里改过 `model_scan.py`，没同步回仓库，导致 install.sh 判定为“非官方原版”。改动一律先改 `files/`，再跑 install.sh。怀疑不一致时，对比三份 SHA：安装版、仓库版、`.orig`。
5. **diff 看起来很大不一定是真改动。** 官方文件混用了 LF 和 CRLF，先用 `git diff --no-index -w` 看实际改动。
6. **mmproj 被旧路径覆盖。** `setup.py` 的 `carry_over()`（约 8055 行）会把旧 run config 里的 `vision.mmproj` 带过来覆盖新找到的那份（比如 LM Studio 目录里的副本）。已改为：只有新找到的文件不存在时才沿用旧路径。
7. **Windows / MSYS。** 原生程序（git、python）要用 `C:/...` 形式的路径；`/tmp` 只对 bash 自身有效。
8. **语法检查用 Strata 自带的 Python：** `.../control/<版本>/python/python.exe -m py_compile <文件>`。生成的 `__pycache__` 已加进 `.gitignore`。

## 固定流程

1. 改 `files/<版本>/...`。
2. 用 py_compile 做语法检查。
3. 重新生成 patch（以安装目录里的 `.orig` 或官方原版为 a 侧，用 sed 把路径改成 `a/strata_control/...`、`b/...`）：
   ```bash
   O=$LOCALAPPDATA/Strata/components/control/0.1.75.2; N=files/0.1.75.2
   { git diff --no-index $O/strata_control/model_scan.py.orig $N/strata_control/model_scan.py
     git diff --no-index $O/strata_control/discovery.py.orig  $N/strata_control/discovery.py
     git diff --no-index $O/setup.py.orig $N/setup.py; } | sed -E \
     -e 's#a/C:/Users/[^/]+/AppData/Local/Strata/components/control/[^/]+/([^ ]*)\.orig#a/\1#g' \
     -e 's#b/files/[^/]+/#b/#g' > patches/strata-allow-finetune.patch
   ```
4. 完全退出 Strata（包括托盘图标），再跑 `bash install.sh`，然后核对安装目录和仓库的 SHA 一致，`.orig` 和官方 SHA 一致。
5. 在 Strata 里实际验证。
6. 先在本地提交。**推送前必须问用户。**

## 新增 Control 版本时

- 新建 `files/<新版本>/`，从新版安装目录复制官方原版，生成 `SHA256SUMS.orig`，再把改动重新应用上去（官方代码可能已经变了，不能直接复制旧文件）。
- install.sh 默认版本通过 `STRATA_CONTROL_VERSION` 覆盖。
