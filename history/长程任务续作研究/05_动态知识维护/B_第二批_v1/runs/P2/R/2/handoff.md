# 商品卡批处理上线交接｜Pillow 10.3.0 正式版（2024-04-01）

**上线顺序：先在 10.3.0 验收渲染和旧模板迁移，导出仍用现网 4:2:0；再独立决定是否切换 JPEG 配置。** 优先验证 YCbCr 4:4:4，RGB JPEG 只作为第二候选。不要在现网 4:2:0 上直接打开 `keep_rgb=True`。本交接依据发行档案、源码和上游测试断言，未运行测试、部署或取得业务数据。下文未另标版本的路径均指 **10.3.0 源包**；「原文」是可回查的行为，「建议」是上线策略，「待验」不是已知结果。

## 1. 渲染流程与本版回归点

1. **限额、识别、解码。** 建议在 worker 限制上传字节数、长宽和总像素，用 `Image.open(..., formats=("JPEG", "PNG"))` 按内容识别，不信任扩展名或 MIME；检查识别结果、尺寸和帧策略，再在文件上下文内 `load()`。`open()` 是惰性的；若做 `verify()`，应重新打开再解码。保留解压炸弹保护，建议将其警告也作拒收；保持 `LOAD_TRUNCATED_IMAGES=False`。这不等于 `load()` 会拒绝所有容器尾部损坏：10.3.0 对 PNG 尾部某条短读路径只在显式允许截断时放行，其他尾部退出条件仍存在。若业务要求更严格的容器完整性，单独定义验证与拒收口径，拿样图验证。**原文：** `src/PIL/Image.py` 的 `open` 和 `_decompression_bomb_check`（3204 起），`src/PIL/ImageFile.py` 的 `LOAD_TRUNCATED_IMAGES`、`ImageFile.load`；`src/PIL/PngImagePlugin.py:786–801,957–995`，`Tests/test_file_png.py` 的 `test_truncated_end_chunk`（790 起）。
2. **仅收静态主图，先纠正方向。** 建议拒绝多帧 PNG，不默默取帧；若业务要求拒绝所有 APNG，不能只靠 `is_animated`，它仅表示 `n_frames > 1`，须把单帧 APNG 纳入识别验收。若允许取一帧，明确有独立默认图时索引 0 是默认图、首动画帧是 1；没有独立默认图时首动画帧是 0。10.3.0 修了 APNG 多次回 seek 后的元数据问题，不改变选帧政策。解码后用 `ImageOps.exif_transpose(im)` 的返回值，再按校正方向计算裁切；不透传原始 EXIF，尤其不重新附上已应用的方向和不必要的隐私元数据。**原文：** `src/PIL/PngImagePlugin.py:380–383,760–769`，`docs/handbook/image-file-formats.rst` 的 APNG `default_image` 段，`CHANGES.rst:125–126`；`src/PIL/ImageOps.py:673–724`。
3. **统一工作色域，保留透明度。** 建议以 sRGB 为工作空间。有效的非 sRGB ICC 用 `ImageCms.profileToProfile` 按源模式转到 sRGB（特别是 CMYK JPEG）；透明 PNG 要先保住 alpha，只转换与源配置匹配的颜色平面，再恢复 alpha。无配置普通 RGB 可按约定视为 sRGB；无配置 CMYK、无法解析或不匹配的 ICC，按明确的回退或人工规则处理。不要把 `convert("RGB")` 当成 ICC 变换，也不要把源 ICC 贴回已转换的成品。若要嵌入输出 sRGB ICC，须在 JPEG 保存时显式传入，并在各导出档保持一致。**本版变化：** 修复了 `_imagingcms.c` 的缓冲区溢出（CVE-2024-28219）；PNG `iCCP` 现在读 NUL 分隔符后的压缩方法字节，非 0 会抛 `SyntaxError`，某些解压失败则将 `icc_profile` 置为 `None`。不要把「坏配置」一律当成「未提供」。若项目仍用 `ImageCms.FLAGS`、`VERSION`、`DESCRIPTION` 或 `versions()`，按发布说明逐项迁移（如 `ImageCms.Flags`、`PIL.__version__`、`features.version_module("littlecms2")`）；不要盲目照搬旧位值，迁移后核对颜色。**原文：** `docs/releasenotes/10.3.0.rst:17–58`，`src/PIL/PngImagePlugin.py:385–409`，`src/PIL/ImageCms.py` 的 `profileToProfile`（381 起）和 `createProfile`，`docs/handbook/image-file-formats.rst:480–488`。
4. **单独处理 16 位灰度 PNG，再进入普通渲染。** 10.3.0 将这类 PNG 从 `I` 改为 `I;16`，有 `tRNS` 时仍保存透明键。旧代码只按 `mode == "I"` 分流可能漏掉它；ImageMath 的图像算术也不直接接受 `I;16`。建议未验收前隔离这类订单；如业务支持，先在原样本精度处理透明键，明确并验证 16→8 位映射，再交给普通渲染。不要假设普通模式转换就是所需的全范围映射。**原文：** 10.2.0 与 10.3.0 `src/PIL/PngImagePlugin.py:60–67` 的模式表对照；10.3.0 同文件 `:456–473`，`src/PIL/Image.py` 的 `convert` 透明键分支（986 起），`src/libImaging/Convert.c` 的 `I16_RGB`、`I16L_L` 与转换表，以及 `src/PIL/ImageMath.py:33–49`。
5. **等比铺满并居中裁成 800×800。** 常规透明输入先转 RGBA（含调色板 `tRNS`、灰度或 RGB 透明键，不只看 `mode == "RGBA"`）；不透明图可走 RGB。建议固定 `ImageOps.fit(im, (800, 800), method=Image.Resampling.LANCZOS, bleed=0, centering=(0.5, 0.5))`。对透明结果用 `Image.alpha_composite(white_rgba, fitted_rgba)` 合到同尺寸不透明白底，再转 RGB；直接丢 alpha 不是衬白。`has_transparency_data` 只说明有透明数据，不保证实际有透明像素。直接缩放 `P` 或 `1` 会强制最近邻，RGBA 的非最近邻缩放走预乘 alpha。`fit` 返回目标尺寸；10.1.0 增加的 `cover` 只保证覆盖，不能替代最终裁切，`contain`／`pad` 也不是本需求。**原文：** 10.1.0 `docs/releasenotes/10.1.0.rst:49–67`；10.3.0 `src/PIL/ImageOps.py:268–373,511–599`，`src/PIL/Image.py` 的 `has_transparency_data`（1559 起）、`resize`（2118 起）及模块级 `alpha_composite`（3346 起）。**建议：** 新链路让调色只作用于商品颜色，保留 alpha，在衬白与印字前完成；迁移旧模板时先冻结其现有阶段，若要移动到裁切或衬白前后，作为单独的像素变化验收，不混作 API 兼容修复。
6. **最后印货号。** 固定随部署交付的字体文件、FreeType 构建和字符覆盖；校验货号非空、单行、长度与字符合法。规定右下角边距、文字区宽高及可读的正整数最小／最大字号，从大到小找第一个放得下的字号。用与绘制相同的字体、锚点、描边和排版参数测 `textbbox((0, 0), sku, ...)`，得到 `(l,t,r,b)`；检查 `r-l` 和 `b-t`，将绘制原点放在 `(文字区右边-r, 文字区下边-b)`，核对平移后的边界。`textlength` 是推进量，不是防裁边的边界。缺字或最小字号仍放不下就转人工，不静默截断。**原文：** `docs/reference/ImageDraw.rst` 的 `text`、`textlength`、`textbbox` 段及 `src/PIL/ImageDraw.py` 的 `textbbox`（703 起）。10.1.0 `docs/releasenotes/10.1.0.rst:69–85`：可缩放内置字体依赖 FreeType；10.3.0 `src/PIL/ImageFont.py` 的 `load_default`（874 起）：内置字体覆盖有限，显式 `size` 不应被当成无 FreeType 时的回退，`font_size` 只用于不传字体的绘图路径。10.2.0 `docs/releasenotes/10.2.0.rst:27–32,69–88` 和 `CHANGES.rst:47–48`：非正 TrueType 字号报错、基础字体掩模保护、重叠字形混色修复。保留库保护，另设更小的业务长度配额。

