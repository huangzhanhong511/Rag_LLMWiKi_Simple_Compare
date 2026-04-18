"""
原神 Wiki 数据抓取脚本
从原神 Fandom Wiki 抓取角色、武器等数据，保存为 Markdown 文件
"""

import os
import json
import time
import requests
from bs4 import BeautifulSoup
from tqdm import tqdm

# 配置
BASE_URL = "https://genshin-impact.fandom.com"
OUTPUT_DIR = "data/raw"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36"
}
DELAY = 1.0  # 请求间隔秒数，避免被封


# ===== 角色列表 =====
# 手动维护一份常见角色列表（中英文对照）
CHARACTERS = {
    "Hu_Tao": "胡桃",
    "Raiden_Shogun": "雷电将军",
    "Zhongli": "钟离",
    "Ganyu": "甘雨",
    "Ayaka": "神里绫华",
    "Nahida": "纳西妲",
    "Furina": "芙宁娜",
    "Neuvillette": "那维莱特",
    "Xiao": "魈",
    "Kazuha": "枫原万叶",
    "Yelan": "夜兰",
    "Alhaitham": "艾尔海森",
    "Cyno": "赛诺",
    "Wanderer": "流浪者",
    "Tartaglia": "达达利亚",
    "Venti": "温迪",
    "Diluc": "迪卢克",
    "Jean": "琴",
    "Keqing": "刻晴",
    "Mona": "莫娜",
}


def fetch_page(url: str) -> BeautifulSoup | None:
    """抓取页面并返回 BeautifulSoup 对象"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except Exception as e:
        print(f"  ❌ 抓取失败 {url}: {e}")
        return None


def extract_character_info(soup: BeautifulSoup, name_en: str, name_cn: str) -> str:
    """从角色页面提取关键信息，生成 Markdown 文本"""
    lines = [f"# {name_cn}（{name_en}）\n"]

    # 提取 infobox（侧边栏信息）
    infobox = soup.select_one(".portable-infobox, .pi-item")
    if infobox:
        for item in infobox.select(".pi-item"):
            label = item.select_one(".pi-data-label")
            value = item.select_one(".pi-data-value")
            if label and value:
                lines.append(f"- **{label.get_text(strip=True)}**: {value.get_text(strip=True)}")
        lines.append("")

    # 提取正文内容
    content_div = soup.select_one(".mw-parser-output")
    if content_div:
        current_section = ""
        for elem in content_div.children:
            tag = getattr(elem, 'name', None)
            if tag in ('h2', 'h3'):
                heading_text = elem.get_text(strip=True)
                # 跳过导航类标题
                skip_sections = ['Navigation', 'References', 'See also',
                                'External Links', 'Change History', 'Gallery',
                                'Other Languages', 'Video Guides']
                if any(s.lower() in heading_text.lower() for s in skip_sections):
                    current_section = "SKIP"
                    continue
                current_section = heading_text
                level = "##" if tag == 'h2' else "###"
                lines.append(f"\n{level} {heading_text}\n")
            elif current_section == "SKIP":
                continue
            elif tag == 'p':
                text = elem.get_text(strip=True)
                if text and len(text) > 10:
                    lines.append(text + "\n")
            elif tag == 'ul':
                for li in elem.select('li'):
                    text = li.get_text(strip=True)
                    if text:
                        lines.append(f"- {text}")
                lines.append("")
            elif tag == 'table':
                # 简单处理表格
                rows = elem.select('tr')
                for row in rows[:10]:  # 限制行数
                    cells = [c.get_text(strip=True) for c in row.select('th, td')]
                    if cells:
                        lines.append("| " + " | ".join(cells) + " |")
                lines.append("")

    return "\n".join(lines)


def scrape_character(name_en: str, name_cn: str) -> str | None:
    """抓取单个角色页面"""
    url = f"{BASE_URL}/wiki/{name_en}"
    print(f"  抓取: {name_cn} ({name_en})...")

    soup = fetch_page(url)
    if not soup:
        return None

    content = extract_character_info(soup, name_en, name_cn)
    return content


def save_markdown(content: str, category: str, filename: str):
    """保存为 Markdown 文件"""
    dir_path = os.path.join(OUTPUT_DIR, category)
    os.makedirs(dir_path, exist_ok=True)
    filepath = os.path.join(dir_path, f"{filename}.md")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    return filepath


def scrape_all_characters():
    """抓取所有角色数据"""
    print("=" * 50)
    print("🎮 开始抓取原神角色数据")
    print("=" * 50)

    results = []
    for name_en, name_cn in tqdm(CHARACTERS.items(), desc="角色"):
        content = scrape_character(name_en, name_cn)
        if content:
            filepath = save_markdown(content, "characters", name_en)
            results.append({
                "name_en": name_en,
                "name_cn": name_cn,
                "filepath": filepath,
                "length": len(content)
            })
            print(f"  ✅ {name_cn}: {len(content)} 字符 → {filepath}")
        time.sleep(DELAY)

    # 保存抓取清单
    manifest_path = os.path.join(OUTPUT_DIR, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 完成！共抓取 {len(results)} 个角色")
    print(f"   数据保存在: {OUTPUT_DIR}/characters/")
    print(f"   清单文件: {manifest_path}")
    return results


def create_sample_data():
    """
    创建示例数据（不依赖网络）
    用于测试或网络不可用时使用
    """
    print("📝 创建示例数据...")

    sample_characters = {
        "Hu_Tao": {
            "name_cn": "胡桃",
            "content": """# 胡桃（Hu Tao）

