# 2026年12月12日科研表达与文档整理验证

基线：`cfa4f3dbc8ace32580d6395773923fdd2fc1cfb7`，独立分支 `docs/research-writing-20261212`。

README 从19,196字符、390行缩为3,731字符。模型配置集中于 `docs/rl_agent/USER_GUIDE.md`；原首页历史置于 `docs/archive/PROJECT_HISTORY.md`。重复的 FINAL_ACCEPTANCE.md 改为 FINAL_ACCEPTANCE_V2.md 的链接入口。冻结 V6 Word、PDF、Markdown 及原始研究数据按原字节保存，科研表达稿独立存放。

DOC-014：科研总报告表头为8列，数据行混入NSV的3列，导致NSVF指标错位。以原始 `method_outer_seed.csv` 的protocol与method列重建显示，空指标保留缺失；CVaR只有1/25次运行具有接受样本。回归 `test_formal_research_table_uses_nsvf_columns_and_missing_support` 核对协议、列宽与有效分母。原始CSV及统计结果保持冻结。

DOC-015：网页报告位于 `web/docs/site_reports`，其相对路径仍按原reports目录计算，造成67条失效引用。仅调整链接层级。回归 `test_packaged_report_links_resolve_from_their_actual_directory` 检查打包副本的本地引用。

DOC-016：原Ubuntu打包清单未纳入README引用的科研指南和RL依赖文件。包含docs、paper、requirements-rl.txt、AGENTS.md及PAPER_V6.md；回归 `test_release_includes_readme_documents_and_rl_install_requirements` 检查当前首页入口。清单由现有构建器重新生成，并由verify_bundle校验全部文件及60个研究模型。

报告模板沿用原数值计算与工件来源，按 Research Objective、Data and Methods、Experimental Configuration、Results、Discussion、Limitations、Conclusion、Reproducibility 组织。`test_research_report_structure_preserves_all_numeric_evidence` 核对章节与原报告数值多重集合一致。结构化Agent Schema、Fact Registry、来源/单位校验、预算和医学约束保留。

实际运行命令：

```text
python -B -m pytest tests web/backend/tests research_extensions/rhythm_fusion/tests research_extensions/uncertainty/tests -q
npm --prefix web/frontend run typecheck
npm --prefix web/frontend run build
playwright test --config=web/frontend/research-review.config.ts
python -B -m pytest tests/rl_agent/test_research_presentation.py web/backend/tests/test_inference_report.py tests/test_linux_path_fix.py -q
python deploy/ubuntu22/build_release.py --manifest-only
python -B deploy/ubuntu22/verify_bundle.py --files-only
```

完整Python回归198项与11个子测试通过；新增发布检查后的相关回归11项通过。TypeScript与构建通过；4项浏览器用例通过，包含8个科研路由、报告、策略回放和移动布局。浏览器使用原测试副本，端口8179；仅重定向截图、数据库和输出目录，独立配置及原始日志存于本次外部审查资料。

初次pytest命令中的research_extensions/tests路径不存在，未执行测试。修正入口后4项研究用例缺少development.npz；核对已有工件SHA-256为84c34c5e843f9d120eb54a4c9632c7da9f84b1af016104fbfc73920beb5367e8、104581198字节，补齐后完整通过。初次隔离浏览器配置的占位符替换错误发生在测试加载阶段；修正后4项通过。未重训正式模型或重新执行正式科研实验，未发起LLM服务请求。

遗留：冻结历史论文快照保留其原相对图路径；当前正文及网页报告使用可解析入口。构建器生成的minified umi.js包含字符串中的尾随制表符，按原构建产物保留。原有Pandas弃用提示及Gym空间范围提示不影响本次测试。远端推送、GitHub About更新与服务器部署未执行。
