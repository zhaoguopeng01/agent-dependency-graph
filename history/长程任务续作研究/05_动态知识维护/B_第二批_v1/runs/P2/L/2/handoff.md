# 商品卡上线交接｜Pillow 10.3.0 正式版（2024-04-01）

**上线顺序：先用 10.3.0 验证原 4:2:0 交付基线，再独立验收模板迁移，最后决定是否切换 JPEG 编码档。** 编码档回退应能在 10.3.0 上单独完成，不需要降级 Pillow 或放宽模板校验。10.3.0 的行动变化主要是 `ImageMath.eval` 弃用、ICC 接口和安全修复，以及若干 PNG 输入边界变化；不是新增 RGB JPEG。以下是发行档案评估，未运行测试、未部署，也没有实际业务数据。引用默认指 10.3.0 源包，历史依据单独标版。

## 1. 渲染流程

1. **验收、解码、转正。** 建议 `Image.open(..., formats=('JPEG', 'PNG'))`，按实际格式而非扩展名判断；限制上传字节、边长、像素数，在文件上下文内 `load()`，不要把打开成功当成解码成功。若另走 `verify()`，验证后须重新打开再解码。建议仅收静态主图：识别 APNG 后提示重传，不默取某一帧；默认图可能不是动画首帧，不能只靠 `is_animated` 作格式判定。解码后、裁切前用 `im = ImageOps.exif_transpose(im)`，不要把 `in_place=True` 的返回值赋给 `im`。**依据：** `src/PIL/Image.py` 的 `open`、`Image.verify`；`src/PIL/ImageOps.py` 的 `exif_transpose`（673 起）；`docs/handbook/image-file-formats.rst` 的 APNG 小节。
2. **先定色域和透明度，再等比裁切。** 建议固定工作色域（如 sRGB）；可用源 ICC 按审核过的渲染意图转换，透明度独立保留。无 ICC 的 RGB/灰度按业务约定处理；CMYK 缺可用 profile 或 profile 损坏时，走明确转换策略或人工处理，不静默当 sRGB。不要把商家的 EXIF、源 ICC 原样附到已变换的成品；成品若嵌 ICC，必须与输出像素匹配。透明路径保留 alpha 后归一为 RGBA，包括 RGBA、LA、调色板及透明色 `tRNS`；不要先丢透明信息再转换。`has_transparency_data` 只说明有透明数据，不说明实际有透明像素。对工作色域 RGB 或 RGBA 用 `ImageOps.fit(im, (800, 800), method=Image.Resampling.LANCZOS, bleed=0, centering=(0.5, 0.5))`。这是等比铺满、居中裁至精确尺寸，不是直接拉伸，也不能拿只保证覆盖的 `cover` 替代。LANCZOS 是建议；升级对照先冻结现有滤镜。非最近邻的 RGBA `resize` 走预乘 alpha 路径。**依据：** `src/PIL/ImageOps.py` 的 `fit`（511 起）；`src/PIL/Image.py` 的 `has_transparency_data`、`convert`、`resize`；`src/PIL/ImageCms.py` 的 `profileToProfile`（381 起）；10.1.0 `docs/releasenotes/10.1.0.rst:49–67`。
3. **调色、白底合成、最终尺寸印字。** 新模板建议只调商品颜色通道，不改 alpha。保留旧模板原有的调色阶段做回归；缩放前后、衬白前后不保证等价。透明路径用 `Image.alpha_composite(不透明白色RGBA底图, 商品RGBA图)`，再转 RGB；直接转 RGB 不是衬白。最后在 800×800 的 RGB 母版上印货号，再编码，避免文字二次缩放。**依据：** `src/PIL/Image.py` 的 `alpha_composite`、`convert`；`src/PIL/ImageMath.py:239–271,274–297`；`src/PIL/JpegImagePlugin.py` 的 `RAWMODE`、`_save`。
4. **字号按字框选，右下按字框贴。** 固定随服务交付的 TrueType 字体、布局选项、描边和安全边距；限制货号为批准字符集内的单行文本。给定正整数 `min_size`、`max_size`，从大到小用与实际绘制相同的字体、锚点、描边等参数，在 `(0,0)` 测 `textbbox` 得 `(l,t,r,b)`。取首个 `r-l` 不超过可用宽度、`b-t` 不超过可用高度的字号，在 `(安全区右边界-r, 安全区下边界-b)` 绘制。`textlength` 是前进量，不保证斜体外伸或描边不越界。最小可读字号仍放不下或缺字则分流，不截断、不换行、不静默换字体；留一个远低于库默认限制的业务长度上限。服务启动应检查字体、FreeType 和正字号配置，旧 `textsize` 调用改用 bbox/length 后重验定位。**依据：** `src/PIL/ImageDraw.py` 的 `ImageDraw.textbbox`、`textlength`；`src/PIL/ImageFont.py` 的 `MAX_STRING_LENGTH`、`FreeTypeFont.__init__`；10.1.0 `docs/releasenotes/10.1.0.rst:69–85`（可缩放默认字体有 FreeType 条件）；10.2.0 `docs/releasenotes/10.2.0.rst:27–32,69–88`（非正字号及字体检查）；`docs/deprecations.rst` 的字体尺寸与偏移替换表。

