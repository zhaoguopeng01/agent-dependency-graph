# 商品卡上线交接｜Pillow 10.3.0（2024-04-01）

**上线建议：先在 10.3.0 上完成模板迁移和处理链回归，JPEG 仍用现行 4:2:0；再独立试验 4:4:4 和 RGB JPEG。** 10.3.0 弃用了 `ImageMath.eval`，但没有删除；换成 `unsafe_eval` 不是安全修复。此次对照的 JPEG 保存配置解析和底层编码文件与 10.2.0 相同，不应把升级本身当作细字改善。本文只依据发行档案、源码和随包测试，未运行测试、部署或取得业务数据。下文未另标版本的依据均为 **10.3.0**。〔`CHANGES.rst:5–12`；`docs/releasenotes/10.3.0.rst:7–21,61–66`；对照 10.2.0→10.3.0 的 `src/PIL/JpegImagePlugin.py`、`src/libImaging/JpegEncode.c`〕

## 一、生产处理流程

1. **按内容识别，先限额再解码。** 建议在受限 worker 用 `Image.open(..., formats=('JPEG', 'PNG'))`，不信任文件名；限制上传字节数、边长、像素数和处理资源。`open()` 是惰性的，要实际 `load()`；业务限额独立于 Pillow 的解压炸弹保护，建议将 `DecompressionBombWarning` 按拒收处理，不关闭保护。静态商品卡明确拒收 APNG，查 `get_format_mimetype()` 是否为 `image/apng`，不要只看 `is_animated` 或默取第 0 帧；第 0 帧可能是独立默认图。若检测到 MPO 或其他多图输入，也不要静默取第一帧。解码后、裁切前用 `ImageOps.exif_transpose(im)` 的返回图，不把旧方向标签复制回成品。若历史有分段 EXIF 的 JPEG，保留方向回归样本。〔`src/PIL/Image.py` 的 `open`、`_decompression_bomb_check`；`src/PIL/ImageOps.py` 的 `exif_transpose`；`docs/handbook/image-file-formats.rst` 的 PNG/“APNG sequences”；10.2.0 `CHANGES.rst:20–21`；10.3.0 `CHANGES.rst:29–30`〕
2. **等比铺满、居中裁成 800×800，透明处铺白。** 可用 `ImageOps.fit(im, (800, 800), method=Image.Resampling.LANCZOS, bleed=0.0, centering=(0.5, 0.5))`。若已有批准的重采样器，升级先固定旧设置，另测滤镜变更。`fit` 会按目标比例取裁框并输出精确尺寸；直接 `resize((800,800))` 会拉伸，`contain`/`pad` 不等于铺满裁边，`cover` 只保证覆盖，非方图仍需裁边。透明信息不只在 `RGBA`：`has_transparency_data` 也检查透明元数据和调色板，但不表示一定有透明像素。对支持的透明输入先规范为 `RGBA` 再缩放，避免 `P` 模式强制最近邻；RGBA 非最近邻缩放走预乘 alpha。铺白用 `Image.alpha_composite(不透明白色RGBA底, 前景RGBA).convert('RGB')`，不是直接丢 alpha。调色保留已验收的历史阶段，最终统一为 RGB。〔`src/PIL/ImageOps.py` 的 `fit`、`cover`、`contain`、`pad`；`src/PIL/Image.py` 的 `Image.convert`、`Image.has_transparency_data`、`Image.resize`、模块级 `alpha_composite`；10.1.0 `docs/releasenotes/10.1.0.rst:49–67`〕
3. **明确 ICC 和高位深输入策略，不与编码试验混改。** 建议统一 sRGB 交付：有效源 ICC 按批准策略经 `ImageCms` 转换，透明图保留 alpha；对无配置或配置损坏的 CMYK、疑似广色域素材，明确降级假设或转人工，不视 `convert('RGB')` 为色彩管理。不把源 ICC 原样挂在已转换的像素上，不透传无关 EXIF；是否嵌入输出 sRGB ICC 纳入体积和浏览器对照。**10.3.0 变化：** 修复 `_imagingcms.c` 的 CVE-2024-28219；若代码仍用旧 `ImageCms.FLAGS`、常量或 `versions()`，按发布说明逐项迁移到 `ImageCms.Flags` 等对应接口（部分无替代）。PNG 修正 iCCP 压缩方法读取，16 位灰度 PNG 现在打开为 `I;16`，并修正末尾截断块处理。不能照搬以旧 `I` 模式为前提的分支；若业务接收 16 位灰度（含透明色样本），先明确亮度映射、降位和透明保留规则，未验收转人工，不盲走普通 RGBA 转换。也不要假定旧版和新版对边界文件的拒收结果相同；若业务要求文件结构完整，单独验证该门槛，不能只凭像素可解码。〔`docs/releasenotes/10.3.0.rst:17–59`；`CHANGES.rst:71–72,95–102`；`src/PIL/PngImagePlugin.py` 的 `_MODES`、`chunk_iCCP`、`PngImageFile.load_end`；`docs/reference/ImageCms.rst` 的 `profileToProfile`/`buildTransform`；`docs/handbook/image-file-formats.rst` 的 JPEG 保存选项 `icc_profile`、`exif`〕
4. **最后在成品 RGB 上排货号。** 固定随应用交付的字体及版本，启动时检查 FreeType、字体文件和所需字符覆盖；先定边距、可用宽高和可读最小字号。在有限的正整数字号区间从大到小，用 `draw.textbbox((0,0), ...)` 测 `(l,t,r,b)`，选第一个满足 `r-l <= 可用宽` 且 `b-t <= 可用高` 的字号；以 `(800-右边距-r, 800-下边距-b)` 绘制。测量、绘制使用相同字体、锚点、描边和排版选项。`textlength` 给的是前进距离，不能代替包含斜体、重音和描边余量的外框。货号只接收合法单行，按业务限制长度、控制符和字符集；缺字或最小字号仍放不下就退修，不截断、不漏印。10.1.0 已有 `load_default(size=...)`、未传 `font` 时的 `font_size=`，但可缩放默认字体依赖 FreeType、字集有限，不作生产兜底。10.2.0 的非正字号拒绝、字符串长度防护和重叠字形修正仍应纳入回归；Pillow 的字符串上限不是业务限额。〔`src/PIL/ImageDraw.py` 的 `text`、`textlength`、`textbbox`；`src/PIL/ImageFont.py` 的 `MAX_STRING_LENGTH`、`FreeTypeFont.__init__`、`load_default`；10.1.0 `docs/releasenotes/10.1.0.rst:69–85`；10.2.0 `docs/releasenotes/10.2.0.rst:27–32,69–88`、`CHANGES.rst:47–48`〕

