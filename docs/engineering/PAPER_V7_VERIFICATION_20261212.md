# 2026年12月12日V7文档核验

范围：科研论文与入口文档。没有修改应用、训练配置、模型或原实验结果；没有新的API调用。应用206项测试等记录属于2026年12月10日，不能作为今天重新运行的结果。

## 观察到的问题与修复

- 表格数据行全粗：表格段落模板首run来自表头，直接复制继承w:b。生成器清除普通V3Table run的w:b/w:bCs，仅首行加粗；六列表等宽并采用2pt内边距，保留原10.5pt/14pt样式。
- 原生公式残留argmax及乘法粘连：数学转换前规范argmax为operatorname，并将指示函数前的细空格改为显式乘号；生成器与验证器均拒绝OMML文本中的原始反斜线。
- 流程跨节点箭头：非相邻同排连接改从节点外侧留白绕行，逐图及最终PDF复核。
- 既有RL图口径混合：改从冻结NSVF原行重绘，探针固定seed42后等折平均，干预固定fold0并提供随机控制，INCART保留单来源拆分。独立转录检查匹配806行、10,395格，旧图及原始数据保持不变。
- 两处章末过渡语形成近空白页：删除重复的章节连接句，不删实验、数值或论证；Word重新更新目录与PDF。

## 实际执行

```powershell
.\.venv\Scripts\python.exe -B paper/tools/audit_comprehensive_v7_numbers.py
.\.venv\Scripts\python.exe -B paper/tools/v7_figures.py
.\.venv\Scripts\python.exe -B paper/tools/v7_protocol_figures.py
.\.venv\Scripts\python.exe -B paper/tools/v7_intervention_figure.py
.\.venv\Scripts\python.exe -B paper/tools/v7_plot_audit.py
python -B paper/tools/assemble_comprehensive_v7.py
python -B paper/tools/build_comprehensive_v7.py
powershell -File paper/tools/word_export.ps1 -InputDocx <独立临时副本> -OutputPdf <临时PDF> -UpdateCopy
python -B paper/tools/finalize_v7_fields.py <目录已更新副本>
powershell -File paper/tools/v7_word_export.ps1 -InputDocx <只读导出副本> -OutputPdf <最终PDF>
python -B paper/tools/validate_comprehensive_v7.py --render
python -B paper/tools/validate_comprehensive_v7.py
```

`python`文档命令在本机实际使用Codex bundled Python绝对路径，版本依赖及D盘辅助目录见论文复现说明。Word使用D盘唯一命名副本避免只读保存冲突；仅迁移字段缓存并按图片内容哈希恢复关系。

最终结果：PASS，86页，11章、24图、26表、10公式、24参考文献；136条数字目录均与实际打印页码匹配。24组保存预测、60组患者配对统计复算通过；1933条数值证据、141个来源哈希通过。V6学校样式XML逐字节一致，42份两工作区冻结版本文件保持原哈希。

每个最终页面都已渲染并按页检查；VISUAL_REVIEW和VALIDATION绑定实际DOCX/PDF哈希。科学审读为作者团队审读，不是外部盲审。内部自评分86/100，分项与限制见REVISION_SUMMARY。GitHub推送、服务器部署、额外训练及临床有效性不在本次实际执行范围。