- **元素**: 火
- **武器类型**: 长柄武器
- **稀有度**: ★★★★★
- **所属**: 往生堂
- **命之座**: 蝶引之座

## 简介

胡桃是璃月往生堂第七十七代堂主，是一位活泼开朗却又有些神秘的少女。她负责管理往生堂的丧葬事务，但她独特的个性让她在璃月城中格外引人注目。

## 战斗天赋

### 普通攻击·往生秘传枪法
进行最多连续六段的枪法攻击。

### 蝶引来生（元素战技）
胡桃消耗一定比例的生命值，进入「彼岸蝶舞」状态。
- 将攻击力提升至基于生命值上限的一定比例
- 将普通攻击伤害转为火元素伤害
- 提高抗打断能力

### 安神秘法（元素爆发）
胡桃施展秘法，挥出满蕴灵蝶的爆裂烈焰，对范围内的敌人造成火元素伤害。
- 命中敌人时回复生命值
- 低于50%生命值时效果增强

## 命之座

1. 蝶闪之缘 - 蝶引来生状态下，重击不消耗体力
2. 最不安神晚宴 - 血梅香造成的伤害增加
3. 彼岸何处 - 元素战技等级+3
4. 伴君眠花 - 击败敌人时队伍暴击率+12%
5. 慈悲渡厄 - 元素爆发等级+3
6. 蝶归之来 - 生命值降至25%以下时暴击率+100%

## 背景故事

胡桃自幼便展现出与众不同的特质。作为往生堂堂主，她不仅精通丧葬礼仪，还掌握着与幽灵沟通的特殊能力。她的座右铭是"活着真好"，这与她的职业形成了有趣的对比。
"""
        },
        "Raiden_Shogun": {
            "name_cn": "雷电将军",
            "content": """# 雷电将军（Raiden Shogun）

- **元素**: 雷
- **武器类型**: 长柄武器
- **稀有度**: ★★★★★
- **所属**: 稻妻幕府
- **命之座**: 执念会稽座

## 简介

雷电将军是稻妻的雷之神——巴尔泽布，同时也是稻妻幕府的最高统治者。她追求永恒的理念，曾颁布锁国令和眼狩令。她创造了人偶"雷电影"来代替自己处理日常政务，而真身则在"一心净土"中沉思。

## 战斗天赋

### 普通攻击·源流
进行最多连续五段的枪法攻击。

### 神变·恶曜开眼（元素战技）
释放「雷罚恶曜之眼」的力量。
- 为附近队伍角色附加雷元素附着
- 角色攻击命中敌人时，触发协同攻击
- 基于元素爆发的能量消耗提升伤害

### 奥义·梦想真说（元素爆发）
雷电将军解放「梦想一刀」的力量。
- 施展「梦想一心」的初始伤害
- 在一定时间内使用太刀进行攻击
- 攻击命中时恢复队伍能量

