'''
由AI生成，有修改。
'''

import re

def strip_tags(s: str) -> str:
    return re.sub(r'<[^>]+>', '', s).strip()

def parse_blocks_from_html(html: str):
    parts = re.findall(r'<(?:h1|p)[^>]*>(.*?)</(?:h1|p)>', html, re.S)
    blocks = []
    for p in parts:
        text = strip_tags(p)
        if text:
            blocks.append(text)
    return blocks

def normalize_date(title_text: str) -> str:
    m = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日', title_text)
    if not m:
        return title_text
    y, mth, d = m.groups()
    return f"{int(y)}年{int(mth)}月{int(d)}日"

def notice_to_json(notice_html: str) -> dict:
    blocks = parse_blocks_from_html(notice_html)
    if not blocks:
        return {"date": "", "content": []}

    title = blocks[0]
    date_str = normalize_date(title)

    content = []
    current_section = None

    for line in blocks[1:]:
        text = line.strip()
        if not text:
            continue

        sec = re.match(r'^【(.+?)】$', text)
        if sec:
            current_section = {"type": sec.group(1), "items": []}
            content.append(current_section)
            continue

        if text.startswith("-"):
            if current_section is None:
                continue
            item = text.lstrip("-").strip()
            if item:
                current_section["items"].append(item)
            continue

        if current_section is not None:
            if current_section["items"]:
                current_section["items"][-1] += text
            else:
                current_section["items"].append(text)

    content = [s for s in content if s.get("type") != "模组推荐"]

    return {"date": date_str, "content": content}

def format_notice(notice_data: dict) -> str:
    content = notice_data.get("content", [])
    lines = []

    for section in content:
        section_type = section.get("type", "")
        items = section.get("items", [])
        if not section_type:
            continue

        lines.append(f"* {section_type}：")
        for item in items:
            if item:
                lines.append(f"** {item}")

    return "\n".join(lines)

def notice_diff(old_notice: dict, new_notice: dict) -> str:
    def to_section_map(notice: dict) -> dict[str, list[str]]:
        section_map = {}
        for section in notice.get("content", []):
            section_type = section.get("type", "")
            items = section.get("items", [])
            if section_type:
                section_map[section_type] = list(items)
        return section_map

    def indent_body(lines: list[str]) -> list[str]:
        if not lines:
            return []
        return [lines[0]] + [f"    {line}" for line in lines[1:]]

    old_date = old_notice.get("date", "")
    new_date = new_notice.get("date", "")

    old_map = to_section_map(old_notice)
    new_map = to_section_map(new_notice)

    header = f"（当前更新公告日期：{new_date}，上一更新公告日期：{old_date}）"

    removed_lines = ["上一更新公告移除了："]
    added_lines = ["当前更新公告添加了："]

    removed_any = False
    added_any = False

    section_order = []
    for section in old_notice.get("content", []):
        section_type = section.get("type", "")
        if section_type and section_type not in section_order:
            section_order.append(section_type)
    for section in new_notice.get("content", []):
        section_type = section.get("type", "")
        if section_type and section_type not in section_order:
            section_order.append(section_type)

    for section_type in section_order:
        old_items = old_map.get(section_type, [])
        new_items = new_map.get(section_type, [])

        removed_items = [item for item in old_items if item not in new_items]
        added_items = [item for item in new_items if item not in old_items]

        if removed_items:
            removed_any = True
            removed_lines.append(f"* {section_type}：")
            for item in removed_items:
                removed_lines.append(f"** {item}")

        if added_items:
            added_any = True
            added_lines.append(f"* {section_type}：")
            for item in added_items:
                added_lines.append(f"** {item}")

    if not removed_any and not added_any:
        return header + "\n（更新公告内容没有变化）"

    blocks = []
    if removed_any:
        blocks.extend(indent_body(removed_lines))
    if added_any:
        blocks.extend(indent_body(added_lines))

    return "\n".join([header] + blocks)

