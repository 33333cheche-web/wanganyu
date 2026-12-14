# -*- coding: utf-8 -*-
"""文案文风体检：禁用词 / 慎用词 / 钦定术语 / 自称 / 可疑句式。

用法:
    python check_wording.py <file> [--json out.json] [--brand 主体名[,主体名...]] [--mode report|literary]

    --brand  当前项目的我方主体名（如 沃橙）。用于核查自称是否统一；
             不传则只报「我们 / 咱们」并提示。
    --mode   体裁模式。默认 report（方案体，跑下方 1–11 项）；
             传 literary / essay / human / prose 切人间体（散文、随笔、叙事）：
             暂停第一人称 / 隐喻 / 口语 / 碎句判罚，改跑「人味体检」（第 12 项）。

支持 .html / .htm（自动剥离 base64、<script>、<style>）与 .md / .txt 纯文本。
HTML 按 frame 标注所在页；纯文本标注行号。

检查项:
  1. 乱码 U+FFFD（文案质量）
  2. A 级禁用词（出现即改）
  3. B 级慎用词（读语境再定）
  4. C 级钦定术语的存在性提示（确认没有被误改）
  5. 自称：指代不清的「我们 / 咱们」；项目主体名出现次数
  6. 句式：不是……而是……、不只是……而……、第二人称煽动
  7. 破折号：自动区分「引出并列清单」（方案排版用法，保留）与「揭晓式」（待改）
  8. 通用规则（第三层判据）：翻案腔家族、冒号滥用（提示语 / 空转引列表）、起手式、
     段首零主语、翻译腔（只五种）、概括词盖住具体值、第二层另收（名词化 / 程度直译 / 复数硬译）
     ⚠ 第三层是**默认值**，与个人文风判据冲突时以个人文风为准，且需按方案体裁判断豁免。
       完整词面清单与实测依据见 references/ai-tells.md，适用边界见 edit-discipline.md 第七、八节。
  9. 翻案腔用量预算：把「先否定再肯定」全家族（句式两项 + GENERIC 里所有「翻案腔·」条目）
     合并计数，超出预算即报「重复使用」。**非必要不用**：默认预算 1 处，长稿（≥8000 字）2 处。
     依据见 references/banned-words.md 的「用量条款」。
 10. 口语叙述体：活儿 / 在跑 / 冒头 / 一眼看完 / 烧了多少 等口语代称（2026-11-05 用户点名）。
     适用于产品介绍页、说明文档、操作指引，不限于报告。依据见 banned-words.md「口语叙述体」。
 11. 碎句：统计逗号 / 分号切出的分句里「不足 5 字」的占比，超过 25% 报「碎句偏多」。
     顿号不参与切分——那是并列清单，不是断句。改法：条件与结果用分号承接，补全主谓。
 12. 人味体检（仅 --mode literary）：升华结尾、顿悟模板、万能连接词、形容词堆叠（X 而 Y 的）、
     比喻引导词（仿佛/宛如/犹如/好似/像是）、空泛我们、玄虚起句、解释癖；并统计抽象大词密度
     （按段计，单段 ≥3 个报警）。判据与改法见 references/human-voice.md 第二节。

本脚本只扫文案，不查结构。页数 / 图片 / 页码 / 放映脚本请用
cheche-html-deck-edit 的 check_deck.py；版式重叠请用 html-slide-overflow-qa。

注意：只对**正文**运行。若对着修改对照表运行，命中的 A/B 级词是表里
「原文」列的记录内容，不是待改问题。
"""
import io
import re
import sys
import json

# A 级：硬禁用（用户点名）
A_WORDS = ['兜底', '接得住', '这个归', '咱', '搞定', '玩意儿', '一把梭', '完事了']

# B 级：慎用，读语境再定
B_WORDS = ['接着用', '心智', '维护人', '在旁边带', '写死', '跑通', '拉通', '抓手',
           '赋能', '闭环', '其实', '非常', '比较', '一定程度上', '相对来说']

# 隐喻化口语（报告体裁）：场景化、器物化、身体化比喻 + 第一人称议论。
# 2026-10-20 用户点名（「站在 xxx 椅子上想问题」「手上有什么牌」「不能动的柱子」）。
# 逐条替换见 references/banned-words.md 的「隐喻清单」与「报告体裁的第一人称」两节。
# 说明：命中在**引用原文**里属正常（媒体评论、受访者原话），人工放行即可。
META_WORDS = [
    '椅子上', '鞋子',                        # 视角代入的隐喻
    '手上有什么牌', '手里的牌',                # 资源
    '不能动的柱子', '三根', '柱子',            # 约束
    '摊开', '账本',                          # 现状盘点
    '这条腿', '两条腿', '没长出来',            # 结构性短板
    '病根', '死因',                          # 问题成因
    '扎手', '刺人', '刺痛', '更锋利',          # 感受强度
    '逼出', '咀嚼',                          # 思考动作
    '叫来', '买单', '嫁接', '被砍掉', '在路上', # 资金与引流
    '三件套', '同款', '双刃剑', '往下挖',       # 口语碎片
    '不好卖', '不性感', '不好拍', '抢不走',      # 价值判断口语
    '我的自问', '我认为', '我看过的', '我自己的',  # 报告体裁第一人称
]

