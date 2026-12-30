"""Gamification, cozy-raising store, wearable accessories, and desktop toy engine.

Designed for zero-dependency compatibility with Python 3.6.5+ and Pillow 8.2+.
All type annotations are quoted strings so no PEP 585/604 syntax leaks at runtime.
"""

from datetime import datetime
import json
import math
import os
from pathlib import Path
import random
import time
from typing import Any

from PIL import Image, ImageDraw

_RES = getattr(Image, "Resampling", Image)
_TRANSPOSE = getattr(Image, "Transpose", Image)


# ---------------------------------------------------------------------------
# Catalogs (snacks, wearable accessories, collectible treasures, quests)
# ---------------------------------------------------------------------------

SNACK_CATALOG: 'dict[str, dict[str, Any]]' = {
    "dried_fish": {
        "name": "经典小鱼干",
        "price": 5,
        "satiety": 25.0,
        "mood": 8.0,
        "affection": 3,
        "emote": "heart_pop",
        "particles": ("fish", "heart"),
        "pose_plan": [("eat", 3.4), ("groom", 2.0)],
        "desc": "香脆小鱼干，最爱的日常零嘴",
        "color": (79, 195, 247),
    },
    "cat_strip": {
        "name": "魔法猫条",
        "price": 12,
        "satiety": 18.0,
        "mood": 22.0,
        "affection": 5,
        "emote": "heart_pop",
        "particles": ("heart", "music_note"),
        "pose_plan": [("eat", 2.8), ("knead", 3.2)],
        "desc": "一口沦陷，吃完会开心踩奶",
        "color": (255, 136, 166),
    },
    "freeze_dried": {
        "name": "鸡肉冻干",
        "price": 15,
        "satiety": 32.0,
        "mood": 15.0,
        "affection": 4,
        "emote": "sparkle",
        "particles": ("star", "heart"),
        "pose_plan": [("eat", 3.6), ("stretch", 2.0)],
        "desc": "大块肉肉，咔嚓咔嚓超顶饱",
        "color": (255, 188, 92),
    },
    "catnip": {
        "name": "快乐猫薄荷",
        "price": 18,
        "satiety": 5.0,
        "mood": 30.0,
        "affection": 4,
        "emote": "confetti",
        "particles": ("confetti", "star"),
        "pose_plan": [("play", 7.0)],
        "desc": "触发 7 秒彩虹嗨翻彩蛋",
        "color": (102, 206, 138),
    },
}

ACCESSORY_CATALOG: 'dict[str, dict[str, Any]]' = {
    "bow_red": {"name": "红蝴蝶结", "slot": "head", "price": 20, "desc": "乖巧软萌，初始赠送"},
    "clover": {"name": "幸运四叶草", "slot": "head", "price": 25, "desc": "祝你今天一次编译通过"},
    "sunglasses": {"name": "酷黑墨镜", "slot": "head", "price": 40, "desc": "桌面最拽的小猫监工"},
    "goggles": {"name": "飞行护目镜", "slot": "head", "price": 50, "desc": "准备随时起飞下班"},
    "devil_horns": {"name": "小恶魔角", "slot": "head", "price": 60, "desc": "小小傲娇，可爱加倍"},
    "crown_gold": {"name": "小金皇冠", "slot": "head", "price": 90, "desc": "灵魂猫神专属荣耀"},
    "bell_collar": {"name": "红绳金铃铛", "slot": "neck", "price": 15, "desc": "叮铃铃，初始赠送"},
    "bowtie_mint": {"name": "青柠领结", "slot": "neck", "price": 30, "desc": "清爽绅士风，配抹茶绝佳"},
    "scarf_plaid": {"name": "格纹围巾", "slot": "neck", "price": 35, "desc": "程序员冬日暖心标配"},
    "lucky_coin": {"name": "招财金币", "slot": "neck", "price": 55, "desc": "旺财旺福，准点不加班"},
}

TREASURE_CATALOG: 'list[dict[str, Any]]' = [
    {"id": "ctrl_key", "name": "失踪的 Ctrl 键帽", "rarity": "N", "note": "难怪今天复制粘贴没反应喵"},
    {"id": "rubber_half", "name": "半块香香橡皮", "rarity": "N", "note": "隔壁工位掉落的神秘宝藏"},
    {"id": "paper_clip", "name": "爱心形回形针", "rarity": "N", "note": "被我用爪爪掰弯的艺术品"},
    {"id": "leaf_gold", "name": "脆脆银杏叶", "rarity": "N", "note": "窗外吹进来的秋天书签"},
    {"id": "milk_cap", "name": "蓝色矿泉水瓶盖", "rarity": "N", "note": "踢起来比毛线球还顺脚"},
    {"id": "sticky_note", "name": "写着摸鱼的便签", "rarity": "N", "note": "上面还画了一只歪头小猫"},
    {"id": "button_wood", "name": "复古小木纽扣", "rarity": "N", "note": "藏在键盘缝里被我刨出来啦"},
    {"id": "feather_soft", "name": "白色小绒毛", "rarity": "N", "note": "轻飘飘的，差点打了个喷嚏"},
    {"id": "tea_bag", "name": "乌龙茶吊牌", "rarity": "N", "note": "闻起来像悠闲的下午三点"},
    {"id": "dice_lucky", "name": "六点幸运骰子", "rarity": "N", "note": "今天掷出大吉，Bug 全退散"},
    {"id": "compile_charm", "name": "一次编过护身符", "rarity": "R", "note": "玄学加持，零警告零报错！"},
    {"id": "yarn_glow", "name": "夜光毛线球", "rarity": "R", "note": "关灯也会发光的顶级玩具"},
    {"id": "usb_fish", "name": "小鱼干造型 U 盘", "rarity": "R", "note": "闻着没味道，但超帅气"},
    {"id": "bell_silver", "name": "清脆银铃铛", "rarity": "R", "note": "摇一摇就能召唤双倍好运"},
    {"id": "star_badge", "name": "准点下班勋章", "rarity": "R", "note": "给按时收工的你颁个奖！"},
    {"id": "cat_mug", "name": "猫爪浓缩咖啡杯", "rarity": "R", "note": "小小一杯，瞬间续满元气"},
    {"id": "golden_fish", "name": "传说黄金小鱼干", "rarity": "SR", "note": "亮闪闪的！舍不得咬下去喵"},
    {"id": "rainbow_prism", "name": "彩虹折射棱镜", "rarity": "SR", "note": "在桌上投出了一整道小彩虹"},
    {"id": "soul_bell", "name": "星夜灵魂铃", "rarity": "SR", "note": "据说摇响时两只猫会一起蹭你"},
    {"id": "zero_bug_crown", "name": "零 Bug 奇迹徽章", "rarity": "SR", "note": "千年一遇！全组都要羡慕啦"},
]

DAILY_QUEST_DEFS: 'list[dict[str, Any]]' = [
    {"id": "pet_3", "label": "摸摸小猫 3 次", "target": 3, "reward": 10},
    {"id": "feed_1", "label": "投喂 1 次零食", "target": 1, "reward": 10},
    {"id": "focus_or_play", "label": "玩耍/接鱼/番茄钟 1 次", "target": 1, "reward": 10},
]

GROWTH_STAGES: 'list[tuple[int, int, str]]' = [
    (0, 0, "幼猫实习生"),
    (3, 25, "元气工位猫"),
    (7, 80, "摸鱼大管家"),
    (15, 160, "灵魂猫神"),
]

TRAIT_LABELS: 'dict[str, str]' = {
    "foodie": "干饭王",
    "playful": "跑酷健将",
    "clingy": "黏人糯米糍",
    "focused": "专注监工",
    "punctual": "准点达人",
}

RARITY_COLORS: 'dict[str, tuple[int, int, int]]' = {
    "N": (146, 152, 166),
    "R": (72, 156, 224),
    "SR": (236, 154, 42),
}

# ---------------------------------------------------------------------------
# v2 Catalogs: cozy beds/cushions, talents, badges, milestones, fortunes, quiz
# ---------------------------------------------------------------------------

BED_CATALOG: 'dict[str, dict[str, Any]]' = {
    "cardboard_pad": {"name": "温暖纸箱底垫", "price": 20, "desc": "小猫最爱的复古纸板窝，初始赠送"},
    "donut_cream": {"name": "奶油甜甜圈窝", "price": 45, "desc": "蓬松柔软，陷进去就不想起来"},
    "matcha_tatami": {"name": "抹茶和风蒲团", "price": 50, "desc": "清爽草编感，工位秒变日式茶室"},
    "keyboard_cushion": {"name": "程序员键盘垫", "price": 65, "desc": "合法霸占的软萌 ESC 小垫子"},
    "star_cloud": {"name": "星月云朵窝", "price": 80, "desc": "梦境蓝软云，睡觉自带星光氛围"},
    "lucky_mat": {"name": "招财红金坐垫", "price": 95, "desc": "富贵吉祥，坐稳准点下班好运"},
}

TALENT_CATALOG: 'list[dict[str, Any]]' = [
    {"id": "feast_party", "name": "干饭狂欢", "trait": "foodie", "req": 8, "desc": "咔嚓咔嚓连吃三碗，幸福感爆棚",
     "pose_plan": [("eat", 2.6), ("groom", 1.8), ("knead", 2.0)], "emote": "heart_pop", "particles": ("fish", "heart")},
    {"id": "acrobat_leap", "name": "空中扑球", "trait": "playful", "req": 8, "desc": "活力满格的连续腾空扑抓秀",
     "pose_plan": [("play", 3.6), ("stretch", 1.8)], "emote": "sparkle", "particles": ("star", "confetti")},
    {"id": "purr_show", "name": "贴屏呼噜秀", "trait": "clingy", "req": 10, "desc": "害羞脸红蹭屏幕，发射双倍爱心",
     "pose_plan": [("knead", 3.2), ("loaf", 2.2)], "emote": "heart_pop", "particles": ("heart", "music_note")},
    {"id": "code_supervisor", "name": "代码监工", "trait": "focused", "req": 6, "desc": "歪头盯屏督战，祝你零 Warning",
     "pose_plan": [("curious", 2.4), ("sit", 2.8)], "emote": "coffee", "particles": ("star", "coffee_steam")},
    {"id": "offwork_parade", "name": "下班彩带秀", "trait": "punctual", "req": 4, "desc": "准点收工欢呼，彩带漫天飞舞",
     "pose_plan": [("play", 3.2), ("sit", 2.0)], "emote": "confetti", "particles": ("confetti", "star")},
]

BADGE_CATALOG: 'list[dict[str, Any]]' = [
    {"id": "first_purr", "name": "初次呼噜暴击", "reward": 15, "desc": "触发一次呼噜大爆发"},
    {"id": "fish_30", "name": "接鱼小能手", "reward": 15, "desc": "单局接鱼得分达到 30"},
    {"id": "combo_8", "name": "连击狂魔", "reward": 15, "desc": "接鱼单局连击达到 8"},
    {"id": "feather_5", "name": "羽毛捕手", "reward": 15, "desc": "羽毛逗猫棒累计扑中 5 次"},
    {"id": "treasure_5", "name": "寻宝见习生", "reward": 15, "desc": "收集 5 件奇遇宝物"},
    {"id": "treasure_10", "name": "工位考古家", "reward": 25, "desc": "收集 10 件奇遇宝物"},
    {"id": "full_outfit", "name": "精致喵星人", "reward": 15, "desc": "同时穿戴头饰、颈饰与坐垫"},
    {"id": "days_3", "name": "三天小默契", "reward": 15, "desc": "累计陪伴达到 3 天"},
    {"id": "days_7", "name": "七天老搭档", "reward": 25, "desc": "累计陪伴达到 7 天"},
    {"id": "pomo_5", "name": "专注达人", "reward": 20, "desc": "累计完成 5 次番茄钟"},
    {"id": "punctual_5", "name": "准点战士", "reward": 20, "desc": "累计准点打卡 5 天"},
    {"id": "quiz_5", "name": "灵魂默契", "reward": 15, "desc": "回应小猫互动问答 5 次"},
]

