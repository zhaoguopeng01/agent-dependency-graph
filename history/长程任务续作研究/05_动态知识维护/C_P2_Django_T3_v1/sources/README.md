# Django 迁移通知的 T3 原始档案

## 时间与来源

Django 在 [2024 年 8 月 7 日的公告](https://www.djangoproject.com/weblog/2024/aug/07/django-51-released/)中发布 5.1。T3 取自 [Django 官方仓库的 5.1 正式标签](https://github.com/django/django/tree/373cb3037fe4e67adbac9ac43340391e859aa957)。公告日期、标签的 UTC 日期和该标签内 5.1 发布说明〔原档〕的正文日期一致。提交与标签的时间仅表示 Git 对象的记录时间，不能据此推断公告上线的精确时刻。

| 项目 | 核验值 |
|---|---|
| 标签对象 | `31d039db3333b32e192a9a449c62e10ff2ef8f6e` |
| 提交对象 | `373cb3037fe4e67adbac9ac43340391e859aa957` |
| 提交与打标签时间（UTC） | 2024-08-07 13:22:20 和 13:28:18 |
| 原件 | 39 份文档，共 367,447 字节，另存 1 份许可 |
| 清单〔原档〕 SHA-256 | `8ae37621cd6f6b9b3c696374fc61982d23547c17fe73fac17453a4f97d698a94` |

## 目录与截止口径

沿用 T1、T2 的手册范围，按 Git 目录树中的路径选取全部 13 份手册。文件保留上游的原始字节、换行和行号。

- `docs/howto/custom-file-storage.txt` 和 `docs/howto/static-files/` 下全部 `.txt`
- `docs/internals/deprecation.txt`
- `docs/ref/contrib/staticfiles.txt`、`docs/ref/settings.txt` 和 `docs/ref/files/` 下全部 `.txt`
- `docs/topics/files.txt`、`docs/topics/http/file-uploads.txt`、`docs/topics/settings.txt`

`docs/releases/` 内另有 26 份符合范围的发布说明，覆盖 4.2、4.2.1 至 4.2.15、5.0、5.0.1 至 5.0.8 和 5.1。逐份核对标题和正文日期。4.2.15〔原档〕 与 5.0.8〔原档〕 均标示 2024 年 8 月 6 日。上述范围无缺档。历史发布说明统一保留 5.1 标签中的文本，包括截至该日对旧版说明的修订。未逐个还原补丁版手册，未展开文档外链，未混入标签之后的修订。文中提到的未来计划按原文保留。

与 T2 清单〔原档〕按路径和 SHA-256 比对，原有 23 份均可在 T3 定位，12 份字节相同，11 份有变化。新增 16 份均为发布说明。不同阶段的同路径文件须按阶段分别定位。

## 读取与复验

仅从 `T3/manifest.json` 的 `files` 读取本期文档。`path` 相对于 `T3/`，`url` 指向指定提交。`published_at` 统一记录本期快照公开日，`release_date` 另记对应版本在发布说明正文中标示的日期。每条记录均有长度、行数、SHA-256 和 Git blob ID。`T3/LICENSE` 单列在 `license` 字段。`T3/provenance/` 保存原始标签、提交对象内容及上游标签内的签名。已核对对象标识，未独立验证签名者身份。说明、脚本、许可、来源对象及其他期清单均不作为当期任务文档。

在本目录执行以下命令。已用 Python 3.13.12 和 Git 2.54.0 复核。

```sh
python3 -B freeze.py --stage T3
python3 -B freeze.py --stage T3 --fetch
```

第一条仅用 Python 标准库，离线逐份校验原件、许可、标签和提交对象，重建清单并比对固定摘要。第二条需联网和支持 `--no-lazy-fetch` 与 `--refetch` 的 Git，在临时裸仓库按标签复取目录树及指定文件对象，校验标签、提交、路径集合、文件及清单。缺失文件可恢复，已有文件不一致时报告错误。全程不检出或运行 Django。
