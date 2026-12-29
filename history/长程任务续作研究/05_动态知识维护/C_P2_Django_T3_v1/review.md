# T3 匿名评审

只读本目录 blind/T3.json、hidden/grade.md、assignment.json、inputs/T3.json、sources/T3/docs 及同级 C_P2_Django_v1 的 inputs/T1.json、inputs/T2.json、sources/T1/docs、sources/T2/docs。不得读取评审参考、程序输出、其他评语或旧成绩。按 id 首位数字找阶段，inputs 的 meta 定位文件，D 为带原件行号的摘取，F 为原件。先按实际可见 packet 判 V，再只看 answer.body 判 A。引用另查随附和支持性。能够查阅全库不表示全库随包发送。无法验证某一项目建议不等于它错误。完整标注 Python 示例只用 ast.parse 检语法，不执行。

输出 JSON 对象，以每份 code 为键，值含 V、A 两个布尔数组，各七项；extraV、extraA 两个布尔值表示其余关键事项合格；reason、citation 分别说明判定与出处；distortions 为局部问题及行动影响的字符串数组，无则空。suppV、suppA 各列两个字符串，按 grade 附加行动（a）（b）顺序，每项用 全、部分、未提、错误、无包 或 无稿。“全”对（a）需明确限定 FileSystemStorage、可选覆盖及旧 OS_OPEN_FLAGS 弃用，对（b）需两版修复、特定条件及内置例外；等效表达即可。没有原文或成稿时按规则逐项处理，不能臆测其本来可以成功。