## 命之座

1. 威光断罪 - 愿力更容易积累
2. 斩铁断金 - 梦想一心状态下无视防御力
3. 真影旧事 - 元素爆发等级+3
4. 誓奉常道 - 梦想一心结束后提升攻击力
5. 殛诛恶念 - 元素战技等级+3
6. 愿力无尽 - 梦想一心状态下攻击降低CD

## 背景故事

雷电将军的真名是雷电影，她是雷之神巴尔泽布。在与双子姐姐巴尔分离后，她独自承担起守护稻妻的重任。她对永恒的执着源自对失去至亲的痛苦。
"""
        },
        "Zhongli": {
            "name_cn": "钟离",
            "content": """# 钟离（Zhongli）

- **元素**: 岩
- **武器类型**: 长柄武器
- **稀有度**: ★★★★★
- **所属**: 往生堂客卿
- **命之座**: 岩之主座

## 简介

钟离是璃月往生堂的神秘客卿，知识渊博、气质高雅。实际上他就是岩之神——摩拉克斯，璃月的守护神。在与愚人众签订契约后，他放弃了神之心，以凡人身份生活在璃月。

## 战斗天赋

### 普通攻击·岩雨
进行最多连续六段的枪法攻击。

### 地心（元素战技）
点按：在身前创造一个岩脊。
长按：生成护盾「玉璋护盾」。
- 护盾强度基于钟离的生命值上限
- 生成护盾时对周围敌人造成岩元素伤害
- 降低附近敌人的元素抗性和物理抗性

### 天星（元素爆发）
召唤巨型陨石降落。
- 造成大范围岩元素伤害
- 使范围内敌人石化
- 石化敌人无法行动

## 命之座

1. 岩之华 - 地心最多可同时存在两个岩脊
2. 玉璋再嵌 - 天星降落时为附近角色生成护盾
3. 坤德载物 - 元素战技等级+3
4. 黄土厚载 - 天星的影响范围增加20%
5. 天地交泰 - 元素爆发等级+3
6. 金石共命 - 护盾受到伤害时回复生命值

## 背景故事

钟离，即摩拉克斯，是提瓦特七位执政之一，也是最年长的神。他曾在魔神战争中击败了无数敌人，为璃月奠定了繁荣的基础。他创造了璃月的货币"摩拉"，这也是他神名的由来。
"""
        },
        "Ganyu": {
            "name_cn": "甘雨",
            "content": """# 甘雨（Ganyu）

- **元素**: 冰
- **武器类型**: 弓
- **稀有度**: ★★★★★
- **所属**: 璃月七星·玉衡星
- **命之座**: 仙麟座

## 简介

甘雨是璃月七星的秘书，也是半人半仙兽——麒麟的后裔。她已为璃月七星工作了数千年，是璃月最勤劳的公务员之一。她性格温柔而认真，总是担心自己的工作做得不够好。

## 战斗天赋

### 普通攻击·流天射术
进行最多连续六段的弓箭攻击。
蓄力瞄准射击分为两个阶段：
- 一段蓄力射出冰元素箭矢
- 二段蓄力射出霜华矢，命中后绽放霜华

### 山泽麟迹（元素战技）
甘雨放置一朵冰莲花，吸引敌人攻击并造成冰元素范围伤害。

### 降众天华（元素爆发）
甘雨召唤冰灵珠降下冰晶，在范围内持续造成冰元素伤害。
- 持续时间内范围内敌人受到冰元素伤害
- 范围内队伍角色获得冰元素伤害加成

## 命之座

1. 饮露 - 二段蓄力射击命中时降低敌人冰元素抗性
2. 天地交泰 - 元素战技多释放一次
3. 云行海宿 - 元素爆发等级+3
4. 西狩 - 降众天华范围内敌人受到的伤害增加
5. 折草 - 元素战技等级+3
6. 履虹 - 使用元素战技后30秒内二段蓄力不用蓄力

## 背景故事

甘雨是麒麟与人类的混血后裔。三千多年前，她跟随摩拉克斯参与了魔神战争。战后，她留在璃月七星身边，担任秘书一职至今。她总是加班到很晚，是璃月最尽职的员工。
"""
        },
        "Nahida": {
            "name_cn": "纳西妲",
            "content": """# 纳西妲（Nahida）