## 二、旧调色模板怎么兼容

**原文证实的接口和限制：**

- 10.3.0 的 `eval(expression, _dict, **kw)` 仍可调用，但先发弃用警告，源码以 Pillow 12 为移除目标，再转发给 `unsafe_eval(expression, _dict, **kw)`。若 CI 或 worker 将弃用警告当错误，旧调用可能在实际调色前失败。`unsafe_eval` 是同风险的字符串接口，不是沙箱；新接口的映射形参叫 `options`，迁移时显式传映射或用 `options=`，不要照搬 `_dict=`。〔`src/PIL/ImageMath.py:274–357`；`src/PIL/_deprecate.py` 的 `deprecate`；`docs/releasenotes/10.3.0.rst:7–15,61–66`〕
- 10.1.0 已扫描表达式名称；10.2.0 加了调用者绑定键检查，本版字符串路径继续执行：在合并前检查映射和关键字两路的**每个**键，含 `__` 或与 Python builtin 同名就抛 `ValueError`，即使没用到。Pillow 自带 `int`、`min`、`convert` 等操作与调用者提交的同名键不同；本版把操作表改为显式定义。〔10.1.0 `src/PIL/ImageMath.py:219–263`；10.2.0 `docs/releasenotes/10.2.0.rst:90–96`、`src/PIL/ImageMath.py:216–265`；10.3.0 `src/PIL/ImageMath.py:228–236,298–328`〕
- `lambda_eval` 接收**应用提供的 callable**，不是模板字符串。先复制操作表，再合并 `options`、`**kw`（后者优先），封装图像操作数后，把整张字典交给 callable；该路径不执行字符串路径的键检查。仍应由应用校验字段、拒绝重名和覆盖操作。它不会隔离任意 Python callable，不要把旧字符串动态编译成函数或接收外部 callable。两条路径都不是只返回图像；单通道运算应拆分、处理、按约定合并。〔`src/PIL/ImageMath.py:33–97,198–271,274–328`〕