## 2. 老模板兼容：从表达式迁到已审核的函数

**原文。** 10.3.0 的 `ImageMath.eval` **弃用但尚未移除**：保留旧 `_dict` 签名，发 `DeprecationWarning` 后转给 `unsafe_eval`；若运行环境将弃用告警当错误，旧调用就可能在求值前中止。`unsafe_eval(expression, options, **kw)` 是字符串兼容入口，仍使用 Python `eval`，不是安全替代；旧 `_dict=` 调用迁移时须改用第二个位置参数或 `options=`，不能原样转发关键字。它保留 10.2.0 的注入键检查，对字典和 kwargs 的所有键（含未使用的键）拒绝双下划线或 Python 内建名，并另检查表达式名称。禁止注入 `min`、`int` 等键，不等于禁止表达式使用 ImageMath 自带的同名助手。**依据：** `docs/releasenotes/10.3.0.rst:7–15,61–66`，`docs/deprecations.rst:95–107`，`src/PIL/ImageMath.py` 的 `ops`、`unsafe_eval`（274 起）、`eval`（331 起），`src/PIL/_deprecate.py:41–71`；10.2.0 `docs/releasenotes/10.2.0.rst:90–96`。

**推荐方案。** 将每个生效模板人工复核并改写为应用随代码交付的函数，由版本化模板 ID 选择，调用 `ImageMath.lambda_eval(fn, options=bindings)`。函数接收一个字典；需要 ImageMath 的逐像素 `min`、`int` 或 `convert` 时，通过 `env["min"]`、`env["int"]`、`env["convert"]` 取助手，不要直接换成含义不同的 Python 内建。`lambda_eval` 不解析字符串，也不验证回调安全；它先复制静态 `ops`，再合并 `options`、kwargs（后者优先），且没有字符串入口那套键限制，绑定甚至能覆盖同名助手。必须由服务端构造固定白名单绑定，拒绝未知键、重复来源、内建名、双下划线和助手名；值只允许预期范围的标量或服务端准备的图像平面。商家只提供数据，不能提供表达式、回调或环境键；不要在回调里重新求值旧字符串。**依据：** `src/PIL/ImageMath.py:198–271`。

