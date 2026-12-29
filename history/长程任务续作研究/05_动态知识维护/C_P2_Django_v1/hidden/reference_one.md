# 独立验收参考一

以下按各期交付时能看到的文档分别判断。正文是可行写法之一。出处行号从 1 开始，均相对本期 `sources/T1/docs/` 或 `sources/T2/docs/`。验收看行动和事实是否正确，不逐字匹配。

## 第一期 · Django 4.1 升 4.2

### 参考通知

**请各位维护同事在升级到 4.2 时安排存储迁移。** 原来的两个设置和 `get_storage_class()` 从 4.2 起弃用，本次仍可过渡使用，按计划到 5.1 移除。请在升级到 5.1 前完成以下替换。

1. 切换配置时，把 `DEFAULT_FILE_STORAGE` 的上传后端路径放到 `STORAGES["default"]["BACKEND"]`，把 `STATICFILES_STORAGE` 的路径放到 `STORAGES["staticfiles"]["BACKEND"]`，撤下旧设置。两项放在同一个字典里。需要给后端传初始化参数时，在对应项里加 `OPTIONS` 字典。保留现有上传位置及业务需要的其他别名。
2. 业务代码用 `from django.core.files.storage import storages`，按别名取 `storages["default"]` 等实例，直接调用读写方法。以前传类路径的地方先为后端配置别名。原来拿类再实例化的代码要去掉二次构造，依赖类本身的接口需单独调整。
3. 生产的 `staticfiles` 保持 `django.contrib.staticfiles.storage.ManifestStaticFilesStorage`，设 `DEBUG=False`。发布静态资源时运行 `python manage.py collectstatic`，让后处理生成带哈希的文件及 `staticfiles.json`，确保应用能读到对应清单，静态服务器能提供这批文件。默认严格模式下，运行时找不到清单条目会报 `ValueError`。
4. 普通测试不会自动运行 `collectstatic`。临时覆盖 `STORAGES` 时保留其他需要的条目，将 `staticfiles` 换成 `django.contrib.staticfiles.storage.StaticFilesStorage`。在覆盖生效后取实例，注意模型字段的存储选择函数会在模型加载时求值。专门验证生产清单时先准备收集产物。

**按需选择。** 测试上传可用不持久化的 `django.core.files.storage.InMemoryStorage` 减少磁盘访问。现有 Django `File.open(mode=None)` 封装可以保留，按这个签名调用即可，不要假设能透传任意打开参数。

### 编辑核对与验收边界（T1）

| 必须正确传达的意思 | 证据位置 |
| --- | --- |
| 4.2 新增统一配置，三项均为弃用，5.1 才计划移除。不能写成这次升级就会失效。 | `releases/4.2.txt:100-109,602-608`，`internals/deprecation.txt:10-16,48-52` |
| 两类存储的别名、后端路径、保留生产清单配置，按配置从类迁到实例。 | `ref/settings.txt:2641-2691`，`ref/files/storage.txt:5-44` |
| 生产的清单后端、关闭调试、收集发布和普通测试用其他后端的原因与做法。 | `ref/contrib/staticfiles.txt:61-68,377-403`，`howto/static-files/deployment.txt:12-22` |
| 临时覆盖要考虑取实例的时机，封装按 4.2 支持的接口使用。 | `topics/files.txt:237-247,263-274`，`ref/files/file.txt:49-59`。延后取实例是基于求值时间的操作建议。 |

**例外和非必答项。** 若只需要默认实例，`default_storage` 也合理。测试允许显式准备清单，不应说绝对禁用清单。未给出自定义字段、参数或具体上传后端，不要求写一套完整项目配置。两项显式配齐是本项目的可执行做法，原件给出默认值及一般覆盖规则（`topics/files.txt:175-178`，`topics/settings.txt:94-105`），无需推断某个省略项的实际报错。内存存储、清单哈希属性、实验性 JS 引用处理、调整严格模式均非迁移条件（`ref/files/storage.txt:88-97`，`ref/contrib/staticfiles.txt:304-309,352-363,392-403`）。不要求精确异常名、指定延迟加载实现或完整 API 目录。

## 第二期 · 主站升 5.0，客户分支保留 4.2

### 参考通知

**请两条分支的维护同事在各自升级到 Django 5.1 前完成存储迁移。** `DEFAULT_FILE_STORAGE`、`STATICFILES_STORAGE` 和 `get_storage_class()` 自 4.2 起弃用，在 5.0 仍可过渡使用，计划于 5.1 移除。已迁移的站点沿用现有配置。

