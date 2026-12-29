# G5.5 单组评测复核

[运行记录](../../../05_实验记录/G55-SCB-SOLO-001/记录.md) · D013〔原档〕 · [原正式入口](../StateChangeBench正式评测/README.md)

本目录服务于已完成的 G55-SCB-SOLO-001。只执行 G5.5。原论文表格仅用于解释，未启动任何其他方法。固定配置及分母以已封存计划为准。初次结果、兼容性续跑、事后文本读数属于同一批题的三种覆盖口径，禁止当成独立重复或将局部成绩替代正式全卷成绩。

## 不联网的复核方式

在项目根目录执行下列命令。只对已经封存的记录复核。已存结果如有改变会报错，不覆写原件。重放只用已发生的请求和回复。

~~~zsh
cd 04_方法与代码/关系网适配/StateChangeBench单组评测
py=../../对照方法/StateGraph/.venv/bin/python
first=eae77c71e254b7afa2aa1a1741cf19aa142e612dbfbbfe8f22eba1a0207d3339
continued=a62d353303b958af8880e3b6476bddbe6d62e882953c7ed9faf7c1ddf6d451a7
view=8d83ee5240366a10f70da8dc13b7dc7fe5b55718339c87fdc9dd644b7076bda3
"$py" -ISB readout.py recheck "$first" "$continued" "$view"
"$py" -ISB assess_sealed.py "$view"
"$py" -ISB diagnostics.py "$view"
"$py" -ISB origins_check.py "$view"
(cd ../../../05_实验记录/G55-SCB-SOLO-001 && /usr/bin/shasum -a 256 -c SHA256SUMS)
~~~

## 文件职责

- `solo.py` 使用原正式入口与同一模型接口，按单组方式逐题留存。`verify_generation.py` 为已完成的联网探测，复核无需再次执行。
- `continuation.py` 按摘要逐次校验已收到的响应，保留稳定依据原文中可选理由为空的情况。`retained_host.py` 复用独立宿主的原流程，仅在外层将 G 已明确拒绝的意见记为拒绝并保留宿主原生不确定结果。未修改原 G 核心、登记表或旧目录。两段共用每题调用与金额上限，不对已答步骤重采样。
- `readout.py` 独立核对实际请求、回复、用量、所有来源和两阶段封存。额外解析明确的四字段文本，任何矛盾、歧义或缺失均不猜测。`assess_sealed.py` 在另一离线进程再次核验后加载原 v5，`solo_metrics.py` 使用原对齐与计分函数。按每层已知 TP、FP、FN 和缺失题的目标与非目标数量计算逐指标极值。`diagnostics.py` 独立计数，`origins_check.py` 检查使用声明和前提来源是否对应。
- 两段运行的 API 入口不属于离线复核命令。未授权新批次时不要再次付费运行。若更换模型、任务提示、判定约定或单题上限，单独记录并与本次分开。