MILESTONE_REWARDS: 'list[dict[str, Any]]' = [
    {"days": 1, "coins": 15, "free_exp": 1, "label": "初见礼：+15币 + 寻宝券"},
    {"days": 3, "coins": 25, "free_exp": 1, "label": "3天礼：+25币 + 寻宝券"},
    {"days": 7, "coins": 40, "free_exp": 2, "label": "7天礼：+40币 + 2寻宝券"},
    {"days": 14, "coins": 60, "free_exp": 2, "label": "14天礼：+60币 + 2寻宝券"},
    {"days": 30, "coins": 100, "free_exp": 3, "label": "30天礼：+100币 + 3寻宝券"},
]

CHECKIN_FORTUNES: 'list[str]' = [
    "上上签：今日编译一次过，零报错零警告",
    "大吉签：下午茶超美味，心情值拉满",
    "好运签：今天会议极短，准点收工概率 +99%",
    "元气签：小猫贴贴加持，灵感源源不断",
    "摸鱼签：忙碌里也能偷得 10 分钟清闲",
    "顺遂签：困扰已久的小问题今天轻松解开",
    "招财签：今天手气超好，寻宝易出 SR",
    "治愈签：喝杯温水伸个懒腰，整天都轻松",
    "甜蜜签：宜吃点甜的，宜多摸小猫脑袋",
    "星光签：傍晚下班抬头看看，说不定有晚霞",
]

MICRO_QUIZ_POOL: 'list[dict[str, Any]]' = [
    {"q": "下午犯困啦，选一杯续命？", "a": "冰美式", "b": "热奶茶",
     "ra": "苦香提神！小猫陪你一起瞪大眼睛~", "rb": "甜甜暖暖的，快乐值瞬间满格喵~", "ta": "focused", "tb": "foodie"},
    {"q": "猜猜左爪还是右爪藏了金鱼？", "a": "左爪", "b": "右爪",
     "ra": "Bingo！左爪里真的有金灿灿小鱼干~", "rb": "嘿嘿被你猜中啦，分你一半好运喵~", "ta": "playful", "tb": "clingy"},
    {"q": "要不要陪你冲刺 15 分钟？", "a": "冲呀！", "b": "先摸会鱼",
     "ra": "收到！监工模式开启，加油加油！", "rb": "准奏~ 摸鱼也是生产力的一部分嘛", "ta": "focused", "tb": "clingy"},
    {"q": "今天晚饭想吃哪一个？", "a": "热汤面", "b": "香喷喷饭",
     "ra": "吸溜吸溜，冬天吃热面最治愈啦", "rb": "干饭人干饭魂，小猫也想舔碗边！", "ta": "foodie", "tb": "foodie"},
    {"q": "小猫现在最想玩什么？", "a": "逗猫棒", "b": "晒太阳",
     "ra": "好耶！快点右键开启羽毛逗猫棒吧~", "rb": "暖洋洋的眯起眼睛，呼噜呼噜……", "ta": "playful", "tb": "clingy"},
    {"q": "如果能瞬移，你想去哪？", "a": "海边发呆", "b": "山顶吹风",
     "ra": "带上小鱼干一起去听海浪声喵~", "rb": "云朵软软的，像我最喜欢的猫窝一样", "ta": "punctual", "tb": "focused"},
    {"q": "代码卡住了，先怎么办？", "a": "喝口水", "b": "揉揉猫头",
     "ra": "咕嘟咕嘟，换个思路回来一眼看穿！", "rb": "呼噜呼噜~ Bug 已经被我吓跑啦", "ta": "focused", "tb": "clingy"},
    {"q": "今天想听哪种风格的夸夸？", "a": "软萌版", "b": "霸气版",
     "ra": "你是最最棒的铲屎官，蹭蹭手心~", "rb": "全组你最帅，准点下班非你莫属！", "ta": "clingy", "tb": "punctual"},
    {"q": "周末想怎么度过呀？", "a": "睡到自然醒", "b": "出门溜达",
     "ra": "我蜷在你枕头边一起睡成小圆饼！", "rb": "回来记得带点香香的小零食给我~", "ta": "clingy", "tb": "playful"},
    {"q": "猜猜我刚才在想什么？", "a": "小鱼干", "b": "想你啦",
     "ra": "被看穿了喵！确实有点馋零嘴了~", "rb": "呜哇害羞啦，脸颊都变粉红了喵", "ta": "foodie", "tb": "clingy"},
    {"q": "今天能准点下班吗？", "a": "必须准点", "b": "尽量早点",
     "ra": "好气势！小猫提前帮你看好打卡钟！", "rb": "不着急，我一直乖乖陪你收尾~", "ta": "punctual", "tb": "focused"},
    {"q": "选一个今天的幸运色？", "a": "奶油黄", "b": "抹茶绿",
     "ra": "暖暖的奶油色，今天心情一定超好！", "rb": "清爽的抹茶色，眼睛都跟着舒服了", "ta": "foodie", "tb": "focused"},
    {"q": "要不要来一局 20 秒接鱼？", "a": "来一局", "b": "待会儿",
     "ra": "磨爪霍霍！看我们刷新最高分~", "rb": "好的呀，随时点我头旁的游戏手柄！", "ta": "playful", "tb": "clingy"},
    {"q": "小猫换哪件小饰品好看？", "a": "红蝴蝶结", "b": "酷黑墨镜",
     "ra": "软萌路线最适合在桌面卖萌啦~", "rb": "墨镜一戴，谁都不爱，桌面最拽监工！", "ta": "clingy", "tb": "playful"},
    {"q": "听首歌放松一下吧？", "a": "轻快电音", "b": "治愈钢琴",
     "ra": "跟着节奏摇摆耳朵，效率翻倍喵！", "rb": "安静又温柔，特别适合专心写文档", "ta": "playful", "tb": "focused"},
    {"q": "现在肩膀有没有偷偷耸起来？", "a": "放松一下", "b": "马上伸懒腰",
     "ra": "对啦对啦，沉肩深呼吸，超级棒！", "rb": "我和你一起伸个大大的猫猫懒腰~", "ta": "focused", "tb": "punctual"},
    {"q": "给你施一个今日小魔法？", "a": "灵感爆发", "b": "早点收工",
     "ra": "叮——！金色小星星已降落键盘~", "rb": "叮——！下班倒计时正在偷偷加速~", "ta": "focused", "tb": "punctual"},
    {"q": "觉得我今天可爱吗？", "a": "超级可爱", "b": "天下第一",
     "ra": "嘿嘿，开心得尾巴尖都翘起来啦！", "rb": "那我骄傲地踩个奶回报你喵~", "ta": "clingy", "tb": "clingy"},
]


# ---------------------------------------------------------------------------
# CatLifeStore (coins, inventory, wardrobe, treasures, quests, traits, diary)
# ---------------------------------------------------------------------------

def _today_str() -> 'str':
    return datetime.now().strftime("%Y-%m-%d")


