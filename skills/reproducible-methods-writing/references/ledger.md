# 参数与步骤的来源核查

台账顶层有 evidence 和 items 两个数组。证据写 id、相对来源文件、locator 和足够复核的短引。对普通文本设置 text_path，精确行号用 line 2、lines 2-3 或第 2 行，校验器在该范围内匹配。图像和复杂表格留原件、页、行列或字段定位，另做人工核对。

参数项写 id、statement、status、evidence_ids、scope（阶段）、run、parameter、value 和有据的 unit。value_origin 区分 default、planned、override、effective、derived。相同运行、阶段、参数、来源类别的不同值应复核。旧清单可继续省略 value_origin。材料记录的执行参数还要出现在正文正确的阶段，并核对其与数据划分和对照选择一致。

## 最小调用示例

随包两份合成输入模拟 R2 的默认值与已生效设置。工程真实日志确认 threads=4；默认值为 8。正文示意为“R2 的采样阶段使用 4 个线程”，两项原始记录同时进入参数表。

从 Skill 根目录调用：

~~~sh
python scripts/audit_evidence.py examples/parameters.json --source-root examples
~~~

示意输出为 `ok: true`、`evidence_count: 2`、`item_count: 2`、`review: []`。把日志证据的定位从 line 2 改为 line 1，核验应返回非零退出码并指出短引不在所报行。合成示例仅说明调用和输出形态。

为了核验错轮和错阶段，在证据对象中可补 run、scope 和 value_origin。用于支持已定值的证据与参数项共享这些字段时，值必须一致。用 conflict 或 inference 表达需要并列的不同语境。已提供的原始文本文件优先用于逐行核对，text_path 可以指向确有必要的可核查转录。

状态为 inference、conflict、missing 或 not_reported 的项目都要提供具体的 reason。待补材料可以另列 required_evidence。正文文本的行锚点可写成 run.txt:2 或 run.txt:2-3。用 --document 同时检查正文所写的源文件与行范围，再用原文核对该行确实支持陈述。