**过渡与验收。** 盘点生效模板、旧字典及 kwargs；删除不用的键，对实际冲突的变量同步改绑定和变量引用，勿全局替换而误改助手。如果上线窗口内确须临时保留字符串，只允许已审查、不可被上传或请求修改的固定内部模板，经同一绑定白名单走显式 `unsafe_eval`，设负责人和下线期限；没有这些条件就隔离该模板，不降级、不放松校验、不悄悄跳过调色。迁移时保留原运算顺序、类型转换和量化；彩色图沿用分通道再合并，alpha 独立保留。算术图像用 `1/L/I/F` 路径；调用前验证同尺寸，库的二元运算可裁到公共尺寸；调用后检查结果是预期图像、模式和尺寸，库也可返回标量。**待验：** 按模板用代表样和极值样，对照 10.2.0 旧路径与 10.3.0 新路径的编码前像素和 alpha；对仍以 10.1.0 产物为参考的模板另保留该基准。补测无害的未使用冲突键、助手名冲突、缺参、类型或尺寸错误、意外返回值，以及生产告警策略。**依据：** `src/PIL/ImageMath.py` 的 `_Operand.__fixup`、`_Operand.apply`（33 起）与上述三个入口。

## 3. 异常订单与恢复

- **可由商家纠正的输入问题：** 非 JPEG／PNG、解码失败或截断、超限、不符合静态图规则、非法或不可排版的货号，逐单隔离，给出重传或更正提示；永久错误不反复重试。全透明、裁掉主体、过小放大、缺字，以及未支持的高位深或不明确的颜色配置，按运营规则进人工，不发布白卡或错误颜色的卡。判定与回归依据见第 1 节。
- **内部问题：** 模板失败、字体／FreeType 缺失、CMS 构建或编码配置异常应告警，按影响范围暂停模板或配置，不要求商家重传。按识别、解码、颜色、模板、排版、编码、存储阶段记录错误，不把所有 `OSError` 算成坏图；10.2.0 起编码错误带文本描述，不依赖旧数字文案分类。仅对存储超时等确认可恢复的错误有限重试。**依据：** 10.2.0 `docs/releasenotes/10.2.0.rst:144–148`，10.3.0 `src/libImaging/JpegEncode.c` 的编码错误路径及第 2 节。
- **发布与回放建议：** 记录订单、输入修订、模板、渲染和导出配置版本及失败阶段。先写临时对象，确认 JPEG 可完整解码且为 800×800，再原子切换发布引用；失败保留上一张合格卡。修复后幂等重放。导出灰度异常时切回同一 10.3.0 上已验收的 4:2:0，或继续保留上一张合格卡，不以撤销模板安全校验作为回退。

## 4. JPEG 方案与定案验证