# 口语叙述体（2026-11-05 用户点名）：用口语词代替业务词，适用于产品介绍页 / 说明文档 / 操作指引。
# 逐条替换见 references/banned-words.md 的「口语叙述体」一节。
# 说明：命中在**用户原话引用**或**人物对话**里属正常（那是语气不是叙述），人工放行即可。
# 「跑」不单字扫——跑通 / 跑一遍是技术术语，只收「在跑 / 跑着」这类口语用法。
# 「摊」不单字扫——摊开账本 / 摊牌 / 分摊 属正常词；只收「一摊 / 这摊活 / 三摊活」这类口头量词（2026-12-09 用户点名）。
COLLOQ_WORDS = ['活儿', '在跑', '跑着', '冒头', '一眼看完', '烧了多少',
                '告状', '门神', '长这样', '管三件事', '不会干的事', '那一下',
                '一摊', '两摊', '三摊', '这摊', '那摊', '哪摊', '摊活', '摊事']

# 人间体（文学 / 随笔 / 叙事）的 AI 病灶。2026-11-08 用户点名「写出像人的句子」。
# 逐条判据与改法见 references/human-voice.md 第二节。仅 --mode literary 时扫描。
# 说明：命中在**引用原文**里属正常，人工放行即可。
LITERARY = [
    ('升华结尾',      r'(?:这或许就是|这大概就是|这正是[^。\n\s]{0,18}(?:意义|注脚|答案)|愿我们)'),
    ('顿悟模板',      r'(?:那一刻|那一瞬间|忽然|突然)[^。\n\s]{0,6}(?:明白|意识到|懂得|醒悟)'),
    ('万能连接词',    r'(?:不仅[^。\n\s]{1,20}而且|既[^。\n\s]{1,16}又|无论是[^。\n\s]{1,16}还是'
                     r'|如果说[^。\n\s]{1,20}那么|正如[^。\n\s]{1,20}一样|与此同时)'),
    ('形容词堆叠·X而Y', r'[\u4e00-\u9fff]{2}而[\u4e00-\u9fff]{2}的'),
    ('比喻引导词',    r'(?:仿佛|宛如|犹如|好似|像是)'),
    ('空泛我们',      r'(?:让我们|我们都|我们终将|我们会|我们总)'),
    ('玄虚起句',      r'(?:^|\n)\s*(?:或许[，,]|在这个[^。\n\s]{0,12}(?:世界|时代)|很长一段时间以来)'),
    ('解释癖',        r'(?:这意味着|也就是说|换句话说|说白了就是)'),
]

# 提案体（决策呈阅）：2026-12-03 华海康培训方案由 cheche 亲手改写后逆推。
# 这一层查「执行大纲腔」——句子本身没错，但读起来是讲师备课笔记，不是顾问判断。
# 规则、通篇对照与四条分寸见 references/proposal-voice.md。仅 --mode proposal 时扫描。
# 说明：命中在引用原文里属正常，人工放行即可。
PROPOSAL = [
    ('元叙述·这一板块讲的是', r'(?:这一|本)(?:板块|节|章|部分|小节)(?:主要)?(?:讲|说|做|安排)(?:的)?(?:是|了)'),
    ('元叙述·讲清N件事',     r'讲清[^。\n]{0,4}(?:三|四|五|几)件事'),
    ('元叙述·目的是',        r'(?:目的是|旨在|为了帮助(?:学员|团队|客户))'),
    ('备课语·目标定在',      r'(?:目标定在|本环节设计|设计意图|要求学员)'),
    ('能力说成我们干活',      r'(?:帮助|协助)(?:团队|学员|客户|同事)'),
    ('空转大词',            r'(?:范式|跃迁|三级跳|底座|护城河|穿透力|黄金判据|黄金[^。\n]{0,4}(?:序列|法则)'
                            r'|全栈|降维打击|生态位|飞轮|飞轮效应)'),
    ('翻译腔·在…层面',       r'在[^，。\n]{2,8}(?:层面|维度|视角)(?:上|下)?'),
]

# 抽象大词：单个出现不算错，一段里堆三个以上才是病灶。按密度报，不按命中逐条判。
ABSTRACT_WORDS = ['时代', '命运', '灵魂', '成长', '治愈', '力量', '温度', '热爱', '远方',
                  '底色', '注脚', '长河', '洪流', '褶皱', '肌理', '生命力', '诗意', '归途', '宿命']

# C 级：钦定保留，确认没被误改
C_WORDS = ['召唤', '卡点', '打通', '打法', '口径卡', '留痕', '血缘', '宽表', '语义层']

# 易误报：单独扫描并列上下文
CTX_WORDS = ['坑', '爬']

