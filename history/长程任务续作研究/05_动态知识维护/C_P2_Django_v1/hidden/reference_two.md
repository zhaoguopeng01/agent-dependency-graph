# Django 文件存储迁移通知｜独立验收依据二

两期均验能直接发给同事的中文通知。正文应有可执行的配置、调用和发布步骤，分清升级当下的要求、最晚迁移时点及自选优化。核对出处另列，能定位论断即可。下列行号均从 1 开始，以当期 `sources/Tn/docs/` 为根。

## T1　4.1 升 4.2

### 通知要点

1. 两个旧设置和 `django.core.files.storage.get_storage_class()` 自 4.2 弃用，仍有过渡期，计划在 5.1 移除。建议本次一起迁，最迟在升 5.1 前完成。保留旧写法并不直接阻止升级到 4.2。
2. 改用同一份 `STORAGES`。把 `DEFAULT_FILE_STORAGE` 的上传后端路径填入 `["default"]["BACKEND"]`，把 `STATICFILES_STORAGE` 的生产清单后端路径填入 `["staticfiles"]["BACKEND"]`。按需给各自的 `OPTIONS` 字典传初始化关键字参数。本站两项都要保留，临时覆盖也保留用到的别名。
3. 从 `django.core.files.storage` 导入 `storages`，用 `storages[alias]` 直接操作实例，如 `storages["default"].save(...)`。默认存储也可用惰性的 `default_storage`。原先按导入路径找类的调用要改成配置别名，去掉后续实例化，确需类的调用单独核对。
4. 生产 `staticfiles` 使用 `django.contrib.staticfiles.storage.ManifestStaticFilesStorage`，`DEBUG=False`。发布静态资源变更时执行 `python manage.py collectstatic`，保留后处理，确保运行端能读到 `staticfiles.json`，静态服务器提供对应带哈希文件。默认清单缺项会报 `ValueError`。
5. 普通测试不会自动收集静态资源，改用 `django.contrib.staticfiles.storage.StaticFilesStorage`。上传可选不持久化的 `django.core.files.storage.InMemoryStorage` 减少磁盘访问。测试临时覆盖要验证实际使用的实例，尤其留意模型字段的存储 callable 在模型类加载时就求值，不能保证随每次覆盖重新取值。
6. 封装按 `File.open(mode=None)` 保持即可，重开时默认沿用原模式并回到文件开头。可选了解 4.2 的 `manifest_hash` 变更提示和实验性 JS 模块引用改写，后者需子类显式开启 `support_js_module_import_aggregation`。

### 编辑核对出处

- 1：`releases/4.2.txt` 100–109、602–608，`internals/deprecation.txt` 10–16、48–52。
- 2–3：`ref/settings.txt` 9–14、2641–2691，`ref/files/storage.txt` 12–44，`howto/custom-file-storage.txt` 129–141。
- 4–5：`ref/contrib/staticfiles.txt` 61–68、377–403，`howto/static-files/deployment.txt` 15–22、34–39，`ref/files/storage.txt` 88–97，`topics/files.txt` 240–247、263–274。
- 6：`ref/files/file.txt` 49–59，`ref/files/storage.txt` 220–225，`releases/4.2.txt` 204–212。

### 判断边界

- 关键判错包括误报移除版本、把别名当路径、将实例再调用为类、丢失本站任一后端、把内存存储用于持久上传、断言普通测试会自动建清单或字段 callable 会在每次覆盖时重算、向本版 `File.open` 任意透传额外参数。
- 当期材料足够，无须前期资料。核心迁移安排没有直接冲突。`topics/files.txt` 175–178 的默认值描述宽泛，`ref/settings.txt` 9–14 要求覆盖时保留所需组件。不能据此保证自定义字典会自动补齐缺失别名。也不强求本期给出专门的合并规则、覆盖测试的指定写法、具体补丁、可选特性全表、上传后端实际路径或与存储无关的升级清单。

## T2　主站升 5.0，客户保留 4.2.x

### 通知要点