if __name__ == "__main__":
    raw1 = "<h1>2026年6月16日 我的世界更新公告</h1><p>【我的伙伴智能升级限定福利】</p><p>- 6月18日至7月1日为庆祝「我的伙伴」智能升级，我们特别准备了618专属福利——伙伴专属限定皮肤“麻辣特工狐”。活动期间登录后即可在邮件领取该皮肤，快快装载更新后的「我的伙伴」模组体验全新的AI对话功能吧！</p><p><br></p><p>【体验优化】</p><p>- 创建存档默认设置优化：</p><p>根据此前全服玩家投票反馈，本次更新后，创建新存档时“保留物品栏”将默认开启。冒险家仍可根据自己的玩法习惯，在创建存档时手动关闭该选项。</p><p><br></p><p>【我的山头】</p><p>- 优化部分情况下山头服信息显示不准问题</p><p><br></p><p>【全新活动】</p><p>- 6月18日至6月30日，龙舟大作战火热启动！和你的游戏搭子一起组成龙舟小队，积累里程，拿次元币、绑钻、高质量模组等超多好礼！邀请回归、萌新玩家更可享受多倍加成，更快领取丰厚奖励！</p><p>- 率土之上，皆为王土，方块之间，帝业重临。6月17日，「率土之滨」×「我的世界」联动首弹活动「九锡黄龙」上线，传说皮肤「4D率土-孙权」——九锡加身，黄龙在天，江东帝主以全新姿态降临方块战场！</p><p>- 6月18日「 乱码甜心」 炸街登场～荧光发色乱蹦电波，提着像素电音打击垫，这位赛博小甜豆把街头变成了霓虹派对现场！想看她如何用触电霓虹点亮你的夜晚？速来围观解锁这只乱码电音少女！</p><p>- 星星坠入宇宙虚渊，锻造永恒之器。6月18日，「星陨虚渊」主题工作方块活动上线！全新方块外观「虚渊工坊」、「吞星锻台」限时登场——黑洞为炉、星尘为料，用来自遥远深空的熔炉工作台打造你的恒星级之家！</p><p>- 集结变身，方块合体！6月18日，「超方战队系列」正式出击！红黑灰绿粉五色战士集结完毕，穿上战衣的那一刻，你就是方块世界的正义守护者！</p><p><br></p><p>【模组推荐】</p><p>- 樱花飞舞【樱花家具大全】</p><p>- 7726584</p><p>- 各式樱花家具一应俱全，构筑梦幻樱花居所。</p><p><br></p><p>- 灾变-山海有灵</p><p>- 4533679</p><p>- 在这里你将体验到史诗级BOSS战以及壮观的场景，快来开启修炼之途吧</p>"
    raw2 = "<h1>2026年6月24日 我的世界更新公告</h1><p>【云存档豪华版上线】</p><p>云存档全新最高档位——30个存档栏位 + 4GB超大容量，领主会员自动享有，非领主冒险家也可单独开通（900钻/月）。存档多的冒险家，再也不用纠结删哪个了~</p><p><br></p><p>【体验优化】</p><p>-优化云存档同步状态判断逻辑</p><p>-当云端存档比本地更新时，本地游玩时弹窗提醒确认，避免云端进度丢失</p><p>-云存档过期保留时长延长至90天</p><p><br></p><p>【全新活动】</p><p>-6月25日，「率土之滨」×「我的世界」联动第二弹活动「魏武之世」正式上线。传说皮肤「4D率土-曹操」限时登场——金冠承霸业，蓝袍定乾坤 ，一代枭雄以全新之姿重临乱世。天下英雄，使君与操，当以方块论高下。</p><p>-鹤唳九霄，云梦初醒！6月26日「云归鹤梦」雅致开启！传说皮肤「4D云归鹤梦·霜吟」翩然登场，玄羽华裳轻覆肩头，金纹仙符流转指尖。一袭白鹤入云间，邀你共赴这场山水仙缘！</p><p>-夏日心动，从一眼开始。6月26日「青梅浅夏」活动上线——首款支持个性化部件的史诗皮肤「4D夏汐」甜酷来袭！海边装束加上爱心透明外套，夏日穿搭一步到位。最低1元开抽，9次必得全部奖励，把这份盛夏心动带回家！</p><p><br></p><p>【模组推荐】</p><p>-泰坦生物：神级宇宙（拓展）· 持续更新</p><p>-4589307</p><p>-原创神级泰坦模组，无论你是追求极致发育的硬核生存玩家，还是斗蛐蛐爱好者，都能在这里找到专属的乐趣~</p><p><br></p><p>-闲暇时光：海洋</p><p>-1025508</p><p>-从蝠鲼锤头鲨到海参水母，模组拥有数十种不同的水生生物，快来收集它们，在家里打造一个梦幻水族馆吧！</p>"
    notice = notice_to_json(raw2)
    print(notice)