# ---------------------------------------------------------------- 第三层判据
# 通用去 AI 味规则。完整词面清单、改法、方案体裁处置与实测倍率见 references/ai-tells.md；
# 适用边界见 references/edit-discipline.md 第七、八节。
# ⚠ 这一层是**默认值**，与个人文风判据冲突时以个人文风为准；
#   且必须按方案体裁判断豁免，不能照单全改。
#
# 命名约定：
#   「翻案腔·」等 —— 通用规则（第三层）
#   「…（第二层）」 —— 通用层面测不出差异，因为本方文风偏好才收（见 ai-tells.md 第二节）
GENERIC = [
    # ---- 第 1 条 翻案腔：对立式已被 A 级/B 级词表覆盖，此处认"换皮" ----
    ('翻案腔·对立式换皮',    r'(?:并非|不在于)[^。！？\s]{1,24}?[，]?(?:而是|而在于)'),
    ('翻案腔·不是A，是B',    r'不是[^。！？\s]{1,18}?，是[^。！？\s]{1,18}?[。\n]'),
    ('翻案腔·递进换皮',      r'(?:不只是|不仅是|不仅|不只|远不止是|无非是)[^。！？\s]{1,24}?更(?:要|是|为)'),
    ('翻案腔·表面…实际',     r'表面[^。！？\s]{1,20}?实际上?'),
    ('翻案腔·看似…实则',     r'看似[^。！？\s]{1,16}?实则'),
    ('翻案腔·与其说…不如说',  r'与其说[^。！？\s]{1,20}?不如说'),
    ('翻案腔·你以为…其实',    r'你以为[^。！？\s]{1,20}?其实'),
    ('翻案腔·归结语',        r'说到底|答案恰恰相反|回头才发现'),
    # ---- 第 5 条 冒号滥用 ----
    ('冒号·提示语引出',       r'(?:一句话(?:总结|说|概括)|简单说|小结|结论|核心(?:是|在于)?'
                             r'|关键(?:是|在于)?|重点(?:是)?|原因(?:如下|有|在于)?'
                             r'|问题(?:是|在于)?|答案(?:是)?|本质(?:是|上)?'
                             r'|具体(?:来说|如下|包括)?|换句话说|也就是说|建议(?:是)?)\s*[：:]'),
    ('冒号·空转句引列表',     r'(?:^|\n)[^\n：:]{4,40}[：:][ \t]*\n[ \t]*(?:[-*+]|\d+[.、])'),
    # ---- 第 9 条 禁用起手式 ----
    ('禁用起手式',           r'(?:^|\n)\s*(?:说白了|说穿了|先说结论|先说重点|直接说结论)'),
    # ---- 第 11 条 段首零主语评论（只报段首；是否真的缺回指成分需人读）----
    ('段首零主语评论',        r'(?:^|\n)\s*(?:听起来|看起来|看上去|听上去|说到底'
                             r'|值得注意|不难看出|细看|再看|回过头看|问题在于|原因在于'
                             r'|结果是|有意思的是|更重要的是|关键在于|真正的)'),
    # ---- 第 10 条 翻译腔：只这五种，勿凭语感扩大范围 ----
    ('翻译腔·过长前置定语',    r'(?:一个|一种|一套|这种|这个)[^，。、；：！？\s]{15,}的[\u4e00-\u9fff]{2,5}'),
    ('翻译腔·当…时',         r'当[^，。\s]{2,20}(?:的时候|时)，'),
    ('翻译腔·前置话题壳',      r'(?:对于[^，。\s]{2,15}来说|对[^，。\s]{2,15}而言|就[^，。\s]{2,15}而言)'),
    ('翻译腔·句首连接词',      r'(?:^|\n)\s*(?:然而|因此|此外|与此同时|换言之|总而言之)[，、]'),
    ('翻译腔·这意味着',        r'(?:这意味着|这表明|这说明)'),
    # ---- 第 8 条 概括词盖住具体值（半自动：同段是否已有具体值要人读）----
    # 不用「效率提升 / 效率的提升」这类太泛的词面——实测在样本项目里 3 处命中
    # 全部是四组组名的固定副题（结构对仗），误报率 100%。
    ('概括词盖住具体值',       r'(?:显著提升|显著提高|大幅增长|大幅提升|大幅提高|明显改善|明显提升)'),
    # ---- 第二层另收：通用层面无区分力，因本方文风偏好才收 ----
    ('名词化/轻动词（第二层）', r'(?:完成了对|实现了|作出了|进行了|给予了|予以)[^。\n\s]{0,14}?'
                             r'(?:提升|优化|调整|改造|分析|评估|检查|讨论|支持)'),
    ('程度直译（第二层）',     r'(?:在某种程度上|一定程度上|从某种意义上说|在很大程度上|相对而言)'),
    ('复数硬译（第二层）',     r'(?:一系列的|各种各样的|诸多)'),
]

# ⚠ 所有第三层正则在字符类里都排除 `\s`。
# 原因：HTML 路径剥标签时用**等长空格**替换（保偏移守恒），不同元素的内容会黏成一段，
# 正则若不排除空白就会跨元素匹配，产出垃圾命中（实测 p63 曾把"一套方法"+隔了半个页面的"的点"配成一对）。
# 排除空白后，标签留下的空格天然阻断了跨元素匹配，纯文本侧无副作用（中文长定语本来不含空格）。

# 已按方案体裁确认豁免、脚本不再报的通用规则（留档说明，见 ai-tells.md 第一、三节）：
#   顿号罗列过密 / 序数词当小标题       → 方案里是目录索引与交付物清单，按体裁豁免
#   相邻句结构同款 / 拟人化喻体          → 方案体裁不适用（结构对仗是刻意设计）
#   破折号                          → 另设独立检查，自动区分排版用法与揭晓式
#   不收录清单（被动句 / 正文问句 / 句内排比 / 比喻等 17 项）
#                                    → 实测无区分力，禁止自动扫，扫了就是误伤



def load(path):
    raw = io.open(path, encoding='utf-8').read()
    is_html = path.lower().endswith(('.html', '.htm'))
    if is_html:
        s = re.sub(r'data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=\s]+', '', raw)
        s = re.sub(r'<script[\s\S]*?</script>', '', s)
        s = re.sub(r'<style[\s\S]*?</style>', '', s)
    else:
        s = raw
    return s, is_html


def make_pager(s, is_html):
    if is_html:
        spans = [(m.start(), m.group(1)) for m in re.finditer(r'<div class="frame (p\d+)"', s)]
    else:
        spans, pos = [], 0
        for n, line in enumerate(s.split('\n'), 1):
            spans.append((pos, 'L%d' % n))
            pos += len(line) + 1

    def which(i):
        r = '-'
        for st, pid in spans:
            if st <= i:
                r = pid
            else:
                break
        return r
    return which


def context(s, i, n, width=26):
    return re.sub(r'\s+', ' ', s[max(0, i - width):i + n + width])


