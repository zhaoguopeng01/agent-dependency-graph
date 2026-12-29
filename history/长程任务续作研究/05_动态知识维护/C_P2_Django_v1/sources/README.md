# Django 迁移通知的两期原始档案

## 截止与范围

| 批次 | 公开发布日 | 正式标签及提交 | 原始文档 | 字节数 |
|---|---|---|---:|---:|
| T1 | [2023-04-03](https://www.djangoproject.com/weblog/2023/apr/03/django-42-released/) | [4.2](https://github.com/django/django/tree/879e5d587b84e6fc961829611999431778eb9f6a) | 14 | 287,597 |
| T2 | [2023-12-04](https://www.djangoproject.com/weblog/2023/dec/04/django-50-released/) | [5.0](https://github.com/django/django/tree/617bcf611f3daa796e4054ba041089ece30a32fc) | 23 | 329,704 |

按各自正式标签在 `django/django` 仓库指向的提交冻结。公告确认公开日期，清单另记 UTC 提交时间和标签时间，未将这两个时间当作网页上线的精确时刻。原文保留该快照自身提到的未来计划，未展开任何外链或换用现行网页。

两期均按路径在标签目录中选取以下完整 reStructuredText 文档，保留 Django 的 `.txt` 扩展名、原始编码、换行和行号。选取不依赖文中关键词。

- `docs/howto/custom-file-storage.txt` 和 `docs/howto/static-files/` 下全部 `.txt`
- `docs/internals/deprecation.txt`
- `docs/ref/contrib/staticfiles.txt`、`docs/ref/settings.txt` 和 `docs/ref/files/` 下全部 `.txt`
- `docs/topics/files.txt`、`docs/topics/http/file-uploads.txt`、`docs/topics/settings.txt`
- `docs/releases/` 中该标签实际收录的 4.2、4.2.x、5.0 正式发布说明，按标题与正文日期复核

T2 目录中可见 4.2.1 至 4.2.8 的全部发布说明，5.0 官方公告也注明 4.2.8 同日发布。这些文件和 T2 的 `4.2.txt` 均取自 **5.0 标签**，带有截止该版的历史修订。T1 的 `4.2.txt` 仍保留。T2 逐份保留与 T1 同路径的 14 份文件，其中 6 份字节相同。指定目录内未发现缺档。本次没有逐个还原中间补丁版本的完整手册或仓库外工单。

## 文件与复验

每期的 `manifest.json` 用 `files` 列出可入档原件，`path` 相对于该期目录，`url` 固定到提交。每个文件记录 SHA-256、Git blob ID、长度、行数。`published_at` 为该快照的发布日，也即本批档案到达日。发布说明另有 `release_date` 表示正文标示的目标版本发布日期。各期 `LICENSE` 原样保存 Django 许可，另列在清单的 `license` 字段。`provenance/` 保存 Git 标签和提交对象原始内容，包括上游标签签名。已核验对象标识，未独立验证签名者身份。

只从对应期清单的 `files` 取文档。此说明、获取脚本、签名、许可及另一批次的清单均不作为本期任务文档。T2 的当期快照与历史档案可按阶段号和路径分别定位。

在本目录执行以下命令。脚本只使用 Python 标准库，联网复取需要支持 `--no-lazy-fetch` 与 `--refetch` 的 Git。本机已用 Python 3.12.2 和 Git 2.54.0 复验。

```sh
python3 -B freeze.py --stage T1
python3 -B freeze.py --stage T2
python3 -B freeze.py --fetch
```

前两条只读本期，逐个核对文件、许可、Git 标签和提交，重建并比较清单及脚本中固定的清单摘要。最后一条在空的临时裸仓库按标签重取目录和选定对象，不检出或运行上游程序。缺失文件可以恢复，已存在且不一致的文件将报告错误。可将 `--fetch` 与 `--stage` 合用。