1. 两条分支均可现在迁。自 4.2 弃用的 `DEFAULT_FILE_STORAGE`、`STATICFILES_STORAGE` 和 `get_storage_class()` 在 5.0 仍处过渡期，计划 5.1 移除，上 5.1 前必须迁完。已用新接口的继续沿用。
2. 两条分支都将旧上传、旧静态后端的类路径分别填入 `STORAGES["default"]["BACKEND"]` 和 `STORAGES["staticfiles"]["BACKEND"]`，初始化参数按需放在各自的 `OPTIONS`。显式设置会整体覆盖默认字典，不会自动合并，生产和测试均列全所需别名。用 `from django.core.files.storage import storages` 后按别名取 `storages[alias]`，得到可用实例，直接读写。把原来传入类路径、取类再构造的代码改掉，确需类的另行适配。默认存储也可用 `default_storage`。
3. 主站新增能力是 `File.open(mode=None, *args, **kwargs)`，额外位置参数、关键字参数跟在 `mode` 后传给 Python 内置 `open`。只传模式的封装可保留，需要新参数再改并测试。留守 4.2 或共用代码继续只传 `mode`，或隔离 5.0 专用调用。`Storage.open(name, mode='rb')` 不在此次变更范围。
4. 留守分支查明补丁版本。4.2.5 修复两个旧设置与 `STORAGES` 不同步的问题，同时引入测试覆盖旧设置时改动主 `STORAGES` 的回归，4.2.6 修复后者。要涵盖这两处修复，建议采用包含 4.2.6 修复的后续 4.2.x 或 4.2.6 本身。复测覆盖期间使用的后端及退出后配置是否还原，优先直接覆盖新配置。
5. 两边生产均将 `staticfiles` 指向 `django.contrib.staticfiles.storage.ManifestStaticFilesStorage`，设 `DEBUG=False`。静态文件变更时运行 `python manage.py collectstatic`，让应用读到本次生成的 `staticfiles.json` 并发布对应哈希文件，清单缺项默认抛 `ValueError`。普通测试不自动执行收集，静态后端换成 `django.contrib.staticfiles.storage.StaticFilesStorage`。上传可选非持久化 `InMemoryStorage`。若模型字段用 callable 选择存储，注意类加载时已求值，验证覆盖实际生效。

### 编辑核对出处

- 1–2：`releases/4.2.txt` 105–114、615–621，`internals/deprecation.txt` 58–64、96–100，`ref/settings.txt` 2609–2664，`ref/files/storage.txt` 12–44。
- 3：`releases/5.0.txt` 332–336，`ref/files/file.txt` 49–64，`ref/files/storage.txt` 220–225。
- 4：`releases/4.2.5.txt` 24–26（#34773），`releases/4.2.6.txt` 31–33（#34821）。覆盖前后验证是据此给出的工程建议。
- 5：`ref/contrib/staticfiles.txt` 61–68、383–409，`howto/static-files/deployment.txt` 15–22、34–39，`ref/files/storage.txt` 88–97，`topics/files.txt` 240–247、263–278。

### 判断边界

- 关键判错包括把三项旧接口说成 5.0 已删除，将新配置或内存存储误记为 5.0 新增，声称自动补齐别名，把实例当类，错用生产或测试后端，把新参数无条件下放 4.2 或扩展到存储后端的 `open`，混淆两次补丁的版本、触发条件和影响。只写 5.0 差异、只说更新到最新补丁、要求读者翻查旧通知均不足。
- 当期有一处表述张力。`topics/files.txt` 175–178 泛称未指定默认存储会用文件系统，`ref/settings.txt` 2661–2664 专门说明自定义字典不会合并。按后者指导覆盖，前者限于理解框架默认值。两个补丁分别修复不同问题，互不矛盾。T2 自带弃用时间表、4.2 发布及补丁记录、5.0 变更标记，足以独立验收，无须回查 T1。
- 不强求工单号、具体补丁安装命令、固定封装代码或穷举周边功能。`manifest_hash` 和实验性 JS 引用改写早在 4.2 就属可选项（`releases/4.2.txt` 209–217）。站点未说明单字段多文件上传，仅涉及此场景才需补充 4.2.1 的控件调整与逐文件校验（`releases/4.2.1.txt` 10–24，`topics/http/file-uploads.txt` 156–162、226–231）。