# ---------------------------------------------------------------- 篇层体检
# 「句子都改干净了还是像 AI」的答案在这一层：骨架可预测、详略不分、无锚点、段段收口。
# 判据与改法见 references/anti-ai-shape.md。
#
# ⚠ 只测**可观测的形**，明确不测以下三项——ai-tells.md 第三节已实测它们人机无差异，
#    测了会诱导"为造节奏拆句"这种伪动作：
#      句长 CV / 相邻句长差 / 段落长度均匀度。
#    本文的"详略不分"讲的是**极值缺失**（有没有一段只有一两句、有没有一段真的铺开），
#    不是方差小，两者不是一回事。

CONCLUSION = ['才是', '就是', '本质', '意味着', '终将', '其实', '或许', '注定',
              '根本', '不过是', '这才是', '说明', '答案', '必然', '从来不',
              '说到底', '终究', '无非']

# 「段末抽象收尾」——AI 段落的末句极少停在具体事实上，而是落在一个抽象名词上收口：
# 「是提升培训价值的关键」「人才培养的路径」「业务增长的引擎」。
# 这一项比"结论连接词"稳得多：连接词可以避开，抽象名词收尾是模型写判断句的默认姿势。
ENDING_ABSTRACT = ['关键', '基础', '核心', '前提', '本质', '引擎', '机制', '维度',
                   '路径', '价值', '格局', '生态', '闭环', '体系', '能力', '水平',
                   '标准', '底线', '土壤', '底色', '注脚', '答案', '意义', '方向',
                   '趋势', '未来', '目标', '保障', '支撑', '动能', '势能', '红利',
                   '壁垒', '行为', '情境', '认知', '思维', '逻辑', '边界', '上限']


def split_sent(p):
    return [x.strip() for x in re.split(r'(?<=[。！？!?])', p) if x.strip()]


def build_shape(paras):
    """段落列表 -> 骨架体检结果。只给可核对计数，不编倍率。"""
    body = []
    for p in paras:
        ss = [x for x in split_sent(p) if re.sub(r'[\s\W_]', '', x)]
        body.append((p, ss))
    cnt = [max(1, len(ss)) for _, ss in body]
    chars = len(re.sub(r'\s', '', ''.join(paras)))
    avg = sum(cnt) / float(len(cnt))
    longest, shortest = max(cnt), min(cnt)

    closes, close_examples = 0, []
    for p, ss in body:
        if not ss:
            continue
        last = ss[-1]
        if any(w in last for w in CONCLUSION) or any(w in last for w in ENDING_ABSTRACT):
            closes += 1
            close_examples.append(last[:34])

    joined = ''.join(paras)
    n_num = len(re.findall(r'\d+(?:\.\d+)?', joined))
    # 中文数字也要算："十一月""三十个名额""十一年""四十分钟"是中文散文最常见的锚点形态。
    # 只认后面跟量词/时间单位的，避开"一下""一些""一直""一样"这类虚指。
    n_cn = len(re.findall(
        r'[一二三四五六七八九十百千万两]+[个位名天次年月日点秒分成人倍趟块元岁周页条款项来]',
        joined))
    n_quote = len(re.findall(r'[“"「][^”"」\n]{2,}[”"」]', joined))
    n_book = len(re.findall(r'《[^》]{1,30}》', joined))
    anchors = n_num + n_cn + n_quote + n_book
    per_k = (anchors / (chars / 1000.0)) if chars else 0

    heads = [re.sub(r'^[\s　#>*\-\d.、]+', '', p)[:2] for p in paras]
    rep = {}
    for h in heads:
        if h:
            rep[h] = rep.get(h, 0) + 1
    repeats = sorted([(v, k) for k, v in rep.items() if v >= 2], reverse=True)[:4]

    firsts = [ss[0][:46] if ss else p[:46] for p, ss in body]

    # 结论句：极值缺失才算病灶，不是方差小
    verdicts = []
    if not any(c <= 1 for c in cnt):
        verdicts.append('无一句成段的过渡段（最短 %d 句）' % shortest)
    if not any(c >= max(3, avg * 1.4) for c in cnt):
        verdicts.append('无铺开长段（最长 %d 句 / 均 %.1f 句）' % (longest, avg))
    rhythm = ('；'.join(verdicts) + ' —— 全文节奏是平的，详略未分') if verdicts \
        else '长短段都有（%d / %d 句，均 %.1f），详略成立' % (shortest, longest, avg)

    ratio = closes / float(len(cnt))
    if ratio >= 0.6:
        close_verdict = ('%d / %d 段末句落在抽象名词或判断词上（%.0f%%）—— 段段收口，'
                         '每段都在为被摘录而写' % (closes, len(cnt), ratio * 100))
    elif closes:
        close_verdict = ('%d / %d 段末句落在抽象名词或判断词上（%.0f%%）—— 有收口也有放手，比例健康'
                         % (closes, len(cnt), ratio * 100))
    else:
        close_verdict = '0 段抽象收尾 —— 全部停在具体事实上'

    if per_k < 8:
        anchor_verdict = ('%.1f 处/千字（数字 %d / 引语 %d / 书名 %d）—— 低于 8，'
                          '全文是概念在跑，没有可核对的具体物'
                          % (per_k, n_num + n_cn, n_quote, n_book))
    else:
        anchor_verdict = ('%.1f 处/千字（数字 %d / 引语 %d / 书名 %d）—— 锚点充足'
                          % (per_k, n_num + n_cn, n_quote, n_book))

    if repeats:
        open_verdict = '；'.join('「%s」开头 ×%d' % (k, v) for v, k in repeats)
    else:
        open_verdict = '无相邻段首同款'

    return {'para_count': len(cnt), 'chars': chars, 'avg_sent': round(avg, 1),
            'sent_counts': cnt, 'shortest': shortest, 'longest': longest,
            'close_ratio': round(ratio, 2), 'close_examples': close_examples[:4],
            'anchors': {'num': n_num, 'cn': n_cn, 'quote': n_quote, 'book': n_book,
                        'total': anchors, 'per_k': round(per_k, 1)},
            'open_repeats': [{'head': k, 'times': v} for v, k in repeats],
            'first_sentences': firsts,
            'verdict': {'rhythm': rhythm, 'close': close_verdict,
                        'anchor': anchor_verdict, 'open': open_verdict}}