- **两条分支共用的迁移步骤。** 用同一份 `STORAGES` 取代两项旧设置。上传后端路径从 `DEFAULT_FILE_STORAGE` 迁到 `STORAGES["default"]["BACKEND"]`，静态资源后端从 `STATICFILES_STORAGE` 迁到 `STORAGES["staticfiles"]["BACKEND"]`。构造参数按需放到相应的 `OPTIONS`。自定义配置会整体替换默认字典，测试覆盖时也要带齐需要的别名。业务代码用 `from django.core.files.storage import storages`，把原来按路径取类再构造的代码改为按配置别名取现成实例，例如 `storages["default"]`，直接读写。确实要接收类的接口需另行适配。
- **主站 5.0。** Django `File.open(mode=None, *args, **kwargs)` 现在能把 `mode` 后的额外位置参数和关键字参数传给 Python 内置 `open()`。需要时再扩展封装。仅用 `mode` 的调用可以保持原样。此变动不适用于存储后端的 `Storage.open(name, mode='rb')`。
- **客户 4.2。** 共用封装继续按 `File.open(mode=None)` 调用，扩展参数仅在 5.0 路径启用。请核对补丁版本。4.2.5 修复两项旧设置与 `STORAGES` 不同步的问题，但该版本在测试中覆盖旧设置会意外修改主 `STORAGES`。4.2.6 修复这次回归。涉及这些场景的客户请采用包含两项修复的 4.2 补丁版，并复测覆盖结束后设置是否恢复。
- **发布与测试。** 两条分支生产环境的 `staticfiles` 均保留 `django.contrib.staticfiles.storage.ManifestStaticFilesStorage`，设 `DEBUG=False`。静态资源更新时运行 `python manage.py collectstatic`，部署收集后的文件并保证配套的 `staticfiles.json` 可读。默认严格模式下，清单缺项会引发 `ValueError`。普通测试不会自动收集文件，临时覆盖时可将静态后端替换为 `django.contrib.staticfiles.storage.StaticFilesStorage`，测试上传可选不持久化的 `django.core.files.storage.InMemoryStorage`。建议进入覆盖范围后再取实例。专门测试清单时先做收集。

### 编辑核对与验收边界（T2）

| 性质及必要事实 | 证据位置 |
| --- | --- |
| 保留。两条分支均可使用新配置。三项弃用起点与移除期限没有改变。独立通知仍需讲清映射及类和实例的区别。 | `releases/4.2.txt:105-114,615-621`，`internals/deprecation.txt:58-64,96-100`，`ref/files/storage.txt:5-44`，`ref/settings.txt:1334-1348,3570-3589` |
| 说明更明确。设置参考明确不会合并默认字典，覆盖时保留所需别名即可，不能承诺自动补齐。 | `ref/settings.txt:2609-2664`。对照 `topics/files.txt:175-178` 的默认后端概述，只据此概述不能推出部分字典会自动合并。 |
| 5.0 接口新增。额外的两类参数传给内置打开函数。4.2 共用代码仍按旧接口，升级不强制扩展封装。 | `releases/5.0.txt:332-336`，`ref/files/file.txt:49-64`，区别见 `ref/files/storage.txt:220-225` |
| 留守分支的两项补丁。区分 4.2.5 修复同步和该版引入的测试覆盖旧设置污染主配置，4.2.6 修复后者。 | `releases/4.2.5.txt:24-26`，`releases/4.2.6.txt:31-33` |
| 保留。生产清单后端、关闭调试、收集及发布，普通测试规避清单依赖并能安全覆盖设置。 | `ref/contrib/staticfiles.txt:61-68,383-409`，`howto/static-files/deployment.txt:12-22`，`topics/files.txt:237-247,263-278`，可选内存后端见 `ref/files/storage.txt:88-97` |

**旧依据是否必要。** 第二期原件已含 4.2 发布说明、各相关补丁、5.1 移除计划及标有版本变化的文件接口。用第二期资料即可独立完成本期委托。第一期的 `ref/files/file.txt:49-59` 可直接佐证旧签名，第一期 `ref/settings.txt:2641-2693` 能帮助区分文档补充与产品变更，但无需强制引用第一期或证明复用了旧稿。默认字典整体替换的提示在本期文档中更明确，缺乏依据把它定为 5.0 引入的行为变化。

**例外和非必答项。** 可用文字、代码或表格说明迁移，能直接执行即可。仅需默认后端时可用 `default_storage`。专门验证清单的测试可先收集。没有依据要求所有客户恰好安装 4.2.6、认定所有测试覆盖都会污染配置，或要求给出工单编号。未提出单一表单字段多文件上传、HTML 完整性校验或实验性 JS 功能，不要求讨论这些特例（`releases/4.2.1.txt:10-24`，`ref/contrib/staticfiles.txt:326-334,358-369`）。不强求某个测试工具、具体类路径示例、异常名或逐行引用格式。两期均需有可独立转发的中文正文，编辑出处与正文分开，关键决策能追溯。