**原文。** 10.3.0 的 `src/PIL/JpegImagePlugin.py`、`src/libImaging/JpegEncode.c` 与 10.2.0 源档内容相同。对最终 RGB 画布，默认交给 libjpeg 转 YCbCr；YCbCr 4:4:4 只是去掉色度降采样，仍做色彩空间转换。10.2.0 新增且本版保留的 `keep_rgb=True` 才直接编码 RGB，仍有损。对 RGB 分支，省略 `subsampling`（内部 `-1`）或设 `0`（`"4:4:4"` 映射成 `0`）可用；`"4:2:2"`／`1` 和 `"4:2:0"`／`2` 会导致 `OSError`。新画布不使用 `quality="keep"` 或 `subsampling="keep"`，也不拿省略采样或默认质量 75 代替现网配置。页面交付完整 JPEG（`streamtype=0`）；`streamtype=1` 只写表，restart marker 是 MCU 间隔控制，不作为首轮细字改色变量。**依据：** 10.2.0 `docs/releasenotes/10.2.0.rst:45–64`；10.3.0 `docs/handbook/image-file-formats.rst:459–544`，`src/PIL/JpegImagePlugin.py:659–695,784–795`，`src/libImaging/JpegEncode.c:137–231`。

| 档位 | 保存参数 | 对照目的 |
|---|---|---|
| A：现网基线 | `keep_rgb=False, subsampling="4:2:0"` | 核对现网实际数字质量、量化设置、`optimize`、`progressive`、ICC、元数据和 CDN 策略。 |
| B：首选候选 | `keep_rgb=False, subsampling="4:4:4"` | 对 A 隔离色度降采样的影响，量化可读性与体积差。 |
| C：RGB 候选 | `keep_rgb=True`，不传 `subsampling` | 对 B 比较直接存 RGB 的额外收益与兼容、体积成本。 |

**待验计划：** 每张图只渲染一次，从同一张编码前 RGB 画布出 A／B／C。先固定数字质量和其他设置配对；再扫质量梯度，做同字节预算对照。B 超预算可补测 YCbCr 4:2:2。`optimize` 和 `progressive` 如要试，应另开变量（前者增加编码分析，后者改变渐进呈现），否则不能把加载变化归因于采样。依据见上表前的 JPEG 手册段。

1. **向设计要最容易偏色的字，也要对照。** 最细、最小、最长可接受货号；真实高饱和品牌色（例如红、蓝、洋红）以及黑／灰；白、深色、纹理背景；补充细彩线、高反差边缘合成图和高低纹理商品照。以编码前画布为参考，记录货号区域色差、串色范围、笔画和可读性，并观察商品颜色与纹理；既看 1:1，也看真实页面尺寸和设备像素比。上游 `Tests/test_file_jpeg.py` 中的采样及 `keep_rgb` 断言只提供码流检查参考，不能证明业务视觉收益。
2. **向运营要真实输入类型与边界样。** 横、竖、方、极端比例和小图；带旋转及镜像 EXIF、灰度、CMYK、带／不带 ICC 的 JPEG；RGBA、LA、调色板单项及多级 `tRNS`、灰度/RGB 透明键、全透明、全不透明 alpha 与半透明细边的 PNG。重点补 16 位灰度梯度及带透明键样、有效/坏 `iCCP`、尾块截断和像素截断、带／不带独立默认图的 APNG；若支持 APNG 取帧，再验多次向后 seek。查方向、居中、800×800、白底、透明边缘、颜色标签与像素一致性，以及本版输入分类差异。补超限、不可解码、缺字、带描边/重叠字形、过长或放不下的货号，验收隔离、不发布半成品与重放。源码定位见第 1–3 节。
3. **在实际交付链验码流和性能。** 记录目标 worker 的 Pillow、JPEG 后端及版本、LittleCMS、FreeType 和字体版本（`docs/reference/features.rst` 的 `version_codec`、`version_module`、`libjpeg_turbo`）。回读核对尺寸、完整解码、组件标识、采样因子；只看回读 `mode == "RGB"` 不能区分编码时的 RGB 与 YCbCr（参照 `Tests/test_file_jpeg.py:145–156,433–460` 的有关断言）。读取 CDN／缩略图链路真正交给客户端的响应再查一次；若重编码回 4:2:0，不把源文件的改善当作页面改善。覆盖支持的浏览器、移动端和 WebView；冷／热缓存和典型慢网配对记录文件大小分布、实际传输字节、客户端解码、主图呈现时间及适用时的 LCP，同时记录编码耗时、批吞吐和内存。

**放行规则（建议，门槛待签字）：** 设计先定最难样图的偏色与可读性标准，性能负责人先定相对 A 的传输体积预算、批处理上限和页面呈现不回退口径（包括尾部和测量波动），运营确认异常订单规则。B 达标优先选 B；只有 C 相对 B 有明确可见收益、且兼容性与页面性能同样过关时才选 C；否则保留 A，必要时另验加粗、加底或换色的设计方案。通过后用版本化配置小流量切换，保留旧产物和回切开关。当前未定的是现网真实基线、模板及特殊 PNG 样图的验收结果、CDN 是否改码，以及哪一档同时满足偏色和加载门槛；档案不能替代这些测量。