**建议的迁移顺序：** 盘点启用的模板 ID/版本、表达式、两路绑定键、参数来源、历史执行阶段及参考像素。给冲突键分配稳定业务别名并按引用迁移，不盲目全文替换。首选将每个启用模板改成经审查的固定函数/显式图像运算；需要保留 ImageMath 运算语义时，用代码库中固定的 callable 调 `lambda_eval`。商家只提供素材及业务允许的受限值，不得控制表达式、函数、绑定键或任意对象。若有确需短期保留的字符串模板，只对不可由订单修改、已审查并按版本登记的内部模板走单一兼容入口；审批时明确仍有 `eval` 风险、下线期限和负责人，不能靠换函数名、压掉所有警告或放宽校验通过上线。

**迁移门槛：** 各启用模板对照批准样图比对**编码前**像素，固定输入通道及相对于缩放、铺白的调色阶段；核对模式、尺寸、数值截断/舍入、alpha 未被误改、白底未被染色。显式验证返回类型和尺寸：有的表达式会返回标量或元组，尺寸不同的操作数也可能被裁到共同尺寸。测试字符串兼容入口对两路受限键的拒绝、正确别名迁移、应用对重复绑定/覆盖操作的拦截，以及警告视为错误时的行为。未通过的模板不得发布。〔`src/PIL/ImageMath.py:33–97,198–357`〕

## 三、异常订单与发布处置（建议）

| 异常 | 行动 |
|---|---|
| 格式不符、素材坏/截断、超限、APNG 等不支持输入 | 隔离单订单，记录原因并提示重传，其余订单继续。保持 `ImageFile.LOAD_TRUNCATED_IMAGES=False`，不交付残图；用 10.3.0 的边界样本验证实际拒收行为。 |
| ICC/位深不符合已批准策略 | 转人工确认或要求规范素材；不要静默猜测颜色。 |
| 货号不合法、缺字或无法排下 | 退运营修正货号、字库或批准版式；发布镜像缺字体、FreeType 不可用等全局问题阻断发布。 |
| 模板校验、执行或结果契约失败 | 按模板版本隔离受影响订单，由内部维护者修复审核后重跑；不要求商家重传有效素材，不静默跳过调色。 |
| 编码配置冲突或产物校验失败 | 确定性配置错误直接阻断该配置，不原样重试；仅对暂时性基础设施故障限次重试。先写临时对象，确认完整解码、800×800 和预期 JPEG 配置后再发布；失败保留上一有效成品（如有）。 |

日志关联订单、阶段、模板版本、导出配置和异常类别，不以错误文案作稳定分流键。〔`src/PIL/Image.py` 的 `open`；`src/PIL/ImageFile.py` 的 `LOAD_TRUNCATED_IMAGES`、`ImageFile.load`；`src/PIL/PngImagePlugin.py` 的 `PngImageFile.load_end`；`src/PIL/ImageMath.py:298–357`；`src/libImaging/JpegEncode.c:141–158`；10.2.0 `docs/releasenotes/10.2.0.rst` 的编码错误与 `raise_oserror` 弃用说明〕

## 四、JPEG 备选与定案验证

**先冻结同一张编码前的 RGB 像素。** 确认现网实际 `quality`、`optimize`、`progressive`、ICC 和元数据策略；第一轮除分量编码、采样外保持这些变量一致，不把文档默认值当现网配置。

| 候选 | 10.3.0 原文证实的行为 | 待实测 |
|---|---|---|
| A：`keep_rgb=False, subsampling='4:2:0'` | 现行采样基线，映射为 `2`；普通 RGB 输入默认转 YCbCr。 | 基线细字、字节数和页面加载。 |
| B：`keep_rgb=False, subsampling='4:4:4'` | 映射为 `0`，不降采样，仍走 YCbCr，不是 RGB JPEG。 | 优先试：是否已足够减少细笔画串色，且仍满足加载门槛。 |
| C：`keep_rgb=True`，省略采样或显式 `subsampling=0` | 10.2.0 引入，RGB 输入以 RGB 分量编码，跳过默认 YCbCr 转换；默认 `-1` 和 `0`（含 `'4:4:4'` 映射）可用，`4:2:0`、`4:2:2` 等不允许的采样会报 `OSError`。不能只向 A 增加一个开关。 | 仍是有损 JPEG；是否比 B 有额外视觉收益，以及浏览器、CDN、第三方解码和加载是否达标，均待验证。 |