class CatLifeStore:
    """Zero-anxiety progression store persisted in offwork_cat_life.json."""

    MAX_DIARY = 30
    LASER_DAILY_CAP = 20
    EXPEDITION_COST = 15

    def __init__(self, path: 'Path') -> 'None':
        self.path = Path(path)
        self.data: 'dict[str, Any]' = self._default_data()
        self._load()
        self.touch_today()

    @staticmethod
    def _default_data() -> 'dict[str, Any]':
        return {
            "version": 1,
            "coins": 40,
            "inventory": {
                "dried_fish": 3,
                "cat_strip": 1,
                "freeze_dried": 1,
                "catnip": 1,
            },
            "owned_accessories": ["bow_red", "bell_collar"],
            "owned_beds": ["cardboard_pad"],
            "equipped": {"head": "", "neck": "", "bed": ""},
            "partner_equipped": {"head": "", "neck": ""},
            "treasures": [],
            "seen_dates": [],
            "unlocked_badges": [],
            "claimed_milestones": [],
            "checkin_date": "",
            "today_fortune": "",
            "daily": {
                "date": _today_str(),
                "progress": {"pet_3": 0, "feed_1": 0, "focus_or_play": 0},
                "claimed": [],
                "all_bonus_claimed": False,
                "free_expedition": 1,
                "laser_coins": 0,
            },
            "traits": {
                "foodie": 0,
                "playful": 0,
                "clingy": 0,
                "focused": 0,
                "punctual": 0,
            },
            "best_fish_score": 0,
            "best_fish_combo": 0,
            "feather_hits_total": 0,
            "pomo_total_done": 0,
            "punctual_days": 0,
            "purr_bursts": 0,
            "quiz_answered": 0,
            "diary": [],
            "hover_bar_enabled": True,
        }

    @staticmethod
    def _safe_int(val: 'Any', default: 'int' = 0, lo: 'int' = 0) -> 'int':
        if isinstance(val, bool):
            return max(lo, int(default))
        try:
            num = float(val)
            if math.isnan(num) or math.isinf(num):
                return max(lo, int(default))
            return max(lo, int(num))
        except (TypeError, ValueError):
            return max(lo, int(default))

    def _backup_corrupt(self, raw_text: 'str') -> 'None':
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = self.path.with_name(self.path.name + ".bak_corrupt_" + stamp)
            backup.write_text(raw_text, encoding="utf-8")
        except OSError:
            pass

    def _load(self) -> 'None':
        if not self.path.exists():
            return
        try:
            raw_text = self.path.read_text(encoding="utf-8-sig")
        except OSError:
            return
        try:
            raw = json.loads(raw_text)
        except ValueError:
            self._backup_corrupt(raw_text)
            return
        if not isinstance(raw, dict):
            self._backup_corrupt(raw_text)
            return
        base = self._default_data()
        base["coins"] = self._safe_int(raw.get("coins"), base["coins"])
        inv = raw.get("inventory")
        if isinstance(inv, dict):
            for sk in SNACK_CATALOG:
                base["inventory"][sk] = self._safe_int(inv.get(sk), base["inventory"][sk])
        owned = raw.get("owned_accessories")
        if isinstance(owned, list):
            clean = [str(x) for x in owned if str(x) in ACCESSORY_CATALOG]
            for starter in ("bow_red", "bell_collar"):
                if starter not in clean:
                    clean.append(starter)
            base["owned_accessories"] = clean
        owned_beds = raw.get("owned_beds")
        if isinstance(owned_beds, list):
            clean_b = [str(x) for x in owned_beds if str(x) in BED_CATALOG]
            if "cardboard_pad" not in clean_b:
                clean_b.insert(0, "cardboard_pad")
            base["owned_beds"] = clean_b
        eq = raw.get("equipped")
        if isinstance(eq, dict):
            for slot in ("head", "neck"):
                val = str(eq.get(slot, "") or "")
                if val and val in base["owned_accessories"] and ACCESSORY_CATALOG[val]["slot"] == slot:
                    base["equipped"][slot] = val
            bval = str(eq.get("bed", "") or "")
            if bval and bval in base["owned_beds"]:
                base["equipped"]["bed"] = bval
        peq = raw.get("partner_equipped")
        if isinstance(peq, dict):
            for slot in ("head", "neck"):
                val = str(peq.get(slot, "") or "")
                if val and val in base["owned_accessories"] and ACCESSORY_CATALOG[val]["slot"] == slot:
                    base["partner_equipped"][slot] = val
        ub = raw.get("unlocked_badges")
        valid_b = {b["id"] for b in BADGE_CATALOG}
        if isinstance(ub, list):
            base["unlocked_badges"] = [str(x) for x in ub if str(x) in valid_b]
        cm = raw.get("claimed_milestones")
        if isinstance(cm, list):
            clean_cm: 'list[int]' = []
            for x in cm:
                if isinstance(x, bool):
                    continue
                try:
                    fx = float(x)
                    if not (math.isnan(fx) or math.isinf(fx)) and fx > 0:
                        clean_cm.append(int(fx))
                except (TypeError, ValueError):
                    pass
            base["claimed_milestones"] = sorted(set(clean_cm))
        base["checkin_date"] = str(raw.get("checkin_date", "") or "")
        base["today_fortune"] = str(raw.get("today_fortune", "") or "")
        base["best_fish_combo"] = self._safe_int(raw.get("best_fish_combo"), 0)
        base["feather_hits_total"] = self._safe_int(raw.get("feather_hits_total"), 0)
        base["pomo_total_done"] = self._safe_int(raw.get("pomo_total_done"), 0)
        base["punctual_days"] = self._safe_int(raw.get("punctual_days"), 0)
        base["purr_bursts"] = self._safe_int(raw.get("purr_bursts"), 0)
        base["quiz_answered"] = self._safe_int(raw.get("quiz_answered"), 0)
        tr = raw.get("treasures")
        valid_tr = {t["id"] for t in TREASURE_CATALOG}
        if isinstance(tr, list):
            seen_t = []
            for tid in tr:
                st = str(tid)
                if st in valid_tr and st not in seen_t:
                    seen_t.append(st)
            base["treasures"] = seen_t
        sd = raw.get("seen_dates")
        if isinstance(sd, list):
            base["seen_dates"] = sorted(set(str(x) for x in sd if isinstance(x, str)))
        dy = raw.get("daily")
        if isinstance(dy, dict):
            base["daily"]["date"] = str(dy.get("date", _today_str()))
            prog = dy.get("progress")
            if isinstance(prog, dict):
                for q in DAILY_QUEST_DEFS:
                    qid = q["id"]
                    base["daily"]["progress"][qid] = self._safe_int(prog.get(qid), 0)
            if isinstance(dy.get("claimed"), list):
                base["daily"]["claimed"] = [str(x) for x in dy["claimed"]]
            base["daily"]["all_bonus_claimed"] = bool(dy.get("all_bonus_claimed", False))
            base["daily"]["free_expedition"] = self._safe_int(dy.get("free_expedition"), 1)
            base["daily"]["laser_coins"] = self._safe_int(dy.get("laser_coins"), 0)
        traits = raw.get("traits")
        if isinstance(traits, dict):
            for tk in TRAIT_LABELS:
                base["traits"][tk] = self._safe_int(traits.get(tk), 0)
        base["best_fish_score"] = self._safe_int(raw.get("best_fish_score"), 0)
        diary = raw.get("diary")
        if isinstance(diary, list):
            base["diary"] = [str(x) for x in diary if isinstance(x, str)][-self.MAX_DIARY:]
        base["hover_bar_enabled"] = bool(raw.get("hover_bar_enabled", True))
        self.data = base

    def save(self) -> 'bool':
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp), str(self.path))
            return True
        except OSError:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            return False

    def touch_today(self, date_str: 'str | None' = None) -> 'None':
        today = date_str or _today_str()
        if today not in self.data["seen_dates"]:
            self.data["seen_dates"].append(today)
            self.data["seen_dates"] = sorted(set(self.data["seen_dates"]))
            self.add_diary("今天也和小猫见面啦，新的一天一起加油")
        daily = self.data["daily"]
        if daily.get("date") != today:
            prev_free = self._safe_int(daily.get("free_expedition"), 0)
            daily["date"] = today
            daily["progress"] = {"pet_3": 0, "feed_1": 0, "focus_or_play": 0}
            daily["claimed"] = []
            daily["all_bonus_claimed"] = False
            # Preserve unspent milestone/all-quest bonus tickets across midnight
            daily["free_expedition"] = max(1, prev_free)
            daily["laser_coins"] = 0

    def add_diary(self, text: 'str') -> 'None':
        stamp = datetime.now().strftime("%m-%d %H:%M")
        entry = "%s  %s" % (stamp, str(text).strip())
        self.data["diary"].append(entry)
        if len(self.data["diary"]) > self.MAX_DIARY:
            self.data["diary"] = self.data["diary"][-self.MAX_DIARY:]

    def add_coins(self, amount: 'int') -> 'int':
        delta = int(amount)
        old = int(self.data["coins"])
        new_val = max(0, old + delta)
        self.data["coins"] = new_val
        return new_val - old

    def record_event(self, kind: 'str') -> 'int':
        """Track quest progress, traits, and small coin earnings. Returns coins earned."""
        self.touch_today()
        prog = self.data["daily"]["progress"]
        traits = self.data["traits"]
        earned = 0
        if kind == "pet":
            prog["pet_3"] = prog.get("pet_3", 0) + 1
            traits["clingy"] = traits.get("clingy", 0) + 1
            earned = 1
        elif kind == "purr_burst":
            prog["pet_3"] = prog.get("pet_3", 0) + 1
            traits["clingy"] = traits.get("clingy", 0) + 2
            self.data["purr_bursts"] = int(self.data.get("purr_bursts", 0)) + 1
            earned = 3
        elif kind == "feed":
            prog["feed_1"] = prog.get("feed_1", 0) + 1
            traits["foodie"] = traits.get("foodie", 0) + 1
            earned = 2
        elif kind == "play":
            prog["focus_or_play"] = prog.get("focus_or_play", 0) + 1
            traits["playful"] = traits.get("playful", 0) + 1
            earned = 2
        elif kind == "feather_hit":
            prog["focus_or_play"] = prog.get("focus_or_play", 0) + 1
            traits["playful"] = traits.get("playful", 0) + 1
            self.data["feather_hits_total"] = int(self.data.get("feather_hits_total", 0)) + 1
            used = int(self.data["daily"].get("laser_coins", 0))
            if used < self.LASER_DAILY_CAP:
                earned = min(2, self.LASER_DAILY_CAP - used)
                self.data["daily"]["laser_coins"] = used + earned
        elif kind == "laser_hit":
            prog["focus_or_play"] = prog.get("focus_or_play", 0) + 1
            traits["playful"] = traits.get("playful", 0) + 1
            used = int(self.data["daily"].get("laser_coins", 0))
            if used < self.LASER_DAILY_CAP:
                earned = min(2, self.LASER_DAILY_CAP - used)
                self.data["daily"]["laser_coins"] = used + earned
        elif kind == "pomo_done":
            prog["focus_or_play"] = prog.get("focus_or_play", 0) + 1
            traits["focused"] = traits.get("focused", 0) + 2
            self.data["pomo_total_done"] = int(self.data.get("pomo_total_done", 0)) + 1
            earned = 8
        elif kind == "clock_out_on_time":
            traits["punctual"] = traits.get("punctual", 0) + 2
            self.data["punctual_days"] = int(self.data.get("punctual_days", 0)) + 1
            earned = 10
        elif kind == "clock_out":
            earned = 5
        if earned > 0:
            self.add_coins(earned)
        return earned

    def buy_snack(self, snack_id: 'str', qty: 'int' = 1) -> 'tuple[bool, str]':
        spec = SNACK_CATALOG.get(snack_id)
        if not spec or qty <= 0:
            return False, "零食不存在"
        cost = int(spec["price"]) * int(qty)
        if self.data["coins"] < cost:
            return False, "小鱼干币不足（需要 %d）" % cost
        self.add_coins(-cost)
        self.data["inventory"][snack_id] = int(self.data["inventory"].get(snack_id, 0)) + int(qty)
        self.save()
        return True, "购入 %s ×%d" % (spec["name"], qty)

    def use_snack(self, snack_id: 'str') -> 'tuple[bool, dict[str, Any] | None]':
        spec = SNACK_CATALOG.get(snack_id)
        if not spec:
            return False, None
        cur = int(self.data["inventory"].get(snack_id, 0))
        if cur <= 0:
            return False, None
        self.data["inventory"][snack_id] = cur - 1
        self.record_event("feed")
        self.add_diary("投喂了%s，小猫开心得摇尾巴" % spec["name"])
        self.save()
        return True, spec

    def buy_accessory(self, acc_id: 'str', target: 'str' = "cat1") -> 'tuple[bool, str]':
        spec = ACCESSORY_CATALOG.get(acc_id)
        if not spec:
            return False, "饰品不存在"
        if acc_id in self.data["owned_accessories"]:
            return False, "已拥有该饰品"
        cost = int(spec["price"])
        if self.data["coins"] < cost:
            return False, "小鱼干币不足（需要 %d）" % cost
        self.add_coins(-cost)
        self.data["owned_accessories"].append(acc_id)
        slot = spec["slot"]
        if target == "cat2":
            peq = self.data.setdefault("partner_equipped", {"head": "", "neck": ""})
            peq[slot] = acc_id
            self.add_diary("解锁新饰品「%s」并为小伙伴戴上啦" % spec["name"])
            self.save()
            return True, "已兑换并给小伙伴穿戴「%s」" % spec["name"]
        self.data["equipped"][slot] = acc_id
        self.add_diary("解锁新饰品「%s」并戴上啦" % spec["name"])
        self.save()
        return True, "已兑换并穿戴「%s」" % spec["name"]

    def toggle_equip(self, acc_id: 'str') -> 'tuple[bool, str]':
        spec = ACCESSORY_CATALOG.get(acc_id)
        if not spec or acc_id not in self.data["owned_accessories"]:
            return False, "尚未拥有"
        slot = spec["slot"]
        if self.data["equipped"].get(slot) == acc_id:
            self.data["equipped"][slot] = ""
            self.save()
            return True, "已摘下「%s」" % spec["name"]
        self.data["equipped"][slot] = acc_id
        self.save()
        return True, "已戴上「%s」" % spec["name"]

    def claim_quest(self, quest_id: 'str') -> 'tuple[bool, int]':
        self.touch_today()
        daily = self.data["daily"]
        if quest_id in daily["claimed"]:
            return False, 0
        qdef = None
        for item in DAILY_QUEST_DEFS:
            if item["id"] == quest_id:
                qdef = item
                break
        if qdef is None:
            return False, 0
        if int(daily["progress"].get(quest_id, 0)) < int(qdef["target"]):
            return False, 0
        daily["claimed"].append(quest_id)
        reward = int(qdef["reward"])
        self.add_coins(reward)
        self.save()
        return True, reward

    def claim_all_bonus(self) -> 'tuple[bool, int, dict[str, Any] | None]':
        self.touch_today()
        daily = self.data["daily"]
        if daily.get("all_bonus_claimed"):
            return False, 0, None
        needed = {q["id"] for q in DAILY_QUEST_DEFS}
        if not needed.issubset(set(daily["claimed"])):
            return False, 0, None
        daily["all_bonus_claimed"] = True
        self.add_coins(15)
        daily["free_expedition"] = int(daily.get("free_expedition", 0)) + 1
        self.add_diary("完成今日全部任务！获得 +15 币和 1 次免费寻宝")
        self.save()
        return True, 15, None

    def go_expedition(self) -> 'tuple[bool, str, dict[str, Any] | None, bool]':
        """Send cat out to discover a random treasure. Returns (ok, msg, treasure, is_new)."""
        self.touch_today()
        daily = self.data["daily"]
        free_left = int(daily.get("free_expedition", 0))
        if free_left > 0:
            daily["free_expedition"] = free_left - 1
        elif self.data["coins"] >= self.EXPEDITION_COST:
            self.add_coins(-self.EXPEDITION_COST)
        else:
            return False, "小鱼干币不足（寻宝需 %d 币）" % self.EXPEDITION_COST, None, False

        roll = random.random()
        if roll < 0.14:
            rarity = "SR"
        elif roll < 0.44:
            rarity = "R"
        else:
            rarity = "N"
        pool = [t for t in TREASURE_CATALOG if t["rarity"] == rarity]
        unseen = [t for t in pool if t["id"] not in self.data["treasures"]]
        chosen = random.choice(unseen if unseen else pool)
        is_new = chosen["id"] not in self.data["treasures"]
        if is_new:
            self.data["treasures"].append(chosen["id"])
            msg = "寻回新宝物 [%s]「%s」：%s" % (chosen["rarity"], chosen["name"], chosen["note"])
            self.add_diary("出门寻宝带回 [%s] %s" % (chosen["rarity"], chosen["name"]))
        else:
            self.add_coins(8)
            msg = "又捡到 [%s]「%s」，折算 +8 小鱼干币" % (chosen["rarity"], chosen["name"])
            self.add_diary("重复捡到 %s，换了 +8 小鱼干币" % chosen["name"])
        self.save()
        return True, msg, chosen, is_new

    def record_fish_game(self, score: 'int', best_combo: 'int' = 0) -> 'tuple[int, bool]':
        self.touch_today()
        sc = max(0, int(score))
        is_best = sc > int(self.data.get("best_fish_score", 0))
        if is_best:
            self.data["best_fish_score"] = sc
        if int(best_combo) > int(self.data.get("best_fish_combo", 0)):
            self.data["best_fish_combo"] = int(best_combo)
        coins = min(35, max(2, sc * 2)) if sc > 0 else 2
        self.add_coins(coins)
        self.data["daily"]["progress"]["focus_or_play"] = self.data["daily"]["progress"].get("focus_or_play", 0) + 1
        self.data["traits"]["playful"] = self.data["traits"].get("playful", 0) + 1
        self.add_diary("接小鱼干游戏得分 %d（连击 %d），赚取 +%d 币" % (sc, int(best_combo), coins))
        self.save()
        return coins, is_best

    def buy_bed(self, bed_id: 'str') -> 'tuple[bool, str]':
        spec = BED_CATALOG.get(bed_id)
        if not spec:
            return False, "坐垫不存在"
        if bed_id in self.data["owned_beds"]:
            return False, "已拥有该坐垫"
        cost = int(spec["price"])
        if self.data["coins"] < cost:
            return False, "小鱼干币不足（需要 %d）" % cost
        self.add_coins(-cost)
        self.data["owned_beds"].append(bed_id)
        self.data["equipped"]["bed"] = bed_id
        self.add_diary("解锁新猫窝「%s」并铺好啦" % spec["name"])
        self.save()
        return True, "已兑换并铺上「%s」" % spec["name"]

    def toggle_equip_bed(self, bed_id: 'str') -> 'tuple[bool, str]':
        spec = BED_CATALOG.get(bed_id)
        if not spec or bed_id not in self.data["owned_beds"]:
            return False, "尚未拥有"
        if self.data["equipped"].get("bed") == bed_id:
            self.data["equipped"]["bed"] = ""
            self.save()
            return True, "已收起「%s」" % spec["name"]
        self.data["equipped"]["bed"] = bed_id
        self.save()
        return True, "已铺上「%s」" % spec["name"]

    def toggle_partner_equip(self, acc_id: 'str') -> 'tuple[bool, str]':
        spec = ACCESSORY_CATALOG.get(acc_id)
        if not spec or acc_id not in self.data["owned_accessories"]:
            return False, "尚未拥有"
        slot = spec["slot"]
        peq = self.data.setdefault("partner_equipped", {"head": "", "neck": ""})
        if peq.get(slot) == acc_id:
            peq[slot] = ""
            self.save()
            return True, "小伙伴已摘下「%s」" % spec["name"]
        peq[slot] = acc_id
        self.save()
        return True, "小伙伴已戴上「%s」" % spec["name"]

    def daily_checkin(self) -> 'tuple[bool, int, str]':
        self.touch_today()
        today = _today_str()
        if self.data.get("checkin_date") == today:
            return False, 0, str(self.data.get("today_fortune") or CHECKIN_FORTUNES[0])
        fortune = random.choice(CHECKIN_FORTUNES)
        self.data["checkin_date"] = today
        self.data["today_fortune"] = fortune
        self.add_coins(10)
        self.add_diary("每日贴贴签到 +10 币 | %s" % fortune)
        self.save()
        return True, 10, fortune

    def claim_milestone(self, req_days: 'int') -> 'tuple[bool, str]':
        self.touch_today()
        days = self.companion_days()
        if days < req_days:
            return False, "累计陪伴满 %d 天后可领取" % req_days
        if req_days in self.data.get("claimed_milestones", []):
            return False, "该里程碑礼盒已领取"
        spec = None
        for item in MILESTONE_REWARDS:
            if int(item["days"]) == int(req_days):
                spec = item
                break
        if spec is None:
            return False, "里程碑不存在"
        self.data.setdefault("claimed_milestones", []).append(int(req_days))
        self.add_coins(int(spec["coins"]))
        self.data["daily"]["free_expedition"] = int(self.data["daily"].get("free_expedition", 0)) + int(spec["free_exp"])
        self.add_diary("领取累计陪伴 %d 天礼盒：%s" % (req_days, spec["label"]))
        self.save()
        return True, "已领取 %s！" % spec["label"]

    def record_quiz_answer(self, trait_key: 'str', coins: 'int' = 4) -> 'int':
        self.touch_today()
        if trait_key in TRAIT_LABELS:
            self.data["traits"][trait_key] = int(self.data["traits"].get(trait_key, 0)) + 1
        self.data["quiz_answered"] = int(self.data.get("quiz_answered", 0)) + 1
        self.add_coins(coins)
        self.save()
        return coins

    def unlocked_talents(self) -> 'list[dict[str, Any]]':
        traits = self.data.get("traits") or {}
        return [t for t in TALENT_CATALOG if int(traits.get(t["trait"], 0)) >= int(t["req"])]

    def check_and_award_badges(self) -> 'list[dict[str, Any]]':
        """Check all 12 milestone badges; award newly unlocked badges with coins."""
        d = self.data
        eq = d.get("equipped") or {}
        days = self.companion_days()
        conds = {
            "first_purr": int(d.get("purr_bursts", 0)) >= 1,
            "fish_30": int(d.get("best_fish_score", 0)) >= 30,
            "combo_8": int(d.get("best_fish_combo", 0)) >= 8,
            "feather_5": int(d.get("feather_hits_total", 0)) >= 5,
            "treasure_5": len(d.get("treasures") or []) >= 5,
            "treasure_10": len(d.get("treasures") or []) >= 10,
            "full_outfit": bool(eq.get("head") and eq.get("neck") and eq.get("bed")),
            "days_3": days >= 3,
            "days_7": days >= 7,
            "pomo_5": int(d.get("pomo_total_done", 0)) >= 5,
            "punctual_5": int(d.get("punctual_days", 0)) >= 5,
            "quiz_5": int(d.get("quiz_answered", 0)) >= 5,
        }
        owned = set(d.get("unlocked_badges") or [])
        newly: 'list[dict[str, Any]]' = []
        for b in BADGE_CATALOG:
            bid = b["id"]
            if bid not in owned and conds.get(bid, False):
                d.setdefault("unlocked_badges", []).append(bid)
                owned.add(bid)
                self.add_coins(int(b["reward"]))
                self.add_diary("解锁徽章「%s」(+%d 币)" % (b["name"], int(b["reward"])))
                newly.append(b)
        if newly:
            self.save()
        return newly

    def companion_days(self) -> 'int':
        return max(1, len(self.data.get("seen_dates") or []))

    def growth_stage(self, affection: 'int') -> 'str':
        days = self.companion_days()
        label = GROWTH_STAGES[0][2]
        for req_d, req_a, title in GROWTH_STAGES:
            if days >= req_d and affection >= req_a:
                label = title
        return label

    def primary_trait(self) -> 'str':
        traits = self.data.get("traits") or {}
        best_k = max(TRAIT_LABELS.keys(), key=lambda k: int(traits.get(k, 0)))
        if int(traits.get(best_k, 0)) <= 0:
            return "慢热小可爱"
        return TRAIT_LABELS[best_k]