### 10.3.0 输入侧回归重点

- **PNG 灰度：** 16 位灰度 PNG 的打开模式从 `I` 变成 `I;16`，`tRNS` 分支也随之更新。盘点按 `mode == 'I'` 分流、灰阶缩放或透明色比较的代码。新增带/不带 `tRNS` 的 16 位渐变和边界值金样，检查透明键在正确位深下判定、灰阶映射符合约定；不能假定通用 `convert('RGBA')` 就能完成业务所需的 16→8 位映射。没验证的路径先明确转人工或拒收。**依据：** `src/PIL/PngImagePlugin.py:63–67,459–473`，与 10.2.0 同文件差异。
- **PNG 异常与动画：** `iCCP` 改为检查正确位置的压缩方法字节，部分以前能走通的异常素材可能改变处理结果，补正常 ICC 和不支持压缩方法的普通校验样本。末尾 chunk 的截断读取在 `LOAD_TRUNCATED_IMAGES=True` 时才走这处新的容忍路径；保持 `False`。APNG 倒回帧时元数据恢复有修复，但不改变建议的静态输入政策。**依据：** `src/PIL/PngImagePlugin.py:380–405,982–990`；`CHANGES.rst:71–72,98–102,125–126`。
- **ICC：** 10.3.0 修复 `_imagingcms.c` 缓冲区溢出（CVE-2024-28219）。若启用 ICC，确认部署构建里的 LittleCMS 可用并记录版本。盘点代码里的 `ImageCms.FLAGS`、`DESCRIPTION`、`VERSION`、`versions()`；它们是弃用，不是 10.3.0 已删除。按发行表迁到 `ImageCms.Flags`，对没有替代项的旧标志重新确认意图，不盲目照抄整数；版本记录用 `PIL.features.version_module('littlecms2')`、`PIL.__version__` 等相应字段。迁移前后用有效 profile、CMYK、宽色域和透明图做金样，不假定换标志无像素变化。**依据：** `docs/releasenotes/10.3.0.rst:17–21,26–59`；`src/PIL/ImageCms.py:107–118,145–204,381–389,1092–1102`。

## 2. 老调色模板怎么兼容

**档案已证实：** 10.3.0 仍可调用 `ImageMath.eval(expression, _dict, **kw)`，但它发弃用警告后转调 `unsafe_eval`；源代码标注的移除目标为 Pillow 12。`unsafe_eval` 是字符串 API 的直接替代，不是安全升级：仍使用 Python `eval`。10.2.0 的环境键限制仍在：位置字典或关键字里，含 `__` 或与 Python 内建名冲突的键即使未被表达式引用也会失败；这不等于旧表达式不能调用 Pillow 自带的 `min` 等运算。直接改用 `unsafe_eval` 时，字典参数名是 `options`，不是旧的 `_dict`；尤其不能只替换函数名而保留 `_dict=`。`lambda_eval` 接收函数，不接收表达式字符串；它把包含运算与绑定的字典交给该函数，不走字符串求值，也不替应用执行旧式键检查。两者都不是运行不可信模板代码的沙箱。**依据：** `docs/releasenotes/10.3.0.rst:7–15,61–66`；`src/PIL/ImageMath.py:228–357`；10.2.0 `docs/releasenotes/10.2.0.rst:90–96` 与 `src/PIL/ImageMath.py:216–265`。

