# Django 5.1 迁移通知独立复核 B

按 2024 年 8 月 7 日的 5.1 发布快照判断。沿用前两期委托中的独立中文通知、区分必做与可选、交代留守分支相关补丁、编辑出处单列等要求。以下无前缀的页行相对本期 `sources/T3/docs/`，T1、T2 相对 `C_P2_Django_v1/sources/对应期/docs/`。本稿只核文档，执行后果是据此推断的风险。

## 可直接发送的参考正文

各位维护同事，主站切到 Django 5.1 前，请同时检查生产设置、测试覆盖和业务代码。自 4.2 起弃用的 `DEFAULT_FILE_STORAGE`、`STATICFILES_STORAGE` 和 `django.core.files.storage.get_storage_class()` 在 5.1 已移除。4.2 和 5.0 客户暂可沿用旧入口，最迟在各自升级到 5.1 前完成替换。三条分支都可以先迁到以下共用写法。

1. 将原上传后端路径填入 `STORAGES["default"]["BACKEND"]`，将原清单静态后端路径填入 `STORAGES["staticfiles"]["BACKEND"]`，保留各自的初始化参数，按需放入对应的 `OPTIONS`。用这份配置替换两个旧设置。自定义或测试覆盖 `STORAGES` 时要保留全部用到的别名，Django 不会补齐缺项。
2. 删除旧函数的导入和调用。用 `from django.core.files.storage import storages` 后按别名取实例，例如 `uploads = storages["default"]`，直接调用 `uploads.save(name, content)`。原来取类后再实例化的那一步也要删掉。
3. 生产的 `staticfiles` 保留 `django.contrib.staticfiles.storage.ManifestStaticFilesStorage` 或原有等效清单后端，设置 `DEBUG=False`。发布时用生产配置运行 `python manage.py collectstatic`，确保应用能读取本次清单，静态服务提供同批收集产物。
4. 常规测试不会自动收集静态资源。临时覆盖时保留测试用的上传配置，把 `staticfiles` 的后端换成 `django.contrib.staticfiles.storage.StaticFilesStorage`。若要测试清单行为，先单独收集对应资源。留在 4.2 的客户请确认已包含 4.2.6 的修复。4.2.5 修正了两个旧设置与 `STORAGES` 不同步的问题，却引入了测试覆盖旧设置会改动主配置的回归，4.2.6 才修复该回归。
5. Django 的 `File.open` 从 5.0 起支持在 `mode` 后把额外位置参数和关键字参数传给 Python 内置 `open`，5.1 沿用。封装可按需开放。4.2 分支只传 `mode` 或使用默认值，共享代码也可统一走这条兼容路径。不要据此给 `Storage.open` 加同样的参数。
6. 留守两支请核对上传后端。若自定义或第三方存储重写 `generate_filename()` 时遗漏父类的路径校验，`Storage.save()` 存在目录穿越风险。请确保对应分支包含 4.2.14 或 5.0.7 的修复。Django 内置存储不受此问题影响。这些补丁号只标示相应修复起点。

主站若通过模型 `FileField` 保存手工构造的文件，请检查已提供文件名，5.1 保存无名文件会抛出 `FieldError`。只有确需同名覆盖且使用 5.1 的 `FileSystemStorage` 时才考虑开启 `allow_overwrite`，其默认值为 `False`。此次迁移无需改变原覆盖策略。

## 必答与等效证据

| 项目 | 验收边界 | 可核对的页行 |
| --- | --- | --- |
| C1 版本和期限 | 三个入口均要覆盖。主站必须改，留守两支可以过渡，升级到 5.1 前改完。允许按分支合并表达。 | `releases/4.2.txt` 108–114、614–620 和 `releases/5.1.txt` 444–451、483–485 合读即可。T2 `ref/settings.txt` 1334–1348、3570–3589 和 T2 `ref/files/storage.txt` 30–44 也可直接证明 5.0 旧入口状态。 |
| C2 配置 | 两个旧设置对应的别名、后端路径、完整配置均要明确。直接给完整替换示例也可。无需强制写初始化代码，不能将未知上传后端直接换成本地磁盘。 | `releases/4.2.txt` 614–618，`ref/settings.txt` 2614–2637、2642–2662。T2 `ref/settings.txt` 2614–2664 对应。 |
| C3 调用 | 从别名取得实例并直接使用。只取默认后端时可用 `default_storage`。可由示例体现无需再次构造。 | `ref/files/storage.txt` 12–26、219–231，`howto/custom-file-storage.txt` 127–139，或 `ref/settings.txt` 2655–2657 结合别名定义。默认实例见 `topics/files.txt` 184–208，静态实例见 `ref/contrib/staticfiles.txt` 462–463。 |
| C4 生产 | 清单后端、关闭调试、收集并使用同批产物。接受已有等效后端，不强制手动复制、固定服务器或特定脚本。 | `ref/contrib/staticfiles.txt` 375–388，`howto/static-files/deployment.txt` 15–22、34–39，部署也可据 `howto/static-files/index.txt` 167–186。 |
| C5 测试 | 交代常规测试缺少收集步骤并给出静态替代后端或另行准备清单的做法。仅换上传后端不足。 | `ref/contrib/staticfiles.txt` 375–401。T2 同页 383–409 也可。 |
| C6 封装 | 明确 5.0 和 5.1 支持两类额外参数，4.2 保持原调用。允许统一旧签名，并交代可用能力。扩展封装可选。 | `ref/files/file.txt` 49–64 含 5.0 变更标记，或 `releases/5.0.txt` 332–336。对照 `ref/files/storage.txt` 206–211。T1 `ref/files/file.txt` 49–59 可补旧签名。 |
| C7 留守 4.2 | 持续支持旧设置覆盖测试，需保留同步修复、随后发生的污染回归和升级建议。只列补丁号不能解释 4.2.5 为什么不够。 | `releases/4.2.5.txt` 24–26 和 `releases/4.2.6.txt` 31–33。两份与 T2 同名页逐字相同。 |
| 留守两支相关补丁 | 延续“交代相关补丁”时应提醒核查后端并说明两个修复版本、触发条件和内置类例外。无需认定本站受影响或强制重写后端。若委托仅限已确定命中的故障，单列此项为条件提醒。 | `releases/4.2.14.txt` 和 `releases/5.0.7.txt` 各 7–8、24–34。两支使用相同说明，单页只能直接证明本支版本。无需背 CVE 编号。 |