# ---------------------------------------------------------------------------
# 2x supersampled wearable accessory renderer
# ---------------------------------------------------------------------------

# Per-pose anchors inside normalized 176x176 canvas:
#   eye_cx, crown_y, eye_y, neck_y, scale, show_neck, tilt_deg
# crown_y is the head fur top between the ears (not the ear tips).
# tilt_deg uses PIL rotate convention (positive = counter-clockwise, viewer-left lower).
_POSE_ACC_ANCHORS: 'dict[str, tuple[float, float, float, float, float, bool, float]]' = {
    "sit": (84.0, 40.0, 77.5, 105.0, 1.00, True, 0.0),
    "loaf": (56.0, 68.0, 102.0, 127.0, 0.94, True, 0.0),
    "sleep": (63.0, 92.0, 125.0, 138.0, 0.88, False, 10.0),
    "play": (107.0, 82.0, 111.0, 136.0, 0.84, False, 4.0),
    "eat": (86.0, 53.0, 94.0, 118.0, 0.98, False, 0.0),
    "curious": (80.0, 44.0, 78.0, 109.0, 0.98, True, 11.0),
    "groom": (80.0, 43.0, 78.0, 105.0, 0.96, True, 0.0),
    "knead": (87.0, 47.0, 76.0, 106.0, 0.96, True, 0.0),
    "lie": (64.0, 68.0, 93.0, 114.0, 0.82, True, 24.0),
    "stretch": (62.0, 94.0, 117.0, 132.0, 0.80, False, 0.0),
    "fishing": (86.0, 40.0, 77.5, 105.0, 0.98, True, 0.0),
    "peek": (85.0, 72.0, 117.5, 138.0, 1.04, False, 0.0),
    "litter": (76.0, 47.0, 80.5, 106.0, 0.90, True, 3.0),
}

# Breed-specific anchor overrides where head silhouette differs noticeably
_BREED_POSE_OVERRIDES: 'dict[tuple[str, str], tuple[float, float, float, float, float, bool, float]]' = {
    ("orange", "loaf"): (64.0, 54.0, 85.0, 108.0, 0.92, True, 0.0),
    ("calico", "loaf"): (83.0, 53.0, 88.0, 116.0, 0.95, True, 0.0),
    ("tabby", "loaf"): (66.0, 65.0, 102.0, 127.0, 0.94, True, 0.0),
    ("orange", "sleep"): (61.0, 90.0, 124.0, 136.0, 0.90, False, 7.0),
    ("calico", "sleep"): (63.0, 91.0, 125.0, 138.0, 0.88, False, 8.0),
    ("tabby", "sleep"): (63.0, 92.0, 125.0, 138.0, 0.88, False, 5.0),
    ("orange", "eat"): (86.0, 53.0, 96.0, 118.0, 0.98, False, 0.0),
    ("calico", "peek"): (86.0, 72.0, 120.0, 138.0, 1.06, False, 0.0),
    ("calico", "lie"): (64.0, 68.0, 94.5, 114.0, 0.82, True, 24.0),
}

# Per-frame anchor overrides for multi-frame poses whose head moves between frames.
# Keyed by (breed, pose, frame_idx) with 0-based frame_idx matching PetActor._last_frame_idx.
_FRAME_ACC_OVERRIDES: 'dict[tuple[str, str, int], tuple[float, float, float, float, float, bool, float]]' = {
    # cow play_f1..f4
    ("cow", "play", 0): (107.0, 82.0, 111.0, 136.0, 0.84, False, 4.0),
    ("cow", "play", 1): (69.0, 52.0, 81.0, 108.0, 0.88, False, 6.0),
    ("cow", "play", 2): (74.0, 36.0, 69.5, 94.0, 0.92, False, 2.0),
    ("cow", "play", 3): (67.0, 72.0, 103.0, 130.0, 0.88, False, 0.0),
    # orange play_f1..f4
    ("orange", "play", 0): (103.0, 68.0, 98.0, 124.0, 0.90, False, 0.0),
    ("orange", "play", 1): (104.0, 60.0, 89.0, 116.0, 0.90, False, 0.0),
    ("orange", "play", 2): (105.0, 42.0, 72.0, 100.0, 0.92, False, 0.0),
    ("orange", "play", 3): (104.0, 58.0, 89.0, 115.0, 0.90, False, 0.0),
    # calico play_f1..f4
    ("calico", "play", 0): (107.0, 69.0, 104.0, 124.0, 0.96, False, 0.0),
    ("calico", "play", 1): (107.0, 54.0, 86.0, 114.0, 0.98, False, 0.0),
    ("calico", "play", 2): (111.0, 46.0, 79.0, 106.0, 0.96, False, -2.0),
    ("calico", "play", 3): (115.0, 60.0, 95.0, 122.0, 0.96, False, -2.0),
    # tabby play_f1..f4
    ("tabby", "play", 0): (74.0, 72.0, 106.5, 130.0, 0.86, False, 0.0),
    ("tabby", "play", 1): (66.0, 56.0, 90.5, 114.0, 0.88, False, 0.0),
    ("tabby", "play", 2): (72.0, 42.0, 72.5, 98.0, 0.90, False, 0.0),
    ("tabby", "play", 3): (78.0, 54.0, 87.0, 112.0, 0.88, False, 0.0),
    # calico eat_f1..f4
    ("calico", "eat", 0): (86.0, 58.0, 102.0, 118.0, 0.96, False, 0.0),
    ("calico", "eat", 1): (86.0, 74.0, 114.0, 128.0, 0.96, False, 0.0),
    ("calico", "eat", 2): (86.0, 54.0, 92.0, 112.0, 0.96, False, 0.0),
    ("calico", "eat", 3): (86.0, 52.0, 90.5, 108.0, 0.96, False, 0.0),
    # tabby eat_f1..f4
    ("tabby", "eat", 0): (84.0, 60.0, 101.5, 118.0, 0.96, False, 0.0),
    ("tabby", "eat", 1): (84.0, 76.0, 114.0, 130.0, 0.96, False, 0.0),
    ("tabby", "eat", 2): (84.0, 58.0, 96.0, 115.0, 0.96, False, 0.0),
    ("tabby", "eat", 3): (84.0, 52.0, 90.0, 109.0, 0.96, False, 0.0),
    # litter1 / litter2 across all breeds
    ("*", "litter", 0): (74.0, 47.0, 81.5, 106.0, 0.90, True, 5.0),
    ("*", "litter", 1): (78.0, 47.0, 79.5, 105.0, 0.90, True, 0.0),
}