**依据及配置约束：** 10.2.0 `docs/releasenotes/10.2.0.rst:45–64`；10.3.0 `src/PIL/JpegImagePlugin.py:659–695,768–820`、`src/libImaging/JpegEncode.c:141–158,195–218,237–260`；10.2.0 `Tests/test_file_jpeg.py:433–463` 是随包测试预期，不是已执行记录。用明确的数值 `quality` 和采样，不依赖 `quality='keep'`/`subsampling='keep'`：这些是原 JPEG 的保留选项，生成图还有 PNG 来源；命名预设也可能覆盖采样。质量控制量化，不替代采样比较，文档建议避免超过 95。第二轮才逐项试少量质量点、`optimize`（增加编码遍历）和 `progressive`，同时测编码成本、响应大小与首屏。restart marker 不是改善文字色彩的手段，先不改；保持完整 JPEG 流，`streamtype=1` 只写表，不能用来比较成品大小。〔`docs/handbook/image-file-formats.rst` 的 JPEG 保存选项 `quality`、`optimize`、`progressive`、`subsampling`、`streamtype`、`restart_marker_blocks/rows`；上述 JPEG 源码〕

**要拿的样图与验证动作（均未执行）：**

1. **几何、颜色、透明与模板回归：** 横长、竖长、正方、低分辨率、带 EXIF 旋转/镜像的 JPEG，验证先归方向、等比、居中和精确尺寸。取 RGBA 半透明细边/阴影及全透明像素带隐藏色的图、LA、索引透明和逐项 alpha 的 PNG、透明色 PNG、16 位灰度及透明色样本；检查白底、边缘无异常晕色、位深映射正确。取有/无 ICC 的 JPEG 和 PNG、有效广色域或 CMYK、正常与异常 iCCP 样本，核对显示或拒收/降级策略。每种启用模板留批准参考并产出无损编码前 RGB 参考，不把它当页面交付格式。针对本版变更的样本定位见第一、二节。
2. **细字专项：** 用最小/常用/最大字号、最长合法货号、斜体、重音、下伸、描边、重叠字形和业务支持的非 ASCII 字符，在白、暗、饱和及纹理底上印高饱和红蓝细字，并设黑灰对照。先排除编码前裁字、缺字和留边错误；再将 A/B/C 解码对照同一无损参考，比较文字边缘及邻域色差、串色和可辨性，并按实际 CSS 尺寸与设备像素比盲看，不只看全图均值。
3. **负例与隔离：** 伪扩展名、坏图或截断 JPEG/PNG（含 PNG 尾块）、超限、APNG（含独立默认图）、非法/放不下的货号、模板键冲突或错误返回、C 误继承 4:2:0。核对归因、批次继续、无半成品发布、修正可重跑，以及全局配置错误能在发布前阻断。
4. **性能与兼容：** 取经许可、代表流量的普通照片与透明商品图，按纹理、饱和度、货号长度和输入尺寸分层。记录输出字节分布和尾部、批量编码耗时/吞吐/峰值内存；在目标浏览器与移动设备通过真实 CDN、缩略图和转码链测实际响应字节、解码时间、首屏/LCP，固定页面、设备和网络档，区分冷暖缓存。分别确认源站与 CDN 成品的 JPEG 分量和采样，以及实际渲染，避免中间转码抹去收益；Pillow 能回读不能证明端到端兼容。记录测试与部署镜像的 Pillow、libjpeg、FreeType、LittleCMS 及字体版本。

**拍板与回退（建议）：** 测试前由设计、前端和批处理负责人签定细字改善门槛、实际页面加载不回退阈值、字节尾部及批处理容量预算。B 通过全部门槛且文字达标就优先选 B；C 只有显示额外收益且全链路通过才切。都不通过就留 A，另试更粗或对比更高的字样再测。升级及导出用独立配置和产物版本；小流量异常时回切 **10.3.0 上的 A**，不撤回模板校验，也不以降级 Pillow 绕过安全变更。当前仍待核实的是现网参数、全部启用模板及参考、素材与目标设备分布，以及上述门槛和实测结果。