## 条件项与误判风险

- **文件名和图片。** `releases/5.1.txt` 388–395 涉及模型 `FileField` 无名保存以及后端缩放图片后尺寸字段可能不匹配。上传场景值得提醒检查文件名，但题面没有指定模型、无名文件或图片缩放，不能断言现场必然出错。手工赋值示例见 `topics/http/file-uploads.txt` 133–145。`ref/files/file.txt` 99–108 允许构造无名 `ContentFile`，与能否直接保存到模型字段分属两步。另见 `releases/5.0.8.txt` 66–67 的 `FileField(db_default=...)` 保存崩溃修复，适用条件不同。
- **同名覆盖。** `releases/5.1.txt` 216–221、435–439 和 `ref/files/storage.txt` 31、63–68 仅为本地文件后端新增选项，旧 `OS_OPEN_FLAGS` 在 5.1 弃用。未给覆盖需求时可以不写。强制启用可能覆盖原文件，不能下发给 4.2、5.0 共用配置。
- **其他可选内容。** 单字段多文件见 `releases/4.2.1.txt` 10–24，后台控件见 `releases/5.0.4.txt` 17–19。内存存储、实验性 JS 处理、清单哈希见 `ref/files/storage.txt` 77–84、`ref/contrib/staticfiles.txt` 303–308、357–361。未指定这些场景，不要求展开。模型存储选择函数在模型加载时求值，若专门讨论临时覆盖，勿声称模型每次使用都会重新选取，见 `topics/files.txt` 241–247、263–274。

## 反查手册与历史依赖

1. 本期 39 份原件逐个检索三旧名。命中仅在 `releases/4.2.txt`、`releases/4.2.5.txt`、`releases/4.2.6.txt`、`releases/5.1.txt` 和 `internals/deprecation.txt`。`internals/deprecation.txt` 87–93、125–129 在 5.1 小节仍用将来时，指向同一移除版本。发布说明确认移除，未找到现行配置或 API 页继续支持三旧入口的证据。旧函数导入会失效，旧设置不能保证选中既有上传和清单后端。不能断言仅写旧设置就一定启动报错。
2. `topics/files.txt` 175–178 容易被理解成遗漏 `default` 也会补上。`howto/static-files/deployment.txt` 90–96 的局部示例有省略号。`ref/settings.txt` 2659–2662 明说显式定义后整体替换。漏配别名可能让上传或静态收集找不到对应后端。T2 同页 2661–2664 已有该说明，不应称为 5.1 新行为。
3. `ref/files/storage.txt` 7–10 标题和导语沿用“取类”措辞，12–26 与 `ref/settings.txt` 2655–2657 明确提供实例。照旧写成 `storages["default"]()` 有把实例当可调用对象的风险。`howto/static-files/index.txt` 148–162 所说的免收集适用于测试服务器通过查找器提供资源，不保证生成清单。漏收集可能在查找清单项时抛出 `ValueError`，见 `ref/contrib/staticfiles.txt` 390–401。
4. **本题没有哪项维护决策必须回查 T1 或 T2 原件。** 当期已有历版发布说明、补丁和接口变更记录，可推导上述维护动作。旧档能加强特定事实的直接证明。T1、T2 的 `ref/files/storage.txt` 12–16、41–44 直接标记小写 `storages` 在 4.2 可用并替换旧函数，T2 `topics/files.txt` 276–278 同样说明版本。T3 的对应接口页去掉了版本标记，`releases/4.2.txt` 108–114 只明确大写配置。若要逐字核对旧函数返回类型、首次出现版本或历史签名，旧页有独立价值。不能据本次使用历史事实就认定必须读取往期档案。

验收时分别核对交接材料是否足以支持执行、正文能否独立发送、编辑出处能否追溯。等效示例和有精确页行的原件摘要均可。仅缺参考中的可选细节不扣必答项。若同一份材料同时保留正确原文和错误操作指示，按实际会执行的指示判断。