# Neck center offset (dx from eye_cx) and collar rotation (PIL CCW deg) for tilted poses
_POSE_NECK_ADJUST: 'dict[str, tuple[float, float]]' = {
    "curious": (3.0, 4.0),
    "lie": (11.0, 22.0),
    "litter": (2.0, 0.0),
}

# Measured per-pose cheek centers inside normalized 176x176 canvas: (cx, cheek_y, half_dx)
_POSE_CHEEK_ANCHORS: 'dict[str, tuple[float, float, float]]' = {
    "sit": (84.0, 87.0, 21.5),
    "loaf": (56.0, 114.0, 20.0),
    "curious": (80.0, 90.0, 20.5),
    "play": (107.0, 120.0, 18.0),
    "knead": (87.0, 85.0, 20.5),
    "eat": (86.0, 107.0, 22.5),
    "groom": (80.0, 90.0, 20.0),
    "lie": (63.0, 103.0, 17.0),
    "stretch": (62.0, 127.0, 16.0),
    "fishing": (86.0, 87.0, 20.5),
    "litter": (76.0, 90.0, 19.0),
}

_BREED_CHEEK_OVERRIDES: 'dict[tuple[str, str], tuple[float, float, float]]' = {
    ("orange", "loaf"): (64.0, 97.0, 20.0),
    ("calico", "loaf"): (83.0, 100.0, 20.5),
    ("tabby", "loaf"): (66.0, 114.0, 20.0),
}


def _resolve_acc_anchor(breed: 'str', pose: 'str', frame_idx: 'int' = 0, frame_name: 'str' = "") -> 'tuple[float, float, float, float, float, bool, float]':
    """Resolve (eye_cx, crown_y, eye_y, neck_y, scale, show_neck, tilt_deg) for breed/pose/frame."""
    if frame_name:
        if pose == "litter" and frame_name.startswith("litter") and frame_name[6:].isdigit():
            frame_idx = int(frame_name[6:]) - 1
        else:
            pos = frame_name.rfind("_f")
            if pos >= 0 and frame_name[pos + 2:].isdigit():
                frame_idx = int(frame_name[pos + 2:]) - 1
    anc = _FRAME_ACC_OVERRIDES.get((breed, pose, frame_idx))
    if anc is not None:
        return anc
    anc = _FRAME_ACC_OVERRIDES.get(("*", pose, frame_idx))
    if anc is not None:
        return anc
    return _BREED_POSE_OVERRIDES.get((breed, pose)) or _POSE_ACC_ANCHORS.get(pose) or _POSE_ACC_ANCHORS["sit"]