def extract_paras(s, txt, is_html):
    """取散文段落。HTML 幻灯片（frame）不适用——那是按页不是按段。"""
    if is_html and re.search(r'<div class="frame ', s):
        return None
    if is_html:
        raw = [m.group(1) for m in re.finditer(r'<p[^>]*>([\s\S]*?)</p>', s)]
        paras = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', p)).strip() for p in raw]
    else:
        paras = [re.sub(r'\s+', ' ', b).strip() for b in re.split(r'\n\s*\n', txt)]
    return [p for p in paras if len(re.sub(r'[\s\W_]', '', p)) >= 12]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    out_json = sys.argv[sys.argv.index('--json') + 1] if '--json' in sys.argv else None
    brands = []
    if '--brand' in sys.argv:
        i = sys.argv.index('--brand')
        if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith('--'):
            brands = [b.strip() for b in sys.argv[i + 1].split(',') if b.strip()]

    # 体裁模式：默认方案体；--mode literary 切人间体（散文 / 随笔 / 叙事）。
    # 人间体下第一人称、隐喻、口语、短句属正常手段，不判罚，改跑「人味体检」。
    mode = 'report'
    if '--mode' in sys.argv:
        i = sys.argv.index('--mode')
        if i + 1 < len(sys.argv):
            mode = sys.argv[i + 1].strip().lower()
    literary = mode in ('literary', 'essay', 'human', 'prose')
    # 提案体（--mode proposal）：方案体的上层腔调，禁用判罚一条不豁免，另查执行大纲腔。
    proposal = mode in ('proposal', 'doc', 'deck', '提案体')

    s, is_html = load(path)
    which = make_pager(s, is_html)
    # 标签用**等长空格**替换，保持字符偏移与 s 完全一致——
    # 否则 txt 的索引会前移，which() 报出的页码会系统性偏小。
    txt = re.sub(r'<[^>]+>', lambda m: ' ' * len(m.group(0)), s) if is_html else s

    report = {'file': path, 'issues': {}, 'style': {'mojibake': txt.count('\ufffd')}}

    # ---- 篇层体检：骨架（散文适用；HTML 幻灯片按页不按段，跳过）----
    # 少于 6 段看不出骨架，不报，避免短稿噪声。
    paras = extract_paras(s, txt, is_html)
    if paras and len(paras) >= 6:
        report['shape'] = build_shape(paras)

    def scan(words):
        hits = []
        for w in words:
            for m in re.finditer(re.escape(w), txt):
                hits.append({'word': w, 'page': which(m.start()),
                             'ctx': context(txt, m.start(), len(w))})
        return hits

    report['issues']['A 级 · 硬禁用'] = scan(A_WORDS)
    if literary:
        report['issues']['人间体说明 · 已暂停的判罚'] = [
            {'word': '-', 'page': '-',
             'ctx': '第一人称 / 隐喻 / 口语 / 短句：人间体下不判罚，见 references/human-voice.md'}]
    else:
        report['issues']['隐喻化口语（报告体裁 · 引用原文可放行）'] = scan(META_WORDS)
        report['issues']['口语叙述体（产品介绍 / 说明文档 · 引用原话可放行）'] = scan(COLLOQ_WORDS)
    report['issues']['B 级 · 慎用'] = scan(B_WORDS)
    report['issues']['C 级 · 钦定术语出现次数（确认未被误改）'] = [
        {'word': w, 'page': '-', 'ctx': '出现 %d 次' % txt.count(w)} for w in C_WORDS
    ]
    report['issues']['易误报 · 人工判断'] = scan(CTX_WORDS)

    wo = [{'word': w, 'page': which(m.start()), 'ctx': context(txt, m.start(), len(w))}
          for w in ('我们', '咱们') for m in re.finditer(w, txt)]
    report['issues']['自称 · 指代不清（我们/咱们）'] = wo
    if brands:
        report['issues']['自称 · 项目主体名出现次数（确认统一）'] = [
            {'word': b, 'page': '-', 'ctx': '%s 出现 %d 次' % (b, txt.count(b))} for b in brands]
    else:
        report['issues']['自称 · 项目主体名出现次数（确认统一）'] = [
            {'word': '-', 'page': '-', 'ctx': '未指定主体名，用 --brand 传入（如 --brand 沃橙）'}]

    # ---- 句式（个人文风判据）----
    # 前两条属于「先否定再肯定」家族（翻案腔）：除逐处报出外，还要合并计入下方的用量预算。
    # ⚠ 字符类里**排除 `\s` 但不排除逗号**：「不是技术，而是认知」这种带逗号的最常见形态要能命中；
    #   排除空白是为了不跨元素匹配（HTML 标签用等长空格替换，跨元素会产出垃圾命中）。
    pats = [
        ('翻案腔·不是…而是…', r'不是[^。；！？\s]{1,24}?而是'),
        ('翻案腔·不只是…而是…', r'不只是[^。；！？\s]{1,24}?而是'),
        ('第二人称煽动', r'[让帮](你|您)们?'),
        # 俏皮判断句「X，就是 Y」：用现象代替状态名（「她亮，就是在忙」）。
        # 2026-11-05 用户点名。逗号前限 2-8 字，避免命中正常长句里的「，就是这样」。
        ('俏皮判断句·X，就是Y', r'[^，。；！？\s]{2,6}，就是(?!这样|这个|这么|那样)'),
    ]
    sent = []
    for name, pat in pats:
        for m in re.finditer(pat, txt):
            sent.append({'pattern': name, 'page': which(m.start()),
                         'ctx': context(txt, m.start(), m.end() - m.start())})
    report['issues']['句式'] = sent

    # ---- 破折号：按后文是否为并列清单自动分类 ----
    # 「标题 —— 并列清单」是方案里的排版用法，按体裁豁免保留；
    # 只有"揭晓式"破折号才需要处理。
    dash = []
    for m in re.finditer('——', txt):
        tail = txt[m.end():m.end() + 24]
        kind = ('破折号·引出并列清单（方案排版用法，保留）' if tail.count('、') >= 2
                else '破折号·揭晓式（建议改逗号或句号）')
        dash.append({'pattern': kind, 'page': which(m.start()),
                     'ctx': context(txt, m.start(), m.end() - m.start())})
    report['issues']['破折号'] = dash

    # ---- 碎句：一逗一停、分句不足五字（2026-11-05 用户点名）----
    # 典型形态：「有活在跑，她背后转一圈金光。全停了，光灭。」
    # 顿号**不**切分句——那是并列清单，不是断句。只统计以逗号 / 分号收尾的分句。
    # ⚠ 只统计**正文段落**（HTML 取 p / li / td，纯文本按空行分段）：
    #   标题、图注、标签、小标题里的短句是刻意的节奏（"她亮，就是在忙"），不属碎句。
    if is_html:
        in_body = [(m.start(1), m.end(1))
                   for m in re.finditer(r'<(?:p|li|td|dd)[^>]*>([\s\S]*?)</(?:p|li|td|dd)>', s)]
    else:
        in_body = [(m.start(1), m.end(1))
                   for m in re.finditer(r'(?:^|\n\n)([^\n][\s\S]*?)(?=\n\n|$)', txt)]
    frag, clause_total = [], 0
    for m in re.finditer(r'([^，。；！？：\n]+)([，。；！？：]?)', txt):
        body, delim = m.group(1).strip(), m.group(2)
        if not any(a <= m.start(1) < b for a, b in in_body):
            continue
        n = len(re.sub(r'[\s\W_]', '', body))
        if n == 0:
            continue
        if delim in ('，', '；'):
            clause_total += 1
            if n <= 4:
                frag.append({'pattern': '碎句·%d 字' % n, 'page': which(m.start(1)),
                             'ctx': context(txt, m.start(1), len(m.group(1)))})
    ratio = (len(frag) / clause_total) if clause_total else 0.0
    if literary:
        frag_verdict = ('人间体：短句属正常节奏，只报数量（%d / %d 个分句不足 5 字），不下结论'
                        % (len(frag), clause_total))
    elif clause_total >= 5 and ratio > 0.25:
        frag_verdict = ('碎句偏多：%d / %d 个分句不足 5 字（%.0f%%）'
                        '—— 条件与结果改用分号承接，补全主谓' % (len(frag), clause_total, ratio * 100))
    elif frag:
        frag_verdict = '短分句 %d / %d 处，逐条人工判断' % (len(frag), clause_total)
    else:
        frag_verdict = '0 处 —— 无碎句'
    report['fragment'] = {'count': len(frag), 'clause_total': clause_total,
                          'ratio': round(ratio, 3), 'verdict': frag_verdict, 'hits': frag}
    report['issues']['碎句（一逗一停 · 分句不足五字）'] = (
        [{'pattern': '结论', 'page': '-', 'ctx': frag_verdict}] + frag)

    # ---- 第三层：通用规则（默认值，需按方案体裁判断豁免）----
    gen = []
    gen_count = {}
    for name, pat in GENERIC:
        # 人间体下「段首零主语」（听起来 / 看起来 / 说到底）可以是正常叙述，不判罚
        if literary and name.startswith('段首零主语'):
            continue
        for m in re.finditer(pat, txt, re.M):
            gen.append({'pattern': name, 'page': which(m.start()),
                        'ctx': context(txt, m.start(), m.end() - m.start())})
            gen_count[name] = gen_count.get(name, 0) + 1
    report['issues']['通用规则 · 第三层（冲突时以个人文风为准）'] = gen
    report['generic_count'] = gen_count

    # ---- 提案体：执行大纲腔体检（仅 --mode proposal）----
    # 查四类：元叙述（这一板块讲的是…）、备课语（目标定在…）、
    # 能力说成我方干活（帮助团队…）、空转大词（范式 / 护城河 / 穿透力…），另报句均长。
    # 判据与改法见 references/proposal-voice.md 第二、四节。
    if proposal:
        prop = []
        for name, pat in PROPOSAL:
            for m in re.finditer(pat, txt, re.M):
                prop.append({'pattern': name, 'page': which(m.start()),
                             'ctx': context(txt, m.start(), m.end() - m.start())})
        report['issues']['提案体体检 · 决策呈阅（--mode proposal）'] = prop

        # 句均长：提案体靠长句承载结构（并联、让步），句均长过短即成提纲腔。
        # 只用正文散文句：表格行与标题行整行并进一句话，会把均长拉爆（实测 md 表格致 60 字误报）。
        if is_html:
            segs = [re.sub(r'<[^>]+>', '', m2.group(1))
                    for m2 in re.finditer(r'<(?:p|li|dd)[^>]*>([\s\S]*?)</(?:p|li|dd)>', s)]
        else:
            segs = [ln for ln in txt.split('\n')
                    if ln.strip() and not ln.lstrip().startswith(('|', '#', '>', '-', '*', '!'))]
        body_text = '\n'.join(segs)
        sents = [x.strip() for x in re.split(r'[。！？\n]', body_text) if len(x.strip()) >= 4]
        avg = (sum(len(x) for x in sents) / len(sents)) if sents else 0.0
        short = sum(1 for x in sents if len(x) <= 20)
        short_ratio = (short / len(sents)) if sents else 0.0
        if not sents:
            v = '0 句 —— 无正文，跳过'
        elif avg < 22:
            v = ('句均长 %.1f 字，偏短 —— 读起来像提纲或备课笔记；'
                 '把同类并列并进一句（冒号领起、分号并联），见 proposal-voice.md 第 2 条' % avg)
        elif avg > 55:
            v = '句均长 %.1f 字，偏长 —— 念着要停顿两次以上，拆句或改回短句' % avg
        else:
            v = '句均长 %.1f 字，在提案体区间（22–55）' % avg
        if sents and short_ratio > 0.45:
            v += '；不足 20 字的分句占 %.0f%%，建议合并同类项' % (short_ratio * 100)
        report['sentence_len'] = {'avg': round(avg, 1), 'count': len(sents),
                                  'short_ratio': round(short_ratio, 3), 'verdict': v}

    # ---- 人间体：人味体检（仅 --mode literary）----
    # 与方案体相反——这里查的是"机器味"：升华结尾、抽象大词、万能连接词、形容词堆叠、
    # 比喻引导词、顿悟模板、空泛我们、解释癖。判据与改法见 references/human-voice.md。
    if literary:
        # 成语误伤白名单：这些「X 而 Y」是固定成语，不是形容词堆叠，跳过
        LIT_CHENGYU = {'自然而然', '显而易见', '不谋而合', '一蹴而就', '平心而论',
                       '迎刃而解', '不约而同', '不言而喻', '不期而遇', '一概而论',
                       '一哄而散', '不欢而散', '无胫而行', '量力而行'}
        lit = []
        for name, pat in LITERARY:
            for m in re.finditer(pat, txt, re.M):
                if name.startswith('形容词堆叠') and m.group(0)[:4] in LIT_CHENGYU:
                    continue
                lit.append({'pattern': name, 'page': which(m.start()),
                            'ctx': context(txt, m.start(), m.end() - m.start())})
        report['issues']['人味体检 · 文学 / 随笔体裁（--mode literary）'] = lit

        abs_hits = []
        for w in ABSTRACT_WORDS:
            for m in re.finditer(w, txt):
                abs_hits.append({'_i': m.start(), 'word': w, 'page': which(m.start()),
                                 'ctx': context(txt, m.start(), len(w))})
        # 单段最高：一段里堆 >=3 个大词才是病灶，按段落统计，不按全文
        max_para = 0
        for a, b in in_body:
            c = sum(1 for h in abs_hits if a <= h['_i'] < b)
            if c > max_para:
                max_para = c
        distinct = len({h['word'] for h in abs_hits})
        if abs_hits:
            abs_verdict = ('全文 %d 处 / %d 种，单段最高 %d 个%s'
                           % (len(abs_hits), distinct, max_para,
                              ' —— 已超阈值（单段 ≥3），留一个，其余换具体名词'
                              if max_para >= 3 else ' —— 单段未超阈值，仍建议能换则换'))
        else:
            abs_verdict = '0 处 —— 无抽象大词堆砌'
        report['abstract_density'] = {'distinct': distinct, 'total': len(abs_hits),
                                      'max_para': max_para, 'verdict': abs_verdict}
        clean_hits = [{k: v for k, v in h.items() if k != '_i'} for h in abs_hits[:40]]
        report['issues']['抽象大词密度（文学体裁 · 单独出现不算错）'] = (
            [{'word': '', 'pattern': '密度', 'page': '-', 'ctx': abs_verdict}]
            + clean_hits)

    # ---- 翻案腔用量预算（先否定再肯定 · 非必要不用）----
    # 全家族合并计数：句式里的两条 + GENERIC 里所有「翻案腔·」条目。
    # 预算：默认 1 处；长稿（≥8000 字）2 处。依据见 references/banned-words.md「用量条款」。
    budget = 2 if len(txt) >= 8000 else 1
    fanan = [h for h in (sent + gen) if h['pattern'].startswith('翻案腔')]
    if len(fanan) > budget:
        verdict = ('超支：%d 处 > 预算 %d 处 —— 重复使用，只留最关键的 1 处，其余改成直接下判断'
                   % (len(fanan), budget))
    elif fanan:
        verdict = ('预算内：%d 处 / 预算 %d 处 —— 交付说明里写明这处为什么算「必要」'
                   % (len(fanan), budget))
    else:
        verdict = '0 处 —— 符合「非必要不用」'
    report['fanan_usage'] = {
        'count': len(fanan), 'budget': budget, 'verdict': verdict,
        'hits': [{'pattern': h['pattern'], 'page': h['page'], 'ctx': h['ctx']} for h in fanan],
    }
    report['issues']['翻案腔用量（非必要不用 · 先否定再肯定）'] = (
        [{'word': '', 'pattern': '预算 %d 处 / 实际 %d 处' % (budget, len(fanan)),
          'page': '-', 'ctx': verdict}]
        + [{'word': '', 'pattern': h['pattern'], 'page': h['page'], 'ctx': h['ctx']} for h in fanan])

    kind = 'HTML（按 frame 标注页码）' if is_html else '纯文本（按行号标注）'
    print('【文件】%s  |  %s  |  模式：%s'
          % (path, kind,
             '人间体（--mode literary）' if literary
             else ('提案体（--mode proposal）' if proposal else '方案体')))
    print('【乱码】U+FFFD 共 %d 处' % report['style']['mojibake'])

    sh = report.get('shape')
    if sh:
        v = sh['verdict']
        print('【篇层体检 · 骨架】%d 段 / %d 字 / 平均 %.1f 句每段'
              % (sh['para_count'], sh['chars'], sh['avg_sent']))
        print('   段落节奏   %s' % v['rhythm'])
        close_note = ''
        if sh['close_ratio'] >= 0.6 and not literary:
            close_note = '（方案体：段末给结论是文风第 8 条的要求，本条不计病灶）'
        print('   收口率     %s%s' % (v['close'], close_note))
        print('   锚点密度   %s' % v['anchor'])
        print('   段首同款   %s' % v['open'])
        print('   首句连读   ⚠ 若下列句子连起来就是全文摘要，说明骨架可预测'
              '（改法见 anti-ai-shape.md 病灶五）')
        for n, fs in enumerate(sh['first_sentences'][:14], 1):
            print('      %2d. %s' % (n, fs))
        if len(sh['first_sentences']) > 14:
            print('      ...（其余 %d 段略）' % (len(sh['first_sentences']) - 14))
        if sh['close_examples']:
            print('   收口示例   例：%s' % sh['close_examples'][0])

    for k, hits in report['issues'].items():
        if k.startswith('自称 · 项目主体名'):
            print('【%s】' % k)
            for h in hits:
                print('   %s' % h['ctx'])
            continue
        if k.startswith('碎句'):
            # 第一行是结论（碎句偏多 / 少量 / 0 处），其后是逐处明细
            print('【%s】' % k)
            if hits:
                print('   %s' % hits[0]['ctx'])
            for h in hits[1:]:
                print('   [%s] %-12s %s' % (h['page'], h['pattern'], h['ctx']))
            continue
        if k.startswith('翻案腔用量'):
            # 第一行是预算结论（超支 / 预算内 / 0 处），其后是逐处明细
            print('【%s】' % k)
            if hits:
                print('   %s' % hits[0]['ctx'])
            for h in hits[1:]:
                print('   [%s] %-18s %s' % (h['page'], h['pattern'], h['ctx']))
            continue
        if k.startswith('抽象大词密度'):
            print('【%s】' % k)
            if hits:
                print('   %s' % hits[0]['ctx'])
            for h in hits[1:]:
                print('   [%s] %-10s %s' % (h['page'], h['word'], h['ctx']))
            continue
        if k.startswith('人味体检'):
            if not hits:
                print('【%s】无' % k)
                continue
            print('【%s】共 %d 处' % (k, len(hits)))
            by_rule = {}
            for h in hits:
                by_rule.setdefault(h['pattern'], []).append(h)
            for name, _ in LITERARY:
                if name not in by_rule:
                    continue
                items = by_rule[name]
                print('   · %s  ×%d' % (name, len(items)))
                for h in items[:5]:
                    print('       [%s] %s' % (h['page'], h['ctx']))
                if len(items) > 5:
                    print('       ...（其余 %d 处略）' % (len(items) - 5))
            continue
        if k.startswith('提案体体检'):
            # 与通用规则同款分组打印；句均长结论单独挂在 report['sentence_len']
            if not hits:
                print('【%s】无' % k)
            else:
                print('【%s】共 %d 处' % (k, len(hits)))
                by_rule = {}
                for h in hits:
                    by_rule.setdefault(h['pattern'], []).append(h)
                for name, _ in PROPOSAL:
                    if name not in by_rule:
                        continue
                    items = by_rule[name]
                    print('   · %s  ×%d' % (name, len(items)))
                    for h in items[:5]:
                        print('       [%s] %s' % (h['page'], h['ctx']))
                    if len(items) > 5:
                        print('       ...（其余 %d 处略）' % (len(items) - 5))
            sl = report.get('sentence_len')
            if sl:
                print('   句均长     %s' % sl['verdict'])
            continue
        if k.startswith('通用规则'):
            # 第三层按规则分组：先给各类计数，再给明细（每类最多 5 条）
            if not hits:
                print('【%s】无' % k)
                continue
            print('【%s】共 %d 处   ⚠ 第三层判据：默认值，冲突时以个人文风为准，勿照单全改'
                  % (k, len(hits)))
            by_rule = {}
            for h in hits:
                by_rule.setdefault(h['pattern'], []).append(h)
            for name, _ in GENERIC:
                if name not in by_rule:
                    continue
                items = by_rule[name]
                print('   · %s  ×%d' % (name, len(items)))
                for h in items[:5]:
                    print('       [%s] %s' % (h['page'], h['ctx']))
                if len(items) > 5:
                    print('       ...（其余 %d 处略）' % (len(items) - 5))
            continue
        note = ''
        if k.startswith('破折号'):
            note = '   （已按方案体裁自动区分保留/待改）'
        if not hits:
            print('【%s】无' % k)
            continue
        print('【%s】共 %d 处%s' % (k, len(hits), note))
        for h in hits[:40]:
            tag = h.get('word') or h.get('pattern', '')
            print('   [%s] %-10s %s' % (h.get('page', '-'), tag, h['ctx']))
        if len(hits) > 40:
            print('   ...（其余 %d 处略）' % (len(hits) - 40))

    if out_json:
        io.open(out_json, 'w', encoding='utf-8').write(
            json.dumps(report, ensure_ascii=False, indent=1))
        print('\nJSON -> %s' % out_json)


if __name__ == '__main__':
    main()
