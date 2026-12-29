# Codex 0.179.0 独立构建

本目录用于 Apple Silicon 上的 A、D 构建和静态验收。A 是恢复原生逻辑的独立开发构建。D 加入 G5.2 的记忆开关和请求投影，使用 G 的能力还需要隔离运行器及独立控制进程。这里没有启动客户端或模型，也没有验证实际会话行为。

| 文件 | 用途 |
|---|---|
| `out/original` | A，本机只读程序 |
| `out/research` | D，本机只读程序 |
| `receipt.json` | 本次构建的源码、依赖数量、参数、二进制摘要、签名和日志摘要 |
| `G5_2_v1/build/build.json` | 历史参考记录，只用来对照源码、锁和工具链 |
| `build_isolated.py` | 校验后在独立 macOS 沙箱中组装依赖、编译及签名核验 |
| `audit_pair.py` | 复原两棵源码树，核验、保存或复查本机产物 |

## 离线复查

在 `Codex接入线` 根目录使用本线的 Python 3.12 虚拟环境。第一条命令只读源包和补丁。第二条同时检查本机的程序、签名、文件权限、指纹及回执，不需要保留临时构建目录。

```zsh
.venv/bin/python3 -I -B native/audit_pair.py --sources-only
.venv/bin/python3 -I -B native/audit_pair.py
```

验源先将包含 G5.1 的源码包在内存中逆向应用同目录补丁，再对还原的 A 应用 G5.2 补丁。逐块检查差异位置，核对全部文件和符号链接的摘要。A 共 11,274 项，D 共 11,275 项。两版的 `Cargo.lock` 一致，区别仅为 `codex-rs/core/src/` 内的 `lib.rs`、`config/mod.rs`、`session/turn.rs` 和新增的 `g52.rs`。

两份产物都使用 `0400` 权限，签名来自本地链接器。二进制摘要随构建路径等因素变化，以本次回执为准。回执保留构建时校验结果。清理临时目录后，离线复查只能重验源码和保存的产物，无法仅凭回执复核历史进程的全部行为。

回执的 `logs` 按程序分别列出诊断。每个 `warning_count` 计入 Cargo 自身的汇总行，具体问题见 `diagnostics`。上游存在未使用变量 `include_internal`，链接器还提示 `__eh_frame` 较大，可能影响异常处理性能。两版均为未优化开发构建，未测量该影响。

## 在新副本内重建

保留两套输入及其清单。新副本须使用独立的 `out/` 和 `receipt.json`，发布工具会拒绝覆盖既有文件。编译依赖完整 Xcode 的默认开发工具目录和 macOS SDK。新根目录由当前用户所有，权限 `0700`。

```zsh
umask 077
root="$(mktemp -d /private/tmp/g52build_XXXXXXXX)"
.venv/bin/python3 -I -B native/G5_2_v1/build/prepare.py "$root" init
```

在 `$root/dl/` 备齐按归档清单命名的 1,347 份公开依赖，包含 1,334 个注册表包、10 个 Git 修订和 3 个 Rust 1.99.1 工具链组件。此步骤与编译分开，构建器不下载依赖。缺件、文件摘要不匹配或系统阻止创建独立沙箱都会中断构建。

后续重建时，如未准备离线归档且允许联网，可在初始化后执行本次使用的下载命令。此步需要通过 HTTPS 访问 `static.rust-lang.org`、`static.crates.io` 和 `codeload.github.com` 的公开文件，下载完成后逐件核对摘要。无需客户端登录、模型服务或 API 密钥。已有完整离线归档时可跳过下载，`stage` 仍会复核所有依赖。

```zsh
.venv/bin/python3 -I -B native/G5_2_v1/build/prepare.py "$root" fetch
```

随后离线构建并保存本机产物。

```zsh
.venv/bin/python3 -I -B native/build_isolated.py "$root" all
.venv/bin/python3 -I -B native/audit_pair.py --install "$root"
```

第一条也可以分成 `stage`、`a`、`d` 三步按顺序运行。沙箱内运行虚拟环境解释器对应且摘要相同的 Python 框架程序，避免读取用户目录。工具链和 Cargo 使用临时根中的独立主目录、缓存、目标和临时目录，禁止联网和用户目录读取，应用目录仅开放 Xcode 开发工具及 SDK。编译采用冻结锁、4 个并行任务和 nice 增量 10。构建器会先核对 A 前后源码，再应用存档补丁并核对 D 前后源码。

第二条将两份程序复制到本目录，比较每份副本与构建产物的摘要和本地签名，保存脱敏回执并复查。构建日志和依赖仍在临时根内，由外层流程统一管理。