def _rotate_offset(lx: 'float', ly: 'float', ccw_deg: 'float') -> 'tuple[float, float]':
    """Rotate local (x right, y down) offset by ccw_deg matching PIL.Image.rotate."""
    if abs(ccw_deg) < 0.05:
        return (lx, ly)
    rad = math.radians(ccw_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    return (lx * ca + ly * sa, -lx * sa + ly * ca)


class AccessoryRenderer:
    """Renders 2x supersampled wearable head/neck items onto PetActor."""

    def __init__(self) -> 'None':
        self._cache: 'dict[str, Image.Image]' = {}

    def _build_sprite(self, acc_id: 'str') -> 'Image.Image':
        cached = self._cache.get(acc_id)
        if cached is not None:
            return cached
        W, H = 160, 120
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cx, cy = W // 2, H // 2

        if acc_id == "crown_gold":
            pts = [
                (cx - 42, cy + 20), (cx - 48, cy - 18), (cx - 22, cy - 2),
                (cx, cy - 30), (cx + 22, cy - 2), (cx + 48, cy - 18), (cx + 42, cy + 20),
            ]
            d.polygon(pts, fill=(255, 206, 62, 255), outline=(176, 118, 22, 255))
            d.rounded_rectangle((cx - 42, cy + 12, cx + 42, cy + 26), radius=6, fill=(246, 184, 38, 255), outline=(176, 118, 22, 255), width=3)
            d.ellipse((cx - 7, cy + 13, cx + 7, cy + 25), fill=(255, 92, 120, 255))
            d.ellipse((cx - 28, cy + 14, cx - 18, cy + 24), fill=(92, 198, 255, 255))
            d.ellipse((cx + 18, cy + 14, cx + 28, cy + 24), fill=(92, 198, 255, 255))
        elif acc_id == "bow_red":
            col = (242, 86, 112, 255)
            ol = (168, 42, 66, 255)
            d.polygon([(cx - 4, cy), (cx - 46, cy - 24), (cx - 44, cy + 24)], fill=col, outline=ol)
            d.polygon([(cx + 4, cy), (cx + 46, cy - 24), (cx + 44, cy + 24)], fill=col, outline=ol)
            d.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=(255, 132, 152, 255), outline=ol, width=3)
            d.ellipse((cx - 32, cy - 10, cx - 22, cy - 2), fill=(255, 212, 220, 180))
        elif acc_id == "clover":
            stem = (68, 158, 72, 255)
            leaf = (92, 206, 102, 255)
            d.line([(cx, cy + 2), (cx + 8, cy + 32)], fill=stem, width=6)
            for ox, oy in ((-14, -12), (14, -12), (-14, 10), (14, 10)):
                d.ellipse((cx + ox - 14, cy + oy - 14, cx + ox + 14, cy + oy + 14), fill=leaf, outline=stem, width=3)
            d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(224, 255, 204, 255))
        elif acc_id == "devil_horns":
            col = (212, 62, 78, 255)
            ol = (118, 26, 38, 255)
            d.polygon([(cx - 48, cy + 18), (cx - 60, cy - 28), (cx - 24, cy + 8)], fill=col, outline=ol)
            d.polygon([(cx + 48, cy + 18), (cx + 60, cy - 28), (cx + 24, cy + 8)], fill=col, outline=ol)
        elif acc_id == "sunglasses":
            # Center taller lenses (~21px at 1x) symmetrically on (cx, cy) to cover big chibi eyes.
            frame = (28, 30, 38, 255)
            lens = (42, 46, 58, 238)
            d.line([(cx - 62, cy - 13), (cx + 62, cy - 13)], fill=frame, width=6)
            d.rounded_rectangle((cx - 60, cy - 21, cx - 6, cy + 21), radius=13, fill=lens, outline=frame, width=5)
            d.rounded_rectangle((cx + 6, cy - 21, cx + 60, cy + 21), radius=13, fill=lens, outline=frame, width=5)
            d.line([(cx - 8, cy - 7), (cx + 8, cy - 7)], fill=frame, width=6)
            d.line([(cx - 47, cy - 10), (cx - 34, cy + 7)], fill=(255, 255, 255, 160), width=4)
            d.line([(cx + 19, cy - 10), (cx + 32, cy + 7)], fill=(255, 255, 255, 160), width=4)
        elif acc_id == "goggles":
            # Center goggles lenses symmetrically on (cx, cy).
            strap = (118, 76, 48, 255)
            rim = (198, 146, 78, 255)
            glass = (164, 224, 250, 230)
            d.rounded_rectangle((cx - 62, cy - 9, cx + 62, cy + 9), radius=6, fill=strap)
            d.ellipse((cx - 48, cy - 22, cx - 4, cy + 22), fill=glass, outline=rim, width=8)
            d.ellipse((cx + 4, cy - 22, cx + 48, cy + 22), fill=glass, outline=rim, width=8)
            d.ellipse((cx - 36, cy - 12, cx - 22, cy), fill=(255, 255, 255, 200))
            d.ellipse((cx + 16, cy - 12, cx + 30, cy), fill=(255, 255, 255, 200))
        elif acc_id == "bell_collar":
            d.arc((cx - 52, cy - 24, cx + 52, cy + 14), start=10, end=170, fill=(224, 68, 72, 255), width=12)
            d.ellipse((cx - 16, cy + 2, cx + 16, cy + 34), fill=(255, 212, 74, 255), outline=(176, 122, 24, 255), width=4)
            d.line([(cx - 12, cy + 18), (cx + 12, cy + 18)], fill=(176, 122, 24, 255), width=3)
            d.ellipse((cx - 4, cy + 20, cx + 4, cy + 28), fill=(116, 74, 18, 255))
        elif acc_id == "bowtie_mint":
            col = (94, 206, 152, 255)
            ol = (42, 126, 86, 255)
            d.polygon([(cx - 2, cy), (cx - 42, cy - 18), (cx - 42, cy + 18)], fill=col, outline=ol)
            d.polygon([(cx + 2, cy), (cx + 42, cy - 18), (cx + 42, cy + 18)], fill=col, outline=ol)
            d.rounded_rectangle((cx - 10, cy - 10, cx + 10, cy + 10), radius=5, fill=(138, 232, 184, 255), outline=ol, width=3)
        elif acc_id == "scarf_plaid":
            base = (196, 72, 78, 255)
            stripe = (248, 214, 146, 220)
            d.rounded_rectangle((cx - 56, cy - 12, cx + 56, cy + 12), radius=10, fill=base, outline=(124, 38, 44, 255), width=3)
            d.rounded_rectangle((cx + 10, cy + 2, cx + 38, cy + 44), radius=8, fill=base, outline=(124, 38, 44, 255), width=3)
            for sx in (-34, -10, 14, 38):
                d.line([(cx + sx, cy - 10), (cx + sx, cy + 10)], fill=stripe, width=4)
            d.line([(cx + 12, cy + 24), (cx + 36, cy + 24)], fill=stripe, width=4)
        elif acc_id == "lucky_coin":
            d.arc((cx - 52, cy - 26, cx + 52, cy + 14), start=10, end=170, fill=(214, 58, 62, 255), width=9)
            d.ellipse((cx - 20, cy + 2, cx + 20, cy + 42), fill=(255, 206, 62, 255), outline=(176, 118, 22, 255), width=4)
            d.rectangle((cx - 7, cy + 15, cx + 7, cy + 29), fill=(255, 244, 204, 255), outline=(176, 118, 22, 255), width=3)

        out = im.resize((W // 2, H // 2), _RES.LANCZOS)
        self._cache[acc_id] = out
        return out

    def render_on_actor(self, canvas: 'Image.Image', actor: 'Any', equipped: 'dict[str, str]', breed: 'str') -> 'None':
        if not equipped:
            return
        pose = actor.pose
        frame_idx = int(getattr(actor, "_last_frame_idx", 0) or 0)
        frame_name = str(getattr(actor, "_last_frame_name", "") or "")
        base_anchor = _resolve_acc_anchor(breed, pose, frame_idx=frame_idx, frame_name=frame_name)
        eye_cx, crown_y, eye_y, neck_y, sc, show_neck, head_tilt = base_anchor
        neck_dx, neck_rot = _POSE_NECK_ADJUST.get(pose, (0.0, 0.0))
        prev_pose = getattr(actor, "_prev_pose", None)
        blend = float(getattr(actor, "_pose_blend", 1.0))
        if prev_pose and blend < 0.995:
            p_anc = _resolve_acc_anchor(breed, prev_pose, frame_idx=0, frame_name="")
            p_ndx, p_nrot = _POSE_NECK_ADJUST.get(prev_pose, (0.0, 0.0))
            eye_cx = p_anc[0] + (eye_cx - p_anc[0]) * blend
            crown_y = p_anc[1] + (crown_y - p_anc[1]) * blend
            eye_y = p_anc[2] + (eye_y - p_anc[2]) * blend
            neck_y = p_anc[3] + (neck_y - p_anc[3]) * blend
            sc = p_anc[4] + (sc - p_anc[4]) * blend
            show_neck = show_neck if blend >= 0.5 else p_anc[5]
            head_tilt = p_anc[6] + (head_tilt - p_anc[6]) * blend
            neck_dx = p_ndx + (neck_dx - p_ndx) * blend
            neck_rot = p_nrot + (neck_rot - p_nrot) * blend

        # Match normalized 176x176 sprite coordinate origin anchored at (actor.x, actor.y)
        pose_flip = bool(actor.poses.pose(pose).get("flip_x")) if hasattr(actor, "poses") else False
        flip = pose_flip ^ bool(actor.facing_flip and pose == "play")
        if flip:
            eye_cx = 176.0 - eye_cx
            head_tilt = -head_tilt
            neck_dx = -neck_dx
            neck_rot = -neck_rot

        bs = actor.base_scale
        eye_wx = actor.x + (eye_cx - 88.0) * bs + actor.look_dx * 0.8
        eye_wy = actor.y + actor.hop_y + (eye_y - 170.0) * bs + actor.look_dy * 0.4
        neck_wx = actor.x + (eye_cx + neck_dx - 88.0) * bs + actor.look_dx * 0.8
        neck_wy = actor.y + actor.hop_y + (neck_y - 170.0) * bs + actor.look_dy * 0.4

        # Match PetActor.render_to vertical squish sign (-0.08 on sprite sy)
        sq = max(0.92, 1.0 - actor.squish * 0.04)
        crown_dy = crown_y - eye_y  # negative (up from eyes along head axis)
        actor_rot = float(actor.tilt_deg)

        # Draw neck first so head accessories layer cleanly
        for slot in ("neck", "head"):
            acc_id = str(equipped.get(slot, "") or "")
            if not acc_id or acc_id not in ACCESSORY_CATALOG:
                continue
            if slot == "neck" and not show_neck:
                continue
            spr = self._build_sprite(acc_id)
            item_mul = 1.0
            local_x = 0.0
            local_y = 0.0
            if slot == "neck":
                if acc_id == "bell_collar":
                    item_mul = 0.72
                    local_y = -0.5 * sc
                elif acc_id == "scarf_plaid":
                    item_mul = 0.72
                    local_y = 2.0 * sc
                elif acc_id == "lucky_coin":
                    item_mul = 0.70
                    local_y = -0.5 * sc
                else:
                    item_mul = 0.66
                    local_y = 1.5 * sc
                rot = neck_rot + actor_rot
                rx, ry = _rotate_offset(local_x, local_y, rot)
                ox = neck_wx + rx * bs
                oy = neck_wy + ry * bs
            else:
                if acc_id == "sunglasses":
                    item_mul = 1.00
                    local_y = 0.0
                elif acc_id == "goggles":
                    item_mul = 0.80
                    # Rest goggles on forehead between crown_y and eye_y
                    local_y = crown_dy * 0.60
                elif acc_id == "bow_red":
                    item_mul = 0.56
                    local_x = 19.0 * sc
                    local_y = crown_dy + 1.0 * sc
                elif acc_id == "clover":
                    item_mul = 0.58
                    local_x = -16.0 * sc
                    local_y = crown_dy - 1.5 * sc
                elif acc_id == "crown_gold":
                    item_mul = 0.68
                    # Bottom band of crown sits at +13px in 1x sprite space
                    local_y = crown_dy + 2.0 * sc - 13.0 * sc * item_mul
                elif acc_id == "devil_horns":
                    item_mul = 0.84
                    # Horn bases sit at +8.5px in 1x sprite space
                    local_y = crown_dy + 4.5 * sc - 8.5 * sc * item_mul
                else:
                    local_y = crown_dy

                if flip:
                    local_x = -local_x
                rot = head_tilt + actor_rot
                rx, ry = _rotate_offset(local_x, local_y, rot)
                ox = eye_wx + rx * bs
                oy = eye_wy + ry * bs

            item_scale = sc * bs * item_mul * sq
            nw = max(12, int(spr.width * item_scale))
            nh = max(10, int(spr.height * item_scale))
            frame = spr.resize((nw, nh), _RES.BILINEAR)
            if flip:
                frame = frame.transpose(_TRANSPOSE.FLIP_LEFT_RIGHT)
            if abs(rot) >= 0.4:
                frame = frame.rotate(rot, resample=_RES.BICUBIC, expand=True)

            px = int(ox - frame.width * 0.5)
            py = int(oy - frame.height * 0.5)
            x0, y0 = max(0, px), max(0, py)
            x1, y1 = min(canvas.width, px + frame.width), min(canvas.height, py + frame.height)
            if x1 > x0 and y1 > y0:
                canvas.alpha_composite(frame.crop((x0 - px, y0 - py, x1 - px, y1 - py)), (x0, y0))

    def _build_bed_sprite(self, bed_id: 'str') -> 'Image.Image':
        ckey = "bed:" + bed_id
        cached = self._cache.get(ckey)
        if cached is not None:
            return cached
        W, H = 328, 92
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if bed_id == "cardboard_pad":
            d.rounded_rectangle((14, 18, W - 14, H - 6), radius=14, fill=(198, 152, 102, 248), outline=(122, 84, 48, 255), width=4)
            d.rounded_rectangle((28, 26, W - 28, H - 14), radius=10, fill=(226, 186, 136, 248))
            d.rounded_rectangle((54, 34, W - 54, H - 20), radius=8, fill=(252, 236, 210, 240), outline=(210, 172, 126, 225), width=2)
        elif bed_id == "donut_cream":
            d.ellipse((10, 12, W - 10, H - 4), fill=(252, 228, 198, 252), outline=(206, 158, 112, 255), width=4)
            d.ellipse((32, 20, W - 32, H - 12), fill=(255, 242, 224, 252), outline=(232, 192, 152, 235), width=3)
            d.ellipse((62, 30, W - 62, H - 18), fill=(246, 218, 184, 245))
            for ox, oy, col in (
                (44, 42, (255, 118, 148, 240)), (84, 26, (98, 194, 246, 240)),
                (244, 26, (255, 198, 72, 240)), (282, 46, (124, 212, 136, 240)),
                (118, 74, (255, 128, 158, 240)), (210, 74, (112, 198, 246, 240)),
            ):
                d.ellipse((ox - 7, oy - 4, ox + 7, oy + 4), fill=col)
        elif bed_id == "matcha_tatami":
            d.ellipse((12, 14, W - 12, H - 4), fill=(154, 192, 122, 250), outline=(86, 122, 66, 255), width=4)
            d.ellipse((30, 24, W - 30, H - 12), fill=(208, 230, 178, 248), outline=(122, 158, 96, 225), width=2)
            for sx in range(58, W - 58, 26):
                d.line([(sx, 28), (sx, H - 16)], fill=(152, 186, 120, 150), width=2)
        elif bed_id == "keyboard_cushion":
            d.rounded_rectangle((10, 14, W - 10, H - 4), radius=16, fill=(58, 66, 86, 252), outline=(168, 182, 206, 230), width=3)
            for kx in range(24, W - 46, 36):
                d.rounded_rectangle((kx, 24, kx + 28, 46), radius=5, fill=(240, 244, 250, 248), outline=(156, 168, 188, 255), width=2)
            d.rounded_rectangle((66, 54, W - 66, H - 12), radius=6, fill=(255, 192, 114, 250), outline=(196, 132, 62, 255), width=2)
        elif bed_id == "star_cloud":
            for cx, cy, rx, ry in ((66, 52, 54, 30), (164, 46, 104, 36), (262, 52, 54, 30)):
                d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(206, 228, 255, 250), outline=(128, 166, 222, 255), width=4)
            d.ellipse((58, 34, W - 58, H - 12), fill=(236, 246, 255, 250))
            for sx, sy in ((46, 52), (282, 52), (104, 70), (224, 70)):
                d.polygon([(sx, sy - 8), (sx + 3, sy - 2), (sx + 8, sy), (sx + 3, sy + 2), (sx, sy + 8), (sx - 3, sy + 2), (sx - 8, sy), (sx - 3, sy - 2)], fill=(255, 210, 74, 255))
        elif bed_id == "lucky_mat":
            d.rounded_rectangle((14, 14, W - 14, H - 4), radius=20, fill=(204, 56, 60, 250), outline=(246, 202, 78, 255), width=5)
            d.rounded_rectangle((28, 24, W - 28, H - 14), radius=14, fill=(224, 76, 78, 248), outline=(255, 226, 132, 225), width=2)
            for cx, cy in ((20, H - 10), (W - 20, H - 10)):
                d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), fill=(250, 206, 76, 255), outline=(176, 118, 24, 255), width=2)
        else:
            d.ellipse((20, 18, W - 20, H - 6), fill=(242, 228, 208, 245))
        out = im.resize((W // 2, H // 2), _RES.LANCZOS)
        self._cache[ckey] = out
        return out

    def _build_blush_sprite(self) -> 'Image.Image':
        cached = self._cache.get("fx:blush")
        if cached is not None:
            return cached
        W, H = 48, 28
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # Soft radial-feathered warm rosy pink glow (never dark/purple)
        d.ellipse((2, 2, W - 2, H - 2), fill=(255, 168, 194, 58))
        d.ellipse((7, 5, W - 7, H - 5), fill=(255, 138, 172, 118))
        d.ellipse((13, 8, W - 13, H - 8), fill=(255, 118, 158, 168))
        d.line([(16, 13), (21, 17)], fill=(255, 224, 234, 155), width=2)
        d.line([(25, 13), (30, 17)], fill=(255, 224, 234, 155), width=2)
        out = im.resize((W // 2, H // 2), _RES.LANCZOS)
        self._cache["fx:blush"] = out
        return out

    def render_bed_on_actor(self, canvas: 'Image.Image', actor: 'Any', bed_id: 'str', duo: 'bool' = False) -> 'tuple[int, int, int, int]':
        """Render cozy bed/cushion strictly above y=203 so the countdown card never clips it."""
        if not bed_id or bed_id not in BED_CATALOG:
            return (0, 0, 0, 0)
        spr = self._build_bed_sprite(bed_id)
        sc = max(0.78, actor.base_scale * (0.84 if duo else 1.0))
        nw = int(spr.width * sc)
        nh = int(spr.height * sc)
        frame = spr if (nw == spr.width and nh == spr.height) else spr.resize((nw, nh), _RES.BILINEAR)
        px = int(actor.x - nw * 0.5)
        bottom_y = min(203, int(actor.y - 4))
        py = bottom_y - nh
        x0, y0 = max(0, px), max(0, py)
        x1, y1 = min(canvas.width, px + nw), min(canvas.height, py + nh)
        if x1 > x0 and y1 > y0:
            canvas.alpha_composite(frame.crop((x0 - px, y0 - py, x1 - px, y1 - py)), (x0, y0))
        return (x0, y0, x1, y1)

    def render_blush_on_actor(self, canvas: 'Image.Image', actor: 'Any', blush_alpha: 'float', breed: 'str') -> 'tuple[int, int]':
        """Render soft animated rosy cheeks aligned to eye anchors and head tilt."""
        if blush_alpha <= 0.03 or actor.pose in ("sleep", "peek"):
            return (0, 0)
        pose = actor.pose
        frame_idx = int(getattr(actor, "_last_frame_idx", 0) or 0)
        frame_name = str(getattr(actor, "_last_frame_name", "") or "")
        anc = _resolve_acc_anchor(breed, pose, frame_idx=frame_idx, frame_name=frame_name)
        eye_cx, _crown_y, eye_y, _neck_y, sc, _show_neck, head_tilt = anc
        prev_pose = getattr(actor, "_prev_pose", None)
        blend = float(getattr(actor, "_pose_blend", 1.0))
        if prev_pose and blend < 0.995:
            p_anc = _resolve_acc_anchor(breed, prev_pose, frame_idx=0, frame_name="")
            eye_cx = p_anc[0] + (eye_cx - p_anc[0]) * blend
            eye_y = p_anc[2] + (eye_y - p_anc[2]) * blend
            sc = p_anc[4] + (sc - p_anc[4]) * blend
            head_tilt = p_anc[6] + (head_tilt - p_anc[6]) * blend
        pose_flip = bool(actor.poses.pose(pose).get("flip_x")) if hasattr(actor, "poses") else False
        flip = pose_flip ^ bool(actor.facing_flip and pose == "play")
        if flip:
            eye_cx = 176.0 - eye_cx
            head_tilt = -head_tilt
        bs = actor.base_scale
        rot = head_tilt + float(actor.tilt_deg)
        eye_wx = actor.x + (eye_cx - 88.0) * bs + actor.look_dx * 0.8
        eye_wy = actor.y + actor.hop_y + (eye_y - 170.0) * bs + actor.look_dy * 0.4
        cheek_dy = 10.5 * sc
        half_dx = 21.0 * sc
        spr = self._build_blush_sprite()
        nw = max(14, int(spr.width * bs * sc * 0.85))
        nh = max(8, int(spr.height * bs * sc * 0.85))
        bspr = spr.resize((nw, nh), _RES.BILINEAR)
        a_scale = max(0.0, min(1.0, float(blush_alpha)))
        if a_scale < 0.98:
            r, g, b, a = bspr.split()
            a = a.point(lambda v: int(v * a_scale))
            bspr = Image.merge("RGBA", (r, g, b, a))
        for sgn in (-1.0, 1.0):
            rx, ry = _rotate_offset(sgn * half_dx, cheek_dy, rot)
            px = int(eye_wx + rx * bs - nw * 0.5)
            py = int(eye_wy + ry * bs - nh * 0.5)
            x0, y0 = max(0, px), max(0, py)
            x1, y1 = min(canvas.width, px + nw), min(canvas.height, py + nh)
            if x1 > x0 and y1 > y0:
                canvas.alpha_composite(bspr.crop((x0 - px, y0 - py, x1 - px, y1 - py)), (x0, y0))
        crx, cry = _rotate_offset(0.0, cheek_dy, rot)
        return (int(eye_wx + crx * bs), int(eye_wy + cry * bs))


# ---------------------------------------------------------------------------
# Interactive desktop toy & mini-game session (laser / snack toss / fish catch)
# ---------------------------------------------------------------------------

class ToySession:
    """State machine for laser chase, feather wand, snack toss, and 20s fish-catch 2.0."""

    def __init__(self) -> 'None':
        self.mode = ""  # "", "laser", "feather", "snack_toss", "fish_catch"
        self.timer = 0.0
        self.laser_pt: 'tuple[float, float]' = (180.0, 150.0)
        self.laser_trail: 'list[tuple[float, float, float]]' = []
        self.laser_hits = 0
        self.laser_hit_cd = 0.0
        # Feather wand spring-pendulum physics
        self.wand_anchor: 'tuple[float, float]' = (180.0, 72.0)
        self.feather_pt: 'tuple[float, float]' = (180.0, 118.0)
        self.feather_vx = 0.0
        self.feather_vy = 0.0
        self.feather_hits = 0
        self.feather_hit_cd = 0.0
        # Clickable [x] close button box and full HUD pill rect on top HUD
        self.hud_box: 'tuple[int, int, int, int]' = (0, 0, 0, 0)
        self.hud_close_box: 'tuple[int, int, int, int]' = (0, 0, 0, 0)
        # Snack toss state
        self.toss_snack_id = ""
        self.toss_x = self.toss_y = self.toss_vx = self.toss_vy = 0.0
        self.toss_t = 0.0
        self.toss_dur = 0.65
        self.toss_start: 'tuple[float, float]' = (60.0, 40.0)
        self.toss_target: 'tuple[float, float]' = (180.0, 140.0)
        # Catch-the-fish 2.0 mini-game state
        self.fish_items: 'list[dict[str, float | str]]' = []
        self.fish_score = 0
        self.fish_combo = 0
        self.fish_best_combo = 0
        self.fish_fever_timer = 0.0
        self.fish_spawn_cd = 0.0
        self.catnip_timer = 0.0
        self._clock = 0.0

    @property
    def active(self) -> 'bool':
        return bool(self.mode) or self.catnip_timer > 0.0

    def start_laser(self, duration: 'float' = 25.0) -> 'None':
        self.stop_all()
        self.mode = "laser"
        self.timer = duration
        self.laser_trail = []
        self.laser_hits = 0
        self.laser_hit_cd = 0.0

    def stop_laser(self) -> 'None':
        if self.mode == "laser":
            self.mode = ""
            self.laser_trail = []
            self.hud_box = (0, 0, 0, 0)
            self.hud_close_box = (0, 0, 0, 0)

    def start_feather(self, duration: 'float' = 25.0) -> 'None':
        self.stop_all()
        self.mode = "feather"
        self.timer = duration
        self.wand_anchor = (180.0, 72.0)
        self.feather_pt = (180.0, 118.0)
        self.feather_vx = 0.0
        self.feather_vy = 0.0
        self.feather_hits = 0
        self.feather_hit_cd = 0.0

    def stop_feather(self) -> 'int':
        hits = self.feather_hits
        if self.mode == "feather":
            self.mode = ""
            self.hud_box = (0, 0, 0, 0)
            self.hud_close_box = (0, 0, 0, 0)
        return hits

    def flick_feather(self) -> 'None':
        """Give the dangling feather a playful flick impulse on left-click."""
        if self.mode == "feather":
            self.feather_vx += random.choice((-180.0, 180.0))
            self.feather_vy -= 120.0

    def start_snack_toss(self, snack_id: 'str', start_x: 'float', start_y: 'float', target_x: 'float', target_y: 'float') -> 'None':
        self.stop_all()
        self.mode = "snack_toss"
        self.toss_snack_id = snack_id
        self.toss_t = 0.0
        self.toss_dur = 0.62
        self.toss_start = (start_x, start_y)
        self.toss_target = (target_x, target_y)
        self.toss_x, self.toss_y = start_x, start_y

    def start_fish_game(self, duration: 'float' = 20.0) -> 'None':
        self.stop_all()
        self.mode = "fish_catch"
        self.timer = duration
        self.fish_items = []
        self.fish_score = 0
        self.fish_combo = 0
        self.fish_best_combo = 0
        self.fish_fever_timer = 0.0
        self.fish_spawn_cd = 0.25

    def stop_fish_game(self) -> 'int':
        score = self.fish_score
        if self.mode == "fish_catch":
            self.mode = ""
            self.fish_items = []
            self.fish_fever_timer = 0.0
            self.hud_box = (0, 0, 0, 0)
            self.hud_close_box = (0, 0, 0, 0)
        return score

    def stop_all(self) -> 'None':
        self.mode = ""
        self.laser_trail = []
        self.fish_items = []
        self.hud_box = (0, 0, 0, 0)
        self.hud_close_box = (0, 0, 0, 0)

    def trigger_catnip(self, duration: 'float' = 7.0) -> 'None':
        self.catnip_timer = max(self.catnip_timer, duration)

    def step(self, dt: 'float', cursor_local: 'tuple[float, float] | None',
             actor: 'Any', win_w: 'int', top_y: 'int' = 8) -> 'list[dict[str, Any]]':
        """Advance active toy/game and return discrete gameplay events."""
        events: 'list[dict[str, Any]]' = []
        self._clock += dt

        if self.catnip_timer > 0.0:
            self.catnip_timer = max(0.0, self.catnip_timer - dt)
            if random.random() < 0.22:
                events.append({"type": "catnip_spark", "x": actor.x, "y": actor.y - 120.0})

        if self.mode == "laser":
            self.timer -= dt
            if cursor_local is not None:
                lx = max(36.0, min(win_w - 36.0, cursor_local[0]))
                ly = max(float(top_y + 36), min(204.0, cursor_local[1]))
                self.laser_pt = (lx, ly)
            self.laser_trail.append((self.laser_pt[0], self.laser_pt[1], 0.32))
            self.laser_trail = [(x, y, ttl - dt) for x, y, ttl in self.laser_trail if ttl - dt > 0.0][-14:]

            # Keep full cat sprite + tail safely inside window bounds (margin=82px)
            goal_x = max(82.0, min(win_w - 82.0, self.laser_pt[0]))
            dx = goal_x - actor.x
            if abs(dx) > 4.0:
                actor.facing_flip = dx < 0
                actor.x += max(-220.0 * dt, min(220.0 * dt, dx * 6.0 * dt))
            actor.target_x = actor.x

            if self.laser_hit_cd > 0.0:
                self.laser_hit_cd = max(0.0, self.laser_hit_cd - dt)
            dist = math.hypot(self.laser_pt[0] - actor.x, self.laser_pt[1] - (actor.y - 68.0))
            if dist < 44.0 and self.laser_hit_cd <= 0.0:
                self.laser_hit_cd = 1.15
                self.laser_hits += 1
                actor.nudge_impulse(tilt_impulse=random.choice((-18.0, 18.0)), squish_impulse=3.2, hop_impulse=-110.0)
                actor.trigger_emote("sparkle", 1.2)
                events.append({"type": "laser_hit", "x": self.laser_pt[0], "y": self.laser_pt[1], "hits": self.laser_hits})

            if self.timer <= 0.0:
                hits = self.laser_hits
                self.stop_laser()
                events.append({"type": "laser_end", "hits": hits})

        elif self.mode == "snack_toss":
            self.toss_t += dt
            u = min(1.0, self.toss_t / max(0.1, self.toss_dur))
            sx, sy = self.toss_start
            tx, ty = self.toss_target
            arc_h = 42.0
            self.toss_x = sx + (tx - sx) * u
            self.toss_y = sy + (ty - sy) * u - arc_h * 4.0 * u * (1.0 - u)
            if u > 0.65 and actor.hop_y >= -1.0:
                actor.hop_vel = -105.0
            if u >= 1.0:
                sid = self.toss_snack_id
                self.mode = ""
                events.append({"type": "snack_caught", "snack_id": sid, "x": tx, "y": ty})

        elif self.mode == "feather":
            self.timer -= dt
            if cursor_local is not None:
                ax = max(32.0, min(win_w - 32.0, cursor_local[0]))
                ay = max(float(top_y + 30), min(176.0, cursor_local[1]))
                self.wand_anchor = (ax, ay)
            # Spring-damped pendulum physics for feathery tip
            tx = self.wand_anchor[0]
            ty = min(198.0, self.wand_anchor[1] + 44.0)
            fx, fy = self.feather_pt
            k_spr, damp = 48.0, 5.2
            self.feather_vx += ((tx - fx) * k_spr - self.feather_vx * damp) * dt
            self.feather_vy += ((ty - fy) * k_spr - self.feather_vy * damp) * dt
            fx = max(24.0, min(win_w - 24.0, fx + self.feather_vx * dt))
            fy = max(float(top_y + 36), min(202.0, fy + self.feather_vy * dt))
            self.feather_pt = (fx, fy)

            goal_x = max(82.0, min(win_w - 82.0, fx))
            dx = goal_x - actor.x
            if abs(dx) > 4.0:
                actor.facing_flip = dx < 0
                actor.x += max(-240.0 * dt, min(240.0 * dt, dx * 7.0 * dt))
            actor.target_x = actor.x

            if self.feather_hit_cd > 0.0:
                self.feather_hit_cd = max(0.0, self.feather_hit_cd - dt)
            dist = math.hypot(fx - actor.x, fy - (actor.y - 96.0))
            if dist < 50.0 and self.feather_hit_cd <= 0.0:
                self.feather_hit_cd = 1.05
                self.feather_hits += 1
                self.feather_vx += random.choice((-160.0, 160.0))
                self.feather_vy -= 85.0
                actor.nudge_impulse(tilt_impulse=random.choice((-20.0, 20.0)), squish_impulse=3.4, hop_impulse=-125.0)
                actor.trigger_emote("sparkle", 1.2)
                events.append({"type": "feather_hit", "x": fx, "y": fy, "hits": self.feather_hits})

            if self.timer <= 0.0:
                hits = self.stop_feather()
                events.append({"type": "feather_end", "hits": hits})

        elif self.mode == "fish_catch":
            self.timer -= dt
            if self.fish_fever_timer > 0.0:
                self.fish_fever_timer = max(0.0, self.fish_fever_timer - dt)
            if cursor_local is not None:
                goal_x = max(82.0, min(win_w - 82.0, cursor_local[0]))
                dx = goal_x - actor.x
                if abs(dx) > 0.5:
                    actor.facing_flip = dx < 0
                    max_step = 1400.0 * dt
                    step_x = max(-max_step, min(max_step, dx * min(1.0, 28.0 * dt)))
                    actor.x += step_x
                    if hasattr(actor, "tilt_deg"):
                        vx = step_x / max(dt, 0.004)
                        actor.tilt_deg = max(-3.5, min(3.5, -vx * 0.0045))
                else:
                    actor.x = goal_x
                actor.target_x = actor.x

            self.fish_spawn_cd -= dt
            if self.fish_spawn_cd <= 0.0:
                in_fever = self.fish_fever_timer > 0.0
                self.fish_spawn_cd = random.uniform(0.28, 0.44) if in_fever else random.uniform(0.55, 0.90)
                r = random.random()
                if in_fever:
                    kind = "gold" if r < 0.72 else "yarn"
                elif r < 0.14:
                    kind = "boot"
                elif r < 0.34:
                    kind = "gold"
                elif r < 0.48:
                    kind = "yarn"
                else:
                    kind = "blue"
                pts = 0 if kind == "boot" else (3 if kind == "gold" else (2 if kind == "yarn" else 1))
                self.fish_items.append({
                    "x": random.uniform(84.0, win_w - 84.0),
                    "y": float(top_y + 34),
                    "vy": random.uniform(110.0, 150.0) if in_fever else random.uniform(95.0, 138.0),
                    "kind": kind,
                    "pts": float(pts),
                })

            remaining = []
            for item in self.fish_items:
                item["y"] = float(item["y"]) + float(item["vy"]) * dt
                ix, iy = float(item["x"]), float(item["y"])
                if abs(ix - actor.x) < 42.0 and (actor.y - 118.0) <= iy <= (actor.y - 8.0):
                    kind = str(item["kind"])
                    if kind == "boot":
                        self.fish_combo = 0
                        actor.trigger_emote("sweat", 1.2)
                        events.append({"type": "boot_hit", "x": ix, "y": iy})
                    else:
                        self.fish_combo += 1
                        if self.fish_combo > self.fish_best_combo:
                            self.fish_best_combo = self.fish_combo
                        mult = 3 if self.fish_combo >= 8 else (2 if self.fish_combo >= 4 else 1)
                        pts = int(item["pts"]) * mult
                        self.fish_score += pts
                        fever_start = False
                        if self.fish_combo == 5 and self.fish_fever_timer <= 0.0:
                            self.fish_fever_timer = 4.0
                            fever_start = True
                        actor.nudge_impulse(tilt_impulse=0.0, squish_impulse=2.2, hop_impulse=-55.0)
                        events.append({
                            "type": "fish_caught", "x": ix, "y": iy, "pts": pts,
                            "kind": kind, "combo": self.fish_combo, "mult": mult, "fever_start": fever_start,
                        })
                    continue
                if iy < 208.0:
                    remaining.append(item)
            self.fish_items = remaining

            if self.timer <= 0.0:
                best_c = self.fish_best_combo
                score = self.stop_fish_game()
                events.append({"type": "fish_end", "score": score, "best_combo": best_c})

        return events

    def _draw_top_hud(self, d: 'ImageDraw.ImageDraw', text: 'str', font_hud: 'Any',
                      border_rgb: 'tuple[int, int, int]', top_y: 'int' = 8,
                      cursor_local: 'tuple[float, float] | None' = None,
                      pulse_glow: 'bool' = False) -> 'None':
        """Draw crisp top HUD pill with clickable [x] exit button (zero tofu glyphs)."""
        x1, y1, x2, y2 = 76, int(top_y), 284, int(top_y) + 26
        self.hud_box = (x1, y1, x2, y2)
        if pulse_glow:
            pulse = 0.5 + 0.5 * math.sin(self._clock * 10.0)
            ga = int(105 + 110 * pulse)
            d.rounded_rectangle((x1 - 3, y1 - 3, x2 + 3, y2 + 3), radius=16, outline=(255, 224, 92, ga), width=3)
        d.rounded_rectangle((x1, y1, x2, y2), radius=13, fill=(32, 36, 48, 228), outline=(border_rgb[0], border_rgb[1], border_rgb[2], 235), width=2)
        d.text(((x1 + x2 - 24) // 2, (y1 + y2) // 2), text, fill=(255, 248, 226, 255), font=font_hud, anchor="mm")
        # Clickable close button on right end of HUD pill
        cx1, cy1, cx2, cy2 = x2 - 23, y1 + 3, x2 - 3, y2 - 3
        self.hud_close_box = (cx1 - 6, cy1 - 6, cx2 + 6, cy2 + 6)
        hovered = (
            cursor_local is not None
            and self.hud_close_box[0] <= cursor_local[0] <= self.hud_close_box[2]
            and self.hud_close_box[1] <= cursor_local[1] <= self.hud_close_box[3]
        )
        if hovered:
            d.ellipse((cx1, cy1, cx2, cy2), fill=(246, 98, 98, 255), outline=(255, 255, 255, 230), width=1)
        else:
            d.ellipse((cx1, cy1, cx2, cy2), fill=(218, 78, 78, 235))
        mx, my = (cx1 + cx2) // 2, (cy1 + cy2) // 2
        d.line([(mx - 4, my - 4), (mx + 4, my + 4)], fill=(255, 255, 255, 255), width=2)
        d.line([(mx + 4, my - 4), (mx - 4, my + 4)], fill=(255, 255, 255, 255), width=2)

    def render_to(self, canvas: 'Image.Image', font_hud: 'Any',
                  top_y: 'int' = 8, cursor_local: 'tuple[float, float] | None' = None) -> 'None':
        d = ImageDraw.Draw(canvas, "RGBA")
        self.hud_box = (0, 0, 0, 0)
        self.hud_close_box = (0, 0, 0, 0)

        if self.mode == "laser":
            hud = "激光笔 · 扑中 %d" % self.laser_hits
            self._draw_top_hud(d, hud, font_hud, (255, 110, 118), top_y=top_y, cursor_local=cursor_local)
            for x, y, ttl in self.laser_trail:
                frac = max(0.0, min(1.0, ttl / 0.32))
                r = 2.5 + 3.5 * frac
                d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 62, 74, int(165 * frac)))
            lx, ly = self.laser_pt
            pulse = 1.0 + 0.25 * math.sin(self._clock * 18.0)
            d.ellipse((lx - 9 * pulse, ly - 9 * pulse, lx + 9 * pulse, ly + 9 * pulse), fill=(255, 62, 74, 92))
            d.ellipse((lx - 4.5, ly - 4.5, lx + 4.5, ly + 4.5), fill=(255, 232, 236, 255), outline=(255, 42, 58, 255), width=2)

        elif self.mode == "snack_toss":
            spec = SNACK_CATALOG.get(self.toss_snack_id, SNACK_CATALOG["dried_fish"])
            col = spec["color"]
            x, y = self.toss_x, self.toss_y
            d.ellipse((x - 10, y - 6, x + 10, y + 6), fill=(col[0], col[1], col[2], 255), outline=(90, 56, 36, 220), width=2)
            d.polygon([(x - 9, y), (x - 17, y - 6), (x - 17, y + 6)], fill=(col[0], col[1], col[2], 255))
            d.ellipse((x + 2, y - 3, x + 6, y + 1), fill=(255, 255, 255, 240))

        elif self.mode == "feather":
            hud = "羽毛棒 · 扑中 %d" % self.feather_hits
            self._draw_top_hud(d, hud, font_hud, (148, 224, 178), top_y=top_y, cursor_local=cursor_local)
            ax, ay = self.wand_anchor
            fx, fy = self.feather_pt
            # Wand stick + swinging string
            d.line([(ax + 26, ay - 22), (ax, ay)], fill=(196, 142, 88, 255), width=4)
            d.line([(ax, ay), (fx, fy)], fill=(255, 240, 220, 235), width=2)
            # Tiny golden bell at anchor
            d.ellipse((ax - 4, ay - 4, ax + 4, ay + 4), fill=(255, 212, 74, 255), outline=(176, 122, 24, 255), width=1)
            # Colorful feathers cluster
            for ang_off, fc in ((-18, (255, 118, 152, 245)), (0, (98, 216, 186, 245)), (18, (255, 206, 86, 245))):
                rad = math.radians(ang_off + 90)
                ex = fx + math.cos(rad) * 16.0
                ey = fy + math.sin(rad) * 16.0
                d.line([(fx, fy), (ex, ey)], fill=fc, width=6)
            d.ellipse((fx - 4, fy - 4, fx + 4, fy + 4), fill=(255, 248, 240, 255))

        elif self.mode == "fish_catch":
            in_fever = self.fish_fever_timer > 0.0
            hud = "狂热 %d · %ds" % (self.fish_score, max(0, int(math.ceil(self.timer)))) if in_fever else "得分 %d · %ds" % (self.fish_score, max(0, int(math.ceil(self.timer))))
            border_c = (255, 214, 72) if in_fever else (255, 206, 98)
            self._draw_top_hud(d, hud, font_hud, border_c, top_y=top_y, cursor_local=cursor_local, pulse_glow=in_fever)
            for item in self.fish_items:
                ix, iy = float(item["x"]), float(item["y"])
                kind = str(item["kind"])
                if kind == "yarn":
                    d.ellipse((ix - 9, iy - 9, ix + 9, iy + 9), fill=(255, 128, 168, 255), outline=(176, 62, 98, 255), width=2)
                    d.arc((ix - 7, iy - 5, ix + 7, iy + 5), 0, 180, fill=(255, 232, 240, 200), width=2)
                elif kind == "boot":
                    # High-contrast old leather boot silhouette with cream outline, cuff & sole
                    ol = (246, 232, 208, 245)
                    d.rounded_rectangle((ix - 9, iy - 11, ix + 3, iy + 7), radius=3, fill=(154, 108, 72, 255), outline=ol, width=2)
                    d.rounded_rectangle((ix - 9, iy + 1, ix + 13, iy + 9), radius=4, fill=(172, 124, 84, 255), outline=ol, width=2)
                    d.rectangle((ix - 9, iy + 6, ix + 13, iy + 10), fill=(76, 52, 38, 255), outline=ol, width=1)
                    d.line([(ix - 5, iy - 7), (ix + 1, iy - 7)], fill=(255, 236, 198, 235), width=2)
                    d.line([(ix + 1, iy - 3), (ix + 4, iy - 1)], fill=(255, 236, 198, 235), width=2)
                    d.line([(ix + 2, iy + 1), (ix + 6, iy + 2)], fill=(255, 236, 198, 235), width=2)
                else:
                    fc = (255, 198, 56, 255) if kind == "gold" else (78, 194, 246, 255)
                    d.ellipse((ix - 10, iy - 6, ix + 9, iy + 6), fill=fc, outline=(72, 52, 36, 180), width=1)
                    d.polygon([(ix - 9, iy), (ix - 17, iy - 6), (ix - 17, iy + 6)], fill=fc)
                    d.ellipse((ix + 2, iy - 3, ix + 6, iy + 1), fill=(255, 255, 255, 255))
