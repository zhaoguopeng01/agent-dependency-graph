# CUPMem 真实向量检索

本地重建沿用冻结适配器〔原档〕指定的 `sentence-transformers/all-MiniLM-L6-v2` 和 CPU，调用[原生 TransformerRetriever](../../G6.0/peers/_cup/retrieval/embedding.py)完成分词、截断至 256 token、掩码池化、归一化、点积排序和前 K 项选择。使用独立的本地 Python 3.12 依赖目录。原有 StateGraph 环境优先解析本身依赖，没有往旧环境安装包。

- [官方提交](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)和说明〔原档〕。只下载模型 safetensors、配置、分词器和说明，未启用远端代码。模型权重共 90,868,376 字节，已按[仓库元数据](upstream.json)中的 LFS SHA-256 校验，其余六个文件核对 Git blob。再按[本地指纹](model-lock.json)逐项复核。上游脚本从原机器缓存选择该模型，未记录论文当时实际使用的提交，当前固定版本只对本地重建负责。
- [实现](./__init__.py)的 `retrieval.identity()` 校验权重、本地实现、依赖版本和校验清单，返回可存档的字典。`retrieval.build()` 构建进程内单例。并发作业仅在调用原生向量排序时排队，CPU 运算和跨算子调度均设置为 1 线程。各次检索不共享任务记忆或候选。缺文件、版本变动、排名值非有限均报错，不会退回词面检索或预设顺序。
- [合成验证入口](verify.py)沿用正式评测启动器中的离线保护，并禁止题库访问。使用真实向量和合成查询，检查近义文本排名、12 个工作线程、维度和归一化，以及手写语义回执经过 CUPMem 实际写入、检索、级联的结果。实际 GPT 调用由正式评测端单独记录。本项不评价基准性能。
- 在当前目录复核。与正式运行一致，请用旧项目 Python 执行最后一步。

~~~zsh
../../对照方法/StateGraph/.venv/bin/python -IB lock_materials.py model
../../对照方法/StateGraph/.venv/bin/python -IB lock_materials.py wheels
../../对照方法/StateGraph/.venv/bin/python -IB verify.py
~~~

若需在同平台新副本重建，使用已保留的 Apple Silicon 安装包及[逐包校验值](requirements.lock)，在新副本的 retrieval 目录操作。原目录无需重装。

~~~zsh
../../对照方法/StateGraph/.venv/bin/python -IB -m venv .venv
.venv/bin/python -IB -m pip --isolated --disable-pip-version-check --no-cache-dir install --no-index --find-links=wheels --require-hashes --only-binary=:all: -r requirements.lock
.venv/bin/python -IB -m pip --isolated --disable-pip-version-check check
~~~