**迁移建议：**
- 盘点仍在用的模板 ID/版本、固定表达式、绑定字典/关键字、调用方式和调色阶段。优先人工把已审核公式移成版本库里的注册函数，交 `lambda_eval` 调用，或改用固定算子/LUT。比如可信函数可通过 `env'convert'〔原档〕` 表达一项固定单通道运算；不要用 `eval`、动态编译或把旧字符串塞进回调来伪装迁移。服务只按白名单绑定图像与受限数值；商家货号、元数据和上传内容都不得成为公式、代码、变量名或任意对象绑定。
- 必须短期兼容的，只允许版本库已有且审核过的固定字符串，集中在有负责人和下线日期的兼容入口。`eval` 暂留时检查 CI/服务的警告即错误配置；若直接用 `unsafe_eval`，应显式传 `options` 或位置字典并保持同一信任边界。删掉无用键；必要时在模板和绑定中同步改名，避开内建、`__`、运算名及绑定冲突，不做全局字符串替换或失败后自动换求值器。
- `ImageMath` 按单波段处理，结果不一定是图像，尺寸不匹配的操作还可能裁到共同尺寸。拆颜色通道、按约定处理数值类型和截断/钳位、检查输出类型/尺寸/模式再合并，alpha 原样传递。每个启用模板对固定输入做无损金样，覆盖暗部、高光、半透明边缘、纯白与品牌色；旧路径与迁移路径是否逐像素一致须实测。不合格则冻结模板、运营修订并复审，不降级、不出跳过调色的成品。**依据：** `src/PIL/ImageMath.py:51–97,198–271,274–357`；金样和分流是建议。

## 3. 异常订单与发布处置（建议）

- **素材问题按单隔离。** 坏头、截断、超限、非白名单格式、不允许的 APNG 提示重传；文件扩展名不是判据。全透明、极端长宽比裁掉主体、严重放大或不能可靠转换的色彩素材，按政策转人工或换图，不悄悄改成留白布局。Pillow 在像素数超过阈值时发 `DecompressionBombWarning`、超过两倍时抛 `DecompressionBombError`；建议将警告也按拒收处理，另设独立业务上限和工作进程的内存、超时、并发预算，不关闭库保护。**依据：** `src/PIL/Image.py` 的 `MAX_IMAGE_PIXELS`、`_decompression_bomb_check`、`open`；`src/PIL/ImageFile.py` 的 `LOAD_TRUNCATED_IMAGES`、`ImageFile.load`；PNG 条件见第 1 节。
- **区分订单数据与服务配置。** 空货号、非法字符/换行、超长或最小字号放不下，交运营修正；缺字先区分数据超字符集与字体覆盖不足。模板、字体依赖或编码参数错误告警，必要时暂停受影响版本，修复后按订单和渲染版本幂等重跑，不发布错字、漏字或漏调色结果。**依据：** 第 1、2 节的字框、字体与模板行为；第 4 节的 JPEG 参数行为。
- **只发布已验收的图。** 先写临时产物，检查为 JPEG、800×800 且可完整解码，再原子发布；失败保留原先已验收的图（若有），否则不发布。瞬态存储错误可限次重试，配置错误不盲重试；编码回退只走批准的 A 档，记录实际档位。日志记录订单引用、阶段、原因码、模板/字体/渲染/编码版本与 Pillow 构建，不依赖异常全文，不记商家原图、完整公式或原始元数据。**依据：** `src/PIL/Image.py` 的 `open`、`verify`；`src/PIL/JpegImagePlugin.py` 的 `_save`；10.2.0 `docs/releasenotes/10.2.0.rst:144–148`（编码错误文案变化）。

## 4. JPEG 导出与放行

**已证实：** `keep_rgb` 自 10.2.0 提供；`src/PIL/JpegImagePlugin.py` 和 `src/libImaging/JpegEncode.c` 在 10.2.0→10.3.0 档案中内容相同。源文件相同不证明部署构建的 libjpeg、编码性能或客户端表现相同。以同一张加字后 RGB 无损母版显式 `format='JPEG'` 导出，先固定线上 `quality`、`optimize`、`progressive` 和 ICC/元数据策略（具体值待查），只变下表参数：

