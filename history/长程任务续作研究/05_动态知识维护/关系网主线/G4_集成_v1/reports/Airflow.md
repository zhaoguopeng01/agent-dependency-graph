# Airflow 三表集成与回归

## 测量约定

复用 [F 阶段职责](../../../F_下游选择性更新_v1/protocol/01_验收前约定.md)。正式操作只在本地还原，不发布软件。按收件顺序读取 D 的存档。每个方法从空表开始，持续继承自己的上期产物。先走前三个时点检查首轮，再按原来的四批累计核查第 19、46、89、96 个时点。重复回放的前缀只计一次。

[适配器](../adapt_air.py)使用 F 的流式解析、条件句保护与三项业务函数。G4 只以统一 Network 保存当前事实和已核实的关系。开票时将该轮包名指向现行版和待办，再将现行版指向待办。撤包预警另有触发路径。重复确认可补充依据，包状态不动就不传播。以网络提交的变更写出三表。I 直接更新，I+ 只在值变化时继续，K 按包重算，均使用相同输入和解析。

[验收](../checks/check_air.py)先收齐各组的独立输出，再查 [F 独立参考](../../../F_下游选择性更新_v1/audit/ref/README.md)。先核对输入标识、时序、全部候选版本及公告链接，再逐处比对改动、完整三表与原信箱位置。后来的公告仅用于核对早先能否直接交付。验收脚本在完整批重读原始 mbox 并复算旧参考。所有项目均为已见开发材料。

首次回放前，适配器摘要为 `7e670798ce4b676bb369d540d559c4b2caa3206c076a0f3318173860563728a4`，验收脚本摘要为 `87ff72070b8d8ea968cc1e1acc1e77fc6896be21b09b32d763e4d100becddce6`。

## 分批核查

**四组在全部 96 个时点的三表与增量均通过。** 核对 9 份原始信箱、2,847 封邮件和 27 个发布轮次。重算旧参考与原文件一致。27 次开票以外的 69 次接手中，应改 1,343 包次、应留 730 包次。漏改、改错和误伤各 0，净救回 0。本次均为本地规则回放，没有调用模型。

| 按时间先后核查 | 时点 | 非开票 | 应改包次 | 应留包次 | 仅增加出处的记录 |
|---|---:|---:|---:|---:|---:|
| [首轮预检](../output/air_batch_3.json)，计入第一批 | 3 | 2 | 182 | 0 | 0 |
| [第一批至 2 月](../output/air_batch_19.json) | 19 | 13 | 308 | 91 | 0 |
| [第二批 3–4 月](../output/air_batch_46.json) | 27 | 19 | 327 | 188 | 4 |
| [第三批 5–7 月](../output/air_batch_89.json) | 43 | 32 | 654 | 424 | 6 |
| [第四批 8 月](../output/air_batch_96.json) | 7 | 5 | 54 | 27 | 2 |

各期完整表、逐处操作与原件位置〔原档〕 · [逐时点计数](../output/air_counts.json) · 期末[拟公告表](../output/air_board.csv)、[现行版本](../output/air_live.csv)、[待办](../output/air_todo.csv)。批次链接记录截至该次检查的累计值，表中显示各批增量，按开票日期归属。动作数以包名去重。全程三表分别发生 2,069、664、33 次键值变化，含首建、覆盖与删除。

- 27 次接手同时出现应改和应留项。12 处已排除的包在结果到达时只补入新依据，未重开待办。49 个候选的 F23349 只排除 git，其他 48 项一直未决。
- 25 轮正式结果对比后来的公告，24 轮可在当时直接给齐。FAB 在 F23975 投票结果和 F23976 公告后仍维持旧版 2.1.0 及待核状态。F23982 勘误到达后才转为 2.2.0，并追溯至 F23910、F23975、F23976、F23982 四件原文。
- F24479 只关闭 Amazon 的待办，Edge3 到 F24661 才关闭。末期保留 Redis 4.2.0，待办仍为 F24752 的排除。
- [受控检查](../output/air_batch_96.json)另列。重复引用旧链接、重申旧排除、条件未满足三项未使业务表回退。另将首次收到旧轮排除的时间推迟到新轮发布之后，并明确提供旧决定生效时间。只改旧轮状态，不恢复已解决待办。四项均为开发检查，最后一项依赖给定的生效时间，无法外推到生效时间未知或任意乱序。

## 维护和使用成本

[实测明细](../output/air_cost.json)通过一次预热后随机轮换执行 7 次。下表为中位数，单位毫秒。每种方法均重新读取已解析邮件存档、提取事件、维护并将 96 期完整三表、增量及原件定位写入本地临时文件。各组输出同为 1,284,002 字节，逐轮哈希相同。时间含首建和导出，不含网络采集、旧 mbox 预处理、研究评审、额外审计明细落盘和人工成本。

| 方法 | 三个业务函数合计调用 | 更新 CPU | 全程 CPU | 全程墙钟 |
|---|---:|---:|---:|---:|
| G4-A+B | 2,779 | 91.38 | 228.69 | 229.83 |
| I+ | 6,223 | 5.22 | 140.90 | 141.61 |
| I | 6,249 | 4.38 | 137.56 | 138.00 |
| K | 76,851 | 30.05 | 161.92 | 162.43 |

**G4-A+B 减少了业务函数调用，但全程 CPU 比 I+ 多约 62%，约 88 毫秒。** [独立剖析](../output/air_profile.json)只测 96 次更新。递归复制占带分析器运行的更新累计时间约 85%，其中提交和读取多次复制记录。G4 额外保留详细前后状态、链接与来源，事件日志序列化为 932,484 字节。更新过程 Python 新分配内存峰值约 4.09 MB，I+ 约 0.095 MB，不含共用输入及全进程内存。两者审计详细程度不同，开销差不能全部归因于关系索引。优先检查能否在保留旧状态可追溯性的同时共享未变记录。

## 复验

在 G4_集成_v1 目录执行 `PYTHONPATH=. python3 -B checks/check_air.py`。可以依次附加 3、19、46、89、96 复验各批。默认不复写输出。单独复测成本可用 `PYTHONPATH=. python3 -B -c 'from checks.check_air import benchmark; print(benchmark()["medians"])'`。时间会波动。

仅复测更新剖析时，在该目录以 `PYTHONPATH=. python3 -B` 运行以下代码。累计时间含被调用函数，不能相加。

```python
import cProfile,gc,pstats,tracemalloc
from checks.check_air import *
events=list(intake(rows()))
def playback(cls):
    z=cls()
    for event in events:z.step(event)
    return z
profile=cProfile.Profile()
profile.runcall(playback,Airflow)
stats=pstats.Stats(profile).strip_dirs()
times={name:round(data[3],6) for (path,line,name),data in stats.stats.items()
       if (path,name) in {('core.py','record'),('core.py','commit'),('copy.py','deepcopy'),('adapt_air.py','step')}}
memory={}
for m,cls in METHODS.items():
    gc.collect()
    tracemalloc.start()
    model=playback(cls)
    live,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    memory[m]={'active':live,'peak':peak}
    del model
print(times,memory)
```
