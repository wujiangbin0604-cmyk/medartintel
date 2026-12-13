"""Assemble complete research chapters, verified references and portable figures."""
from pathlib import Path
import json,re,csv,shutil,hashlib,statistics
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7';PARTS=V/'parts'
DATA=Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210')
NAME='ECG_AI_综合科研版V7';MD=ROOT/'paper/draft'/f'{NAME}.md'

def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def clean(s):return re.sub(r'!\[([\s\S]*?)\]\(([\s\S]*?)\)',lambda m:'!['+re.sub(r'\s+',' ',m[1])+']('+re.sub(r'\s+','',m[2])+')',s)
def fig(cap,name):return f'\n\n![{cap}](../v7/figures/{name}.png)\n\n'
def add_before(s,heading,content):
    assert heading in s,heading
    return s.replace(heading,content+heading,1)

def bibliography(s):
    rows=json.loads((V/'REFERENCES_RAW.json').read_text(encoding='utf-8'));refs={r['key']:r for r in rows}
    refs['holm1979']={'key':'holm1979','title':'A simple sequentially rejective multiple test procedure','authors':['Sture Holm'],'year':1979,'venue':'Scandinavian Journal of Statistics','volume':'6','pages':'65-70','doi':'','url':'https://ndlsearch.ndl.go.jp/en/books/R100000136-I1572543024862166272','status':'library_catalog_metadata_verified','checked':'2026-12-12','note':'Primary PDF and JSTOR blocked direct retrieval; National Diet Library/CiNii record verifies author, year, volume and pages. DOI not asserted.'}
    refs['sutton2018'].update(title='Reinforcement Learning: An Introduction',authors=['Richard S. Sutton','Andrew G. Barto'],year=2018,venue='MIT Press',edition='2nd',status='primary_pdf_metadata_verified',note='Title, authors, edition, publisher and copyright year checked from retrieved PDF frontmatter.')
    refs['yao2023'].update(year=2023,venue='International Conference on Learning Representations',note='arXiv v3 is identified as ICLR 2023 camera-ready on primary record; DOI field left empty for conference version.')
    refs['incart'].update(authors=['Evgeny Yakushenko'],year=2008,venue='PhysioNet',note='Official dataset record, 1.0.0, 2008-05-01; no DOI inferred.')
    mapping={};used=[]
    def replace(m):
        keys=[x.strip().lstrip('@').lower() for x in re.split(r'[;,，]',m[1]) if x.strip()]
        for key in keys:
            assert key in refs,key
            assert refs[key]['status']!='retrieval_failed',key
            if key not in mapping:mapping[key]=len(mapping)+1;used.append(key)
        return '['+','.join(str(mapping[k]) for k in keys)+']'
    s=re.sub(r'\[@([^\]]+)\]',replace,s)
    def author(a):
        if ',' in a:family,given=a.split(',',1)
        else:
            bits=a.split();family=bits[-1];given=' '.join(bits[:-1])
        initials=' '.join(x[0].upper() for x in given.split() if x)
        return family.upper()+(' '+initials if initials else '')
    entries=[];audit=[]
    for key in used:
        x=refs[key];meta=x.get('metadata',{})
        year=x.get('year') or (x.get('date',[''])[0][:4] if x.get('date') else '')
        venue=x.get('venue') or meta.get('citation_journal_title',meta.get('citation_conference_title',meta.get('citation_inbook_title',[''])))[0]
        if not venue:
            venue='Advances in Neural Information Processing Systems' if 'neurips' in x['url'] else 'Proceedings of Machine Learning Research' if 'mlr.press' in x['url'] else 'Journal of Machine Learning Research' if 'jmlr' in x['url'] else ''
        authors=[a for a in x.get('authors',[]) if a.strip()];assert authors,key
        title=re.sub('<[^>]+>','',x['title']).strip();assert title and year and venue,(key,title,year,venue)
        volume=x.get('volume') or meta.get('citation_volume',[''])[0]
        pages=x.get('pages') or (meta.get('citation_firstpage',[''])[0]+'-'+meta.get('citation_lastpage',[''])[0]).strip('-')
        if key=='elyaniv2010':volume='11';pages='1605-1641'
        names=', '.join(author(a) for a in authors[:3])+(', et al.' if len(authors)>3 else '')
        kind='M' if key=='sutton2018' else 'DB/OL' if key=='incart' else 'J' if x.get('retrieved_metadata',{}).get('type')=='journal-article' or key in ['elyaniv2010','holm1979'] else 'C'
        tail=(f', {volume}' if volume else '')+(f': {pages}' if pages else '')
        record=f'[{mapping[key]}] {names}. {title}[{kind}]. '+('2nd ed. ' if key=='sutton2018' else '')+f'{venue}, {year}{tail}.'
        record+=' DOI: '+x['doi']+'.' if x.get('doi') else ' '+x['url']+'.'
        entries.append(record)
        audit.append({'number':mapping[key],'key':key,'authors':'; '.join(authors),'title':title,'year':year,'venue':venue,'doi':x.get('doi',''),'verified_url':x['url'],'verification':x['status'],'reading_scope':'Primary bibliographic record and method description; book frontmatter for metadata; Holm catalog metadata','note':x.get('note','')})
    with (V/'REFERENCE_VERIFICATION.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(audit[0]));w.writeheader();w.writerows(audit)
    save(V/'REFERENCES.json',[refs[k] for k in used]);save(V/'REFERENCE_NUMBERING.json',mapping)
    return s,entries

def main():
    root=(PARTS/'front_and_discussion.md').read_text(encoding='utf-8');front,discussion=root.split('<!--DISCUSSION-->')
    s=front+'\n'+''.join((PARTS/n).read_text(encoding='utf-8')+'\n\n' for n in ['chapters_01_05.md','chapters_06_07.md','chapter_07.md','chapters_08_09.md'])+'\n'+discussion
    s=clean(s)
    additions=[
        ('## 1.6 当前研究问题',fig('图1-ROUTE 心电智能分析的统一研究路线。示意图将信息表征、可靠性、预算决策和策略经验连接为四个递进问题，各模块的实验协议分别评价。','research_route')),
        ('## 1.8 论文结构',fig('图1-RQ RQ1–RQ4的递进关系及证据单位。示意图；患者、心拍、任务与随机种子是不同统计单位。','rq_relationship')),
        ('## 3.8 校准患者隔离',fig('图3-PROTOCOL 患者隔离与嵌套证据构建。示意图；历史固定划分、节律融合内部分组与RL三内层交叉拟合分别保留。','patient_protocol')),
        ('## 6.3 状态空间设计',fig('图6-ENV 预算约束下的心电证据获取环境。示意图；标签只参与训练回报和离线评价，未购工具的结果不进入可见状态。','decision_environment')),
        ('## 6.14 奖励敏感性实验',fig('图6-FOREST NSVF患者配对效用差异。37患者，种子先在患者内平均，5000次患者bootstrap，60项比较统一Holm校正；区间不包含完整训练种子不确定性。','patient_utility_forest')),
        ('## 7.3 经验存在性研究',fig('图7-FRAME 策略经验的存在性、复现性和泛化性框架。示意图；内部表示知识与行为规则经验采用不同操作化对象，均需要独立对照。','knowledge_framework')),
        ('## 8.3 心电工具注册机制',fig('图8-FLOW LLM自主、RL建议与Hybrid三种职责路径。示意图；任务、工具、预算与证据保持匹配，动作决策归属不同。','llm_rl_workflow')),
        ('## 8.8 工具预算及状态管理',fig('图8-FACT 从工具计算到报告的Fact Registry追溯。示意图；数值引用、单位与证据归属由确定性规则校验。','fact_registry')),
        ('## 9.2 ECG波形浏览与专家标注',fig('图9-ARCH 研究方法在平台中的分层实现。示意图；公开平台与本地经验研究模块的版本范围分别记录。','platform_architecture'))]
    for heading,content in additions:s=add_before(s,heading,content)
    # Display equations supplement the existing explanatory prose; definitions use
    # exactly the implemented finite-sample metrics and masked Bellman targets.
    equations={
      '## 2.8 马尔可夫决策过程':[
        r'U_{max}(x)=1-\max_k p_k(x),\quad H(x)=-\sum_k p_k(x)\log p_k(x)',
        r'C=\frac{\sum_i g_i}{n},\quad R=\frac{\sum_i g_i\,1(\hat y_i\ne y_i)}{\sum_i g_i}'],
      '## 2.10 风险敏感强化学习':[
        r'y^{DQN}=r+\gamma(1-d)\max_{a\in\mathcal A(o^\prime)}Q_{\theta^-}(o^\prime,a)',
        r'a^*=\arg\max_{a\in\mathcal A(o^\prime)}Q_\theta(o^\prime,a),\quad y^{DDQN}=r+\gamma(1-d)Q_{\theta^-}(o^\prime,a^*)',
        r'\tau_i=(i+0.5)/N,\quad L=(1/N^2)\sum_i\sum_j|\tau_i-1(\delta_{ij}<0)|\,L_1(\delta_{ij})'],
      '## 3.11 数据泄漏控制':[
        r'P_k=\frac{TP_k}{TP_k+FP_k},\quad R_k=\frac{TP_k}{TP_k+FN_k},\quad F_{1,k}=\frac{2P_kR_k}{P_k+R_k}',
        r'\operatorname{MacroF1}=\frac{1}{K}\sum_{k=1}^K F_{1,k},\quad \operatorname{BA}=\frac{1}{K}\sum_{k=1}^K R_k',
        r'\operatorname{Brier}=\frac1n\sum_i\sum_k(p_{ik}-1(y_i=k))^2',
        r'\operatorname{ECE}=\sum_b\frac{|B_b|}{n}\,|\operatorname{acc}(B_b)-\operatorname{conf}(B_b)|']}
    for heading,values in equations.items():s=add_before(s,heading,'\n\n'+'\n\n'.join('$$ '+v+' $$' for v in values)+'\n\n')
    s=add_before(s,'## 4.7 四模型消融实验','\n\n形态与时序信息融合已有分类研究基础，本文的贡献在于患者隔离、同预算打乱对照及逐类可靠性分析，而不是首次提出两类输入的拼接[@mondejar2019]。\n\n')
    chapter=0;equation_counts={}
    lined=[]
    for line in s.splitlines():
        m=re.match(r'# 第(\d+)章',line)
        if m:chapter=int(m[1])
        if line.startswith('$$'):
            equation_counts[chapter]=equation_counts.get(chapter,0)+1
            value=line.strip('$ ').rstrip('.')
            line='$$ '+value+r' \qquad ('+f'{chapter}-{equation_counts[chapter]}'+') $$'
        lined.append(line)
    s='\n'.join(lined)
    # Figure numbers follow actual order, with all in-text mentions remapped.
    mapping={};counts={}
    for cap in re.findall(r'!\[([^\]]+)\]\(',s):
        m=re.match(r'(图(\d+)-[A-Za-z0-9_]+)',cap);assert m,cap
        chapter=m[2];counts[chapter]=counts.get(chapter,0)+1;mapping[m[1]]=f'图{chapter}-{counts[chapter]}'
    for i,(old,new) in enumerate(sorted(mapping.items(),key=lambda kv:-len(kv[0]))):s=re.sub(re.escape(old)+r'(?![0-9A-Za-z_])',f'FIGTOKEN{i}TOKEN',s)
    for i,(old,new) in enumerate(sorted(mapping.items(),key=lambda kv:-len(kv[0]))):s=s.replace(f'FIGTOKEN{i}TOKEN',new)
    save(V/'FIGURE_NUMBERING.json',mapping)
    # Resolve the public and original-workspace roots to a self-contained paper figure set.
    figures=[];targetdir=V/'figures/reused';targetdir.mkdir(exist_ok=True)
    plot_index={}
    for catalog_path in (V/'figures').rglob('catalog.json'):
        catalog=json.loads(catalog_path.read_text(encoding='utf-8'))
        for entry in catalog.get('figures',[]) if isinstance(catalog,dict) else catalog:
            plot_index[entry.get('name',entry.get('id',''))]=(entry,catalog_path)
    def image(m):
        cap,link=m[1],m[2];source=(MD.parent/link).resolve()
        if not source.is_file():
            rel=link.replace('../../','')
            candidates=[DATA/rel,Path('D:/MedArtIntel_V7')/rel]
            source=next((p for p in candidates if p.is_file()),source)
        assert source.is_file(),link
        data=source.read_bytes();digest=hashlib.sha256(data).hexdigest()
        if not source.is_relative_to(V):
            destination=targetdir/(digest[:10]+'_'+source.name);destination.write_bytes(data)
            for ext in ['.svg','.csv','.json']:
                p=source.with_suffix(ext)
                if p.is_file():(destination.with_suffix(ext)).write_bytes(p.read_bytes())
        else:destination=source
        relative='../v7/'+destination.relative_to(V).as_posix()
        entry,meta_path=plot_index.get(source.stem,({},None))
        kind='schematic' if entry.get('kind')=='schematic' or 'architecture' in source.name else 'interface' if 'ecg_1672' in source.name else 'data'
        figures.append({'number':cap.split()[0],'caption':cap,'source':str(source),'source_sha256':digest,'paper_file':relative,
            'svg':str(destination.with_suffix('.svg')) if destination.with_suffix('.svg').exists() else '',
            'csv':str(destination.with_suffix('.csv')) if destination.with_suffix('.csv').exists() else '',
            'kind':kind,'plot_metadata':str(meta_path) if meta_path else ''})
        return f'![{cap}]({relative})'
    s=re.sub(r'!\[([^\]]+)\]\(([^)]+)\)',image,s)
    save(V/'FIGURES.json',figures)
    with (V/'FIGURE_CATALOG.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(figures[0]));w.writeheader();w.writerows(figures)
    s,entries=bibliography(s)
    s+='\n\n# 参考文献\n\n'+'\n\n'.join(entries)
    s+='''

# 附录A 研究协议与工件索引

各阶段研究的标签空间、患者来源和评价单位不同。表A-1列出其对应关系；逐项数值来源、统计方法与文件哈希见随论文保存的EVIDENCE_MAP.json和NUMERICAL_AUDIT.csv。原模型权重、患者划分、逐拍预测和接口失败记录按原研究目录保留。

表A-1 研究结果的协议索引。

|研究阶段|数据与评价单位|主要工件|解释范围|
|---|---|---|---|
|历史分类|31/6/6患者固定划分；保存逐拍预测|results/classification|既有固定测试，非新增盲测|
|节律融合与阈值|37开发患者，4模型×3种子×5外层|rhythm_fusion与uncertainty结果|60次训练、独立患者阈值|
|正式RL|5外层、3内层、5RL种子|formal_summary主表与患者统计|310行评价、60组患者配对|
|表示、干预与迁移|训练侧探针、外层患者、INCART单拆分|representation_v2等原工件|探索性知识及有限外部来源|
|LLM接口与协同|固定心拍与任务；各轮独立|llm、llm_v3与rl_llm_sharing|工作流、分类与资源分开|
|行为经验|独立N/V划分、源种子与目标策略|experience主实验及独立补充|候选验证、复现与复用|

完整原研究区保存部分未纳入紧凑公开仓库的表示、干预和逐请求工件。复核路径以相对来源与内容哈希关联，绝对磁盘位置只用于本机复现定位。公开统计表、论文配套数据与原研究工件的对应关系独立记录，不以专题概述代替逐行结果。

# 附录B 复现与研究透明度

结果复核读取已冻结的分类预测、折外结果、策略轨迹与患者配对统计。文档构建仅整理既有研究，未重新训练正式模型、重新选择外层超参数或新增收费LLM调用。文献元数据通过正式期刊会议、数据库与书目记录核查；没有可核验DOI的文献按其实际记录著录。

研究使用公开MIT-BIH及INCART记录开展回顾性方法评价，不涉及新增受试者招募或临床干预。作者负责数据解释与论文结论。软件和AI工具用于辅助开发、资料整理、统计核对和文字修订，工具输出不作为独立实验结果。

复现分为三部分：保存工件的数值复算、对应协议下的重新训练，以及研究系统运行。前者可通过配套审计脚本读取冻结预测和统计；重新训练需要原始数据、划分、环境和计算预算；系统运行依赖已保存模型与前端构建。Windows软件验证、实际LLM任务实验和跨患者研究各有时间与作用范围，论文分别引用。

# 致谢

感谢公开心电数据库、原方法研究及开源软件的维护者提供研究基础。数据、算法和软件按实际来源引用，其已有贡献与本文的方法实证及系统整合分别说明。
'''
    assert not re.search(r'\[@|FIGTOKEN|<!--DISCUSSION-->',s)
    MD.write_text(s.strip()+'\n',encoding='utf-8')
    heads=re.findall(r'^#{1,3} .+$',s,re.M)
    (V/'RESEARCH_STRUCTURE.md').write_text('# V7研究结构\n\n研究主线为信息获取、表征、可靠性、预算决策与策略经验。\n\n'+'\n'.join('- '+h.lstrip('# ') for h in heads)+'\n',encoding='utf-8')
    (V/'CONTRIBUTIONS.md').write_text('''# 研究贡献与证据边界

1. 患者独立的波形—历史RR融合与可靠性评价。60次受控训练及独立阈值；融合有平均收益，但S/F及患者差异保留。
2. 预算约束的自主心电信息获取。310行正式评价、60组患者配对；DQN优于贪心，相对融合未显示统计显著优势，监督效用是强对照。
3. LLM、冻结RL与确定性工具分工的科研Agent。Fact Registry及各轮独立真实任务，工作流成功与分类正确、资源消耗分开。
4. 策略经验的存在性、复现性与泛化性研究框架。稳定性0/5种子和0/5外层，独立提取20/20完成、10候选0激活；有效复用尚待更充分证据。

上述贡献为受控实证、评价方法与研究系统整合，不把已有算法组合表述为新算法；不将回顾性或有限外部研究写成临床有效性。
''',encoding='utf-8')
    print(json.dumps({'draft':str(MD),'cjk':len(re.findall('[\u4e00-\u9fff]',s)),'headings':len(heads),'figures':len(figures),'references':len(entries),'tables':len(re.findall(r'^表[0-9A-Z]+-',s,re.M))},ensure_ascii=False))
if __name__=='__main__':main()