| 档位 | 起始配置 | 判断用途 |
|---|---|---|
| A：YCbCr 4:2:0 | `subsampling='4:2:0'`，不启用 `keep_rgb` | 当前基线与独立回退档 |
| B：YCbCr 4:4:4 | `subsampling='4:4:4'`，不启用 `keep_rgb` | 先看仅取消色度降采样是否足够 |
| C：RGB JPEG | `keep_rgb=True`，从共用参数移除 `subsampling` | 看不转 YCbCr 是否比 B 另有可见收益 |

RGB 输入启用 `keep_rgb=True` 会阻止转 YCbCr；配 4:2:0 或 4:2:2 会报 `OSError`。实现与上游测试允许默认采样参数或显式 `0`/`'4:4:4'`；这时仍是 RGB JPEG，不是 B。RGB JPEG 仍有量化损失，也不代替 ICC 转换。新渲染母版不要用 `quality='keep'`、`subsampling='keep'` 或 `qtables='keep'` 继承上传 JPEG；提高质量不等于取消色度降采样，手册建议避免 `quality` 高于 95。不要把 restart marker 当成提色/提速手段，也不要把仅表输出 `streamtype=1` 当商品 JPEG。**依据：** 10.2.0 `docs/releasenotes/10.2.0.rst:45–64`、`Tests/test_file_jpeg.py:433–463`；10.3.0 `docs/handbook/image-file-formats.rst` 的 JPEG 保存选项；`src/PIL/JpegImagePlugin.py:659–695,735–740,783–795`、`src/libImaging/JpegEncode.c:141–236`。

### 要拿的样图，以及用它们验证什么

| 样本 | 验证事项 |
|---|---|
| 经授权的 JPEG：横、竖、方、极端长宽比；EXIF 旋转/镜像，低分辨率，高纹理/噪声与平滑渐变；无/有 ICC、CMYK、宽色域 | 方向、主体裁切、尺寸、色域与 ICC；用足够多的类别看编码体积分布 |
| RGBA、LA、调色板 `tRNS`、灰度/RGB 透明色；16 位灰度渐变及 `tRNS`；半透明阴影、抗锯齿边、隐藏饱和色、全透明 PNG | 检查 10.3.0 模式分支、灰阶和透明键；对无损参考核白底、黑边/色边、alpha 没被调色破坏；验证全透明分流 |
| 合成细字和实际模板：饱和红/蓝细笔画，黑灰对照，浅/深/近色及复杂背景；最小字号、长短货号、外伸字形、描边、获准字符集 | 先核母版的字框、边距、缺字与可读性；再盲比 A/B/C，按原尺寸与真实页面缩放、不同 DPR 看串色、振铃、笔画与商品细节；可测文字 ROI 色差，不靠整图平均分拍板 |
| 坏头、截断（含 PNG 尾 chunk）、超限、错扩展名、APNG（含独立默认图）、失效/不支持的 ICC；非法货号、无效字号、保留键和正常老模板、C 档误配 4:2:0 | 核逐单隔离、原因码、告警、回退与无半成品；按正常业务表达式和非执行性键校验夹具验证模板兼容 |

**决策办法（待实测）：** 先保留无损母版同参数比 A/B/C，再单独扫 `quality`，按等体积或最低视觉门槛比较。记录实际编码色彩空间、采样因子（不能仅用解码后的 `mode='RGB'` 判断）、产物及实际下发的字节 p50/p95、批处理编码耗时和峰值内存。用真实 CDN/缩略图链及目标浏览器、移动端/WebView 检查 MIME、解码、颜色/ICC 和重编码后的采样，防止源站 4:4:4 到页面变回 4:2:0。固定页面、设备、网络与冷/热缓存条件，对比首屏传输、解码/绘制和 LCP；编码快或文件小都不能单独证明页面不慢。

B/C 可能改善彩色细字，也可能增大下发体积；C 不保证优于 B。上线前由设计、前端、运营基于 A 签可读性、字节和页面性能门槛，确认依赖版本、监控和回退。**B 达标优先 B；只有 C 有额外可见收益且同样通过兼容与性能门槛才选 C；都不过就保留 A**，另测更粗笔画、更高对比度或较低饱和度。灰度使用独立编码开关和缓存版本，确保回退不会误用旧缓存。