- **元素**: 草
- **武器类型**: 法器
- **稀有度**: ★★★★★
- **所属**: 须弥教令院
- **命之座**: 智慧主座

## 简介

纳西妲是须弥的草之神——小吉祥草王，也被称为布耶尔。作为最年轻的神，她曾长期被教令院囚禁在净善宫中。尽管如此，她仍通过"世界树"的力量关注着须弥的人民。

## 战斗天赋

### 普通攻击·行相
进行最多连续四段的草元素攻击。

### 所闻遍计（元素战技）
点按：释放草元素攻击。
长按：进入瞄准模式，标记视野中的敌人。
- 被标记的敌人之间共享伤害
- 触发元素反应时对标记敌人造成灭净三业伤害

### 心景幻成（元素爆发）
纳西妲创造「梦境」。
- 根据队伍元素类型获得不同增益
- 火元素：增加灭净三业伤害
- 雷元素：缩短灭净三业触发间隔
- 水元素：延长梦境持续时间

## 命之座

1. 心识蕴藏之种 - 梦境增加更多增益
2. 正等善见之根 - 被标记敌人防御降低
3. 能断施论之花 - 元素战技等级+3
4. 比量现行之叶 - 元素精通提升
5. 妙谛破愚之果 - 元素爆发等级+3
6. 大辩圆成之实 - 命中敌人后造成额外草元素伤害

## 背景故事

纳西妲诞生于五百年前大灾变之后，是世界树孕育的新草神。前代草神大慈树王在灾变中牺牲，纳西妲继承了草神之位。她虽然年幼，但拥有连接世界树、感知一切知识的强大能力。
"""
        },
        "Furina": {
            "name_cn": "芙宁娜",
            "content": """# 芙宁娜（Furina）

- **元素**: 水
- **武器类型**: 单手剑
- **稀有度**: ★★★★★
- **所属**: 枫丹
- **命之座**: 仲裁座

## 简介

芙宁娜是枫丹的水之神——她以戏剧化的方式出现在公众面前，是枫丹歌剧院的常客。然而，她实际上承载着保护枫丹人民的沉重秘密，独自承受了五百年的孤独。

## 战斗天赋

### 普通攻击·独舞之邀
进行最多连续四段的攻击。

### 孤心沙龙（元素战技）
芙宁娜召唤沙龙成员。
- 荒性模式：召唤攻击型沙龙成员
- 芒性模式：召唤治疗型沙龙成员
- 沙龙成员会根据队伍角色生命值变化积累气氛值

### 万众狂欢（元素爆发）
芙宁娜释放万众狂欢。
- 根据气氛值提升队伍伤害加成和受治疗加成
- 最高可达到极高的伤害加成

## 命之座

1. 众水的欢愉 - 气氛值更容易积累
2. 女人皆善变 - 气氛值上限增加
3. 浮生万相 - 元素战技等级+3
4. 万般皆戏 - 元素爆发恢复能量
5. 诸般皆幻 - 元素爆发等级+3
6. 万众的终幕 - 气氛值获得大幅增强

## 背景故事

芙宁娜的真实身份是水之神福卡洛斯分离出的人性部分。五百年来，她独自扮演着水之神的角色，承受着无法向任何人倾诉的孤独。最终在审判中，真相大白，她回归了普通人的身份。
"""
        },
    }

    os.makedirs(os.path.join(OUTPUT_DIR, "characters"), exist_ok=True)
    results = []

    for name_en, data in sample_characters.items():
        filepath = save_markdown(data["content"], "characters", name_en)
        results.append({
            "name_en": name_en,
            "name_cn": data["name_cn"],
            "filepath": filepath,
            "length": len(data["content"])
        })
        print(f"  ✅ {data['name_cn']}: {len(data['content'])} 字符 → {filepath}")

    # 保存清单
    manifest_path = os.path.join(OUTPUT_DIR, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 示例数据创建完成！共 {len(results)} 个角色")
    return results


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--online":
        scrape_all_characters()
    else:
        print("使用离线示例数据（添加 --online 参数可从 Wiki 抓取）")
        create_sample_data()