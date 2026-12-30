"""Native Win32 Per-Pixel Alpha desktop pet & off-work countdown companion.

Features:
- Per-pixel alpha Win32 layered window (WS_EX_NOACTIVATE) with zero colored halos
  and zero keyboard focus stealing.
- Active window top-edge docking (works for both floating and maximized windows
  such as Antigravity/VS Code/Chrome) with Per-Monitor DPI Awareness v2.
- 3 curated visual themes (cream, dark, matcha) + 3 card modes (full, mini, hidden),
  rendered with 2x supersampling and per-second caching.
- Lifelike multi-pose cow cat + optional ginger partner cat with duo mini-theater,
  petting, feeding dried fish, toy play, 6-tier affection leveling, Pomodoro focus
  timer, hydration/eye-care reminders, and Windows startup toggle.
"""

import argparse
import copy
import csv
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import sys
import tempfile
import time
import traceback
from typing import Any

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"

if IS_WINDOWS:
    import winreg
else:
    winreg = None  # type: ignore[assignment]

import offwork_cat_custom as cat_custom
import offwork_cat_life as cat_life

try:
    from dataclasses import dataclass
except ImportError:  # Python 3.6 fallback; stdlib dataclasses requires 3.7+
    def dataclass(cls=None, *, frozen=False):
        def wrap(c):
            names = [name for name, _ in c.__annotations__.items()]
            defaults = {name: c.__dict__[name] for name in names if name in c.__dict__}

            def __init__(self, *args, **kwargs):
                if len(args) > len(names):
                    raise TypeError("too many positional arguments")
                values = dict(zip(names, args))
                for name in names[len(args):]:
                    if name in kwargs:
                        if name in values:
                            raise TypeError("multiple values for " + name)
                        values[name] = kwargs.pop(name)
                    elif name in defaults:
                        values[name] = defaults[name]
                    else:
                        raise TypeError("missing required argument: " + name)
                if kwargs:
                    raise TypeError("unexpected keyword argument: " + next(iter(kwargs)))
                for name in names:
                    object.__setattr__(self, name, values[name])

            def __repr__(self):
                body = ", ".join("%s=%r" % (n, getattr(self, n)) for n in names)
                return "%s(%s)" % (c.__name__, body)

            def __eq__(self, other):
                if other.__class__ is not c:
                    return NotImplemented
                return tuple(getattr(self, n) for n in names) == tuple(getattr(other, n) for n in names)

            c.__init__ = __init__
            c.__repr__ = __repr__
            c.__eq__ = __eq__
            if frozen:
                c.__hash__ = lambda self: hash(tuple(getattr(self, n) for n in names))

                def __setattr__(self, name, value):
                    raise AttributeError("cannot assign to field %r" % (name,))

                def __delattr__(self, name):
                    raise AttributeError("cannot delete field %r" % (name,))

                c.__setattr__ = __setattr__
                c.__delattr__ = __delattr__
            else:
                c.__hash__ = None
            return c

        return wrap if cls is None else wrap(cls)


from PIL import Image, ImageDraw, ImageFont

# Pillow >= 9.1 exposes resampling enums on Image.Resampling; Pillow 8.x (max for 3.6) only has Image.LANCZOS etc.
_RES = getattr(Image, "Resampling", Image)
_TRANSPOSE = getattr(Image, "Transpose", Image)


# Frozen PyInstaller builds keep config/records next to the exe on Windows,
# or inside Application Support on macOS (.app bundles may be read-only).
if getattr(sys, "frozen", False):
    _exe_dir = Path(sys.executable).resolve().parent
    if IS_MACOS:
        BASE_DIR = Path.home() / "Library" / "Application Support" / "OffWorkCat"
        BASE_DIR.mkdir(parents=True, exist_ok=True)
    else:
        BASE_DIR = _exe_dir
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", _exe_dir))
else:
    BASE_DIR = Path(__file__).resolve().parent
    BUNDLE_DIR = BASE_DIR
CONFIG_PATH = BASE_DIR / "offwork_cat_config.json"
RECORDS_PATH = BASE_DIR / "offwork_cat_records.json"
ASSETS_DIR = BUNDLE_DIR / "assets"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_REG_NAME = "OffWorkCatPet"
MAC_LAUNCH_AGENT_LABEL = "com.hzmhello.offworkcat"

# Win32 constants
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
GWL_STYLE = -16

WM_DESTROY = 0x0002
WM_ENDSESSION = 0x0016
WM_CANCELMODE = 0x001F
WM_KEYDOWN = 0x0100
VK_ESCAPE = 0x1B
WM_TIMER = 0x0113
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_MOUSEMOVE = 0x0200
WM_RBUTTONUP = 0x0205
WM_MBUTTONUP = 0x0208
WM_CAPTURECHANGED = 0x0215
WM_MOUSEACTIVATE = 0x0021
MA_NOACTIVATE = 3
CS_DBLCLKS = 0x0008

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010

MF_STRING = 0x0000
MF_POPUP = 0x0010
MF_SEPARATOR = 0x0800
TPM_RETURNCMD = 0x0100
TPM_RIGHTBUTTON = 0x0002

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SPI_GETWORKAREA = 0x0030
DWMWA_EXTENDED_FRAME_BOUNDS = 9
MONITOR_DEFAULTTONEAREST = 2

# Context menu command IDs
CMD_TOGGLE_DOCK = 1001
CMD_FEED_FISH = 1002
CMD_PLAY_TOY = 1003
CMD_TOGGLE_POMO = 1004
CMD_TOGGLE_WATER = 1005
CMD_TOGGLE_PARTNER = 1006
CMD_TOGGLE_PIN = 1007
CMD_TOGGLE_AUTOSTART = 1008
CMD_SETTINGS = 1009
CMD_EXIT = 1010
CMD_TOGGLE_CARD = 1011
CMD_CLOCK_OUT = 1012
CMD_OPEN_RECORDS = 1013
CMD_UNDO_CLOCK_OUT = 1014
CMD_OPEN_CUSTOMIZE = 1015
CMD_TOGGLE_DND = 1016
CMD_POMO_PAUSE = 1017
CMD_CAT_HOUSE = 1018
CMD_TOGGLE_LASER = 1019
CMD_START_FISH_GAME = 1020
CMD_TOGGLE_HOVER_BAR = 1021
CMD_EXPEDITION = 1022
CMD_TOGGLE_FEATHER = 1023
CMD_TRIGGER_QUIZ = 1024
CMD_MOOD_BASE = 2000
CMD_THEME_BASE = 2100
CMD_CARD_BASE = 2200
CMD_BREED_BASE = 2300
CMD_PARTNER_BREED_BASE = 2400

# 13 cat poses (order matches the pose submenu; "auto" is prepended in menus)
POSE_KEYS = ("sit", "loaf", "lie", "sleep", "play", "fishing", "peek", "stretch", "groom", "curious",
             "litter", "eat", "knead")
# Poses whose sprite is a multi-frame animation: pose key -> frame file names.
POSE_SPRITE_FILES = {"litter": ("litter1", "litter2")}
POSE_LABELS = {
    "sit": "乖乖坐好",
    "loaf": "揣手趴着",
    "lie": "懒洋洋躺着",
    "sleep": "蜷着睡觉",
    "play": "玩毛线球",
    "fishing": "钓小鱼干",
    "peek": "趴窗边偷看",
    "stretch": "伸个大懒腰",
    "groom": "舔毛洗脸",
    "curious": "歪头好奇",
    "litter": "猫砂盆拉屎埋砂",
    "eat": "吃猫粮",
    "knead": "踩奶",
}
MOOD_KEYS = ("auto",) + POSE_KEYS
REST_MOODS = POSE_KEYS

# 4 selectable cat breeds, sprites live in assets/breeds/<key>/<pose>.png
BREED_KEYS = ("cow", "orange", "tabby", "calico")
BREED_LABELS = {
    "cow": "奶牛猫",
    "orange": "橘猫",
    "tabby": "狸花猫",
    "calico": "三花猫",
}
DEFAULT_PHRASE_COUNT = 20
MAX_PHRASE_COUNT = 50
THEME_KEYS = ("cream", "dark", "matcha")
CARD_STYLE_KEYS = ("full", "mini", "hidden")
AFFECTION_THRESHOLDS = (0, 10, 30, 60, 100, 200)
CONFIG_VERSION = 2
PROMPT_KEYS = frozenset({
    "before_work", "working_early", "working_mid", "working_soon",
    "lunch_break", "afternoon_tea", "off_work", "overtime_care",
    "overtime_unclocked", "monday_boost", "friday_joy", "weekend_rest",
})
HEALTH_CATEGORIES = ("water", "eye", "move", "stretch")
HEALTH_PHRASE_KEYS = {
    "water": "health_water",
    "eye": "health_eye",
    "move": "health_move",
    "stretch": "health_stretch",
}


@dataclass(frozen=True)
class ThemePalette:
    """Visual color palette for countdown card and speech bubbles."""

    shadow: 'tuple[int, int, int, int]'
    card_bg: 'tuple[int, int, int, int]'
    card_border: 'tuple[int, int, int, int]'
    card_inner_hi: 'tuple[int, int, int, int]'
    tile_shadow: 'tuple[int, int, int, int]'
    tile_bg: 'tuple[int, int, int, int]'
    tile_border: 'tuple[int, int, int, int]'
    tile_split: 'tuple[int, int, int, int]'
    digit_fg: 'tuple[int, int, int, int]'
    colon_fg: 'tuple[int, int, int, int]'
    bar_bg: 'tuple[int, int, int, int]'
    bar_grad_start: 'tuple[int, int, int]'
    bar_grad_end: 'tuple[int, int, int]'
    pct_fg: 'tuple[int, int, int, int]'
    prompt_fg: 'tuple[int, int, int, int]'
    meta_fg: 'tuple[int, int, int, int]'
    badge_bg: 'tuple[int, int, int, int]'
    badge_fg: 'tuple[int, int, int, int]'
    bubble_bg: 'tuple[int, int, int, int]'
    bubble_border: 'tuple[int, int, int, int]'
    bubble_fg: 'tuple[int, int, int, int]'


THEMES: 'dict[str, ThemePalette]' = {
    "cream": ThemePalette(
        shadow=(55, 36, 20, 26),
        card_bg=(255, 252, 247, 244),
        card_border=(240, 208, 172, 255),
        card_inner_hi=(255, 255, 255, 195),
        tile_shadow=(232, 208, 182, 110),
        tile_bg=(255, 244, 230, 255),
        tile_border=(244, 214, 180, 255),
        tile_split=(242, 220, 196, 150),
        digit_fg=(78, 48, 30, 255),
        colon_fg=(255, 148, 66, 235),
        bar_bg=(243, 230, 214, 255),
        bar_grad_start=(255, 188, 112),
        bar_grad_end=(255, 122, 82),
        pct_fg=(166, 118, 82, 255),
        prompt_fg=(206, 108, 34, 255),
        meta_fg=(146, 110, 82, 255),
        badge_bg=(255, 238, 218, 255),
        badge_fg=(186, 98, 38, 255),
        bubble_bg=(255, 253, 250, 246),
        bubble_border=(240, 196, 152, 255),
        bubble_fg=(94, 58, 34, 255),
    ),
    "dark": ThemePalette(
        shadow=(0, 0, 0, 68),
        card_bg=(28, 31, 42, 242),
        card_border=(76, 84, 112, 255),
        card_inner_hi=(255, 255, 255, 26),
        tile_shadow=(12, 14, 20, 140),
        tile_bg=(40, 45, 60, 255),
        tile_border=(68, 76, 102, 255),
        tile_split=(24, 27, 38, 160),
        digit_fg=(242, 245, 255, 255),
        colon_fg=(255, 174, 92, 240),
        bar_bg=(48, 53, 70, 255),
        bar_grad_start=(255, 192, 104),
        bar_grad_end=(255, 118, 134),
        pct_fg=(168, 178, 206, 255),
        prompt_fg=(255, 194, 122, 255),
        meta_fg=(160, 170, 198, 255),
        badge_bg=(50, 56, 76, 255),
        badge_fg=(255, 198, 132, 255),
        bubble_bg=(34, 38, 52, 246),
        bubble_border=(94, 104, 138, 255),
        bubble_fg=(240, 244, 255, 255),
    ),
    "matcha": ThemePalette(
        shadow=(24, 56, 36, 26),
        card_bg=(245, 252, 246, 244),
        card_border=(178, 220, 188, 255),
        card_inner_hi=(255, 255, 255, 200),
        tile_shadow=(184, 218, 192, 110),
        tile_bg=(232, 247, 235, 255),
        tile_border=(182, 222, 192, 255),
        tile_split=(194, 228, 202, 160),
        digit_fg=(34, 72, 50, 255),
        colon_fg=(72, 176, 114, 235),
        bar_bg=(218, 238, 222, 255),
        bar_grad_start=(132, 214, 146),
        bar_grad_end=(52, 168, 118),
        pct_fg=(82, 136, 100, 255),
        prompt_fg=(48, 132, 82, 255),
        meta_fg=(88, 132, 102, 255),
        badge_bg=(222, 244, 226, 255),
        badge_fg=(42, 122, 74, 255),
        bubble_bg=(248, 254, 249, 246),
        bubble_border=(168, 214, 180, 255),
        bubble_fg=(38, 78, 54, 255),
    ),
}


DEFAULT_CONFIG: 'dict[str, Any]' = {
    "config_version": CONFIG_VERSION,
    "work_start": "09:00",
    "work_end": "18:00",
    "window_x": 1100,
    "window_y": 620,
    "always_on_top": True,
    "dock_to_window": True,
    "dock_offset_right": 150,
    "card_style": "hidden",
    "last_visible_card_style": "full",
    "offwork_reminders_min": [30, 15, 5],
    "theme": "cream",
    "hide_in_fullscreen": True,
    "opacity": 0.96,
    "partner_enabled": False,
    "cat_breed": "cow",
    "partner_breed": "auto",
    "mood_mode": "auto",
    "prompt_interval_sec": 16,
    "water_reminder_min": 45,
    "water_reminder_last_min": 45,
    "health_reminders": {
        "water": True,
        "eye": True,
        "move": True,
        "stretch": True,
    },
    "pomodoro_min": 25,
    "pomo_break_min": 5,
    "pomo_long_break_min": 15,
    "pomo_long_break_every": 4,
    "overtime_grace_min": 5,
    "overtime_nudge_min": 30,
    "autostart": False,
    "fps": 30,
    "affection": 0,
    "pet_state": {
        "satiety": 78.0,
        "mood": 80.0,
        "energy": 82.0,
        "last_ts": 0.0,
    },
    "fed_today_date": "",
    "fed_today_count": 0,
    "first_run_done": False,
    "affection_daily": {"date": "", "pet": 0, "play": 0},
    "idle_away_sec": 600,
    "customization": {
        "enabled": True,
        "active_persona": "default",
        "hot_reload": True,
        "strict": False,
        "no_repeat_window": 2,
        "migrated": False,
        "max_prompt_units": 36,
        "max_bubble_units": 72,
    },
    "schedule": {
        "workdays": [0, 1, 2, 3, 4],
        "holidays": [],
        "makeup_workdays": [],
        "lunch_window": ["11:30", "13:30"],
        "tea_window": ["14:30", "16:00"],
    },
    "quiet": {
        "dnd": False,
        "dnd_windows": [],
        "suppress_during_pomodoro": True,
        "suppress_when_screen_shared": True,
    },
    "ui_text": {
        "app_title": "灵魂喵伴",
        "clock_out": "打卡下班",
        "clock_out_done": "已打卡 ({time}) · 更新",
        "undo_clock_out": "撤销今日打卡",
        "records_menu": "加班与打卡记录...",
        "clock_out_btn": "打卡下班",
        "clock_out_btn_late": "加班中 · 打卡下班",
        "clock_out_btn_done": "已打卡 {time}",
        "records_btn": "记录",
        "records_btn_late": "加班 {n}天",
        "dock_on": "✓ 自动趴在工作窗口上",
        "dock_off": "自动趴在工作窗口上",
        "feed_fish": "喂一条小鱼干 (+{delta} 亲密度)",
        "play_toy": "用逗猫棒陪玩 (+{delta} 亲密度)",
        "pomo_start": "开启 {min} 分钟专注番茄钟",
        "pomo_stop": "停止当前番茄钟",
        "pomo_pause": "暂停番茄钟",
        "pomo_resume": "继续番茄钟",
        "pomo_skip_break": "跳过休息",
        "water_on": "✓ 喝水/护眼定时提醒 ({water_min}分)",
        "water_off": "喝水/护眼定时提醒 ({water_min}分)",
        "dnd_on": "✓ 免打扰模式",
        "dnd_off": "免打扰模式",
        "customize_menu": "猫咪与语句...",
        "pose_menu": "换姿态",
        "breed_menu": "换猫猫",
        "breeds": {
            "cow": "奶牛猫",
            "orange": "橘猫",
            "tabby": "狸花猫",
            "calico": "三花猫"
        },
        "partner_on": "送走小伙伴",
        "partner_off": "给小猫找个小伙伴",
        "theme_menu": "外观主题",
        "themes": {
            "cream": "奶油拿铁 (浅色治愈)",
            "dark": "星夜暗黑 (适配深色IDE)",
            "matcha": "青柠抹茶 (清新护眼)"
        },
        "card_toggle_show": "显示倒计时卡片 (中键快捷)",
        "card_toggle_hide": "隐藏倒计时卡片 (中键快捷)",
        "card_menu": "倒计时样式",
        "card_styles": {
            "full": "完整翻页卡片",
            "mini": "极简迷你胶囊",
            "hidden": "隐藏卡片 (仅看小猫)"
        },
        "mood_menu": "小猫姿态",
        "moods": {
            "auto": "自动切换",
            "sit": "乖乖坐好",
            "loaf": "揣手趴着",
            "lie": "懒洋洋躺着",
            "sleep": "蜷着睡觉",
            "play": "玩毛线球",
            "fishing": "钓小鱼干",
            "peek": "趴窗边偷看",
            "stretch": "伸个大懒腰",
            "groom": "舔毛洗脸",
            "curious": "歪头好奇",
            "litter": "猫砂盆拉屎埋砂",
            "eat": "吃猫粮",
            "knead": "踩奶"
        },
        "pin_on": "✓ 窗口置顶",
        "pin_off": "窗口置顶",
        "autostart_on": "✓ 开机自动启动",
        "autostart_off": "开机自动启动",
        "settings": "上下班与设置...",
        "close": "退出",
        "settings_title": "上下班与设置",
        "label_start": "上班时间 (HH:MM):",
        "label_end": "下班时间 (HH:MM):",
        "label_water": "喝水提醒间隔(分, 0关闭):",
        "label_pomo": "番茄钟时长(分钟):",
        "label_long_break": "番茄钟长休息时长(分钟):",
        "label_long_every": "每几轮番茄钟长休息(0关闭):",
        "label_health": "健康提醒类别:",
        "health_water": "喝水",
        "health_eye": "护眼",
        "health_move": "起身活动",
        "health_stretch": "肩颈拉伸",
        "label_grace": "准点宽限阈值(分钟):",
        "label_opacity": "透明度 (0.5-1.0):",
        "label_prompt": "卡片提示间隔(秒):",
        "label_milestones": "下班里程碑(分钟, 逗号分隔):",
        "label_nudge": "加班提醒间隔(分, 0关闭):",
        "label_break": "番茄钟休息时长(分钟):",
        "btn_save": "保存",
        "btn_cancel": "取消",
        "status_before": "距离开工",
        "status_working": "距下班",
        "status_soon": "即将解放",
        "status_off": "已下班",
        "status_pending": "待打卡",
        "status_overtime": "加班中",
        "status_clocked": "已打卡",
        "status_pomo": "专注中",
        "status_break": "休息中",
        "status_rest": "休息日",
        "records_title": "下班打卡与加班记录",
        "records_summary_tpl": "本月未按时下班 {month_late} 天 · 累计加班 {month_ot} · 按时 {month_ontime} 天 · 提前 {month_early} 天 · 连续按时 {streak} 天",
        "records_total_tpl": "历史累计未按时 {total_late} 天 · 总加班 {total_ot} · 当前宽限阈值 {grace} 分钟",
        "col_date": "日期",
        "col_planned": "计划下班",
        "col_actual": "实际打卡",
        "col_overtime": "加班时长",
        "col_status": "状态",
        "col_note": "备注",
        "rec_status_early": "提前下班",
        "rec_status_on_time": "按时下班",
        "rec_status_overtime": "未按时(加班)",
        "rec_status_unclocked_overtime": "未打卡(加班)",
        "btn_clock_now": "立即打卡下班",
        "btn_edit_rec": "补录/编辑",
        "btn_del_rec": "删除记录",
        "btn_export_csv": "导出 CSV",
        "btn_close": "关闭",
        "edit_rec_title": "补录 / 编辑打卡记录",
        "edit_label_date": "日期 (YYYY-MM-DD):",
        "edit_label_time": "下班时间 (HH:MM):",
        "edit_label_note": "备注 (可选):",
        "export_ok": "已导出 {count} 条记录到:\n{path}",
        "confirm_delete": "确认删除 {date} 的记录吗？",
        "levels": [
            "Lv.1 害羞小猫",
            "Lv.2 混熟啦",
            "Lv.3 黏人精",
            "Lv.4 桌面监工",
            "Lv.5 贴贴霸主",
            "Lv.6 灵魂猫伴"
        ]
    },
    "prompts": {
        "before_work": [
            "{greeting}！{cat}陪你开启元气一天",
            "先喝杯热咖啡醒醒神吧",
            "深呼吸，今天的 Bug 一定绕道走",
            "伸个大懒腰，准备温柔开工",
            "小猫已就位，今天也要顺顺利利",
            "开工前先吃点东西垫垫肚子呀"
        ],
        "working_early": [
            "摸鱼时刻，偷偷喘口气吧",
            "喝杯咖啡，精神瞬间满格",
            "认真工作的你超帅，小猫在看哦",
            "记得喝口水，别让嘴唇干啦",
            "先攻克最难的一件事，后面就轻松啦",
            "悄悄给你加个猫猫 Buff",
            "保持节奏，不慌不忙最稳妥",
            "键盘敲得真好听，像小猫踩奶",
            "适当放空 10 秒，灵感马上来",
            "小猫趴在窗沿帮你盯梢呢"
        ],
        "lunch_break": [
            "干饭时间到！中午吃点好吃的",
            "天大地大，午饭最大，快去干饭",
            "吃饱饱再小眯一会儿，下午更精神",
            "小猫也在等午间小鱼干呢",
            "别边看屏幕边吃饭呀，歇一歇",
            "午休时刻，让大脑彻底放个假",
            "今日份能量补给进行中...",
            "小猫揣好手，陪你一起午休"
        ],
        "afternoon_tea": [
            "下午茶时间到（{time}），喝杯咖啡或奶茶续命",
            "犯困警告！站起来倒杯水走两步",
            "下午茶时间，奖励自己一颗小零食",
            "摸鱼时刻，和小猫一起发呆 30 秒",
            "困意退散！小猫给你拍拍脸醒神",
            "喝口温水，眨眨眼缓解眼疲劳",
            "下午进度过半啦，胜利正在逼近",
            "打个哈欠不丢人，小猫每天睡 16 小时"
        ],
        "working_mid": [
            "休息一下，眺望远方 20 秒吧",
            "伸个懒腰，拯救一下颈椎和肩膀",
            "坐姿检查：别驼背，小猫在看你哦",
            "喝口水吧，身体需要小小补水",
            "摸鱼也是生产力的一部分，喘口气",
            "慢慢来比较快，别把自己逼太紧",
            "看看窗口上的小猫，心情值 +10",
            "今天已经完成好多事啦，真厉害",
            "活动一下手腕和手指，放松片刻",
            "小猫决定给你颁一朵小红花"
        ],
        "working_soon": [
            "即将解放！下班倒计时最后冲刺",
            "胜利就在眼前，准备收尾保存啦",
            "记得 commit 代码和保存文档哦",
            "小猫已经在帮你收拾书包啦",
            "最后一点点时间，马上就能快乐飞奔",
            "想好今晚吃什么大餐了吗？",
            "倒数时刻！自由的气息越来越近",
            "收工在即，今天也是满分的你"
        ],
        "off_work": [
            "下班快乐！今天真的辛苦啦",
            "自由时间到，快去享受生活吧",
            "和小猫一起躺平，烦恼统统清空",
            "关掉焦虑，今晚只负责开心",
            "奖励自己一顿好吃的，你值得！",
            "工作留给明天，现在属于你自己"
        ],
        "overtime_care": [
            "这么晚还在忙呀，小猫心疼你...",
            "记得保存好进度，早点回家休息哦",
            "夜晚太伤眼，记得调柔和一点屏幕",
            "再忙也要吃口热乎的，别饿着自己"
        ],
        "overtime_unclocked": [
            "已过下班点啦，记得点「打卡下班」再休息哦",
            "加班辛苦了！忙完手头这一段就打卡回家吧",
            "小猫在等你打卡下班呢，别熬太晚啦"
        ],
        "monday_boost": [
            "周一慢慢热身，不用一上来就拉满",
            "周一综合症退散！小猫蹭蹭给你充能",
            "喝杯双倍浓缩，温柔度过星期一",
            "熬过周一上午，这一周就赢了一半"
        ],
        "friday_joy": [
            "今天是周五！空气里都是周末的味道",
            "周五冲刺中，周末自由近在咫尺！",
            "坚持住，下班就是快乐双休日啦",
            "周五摸鱼合法化，小猫批准通过！"
        ],
        "weekend_rest": [
            "今天休息，不用倒计时。{cat}也趴窗台晒太阳。",
            "休息日不打卡，好好睡个懒觉吧。",
            "周末快乐，{user}。今天想一起做点什么？",
            "不用上班的日子，{cat}批准你多躺一会儿。"
        ]
    },
    "interactions": {
        "single_click": [
            "喵呜~ 摸摸头好舒服呀",
            "呼噜呼噜... 我一直在陪你工作哦",
            "再忙也要记得站起来伸伸懒腰",
            "蹭蹭你的手心，继续加油呀！",
            "喵~ 被你发现我在窗口偷看啦",
            "嗯？是要给我小鱼干了吗？",
            "你点我一下，我开心一整天！",
            "乖乖当你的专属桌面监工~",
            "今天的代码一定一把编译通过！",
            "呜哇，手感软乎乎的吧~",
            "小猫对你发射一枚治愈电波！",
            "嘘，别告诉老板我们在偷偷摸鱼",
            "耳朵动了一下，收到你的信号啦",
            "累了就多点点我，我随时都在",
            "喵呜，要不要顺便喝一口水呀？",
            "你认真工作的样子超级迷人，喵~",
            "今天也辛苦啦，要不要靠着我歇一会儿？",
            "你敲键盘的样子，我偷偷看了好久喵",
            "深呼吸一下，把烦恼都呼出去吧",
            "不管今天多忙，我都乖乖陪着你"
        ],
        "fast_click": [
            "别戳啦，痒痒的喵哈哈哈！",
            "手速好快！要被你揉成猫饼啦~",
            "救命呀，小猫被疯狂吸猫啦！",
            "呼噜引擎超频运转中... 嗡嗡嗡！",
            "再点我就要翻肚皮求饶啦，喵~"
        ],
        "feed_fish": [
            "哇！香喷喷的小鱼干！嚼嚼嚼~",
            "最喜欢你啦！小鱼干能量满格！",
            "咔嚓咔嚓，今天也是幸福的小猫~",
            "吃饱啦，继续精神百倍陪你搬砖！"
        ],
        "feed_full": [
            "看了一眼，转身走了。不饿。",
            "闻了闻，把小鱼干拨到一边。"
        ],
        "play_toy": [
            "嘿呀！抓到逗猫棒啦，我超厉害吧！",
            "扑腾扑腾~ 和你玩耍最开心啦！",
            "喵哈哈，逗猫棒别跑，看我的猫猫拳！",
            "活动一下筋骨，小猫活力值拉满！"
        ],
        "pet_head": [
            "被摸头了……呼噜呼噜。",
            "眯起眼睛，往手心里蹭了蹭。",
            "耳朵抖了一下，表示很受用。",
            "再摸一会儿，就一会儿。"
        ],
        "pet_body": [
            "顺着背摸下去，尾巴慢慢翘起来。",
            "拱了拱背，换了个更舒服的姿势。",
            "喉咙里发出低低的呼噜声。"
        ],
        "pet_tail": [
            "尾巴甩了一下，回头看你。",
            "别碰尾巴……算了，这次原谅你。",
            "耳朵转向你，尾巴尖轻轻勾了一下。"
        ],
        "pet_paw": [
            "软乎乎的小山竹，给你握一下爪！",
            "击掌成功！今天一起加油喵~",
            "轻轻缩了一下小爪子，害羞啦。"
        ],
        "level_up": "叮咚！亲密度升级啦：{level}~",
        "water_reminder": [
            "叮~ 已经过去一阵子啦，喝口水润润喉吧",
            "护眼小助手上线：看看窗外 20 秒，眨眨眼~",
            "小猫提醒你：起来走两步，别一直坐着哦",
            "喝水时间到！干了这杯温水，继续元气满满",
            "肩膀放松往下沉，深呼吸三次吧，喵~",
            "眼睛辛苦啦，闭目养神 15 秒钟再继续~"
        ],
        "health_water": [
            "叮~ 已经过去一阵子啦，喝口水润润喉吧",
            "喝水时间到！干了这杯温水，继续元气满满",
            "{cat}把水杯推到你手边：该喝水啦。"
        ],
        "health_eye": [
            "护眼小助手上线：看看窗外 20 秒，眨眨眼~",
            "眼睛辛苦啦，闭目养神 15 秒钟再继续~",
            "远眺一下，让眼睛歇一会儿吧。"
        ],
        "health_move": [
            "小猫提醒你：起来走两步，别一直坐着哦",
            "坐久了，站起来活动活动，顺便看看窗外。"
        ],
        "health_stretch": [
            "肩膀放松往下沉，深呼吸三次吧，喵~",
            "伸个懒腰，转转脖子，把肩膀松开。"
        ],
        "pomo_start": "番茄钟启动！专注 {min} 分钟，小猫陪你冲！",
        "pomo_done": "叮叮！专注完成啦！快休息 {break_min} 分钟奖励自己吧~",
        "pomo_long_break": "连续专注 {rounds} 轮啦，这次休息 {break_min} 分钟，好好放松一下~",
        "pomo_break_done": "休息结束啦，准备好再开始下一轮吧~",
        "pomo_stop": "已结束本次番茄钟，随时可以重新开始哦",
        "remind_30": "还有 {min} 分钟就下班啦，{user}。可以开始收尾今天的工作喽",
        "remind_15": "还有 {min} 分钟就解放啦，{user}，记得保存文档和提交代码哦~",
        "remind_5": "最后 {min} 分钟倒计时！！{cat}已经帮你收拾好书包啦！",
        "remind_0": "下班时间到啦！！{user}今天辛苦了，快去享受自由时光吧~",
        "offwork_milestone": [
            "还有 {min} 分钟就下班啦，{user}。先保存一下？",
            "{cat}提醒：距离下班还有 {min} 分钟。"
        ],
        "clock_out_early": "提前打卡下班 ({time})！好好享受自由时光~",
        "clock_out_on_time": "准点打卡下班 ({time})！今天超棒，快去休息吧~",
        "clock_out_overtime": "已打卡下班 ({time})，今日加班 {overtime} 已记入小本本，快去好好休息！",
        "clock_out_updated": "已更新今日打卡时间为 {time}（{status}）。",
        "clock_out_reset": "已撤销今日打卡记录。",
        "overtime_nudge": [
            "已经加班 {overtime} 啦，别忘了点「打卡下班」早点回家哦~"
        ],
        "idle_nudge": [
            "工作好久啦，看看我喘口气嘛~",
            "悄悄蹭你一下，记得喝口水哦，喵",
            "小猫伸了个懒腰，你也放松一下肩膀吧"
        ],
        "duo_theater": [
            "{cat}：{user} 写代码好认真呀 | {partner}：嘘，别打扰 TA~",
            "{partner}：待会儿下班吃啥？ | {cat}：双份小鱼干！",
            "两只小猫并排贴贴，给你发送双倍好运~",
            "{cat}：我钓到一条大鱼！ | {partner}：分我一半喵~",
            "{partner}：有点困了... | {cat}：靠着我一起打个盹吧",
            "双猫巡逻队报告：一切顺利，准备迎接下班！",
            "两只小猫开始互相拍爪爪玩闹啦，喵哈哈~",
            "{cat}：提醒 {user} 喝水啦！ | {partner}：收到，正在卖萌提醒~"
        ],
        "partner_join": "{partner} 来报到！两只小猫一起陪你上班啦~",
        "partner_leave": "{partner} 先回猫窝睡午觉啦，下次再约~",
        "return_greet": [
            "你回来啦。{cat}一直在这儿。",
            "刚刚去哪了？……我才没有在等。",
            "{user}，欢迎回来。"
        ],
        "wake_up": [
            "……吵醒了。",
            "耳朵动了一下，睁眼看了你一眼。",
            "打了个哈欠，勉强原谅你。"
        ],
        "dnd_on": "免打扰开启。{cat}先去睡了，有事再叫我。",
        "dnd_off": "免打扰结束，{cat}回来了。",
        "hungry_nudge": [
            "肚皮轻轻咕噜了一声，盯着小鱼干看你呢。",
            "悄悄把空碗往前推了一点点，喵呜。",
            "有点饿啦，要不要投喂一条小鱼干？"
        ],
        "sleepy_yawn": [
            "打了个大大哈欠，眼皮开始打架啦。",
            "伸个懒腰，准备蜷成一团小猫饼眯会儿。",
            "有点困困的，陪你静静打个盹~"
        ],
        "dock_disabled_hint": "已切换为自由摆放，右键可重新趴回窗口~"
    },
}


LEGACY_TEXT_FIXES: 'dict[str, str]' = {
    "喂一条小鱼干 (+3 亲密度)": "喂一条小鱼干 (+{delta} 亲密度)",
    "用逗猫棒陪玩 (+2 亲密度)": "用逗猫棒陪玩 (+{delta} 亲密度)",
    "开启 25 分钟专注番茄钟": "开启 {min} 分钟专注番茄钟",
    "✓ 喝水/护眼定时提醒 (45分)": "✓ 喝水/护眼定时提醒 ({water_min}分)",
    "喝水/护眼定时提醒 (45分)": "喝水/护眼定时提醒 ({water_min}分)",
    "早安！小猫陪你开启元气一天": "{greeting}！{cat}陪你开启元气一天",
    "早起打工人最棒，先吃口早饭呀": "开工前先吃点东西垫垫肚子呀",
    "下午三点啦，喝杯咖啡或奶茶续命": "下午茶时间到（{time}），喝杯咖啡或奶茶续命",
    "嗝~ 肚肚圆滚滚啦，再吃要减肥喵！": "看了一眼，转身走了。不饿。",
    "今天吃了好多小鱼干，超满足的~": "闻了闻，把小鱼干拨到一边。",
    "喵哈哈，毛线球别跑，看我的猫猫拳！": "喵哈哈，逗猫棒别跑，看我的猫猫拳！",
    "叮叮！专注完成啦！快休息 5 分钟奖励自己吧~": "叮叮！专注完成啦！快休息 {break_min} 分钟奖励自己吧~",
    "主人~ 还有 30 分钟就下班啦！可以开始收尾今天的工作喽": "还有 {min} 分钟就下班啦，{user}。可以开始收尾今天的工作喽",
    "主人注意！还有 15 分钟就解放啦，记得保存文档和提交代码哦~": "还有 {min} 分钟就解放啦，{user}，记得保存文档和提交代码哦~",
    "最后 5 分钟倒计时！！小猫已经帮主人收拾好书包啦！": "最后 {min} 分钟倒计时！！{cat}已经帮你收拾好书包啦！",
    "下班时间到啦！！主人今天辛苦了，快去享受自由时光吧~": "下班时间到啦！！{user}今天辛苦了，快去享受自由时光吧~",
    "橘猫：他写代码好认真呀 | 奶牛：嘘，别打扰他~": "{cat}：{user} 写代码好认真呀 | {partner}：嘘，别打扰 TA~",
    "奶牛：待会儿下班吃啥？ | 橘猫：双份小鱼干！": "{partner}：待会儿下班吃啥？ | {cat}：双份小鱼干！",
    "橘猫：我钓到一条大鱼！ | 奶牛：分我一半喵~": "{cat}：我钓到一条大鱼！ | {partner}：分我一半喵~",
    "奶牛：有点困了... | 橘猫：靠着我一起打个盹吧": "{partner}：有点困了... | {cat}：靠着我一起打个盹吧",
    "橘猫：提醒他喝水啦！ | 奶牛：收到，正在卖萌提醒~": "{cat}：提醒 {user} 喝水啦！ | {partner}：收到，正在卖萌提醒~",
    "暖橘小伙伴来报到！两只小猫一起陪你上班啦~": "{partner} 来报到！两只小猫一起陪你上班啦~",
    "暖橘小伙伴先回猫窝睡午觉啦，下次再约~": "{partner} 先回猫窝睡午觉啦，下次再约~",
}


# ---------------------------------------------------------------------------
# Countdown, Affection, Autostart & Config
# ---------------------------------------------------------------------------


def parse_hhmm(value: 'str') -> 'tuple[int, int]':
    if not isinstance(value, str):
        raise ValueError(f"时间格式无效，请使用 HH:MM：{value!r}")
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"时间格式无效，请使用 HH:MM：{value!r}")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        raise ValueError(f"时间格式无效，请使用 HH:MM：{value!r}")
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"时间超出范围（00:00-23:59）：{value!r}")
    return hour, minute


def format_duration(total_seconds: 'int') -> 'str':
    total_seconds = max(0, int(total_seconds))
    hours, rem = divmod(total_seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def get_affection_level_index(points: 'int') -> 'int':
    idx = 0
    for i, threshold in enumerate(AFFECTION_THRESHOLDS):
        if points >= threshold:
            idx = i
    return idx


def set_macos_autostart(enabled: 'bool') -> 'bool':
    """Register or remove a LaunchAgent plist for login autostart on macOS."""
    try:
        plist_dir = Path.home() / "Library" / "LaunchAgents"
        plist_path = plist_dir / f"{MAC_LAUNCH_AGENT_LABEL}.plist"
        if not enabled:
            if plist_path.exists():
                plist_path.unlink()
            return True
        plist_dir.mkdir(parents=True, exist_ok=True)
        if getattr(sys, "frozen", False):
            args = [str(Path(sys.executable).resolve())]
        else:
            root_dir = Path(__file__).resolve().parent
            mac_entry = root_dir / "macos" / "offwork_cat_mac.py"
            if not mac_entry.exists():
                mac_entry = root_dir / "offwork_cat_mac.py"
            entry = mac_entry if mac_entry.exists() else Path(__file__).resolve()
            # Keep sys.executable unresolved so virtualenv Python symlinks are preserved
            args = [str(sys.executable), str(entry)]
        import plistlib
        payload = {
            "Label": MAC_LAUNCH_AGENT_LABEL,
            "ProgramArguments": args,
            "RunAtLoad": True,
            "KeepAlive": False,
        }
        with open(plist_path, "wb") as fh:
            plistlib.dump(payload, fh)
        return True
    except OSError:
        return False


def set_windows_autostart(enabled: 'bool') -> 'bool':
    if IS_MACOS:
        return set_macos_autostart(enabled)
    if not IS_WINDOWS or winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{Path(sys.executable).resolve()}"'
                else:
                    py_exe = Path(sys.executable)
                    pyw = py_exe.with_name("pythonw.exe")
                    runner = pyw if pyw.exists() else py_exe
                    cmd = f'"{runner}" "{Path(__file__).resolve()}"'
                winreg.SetValueEx(key, RUN_REG_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, RUN_REG_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def format_overtime_hm(minutes: 'int') -> 'str':
    mins = max(0, int(minutes))
    hours, rem = divmod(mins, 60)
    if hours > 0 and rem > 0:
        return f"{hours}小时{rem}分"
    if hours > 0:
        return f"{hours}小时"
    return f"{rem}分钟"


def get_shift_window(now: 'datetime', work_start: 'str', work_end: 'str') -> 'tuple[str, datetime, datetime, bool]':
    sh, sm = parse_hhmm(work_start)
    eh, em = parse_hhmm(work_end)
    start_today = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
    end_today = now.replace(hour=eh, minute=em, second=0, microsecond=0)

    if end_today > start_today:
        return now.strftime("%Y-%m-%d"), start_today, end_today, now >= end_today

    if now >= start_today:
        return now.strftime("%Y-%m-%d"), start_today, end_today + timedelta(days=1), False
    if now < end_today:
        prev_start = start_today - timedelta(days=1)
        return prev_start.strftime("%Y-%m-%d"), prev_start, end_today, False
    if (now - end_today).total_seconds() <= 6 * 3600:
        prev_start = start_today - timedelta(days=1)
        return prev_start.strftime("%Y-%m-%d"), prev_start, end_today, True
    return now.strftime("%Y-%m-%d"), start_today, end_today + timedelta(days=1), False


def is_workday(now: 'datetime', schedule: 'dict[str, Any] | None' = None) -> 'bool':
    sched = schedule if isinstance(schedule, dict) else {}
    date_key = now.strftime("%Y-%m-%d")
    makeup = sched.get("makeup_workdays") or []
    holidays = sched.get("holidays") or []
    if date_key in makeup:
        return True
    if date_key in holidays:
        return False
    workdays = sched.get("workdays")
    if not isinstance(workdays, list) or not workdays:
        workdays = [0, 1, 2, 3, 4]
    return now.weekday() in workdays


@dataclass
class CountdownState:
    phase: 'str'
    prompt_bucket: 'str'
    remaining_seconds: 'int'
    progress_ratio: 'float'
    display_time: 'str'
    overtime_seconds: 'int' = 0
    shift_date: 'str' = ""
    is_workday: 'bool' = True


class CountdownEngine:
    @staticmethod
    def compute(now: 'datetime', work_start: 'str', work_end: 'str',
                schedule: 'dict[str, Any] | None' = None) -> 'CountdownState':
        shift_date, shift_start, shift_end, is_overtime = get_shift_window(now, work_start, work_end)
        # Evaluate workday against shift_start so cross-midnight shifts respect the day they started
        if schedule is not None and not is_workday(shift_start, schedule):
            return CountdownState(
                "rest_day", "weekend_rest", 0, 0.0, "00:00:00",
                overtime_seconds=0, shift_date=now.strftime("%Y-%m-%d"), is_workday=False,
            )

        if is_overtime:
            overtime_sec = max(0, int((now - shift_end).total_seconds()))
            bucket = "overtime_care" if (now.hour >= 20 or overtime_sec >= 7200) else "off_work"
            return CountdownState("off_work", bucket, 0, 1.0, "00:00:00", overtime_seconds=overtime_sec, shift_date=shift_date)

        if now < shift_start:
            rem = int((shift_start - now).total_seconds())
            return CountdownState("before_work", "before_work", rem, 0.0, format_duration(rem), overtime_seconds=0, shift_date=shift_date)

        total = max(1.0, (shift_end - shift_start).total_seconds())
        elapsed = (now - shift_start).total_seconds()
        rem = max(0, int((shift_end - now).total_seconds()))
        ratio = max(0.0, min(1.0, elapsed / total))

        if rem <= 1800:
            phase = bucket = "working_soon"
        elif ratio < 0.45:
            phase = bucket = "working_early"
        else:
            phase = bucket = "working_mid"

        sched = schedule if isinstance(schedule, dict) else {}
        lunch_win = sched.get("lunch_window") or ["11:30", "13:30"]
        tea_win = sched.get("tea_window") or ["14:30", "16:00"]
        hhmm = now.strftime("%H:%M")
        if phase != "working_soon":
            if cat_custom.in_time_range(hhmm, lunch_win[0], lunch_win[1]):
                bucket = "lunch_break"
            elif cat_custom.in_time_range(hhmm, tea_win[0], tea_win[1]):
                bucket = "afternoon_tea"

        return CountdownState(phase, bucket, rem, ratio, format_duration(rem), overtime_seconds=0, shift_date=shift_date)


class OffWorkReminderTracker:
    def __init__(self) -> 'None':
        self._date_key = ""
        self._fired: 'set[int]' = set()
        self._prev_phase: 'str | None' = None
        self._prev_rem: 'int | None' = None

    def check(self, date_key: 'str', phase: 'str', remaining_seconds: 'int', milestones_min: 'list[int]') -> 'int | None':
        if date_key != self._date_key:
            self._date_key = date_key
            self._fired.clear()
            self._prev_phase = None
            self._prev_rem = None

        if self._prev_phase is None:
            self._prev_phase = phase
            self._prev_rem = remaining_seconds
            return None

        if self._prev_phase.startswith("working") and phase == "off_work" and 0 not in self._fired:
            self._fired.add(0)
            self._prev_phase = phase
            self._prev_rem = remaining_seconds
            return 0

        if self._prev_phase.startswith("working") and phase.startswith("working") and self._prev_rem is not None:
            for m in sorted(milestones_min):
                if m > 0 and m not in self._fired and self._prev_rem > m * 60 >= remaining_seconds:
                    self._fired.add(m)
                    self._prev_phase = phase
                    self._prev_rem = remaining_seconds
                    return m

        self._prev_phase = phase
        self._prev_rem = remaining_seconds
        return None


class ConfigManager:
    def __init__(self, path: 'Path' = CONFIG_PATH) -> 'None':
        self.path = path
        self.load_error = ""
        self.recovery_mode = False
        self.legacy_fixed = 0
        self.warnings: 'list[str]' = []
        self.last_save_ok = True
        self.data: 'dict[str, Any]' = self._load()

    def _deep_merge(self, base: 'dict[str, Any]', override: 'dict[str, Any]') -> 'dict[str, Any]':
        merged = copy.deepcopy(base)
        for key, val in override.items():
            if isinstance(val, dict) and isinstance(merged.get(key), dict):
                merged[key] = self._deep_merge(merged[key], val)
            else:
                merged[key] = copy.deepcopy(val)
        return merged

    def _backup_corrupt(self, raw_text: 'str') -> 'None':
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = self.path.with_name(self.path.name + ".bak_corrupt_" + stamp)
            backup.write_text(raw_text, encoding="utf-8")
        except OSError:
            pass

    def _load(self) -> 'dict[str, Any]':
        defaults = copy.deepcopy(DEFAULT_CONFIG)
        if not self.path.exists():
            return self._sanitize(defaults)
        try:
            raw_text = self.path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            self.load_error = f"无法读取配置文件：{exc}"
            self.recovery_mode = True
            return self._sanitize(defaults)
        try:
            raw = json.loads(raw_text)
        except (json.JSONDecodeError, ValueError) as exc:
            self.load_error = f"配置文件 JSON 语法错误：{exc}"
            self.recovery_mode = True
            self._backup_corrupt(raw_text)
            return self._sanitize(defaults)
        if not isinstance(raw, dict):
            self.load_error = "配置文件根节点不是 JSON 对象"
            self.recovery_mode = True
            self._backup_corrupt(raw_text)
            return self._sanitize(defaults)

        merged = self._deep_merge(defaults, raw)
        self.legacy_fixed = cat_custom.apply_legacy_text_fixes(merged, LEGACY_TEXT_FIXES)
        try:
            ver = int(raw.get("config_version", 1))
        except (TypeError, ValueError):
            ver = 1
        if ver < CONFIG_VERSION:
            merged["config_version"] = CONFIG_VERSION
        return self._sanitize(merged)

    def _sanitize(self, data: 'dict[str, Any]') -> 'dict[str, Any]':
        defaults = DEFAULT_CONFIG
        self.warnings = []

        def bad(key: str, reason: str) -> None:
            self.warnings.append(f"{key}: {reason}")

        for key in ("work_start", "work_end"):
            try:
                parse_hhmm(str(data.get(key, "")))
            except (ValueError, TypeError):
                bad(key, "时间格式无效，已恢复默认")
                data[key] = defaults[key]

        ranges = {
            "opacity": (0.5, 1.0, float),
            "prompt_interval_sec": (3, 600, int),
            "water_reminder_min": (0, 360, int),
            "water_reminder_last_min": (0, 360, int),
            "pomodoro_min": (1, 180, int),
            "pomo_break_min": (1, 60, int),
            "pomo_long_break_min": (1, 120, int),
            "pomo_long_break_every": (0, 12, int),
            "overtime_grace_min": (0, 120, int),
            "overtime_nudge_min": (0, 600, int),
            "fps": (10, 30, int),
            "idle_away_sec": (60, 7200, int),
            "window_x": (-16000, 16000, int),
            "window_y": (-16000, 16000, int),
            "dock_offset_right": (0, 4000, int),
            "affection": (0, 1000000, int),
        }
        for key, (lo, hi, typ) in ranges.items():
            val = data.get(key, defaults.get(key))
            try:
                num = typ(val)
                if isinstance(val, bool) or not (lo <= num <= hi):
                    raise ValueError
                data[key] = num
            except (TypeError, ValueError):
                bad(key, f"取值需在 {lo}–{hi}，已恢复默认")
                data[key] = defaults.get(key)

        for key in ("always_on_top", "dock_to_window", "hide_in_fullscreen",
                    "partner_enabled", "autostart", "first_run_done"):
            if not isinstance(data.get(key), bool):
                bad(key, "应为 true/false，已恢复默认")
                data[key] = defaults[key]

        if data.get("card_style") not in CARD_STYLE_KEYS:
            data["card_style"] = defaults["card_style"]
        if data.get("last_visible_card_style") not in CARD_STYLE_KEYS:
            data["last_visible_card_style"] = defaults["last_visible_card_style"]
        if data.get("theme") not in THEME_KEYS:
            data["theme"] = defaults["theme"]
        if data.get("mood_mode") not in MOOD_KEYS:
            data["mood_mode"] = defaults["mood_mode"]
        if data.get("cat_breed") not in BREED_KEYS:
            data["cat_breed"] = defaults["cat_breed"]
        pb = data.get("partner_breed", "auto")
        if pb != "auto" and pb not in BREED_KEYS:
            data["partner_breed"] = "auto"
        ps = data.get("pet_state")
        if not isinstance(ps, dict):
            data["pet_state"] = copy.deepcopy(defaults["pet_state"])
        else:
            for k, lo, hi, dv in (
                ("satiety", 20.0, 100.0, 78.0),
                ("mood", 35.0, 100.0, 80.0),
                ("energy", 25.0, 100.0, 82.0),
            ):
                try:
                    val = float(ps.get(k, dv))
                    if math.isnan(val) or math.isinf(val):
                        val = dv
                    ps[k] = max(lo, min(hi, val))
                except (TypeError, ValueError):
                    ps[k] = dv
            try:
                lts = float(ps.get("last_ts", 0.0))
                if math.isnan(lts) or math.isinf(lts):
                    lts = 0.0
                ps["last_ts"] = max(0.0, lts)
            except (TypeError, ValueError):
                ps["last_ts"] = 0.0

        rem = data.get("offwork_reminders_min")
        if not isinstance(rem, list) or any(not isinstance(x, int) or isinstance(x, bool) or x < 0 or x > 600 for x in rem):
            data["offwork_reminders_min"] = list(defaults["offwork_reminders_min"])
        else:
            data["offwork_reminders_min"] = sorted(set(rem), reverse=True)

        for section in ("ui_text", "prompts", "interactions", "customization", "schedule", "quiet"):
            if not isinstance(data.get(section), dict):
                data[section] = copy.deepcopy(defaults[section])
        health = data.get("health_reminders")
        if not isinstance(health, dict):
            data["health_reminders"] = copy.deepcopy(defaults["health_reminders"])
        else:
            for hkey in ("water", "eye", "move", "stretch"):
                if not isinstance(health.get(hkey), bool):
                    health[hkey] = bool(defaults["health_reminders"][hkey])
        for ui_key, ui_val in defaults["ui_text"].items():
            data["ui_text"].setdefault(ui_key, copy.deepcopy(ui_val))
        for sub in ("moods", "breeds"):
            cur_sub = data["ui_text"].get(sub)
            if not isinstance(cur_sub, dict):
                data["ui_text"][sub] = copy.deepcopy(defaults["ui_text"][sub])
            else:
                for sub_key, sub_val in defaults["ui_text"][sub].items():
                    cur_sub.setdefault(sub_key, sub_val)
        if not isinstance(data.get("ui_text", {}).get("levels"), list) or len(data["ui_text"]["levels"]) != 6:
            data["ui_text"]["levels"] = list(defaults["ui_text"]["levels"])

        sched = data.get("schedule", {})
        workdays = sched.get("workdays")
        if not isinstance(workdays, list) or any(not isinstance(x, int) or isinstance(x, bool) or x < 0 or x > 6 for x in workdays):
            sched["workdays"] = list(defaults["schedule"]["workdays"])
        for key in ("holidays", "makeup_workdays"):
            if not isinstance(sched.get(key), list):
                sched[key] = []
        for key in ("lunch_window", "tea_window"):
            val = sched.get(key)
            ok = isinstance(val, list) and len(val) == 2
            if ok:
                try:
                    parse_hhmm(val[0])
                    parse_hhmm(val[1])
                except (ValueError, TypeError):
                    ok = False
            if not ok:
                sched[key] = list(defaults["schedule"][key])

        quiet = data.get("quiet", {})
        if not isinstance(quiet.get("dnd"), bool):
            quiet["dnd"] = False
        if not isinstance(quiet.get("dnd_windows"), list):
            quiet["dnd_windows"] = []
        else:
            valid_windows = []
            for win in quiet["dnd_windows"]:
                if isinstance(win, list) and len(win) == 2:
                    try:
                        parse_hhmm(win[0])
                        parse_hhmm(win[1])
                        valid_windows.append(win)
                    except (ValueError, TypeError):
                        pass
            quiet["dnd_windows"] = valid_windows

        custom = data.get("customization", {})
        active_pid = custom.get("active_persona")
        if not isinstance(active_pid, str) or not (active_pid == "default" or re.match(r"^[A-Za-z0-9_-]{1,32}$", active_pid)):
            custom["active_persona"] = "default"
        for key in ("enabled", "hot_reload", "strict", "migrated"):
            if not isinstance(custom.get(key), bool):
                custom[key] = defaults["customization"][key]
        for key, lo, hi in (("no_repeat_window", 0, 10), ("max_prompt_units", 16, 120), ("max_bubble_units", 24, 240)):
            val = custom.get(key)
            if not isinstance(val, int) or isinstance(val, bool) or not (lo <= val <= hi):
                custom[key] = defaults["customization"][key]

        daily = data.get("affection_daily")
        if not isinstance(daily, dict):
            data["affection_daily"] = {"date": "", "pet": 0, "play": 0}
        return data

    def save(self, force: 'bool' = False) -> 'bool':
        if self.recovery_mode and not force:
            self.last_save_ok = False
            return False
        self.data["config_version"] = CONFIG_VERSION
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp), str(self.path))
            self.last_save_ok = True
            return True
        except OSError:
            self.last_save_ok = False
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            return False


LATE_STATUSES = frozenset({"overtime", "unclocked_overtime"})
ON_TIME_STATUSES = frozenset({"early", "on_time"})


class OffWorkRecordStore:
    def __init__(self, path: 'Path' = RECORDS_PATH) -> 'None':
        self.path = path
        self.records: 'dict[str, dict[str, Any]]' = self._load()

    def _backup_corrupt(self, raw_text: 'str') -> 'None':
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = self.path.with_name(self.path.name + ".bak_corrupt_" + stamp)
            backup.write_text(raw_text, encoding="utf-8")
        except OSError:
            pass

    def _load(self) -> 'dict[str, dict[str, Any]]':
        if not self.path.exists():
            return {}
        try:
            raw_text = self.path.read_text(encoding="utf-8-sig")
        except OSError:
            return {}
        try:
            raw = json.loads(raw_text)
        except (json.JSONDecodeError, ValueError):
            self._backup_corrupt(raw_text)
            return {}
        if not isinstance(raw, dict):
            self._backup_corrupt(raw_text)
            return {}
        recs = raw.get("records", {})
        if isinstance(recs, dict):
            return {str(k): dict(v) for k, v in recs.items() if isinstance(v, dict)}
        return {}

    def save(self) -> 'None':
        payload = {"version": 1, "records": dict(sorted(self.records.items()))}
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp), str(self.path))
        except OSError:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass

    @staticmethod
    def classify_clock_out(planned_end: 'datetime', actual_dt: 'datetime', grace_min: 'int') -> 'tuple[str, int]':
        grace_sec = max(0, int(grace_min)) * 60
        diff_sec = (actual_dt - planned_end).total_seconds()
        if diff_sec < 0:
            return "early", 0
        if diff_sec <= grace_sec:
            return "on_time", int(diff_sec // 60)
        return "overtime", max(1, int(round(diff_sec / 60.0)))

    def get_record(self, date_key: 'str') -> 'dict[str, Any] | None':
        rec = self.records.get(date_key)
        return dict(rec) if rec is not None else None

    def is_clocked_out(self, date_key: 'str') -> 'bool':
        rec = self.records.get(date_key)
        return bool(rec and rec.get("clock_out_time"))

    def clock_out(self, now: 'datetime', work_start: 'str', work_end: 'str', grace_min: 'int', note: 'str' = "") -> 'tuple[dict[str, Any], bool]':
        shift_date, _, planned_end, _ = get_shift_window(now, work_start, work_end)
        prev = self.records.get(shift_date)
        was_update = bool(prev and prev.get("clock_out_time"))
        status, overtime_min = self.classify_clock_out(planned_end, now, grace_min)
        kept_note = note if note else (str(prev.get("note", "")) if prev else "")
        time_hhmm = now.strftime("%H:%M")
        rec = {
            "date": shift_date, "work_start": work_start, "work_end": work_end,
            "planned_end_iso": planned_end.strftime("%Y-%m-%dT%H:%M:%S"),
            "grace_min": max(0, int(grace_min)),
            "clock_out_time": time_hhmm, "clock_out_iso": now.strftime("%Y-%m-%dT%H:%M:%S"),
            "last_seen_time": time_hhmm, "last_seen_iso": now.strftime("%Y-%m-%dT%H:%M:%S"),
            "overtime_min": overtime_min, "status": status, "note": kept_note,
        }
        self.records[shift_date] = rec
        self.save()
        return dict(rec), was_update

    def record_unclocked_heartbeat(self, now: 'datetime', work_start: 'str', work_end: 'str',
                                   grace_min: 'int', counted_sec: 'int | None' = None) -> 'dict[str, Any] | None':
        shift_date, _, planned_end, is_overtime = get_shift_window(now, work_start, work_end)
        if not is_overtime:
            return None
        existing = self.records.get(shift_date)
        if existing and existing.get("clock_out_time"):
            return None
        grace_val = max(0, int(grace_min))
        diff_sec = (now - planned_end).total_seconds()
        if diff_sec <= grace_val * 60:
            return None
        overtime_min = max(1, int(round(max(0.0, float(counted_sec)) / 60.0))) if counted_sec is not None else max(1, int(round(diff_sec / 60.0)))
        seen_hhmm = now.strftime("%H:%M")
        if existing and existing.get("status") == "unclocked_overtime" and existing.get("last_seen_time") == seen_hhmm and int(existing.get("overtime_min", 0)) == overtime_min:
            return dict(existing)
        rec = {
            "date": shift_date, "work_start": work_start, "work_end": work_end,
            "planned_end_iso": planned_end.strftime("%Y-%m-%dT%H:%M:%S"),
            "grace_min": grace_val, "clock_out_time": "", "clock_out_iso": "",
            "last_seen_time": seen_hhmm, "last_seen_iso": now.strftime("%Y-%m-%dT%H:%M:%S"),
            "overtime_min": overtime_min, "status": "unclocked_overtime",
            "note": str(existing.get("note", "")) if existing else "",
        }
        self.records[shift_date] = rec
        self.save()
        return dict(rec)

    def upsert_manual_record(self, date_key: 'str', work_start: 'str', work_end: 'str',
                             clock_out_hhmm: 'str', grace_min: 'int', note: 'str' = "") -> 'dict[str, Any]':
        base_day = datetime.strptime(date_key.strip(), "%Y-%m-%d")
        sh, sm = parse_hhmm(work_start)
        eh, em = parse_hhmm(work_end)
        ch, cm = parse_hhmm(clock_out_hhmm)
        shift_start = base_day.replace(hour=sh, minute=sm, second=0, microsecond=0)
        planned_end = base_day.replace(hour=eh, minute=em, second=0, microsecond=0)
        actual_dt = base_day.replace(hour=ch, minute=cm, second=0, microsecond=0)
        if planned_end <= shift_start:
            planned_end += timedelta(days=1)
            if actual_dt < shift_start:
                actual_dt += timedelta(days=1)
        status, overtime_min = self.classify_clock_out(planned_end, actual_dt, grace_min)
        norm_time = f"{ch:02d}:{cm:02d}"
        rec = {
            "date": base_day.strftime("%Y-%m-%d"), "work_start": work_start, "work_end": work_end,
            "planned_end_iso": planned_end.strftime("%Y-%m-%dT%H:%M:%S"),
            "grace_min": max(0, int(grace_min)),
            "clock_out_time": norm_time, "clock_out_iso": actual_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "last_seen_time": norm_time, "last_seen_iso": actual_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "overtime_min": overtime_min, "status": status, "note": note.strip(),
        }
        self.records[rec["date"]] = rec
        self.save()
        return dict(rec)

    def undo_clock_out(self, date_key: 'str') -> 'bool':
        if date_key not in self.records:
            return False
        del self.records[date_key]
        self.save()
        return True

    def delete_record(self, date_key: 'str') -> 'bool':
        if date_key not in self.records:
            return False
        del self.records[date_key]
        self.save()
        return True

    def list_records(self) -> 'list[dict[str, Any]]':
        return [dict(self.records[k]) for k in sorted(self.records.keys(), reverse=True)]

    def summarize(self, ref_date: 'datetime | None' = None, schedule: 'dict[str, Any] | None' = None) -> 'dict[str, int]':
        ref = ref_date or datetime.now()
        month_prefix = ref.strftime("%Y-%m")
        month_late_days = month_overtime_min = month_on_time_days = month_early_days = total_late_days = total_overtime_min = 0
        valid_dates: 'list[datetime]' = []
        for date_key, rec in self.records.items():
            try:
                valid_dates.append(datetime.strptime(date_key, "%Y-%m-%d"))
            except ValueError:
                pass
            status = str(rec.get("status", ""))
            ot = max(0, int(rec.get("overtime_min", 0)))
            if status in LATE_STATUSES:
                total_late_days += 1
                total_overtime_min += ot
                if date_key.startswith(month_prefix):
                    month_late_days += 1
                    month_overtime_min += ot
            elif date_key.startswith(month_prefix):
                if status == "on_time":
                    month_on_time_days += 1
                elif status == "early":
                    month_early_days += 1

        on_time_streak = 0
        if valid_dates:
            earliest = min(valid_dates)
            day = ref.replace(hour=0, minute=0, second=0, microsecond=0)
            today_key = day.strftime("%Y-%m-%d")
            # Skip today if user has not clocked out yet (shift may still be in progress)
            today_rec = self.records.get(today_key)
            if today_rec is None or not today_rec.get("clock_out_time"):
                day -= timedelta(days=1)
            while day >= earliest:
                if is_workday(day, schedule):
                    rec = self.records.get(day.strftime("%Y-%m-%d"))
                    if rec is None or str(rec.get("status", "")) not in ON_TIME_STATUSES:
                        break
                    on_time_streak += 1
                day -= timedelta(days=1)

        return {
            "month_late_days": month_late_days, "month_overtime_min": month_overtime_min,
            "month_on_time_days": month_on_time_days, "month_early_days": month_early_days,
            "total_late_days": total_late_days, "total_overtime_min": total_overtime_min,
            "total_records": len(self.records), "on_time_streak": on_time_streak,
        }

    def export_csv(self, csv_path: 'Path') -> 'int':
        rows = self.list_records()
        fieldnames = ["date", "work_start", "work_end", "clock_out_time", "last_seen_time", "overtime_min", "grace_min", "status", "note"]
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for rec in rows:
                writer.writerow({k: rec.get(k, "") for k in fieldnames})
        return len(rows)


# ---------------------------------------------------------------------------
# Win32 Bindings (64-bit safe + Per-Monitor DPI Aware v2)
# ---------------------------------------------------------------------------


if IS_WINDOWS:
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    kernel32 = ctypes.windll.kernel32
    dwmapi = ctypes.windll.dwmapi

    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    def get_idle_seconds() -> 'float':
        try:
            info = LASTINPUTINFO()
            info.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if not user32.GetLastInputInfo(ctypes.byref(info)):
                return 0.0
            if hasattr(kernel32, "GetTickCount64"):
                kernel32.GetTickCount64.restype = ctypes.c_ulonglong
                tick = int(kernel32.GetTickCount64())
            else:
                kernel32.GetTickCount.restype = wintypes.DWORD
                tick = int(kernel32.GetTickCount())
            elapsed = (tick - int(info.dwTime)) & 0xFFFFFFFF
            # Guard 1-tick skew where dwTime is momentarily ahead of tick
            if elapsed > 0x7FFFFFFF:
                return 0.0
            return max(0.0, elapsed / 1000.0)
        except Exception:
            return 0.0

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON), ("hCursor", wintypes.HICON), ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON),
        ]

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
            ("SourceConstantAlpha", ctypes.c_byte), ("AlphaFormat", ctypes.c_byte),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
            ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
            ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.UpdateLayeredWindow.argtypes = [
        wintypes.HWND, wintypes.HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
        wintypes.HDC, ctypes.POINTER(POINT), wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.LoadCursorW.restype = wintypes.HICON
    user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL
    gdi32.CreateDIBSection.argtypes = [
        wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
    ]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromPoint.argtypes = [POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
    user32.SetTimer.restype = ctypes.c_size_t
    user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
    user32.KillTimer.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.SetCapture.argtypes = [wintypes.HWND]
    user32.SetCapture.restype = wintypes.HWND
    user32.GetCapture.restype = wintypes.HWND
    user32.ReleaseCapture.restype = wintypes.BOOL
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = wintypes.LONG
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.DestroyIcon.restype = wintypes.BOOL
else:
    user32 = gdi32 = kernel32 = dwmapi = None
    LRESULT = ctypes.c_ssize_t
    WNDPROC = None

    def get_idle_seconds() -> 'float':
        return 0.0


# ---------------------------------------------------------------------------
# Active Window Tracker
# ---------------------------------------------------------------------------


IGNORED_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow", "Windows.UI.Core.CoreWindow", "OffWorkCatLayeredClass",
}


@dataclass
class TargetWindowInfo:
    hwnd: 'int'
    left: 'int'
    top: 'int'
    right: 'int'
    bottom: 'int'
    is_fullscreen: 'bool'
    work_area: 'tuple[int, int, int, int]'


class WindowTracker:
    @staticmethod
    def get_work_area() -> 'tuple[int, int, int, int]':
        if not IS_WINDOWS or user32 is None:
            return 0, 0, 1440, 900
        rect = wintypes.RECT()
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            return rect.left, rect.top, rect.right, rect.bottom
        return 0, 0, user32.GetSystemMetrics(SM_CXSCREEN), user32.GetSystemMetrics(SM_CYSCREEN)

    @staticmethod
    def get_monitor_areas(hwnd: 'int') -> 'tuple[tuple[int, int, int, int], tuple[int, int, int, int]]':
        if not IS_WINDOWS or user32 is None:
            wa = WindowTracker.get_work_area()
            return wa, wa
        hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        if hmon:
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                return (
                    (mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right, mi.rcMonitor.bottom),
                    (mi.rcWork.left, mi.rcWork.top, mi.rcWork.right, mi.rcWork.bottom),
                )
        return (0, 0, user32.GetSystemMetrics(SM_CXSCREEN), user32.GetSystemMetrics(SM_CYSCREEN)), WindowTracker.get_work_area()

    @staticmethod
    def get_window_info(hwnd: 'int', own_hwnd: 'int') -> 'TargetWindowInfo | None':
        if not IS_WINDOWS or user32 is None or dwmapi is None:
            return None
        if not hwnd or hwnd == own_hwnd:
            return None
        if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return None
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        if cls_buf.value in IGNORED_CLASSES:
            return None
        rect = wintypes.RECT()
        hr = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect))
        if hr != 0 and not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        if (rect.right - rect.left) < 220 or (rect.bottom - rect.top) < 140:
            return None
        mon, work = WindowTracker.get_monitor_areas(hwnd)
        covers_mon = (
            rect.left <= mon[0] + 2 and rect.top <= mon[1] + 2
            and rect.right >= mon[2] - 2 and rect.bottom >= mon[3] - 2
        )
        # Normal maximized windows on taskbar-less secondary monitors have WS_CAPTION / WS_THICKFRAME
        style = int(user32.GetWindowLongW(hwnd, GWL_STYLE))
        has_window_chrome = bool((style & WS_CAPTION) == WS_CAPTION or (style & WS_THICKFRAME))
        is_full = bool(covers_mon and not has_window_chrome)
        return TargetWindowInfo(hwnd, rect.left, rect.top, rect.right, rect.bottom, is_full, work)

    @staticmethod
    def get_foreground_info(own_hwnd: 'int') -> 'TargetWindowInfo | None':
        if not IS_WINDOWS or user32 is None:
            return None
        return WindowTracker.get_window_info(user32.GetForegroundWindow(), own_hwnd)


# ---------------------------------------------------------------------------
# Pet Actor, Particles & Font Helpers
# ---------------------------------------------------------------------------


@dataclass
class Particle:
    x: 'float'
    y: 'float'
    vx: 'float'
    vy: 'float'
    kind: 'str'
    life: 'float'
    max_life: 'float'
    phase: 'float' = 0.0
    scale: 'float' = 1.0


@dataclass
class EmoteOverlay:
    kind: 'str'
    life: 'float'
    max_life: 'float'
    phase: 'float' = 0.0
    offset_x: 'float' = 46.0
    offset_y: 'float' = -152.0


class PetNeedsState:
    """Gentle anti-anxiety mood/satiety/energy tracker.

    All stats have soft floors and offline decay is capped at 6 hours.
    Never reduces affection or triggers negative/punishment states.
    """

    SATIETY_MIN = 20.0
    MOOD_MIN = 35.0
    ENERGY_MIN = 25.0
    MAX_OFFLINE_SEC = 6.0 * 3600.0

    def __init__(self, satiety: 'float' = 78.0, mood: 'float' = 80.0,
                 energy: 'float' = 82.0, last_ts: 'float' = 0.0) -> 'None':
        self.satiety = max(self.SATIETY_MIN, min(100.0, float(satiety)))
        self.mood = max(self.MOOD_MIN, min(100.0, float(mood)))
        self.energy = max(self.ENERGY_MIN, min(100.0, float(energy)))
        self.last_ts = max(0.0, float(last_ts))

    @classmethod
    def from_dict(cls, data: 'dict[str, Any] | None', now_ts: 'float | None' = None) -> 'PetNeedsState':
        raw = data if isinstance(data, dict) else {}
        st = cls(
            satiety=float(raw.get("satiety", 78.0)),
            mood=float(raw.get("mood", 80.0)),
            energy=float(raw.get("energy", 82.0)),
            last_ts=float(raw.get("last_ts", 0.0) or 0.0),
        )
        now = time.time() if now_ts is None else float(now_ts)
        if st.last_ts > 0.0 and now > st.last_ts:
            elapsed = min(cls.MAX_OFFLINE_SEC, now - st.last_ts)
            st.step(elapsed, is_sleeping=False, phase="working_mid")
        st.last_ts = now
        return st

    def to_dict(self) -> 'dict[str, float]':
        return {
            "satiety": round(self.satiety, 2),
            "mood": round(self.mood, 2),
            "energy": round(self.energy, 2),
            "last_ts": round(self.last_ts, 1),
        }

    def step(self, dt_sec: 'float', is_sleeping: 'bool' = False, phase: 'str' = "") -> 'None':
        if dt_sec <= 0.0:
            return
        hrs = dt_sec / 3600.0
        self.satiety = max(self.SATIETY_MIN, self.satiety - 5.5 * hrs)
        if is_sleeping:
            self.energy = min(100.0, self.energy + 14.0 * hrs)
        else:
            self.energy = max(self.ENERGY_MIN, self.energy - 4.0 * hrs)
        # Mood drifts gently toward a cozy baseline depending on workday phase
        target_mood = 72.0
        if phase in ("working_soon", "off_work", "rest_day"):
            target_mood = 86.0
        elif phase == "overtime":
            target_mood = 66.0
        self.mood += (target_mood - self.mood) * min(1.0, hrs * 0.45)
        self.mood = max(self.MOOD_MIN, min(100.0, self.mood))

    def apply_event(self, event: 'str') -> 'None':
        if event == "feed":
            self.satiety = min(100.0, self.satiety + 28.0)
            self.mood = min(100.0, self.mood + 10.0)
        elif event == "pet":
            self.mood = min(100.0, self.mood + 8.0)
        elif event == "play":
            self.mood = min(100.0, self.mood + 14.0)
            self.energy = max(self.ENERGY_MIN, self.energy - 6.0)
        elif event == "clock_out":
            self.mood = min(100.0, self.mood + 22.0)
        elif event == "pomo_done":
            self.mood = min(100.0, self.mood + 12.0)
            self.energy = max(self.ENERGY_MIN, self.energy - 4.0)
        elif event == "rest_break":
            self.energy = min(100.0, self.energy + 10.0)
            self.mood = min(100.0, self.mood + 6.0)


class CatSpriteBank:
    def __init__(self, prefix: 'str') -> 'None':
        self.sprites: 'dict[str, Image.Image]' = {}
        for pose in POSE_KEYS:
            path = ASSETS_DIR / f"{prefix}_{pose}.png"
            if path.exists():
                self.sprites[pose] = Image.open(path).convert("RGBA")
        if not self.sprites:
            fallback = ASSETS_DIR / f"{prefix}.png"
            self.sprites["sit"] = Image.open(fallback).convert("RGBA") if fallback.exists() else Image.new("RGBA", (100, 120), (0, 0, 0, 0))

    def get(self, pose: 'str') -> 'Image.Image':
        return self.sprites.get(pose) or self.sprites.get("sit") or next(iter(self.sprites.values()))


def _build_soft_shadow(width: 'int' = 120, height: 'int' = 28) -> 'Image.Image':
    """Pre-render a soft elliptical ground-contact ambient shadow once."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = width / 2.0, height / 2.0
    steps = 10
    for i in range(steps, 0, -1):
        frac = i / float(steps)
        rx = (width * 0.48) * frac
        ry = (height * 0.46) * frac
        # Soft quadratic falloff from center to edge
        alpha = int(14 * ((1.0 - frac * 0.72) ** 1.4))
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(36, 26, 20, max(1, alpha)))
    return img


_SOFT_SHADOW_BASE: 'Image.Image | None' = None


class PetActor:
    """Lifelike desktop cat actor with spring physics, pose cross-fade, cursor awareness & micro-behaviors."""

    def __init__(self, prefix: 'str', base_x: 'float', base_y: 'float',
                 pose_book: 'cat_custom.PoseBook | None' = None,
                 persona_dir: 'Path | None' = None, base_scale: 'float' = 1.0,
                 sprite_dir: 'Path | None' = None) -> 'None':
        if pose_book is None:
            pose_book = cat_custom.PoseBook(
                cat_custom.BUILTIN_POSES, cat_custom.BUILTIN_BINDINGS,
                cat_custom.BUILTIN_IDLE_POOLS, [28.0, 48.0], None,
            )
        self.prefix = prefix
        self.poses = pose_book
        self.persona_dir = Path(persona_dir) if persona_dir else None
        self.sprite_dir = Path(sprite_dir) if sprite_dir else None
        self.base_scale = float(base_scale or 1.0)
        self.x = base_x
        self.y = base_y
        self.base_x = base_x
        self.target_x = base_x
        self.pose = "loaf"
        self.pose_timer = random.uniform(28.0, 48.0)
        self.override_pose: 'str | None' = None
        self.override_timer = 0.0
        self.react_timer = 0.0
        self.phase = random.uniform(0.0, math.tau)
        self.squish = 0.0
        self.anim_t = 0.0
        self.pose_anim_t = 0.0
        self._plan: 'list[tuple[str, float]]' = []
        self._plan_total = 0.0
        self._plan_elapsed = 0.0
        self._pool_sig: 'tuple[str, ...]' = ()
        self._img_cache: 'dict[str, Image.Image]' = {}
        self._img_name_cache: 'dict[str, str]' = {}
        self._seq_cache: 'dict[str, list[Path]]' = {}
        self.last_box = (0, 0, 0, 0)
        self.active_emote: 'EmoteOverlay | None' = None
        self.multi_frame_active = False
        self._last_frame_idx = 0
        self._last_frame_name = ""

        # Spring physics & organic motion state
        self.squish_vel = 0.0
        self.tilt_deg = 0.0
        self.tilt_vel = 0.0
        self.hop_y = 0.0
        self.hop_vel = 0.0
        self.facing_flip = False

        # Smooth cross-fade when switching poses
        self._prev_pose: 'str | None' = None
        self._pose_blend = 1.0

        # Lifelike micro-behaviors: ear/body twitch, purr tremor, cursor awareness, idle stroll
        self._twitch_timer = random.uniform(5.0, 12.0)
        self._twitch_active = 0.0
        self._twitch_dir = 1.0
        self.purr_timer = 0.0
        self.look_dx = 0.0
        self.look_dy = 0.0
        self.is_dragged = False
        self.drag_tilt_target = 0.0
        self._stroll_timer = random.uniform(14.0, 26.0)
        self._stroll_offset = 0.0

    def clear_cache(self) -> 'None':
        self._img_cache.clear()
        self._img_name_cache.clear()
        self._seq_cache.clear()

    def trigger_emote(self, kind: 'str', duration: 'float' = 2.1, offset_x: 'float' = 56.0, offset_y: 'float' = -126.0) -> 'None':
        if not kind:
            return
        dur = max(0.4, float(duration))
        self.active_emote = EmoteOverlay(kind=kind, life=dur, max_life=dur, phase=random.uniform(0.0, math.tau), offset_x=offset_x, offset_y=offset_y)

    def _set_pose(self, new_pose: 'str') -> 'None':
        if new_pose != self.pose:
            self._prev_pose = self.pose
            self.pose = new_pose
            self._pose_blend = 0.0
            self.pose_anim_t = 0.0
            # Subtle settle bounce on pose change
            self.squish_vel += 1.5

    def trigger_plan(self, steps: 'list[tuple[str, float]]') -> 'None':
        clean = [(str(p), max(0.05, float(sec))) for p, sec in steps if p]
        if not clean:
            return
        self._plan = clean
        self._plan_total = sum(sec for _, sec in clean)
        self._plan_elapsed = 0.0
        self.override_pose = clean[0][0]
        self.override_timer = self._plan_total
        self.react_timer = min(1.4, max(0.7, clean[0][1]))
        self.squish = max(self.squish, 0.35)
        self.squish_vel = 3.2
        self.hop_vel = -95.0

    def trigger_react(self, duration: 'float' = 1.1, temp_pose: 'str | None' = None, temp_pose_dur: 'float' = 6.0) -> 'None':
        self.react_timer = duration
        self.squish = max(self.squish, 0.35)
        self.squish_vel = 3.2
        self.hop_vel = -88.0
        if temp_pose is not None:
            self._plan = [(temp_pose, max(0.05, float(temp_pose_dur)))]
            self._plan_total = max(0.05, float(temp_pose_dur))
            self._plan_elapsed = 0.0
            self.override_pose = temp_pose
            self.override_timer = self._plan_total

    def nudge_impulse(self, tilt_impulse: 'float' = 0.0, squish_impulse: 'float' = 2.4, hop_impulse: 'float' = -65.0) -> 'None':
        """Apply a physical impulse (e.g., petting, landing, surprised twitch)."""
        self.tilt_vel += tilt_impulse
        self.squish_vel += squish_impulse
        if hop_impulse != 0.0 and self.hop_y >= -2.0:
            self.hop_vel = min(self.hop_vel, hop_impulse)

    def trigger_purr(self, duration: 'float' = 1.6) -> 'None':
        self.purr_timer = max(self.purr_timer, duration)

    def set_cursor_local(self, lx: 'float', ly: 'float', active: 'bool' = True) -> 'None':
        """Feed cursor position in local window coordinates for subtle gaze/lean."""
        if not active or self.pose == "sleep":
            self.look_dx = 0.0
            self.look_dy = 0.0
            return
        dx = lx - self.x
        dy = ly - (self.y - 60.0)
        dist = math.hypot(dx, dy)
        if dist < 210.0:
            weight = max(0.0, 1.0 - dist / 210.0)
            self.look_dx = max(-1.0, min(1.0, dx / 110.0)) * weight
            self.look_dy = max(-1.0, min(1.0, dy / 110.0)) * weight
        else:
            self.look_dx = 0.0
            self.look_dy = 0.0

    def _weighted_pick(self, pool: 'list[dict[str, Any]]') -> 'str':
        if not pool:
            return "sit"
        choices = pool
        if len(pool) > 1:
            others = [p for p in pool if p.get("pose") != self.pose]
            if others:
                choices = others
        total = sum(max(0.1, float(p.get("weight", 1.0))) for p in choices)
        pick = random.uniform(0.0, total)
        acc = 0.0
        for item in choices:
            acc += max(0.1, float(item.get("weight", 1.0)))
            if pick <= acc:
                return str(item.get("pose") or "sit")
        return str(choices[-1].get("pose") or "sit")

    def update(self, dt: 'float', forced_pose: 'str | None',
               idle_pool: 'list[dict[str, Any]] | None' = None,
               idle_switch: 'list[float] | None' = None,
               allow_stroll: 'bool' = False) -> 'None':
        pose_def = self.poses.pose(self.pose)
        speed = float((pose_def.get("breath") or {}).get("speed", 1.35))
        self.phase += dt * speed
        self.anim_t += dt
        self.pose_anim_t += dt

        if self.active_emote is not None:
            self.active_emote.life -= dt
            if self.active_emote.life <= 0.0:
                self.active_emote = None

        # Pose cross-fade progress (~0.18s crisp smooth blend)
        if self._pose_blend < 1.0:
            self._pose_blend = min(1.0, self._pose_blend + dt / 0.18)
            if self._pose_blend >= 1.0:
                self._prev_pose = None

        # Sub-stepped damped harmonic spring for squish (unconditionally stable even at 6 fps / dt=0.1)
        k_sq, d_sq = 155.0, 14.2
        n_sub = max(1, int(math.ceil(dt / 0.033)))
        sdt = dt / float(n_sub)
        for _ in range(n_sub):
            self.squish_vel += (-k_sq * self.squish - d_sq * self.squish_vel) * sdt
            self.squish = max(-0.24, min(0.55, self.squish + self.squish_vel * sdt))

        # Gravity + bounce physics for hop_y (negative = upward)
        if self.hop_y < 0.0 or self.hop_vel < 0.0:
            self.hop_vel += 520.0 * dt
            self.hop_y += self.hop_vel * dt
            if self.hop_y >= 0.0:
                self.hop_y = 0.0
                if abs(self.hop_vel) > 35.0:
                    # Soft landing squash
                    self.squish_vel += min(2.6, abs(self.hop_vel) * 0.018)
                self.hop_vel = 0.0

        # Ensure calm sleeping/loafing/lying cats never tilt toward cursor or twitch
        if self.pose in ("sleep", "loaf", "lie", "eat"):
            self.look_dx = 0.0
            self.look_dy = 0.0
        target_tilt = self.drag_tilt_target if self.is_dragged else (-self.look_dx * 0.9)
        k_tilt, d_tilt = (95.0, 9.5) if self.is_dragged else (65.0, 14.0)
        for _ in range(n_sub):
            self.tilt_vel += (k_tilt * (target_tilt - self.tilt_deg) - d_tilt * self.tilt_vel) * sdt
            self.tilt_deg = max(-16.0, min(16.0, self.tilt_deg + self.tilt_vel * sdt))

        if self.react_timer > 0.0:
            self.react_timer = max(0.0, self.react_timer - dt)
        if self.purr_timer > 0.0:
            self.purr_timer = max(0.0, self.purr_timer - dt)

        # Rare, subtle micro-twitch (only when awake & active; never whips whole body)
        if self._twitch_active > 0.0:
            self._twitch_active = max(0.0, self._twitch_active - dt)
        else:
            self._twitch_timer -= dt
            if self._twitch_timer <= 0.0:
                self._twitch_timer = random.uniform(14.0, 26.0)
                if self.pose not in ("sleep", "loaf", "lie", "eat"):
                    self._twitch_active = 0.18
                    self._twitch_dir = random.choice((-1.0, 1.0))
                    self.squish_vel += 0.65

        if self._plan:
            self._plan_elapsed += dt
            if self._plan_elapsed >= self._plan_total:
                self._plan = []
                self.override_pose = None
                self.override_timer = 0.0
            else:
                acc = 0.0
                current = self._plan[-1][0]
                for step_pose, sec in self._plan:
                    acc += max(0.05, sec)
                    if self._plan_elapsed < acc:
                        current = step_pose
                        break
                self.override_pose = current
                self.override_timer = self._plan_total - self._plan_elapsed
        elif self.override_timer > 0.0:
            self.override_timer = max(0.0, self.override_timer - dt)
            if self.override_timer <= 0.0:
                self.override_pose = None

        pool = idle_pool or []
        sig = tuple(str(p.get("pose")) for p in pool)
        if sig and sig != self._pool_sig:
            self._pool_sig = sig
            if self.override_pose is None and forced_pose is None:
                self._set_pose(self._weighted_pick(pool))
                lo, hi = (idle_switch or [28.0, 48.0])[:2]
                self.pose_timer = random.uniform(lo, hi)

        if self.override_pose is not None:
            self._set_pose(self.override_pose)
        elif forced_pose is not None:
            self._set_pose(forced_pose)
        else:
            self.pose_timer -= dt
            if self.pose_timer <= 0.0 or (pool and self.pose not in sig):
                next_pose = self._weighted_pick(pool) if pool else random.choice([m for m in REST_MOODS if m != self.pose])
                self._set_pose(next_pose)
                lo, hi = (idle_switch or [28.0, 48.0])[:2]
                self.pose_timer = random.uniform(lo, hi)

        # Gentle occasional step only while actively playing (keep calm sit/loaf/sleep still)
        if allow_stroll and not self.is_dragged and self.pose == "play":
            self._stroll_timer -= dt
            if self._stroll_timer <= 0.0:
                self._stroll_timer = random.uniform(22.0, 38.0)
                new_off = random.uniform(-16.0, 16.0)
                if abs(new_off - self._stroll_offset) > 6.0:
                    self.facing_flip = (new_off < self._stroll_offset)
                    self._stroll_offset = new_off
        else:
            self._stroll_offset *= max(0.0, 1.0 - dt * 3.0)
            if self.pose != "play":
                self.facing_flip = False

        goal_x = self.target_x + self._stroll_offset
        dx_move = goal_x - self.x
        if abs(dx_move) > 1.0:
            self.x += dx_move * min(1.0, dt * 4.2)
            # Subtle walking paw-step bob while moving horizontally
            if self.hop_y >= -0.5 and abs(dx_move) > 4.0 and not self.is_dragged:
                self.hop_y = -abs(math.sin(self.anim_t * 11.0)) * 2.4
        else:
            self.x = goal_x

    def _resolve_ref(self, ref: 'str') -> 'Path | None':
        if isinstance(ref, str) and ref.startswith("builtin:"):
            key = ref.split(":", 1)[1] or "sit"
            if self.sprite_dir is not None:
                path = self.sprite_dir / f"{key}.png"
                if path.exists():
                    return path
                path = self.sprite_dir / "sit.png"
                return path if path.exists() else None
            path = ASSETS_DIR / f"{self.prefix}_{key}.png"
            if path.exists():
                return path
            fallback = ASSETS_DIR / f"{self.prefix}.png"
            return fallback if fallback.exists() else None
        p = Path(ref)
        if not p.is_absolute() and self.persona_dir is not None:
            p = (self.persona_dir / p).resolve()
        return p if p.exists() else None

    def _discover_seq_frames(self, pose_key: 'str') -> 'list[Path]':
        if self.sprite_dir is None:
            return []
        cached = self._seq_cache.get(pose_key)
        if cached is not None:
            return cached
        found: 'list[tuple[int, Path]]' = []
        for idx in range(1, 13):
            p = self.sprite_dir / f"{pose_key}_f{idx}.png"
            if p.exists():
                found.append((idx, p))
            elif found:
                break
        paths = [p for _, p in found]
        self._seq_cache[pose_key] = paths
        return paths

    def _pick_frame_index(self, n_frames: 'int', pose: 'dict[str, Any]') -> 'int':
        if n_frames <= 1:
            return 0
        durations = pose.get("frame_durations") or []
        if isinstance(durations, list) and len(durations) >= 1:
            dlist = [max(0.02, float(durations[i % len(durations)])) for i in range(n_frames)]
            total = sum(dlist)
            if total > 0.0:
                rem = self.pose_anim_t % total
                acc = 0.0
                for idx, dur in enumerate(dlist):
                    acc += dur
                    if rem < acc:
                        return idx
                return n_frames - 1
        fps = int(pose.get("fps", 0) or 0)
        if fps <= 0:
            fps = 4
        return int(self.pose_anim_t * fps) % n_frames

    def _load_image(self, pose_key: 'str') -> 'Image.Image':
        pose = self.poses.pose(pose_key)
        raw_sprite = str(pose.get("sprite") or "")
        raw_frames = pose.get("frames") or []
        has_custom_sprite = bool(raw_sprite and not raw_sprite.startswith("builtin:"))
        has_custom_frames = any(isinstance(fr, str) and fr and not fr.startswith("builtin:") for fr in raw_frames)
        seq_paths = [] if (has_custom_sprite or has_custom_frames) else self._discover_seq_frames(pose_key)
        path: 'Path | None' = None
        cache_key = ""
        frame_idx = 0
        if len(seq_paths) >= 2 and pose_key not in ("sleep", "loaf"):
            idx = self._pick_frame_index(len(seq_paths), pose)
            frame_idx = idx
            path = seq_paths[idx]
            cache_key = f"{pose_key}:seq:{idx}:{path.name}"
            if pose_key == self.pose:
                self.multi_frame_active = True
        elif len(seq_paths) >= 1 and pose_key in ("sleep", "loaf"):
            # Continuous 30fps breathing on rock-solid base frame (zero discrete frame stepping)
            path = seq_paths[0]
            cache_key = f"{pose_key}:calm_base:{path.name}"
            if pose_key == self.pose:
                self.multi_frame_active = False
        else:
            if pose_key == self.pose:
                self.multi_frame_active = False
            frames = pose.get("frames") or []
            if frames:
                idx = self._pick_frame_index(len(frames), pose)
                frame_idx = idx
                ref = frames[idx]
                cache_key = f"{pose_key}:frame:{idx}"
                if pose_key == self.pose:
                    self.multi_frame_active = len(frames) >= 2
            else:
                cache_key = f"{pose_key}:{pose.get('sprite')}"
                ref = pose.get("sprite") or "builtin:sit"
            cached = self._img_cache.get(cache_key)
            if cached is not None:
                if pose_key == self.pose:
                    self._last_frame_idx = frame_idx
                    self._last_frame_name = self._img_name_cache.get(cache_key, "")
                return cached
            path = self._resolve_ref(str(ref)) if ref else None
        cached = self._img_cache.get(cache_key)
        if cached is not None:
            if pose_key == self.pose:
                self._last_frame_idx = frame_idx
                self._last_frame_name = self._img_name_cache.get(cache_key, path.stem if path is not None else "")
            return cached
        img = None
        frame_name = ""
        if path is not None:
            try:
                img = Image.open(path).convert("RGBA")
                frame_name = path.stem
            except OSError:
                img = None
        if img is None:
            candidates = []
            if self.sprite_dir is not None:
                candidates.append(self.sprite_dir / "sit.png")
            candidates.extend([ASSETS_DIR / f"{self.prefix}_sit.png", ASSETS_DIR / f"{self.prefix}.png"])
            for fp in candidates:
                if fp.exists():
                    try:
                        img = Image.open(fp).convert("RGBA")
                        frame_name = fp.stem
                        break
                    except OSError:
                        pass
        if img is None:
            img = Image.new("RGBA", (100, 120), (0, 0, 0, 0))
        self._img_cache[cache_key] = img
        self._img_name_cache[cache_key] = frame_name
        if pose_key == self.pose:
            self._last_frame_idx = frame_idx
            self._last_frame_name = frame_name
        return img

    def _pose_procedural_offsets(self, pose_key: 'str') -> 'tuple[float, float, float, float, float]':
        """Return (extra_sx, extra_sy, extra_rot_deg, extra_dx, extra_dy) for calm, subtle per-pose life."""
        t = self.anim_t
        has_seq = len(self._discover_seq_frames(pose_key)) >= 2
        if pose_key == "play":
            sway = math.sin(t * 4.2)
            mul = 0.25 if has_seq else 0.55
            return 0.008 * sway * mul, -0.008 * sway * mul, sway * 1.4 * mul, sway * 1.0 * mul, -abs(sway) * 1.0 * mul
        if pose_key == "knead":
            k = math.sin(t * 3.6)
            return 0.008 * abs(k), -0.008 * abs(k), k * 0.7, 0.0, abs(k) * 0.6
        if pose_key == "groom":
            g = math.sin(t * 4.6)
            return 0.004 * g, -0.006 * max(0.0, g), g * 0.6, 0.0, max(0.0, g) * 0.6
        if pose_key == "eat":
            # Keep bowl strictly grounded during multi-frame munching
            if has_seq:
                return 0.0, 0.0, 0.0, 0.0, 0.0
            m = math.sin(t * 5.8)
            return 0.004 * m, -0.006 * m, m * 0.4, 0.0, abs(m) * 0.4
        if pose_key == "curious":
            c = math.sin(t * 1.4)
            return 0.0, 0.003 * c, c * 1.1, 0.0, 0.0
        if pose_key == "stretch":
            s = (math.sin(t * 1.4) + 1.0) * 0.5
            return -0.012 * s, 0.018 * s, 0.0, 0.0, -s * 0.6
        if pose_key == "fishing":
            f = math.sin(t * 1.5)
            tug = 0.7 if (t % 5.0) > 4.75 else 0.0
            return 0.0, 0.003 * f, f * 0.6 + tug, 0.0, 0.0
        if pose_key == "peek":
            p = math.sin(t * 1.2)
            return 0.0, 0.003 * p, p * 0.35, 0.0, p * 0.8
        if pose_key == "sleep":
            if has_seq:
                return 0.0, 0.0, 0.0, 0.0, 0.0
            sl = math.sin(t * 0.75)
            return 0.006 * sl, -0.004 * sl, 0.0, 0.0, 0.0
        return 0.0, 0.0, 0.0, 0.0, 0.0

    def _transform_sprite(self, pose_key: 'str', sx: 'float', sy: 'float', rot_deg: 'float', alpha_mul: 'float' = 1.0) -> 'tuple[Image.Image, float, float]':
        src = self._load_image(pose_key)
        pose = self.poses.pose(pose_key)
        flip = bool(pose.get("flip_x")) ^ bool(self.facing_flip and pose_key == "play")
        if flip:
            src = src.transpose(_TRANSPOSE.FLIP_LEFT_RIGHT)
        scale = float(pose.get("scale", 1.0)) * self.base_scale
        nw = max(24, int(max(16, src.width * scale) * sx))
        nh = max(24, int(max(16, src.height * scale) * sy))
        frame = src.resize((nw, nh), _RES.BILINEAR)
        # Normalized 176x176 breed sprites share a 6px bottom pad below ground baseline
        if self.sprite_dir is not None and self.sprite_dir.parent.name == "breeds" and src.size == (176, 176):
            ax, ay = 0.5, 170.0 / 176.0
        else:
            anchor = pose.get("anchor") or [0.5, 1.0]
            try:
                ax = max(0.0, min(1.0, float(anchor[0])))
                ay = max(0.0, min(1.0, float(anchor[1])))
            except (TypeError, ValueError, IndexError):
                ax, ay = 0.5, 1.0
        if abs(rot_deg) >= 0.35:
            # Pivot subtle idle rotation around bottom-center paws without bbox jumping
            if self.is_dragged or abs(rot_deg) > 4.0:
                frame = frame.rotate(rot_deg, resample=_RES.BICUBIC, expand=True)
            else:
                frame = frame.rotate(rot_deg, resample=_RES.BICUBIC, expand=False, center=(frame.width * ax, frame.height * ay))
        if alpha_mul < 0.995:
            r, g, b, a = frame.split()
            a = a.point(lambda v: int(v * alpha_mul))
            frame = Image.merge("RGBA", (r, g, b, a))
        return frame, ax, ay

    def render_to(self, canvas: 'Image.Image', draw_shadow: 'bool' = True) -> 'tuple[int, int, int, int]':
        global _SOFT_SHADOW_BASE
        pose = self.poses.pose(self.pose)
        breath_cfg = pose.get("breath") or {}
        amp = float(breath_cfg.get("amplitude", 0.010))
        if self.pose in ("sleep", "loaf"):
            # Smooth continuous belly/rib breathing only, grounded firmly at bottom paws
            amp = 0.012 if self.pose == "sleep" else 0.009
        elif len(self._discover_seq_frames(self.pose)) >= 2:
            amp *= 0.35
        # Gentle asymmetric mammalian breathing curve
        breath = (math.sin(self.phase) + 0.20 * math.sin(self.phase * 2.0)) * amp

        p_sx, p_sy, p_rot, p_dx, p_dy = self._pose_procedural_offsets(self.pose)

        # Dangling stretch when dragged by scruff
        drag_sx = -0.05 if self.is_dragged else 0.0
        drag_sy = 0.075 if self.is_dragged else 0.0

        # Purring micro-vibration (subtle happy rumble)
        purr_dx = math.sin(self.anim_t * 36.0) * 0.65 if self.purr_timer > 0.0 else 0.0
        purr_sy = math.sin(self.anim_t * 28.0) * 0.005 if self.purr_timer > 0.0 else 0.0

        # Subtle ear-perk micro-twitch rotation (down from 2.6 deg)
        twitch_rot = math.sin(self._twitch_active * 28.0) * 0.7 * self._twitch_dir if self._twitch_active > 0.0 else 0.0

        sx = max(0.75, 1.0 + self.squish * 0.09 - breath * 0.35 + p_sx + drag_sx)
        sy = max(0.75, 1.0 - self.squish * 0.08 + breath + p_sy + drag_sy + purr_sy)
        rot_deg = self.tilt_deg + p_rot + twitch_rot
        total_dx = p_dx + purr_dx + self.look_dx * 0.8
        total_dy = self.hop_y + p_dy + self.look_dy * 0.4

        frame, ax, ay = self._transform_sprite(self.pose, sx, sy, rot_deg, alpha_mul=self._pose_blend)
        nw, nh = frame.width, frame.height
        left = int(self.x - nw * ax + total_dx)
        top = int(self.y - nh * ay + total_dy)

        # Grounded soft contact shadow beneath the cat (shrinks & softens when hopping/dragged)
        if draw_shadow and self.pose != "peek":
            if _SOFT_SHADOW_BASE is None:
                _SOFT_SHADOW_BASE = _build_soft_shadow(120, 26)
            lift = max(0.0, -self.hop_y) + (18.0 if self.is_dragged else 0.0)
            sh_scale = max(0.45, 1.0 - lift / 55.0)
            sh_w = max(26, int(nw * 0.68 * sh_scale))
            sh_h = max(8, int(15 * sh_scale))
            shadow = _SOFT_SHADOW_BASE.resize((sh_w, sh_h), _RES.BILINEAR)
            if lift > 1.0:
                sr, sg, sb, sa = shadow.split()
                fade = max(0.25, 1.0 - lift / 45.0)
                sa = sa.point(lambda v: int(v * fade))
                shadow = Image.merge("RGBA", (sr, sg, sb, sa))
            sh_x = int(self.x - sh_w / 2.0 + total_dx * 0.5)
            sh_y = int(self.y - sh_h * 0.52)
            dx0, dy0 = max(0, sh_x), max(0, sh_y)
            dx1, dy1 = min(canvas.width, sh_x + sh_w), min(canvas.height, sh_y + sh_h)
            if dx1 > dx0 and dy1 > dy0:
                canvas.alpha_composite(shadow.crop((dx0 - sh_x, dy0 - sh_y, dx1 - sh_x, dy1 - sh_y)), (dx0, dy0))

        # Cross-fade previous pose underneath during smooth transitions
        if self._prev_pose is not None and self._pose_blend < 0.995:
            prev_frame, pax, pay = self._transform_sprite(
                self._prev_pose, sx, sy, rot_deg * 0.5, alpha_mul=1.0 - self._pose_blend,
            )
            pleft = int(self.x - prev_frame.width * pax + total_dx)
            ptop = int(self.y - prev_frame.height * pay + total_dy)
            px0, py0 = max(0, pleft), max(0, ptop)
            px1, py1 = min(canvas.width, pleft + prev_frame.width), min(canvas.height, ptop + prev_frame.height)
            if px1 > px0 and py1 > py0:
                canvas.alpha_composite(prev_frame.crop((px0 - pleft, py0 - ptop, px1 - pleft, py1 - ptop)), (px0, py0))

        dst_x, dst_y = max(0, left), max(0, top)
        dst_r, dst_b = min(canvas.width, left + nw), min(canvas.height, top + nh)
        if dst_r > dst_x and dst_b > dst_y:
            cropped = frame.crop((dst_x - left, dst_y - top, dst_r - left, dst_b - top))
            canvas.alpha_composite(cropped, (dst_x, dst_y))

        self.last_box = (left, top, left + nw, top + nh)
        return self.last_box

    def hit_zone(self, lx: 'int', ly: 'int') -> 'str | None':
        left, top, right, bottom = self.last_box
        if right <= left or bottom <= top or not (left <= lx <= right and top <= ly <= bottom):
            return None
        u = (lx - left) / float(max(1, right - left))
        v = (ly - top) / float(max(1, bottom - top))
        pose_def = self.poses.pose(self.pose)
        if bool(pose_def.get("flip_x")) ^ bool(self.facing_flip and self.pose == "play"):
            u = 1.0 - u
        zones = pose_def.get("hit_zones") or {}
        for name in ("head", "body", "tail", "paw"):
            rect = zones.get(name)
            if isinstance(rect, list) and len(rect) == 4 and rect[0] <= u <= rect[2] and rect[1] <= v <= rect[3]:
                return name
        return None

    def idle_particles(self) -> 'tuple[str, float]':
        cfg = self.poses.pose(self.pose).get("particles") or {}
        return str(cfg.get("idle") or ""), float(cfg.get("rate", 0.0) or 0.0)


def _platform_font_candidates(kind: 'str') -> 'list[str]':
    if IS_MACOS:
        cjk_regular = [
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/System/Library/Fonts/STHeiti Medium.ttc",
        ]
        cjk_bold = [
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
        ]
        num_bold = [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
        if kind == "time":
            return num_bold + cjk_bold
        if kind in ("pct", "btn", "hud"):
            return cjk_bold + num_bold
        return cjk_regular + num_bold
    if kind == "time":
        return [r"C:\Windows\Fonts\bahnschrift.ttf", r"C:\Windows\Fonts\segoeuib.ttf"]
    if kind == "pct":
        return [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\seguisb.ttf"]
    if kind in ("btn", "hud"):
        return [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]
    if kind == "small":
        return [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
    return [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]


def load_font(path_candidates: 'list[str]', size: 'int') -> 'ImageFont.FreeTypeFont | ImageFont.ImageFont':
    for p in path_candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Main Win32 Layered Desktop Pet Application
# ---------------------------------------------------------------------------


class OffWorkCatLayeredApp:
    """Per-pixel alpha Win32 desktop pet with window docking, themes & Pomodoro."""

    WIN_W = 360
    WIN_H = 344
    CAT_BASELINE_Y = 208

    def __init__(self, cfg: 'ConfigManager', safe_mode: 'bool' = False, persona_override: 'str' = "") -> 'None':
        self.cfg = cfg
        self._cli_safe_mode = bool(safe_mode)
        self._cli_persona_override = str(persona_override or "").strip()
        self.ui = cfg.data["ui_text"]
        self.record_store = OffWorkRecordStore()
        self.hwnd: 'int' = 0
        self.running = True
        self.hidden_for_fullscreen = False
        self._tk_root: 'Any' = None
        self._hicon: 'int' = 0
        self._hicon_sm: 'int' = 0
        self._lbutton_down: 'bool' = False
        self._last_blitted_alpha: 'int' = -1
        self._life_save_timer: 'float' = 60.0

        self._init_fonts()
        self._font_cache: 'dict[tuple[str, int], Any]' = {}

        self._pill_cache_key: 'tuple[Any, ...] | None' = None
        self._pill_cache_img: 'Image.Image | None' = None
        self._bubble_cache_key: 'tuple[Any, ...] | None' = None
        self._bubble_cache_img: 'Image.Image | None' = None

        self._default_pose_book = cat_custom.PoseBook(cat_custom.BUILTIN_POSES, cat_custom.BUILTIN_BINDINGS, cat_custom.BUILTIN_IDLE_POOLS, [28.0, 48.0], None)
        raw_defaults = dict(DEFAULT_CONFIG["prompts"])
        raw_defaults.update(DEFAULT_CONFIG["interactions"])
        self._default_buckets: 'dict[str, Any]' = {
            k: ([v] if isinstance(v, str) else list(v))
            for k, v in raw_defaults.items()
            if isinstance(v, (str, list, tuple))
        }
        self._persona_revision = 0
        self._persona_check_timer = 2.0
        self._seed_bundled_custom()
        self._migrate_legacy_config()
        self.persona_rt = self._load_persona_runtime()
        self.partner_rt = self._load_partner_runtime()
        self._persona_sig = self._persona_signature(self.persona_rt.dir) if self.persona_rt.dir is not None else None
        self._persona_errors = list(self.persona_rt.errors)
        self._apply_runtime_refs()
        self._persist_persona_errors()

        self.win_x = float(cfg.data["window_x"])
        self.win_y = float(cfg.data["window_y"])
        self.target_win_x = self.win_x
        self.target_win_y = self.win_y

        self.docked_now = False
        self.last_fg_hwnd: 'int' = 0
        self.last_fg: 'TargetWindowInfo | None' = None
        self.partner_enabled = bool(cfg.data["partner_enabled"])
        self._partner_offset = int((self.persona_rt.persona.get("partner") or {}).get("offset_x", 58) or 58)
        self.cat1 = PetActor("cat_main", self.WIN_W / 2.0, float(self.CAT_BASELINE_Y), self.poses, self.persona_rt.dir, self._base_scale, sprite_dir=self._breed_sprite_dir())
        self.cat2 = PetActor("cat_partner", self.WIN_W / 2.0 + self._partner_offset, float(self.CAT_BASELINE_Y), self.partner_poses, self.partner_rt.dir if self.partner_rt else None, self._base_scale if self.partner_rt else 1.0, sprite_dir=self._partner_sprite_dir())
        self.cat1_box = self.cat2_box = self.clock_btn_box = self.records_btn_box = (0, 0, 0, 0)
        self.particles: 'list[Particle]' = []
        self._emote_cache: 'dict[tuple[str, int], Image.Image]' = {}

        # Gamification store, wearable accessory renderer, desktop toys & hover bar
        self.life = cat_life.CatLifeStore(BASE_DIR / "offwork_cat_life.json")
        self.acc_renderer = cat_life.AccessoryRenderer()
        self.toy = cat_life.ToySession()
        self._hover_over_sec = 0.0
        self._hover_leave_sec = 0.0
        self._hover_bar_alpha = 0.0
        self._hover_btn_boxes: 'dict[str, tuple[int, int, int, int]]' = {}
        self._purr_charge = 0.0
        self._purr_target: 'str' = "cat1"
        self._last_purr_box: 'tuple[int, int, int, int]' = (0, 0, 0, 0)
        self._last_bubble_box: 'tuple[int, int, int, int]' = (0, 0, 0, 0)
        self._suppress_drag: 'bool' = False
        self._dialog_open: 'bool' = False
        self._cursor_local_pt: 'tuple[float, float] | None' = None
        self._blush_timer: 'float' = 0.0
        self._blush_target: 'str' = "cat1"
        self._float_texts: 'list[dict[str, Any]]' = []
        self._quiz_active: 'dict[str, Any] | None' = None
        self._quiz_timer: 'float' = 0.0
        self._quiz_cd: 'float' = random.uniform(1500.0, 2400.0)
        self._quiz_boxes: 'tuple[tuple[int, int, int, int], tuple[int, int, int, int]]' = ((0, 0, 0, 0), (0, 0, 0, 0))
        self._active_work_sec: 'float' = 0.0
        self._talent_cd: 'float' = random.uniform(900.0, 1500.0)
        self._last_bed_box: 'tuple[int, int, int, int]' = (0, 0, 0, 0)

        # Gentle anti-anxiety pet needs & behavior chain state
        self.pet_state = PetNeedsState.from_dict(cfg.data.get("pet_state"))
        self._needs_save_timer = 300.0
        self._last_saved_needs = (self.pet_state.satiety, self.pet_state.mood, self.pet_state.energy)
        self._chain_cd = {"hungry": 25.0, "sleepy": 35.0, "hype": 0.0, "ot_coffee": 45.0}
        self._last_hype_date = ""
        self._last_display_time = ""
        self._digit_pop_timer = 0.0
        self._digit_pop_mask = (False, False, False)
        self._anim_clock = 0.0

        # Reusable Win32 32-bit DIB buffer (eliminates per-frame GDI object churn)
        self._dib_screen_dc = 0
        self._dib_mem_dc = 0
        self._dib_bmp = 0
        self._dib_old_bmp = 0
        self._dib_bits_ptr = ctypes.c_void_p()
        self._dib_size = (0, 0)
        self._current_timer_ms = 0
        self._last_blitted_bytes: 'bytes' = b""
        self._last_blitted_pos: 'tuple[int, int]' = (-99999, -99999)

        self.bubble_text = ""
        self.bubble_timer = 0.0
        self.bubble_total = 3.0
        self.bubble_priority = 0
        self.bubble_speaker = "cat1"
        self.prompt_timer = 0.0
        self.idle_nudge_timer = random.uniform(480.0, 720.0)
        self.duo_theater_timer = random.uniform(28.0, 44.0)
        self.water_timer = float(cfg.data.get("water_reminder_min", 45)) * 60.0
        self.overtime_heartbeat_timer = 15.0
        self.overtime_nudge_timer = max(60.0, float(cfg.data.get("overtime_nudge_min", 30)) * 60.0)

        self.pomo_active = self.pomo_on_break = self.pomo_paused = self.pomo_long_break = False
        self.pomo_remaining = self.pomo_total = self.pomo_break_remaining = self.pomo_break_total = 0.0
        self.pomo_round = self.pomo_rounds_done_today = 0
        self.pomo_rounds_date = datetime.now().strftime("%Y-%m-%d")
        self._health_queue: 'list[str]' = []
        self._health_index = 0

        self.last_countdown_sec = -1
        self.current_phase = self.current_bucket = self.current_shift_date = self.clocked_out_time_str = ""
        self.overtime_seconds = self.remaining_seconds = 0
        self.clocked_out_today = self.is_overtime_unclocked = self.is_pending_clockout = self.is_rest_day = False
        self.display_time = "00:00:00"
        self.display_prompt = ""
        self.progress_ratio = 0.0

        self._dragging = False
        self._drag_offset_x = self._drag_offset_y = 0
        self._press_screen = (0, 0)
        self._last_drag_x = 0.0
        self._hover_prev_pt: 'tuple[int, int] | None' = None
        self._hover_rub_dist = 0.0
        self._hover_purr_cd = 0.0
        self._last_click_ts = 0.0
        self._click_combo = 0
        self._last_tick = time.perf_counter()
        self._last_wall_tick = time.time()

        # Click / double-click / affection rollback tracking
        self._pending_click: 'tuple[float, int, int] | None' = None
        self._dblclick_guard = False
        self._last_click_fire_ts = 0.0
        self._last_click_affection = 0
        self._last_click_kind = ""
        self._last_click_date = ""
        self._last_aff_ts: 'dict[str, float]' = {}
        self._user_idle_sec = 0.0
        self._user_away = False

        self._overtime_active_sec = 0.0
        self._overtime_date = ""
        self._overtime_record_min = 0
        self._init_overtime_state()
        self._dnd = bool((cfg.data.get("quiet") or {}).get("dnd", False))

        self.reminder_tracker = OffWorkReminderTracker()
        self.temp_card_timer = 0.0

        self._wndproc_ref = WNDPROC(self._wnd_proc) if (IS_WINDOWS and WNDPROC is not None) else None
        self._sync_partner_positions()
        self._create_window()
        self._show_startup_notices()

    def _init_fonts(self) -> 'None':
        """Load production fonts with CJK-first fallbacks to prevent tofu glyphs."""
        self.font_time_2x = load_font(_platform_font_candidates("time"), 36)
        self.font_mini_time_2x = load_font(_platform_font_candidates("time"), 28)
        self.font_pct_2x = load_font(_platform_font_candidates("pct"), 18)
        self.font_meta_2x = load_font(_platform_font_candidates("meta"), 18)
        self.font_prompt_2x = load_font(_platform_font_candidates("prompt"), 20)
        self.font_btn_2x = load_font(_platform_font_candidates("btn"), 18)
        self.font_bubble_2x = load_font(_platform_font_candidates("bubble"), 24)
        self.font_small = load_font(_platform_font_candidates("small"), 14)
        self.font_hud = load_font(_platform_font_candidates("hud"), 13)
        self.font_tip = load_font(_platform_font_candidates("tip"), 11)

    def _get_tk_root(self):
        import tkinter as tk
        if self._tk_root is None or not self._tk_root.winfo_exists():
            root = tk.Tk()
            root.withdraw()
            self._tk_root = root
        return self._tk_root

    # ------------------------------------------------------------------
    # Persona runtime helpers
    # ------------------------------------------------------------------

    def _migrate_legacy_config(self) -> 'None':
        custom = self.cfg.data.setdefault("customization", {})
        if custom.get("migrated"):
            return
        active = str(custom.get("active_persona", "default"))
        if active not in ("", "default"):
            custom["migrated"] = True
            self.cfg.save()
            return
        try:
            _, changed = cat_custom.migrate_legacy_config(
                self.cfg.data, BASE_DIR, DEFAULT_CONFIG["prompts"],
                DEFAULT_CONFIG["interactions"], str(self.cfg.path),
            )
        except Exception:
            changed = False
        if changed:
            self.cfg.save()

    def _seed_bundled_custom(self) -> 'None':
        """Seed bundled sample personas into BASE_DIR/custom on frozen builds without overwriting."""
        if BUNDLE_DIR == BASE_DIR:
            return
        src_root = BUNDLE_DIR / "custom" / "personas"
        if not src_root.is_dir():
            return
        dst_root = BASE_DIR / "custom" / "personas"
        try:
            for fp in src_root.rglob("*"):
                if not fp.is_file() or fp.name == "last_error.json" or ".bak" in fp.name:
                    continue
                target = dst_root / fp.relative_to(src_root)
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(str(fp), str(target))
        except OSError:
            pass

    def _load_persona_runtime(self, persona_id: 'str | None' = None):
        custom = self.cfg.data.get("customization") or {}
        enabled = bool(custom.get("enabled", True)) and not getattr(self, "_cli_safe_mode", False)
        cli_pid = getattr(self, "_cli_persona_override", "")
        if not enabled:
            pid = "default"
        elif persona_id is not None:
            pid = persona_id
        elif cli_pid:
            pid = cli_pid
        else:
            pid = str(custom.get("active_persona", "default"))
        try:
            return cat_custom.load_persona_runtime(
                BASE_DIR, pid, self._default_buckets, PROMPT_KEYS,
                max_prompt_units=int(custom.get("max_prompt_units", 36)),
                max_bubble_units=int(custom.get("max_bubble_units", 72)),
                no_repeat_window=int(custom.get("no_repeat_window", 2)),
                strict=bool(custom.get("strict", False)),
            )
        except Exception:
            traceback.print_exc()
            return cat_custom.build_default_runtime(
                self._default_buckets, int(custom.get("no_repeat_window", 2)),
                int(custom.get("max_prompt_units", 36)), int(custom.get("max_bubble_units", 72)),
            )

    def _load_partner_runtime(self):
        if getattr(self, "_cli_safe_mode", False) or not (self.cfg.data.get("customization") or {}).get("enabled", True):
            return None
        partner_cfg = (self.persona_rt.persona.get("partner") or {}) if self.persona_rt else {}
        pid = str(partner_cfg.get("persona_id") or "default-partner")
        if not pid or pid in ("default", "default-partner"):
            return None
        pdir = BASE_DIR / "custom" / "personas" / pid
        if not pdir.is_dir():
            return None
        rt = self._load_persona_runtime(pid)
        return rt if rt.id != "default" else None

    def _apply_runtime_refs(self) -> 'None':
        self.phrases = self.persona_rt.phrases
        self.poses = self.persona_rt.poses
        self._base_scale = float((self.persona_rt.persona.get("portrait") or {}).get("scale", 1.0) or 1.0)
        self.partner_poses = self.partner_rt.poses if self.partner_rt else self._default_pose_book
        self._partner_name = self.partner_rt.name if self.partner_rt else str((self.persona_rt.persona.get("partner") or {}).get("name") or "暖橘")
        self._partner_offset = int((self.persona_rt.persona.get("partner") or {}).get("offset_x", 58) or 58)
        self._personality = self.persona_rt.persona.get("personality") or {}
        self._routine = self.persona_rt.persona.get("routine") or {}
        self._persona_revision += 1
        self._pill_cache_key = None
        self._bubble_cache_key = None

    def _persist_persona_errors(self) -> 'None':
        errors = list(self._persona_errors or [])
        cat_custom.write_last_error(BASE_DIR, errors)
        for e in errors[:5]:
            print("[persona] %s %s: %s" % (e.get("file", ""), e.get("path", ""), e.get("message", "")), file=sys.stderr)

    def _persona_signature(self, pdir: 'Path | None') -> 'tuple[Any, ...]':
        if pdir is None:
            return ()
        parts: 'list[tuple[Any, ...]]' = []
        for name in ("persona.json", "phrases.json", "poses.json"):
            p = pdir / name
            try:
                st = p.stat()
                digest = hashlib.sha1(p.read_bytes()).hexdigest()[:12] if st.st_size <= 262144 else ""
                parts.append((name, int(st.st_mtime_ns), st.st_size, digest))
            except OSError:
                parts.append((name, 0, 0, ""))
        sprites = pdir / "sprites"
        if sprites.is_dir():
            for p in sorted(sprites.glob("*.png")):
                try:
                    st = p.stat()
                    parts.append((p.name, int(st.st_mtime_ns), st.st_size, ""))
                except OSError:
                    pass
        custom_cfg = self.cfg.data.get("customization") or {}
        parts.append(("cfg", custom_cfg.get("active_persona"), custom_cfg.get("enabled"), custom_cfg.get("strict")))
        return tuple(parts)

    def _reload_persona(self, show_notice: 'bool' = True) -> 'bool':
        rt = self._load_persona_runtime()
        pid = str((self.cfg.data.get("customization") or {}).get("active_persona", "default"))
        pdir = BASE_DIR / "custom" / "personas" / pid
        if rt.errors:
            self._persona_errors = list(rt.errors)
            self._persona_sig = self._persona_signature(pdir if pdir.is_dir() else None)
            self._persist_persona_errors()
            if show_notice:
                self._show_bubble("设定有 %d 处问题，已沿用上一版。" % len(rt.errors), 4.0, force=True, priority=90)
            return False
        self.persona_rt = rt
        self.partner_rt = self._load_partner_runtime()
        self._persona_errors = list(rt.errors)
        self._persona_sig = self._persona_signature(rt.dir)
        self._apply_runtime_refs()
        self._apply_runtime_to_actors()
        self._persist_persona_errors()
        if show_notice:
            self._show_bubble("设定已更新：%s" % self.persona_rt.name, 2.4, force=True, priority=90)
        return True

    def _apply_runtime_to_actors(self) -> 'None':
        for actor, book, pdir, scale in (
            (getattr(self, "cat1", None), self.poses, self.persona_rt.dir, self._base_scale),
            (getattr(self, "cat2", None), self.partner_poses, self.partner_rt.dir if self.partner_rt else None, self._base_scale if self.partner_rt else 1.0),
        ):
            if actor is None:
                continue
            actor.poses = book
            actor.persona_dir = pdir
            actor.base_scale = scale
            actor.clear_cache()
        if hasattr(self, "cat1"):
            self._sync_partner_positions()

    def _breed_sprite_dir(self) -> 'Path':
        breed = str(self.cfg.data.get("cat_breed", "cow"))
        if breed not in BREED_KEYS:
            breed = "cow"
        d = ASSETS_DIR / "breeds" / breed
        return d if d.is_dir() else ASSETS_DIR

    def _partner_breed_key(self) -> 'str':
        pb = str(self.cfg.data.get("partner_breed", "auto"))
        if pb in BREED_KEYS:
            return pb
        main_breed = str(self.cfg.data.get("cat_breed", "cow"))
        auto_map = {"cow": "orange", "orange": "calico", "tabby": "cow", "calico": "tabby"}
        return auto_map.get(main_breed, "orange")

    def _partner_sprite_dir(self) -> 'Path':
        d = ASSETS_DIR / "breeds" / self._partner_breed_key()
        return d if d.is_dir() else ASSETS_DIR

    def _apply_breed(self, breed: 'str | None' = None) -> 'None':
        if breed is not None:
            if breed not in BREED_KEYS:
                return
            self.cfg.data["cat_breed"] = breed
            self.cfg.save()
        if not hasattr(self, "cat1"):
            return
        self.cat1.sprite_dir = self._breed_sprite_dir()
        self.cat1.clear_cache()
        if hasattr(self, "cat2") and str(self.cfg.data.get("partner_breed", "auto")) == "auto":
            self.cat2.sprite_dir = self._partner_sprite_dir()
            self.cat2.clear_cache()
        self._render_frame()

    def _apply_partner_breed(self, partner_breed: 'str') -> 'None':
        if partner_breed != "auto" and partner_breed not in BREED_KEYS:
            return
        self.cfg.data["partner_breed"] = partner_breed
        self.cfg.save()
        if hasattr(self, "cat2"):
            self.cat2.sprite_dir = self._partner_sprite_dir()
            self.cat2.clear_cache()
        self._render_frame()

    def _check_persona_reload(self) -> 'None':
        custom = self.cfg.data.get("customization") or {}
        if not custom.get("enabled", True) or not custom.get("hot_reload", True):
            return
        pid = str(custom.get("active_persona", "default"))
        if pid in ("", "default"):
            return
        pdir = BASE_DIR / "custom" / "personas" / pid
        if not pdir.is_dir():
            return
        try:
            sig = self._persona_signature(pdir)
        except OSError:
            return
        if self._persona_sig is None:
            self._persona_sig = sig
            return
        if sig != self._persona_sig:
            self._persona_sig = sig
            self._reload_persona(show_notice=True)

    def _init_overtime_state(self, shift_date: 'str | None' = None) -> 'None':
        today = shift_date or datetime.now().strftime("%Y-%m-%d")
        rec = self.record_store.get_record(today)
        if rec and rec.get("status") == "unclocked_overtime":
            self._overtime_active_sec = float(max(0, int(rec.get("overtime_min", 0))) * 60)
            self._overtime_record_min = int(rec.get("overtime_min", 0))
        else:
            self._overtime_active_sec = 0.0
            self._overtime_record_min = 0
        self._overtime_date = today

    def _show_startup_notices(self) -> 'None':
        if self.cfg.recovery_mode:
            self._show_bubble("配置文件损坏，已备份并只读运行；修复后重启即可。", 9.0, force=True, priority=95)
            return
        if self._persona_errors:
            self._show_bubble("人格设定有 %d 处问题，已沿用默认设定（右键→猫咪与语句→配置体检）。" % len(self._persona_errors), 7.0, force=True, priority=95)
            return
        if self.cfg.warnings:
            self._show_bubble("有 %d 项设置无效，已恢复默认。" % len(self.cfg.warnings), 5.0, force=True, priority=90)
        if not self.cfg.data.get("first_run_done"):
            self.cfg.data["first_run_done"] = True
            self.cfg.save()
            if not self._is_quiet():
                self.temp_card_timer = 10.0
                self._pill_cache_key = None
                self._show_bubble("点我聊聊天 · 右键更多 · 拖动可搬家", 8.0, force=True, priority=95)

    def _effective_card_style(self) -> 'str':
        if self.pomo_active or self.pomo_on_break or self.temp_card_timer > 0.0:
            last = str(self.cfg.data.get("last_visible_card_style", "full"))
            return last if last != "hidden" else "full"
        return str(self.cfg.data.get("card_style", "hidden"))

    def _toggle_card_visibility(self) -> 'None':
        cur = str(self.cfg.data.get("card_style", "hidden"))
        if cur == "hidden":
            last = str(self.cfg.data.get("last_visible_card_style", "full"))
            self.cfg.data["card_style"] = last if last != "hidden" else "full"
        else:
            self.cfg.data["last_visible_card_style"] = cur
            self.cfg.data["card_style"] = "hidden"
        self.temp_card_timer = 0.0
        self._pill_cache_key = None
        self.cfg.save()

    def _get_theme(self) -> 'ThemePalette':
        return THEMES.get(str(self.cfg.data.get("theme", "cream")), THEMES["cream"])

    def _get_level_label(self) -> 'str':
        pts = int(self.cfg.data.get("affection", 0))
        levels = self.persona_rt.persona.get("levels") if hasattr(self, "persona_rt") else None
        if not isinstance(levels, list) or len(levels) != 6:
            levels = self.ui.get("levels", ["Lv.1"])
        idx = min(len(levels) - 1, get_affection_level_index(pts))
        return str(levels[idx])

    def _add_affection(self, delta: 'int', allow_level_notice: 'bool' = True) -> 'int':
        old_pts = int(self.cfg.data.get("affection", 0))
        new_pts = max(0, old_pts + int(delta))
        if new_pts == old_pts:
            return 0
        self.cfg.data["affection"] = new_pts
        old_lv = get_affection_level_index(old_pts)
        new_lv = get_affection_level_index(new_pts)
        self.cfg.save()
        if allow_level_notice and new_lv > old_lv:
            text = self.phrases.pick("level_up", self._phrase_ctx(), fallback_text="亲密度升级啦：{level}")
            self._show_bubble(text, 4.2, priority=70)
            binding = self.poses.binding("level_up")
            actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
            self._apply_binding_pose(binding, actors)
            self._spawn_binding_particles(binding, actors)
        self._pill_cache_key = None
        return new_pts - old_pts

    def _sync_partner_positions(self) -> 'None':
        if self.partner_enabled:
            offset = float(getattr(self, "_partner_offset", 58))
            self.cat1.target_x = self.WIN_W / 2.0 - offset
            self.cat2.target_x = self.WIN_W / 2.0 + offset
        else:
            self.cat1.target_x = self.WIN_W / 2.0

    # ------------------------------------------------------------------
    # Phrase / UI text helpers
    # ------------------------------------------------------------------

    def _ui(self, key: 'str', **extra: Any) -> 'str':
        raw = self.ui.get(key)
        if raw is None:
            raw = DEFAULT_CONFIG["ui_text"].get(key, key)
        if not isinstance(raw, str):
            return str(raw)
        return cat_custom.safe_format(raw, self._ui_values(**extra))

    def _ui_values(self, **extra: Any) -> 'dict[str, Any]':
        vals = self._phrase_ctx(**extra)
        feed_b = self.poses.binding("feed") if hasattr(self, "poses") else {}
        play_b = self.poses.binding("play") if hasattr(self, "poses") else {}
        vals.update({
            "min": int(self.cfg.data.get("pomodoro_min", 25)),
            "water_min": int(self.cfg.data.get("water_reminder_min", 45)) or int(self.cfg.data.get("water_reminder_last_min", 45)),
            "delta": int(extra.get("delta", feed_b.get("affection", 3))),
            "feed_delta": int(feed_b.get("affection", 3)),
            "play_delta": int(play_b.get("affection", 2)),
        })
        vals.update(extra)
        return vals

    def _ctx_phase(self) -> 'str':
        if self.pomo_active or self.pomo_on_break:
            return "pomo"
        if self.is_rest_day:
            return "rest_day"
        if self.is_overtime_unclocked:
            return "overtime"
        return self.current_phase or "off_work"

    def _is_workday_now(self, now: 'datetime | None' = None) -> 'bool':
        return is_workday(now or datetime.now(), self.cfg.data.get("schedule"))

    def _phrase_ctx(self, now: 'datetime | None' = None, **extra: Any) -> 'dict[str, Any]':
        now = now or datetime.now()
        lvl_idx = get_affection_level_index(int(self.cfg.data.get("affection", 0)))
        ctx = {
            "now": now,
            "cat": self.persona_rt.name if hasattr(self, "persona_rt") else "小猫",
            "user": self.persona_rt.user_name if hasattr(self, "persona_rt") else "铲屎官",
            "partner": getattr(self, "_partner_name", "暖橘"),
            "pronoun": str((self.persona_rt.persona.get("pronoun") if hasattr(self, "persona_rt") else "") or "TA"),
            "time": now.strftime("%H:%M"),
            "date": now.strftime("%Y-%m-%d"),
            "weekday": "周" + "一二三四五六日"[now.weekday()],
            "greeting": cat_custom.greeting_for(now.hour),
            "remain": getattr(self, "display_time", "00:00:00"),
            "remain_min": max(0, int(getattr(self, "remaining_seconds", 0) // 60)),
            "overtime": format_overtime_hm(max(0, int(getattr(self, "overtime_seconds", 0) // 60))),
            "min": 0,
            "break_min": int(self.cfg.data.get("pomo_break_min", 5)),
            "rounds": int(getattr(self, "pomo_round", 0)),
            "round": int(getattr(self, "pomo_round", 0)),
            "fish_count": int(self.cfg.data.get("fed_today_count", 0)),
            "fed_count": int(self.cfg.data.get("fed_today_count", 0)),
            "level": self._get_level_label() if hasattr(self, "cat1") else "Lv.1",
            "level_index": lvl_idx,
            "affection": int(self.cfg.data.get("affection", 0)),
            "status": self._status_text() if hasattr(self, "cat1") else "",
            "phase": self._ctx_phase() if hasattr(self, "cat1") else "off_work",
            "pose": self.cat1.pose if hasattr(self, "cat1") else "",
            "partner_enabled": bool(getattr(self, "partner_enabled", False)),
            "workday": self._is_workday_now(now),
            "idle_min": float(getattr(self, "_user_idle_sec", 0.0)) / 60.0,
            "delta": 0,
        }
        ctx.update(extra)
        return ctx

    def _status_text(self) -> 'str':
        txt, _ = self._status_badge_info()
        return txt

    def _is_quiet(self, now: 'datetime | None' = None) -> 'bool':
        if self._dnd:
            return True
        quiet = self.cfg.data.get("quiet") or {}
        if quiet.get("dnd"):
            return True
        now = now or datetime.now()
        hhmm = now.strftime("%H:%M")
        for win in quiet.get("dnd_windows") or []:
            try:
                if cat_custom.in_time_range(hhmm, win[0], win[1]):
                    return True
            except (TypeError, IndexError):
                pass
        if (self.pomo_active or self.pomo_on_break) and quiet.get("suppress_during_pomodoro", True):
            return True
        return False

    def _binding_phrase(self, binding: 'dict[str, Any]', key: 'str | None' = None,
                        fallback_keys: 'list[str] | None' = None, ctx: 'dict[str, Any] | None' = None) -> 'str':
        phrase_key = key or binding.get("phrase")
        fallbacks: 'list[str]' = []
        fb = binding.get("fallback_phrase")
        if fb:
            fallbacks.append(str(fb))
        for fk in (fallback_keys or []):
            if fk and fk not in fallbacks:
                fallbacks.append(fk)
        if "single_click" not in fallbacks and phrase_key not in (None, "", "single_click"):
            fallbacks.append("single_click")
        return self.phrases.pick(phrase_key or "", ctx or self._phrase_ctx(), fallback_keys=fallbacks)

    def _apply_binding_pose(self, binding: 'dict[str, Any]', actors: 'list[PetActor]', duration_override: 'float | None' = None) -> 'None':
        pose_val = binding.get("pose", "sit")
        steps: 'list[tuple[str, float]]' = []
        if isinstance(pose_val, list):
            for step in pose_val:
                if isinstance(step, dict) and step.get("pose"):
                    steps.append((str(step["pose"]), float(step.get("sec", 1.0))))
        elif isinstance(pose_val, str):
            steps.append((pose_val, float(duration_override or binding.get("duration", 6.0))))
        if not steps:
            steps = [("sit", 2.0)]
        for actor in actors:
            actor.trigger_plan(steps)

    def _spawn_binding_particles(self, binding: 'dict[str, Any]', actors: 'list[PetActor]') -> 'None':
        kinds = binding.get("particles") or []
        if not kinds:
            return
        for actor in actors:
            for idx, kind in enumerate(kinds):
                self._spawn_particles(actor.x, actor.y - 146 - (idx % 2) * 10, str(kind), 4)

    def _award_affection(self, kind: 'str', amount: 'int', cooldown: 'float' = 0.0, daily_limit: 'int | None' = None) -> 'int':
        if amount <= 0:
            return 0
        now_ts = time.time()
        today = datetime.now().strftime("%Y-%m-%d")
        daily = self.cfg.data.get("affection_daily")
        if not isinstance(daily, dict) or daily.get("date") != today:
            daily = {"date": today, "pet": 0, "play": 0}
            self.cfg.data["affection_daily"] = daily
        if cooldown > 0 and kind in self._last_aff_ts and (now_ts - float(self._last_aff_ts.get(kind, 0.0))) < cooldown:
            return 0
        if daily_limit is not None and int(daily.get(kind, 0)) >= int(daily_limit):
            return 0
        added = self._add_affection(int(amount))
        if added > 0:
            daily[kind] = int(daily.get(kind, 0)) + 1
            self._last_aff_ts[kind] = now_ts
            self.cfg.save()
        return added

    def _create_window(self) -> 'None':
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "OffWorkCatLayeredClass"
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = 0
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        wc.hCursor = user32.LoadCursorW(None, 32649)
        ico_path = ASSETS_DIR / "app_icon.ico"
        if ico_path.exists():
            try:
                user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
                user32.LoadImageW.restype = wintypes.HANDLE
                # IMAGE_ICON=1, LR_LOADFROMFILE=0x10, LR_DEFAULTSIZE=0x40
                wc.hIcon = user32.LoadImageW(None, str(ico_path), 1, 0, 0, 0x0010 | 0x0040)
                wc.hIconSm = user32.LoadImageW(None, str(ico_path), 1, 16, 16, 0x0010)
            except Exception:
                pass
        user32.RegisterClassExW(ctypes.byref(wc))

        ex_style = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if self.cfg.data["always_on_top"]:
            ex_style |= WS_EX_TOPMOST

        self.hwnd = user32.CreateWindowExW(
            ex_style, cls_name, self.ui["app_title"], WS_POPUP | WS_VISIBLE,
            int(self.win_x), int(self.win_y), self.WIN_W, self.WIN_H,
            None, None, hinst, None,
        )
        if not self.hwnd:
            raise RuntimeError("CreateWindowExW failed to create layered pet window")
        # Clamp back onto primary monitor if saved coords belong to a disconnected display
        if not user32.MonitorFromWindow(self.hwnd, 0):
            wa_l, wa_t, wa_r, wa_b = WindowTracker.get_work_area()
            self.win_x = self.target_win_x = float(max(wa_l + 8, wa_r - self.WIN_W - 24))
            self.win_y = self.target_win_y = float(max(wa_t + 8, wa_b - self.WIN_H - 12))
            self.cfg.data["window_x"] = int(self.win_x)
            self.cfg.data["window_y"] = int(self.win_y)
            user32.SetWindowPos(
                self.hwnd, 0, int(self.win_x), int(self.win_y), 0, 0,
                SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
            )
        fps = max(10, min(30, int(self.cfg.data.get("fps", 30))))
        self._current_timer_ms = max(30, int(1000 / fps))
        user32.SetTimer(self.hwnd, 1, self._current_timer_ms, None)
        self._update_countdown()
        self._render_frame()

    def _release_dib_buffer(self) -> 'None':
        if self._dib_mem_dc and self._dib_old_bmp:
            gdi32.SelectObject(self._dib_mem_dc, self._dib_old_bmp)
            self._dib_old_bmp = 0
        if self._dib_bmp:
            gdi32.DeleteObject(self._dib_bmp)
            self._dib_bmp = 0
        if self._dib_mem_dc:
            gdi32.DeleteDC(self._dib_mem_dc)
            self._dib_mem_dc = 0
        if self._dib_screen_dc:
            user32.ReleaseDC(0, self._dib_screen_dc)
            self._dib_screen_dc = 0
        self._dib_size = (0, 0)

    def _ensure_dib_buffer(self, w: 'int', h: 'int') -> 'bool':
        if self._dib_mem_dc and self._dib_bmp and self._dib_bits_ptr.value and self._dib_size == (w, h):
            return True
        self._release_dib_buffer()
        self._dib_mem_dc = gdi32.CreateCompatibleDC(None)
        if not self._dib_mem_dc:
            return False
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        self._dib_bits_ptr = ctypes.c_void_p()
        self._dib_bmp = gdi32.CreateDIBSection(
            self._dib_mem_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(self._dib_bits_ptr), None, 0,
        )
        if not self._dib_bmp or not self._dib_bits_ptr.value:
            self._release_dib_buffer()
            return False
        self._dib_old_bmp = gdi32.SelectObject(self._dib_mem_dc, self._dib_bmp)
        self._dib_size = (w, h)
        return True

    def _update_timer_cadence(self) -> 'None':
        if not self.hwnd:
            return
        base_fps = max(10, min(30, int(self.cfg.data.get("fps", 30))))
        if self.hidden_for_fullscreen or self._user_away:
            target_fps = 6
        else:
            # Keep calm idle particles (zzz_bubble) at steady 12fps so SetTimer doesn't thrash
            active_particles = any(pt.kind not in ("zzz", "zzz_bubble") for pt in self.particles)
            busy = (
                self._dragging
                or active_particles
                or self.bubble_timer > 0.0
                or self.cat1.active_emote is not None
                or (self.partner_enabled and self.cat2.active_emote is not None)
                or self.toy.active
                or self._hover_bar_alpha > 0.02
                or self._purr_charge > 0.02
                or self._blush_timer > 0.0
                or bool(self._float_texts)
                or self._quiz_active is not None
                or self.cat1.pose in ("play", "eat", "curious", "knead", "groom")
                or (self.partner_enabled and self.cat2.pose in ("play", "eat", "curious", "knead", "groom"))
                or self.cat1.react_timer > 0.0
                or self.cat1.purr_timer > 0.0
                or abs(self.cat1.hop_y) > 0.5
                or self.cat1._pose_blend < 0.99
                or (self.partner_enabled and (
                    self.cat2.react_timer > 0.0
                    or self.cat2.purr_timer > 0.0
                    or abs(self.cat2.hop_y) > 0.5
                    or self.cat2._pose_blend < 0.99
                ))
                or self._effective_card_style() == "mini"
            )
            target_fps = base_fps if busy else min(base_fps, 12)
        if self.toy.mode in ("fish_catch", "laser", "feather") and not self.hidden_for_fullscreen:
            # 16ms (~60Hz on 15.625ms Windows timer tick) for crisp cursor tracking during mini-games
            target_ms = 16
        else:
            target_ms = max(30, int(1000 / max(1, target_fps)))
        if target_ms != self._current_timer_ms:
            self._current_timer_ms = target_ms
            if IS_WINDOWS and user32 is not None and self.hwnd:
                user32.SetTimer(self.hwnd, 1, target_ms, None)

    def _push_rgba_to_window(self, rgba_img: 'Image.Image') -> 'None':
        if not self.hwnd:
            return
        w, h = rgba_img.size
        pos = (int(self.win_x), int(self.win_y))
        alpha_byte = max(128, min(255, int(float(self.cfg.data.get("opacity", 0.96)) * 255)))
        r, g, b, a = rgba_img.convert("RGBa").split()
        bgra_bytes = Image.merge("RGBA", (b, g, r, a)).tobytes()
        # Skip redundant DWM compositing when pixels, position, and opacity are unchanged
        if (
            bgra_bytes == self._last_blitted_bytes
            and pos == self._last_blitted_pos
            and alpha_byte == getattr(self, "_last_blitted_alpha", -1)
        ):
            return
        if not self._ensure_dib_buffer(w, h):
            return
        self._last_blitted_bytes = bgra_bytes
        self._last_blitted_pos = pos
        self._last_blitted_alpha = alpha_byte
        ctypes.memmove(self._dib_bits_ptr, bgra_bytes, len(bgra_bytes))

        blend = BLENDFUNCTION(AC_SRC_OVER, 0, alpha_byte, AC_SRC_ALPHA)
        pt_dst = POINT(pos[0], pos[1])
        pt_src = POINT(0, 0)
        sz = SIZE(w, h)
        # Pass NULL hdcDst per MSDN recommendation for UpdateLayeredWindow
        user32.UpdateLayeredWindow(
            self.hwnd, None, ctypes.byref(pt_dst), ctypes.byref(sz),
            self._dib_mem_dc, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA,
        )

    def _spawn_particles(self, x: 'float', y: 'float', kind: 'str', count: 'int' = 4) -> 'None':
        for _ in range(count):
            if kind == "confetti":
                max_life = random.uniform(1.3, 2.0)
                vx = random.uniform(-68, 68)
                vy = random.uniform(-110, -45)
            elif kind == "coffee_steam":
                max_life = random.uniform(1.4, 2.1)
                vx = random.uniform(-8, 8)
                vy = random.uniform(-30, -18)
            elif kind in ("zzz", "zzz_bubble"):
                max_life = random.uniform(1.4, 2.0)
                vx = random.uniform(-6, 12)
                vy = random.uniform(-24, -14)
            else:
                max_life = random.uniform(0.9, 1.35)
                vx = random.uniform(-18, 18)
                vy = random.uniform(-48, -24)
            self.particles.append(Particle(
                x=x + random.uniform(-26, 26), y=y + random.uniform(-10, 6),
                vx=vx, vy=vy,
                kind=kind, life=max_life, max_life=max_life,
                phase=random.uniform(0.0, math.tau),
                scale=random.uniform(0.85, 1.18),
            ))

    def _show_bubble(self, text: 'str', duration: 'float' = 3.0, force: 'bool' = False,
                     priority: 'int' = 50, speaker: 'str' = "cat1",
                     keep_quiz: 'bool' = False) -> 'None':
        if not text:
            return
        if not force and self._is_quiet():
            return
        if self._quiz_active is not None and not keep_quiz:
            if not force and priority < 80:
                return
            self._quiz_active = None
            self._quiz_boxes = ((0, 0, 0, 0), (0, 0, 0, 0))
        if not force and self.bubble_timer > 0.4 and priority < self.bubble_priority:
            return
        # Sanitize symbols missing from Microsoft YaHei so PIL bubbles never draw tofu boxes
        text = text.replace("♥", "~").replace("♪", "~").replace("✓ ", "").replace("✓", "").replace("🐾", "")
        self.bubble_text = text
        self.bubble_timer = max(0.6, float(duration))
        self.bubble_total = self.bubble_timer
        self.bubble_priority = priority
        self.bubble_speaker = speaker if speaker in ("cat1", "cat2", "center") else "cat1"

    def _pick_prompt(self, bucket: 'str', now: 'datetime') -> 'str':
        ctx = self._phrase_ctx(now)
        # Critical / special time buckets should always show context-aware prompts first.
        special_buckets = {
            "overtime_unclocked", "weekend_rest", "working_soon",
            "lunch_break", "afternoon_tea", "overtime_care", "before_work",
        }
        has_custom_persona = getattr(self, "persona_rt", None) is not None and self.persona_rt.id != "default"
        if has_custom_persona and bucket not in special_buckets and random.random() < 0.6:
            text = self.phrases.pick("single_click", ctx)
            if text:
                return text

        # Try weekday flavor boost on Mondays & Fridays during normal work hours.
        if bucket in ("working_early", "working_mid") and random.random() < 0.35:
            if now.weekday() == 0:
                boost = self.phrases.pick("monday_boost", ctx)
                if boost:
                    return boost
            elif now.weekday() == 4:
                joy = self.phrases.pick("friday_joy", ctx)
                if joy:
                    return joy

        text = self.phrases.pick(bucket, ctx, fallback_keys=["single_click"])
        if text:
            return text
        prompts_map = self.cfg.data.get("prompts") or {}
        pool = list(prompts_map.get(bucket, [""]))
        if len(pool) > 1 and self.display_prompt in pool:
            pool = [p for p in pool if p != self.display_prompt]
        return random.choice(pool) if pool else ""

    def _sync_unclocked_heartbeat(self, now: 'datetime | None' = None) -> 'None':
        ts = now or datetime.now()
        grace_min = max(0, int(self.cfg.data.get("overtime_grace_min", 5)))
        counted = int(self._overtime_active_sec)
        if counted < 60 and self._overtime_record_min <= 0:
            return
        rec = self.record_store.record_unclocked_heartbeat(ts, self.cfg.data["work_start"], self.cfg.data["work_end"], grace_min, counted_sec=counted)
        if rec is not None:
            self._overtime_record_min = int(rec.get("overtime_min", 0))
            self._pill_cache_key = None

    def _update_countdown(self) -> 'None':
        now = datetime.now()
        state = CountdownEngine.compute(now, self.cfg.data["work_start"], self.cfg.data["work_end"], self.cfg.data.get("schedule"))
        prev_bucket = self.current_bucket

        self.current_phase = state.phase
        self.current_shift_date = state.shift_date
        self.overtime_seconds = state.overtime_seconds
        self.remaining_seconds = state.remaining_seconds
        self.is_rest_day = state.phase == "rest_day"
        if self._overtime_date != state.shift_date:
            self._init_overtime_state(state.shift_date)

        today_rec = self.record_store.get_record(state.shift_date)
        self.clocked_out_today = bool(today_rec and today_rec.get("clock_out_time"))
        self.clocked_out_time_str = str(today_rec.get("clock_out_time", "")) if self.clocked_out_today else ""

        grace_sec = max(0, int(self.cfg.data.get("overtime_grace_min", 5))) * 60
        if self.is_rest_day:
            self.clocked_out_today = False
            self.clocked_out_time_str = ""
            self.is_overtime_unclocked = self.is_pending_clockout = False
            effective_bucket = "weekend_rest"
        else:
            self.is_overtime_unclocked = state.phase == "off_work" and not self.clocked_out_today and state.overtime_seconds > grace_sec
            self.is_pending_clockout = state.phase == "off_work" and not self.clocked_out_today and not self.is_overtime_unclocked
            if self.is_overtime_unclocked or self.is_pending_clockout:
                effective_bucket = "overtime_unclocked"
            elif self.clocked_out_today:
                effective_bucket = "off_work"
            else:
                effective_bucket = state.prompt_bucket
        self.current_bucket = effective_bucket

        if self.pomo_active:
            self.display_time = format_duration(int(math.ceil(self.pomo_remaining)))
            self.progress_ratio = max(0.0, min(1.0, 1.0 - self.pomo_remaining / max(1.0, self.pomo_total)))
        elif self.pomo_on_break:
            self.display_time = format_duration(int(math.ceil(self.pomo_break_remaining)))
            self.progress_ratio = max(0.0, min(1.0, 1.0 - self.pomo_break_remaining / max(1.0, self.pomo_break_total)))
        elif self.is_rest_day:
            self.display_time = "00:00:00"
            self.progress_ratio = 0.0
        elif self.is_overtime_unclocked:
            self.display_time = format_duration(state.overtime_seconds)
            self.progress_ratio = 1.0
        elif self.clocked_out_today:
            self.display_time = "00:00:00"
            self.progress_ratio = 1.0
        else:
            self.display_time = state.display_time
            self.progress_ratio = state.progress_ratio

        quiet = self._is_quiet(now)
        if not quiet and (self.prompt_timer <= 0.0 or not self.display_prompt or effective_bucket != prev_bucket):
            self.display_prompt = self._pick_prompt(effective_bucket, now)
            self.prompt_timer = float(self.cfg.data.get("prompt_interval_sec", 16))
        elif not self.display_prompt:
            self.display_prompt = self._pick_prompt(effective_bucket, now)

        if not self.is_rest_day:
            milestones = list(self.cfg.data.get("offwork_reminders_min", [30, 15, 5]))
            hit = self.reminder_tracker.check(state.shift_date, state.phase, state.remaining_seconds, milestones)
            if hit is not None and not self.clocked_out_today:
                self._trigger_offwork_milestone(hit)

    def _trigger_offwork_milestone(self, minutes_left: 'int') -> 'None':
        if self._is_quiet():
            return
        ctx = self._phrase_ctx()
        ctx["min"] = max(0, int(minutes_left))
        key = "remind_0" if minutes_left <= 0 else "offwork_milestone"
        msg = self.phrases.pick(key, ctx, fallback_keys=[f"remind_{minutes_left}"], fallback_text="还有 {min} 分钟就下班啦，{user}！")
        if minutes_left <= 0:
            self.cat1.trigger_emote("confetti", 2.6)
            self._spawn_particles(self.cat1.x, self.cat1.y - 150, "confetti", 14)
        elif minutes_left <= 5:
            self.cat1.trigger_emote("sparkle", 2.4)
            self.cat1.nudge_impulse(tilt_impulse=16.0, squish_impulse=3.2, hop_impulse=-95.0)
        else:
            self.cat1.trigger_emote("music_note", 2.0)
        self.temp_card_timer = 15.0 if minutes_left <= 5 else 12.0
        self._pill_cache_key = None
        binding = self.poses.binding("milestone")
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
        self._apply_binding_pose(binding, actors)
        self._spawn_binding_particles(binding, actors)
        self._show_bubble(msg, 8.0, force=True, priority=80)

    def _get_cursor_screen_pos(self) -> 'tuple[int, int] | None':
        if not IS_WINDOWS or user32 is None:
            return None
        cur_pt = POINT()
        if user32.GetCursorPos(ctypes.byref(cur_pt)):
            return int(cur_pt.x), int(cur_pt.y)
        return None

    def _set_window_topmost(self, pinned: 'bool') -> 'None':
        if IS_WINDOWS and user32 is not None and self.hwnd:
            user32.SetWindowPos(self.hwnd, HWND_TOPMOST if pinned else HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def _set_window_visible(self, visible: 'bool') -> 'None':
        if IS_WINDOWS and user32 is not None and self.hwnd:
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE if visible else SW_HIDE)

    def _request_close_window(self) -> 'None':
        if IS_WINDOWS and user32 is not None and self.hwnd:
            user32.DestroyWindow(self.hwnd)

    def _ensure_topmost(self) -> 'None':
        if self.hwnd and not self.hidden_for_fullscreen and bool(self.cfg.data.get("always_on_top", True)):
            self._set_window_topmost(True)

    def _update_window_docking(self, dt: 'float') -> 'None':
        if self._dragging:
            return
        prev_fg_hwnd = self.last_fg_hwnd
        fg = WindowTracker.get_foreground_info(self.hwnd)
        if fg is not None:
            self.last_fg_hwnd = fg.hwnd
            self.last_fg = fg
        elif self.last_fg_hwnd:
            fg = WindowTracker.get_window_info(self.last_fg_hwnd, self.hwnd)
            if fg is not None:
                self.last_fg = fg
            else:
                self.last_fg_hwnd = 0
                self.last_fg = None

        if self.cfg.data.get("hide_in_fullscreen", True):
            should_hide = bool(fg and fg.is_fullscreen)
            if should_hide:
                if not self.hidden_for_fullscreen:
                    self._set_window_visible(False)
                    self.hidden_for_fullscreen = True
                return
            if self.hidden_for_fullscreen:
                self._set_window_visible(True)
                self.hidden_for_fullscreen = False
                self._ensure_topmost()

        if self.last_fg_hwnd != prev_fg_hwnd:
            self._ensure_topmost()

        if not self.cfg.data.get("dock_to_window", True):
            self.docked_now = False
            return

        if fg and not fg.is_fullscreen:
            wa_l, wa_t, wa_r, _ = fg.work_area
            self.docked_now = True
            offset_r = int(self.cfg.data.get("dock_offset_right", 150))
            raw_x = max(fg.left + 8, fg.right - self.WIN_W - offset_r)
            desired_x = max(wa_l + 8, min(raw_x, wa_r - self.WIN_W - 8))
            desired_y = (fg.top - self.CAT_BASELINE_Y + 10) if fg.top >= wa_t + 65 else (wa_t - 78)
            if self.toy.mode in ("laser", "feather", "fish_catch"):
                desired_y = max(wa_t, desired_y)
            self.target_win_x, self.target_win_y = float(desired_x), float(desired_y)
        else:
            _, _, wa_r, wa_b = WindowTracker.get_work_area()
            self.docked_now = False
            self.target_win_x = float(wa_r - self.WIN_W - 24)
            self.target_win_y = float(wa_b - self.WIN_H - 6)

        ease = min(1.0, dt * 14.0)
        self.win_x = self.target_win_x if abs(self.target_win_x - self.win_x) < 1.5 else self.win_x + (self.target_win_x - self.win_x) * ease
        self.win_y = self.target_win_y if abs(self.target_win_y - self.win_y) < 1.5 else self.win_y + (self.target_win_y - self.win_y) * ease

    @staticmethod
    def _ease_out_back(t: 'float') -> 'float':
        t = max(0.0, min(1.0, t))
        c1 = 1.70158
        c3 = c1 + 1.0
        return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)

    def _draw_particle(self, draw: 'ImageDraw.ImageDraw', pt: 'Particle') -> 'None':
        progress = 1.0 - max(0.0, min(1.0, pt.life / max(0.01, pt.max_life)))
        fade_in = min(1.0, progress / 0.14)
        fade_out = min(1.0, (1.0 - progress) / 0.42)
        alpha = max(0, min(255, int(255 * fade_in * fade_out)))
        if alpha <= 2:
            return
        if pt.kind == "confetti":
            palette = [
                (255, 118, 148), (255, 198, 72), (104, 210, 176),
                (118, 176, 255), (196, 134, 255), (255, 148, 96),
            ]
            rgb = palette[int(abs(pt.phase) * 10) % len(palette)]
            ang = pt.phase + progress * 9.0
            cx, cy = pt.x, pt.y
            hw, hh = 4.6 * pt.scale, 2.2 * pt.scale * max(0.3, abs(math.cos(ang * 1.4)))
            ca, sa = math.cos(ang), math.sin(ang)
            pts = [
                (cx + (-hw * ca - -hh * sa), cy + (-hw * sa + -hh * ca)),
                (cx + (hw * ca - -hh * sa), cy + (hw * sa + -hh * ca)),
                (cx + (hw * ca - hh * sa), cy + (hw * sa + hh * ca)),
                (cx + (-hw * ca - hh * sa), cy + (-hw * sa + hh * ca)),
            ]
            draw.polygon(pts, fill=(rgb[0], rgb[1], rgb[2], alpha))
            return
        if pt.kind == "coffee_steam":
            sway = math.sin(pt.phase + progress * 5.2) * 4.0
            x = pt.x + sway
            y = pt.y
            r = (3.4 + progress * 4.2) * pt.scale
            a_soft = int(alpha * 0.55)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(242, 232, 222, a_soft))
            return
        if pt.kind == "zzz_bubble":
            x = pt.x + math.sin(pt.phase + progress * 4.0) * 3.5
            y = pt.y
            r = (3.6 + progress * 5.5) * pt.scale
            a_b = int(alpha * 0.72)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(224, 238, 255, int(a_b * 0.35)), outline=(136, 166, 214, a_b), width=1)
            draw.ellipse((x - r * 0.48, y - r * 0.52, x - r * 0.14, y - r * 0.18), fill=(255, 255, 255, a_b))
            if progress > 0.32:
                draw.text((x + r + 1, y - r * 0.7), "z", fill=(122, 144, 182, alpha), font=self.font_small)
            return

        x = pt.x + math.sin(pt.phase + progress * 6.5) * 4.5
        y = pt.y
        s = pt.scale * (0.75 + 0.35 * min(1.0, progress * 3.0))
        if pt.kind == "heart":
            c = (255, 102, 152, alpha)
            r = 5.6 * s
            draw.ellipse((x - r, y - r * 0.85, x, y + r * 0.18), fill=c)
            draw.ellipse((x, y - r * 0.85, x + r, y + r * 0.18), fill=c)
            draw.polygon([(x - r, y - r * 0.15), (x + r, y - r * 0.15), (x, y + r * 1.15)], fill=c)
            draw.ellipse((x - r * 0.65, y - r * 0.6, x - r * 0.3, y - r * 0.25), fill=(255, 232, 242, int(alpha * 0.9)))
        elif pt.kind == "fish":
            c = (79, 195, 247, alpha)
            rx, ry = 8.2 * s, 4.3 * s
            draw.ellipse((x - rx, y - ry, x + rx * 0.75, y + ry), fill=c)
            draw.polygon([(x - rx, y), (x - rx * 1.6, y - ry), (x - rx * 1.6, y + ry)], fill=c)
            draw.ellipse((x + rx * 0.18, y - ry * 0.4, x + rx * 0.45, y + ry * 0.1), fill=(255, 255, 255, alpha))
        elif pt.kind == "zzz":
            draw.text((x, y), "Zzz" if progress > 0.35 else "z", fill=(125, 138, 162, alpha), font=self.font_small)
        elif pt.kind == "paw":
            pc = (255, 148, 178, alpha)
            r = 3.2 * s
            draw.ellipse((x - r * 1.2, y - r * 0.2, x + r * 1.2, y + r * 1.4), fill=pc)
            for ox, oy in ((-4.2, -3.0), (-1.4, -4.6), (1.4, -4.6), (4.2, -3.0)):
                tr = 1.6 * s
                draw.ellipse((x + ox * s - tr, y + oy * s - tr, x + ox * s + tr, y + oy * s + tr), fill=pc)
        elif pt.kind in ("music", "music_note"):
            nc = (255, 142, 82, alpha)
            draw.ellipse((x - 1, y + 5, x + 5, y + 10), fill=nc)
            draw.line([(x + 4, y + 7), (x + 4, y - 4)], fill=nc, width=2)
            draw.line([(x + 4, y - 4), (x + 10, y - 1)], fill=nc, width=2)
            draw.line([(x + 10, y - 1), (x + 9, y + 3)], fill=nc, width=2)
        else:
            r_out = 6.8 * s
            r_in = 2.3 * s
            c = (255, 198, 52, alpha)
            draw.polygon([
                (x, y - r_out), (x + r_in, y - r_in),
                (x + r_out, y), (x + r_in, y + r_in),
                (x, y + r_out), (x - r_in, y + r_in),
                (x - r_out, y), (x - r_in, y - r_in),
            ], fill=c)
            draw.ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), fill=(255, 252, 232, alpha))

    def _get_emote_image(self, kind: 'str') -> 'Image.Image':
        cached = self._emote_cache.get((kind, 0))
        if cached is not None:
            return cached
        sz = 64
        c = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        d = ImageDraw.Draw(c)
        d.rounded_rectangle((6, 6, sz - 6, sz - 10), radius=20, fill=(255, 253, 248, 242), outline=(228, 196, 164, 255), width=3)
        d.polygon([(14, sz - 12), (26, sz - 12), (16, sz - 2)], fill=(255, 253, 248, 242))
        d.line([(14, sz - 11), (16, sz - 2), (26, sz - 11)], fill=(228, 196, 164, 255), width=3)
        cx, cy = sz // 2, 28
        if kind == "heart_pop":
            col = (255, 102, 148, 255)
            d.ellipse((cx - 12, cy - 10, cx, cy + 2), fill=col)
            d.ellipse((cx, cy - 10, cx + 12, cy + 2), fill=col)
            d.polygon([(cx - 12, cy - 2), (cx + 12, cy - 2), (cx, cy + 12)], fill=col)
            d.ellipse((cx - 8, cy - 7, cx - 4, cy - 3), fill=(255, 232, 240, 230))
        elif kind == "question":
            d.text((cx, cy), "?", fill=(206, 92, 26, 255), font=self.font_pct_2x, anchor="mm")
        elif kind == "exclaim":
            ec = (238, 72, 78, 255)
            d.rounded_rectangle((cx - 3, cy - 13, cx + 3, cy + 3), radius=2, fill=ec)
            d.ellipse((cx - 3, cy + 6, cx + 3, cy + 12), fill=ec)
        elif kind in ("sparkle", "confetti"):
            d.polygon([(cx, cy - 12), (cx + 4, cy - 4), (cx + 12, cy), (cx + 4, cy + 4),
                       (cx, cy + 12), (cx - 4, cy + 4), (cx - 12, cy), (cx - 4, cy - 4)], fill=(255, 192, 46, 255))
            d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(255, 252, 224, 255))
        elif kind == "fish_crave":
            col = (74, 186, 240, 255)
            d.ellipse((cx - 10, cy - 7, cx + 12, cy + 7), fill=col)
            d.polygon([(cx - 9, cy), (cx - 18, cy - 7), (cx - 18, cy + 7)], fill=col)
            d.ellipse((cx + 4, cy - 3, cx + 8, cy + 1), fill=(255, 255, 255, 255))
        elif kind == "coffee":
            d.rounded_rectangle((cx - 10, cy - 4, cx + 8, cy + 10), radius=4, fill=(196, 138, 92, 255), outline=(128, 82, 48, 255), width=2)
            d.arc((cx + 5, cy - 1, cx + 14, cy + 7), start=270, end=90, fill=(128, 82, 48, 255), width=2)
            d.line([(cx - 5, cy - 8), (cx - 3, cy - 14)], fill=(196, 168, 142, 220), width=2)
            d.line([(cx + 2, cy - 8), (cx + 4, cy - 14)], fill=(196, 168, 142, 220), width=2)
        elif kind == "zzz_bubble":
            d.text((cx, cy), "Z", fill=(112, 138, 196, 255), font=self.font_pct_2x, anchor="mm")
        elif kind == "sweat":
            d.polygon([(cx, cy - 12), (cx + 8, cy + 2), (cx - 8, cy + 2)], fill=(102, 194, 246, 255))
            d.ellipse((cx - 8, cy - 2, cx + 8, cy + 10), fill=(102, 194, 246, 255))
        elif kind == "music_note":
            nc = (255, 132, 76, 255)
            d.ellipse((cx - 12, cy + 1, cx + 1, cy + 12), fill=nc)
            d.line([(cx - 1, cy + 6), (cx - 1, cy - 12)], fill=nc, width=4)
            d.polygon([(cx - 1, cy - 12), (cx + 12, cy - 6), (cx + 11, cy + 1), (cx - 1, cy - 4)], fill=nc)
        else:
            d.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=(255, 186, 82, 255))
        out = c.resize((sz // 2, sz // 2), _RES.LANCZOS)
        self._emote_cache[(kind, 0)] = out
        return out

    def _draw_emote(self, canvas: 'Image.Image', actor: 'PetActor') -> 'None':
        em = actor.active_emote
        if em is None:
            return
        elapsed = max(0.0, em.max_life - em.life)
        pop = self._ease_out_back(min(1.0, elapsed / 0.22))
        fade = min(1.0, em.life / 0.35)
        alpha = max(0.0, min(1.0, min(1.0, elapsed / 0.12) * fade))
        if alpha <= 0.02:
            return
        base = self._get_emote_image(em.kind)
        scale = max(0.35, min(1.22, pop))
        ew = max(8, int(base.width * scale))
        eh = max(8, int(base.height * scale))
        img = base.resize((ew, eh), _RES.BILINEAR)
        if alpha < 0.99:
            r, g, b, a = img.split()
            a = a.point(lambda v: int(v * alpha))
            img = Image.merge("RGBA", (r, g, b, a))
        bob = math.sin(self._anim_clock * 4.2 + em.phase) * 2.5
        ex = int(actor.x + em.offset_x - ew // 2)
        ey = int(actor.y + em.offset_y + bob - eh // 2)
        dx0, dy0 = max(0, ex), max(0, ey)
        dx1, dy1 = min(canvas.width, ex + ew), min(canvas.height, ey + eh)
        if dx1 > dx0 and dy1 > dy0:
            canvas.alpha_composite(img.crop((dx0 - ex, dy0 - ey, dx1 - ex, dy1 - ey)), (dx0, dy0))

    def _font_for(self, kind: 'str', size: 'int') -> Any:
        key = (kind, size)
        cached = self._font_cache.get(key)
        if cached is not None:
            return cached
        paths = _platform_font_candidates("bubble" if kind == "bubble" else "btn")
        font = load_font(paths, size)
        self._font_cache[key] = font
        return font

    def _fit_text(self, text: 'str', kind: 'str', max_px: 'int', max_lines: 'int', sizes: 'tuple[int, ...]') -> 'tuple[list[str], Any, int]':
        for size in sizes:
            font = self._font_for(kind, size)
            max_units = max(8, int(max_px / max(1.0, size / 2.0)))
            if cat_custom.display_width(text) <= max_units or size == sizes[-1]:
                return cat_custom.wrap_display(text, max_units, max_lines), font, size
        return cat_custom.wrap_display(text, 20, max_lines), self._font_for(kind, sizes[-1]), sizes[-1]

    def _get_bubble_image(self, text: 'str', tail_offset_x: 'int' = 0) -> 'Image.Image':
        theme_key = str(self.cfg.data.get("theme", "cream"))
        key = (text, theme_key, self._persona_revision, int(self.cfg.data.get("customization", {}).get("max_bubble_units", 72)), int(tail_offset_x))
        if self._bubble_cache_key == key and self._bubble_cache_img is not None:
            return self._bubble_cache_img

        th = self._get_theme()
        lines, font, _ = self._fit_text(text, "bubble", 600, 2, (24, 22, 20, 18))
        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        line_sizes = [tmp.textbbox((0, 0), ln, font=font) for ln in lines]
        max_tw = max((b[2] - b[0]) for b in line_sizes)
        line_h = max((b[3] - b[1]) for b in line_sizes) + 8

        bw = min(self.WIN_W * 2 - 28, max(180, max_tw + 52))
        bh = line_h * len(lines) + 28
        tail_h = 14
        canvas = Image.new("RGBA", (bw + 16, bh + tail_h + 12), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)

        x1, y1, x2, y2 = 8, 4, bw + 8, bh + 4
        cx = (x1 + x2) // 2
        tx = max(x1 + 36, min(x2 - 36, cx + int(tail_offset_x) * 2))
        d.rounded_rectangle((x1 + 2, y1 + 4, x2 + 2, y2 + 4), radius=24, fill=th.shadow)
        d.rounded_rectangle((x1, y1, x2, y2), radius=24, fill=th.bubble_bg, outline=th.bubble_border, width=3)
        d.polygon([(tx - 12, y2 - 2), (tx + 12, y2 - 2), (tx, y2 + tail_h)], fill=th.bubble_bg)
        d.line([(tx - 11, y2), (tx, y2 + tail_h), (tx + 11, y2)], fill=th.bubble_border, width=3)

        ty = y1 + 14 + line_h // 2
        for ln in lines:
            d.text((cx, ty), ln, fill=th.bubble_fg, font=font, anchor="mm")
            ty += line_h

        out = canvas.resize((canvas.width // 2, canvas.height // 2), _RES.LANCZOS)
        self._bubble_cache_key = key
        self._bubble_cache_img = out
        return out

    def _status_badge_info(self) -> 'tuple[str, tuple[int, int, int, int]]':
        if self.pomo_active:
            if self.pomo_paused:
                return str(self.ui.get("status_pomo_paused", "已暂停")), (180, 146, 86, 255)
            extra = " 第%d轮" % self.pomo_round if self.pomo_round > 0 else ""
            return str(self.ui.get("status_pomo", "专注中")) + extra, (255, 99, 71, 255)
        if self.pomo_on_break:
            if self.pomo_paused:
                return str(self.ui.get("status_pomo_paused", "已暂停")), (180, 146, 86, 255)
            extra = " 长休" if self.pomo_long_break else ""
            return str(self.ui.get("status_break", "休息中")) + extra, (86, 180, 233, 255)
        if self.is_rest_day:
            return str(self.ui.get("status_rest", "休息日")), (86, 180, 233, 255)
        if self.clocked_out_today:
            return str(self.ui.get("status_clocked", "已打卡")), (56, 178, 122, 255)
        if self.is_overtime_unclocked:
            return str(self.ui.get("status_overtime", "加班中")), (235, 77, 75, 255)
        if self.is_pending_clockout:
            return str(self.ui.get("status_pending", "待打卡")), (230, 162, 60, 255)
        if self.current_phase == "before_work":
            return str(self.ui.get("status_before", "距离开工")), (100, 181, 246, 255)
        if self.current_phase == "working_soon":
            return str(self.ui.get("status_soon", "即将解放")), (255, 107, 107, 255)
        if self.current_phase == "off_work":
            return str(self.ui.get("status_off", "已下班")), (72, 199, 142, 255)
        return str(self.ui.get("status_working", "距下班")), (255, 169, 77, 255)

    def _get_countdown_pill_image(self) -> 'Image.Image':
        style = self._effective_card_style()
        if style == "hidden":
            style = "full"
        theme_key = str(self.cfg.data.get("theme", "cream"))
        lvl = self._get_level_label()
        status_txt, status_dot = self._status_badge_info()
        month_late = self.record_store.summarize()["month_late_days"]

        if style == "mini":
            self.clock_btn_box = self.records_btn_box = (0, 0, 0, 0)
        else:
            pill_x, pill_y = (self.WIN_W - 184) // 2, 204
            self.clock_btn_box = (pill_x + 12, pill_y + 82, pill_x + 114, pill_y + 100)
            self.records_btn_box = (pill_x + 119, pill_y + 82, pill_x + 172, pill_y + 100)

        key = (
            style, theme_key, self._persona_revision, self.display_time, self.display_prompt,
            lvl, status_txt, self.clocked_out_today, self.clocked_out_time_str,
            self.is_overtime_unclocked, self.is_pending_clockout, self.is_rest_day,
            self.pomo_on_break, self.pomo_round, self.pomo_long_break, self.current_phase, month_late,
        )
        if self._pill_cache_key == key and self._pill_cache_img is not None:
            return self._pill_cache_img

        th = self._get_theme()
        if style == "mini":
            w, h = 368, 86
            card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(card)
            d.rounded_rectangle((12, 12, w - 8, h - 4), radius=34, fill=th.shadow)
            d.rounded_rectangle((10, 6, w - 10, h - 10), radius=34, fill=th.card_bg, outline=th.card_border, width=3)
            d.ellipse((30, h // 2 - 8, 44, h // 2 + 6), fill=status_dot)
            d.text((56, h // 2 - 1), status_txt, fill=th.meta_fg, font=self.font_meta_2x, anchor="lm")
            d.text((w - 28, h // 2 - 1), self.display_time, fill=th.digit_fg, font=self.font_mini_time_2x, anchor="rm")
            out = card.resize((w // 2, h // 2), _RES.LANCZOS)
            self._pill_cache_key, self._pill_cache_img = key, out
            return out

        w, h = 368, 220
        card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(card)
        d.rounded_rectangle((14, 14, w - 10, h - 4), radius=36, fill=th.shadow)
        d.rounded_rectangle((12, 10, w - 12, h - 8), radius=36, fill=th.shadow)
        d.rounded_rectangle((10, 6, w - 10, h - 12), radius=34, fill=th.card_bg, outline=th.card_border, width=3)
        d.rounded_rectangle((14, 10, w - 14, h - 16), radius=31, outline=th.card_inner_hi, width=2)

        d.ellipse((28, 24, 38, 34), fill=status_dot)
        d.text((46, 29), status_txt, fill=th.meta_fg, font=self.font_meta_2x, anchor="lm")
        lvl_short = cat_custom.truncate_display(lvl, 16, "")
        lb = d.textbbox((0, 0), lvl_short, font=self.font_meta_2x)
        lw = (lb[2] - lb[0]) + 18
        d.rounded_rectangle((w - 24 - lw, 17, w - 24, 41), radius=12, fill=th.badge_bg)
        d.text((w - 24 - lw // 2, 29), lvl_short, fill=th.badge_fg, font=self.font_meta_2x, anchor="mm")

        parts = self.display_time.split(":")
        if len(parts) != 3:
            parts = ["00", "00", "00"]
        tile_w, tile_h, gap = 84, 56, 22
        start_x = (w - (tile_w * 3 + gap * 2)) // 2
        tile_y = 54
        colon_color = (235, 77, 75, 240) if (self.is_overtime_unclocked and not self.pomo_active and not self.pomo_on_break) else th.colon_fg
        for idx, seg in enumerate(parts):
            tx1 = start_x + idx * (tile_w + gap)
            tx2 = tx1 + tile_w
            d.rounded_rectangle((tx1, tile_y + 3, tx2, tile_y + tile_h + 3), radius=16, fill=th.tile_shadow)
            d.rounded_rectangle((tx1, tile_y, tx2, tile_y + tile_h), radius=16, fill=th.tile_bg, outline=th.tile_border, width=2)
            mid_y = tile_y + tile_h // 2
            d.line((tx1 + 6, mid_y, tx2 - 6, mid_y), fill=th.tile_split, width=1)
            d.text((tx1 + tile_w // 2, mid_y + 1), seg, fill=th.digit_fg, font=self.font_time_2x, anchor="mm")
            if idx < 2:
                cx = tx2 + gap // 2
                d.ellipse((cx - 3, tile_y + 16, cx + 3, tile_y + 22), fill=colon_color)
                d.ellipse((cx - 3, tile_y + 34, cx + 3, tile_y + 40), fill=colon_color)

        prompt_lines, prompt_font, _ = self._fit_text(self.display_prompt, "prompt", 316, 1, (20, 18, 16))
        d.text((w // 2, 136), prompt_lines[0] if prompt_lines else "", fill=th.prompt_fg, font=prompt_font, anchor="mm")

        is_dark = theme_key == "dark"
        c_x1, c_y1, c_x2, c_y2 = 24, 164, 228, 200
        if self.is_rest_day:
            c_txt = str(self.ui.get("status_rest", "休息日"))
            c_bg, c_bd, c_fg = ((34, 58, 76, 255), (82, 142, 180, 255), (188, 226, 250, 255)) if is_dark else ((230, 244, 252, 255), (146, 196, 226, 255), (34, 108, 150, 255))
        elif self.clocked_out_today:
            c_txt = cat_custom.safe_format(str(self.ui.get("clock_out_btn_done", "已打卡 {time}")), {"time": self.clocked_out_time_str})
            c_bg, c_bd, c_fg = ((36, 76, 58, 255), (76, 166, 118, 255), (178, 244, 206, 255)) if is_dark else ((224, 246, 233, 255), (128, 204, 160, 255), (30, 118, 72, 255))
        elif self.is_overtime_unclocked:
            c_txt = str(self.ui.get("clock_out_btn_late", "加班中 · 打卡下班"))
            c_bg, c_bd, c_fg = (232, 86, 74, 255), (206, 62, 52, 255), (255, 255, 255, 255)
        elif self.is_pending_clockout:
            c_txt = str(self.ui.get("clock_out_btn", "打卡下班"))
            c_bg, c_bd, c_fg = ((74, 56, 30, 255), (176, 132, 68, 255), (255, 224, 170, 255)) if is_dark else ((255, 244, 224, 255), (236, 190, 120, 255), (150, 92, 26, 255))
        else:
            c_txt = str(self.ui.get("clock_out_btn", "打卡下班"))
            c_bg, c_bd, c_fg = th.badge_bg, th.card_border, th.badge_fg

        d.rounded_rectangle((c_x1, c_y1, c_x2, c_y2), radius=18, fill=c_bg, outline=c_bd, width=2)
        d.text(((c_x1 + c_x2) // 2, (c_y1 + c_y2) // 2), cat_custom.truncate_display(c_txt, 14, ""), fill=c_fg, font=self.font_btn_2x, anchor="mm")

        r_x1, r_y1, r_x2, r_y2 = 238, 164, 344, 200
        if month_late > 0:
            r_txt = cat_custom.safe_format(str(self.ui.get("records_btn_late", "加班 {n}天")), {"n": month_late})
            r_bg, r_bd, r_fg = ((78, 42, 46, 255), (176, 92, 98, 255), (255, 180, 176, 255)) if is_dark else ((255, 235, 232, 255), (242, 178, 170, 255), (186, 60, 54, 255))
        else:
            r_txt = self.ui.get("records_btn", "Log")
            r_bg, r_bd, r_fg = th.tile_bg, th.tile_border, th.meta_fg

        d.rounded_rectangle((r_x1, r_y1, r_x2, r_y2), radius=18, fill=r_bg, outline=r_bd, width=2)
        d.text(((r_x1 + r_x2) // 2, (r_y1 + r_y2) // 2), r_txt, fill=r_fg, font=self.font_btn_2x, anchor="mm")

        out = card.resize((w // 2, h // 2), _RES.LANCZOS)
        self._pill_cache_key, self._pill_cache_img = key, out
        return out

    def _draw_card_live_fx(self, img: 'Image.Image', px: 'int', py: 'int', style: 'str') -> 'None':
        """Overlay lightweight card pulse on mini dot only (no flashing outline on digits)."""
        if style != "mini":
            return
        d = ImageDraw.Draw(img, "RGBA")
        pulse = 0.5 + 0.5 * math.sin(self._anim_clock * 3.8)
        _, status_dot = self._status_badge_info()
        dx, dy = px + 18, py + 21
        r = 5.0 + pulse * 3.0
        d.ellipse((dx - r, dy - r, dx + r, dy + r), outline=(status_dot[0], status_dot[1], status_dot[2], int(110 * (1.0 - pulse * 0.45))), width=2)

    def _visible_top_y(self) -> 'int':
        """Return window-local Y coordinate of the top visible screen edge."""
        wa_t = self.last_fg.work_area[1] if self.last_fg is not None else 0
        return max(0, min(80, int(wa_t - self.win_y)))

    def _draw_hover_bar_and_fx(self, img: 'Image.Image',
                               bubble_box: 'tuple[int, int, int, int]' = (0, 0, 0, 0),
                               vis_top: 'int' = 0) -> 'None':
        """Render purr-charge ring (bubble-avoiding) and 4 crisp fading hover micro-buttons."""
        d = ImageDraw.Draw(img, "RGBA")
        self._last_purr_box = (0, 0, 0, 0)

        # Purr charge progress ring beside target cat head during sustained gentle petting
        if 0.04 < self._purr_charge < 1.0 and not self.toy.mode and not self._dragging:
            target = self.cat2 if (self.partner_enabled and self._purr_target == "cat2") else self.cat1
            r = 11
            if target is self.cat1:
                cx = int(max(r + 6, target.x - 62))
            else:
                cx = int(min(self.WIN_W - r - 42, target.x + 58))
            cy = int(target.y - 102)
            if (bubble_box[2] > bubble_box[0]
                    and (cx + r + 3) > bubble_box[0] and (cx - r - 3) < bubble_box[2]
                    and (cy - r - 3) < bubble_box[3] and (cy + r + 3) > bubble_box[1]):
                cy = min(188, bubble_box[3] + r + 6)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 250, 252, 215), outline=(255, 198, 214, 195), width=3)
            end_ang = -90 + int(360 * self._purr_charge)
            d.arc((cx - r, cy - r, cx + r, cy + r), start=-90, end=end_ang, fill=(255, 92, 142, 255), width=3)
            self._last_purr_box = (cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1)

        if self._hover_bar_alpha <= 0.02 or self.toy.mode in ("laser", "feather", "fish_catch") or self._dragging or self._dialog_open:
            self._hover_btn_boxes = {}
            return

        th = self._get_theme()
        a_mul = max(0.0, min(1.0, self._hover_bar_alpha))
        bg = (th.card_bg[0], th.card_bg[1], th.card_bg[2], int(238 * a_mul))
        bd = (th.card_border[0], th.card_border[1], th.card_border[2], int(255 * a_mul))
        fg = (th.digit_fg[0], th.digit_fg[1], th.digit_fg[2], int(255 * a_mul))
        btn_sz = 24
        gap = 6
        if self.partner_enabled or vis_top >= 20:
            bx = self.WIN_W - btn_sz - 6
        else:
            bx = int(min(self.WIN_W - btn_sz - 6, max(6, self.cat1.x + 62)))
        start_y = max(76, vis_top + 10)
        items = ("snack", "laser", "fish", "house")
        labels = {"snack": "喂食", "laser": "激光", "fish": "接鱼", "house": "小屋"}

        # Avoid colliding with active speech bubble (e.g. maximized top-edge docking)
        has_bubble = bubble_box[2] > bubble_box[0]
        use_grid = False
        if has_bubble and (bx + btn_sz) > bubble_box[0] - 2 and bx < bubble_box[2] + 2:
            if bubble_box[1] < start_y + 4 * btn_sz + 3 * gap and bubble_box[3] > start_y - 2:
                shifted_y = bubble_box[3] + 6
                if shifted_y + 4 * btn_sz + 3 * gap <= 202:
                    start_y = shifted_y
                else:
                    use_grid = True

        boxes: 'dict[str, tuple[int, int, int, int]]' = {}
        cur = self._cursor_local_pt
        for idx, bid in enumerate(items):
            if use_grid:
                col_i, row_i = idx % 2, idx // 2
                gx1 = self.WIN_W - (2 * btn_sz + 4) - 6
                x1 = gx1 + col_i * (btn_sz + 4)
                y1 = 148 + row_i * (btn_sz + 4)
            else:
                x1 = bx
                y1 = start_y + idx * (btn_sz + gap)
            x2, y2 = x1 + btn_sz, y1 + btn_sz
            boxes[bid] = (x1, y1, x2, y2)
            hovered = cur is not None and x1 <= cur[0] <= x2 and y1 <= cur[1] <= y2
            if hovered:
                d.rounded_rectangle((x1, y1, x2, y2), radius=9, fill=bg, outline=(255, 146, 78, int(255 * a_mul)), width=2)
            else:
                d.rounded_rectangle((x1, y1, x2, y2), radius=9, fill=bg, outline=bd, width=1)
            mx, my = (x1 + x2) // 2, (y1 + y2) // 2
            if bid == "snack":
                fc = (79, 195, 247, int(255 * a_mul))
                d.ellipse((mx - 6, my - 3, mx + 5, my + 4), fill=fc)
                d.polygon([(mx - 5, my), (mx - 9, my - 4), (mx - 9, my + 4)], fill=fc)
            elif bid == "laser":
                rc = (255, 76, 86, int(255 * a_mul))
                d.ellipse((mx - 5, my - 5, mx + 5, my + 5), fill=(255, 76, 86, int(96 * a_mul)))
                d.ellipse((mx - 3, my - 3, mx + 3, my + 3), fill=rc)
            elif bid == "fish":
                gc = (206, 128, 22, int(255 * a_mul))
                d.rounded_rectangle((mx - 7, my - 4, mx + 7, my + 4), radius=3, outline=gc, width=2)
                # Mini gamepad D-pad (+) left and 2 buttons right
                d.line([(mx - 4, my), (mx - 1, my)], fill=gc, width=1)
                d.line([(mx - 3, my - 2), (mx - 3, my + 2)], fill=gc, width=1)
                d.ellipse((mx + 1, my - 2, mx + 3, my), fill=gc)
                d.ellipse((mx + 3, my, mx + 5, my + 2), fill=gc)
            else:
                d.polygon([(mx, my - 6), (mx - 7, my), (mx + 7, my)], fill=fg)
                d.rectangle((mx - 5, my, mx + 5, my + 6), fill=fg)
                d.rectangle((mx - 2, my + 2, mx + 2, my + 6), fill=bg)
            if hovered:
                tip_txt = labels[bid]
                tb = d.textbbox((0, 0), tip_txt, font=self.font_tip)
                tw = (tb[2] - tb[0]) + 10
                th_h = 18
                if x1 > 290 or (use_grid and (idx % 2 == 0)):
                    tx1 = max(4, x1 - tw - 4)
                else:
                    tx1 = min(self.WIN_W - tw - 4, x2 + 4)
                ty1 = my - th_h // 2
                d.rounded_rectangle((tx1, ty1, tx1 + tw, ty1 + th_h), radius=6, fill=(32, 36, 48, int(228 * a_mul)), outline=(255, 198, 120, int(215 * a_mul)), width=1)
                d.text((tx1 + tw // 2, ty1 + th_h // 2), tip_txt, fill=(255, 248, 232, int(255 * a_mul)), font=self.font_tip, anchor="mm")
        self._hover_btn_boxes = boxes

    def _render_frame(self) -> 'None':
        img = Image.new("RGBA", (self.WIN_W, self.WIN_H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Render optional cozy bed/cushion strictly above y=203 (hidden while running in active toys)
        eq_main = self.life.data.get("equipped") or {}
        bed_id = str(eq_main.get("bed", "") or "")
        show_bed = bool(bed_id and self.toy.mode not in ("laser", "feather", "fish_catch"))
        self._last_bed_box = (0, 0, 0, 0)
        bed_lift = 0.0
        if show_bed:
            self._last_bed_box = self.acc_renderer.render_bed_on_actor(img, self.cat1, bed_id, duo=self.partner_enabled)
            bed_lift = 10.0

        orig_cat1_y = self.cat1.y
        if bed_lift > 0.0:
            self.cat1.y = orig_cat1_y - bed_lift
        try:
            self.cat1_box = self.cat1.render_to(img, draw_shadow=not show_bed)
            cur_breed = str(self.cfg.data.get("cat_breed", "cow"))
            if self._blush_timer > 0.0 and self._blush_target in ("cat1", "both"):
                ba = min(1.0, self._blush_timer / 0.5) * (0.78 + 0.22 * math.sin(self._anim_clock * 5.0))
                self.acc_renderer.render_blush_on_actor(img, self.cat1, ba, cur_breed)
            self.acc_renderer.render_on_actor(img, self.cat1, eq_main, cur_breed)
        finally:
            self.cat1.y = orig_cat1_y
        if self.partner_enabled:
            self.cat2_box = self.cat2.render_to(img, draw_shadow=True)
            pbreed = self._partner_breed_key()
            if self._blush_timer > 0.0 and self._blush_target in ("cat2", "both"):
                ba2 = min(1.0, self._blush_timer / 0.5) * (0.78 + 0.22 * math.sin(self._anim_clock * 5.0))
                self.acc_renderer.render_blush_on_actor(img, self.cat2, ba2, pbreed)
            self.acc_renderer.render_on_actor(img, self.cat2, self.life.data.get("partner_equipped") or {}, pbreed)

        for actor, active in ((self.cat1, True), (self.cat2, self.partner_enabled)):
            if not active:
                continue
            idle_kind, idle_rate = actor.idle_particles()
            if idle_kind and idle_rate > 0.0 and random.random() < idle_rate:
                self._spawn_particles(actor.x + 32, actor.y - 134, idle_kind, 1)
            elif actor.purr_timer > 0.0 and random.random() < 0.08:
                self._spawn_particles(actor.x, actor.y - 144, "music", 1)
            elif not self.toy.active and actor is self.cat1 and not getattr(self, "_user_away", False):
                # Subtle mood & time-of-day ambient particles (very low rate, calm)
                hr = datetime.now().hour
                if self.is_overtime_unclocked and random.random() < 0.005:
                    self._spawn_particles(actor.x + 34, actor.y - 122, "coffee_steam", 1)
                elif self.pet_state.mood >= 90.0 and actor.pose != "sleep" and random.random() < 0.006:
                    self._spawn_particles(actor.x, actor.y - 144, "star", 1)
                elif 7 <= hr < 10 and actor.pose != "sleep" and random.random() < 0.004:
                    self._spawn_particles(actor.x - 24, actor.y - 140, "star", 1)
                elif (hr >= 22 or hr < 5) and actor.pose in ("loaf", "lie") and random.random() < 0.006:
                    self._spawn_particles(actor.x + 30, actor.y - 130, "zzz_bubble", 1)

        for pt in self.particles:
            self._draw_particle(draw, pt)

        self._draw_emote(img, self.cat1)
        if self.partner_enabled:
            self._draw_emote(img, self.cat2)

        vis_top = self._visible_top_y()
        hud_top_y = max(8, vis_top + 8)

        # Draw speech bubble before toy HUD and purr ring / hover bar so controls stay on top
        self._last_bubble_box = (0, 0, 0, 0)
        if self.bubble_timer > 0.0 and self.bubble_text:
            tail_off = 0
            if self.partner_enabled and self.bubble_speaker == "cat1":
                tail_off = int(self.cat1.x - self.WIN_W / 2.0)
            elif self.partner_enabled and self.bubble_speaker == "cat2":
                tail_off = int(self.cat2.x - self.WIN_W / 2.0)
            b_img = self._get_bubble_image(self.bubble_text, tail_offset_x=tail_off)
            elapsed = max(0.0, self.bubble_total - self.bubble_timer)
            pop_t = min(1.0, elapsed / 0.22)
            pop = self._ease_out_back(pop_t)
            fade = min(1.0, self.bubble_timer / 0.35)
            b_alpha = min(1.0, elapsed / 0.10) * fade
            pop_y_off = int((1.0 - min(1.0, pop_t)) * 9.0)
            if abs(pop - 1.0) > 0.02:
                sw = min(self.WIN_W, max(24, int(b_img.width * max(0.65, min(1.08, pop)))))
                sh = max(14, int(b_img.height * (sw / float(max(1, b_img.width)))))
                b_img = b_img.resize((sw, sh), _RES.BILINEAR)
            if b_alpha < 0.99:
                br, bg, bb, ba = b_img.split()
                ba = ba.point(lambda v: int(v * b_alpha))
                b_img = Image.merge("RGBA", (br, bg, bb, ba))
            min_vis_y = max(2, vis_top + 4)
            if self.toy.mode in ("laser", "feather", "fish_catch"):
                min_vis_y = max(min_vis_y, hud_top_y + 30)
            bx_pos = (self.WIN_W - b_img.width) // 2
            by = max(min_vis_y, 62 - b_img.height) + pop_y_off
            by = max(0, min(self.WIN_H - b_img.height - 2, by))
            img.alpha_composite(b_img, (bx_pos, by))
            self._last_bubble_box = (bx_pos, by, bx_pos + b_img.width, by + b_img.height)

        # Render two-choice micro-quiz buttons right below active quiz bubble
        self._quiz_boxes = ((0, 0, 0, 0), (0, 0, 0, 0))
        if self._quiz_active is not None and not self.toy.mode and not self._dialog_open:
            qd = ImageDraw.Draw(img, "RGBA")
            th = self._get_theme()
            q_y = (self._last_bubble_box[3] + 5) if self._last_bubble_box[3] > 0 else max(48, vis_top + 48)
            btn_w, btn_h, q_gap = 92, 24, 14
            start_qx = (self.WIN_W - (btn_w * 2 + q_gap)) // 2
            cur_pt = self._cursor_local_pt
            qboxes = []
            for qi, lbl in enumerate((str(self._quiz_active["a"]), str(self._quiz_active["b"]))):
                qx1 = start_qx + qi * (btn_w + q_gap)
                qx2, qy2 = qx1 + btn_w, q_y + btn_h
                hov = cur_pt is not None and qx1 <= cur_pt[0] <= qx2 and q_y <= cur_pt[1] <= qy2
                fill_c = (255, 198, 128, 248) if hov else (th.card_bg[0], th.card_bg[1], th.card_bg[2], 242)
                ol_c = (232, 126, 62, 255) if hov else th.card_border
                fg_c = (74, 42, 18, 255) if hov else th.digit_fg
                qd.rounded_rectangle((qx1, q_y, qx2, qy2), radius=12, fill=fill_c, outline=ol_c, width=2)
                qd.text(((qx1 + qx2) // 2, (q_y + qy2) // 2), lbl, fill=fg_c, font=self.font_tip, anchor="mm")
                qboxes.append((qx1, q_y, qx2, qy2))
            self._quiz_boxes = (qboxes[0], qboxes[1])

        if self.toy.active:
            self.toy.render_to(img, self.font_hud, top_y=hud_top_y, cursor_local=self._cursor_local_pt)

        # Render floating feedback texts (+coins, COMBO x5!, etc.)
        if self._float_texts:
            fd = ImageDraw.Draw(img, "RGBA")
            for ft in self._float_texts:
                prog = 1.0 - max(0.0, min(1.0, ft["life"] / max(0.05, ft["max_life"])))
                alpha = max(0, min(255, int(255 * (1.0 - prog ** 1.6))))
                col_rgb = ft["color"]
                fx, fy = int(ft["x"]), int(ft["y"])
                fd.text((fx + 1, fy + 1), str(ft["text"]), fill=(24, 20, 28, int(alpha * 0.7)), font=self.font_hud, anchor="mm")
                fd.text((fx, fy), str(ft["text"]), fill=(col_rgb[0], col_rgb[1], col_rgb[2], alpha), font=self.font_hud, anchor="mm")

        self._draw_hover_bar_and_fx(img, bubble_box=self._last_bubble_box, vis_top=vis_top)

        eff_style = self._effective_card_style()
        if eff_style != "hidden":
            pill_img = self._get_countdown_pill_image()
            px = (self.WIN_W - pill_img.width) // 2
            py = 204
            img.alpha_composite(pill_img, (px, py))
            self._draw_card_live_fx(img, px, py, eff_style)

        self._push_rgba_to_window(img)

    def _health_enabled(self) -> 'list[str]':
        flags = self.cfg.data.get("health_reminders") or {}
        return [k for k in HEALTH_CATEGORIES if flags.get(k, True)]

    def _next_health_category(self) -> 'str':
        enabled = self._health_enabled()
        if not enabled:
            return ""
        if self._health_queue != enabled:
            self._health_queue = list(enabled)
            self._health_index = 0
        cat = self._health_queue[self._health_index % len(self._health_queue)]
        self._health_index += 1
        return cat

    def _finish_pomo_focus(self) -> 'None':
        self.pomo_active = False
        self.pomo_remaining = 0.0
        every = int(self.cfg.data.get("pomo_long_break_every", 4) or 0)
        short_min = max(1, int(self.cfg.data.get("pomo_break_min", 5)))
        long_min = max(1, int(self.cfg.data.get("pomo_long_break_min", 15)))
        today = datetime.now().strftime("%Y-%m-%d")
        if self.pomo_rounds_date != today:
            self.pomo_rounds_date = today
            self.pomo_rounds_done_today = 0
            self.pomo_round = 0
        self.pomo_round += 1
        self.pomo_rounds_done_today += 1
        self.pomo_long_break = bool(every > 0 and self.pomo_round % every == 0)
        break_min = long_min if self.pomo_long_break else short_min
        self.pomo_on_break = True
        self.pomo_break_total = self.pomo_break_remaining = float(break_min * 60)
        self.pomo_paused = False
        binding = self.poses.binding("pomo_done")
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
        self._apply_binding_pose(binding, actors)
        self._spawn_binding_particles(binding, actors)
        ctx = self._phrase_ctx(min=int(self.cfg.data.get("pomodoro_min", 25)), break_min=break_min, rounds=self.pomo_round, round=self.pomo_round)
        msg = self.phrases.pick("pomo_long_break" if self.pomo_long_break else "pomo_done", ctx, fallback_keys=["pomo_done"], fallback_text="专注完成啦！休息 {break_min} 分钟吧~")
        self._show_bubble(msg, 5.5, force=True, priority=85)
        self.cat1.trigger_emote("confetti", 2.6)
        self._spawn_particles(self.cat1.x, self.cat1.y - 150, "confetti", 12)
        self.pet_state.apply_event("pomo_done")
        earned = self.life.record_event("pomo_done")
        if earned > 0:
            self.life.save()
        self._check_badges()
        self._pill_cache_key = None
        self._update_countdown()

    def _finish_pomo_break(self) -> 'None':
        self.pomo_on_break = self.pomo_long_break = self.pomo_paused = False
        self.pomo_break_remaining = 0.0
        binding = self.poses.binding("pomo_break_done")
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
        self._apply_binding_pose(binding, actors)
        self._spawn_binding_particles(binding, actors)
        self._show_bubble(self._binding_phrase(binding, "pomo_break_done", ctx=self._phrase_ctx()), 4.5, force=True, priority=85)
        self._pill_cache_key = None
        self._update_countdown()

    def _start_pomo(self) -> 'None':
        mins = max(1, int(self.cfg.data.get("pomodoro_min", 25)))
        self.pomo_total = self.pomo_remaining = float(mins * 60)
        self.pomo_active = True
        self.pomo_on_break = self.pomo_long_break = self.pomo_paused = False
        msg = self.phrases.pick("pomo_start", self._phrase_ctx(min=mins), fallback_text="番茄钟启动！专注 {min} 分钟。")
        self._show_bubble(msg, 3.4, force=True, priority=80)
        self._pill_cache_key = None
        self._update_countdown()

    def _stop_pomo(self) -> 'None':
        was_active = self.pomo_active or self.pomo_on_break
        self.pomo_active = self.pomo_on_break = self.pomo_long_break = self.pomo_paused = False
        self.pomo_remaining = self.pomo_break_remaining = 0.0
        if was_active:
            self._show_bubble(self.phrases.pick("pomo_stop", self._phrase_ctx(), fallback_text="已结束本次番茄钟，随时可以重新开始哦"), 2.6, force=True, priority=80)
        self._pill_cache_key = None
        self._update_countdown()

    def _toggle_pomo_pause(self) -> 'None':
        if not (self.pomo_active or self.pomo_on_break):
            return
        self.pomo_paused = not self.pomo_paused
        self._pill_cache_key = None
        self._update_countdown()

    def _step_timers(self, dt: 'float') -> 'None':
        if self.temp_card_timer > 0.0:
            self.temp_card_timer = max(0.0, self.temp_card_timer - dt)

        if (self.pomo_active or self.pomo_on_break) and not self.pomo_paused:
            if self.pomo_active:
                self.pomo_remaining -= dt
                if self.pomo_remaining <= 0.0:
                    self._finish_pomo_focus()
            elif self.pomo_on_break:
                self.pomo_break_remaining -= dt
                if self.pomo_break_remaining <= 0.0:
                    self._finish_pomo_break()

        water_min = int(self.cfg.data.get("water_reminder_min", 45))
        health_phase = self.current_phase.startswith("working") or (self.current_phase == "off_work" and not self.clocked_out_today and not self.is_rest_day)
        if not self._health_enabled():
            self.water_timer = float(water_min) * 60.0 if water_min > 0 else 0.0
        elif water_min > 0 and health_phase and not self._is_quiet():
            self.water_timer -= dt
            if self.water_timer <= 0.0:
                binding = self.poses.binding("health_reminder")
                actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
                self._apply_binding_pose(binding, actors)
                self._spawn_binding_particles(binding, actors)
                cat = self._next_health_category()
                msg = self.phrases.pick(HEALTH_PHRASE_KEYS.get(cat, "water_reminder"), self._phrase_ctx(health_kind=cat or "water"), fallback_keys=["water_reminder"])
                self._show_bubble(msg, 5.0, priority=70)
                self.water_timer = float(water_min) * 60.0

        if self.partner_enabled and not self._is_quiet():
            self.duo_theater_timer -= dt
            if self.duo_theater_timer <= 0.0:
                scene = random.choice([("fishing", "loaf"), ("play", "play"), ("sleep", "sleep"), ("lie", "loaf")])
                self.cat1.trigger_react(0.8, temp_pose=scene[0], temp_pose_dur=14.0)
                self.cat2.trigger_react(0.8, temp_pose=scene[1], temp_pose_dur=14.0)
                em1, em2 = random.choice([("heart_pop", "heart_pop"), ("question", "music_note"), ("sparkle", "heart_pop")])
                self.cat1.trigger_emote(em1, 2.4)
                self.cat2.trigger_emote(em2, 2.4)
                self._spawn_particles(self.WIN_W / 2.0, self.CAT_BASELINE_Y - 110, "heart", 3)
                self._show_bubble(self.phrases.pick("duo_theater", self._phrase_ctx()), 4.5, priority=30)
                self.duo_theater_timer = random.uniform(30.0, 50.0)

        grace_sec = max(0, int(self.cfg.data.get("overtime_grace_min", 5))) * 60
        if self.is_overtime_unclocked and self.overtime_seconds > grace_sec:
            if self._user_idle_sec < int(self.cfg.data.get("idle_away_sec", 600)):
                self._overtime_active_sec += dt
            self.overtime_heartbeat_timer -= dt
            if self.overtime_heartbeat_timer <= 0.0:
                self._sync_unclocked_heartbeat()
                self.overtime_heartbeat_timer = 60.0

            nudge_min = int(self.cfg.data.get("overtime_nudge_min", 30))
            if nudge_min > 0 and not self._is_quiet():
                self.overtime_nudge_timer -= dt
                if self.overtime_nudge_timer <= 0.0:
                    binding = self.poses.binding("overtime_nudge")
                    actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
                    self._apply_binding_pose(binding, actors)
                    self._spawn_binding_particles(binding, actors)
                    self._show_bubble(self._binding_phrase(binding, "overtime_nudge", ctx=self._phrase_ctx()), 5.0, priority=60)
                    self.overtime_nudge_timer = float(nudge_min) * 60.0

    def _in_sleep_hours(self, now: 'datetime | None' = None) -> 'bool':
        now = now or datetime.now()
        hours = self._routine.get("sleep_hours") if isinstance(self._routine, dict) else None
        if not (isinstance(hours, list) and len(hours) == 2):
            return False
        return cat_custom.in_time_range(now.strftime("%H:%M"), hours[0], hours[1])

    def _current_idle_pool(self, partner: 'bool' = False) -> 'list[dict[str, Any]]':
        if self._user_away:
            return [{"pose": "loaf" if self.docked_now else "sleep", "weight": 1.0}]
        if self.current_phase == "rest_day":
            ctx = "rest_day"
        elif self.docked_now:
            ctx = "docked"
        elif self._in_sleep_hours():
            ctx = "night"
        elif self.current_phase in ("before_work", "working_soon", "off_work") and self.poses.idle_pools.get(self.current_phase):
            ctx = self.current_phase
        else:
            ctx = "free"
        if partner and self.partner_rt is not None:
            return self.partner_rt.poses.pool(ctx)
        return self._default_pose_book.pool(ctx) if partner else self.poses.pool(ctx)

    def _weighted_pool(self, pool: 'list[dict[str, Any]]') -> 'list[dict[str, Any]]':
        try:
            energy = float(self._personality.get("energy", 0.6))
            laziness = float(self._personality.get("laziness", 0.4))
        except (TypeError, ValueError):
            energy, laziness = 0.6, 0.4
        out = []
        for item in pool:
            pose = str(item.get("pose") or "sit")
            weight = max(0.1, float(item.get("weight", 1.0)))
            if pose in ("play", "fishing", "peek"):
                weight *= (0.5 + energy)
            if pose in ("sleep", "loaf", "lie"):
                weight *= (0.5 + laziness)
            out.append({"pose": pose, "weight": max(0.1, weight)})
        return out

    def _on_user_return(self) -> 'None':
        self.idle_nudge_timer = random.uniform(480.0, 720.0)
        if self._is_quiet() or not bool(self._routine.get("greet_on_return", True)):
            return
        now_ts = time.time()
        binding = self.poses.binding("return_greet")
        if now_ts - float(self._last_aff_ts.get("greet", 0.0)) < max(5.0, float(binding.get("cooldown_sec", 5.0))):
            return
        self._last_aff_ts["greet"] = now_ts
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
        self._apply_binding_pose(binding, actors)
        self._spawn_binding_particles(binding, actors)
        self._show_bubble(self._binding_phrase(binding, "return_greet", ctx=self._phrase_ctx()), 3.2, priority=60)

    def _step_needs_and_chains(self, dt: 'float') -> 'None':
        """Advance gentle anti-anxiety needs & trigger natural behavior chains."""
        self.pet_state.step(dt, is_sleeping=(self.cat1.pose == "sleep"), phase=self._ctx_phase())
        self.pet_state.last_ts = time.time()
        self._needs_save_timer -= dt
        if self._needs_save_timer <= 0.0:
            self._needs_save_timer = 300.0
            cur = (self.pet_state.satiety, self.pet_state.mood, self.pet_state.energy)
            prev = getattr(self, "_last_saved_needs", cur)
            if max(abs(cur[0] - prev[0]), abs(cur[1] - prev[1]), abs(cur[2] - prev[2])) >= 0.5:
                self._last_saved_needs = cur
                self.cfg.data["pet_state"] = self.pet_state.to_dict()
                self.cfg.save()

        for k in list(self._chain_cd.keys()):
            if self._chain_cd[k] > 0.0:
                self._chain_cd[k] = max(0.0, self._chain_cd[k] - dt)

        if self._user_away or self._is_quiet() or self.cfg.data.get("mood_mode", "auto") != "auto":
            return
        # Don't interrupt active plans or high-priority bubbles
        if self.cat1._plan or self.bubble_timer > 0.5:
            return
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])

        # 1. Final 5 minutes before off-work: excited hype
        today = datetime.now().strftime("%Y-%m-%d")
        if (
            self.current_phase == "working_soon"
            and 0 < self.remaining_seconds <= 300
            and not self.clocked_out_today
            and self._last_hype_date != today
        ):
            self._last_hype_date = today
            b = self.poses.binding("work_soon_hype")
            self._apply_binding_pose(b, actors)
            self._spawn_binding_particles(b, actors)
            self.cat1.trigger_emote("sparkle", 2.6)
            self._show_bubble(self._binding_phrase(b, "working_soon", fallback_keys=["offwork_milestone"], ctx=self._phrase_ctx()), 3.8, priority=65)
            return

        # 2. Unclocked overtime care: warm coffee emote
        if self.is_overtime_unclocked and self._chain_cd["ot_coffee"] <= 0.0:
            self._chain_cd["ot_coffee"] = 180.0
            b = self.poses.binding("overtime_coffee")
            self._apply_binding_pose(b, actors)
            self._spawn_binding_particles(b, actors)
            self.cat1.trigger_emote("coffee", 2.8)
            return

        # 3. Gentle hunger nudge (no penalty, just cute asking)
        if self.pet_state.satiety < 38.0 and self.cat1.pose != "sleep" and self._chain_cd["hungry"] <= 0.0:
            self._chain_cd["hungry"] = 240.0
            b = self.poses.binding("hungry_nudge")
            self._apply_binding_pose(b, [self.cat1])
            self._spawn_binding_particles(b, [self.cat1])
            self.cat1.trigger_emote("fish_crave", 2.8)
            self._show_bubble(self._binding_phrase(b, "hungry_nudge", fallback_keys=["idle_nudge"], ctx=self._phrase_ctx()), 3.6, priority=38)
            return

        # 4. Gentle sleepy yawn chain when energy is low
        if self.pet_state.energy < 35.0 and self.cat1.pose not in ("sleep", "eat", "play") and self._chain_cd["sleepy"] <= 0.0:
            self._chain_cd["sleepy"] = 300.0
            b = self.poses.binding("sleepy_yawn")
            self._apply_binding_pose(b, [self.cat1])
            self.cat1.trigger_emote("zzz_bubble", 2.8)
            self._show_bubble(self._binding_phrase(b, "sleepy_yawn", fallback_keys=["idle_nudge"], ctx=self._phrase_ctx()), 3.6, priority=32)

    def _on_tick(self) -> 'None':
        now_perf = time.perf_counter()
        dt = min(0.1, max(0.004, now_perf - self._last_tick))
        self._last_tick = now_perf
        self._last_wall_tick = time.time()
        self._anim_clock += dt

        if self._digit_pop_timer > 0.0:
            self._digit_pop_timer = max(0.0, self._digit_pop_timer - dt)
        if self._blush_timer > 0.0:
            self._blush_timer = max(0.0, self._blush_timer - dt)
        if self._float_texts:
            self._float_texts = [
                {"x": ft["x"], "y": ft["y"] - 28.0 * dt, "text": ft["text"], "color": ft["color"],
                 "life": ft["life"] - dt, "max_life": ft["max_life"]}
                for ft in self._float_texts if (ft["life"] - dt) > 0.0
            ]

        self._user_idle_sec = get_idle_seconds()
        away_sec = int(self.cfg.data.get("idle_away_sec", 600))
        if self._user_idle_sec >= away_sec:
            self._user_away = True
        elif self._user_idle_sec < 3.0 and self._user_away:
            self._user_away = False
            self._on_user_return()

        if self._quiz_active is not None:
            self._quiz_timer -= dt
            if self._quiz_timer <= 0.0:
                self._quiz_active = None
                self._quiz_boxes = ((0, 0, 0, 0), (0, 0, 0, 0))
        elif not self._user_away and not self._is_quiet() and not self.toy.mode and not self._dialog_open and self.current_phase.startswith("working"):
            self._quiz_cd -= dt
            if self._quiz_cd <= 0.0:
                self._trigger_quiz_action()
                self._quiz_cd = random.uniform(1500.0, 2400.0)
        # Companion active-typing/mouse reward every 20 minutes (zero keyboard hook)
        if not self._user_away and self._user_idle_sec < 30.0 and self.current_phase.startswith("working"):
            self._active_work_sec += dt
            if self._active_work_sec >= 1200.0:
                self._active_work_sec = 0.0
                self.life.add_coins(2)
                self.life.data["traits"]["focused"] = int(self.life.data["traits"].get("focused", 0)) + 1
                self.life.save()
                self._spawn_particles(self.cat1.x, self.cat1.y - 140, "star", 4)
                self._spawn_float_text(self.cat1.x, self.cat1.y - 150, "+2 陪伴币", (255, 224, 96))
                self._check_badges()
        # Occasional autonomous Easter-egg talent show once talents are unlocked
        if (not self._user_away and not self._is_quiet() and not self.toy.mode
                and self._quiz_active is None and not self._dialog_open
                and self.cat1.pose != "sleep" and not self.cat1._plan and self.bubble_timer <= 0.0):
            self._talent_cd -= dt
            if self._talent_cd <= 0.0:
                self._talent_cd = random.uniform(900.0, 1500.0)
                talents = self.life.unlocked_talents()
                if talents:
                    self._perform_talent_action(random.choice(talents)["id"])

        if self._pending_click is not None:
            deadline, lx, ly = self._pending_click
            if time.perf_counter() >= deadline:
                self._pending_click = None
                self._handle_click(lx, ly)

        self._persona_check_timer -= dt
        if self._persona_check_timer <= 0.0:
            self._persona_check_timer = 2.0
            self._check_persona_reload()

        self._step_timers(dt)
        self._step_needs_and_chains(dt)

        sec_now = int(now_perf)
        if sec_now != self.last_countdown_sec:
            self.last_countdown_sec = sec_now
            self.prompt_timer -= 1.0
            self._update_countdown()
            if self.display_time != self._last_display_time:
                old_p = self._last_display_time.split(":") if self._last_display_time else ["", "", ""]
                new_p = self.display_time.split(":")
                if len(old_p) == 3 and len(new_p) == 3:
                    self._digit_pop_mask = (old_p[0] != new_p[0], old_p[1] != new_p[1], old_p[2] != new_p[2])
                else:
                    self._digit_pop_mask = (True, True, True)
                self._digit_pop_timer = 0.18
                self._last_display_time = self.display_time

        self._update_window_docking(dt)
        if self.hidden_for_fullscreen:
            self._update_timer_cadence()
            return

        mood_mode = self.cfg.data.get("mood_mode", "auto")
        if mood_mode != "auto":
            forced_pose: 'str | None' = mood_mode
            pool1 = pool2 = None
        else:
            forced_pose = None
            pool1 = self._weighted_pool(self._current_idle_pool())
            pool2 = self._weighted_pool(self._current_idle_pool(partner=True)) if self.partner_enabled else None
        # Live cursor awareness (subtle gaze/lean, purr-charge burst, hover micro-bar & toys)
        if not self._dragging:
            try:
                cur_pos = self._get_cursor_screen_pos()
                if cur_pos is not None:
                    cur_x, cur_y = cur_pos
                    lx = cur_x - int(self.win_x)
                    ly = cur_y - int(self.win_y)
                    self._cursor_local_pt = (float(lx), float(ly))
                    self.cat1.set_cursor_local(lx, ly, active=not self._user_away)
                    if self.partner_enabled:
                        self.cat2.set_cursor_local(lx, ly, active=not self._user_away)
                    if self._hover_purr_cd > 0.0:
                        self._hover_purr_cd = max(0.0, self._hover_purr_cd - dt)
                    over_cat1 = self._point_in_box(lx, ly, self.cat1_box)
                    over_cat2 = self.partner_enabled and self._point_in_box(lx, ly, self.cat2_box)
                    over_cat = over_cat1 or over_cat2
                    over_bar = any(self._point_in_box(lx, ly, b) for b in self._hover_btn_boxes.values())
                    if (self.life.data.get("hover_bar_enabled", True) and (over_cat or over_bar)
                            and not self._user_away and not self.toy.mode and not self._dialog_open):
                        self._hover_over_sec += dt
                        self._hover_leave_sec = 0.0
                        if self._hover_over_sec >= 0.35:
                            self._hover_bar_alpha = min(1.0, self._hover_bar_alpha + dt * 5.0)
                    else:
                        self._hover_leave_sec += dt
                        if self._hover_leave_sec >= 0.45 or self.toy.mode or self._dialog_open:
                            self._hover_over_sec = 0.0
                            self._hover_bar_alpha = max(0.0, self._hover_bar_alpha - dt * 4.5)

                    target_cat = self.cat1 if over_cat1 else self.cat2
                    can_rub = (
                        over_cat
                        and self._hover_prev_pt is not None
                        and not self.toy.mode
                        and not self._dialog_open
                        and self._hover_purr_cd <= 0.0
                        and target_cat.pose != "sleep"
                    )
                    if can_rub:
                        step_d = math.hypot(cur_x - self._hover_prev_pt[0], cur_y - self._hover_prev_pt[1])
                        if 2.0 <= step_d <= 65.0:
                            self._purr_target = "cat1" if over_cat1 else "cat2"
                            rub_zone = target_cat.hit_zone(lx, ly)
                            rub_mul = 1.35 if rub_zone == "body" else 1.0
                            self._hover_rub_dist += step_d * rub_mul
                            self._purr_charge = min(1.0, self._hover_rub_dist / 190.0)
                            if self._purr_charge >= 1.0:
                                self._hover_rub_dist = 0.0
                                self._purr_charge = 0.0
                                self._hover_purr_cd = 6.5
                                target_cat.trigger_purr(2.4)
                                target_cat.trigger_emote("heart_pop", 2.2)
                                self._trigger_blush("cat1" if over_cat1 else "cat2", 2.8)
                                target_cat.nudge_impulse(tilt_impulse=random.choice((-14.0, 14.0)), squish_impulse=2.4, hop_impulse=-40.0)
                                self._spawn_particles(target_cat.x, target_cat.y - 144, "heart", 5)
                                self._spawn_particles(target_cat.x + 14, target_cat.y - 148, "music", 2)
                                coins = self.life.record_event("purr_burst")
                                self._spawn_float_text(target_cat.x, target_cat.y - 156, "呼噜暴击! +%d币" % coins, (255, 136, 178))
                                self._award_affection("pet", 2, cooldown=0.0, daily_limit=30)
                                self._show_bubble("呼噜大爆发！太舒服啦喵~ (+%d 币)" % coins, 2.8, force=True, priority=62)
                                self._check_badges()
                        else:
                            self._hover_rub_dist = max(0.0, self._hover_rub_dist - dt * 55.0)
                            self._purr_charge = max(0.0, self._hover_rub_dist / 190.0)
                    else:
                        self._hover_rub_dist = max(0.0, self._hover_rub_dist - dt * 95.0)
                        self._purr_charge = max(0.0, self._hover_rub_dist / 190.0)
                    self._hover_prev_pt = (cur_x, cur_y)
            except Exception:
                pass

        # Step interactive desktop toys / mini-game
        if self.toy.active:
            hud_top_y = max(8, self._visible_top_y() + 8)
            events = self.toy.step(dt, self._cursor_local_pt, self.cat1, self.WIN_W, top_y=hud_top_y)
            for ev in events:
                etype = ev.get("type")
                if etype == "laser_hit":
                    self._spawn_particles(float(ev["x"]), float(ev["y"]), "star", 4)
                    earned = self.life.record_event("laser_hit")
                    if earned > 0:
                        self._spawn_float_text(float(ev["x"]), float(ev["y"]) - 18, "+%d 币" % earned, (255, 224, 96))
                elif etype == "laser_end":
                    self._end_toy_cleanup()
                    self.life.save()
                    self._show_bubble("追激光好过瘾！共扑中 %d 次喵~" % int(ev.get("hits", 0)), 3.2, force=True, priority=70)
                    self._check_badges()
                elif etype == "feather_hit":
                    self._spawn_particles(float(ev["x"]), float(ev["y"]), "star", 5)
                    earned = self.life.record_event("feather_hit")
                    lbl = "击中! +%d币" % earned if earned > 0 else "击中!"
                    # Place float text above cat head clear of wand string
                    self._spawn_float_text(self.cat1.x, self.cat1.y - 150.0, lbl, (156, 240, 192))
                    self._check_badges()
                elif etype == "feather_end":
                    self._end_toy_cleanup()
                    self.life.save()
                    self._show_bubble("羽毛逗猫棒超好玩！扑中 %d 次喵~" % int(ev.get("hits", 0)), 3.2, force=True, priority=70)
                    self._check_badges()
                elif etype == "snack_caught":
                    self._finish_snack_catch(str(ev.get("snack_id", "dried_fish")))
                elif etype == "fish_caught":
                    pkind = "star" if ev.get("kind") == "gold" else "fish"
                    self._spawn_particles(float(ev["x"]), float(ev["y"]), pkind, 2)
                    combo = int(ev.get("combo", 1))
                    mult = int(ev.get("mult", 1))
                    pts = int(ev.get("pts", 1))
                    if ev.get("fever_start"):
                        self._spawn_float_text(self.WIN_W / 2.0, 68.0, "黄金鱼雨!", (255, 214, 72))
                        self._spawn_particles(self.WIN_W / 2.0, 80.0, "confetti", 10)
                    elif mult >= 2 or combo >= 3:
                        self._spawn_float_text(float(ev["x"]), float(ev["y"]) - 18, "x%d +%d" % (combo, pts), (255, 224, 96))
                elif etype == "boot_hit":
                    self._spawn_float_text(float(ev["x"]), float(ev["y"]) - 14, "连击清零", (255, 138, 128))
                elif etype == "fish_end":
                    score = int(ev.get("score", 0))
                    best_c = int(ev.get("best_combo", 0))
                    self._end_toy_cleanup()
                    coins, is_best = self.life.record_fish_game(score, best_combo=best_c)
                    best_tag = " 新纪录！" if is_best else ""
                    self._spawn_particles(self.cat1.x, self.cat1.y - 150, "confetti", 10)
                    self.cat1.trigger_emote("confetti", 2.4)
                    self._spawn_float_text(self.cat1.x, self.cat1.y - 148, "+%d 币" % coins, (255, 224, 96))
                    self._show_bubble("接鱼得分 %d！+%d 小鱼干币%s" % (score, coins, best_tag), 4.2, force=True, priority=85)
                    self._check_badges()
                elif etype == "catnip_spark":
                    self._spawn_particles(float(ev["x"]), float(ev["y"]), "confetti", 2)

        switch_sec = self.poses.switch_sec
        can_stroll = (not self.docked_now) and (not self.partner_enabled) and (mood_mode == "auto") and (not self.toy.active)
        self.cat1.update(dt, forced_pose, pool1, switch_sec, allow_stroll=can_stroll)
        if self.partner_enabled:
            self.cat2.update(dt, forced_pose, pool2, switch_sec, allow_stroll=False)

        self.particles = [
            Particle(
                pt.x + pt.vx * dt, pt.y + pt.vy * dt,
                pt.vx * max(0.0, 1.0 - dt * 0.9), pt.vy,
                pt.kind, pt.life - dt, pt.max_life, pt.phase, pt.scale,
            )
            for pt in self.particles if (pt.life - dt) > 0.0
        ]

        if self.bubble_timer > 0.0:
            self.bubble_timer = max(0.0, self.bubble_timer - dt)
            if self.bubble_timer <= 0.0:
                self.bubble_priority = 0

        if not self._user_away and not self._is_quiet() and self.current_phase.startswith("working"):
            self.idle_nudge_timer -= dt
            if self.idle_nudge_timer <= 0.0:
                binding = self.poses.binding("idle_nudge")
                actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
                self._apply_binding_pose(binding, actors)
                self._show_bubble(self._binding_phrase(binding, "idle_nudge", ctx=self._phrase_ctx()), 3.5, priority=30)
                self.idle_nudge_timer = random.uniform(480.0, 720.0)

        self._render_frame()
        self._update_timer_cadence()

    def _point_in_box(self, x: 'int', y: 'int', box: 'tuple[int, int, int, int]') -> 'bool':
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def _feed_fish_action(self) -> 'None':
        today = datetime.now().strftime("%Y-%m-%d")
        if self.cfg.data.get("fed_today_date") != today:
            self.cfg.data["fed_today_date"] = today
            self.cfg.data["fed_today_count"] = 0
        cur_count = int(self.cfg.data.get("fed_today_count", 0))
        feed_b = self.poses.binding("feed")
        limit = 5 if feed_b.get("daily_limit") is None else int(feed_b.get("daily_limit"))
        full = limit > 0 and cur_count >= limit
        count = cur_count if full else (cur_count + 1)
        self.cfg.data["fed_today_count"] = count
        binding = self.poses.binding("feed_full") if full else feed_b
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
        self._apply_binding_pose(binding, actors)
        self._spawn_binding_particles(binding, actors)

        ctx = self._phrase_ctx(fish_count=count, delta=int(binding.get("affection", 0) or 0))
        msg = self._binding_phrase(binding, "feed_full" if full else "feed_fish", fallback_keys=["feed_full", "feed_fish"], ctx=ctx)
        self._show_bubble(msg, 3.2, priority=55)
        if not full:
            self._award_affection("feed", int(binding.get("affection", 3) or 0))
            self.pet_state.apply_event("feed")
            self.life.record_event("feed")
            self.cat1.trigger_emote("heart_pop", 2.2)
            # If cat is sleepy after eating, append cozy loafing at the end of eat -> groom
            if self.pet_state.energy < 42.0:
                self.cat1.trigger_plan([("eat", 3.8), ("groom", 2.2), ("loaf", 3.5)])
        else:
            self.cat1.trigger_emote("sweat", 1.8)
        self.cfg.data["pet_state"] = self.pet_state.to_dict()
        self._pill_cache_key = None
        self.cfg.save()

    def _hide_hover_and_purr(self) -> 'None':
        """Reset hover toolbar and purr-charge state cleanly."""
        self._hover_over_sec = 0.0
        self._hover_leave_sec = 0.0
        self._hover_bar_alpha = 0.0
        self._hover_btn_boxes = {}
        self._purr_charge = 0.0
        self._hover_rub_dist = 0.0
        self._last_purr_box = (0, 0, 0, 0)

    def _end_toy_cleanup(self) -> 'None':
        """Restore cat actor pose, orientation, and target position after any toy/game."""
        self.cat1._plan = []
        self.cat1.override_pose = None
        self.cat1.override_timer = 0.0
        self.cat1.facing_flip = False
        self.cat1._stroll_offset = 0.0
        self._sync_partner_positions()

    def _spawn_float_text(self, x: 'float', y: 'float', text: 'str', color: 'tuple[int, int, int]' = (255, 224, 96)) -> 'None':
        fx = float(x)
        fy = float(y)
        # Keep float texts clear of tall sit/curious ears & head accessories when centered above cat1
        if not self.toy.mode and abs(fx - self.cat1.x) < 34.0 and 46.0 <= fy <= 98.0:
            fx = max(56.0, self.cat1.x - 66.0)
            fy = max(72.0, fy)
        self._float_texts.append({
            "x": max(46.0, min(self.WIN_W - 46.0, fx)),
            "y": max(34.0, fy),
            "text": str(text),
            "color": color,
            "life": 1.15,
            "max_life": 1.15,
        })
        if len(self._float_texts) > 8:
            self._float_texts = self._float_texts[-8:]

    def _trigger_blush(self, target: 'str' = "cat1", duration: 'float' = 2.4) -> 'None':
        self._blush_target = target if target in ("cat1", "cat2", "both") else "cat1"
        self._blush_timer = max(self._blush_timer, float(duration))

    def _check_badges(self) -> 'None':
        newly = self.life.check_and_award_badges()
        if newly:
            b = newly[0]
            self._spawn_particles(self.cat1.x, self.cat1.y - 150, "confetti", 10)
            self._spawn_float_text(self.cat1.x, self.cat1.y - 160, "徽章! +%d币" % int(b["reward"]), (255, 214, 72))
            self._show_bubble("解锁徽章「%s」！+%d 小鱼干币" % (b["name"], int(b["reward"])), 3.8, force=True, priority=86)

    def _toggle_feather_action(self) -> 'None':
        if self.toy.mode == "feather":
            hits = self.toy.stop_feather()
            self._end_toy_cleanup()
            self.life.save()
            self._show_bubble("收起羽毛逗猫棒啦，扑中 %d 次喵~" % hits, 2.4, force=True, priority=75)
            self._render_frame()
        else:
            if self.toy.mode == "fish_catch":
                self._stop_fish_game_action()
            elif self.toy.mode == "laser":
                self.toy.stop_laser()
                self._end_toy_cleanup()
            self._quiz_active = None
            self._hide_hover_and_purr()
            self.cat1._stroll_offset = 0.0
            self.toy.start_feather(25.0)
            self.cat1.trigger_plan([("play", 25.0)])
            self._show_bubble("羽毛棒启动！左键甩动，点×或右键退出", 2.4, force=True, priority=78)
            self._render_frame()

    def _trigger_quiz_action(self) -> 'None':
        if self.toy.mode:
            return
        q = random.choice(cat_life.MICRO_QUIZ_POOL)
        self._quiz_active = q
        self._quiz_timer = 12.0
        # Position question emote to upper-right below the two choice buttons so it never gets occluded
        self.cat1.trigger_emote("question", 3.2, offset_x=74.0, offset_y=-104.0)
        self._show_bubble(str(q["q"]), 12.0, force=True, priority=80, keep_quiz=True)
        self._render_frame()

    def _answer_quiz_action(self, choice_idx: 'int') -> 'None':
        q = self._quiz_active
        if q is None:
            return
        self._quiz_active = None
        self._quiz_boxes = ((0, 0, 0, 0), (0, 0, 0, 0))
        reply = str(q["ra"] if choice_idx == 0 else q["rb"])
        trait = str(q["ta"] if choice_idx == 0 else q["tb"])
        coins = self.life.record_quiz_answer(trait, coins=4)
        self._trigger_blush("cat1", 2.6)
        self.cat1.nudge_impulse(tilt_impulse=14.0 if choice_idx == 0 else -14.0, squish_impulse=2.4, hop_impulse=-52.0)
        self.cat1.trigger_emote("heart_pop", 2.0)
        self._spawn_particles(self.cat1.x, self.cat1.y - 144, "heart", 5)
        self._spawn_float_text(self.cat1.x, self.cat1.y - 150, "+%d 币" % coins, (255, 224, 96))
        self._show_bubble(reply, 3.6, force=True, priority=82)
        self._check_badges()
        self._render_frame()

    def _perform_talent_action(self, talent_id: 'str') -> 'bool':
        for t in self.life.unlocked_talents():
            if t["id"] == talent_id:
                self.cat1.trigger_plan(list(t["pose_plan"]))
                self.cat1.trigger_emote(str(t["emote"]), 2.8)
                self._trigger_blush("cat1", 3.2)
                for pk in t["particles"]:
                    self._spawn_particles(self.cat1.x, self.cat1.y - 148, str(pk), 7)
                self._show_bubble("才艺秀「%s」：%s" % (t["name"], t["desc"]), 4.0, force=True, priority=85)
                self._render_frame()
                return True
        return False

    def _stop_fish_game_action(self) -> 'None':
        if self.toy.mode != "fish_catch":
            return
        best_c = self.toy.fish_best_combo
        score = self.toy.stop_fish_game()
        self._end_toy_cleanup()
        if score > 0:
            coins, is_best = self.life.record_fish_game(score, best_combo=best_c)
            best_tag = " 新纪录！" if is_best else ""
            self._spawn_particles(self.cat1.x, self.cat1.y - 148, "confetti" if is_best else "star", 8 if is_best else 5)
            self._spawn_float_text(self.cat1.x, self.cat1.y - 146, "+%d 币" % coins, (255, 224, 96))
            self._show_bubble("已结束接鱼！本局得分 %d，+%d 币%s" % (score, coins, best_tag), 3.4, force=True, priority=82)
            self._check_badges()
        else:
            self._show_bubble("已退出接小鱼干小游戏~", 2.2, force=True, priority=75)
        self._render_frame()

    def _toss_snack_action(self, snack_id: 'str' = "dried_fish") -> 'bool':
        if self.toy.mode == "snack_toss":
            return False
        if self.toy.mode == "fish_catch":
            self._stop_fish_game_action()
        elif self.toy.mode == "laser":
            self.toy.stop_laser()
            self._end_toy_cleanup()
            self.life.save()
        elif self.toy.mode == "feather":
            self.toy.stop_feather()
            self._end_toy_cleanup()
            self.life.save()
        self._quiz_active = None
        ok, spec = self.life.use_snack(snack_id)
        if not ok or spec is None:
            self._show_bubble("背包里没有这个零食啦，去「喵星小屋」补货吧~", 2.8, force=True, priority=70)
            return False
        self._hide_hover_and_purr()
        self.cat1._stroll_offset = 0.0
        start_x = 34.0 if self.cat1.x >= self.WIN_W / 2.0 else float(self.WIN_W - 34)
        self.toy.start_snack_toss(snack_id, start_x, 96.0, self.cat1.x, self.cat1.y - 76.0)
        self._show_bubble("接住！抛出一份%s~" % spec["name"], 1.8, force=True, priority=72)
        self._render_frame()
        return True

    def _finish_snack_catch(self, snack_id: 'str') -> 'None':
        spec = cat_life.SNACK_CATALOG.get(snack_id, cat_life.SNACK_CATALOG["dried_fish"])
        self.pet_state.satiety = min(100.0, self.pet_state.satiety + float(spec["satiety"]))
        self.pet_state.mood = min(100.0, self.pet_state.mood + float(spec["mood"]))
        self.cat1.trigger_plan(list(spec["pose_plan"]))
        self.cat1.trigger_emote(str(spec["emote"]), 2.6)
        for pk in spec["particles"]:
            self._spawn_particles(self.cat1.x, self.cat1.y - 148, str(pk), 6)
        if snack_id == "catnip":
            self.toy.trigger_catnip(7.0)
            self._show_bubble("哇哦——快乐猫薄荷！小猫嗨翻起飞啦！", 4.0, force=True, priority=82)
        else:
            if snack_id == "cat_strip":
                self._trigger_blush("cat1", 3.0)
            self._show_bubble("啊呜！一口接住%s，超满足喵~" % spec["name"], 3.2, force=True, priority=78)
        self._spawn_float_text(self.cat1.x, self.cat1.y - 152, "+%d 亲密" % int(spec["affection"]), (255, 168, 198))
        self._award_affection("feed", int(spec["affection"]), cooldown=0.0, daily_limit=30)
        self.cfg.data["pet_state"] = self.pet_state.to_dict()
        self.cfg.save()
        self._check_badges()

    def _toggle_laser_action(self) -> 'None':
        if self.toy.mode == "laser":
            self.toy.stop_laser()
            self._end_toy_cleanup()
            self.life.save()
            self._show_bubble("收起激光笔啦，喘口气~", 2.2, force=True, priority=75)
            self._render_frame()
        else:
            if self.toy.mode == "snack_toss" and self.toy.toss_snack_id:
                self._finish_snack_catch(self.toy.toss_snack_id)
                self.toy.stop_all()
            if self.toy.mode == "fish_catch":
                self._stop_fish_game_action()
            elif self.toy.mode == "feather":
                self.toy.stop_feather()
                self._end_toy_cleanup()
                self.life.save()
            self._quiz_active = None
            self._hide_hover_and_purr()
            self.cat1._stroll_offset = 0.0
            self.toy.start_laser(25.0)
            self.cat1.trigger_plan([("play", 25.0)])
            self._show_bubble("激光笔启动！点×或右键退出", 2.2, force=True, priority=78)
            self._render_frame()

    def _start_fish_game_action(self) -> 'None':
        if self.toy.mode == "fish_catch":
            self._stop_fish_game_action()
            return
        if self.toy.mode == "snack_toss" and self.toy.toss_snack_id:
            self._finish_snack_catch(self.toy.toss_snack_id)
            self.toy.stop_all()
        came_from_play_toy = self.toy.mode in ("laser", "feather")
        if self.toy.mode == "laser":
            self.toy.stop_laser()
            self._end_toy_cleanup()
            self.life.save()
        elif self.toy.mode == "feather":
            self.toy.stop_feather()
            self._end_toy_cleanup()
            self.life.save()
        self._quiz_active = None
        self._hide_hover_and_purr()
        self.cat1._stroll_offset = 0.0
        # Keep the cat's current pose instead of forcing yarn-ball play pose
        mood_mode = str(self.cfg.data.get("mood_mode", "auto"))
        start_pose = mood_mode if (came_from_play_toy and mood_mode != "auto") else (self.cat1.pose or "sit")
        self.toy.start_fish_game(20.0)
        self.cat1.trigger_plan([(start_pose, 20.0)])
        self.cat1._set_pose(start_pose)
        self._show_bubble("移鼠标接小鱼干！点×或右键退出", 2.2, force=True, priority=82)
        self._render_frame()

    def _expedition_action(self) -> 'tuple[bool, str]':
        ok, msg, treasure, is_new = self.life.go_expedition()
        if ok:
            b = self.poses.binding("treasure")
            self._apply_binding_pose(b, [self.cat1])
            self._spawn_particles(self.cat1.x, self.cat1.y - 150, "confetti" if is_new else "star", 10)
            self.cat1.trigger_emote("sparkle" if is_new else "music_note", 2.6)
            self._show_bubble(msg, 4.4, force=True, priority=86)
        else:
            self._show_bubble(msg, 2.8, force=True, priority=76)
        return ok, msg

    def _play_toy_action(self) -> 'None':
        binding = self.poses.binding("play")
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
        self._apply_binding_pose(binding, actors)
        self._spawn_binding_particles(binding, actors)
        self.pet_state.apply_event("play")
        self.life.record_event("play")
        self.cat1.trigger_emote("sparkle", 2.2)
        self._pill_cache_key = None
        added = self._award_affection("play", int(binding.get("affection", 2) or 0), cooldown=float(binding.get("cooldown_sec", 0.0) or 0.0), daily_limit=binding.get("daily_limit"))
        key = "play_tired" if (added == 0 and self.phrases.has_key("play_tired")) else "play_toy"
        self._show_bubble(self._binding_phrase(binding, key, fallback_keys=["play_toy"], ctx=self._phrase_ctx(delta=int(binding.get("affection", 2) or 0))), 3.2, priority=50)

    def _clock_out_action(self) -> 'None':
        if self.is_rest_day:
            self._show_bubble(self._ui("status_rest") + "，不用打卡。", 2.5, priority=50)
            return
        now = datetime.now()
        grace_min = max(0, int(self.cfg.data.get("overtime_grace_min", 5)))
        rec, was_update = self.record_store.clock_out(now, self.cfg.data["work_start"], self.cfg.data["work_end"], grace_min)
        status = str(rec.get("status", "on_time"))
        time_str = str(rec.get("clock_out_time", now.strftime("%H:%M")))
        ot_text = format_overtime_hm(int(rec.get("overtime_min", 0)))
        ctx = self._phrase_ctx(time=time_str, overtime=ot_text, status=str(self.ui.get(f"rec_status_{status}", status)))
        if was_update:
            key, fallback = "clock_out_updated", "已更新今日打卡时间为 {time}（{status}）。"
        elif status == "early":
            key, fallback = "clock_out_early", "提前打卡下班 ({time})！好好享受自由时光~"
        elif status == "overtime":
            key, fallback = "clock_out_overtime", "已打卡下班 ({time})，今日加班 {overtime}，快去好好休息！"
        else:
            key, fallback = "clock_out_on_time", "准点打卡下班 ({time})！今天超棒，快去休息吧~"
        msg = self.phrases.pick(key, ctx, fallback_text=fallback)

        binding = self.poses.binding("clock_out")
        actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
        self._apply_binding_pose(binding, actors)
        self._spawn_binding_particles(binding, actors)
        self._spawn_particles(self.cat1.x, self.cat1.y - 152, "confetti", 14)
        self.cat1.trigger_emote("heart_pop", 2.6)
        self.pet_state.apply_event("clock_out")
        self.cfg.data["pet_state"] = self.pet_state.to_dict()
        self._show_bubble(msg, 4.8, force=True, priority=85)
        if not was_update:
            self._award_affection("clock_out", int(binding.get("affection", 5) or 0))
            self.life.record_event("clock_out_on_time" if status == "on_time" else "clock_out")
            self.life.save()
            self._check_badges()
        self._overtime_active_sec = 0.0
        self._overtime_record_min = 0
        self._pill_cache_key = None
        self._update_countdown()

    def _undo_clock_out_action(self) -> 'None':
        shift_date = self.current_shift_date or datetime.now().strftime("%Y-%m-%d")
        if self.record_store.undo_clock_out(shift_date):
            self._show_bubble(self.phrases.pick("clock_out_reset", self._phrase_ctx(), fallback_text="已撤销今日打卡记录。"), 3.0, force=True, priority=80)
            self._overtime_active_sec = 0.0
            self._overtime_record_min = 0
            self._pill_cache_key = None
            self._update_countdown()

    def _handle_click(self, lx: 'int', ly: 'int') -> 'None':
        # Active mini-game / laser clicks are handled first so [x] always exits cleanly
        if self.toy.mode == "fish_catch":
            if self._point_in_box(lx, ly, self.toy.hud_close_box):
                self._stop_fish_game_action()
            return
        if self.toy.mode == "laser":
            self._toggle_laser_action()
            return
        if self.toy.mode == "feather":
            if self._point_in_box(lx, ly, self.toy.hud_close_box):
                self._toggle_feather_action()
            else:
                self.toy.flick_feather()
            return

        # Two-choice micro-quiz buttons take priority over cat petting
        if self._quiz_active is not None:
            if self._point_in_box(lx, ly, self._quiz_boxes[0]):
                self._answer_quiz_action(0)
                return
            if self._point_in_box(lx, ly, self._quiz_boxes[1]):
                self._answer_quiz_action(1)
                return

        # Check fading hover micro-buttons
        if self._hover_bar_alpha > 0.25 and self._hover_btn_boxes:
            for bid, box in self._hover_btn_boxes.items():
                if self._point_in_box(lx, ly, box):
                    if bid == "snack":
                        if int(self.life.data["inventory"].get("dried_fish", 0)) > 0:
                            self._toss_snack_action("dried_fish")
                        else:
                            self._feed_fish_action()
                    elif bid == "laser":
                        self._toggle_laser_action()
                    elif bid == "fish":
                        self._start_fish_game_action()
                    elif bid == "house":
                        self._open_cat_house_dialog()
                    self._render_frame()
                    return

        hit1 = self._point_in_box(lx, ly, self.cat1_box)
        hit2 = self.partner_enabled and self._point_in_box(lx, ly, self.cat2_box)

        if not (hit1 or hit2) and ly >= 204 and self._effective_card_style() != "hidden":
            if self._effective_card_style() == "full":
                if self._point_in_box(lx, ly, self.clock_btn_box):
                    if self.is_rest_day:
                        self._show_bubble(self._ui("status_rest") + "，不用打卡。", 2.5, priority=50)
                    else:
                        self._clock_out_action()
                    return
                if self._point_in_box(lx, ly, self.records_btn_box):
                    self._open_records_dialog()
                    return
            if not self._is_quiet():
                self.display_prompt = self._pick_prompt(self.current_bucket, datetime.now())
                self.prompt_timer = float(self.cfg.data.get("prompt_interval_sec", 16))
                self._pill_cache_key = None
            return

        if not (hit1 or hit2):
            return

        now_ts = time.time()
        self._click_combo = self._click_combo + 1 if (now_ts - self._last_click_ts < 0.22) else 1
        self._last_click_ts = now_ts
        self.idle_nudge_timer = random.uniform(480.0, 720.0)

        primary = self.cat1 if hit1 else self.cat2
        cat_name = self.persona_rt.name if hit1 else self._partner_name
        ctx = self._phrase_ctx(cat=cat_name)
        was_sleeping = (primary.pose == "sleep") and (self.cfg.data.get("mood_mode", "auto") == "auto")

        tilt_dir = -1.0 if lx >= primary.x else 1.0

        if self._click_combo >= 6:
            self._click_combo = 0
            binding = self.poses.binding("fast_click")
            self._apply_binding_pose(binding, [primary])
            primary.nudge_impulse(tilt_impulse=tilt_dir * 38.0, squish_impulse=4.0, hop_impulse=-110.0)
            self._spawn_binding_particles(binding, [primary])
            self._show_bubble(self._binding_phrase(binding, None, fallback_keys=["fast_click", "single_click"], ctx=ctx), 3.0, force=True, priority=65, speaker=("cat1" if hit1 else "cat2"))
            self._last_click_affection = 0
            self._last_click_kind = ""
            self._render_frame()
            return

        zone = primary.hit_zone(lx, ly)
        binding = self.poses.binding("wake_up") if was_sleeping else self.poses.pet_binding(zone)
        self._apply_binding_pose(binding, [primary])
        if was_sleeping:
            primary.nudge_impulse(tilt_impulse=tilt_dir * 26.0, squish_impulse=2.8, hop_impulse=-75.0)
            msg = self._binding_phrase(binding, None, fallback_keys=["wake_up", "single_click"], ctx=ctx)
        else:
            primary.trigger_purr(1.5 if zone in ("head", "body") else 0.6)
            primary.nudge_impulse(tilt_impulse=tilt_dir * 22.0, squish_impulse=3.0, hop_impulse=-58.0)
            # Differentiate tactile zones while preserving the 20-line single_click shuffle-bag
            if zone in ("tail", "paw"):
                msg = self._binding_phrase(binding, "pet_" + zone, fallback_keys=["single_click"], ctx=ctx)
            elif zone == "body" and random.random() < 0.45:
                msg = self._binding_phrase(binding, "pet_body", fallback_keys=["single_click"], ctx=ctx)
            else:
                msg = self._binding_phrase(binding, "single_click", fallback_keys=["single_click"], ctx=ctx)
        self._spawn_binding_particles(binding, [primary])
        if was_sleeping:
            primary.trigger_emote("question", 1.8)
        elif zone == "head":
            primary.trigger_emote("heart_pop", 1.8)
            self._trigger_blush("cat1" if hit1 else "cat2", 2.4)
        elif zone == "body":
            primary.trigger_emote("music_note", 1.8)
        elif zone == "paw":
            primary.trigger_emote("heart_pop", 1.6)
            self._spawn_particles(primary.x, primary.y - 40, "paw", 3)
        elif zone == "tail":
            primary.trigger_emote("exclaim", 1.6)
            primary.nudge_impulse(tilt_impulse=-tilt_dir * 26.0, squish_impulse=3.5, hop_impulse=-96.0)
        else:
            primary.trigger_emote("sparkle", 1.6)
        if not was_sleeping:
            self.pet_state.apply_event("pet")
            self._pill_cache_key = None
        if hit1 and hit2:
            self.cat2.trigger_react(0.8)
        self._show_bubble(msg, 3.0, force=True, priority=65, speaker=("cat1" if hit1 else "cat2"))
        self._render_frame()

        added = 0
        amount = int(binding.get("affection", 0) or 0)
        if amount > 0 and not was_sleeping:
            added = self._award_affection("pet", amount, cooldown=float(binding.get("cooldown_sec", 0.0) or 0.0), daily_limit=binding.get("daily_limit"))
            self.life.record_event("pet")
        self._last_click_fire_ts = time.time()
        self._last_click_affection = added
        self._last_click_kind = "pet" if added > 0 else ""
        self._last_click_date = datetime.now().strftime("%Y-%m-%d")

    def _show_context_menu(self) -> 'None':
        hmenu = user32.CreatePopupMenu()
        hmood = user32.CreatePopupMenu()
        hbreed = user32.CreatePopupMenu()

        dock_lbl = self.ui["dock_on"] if self.cfg.data.get("dock_to_window", True) else self.ui["dock_off"]
        pin_lbl = self.ui["pin_on"] if self.cfg.data.get("always_on_top", True) else self.ui["pin_off"]
        auto_lbl = self.ui["autostart_on"] if self.cfg.data.get("autostart", False) else self.ui["autostart_off"]
        card_toggle_lbl = self.ui.get("card_toggle_show", "显示倒计时卡片") if self.cfg.data.get("card_style", "hidden") == "hidden" else self.ui.get("card_toggle_hide", "隐藏倒计时卡片")

        clock_lbl = self._ui("clock_out_done", time=self.clocked_out_time_str) if self.clocked_out_today else self._ui("clock_out")
        user32.AppendMenuW(hmenu, MF_STRING, CMD_CLOCK_OUT, clock_lbl)
        if self.clocked_out_today:
            user32.AppendMenuW(hmenu, MF_STRING, CMD_UNDO_CLOCK_OUT, self.ui.get("undo_clock_out", "撤销今日打卡"))
        user32.AppendMenuW(hmenu, MF_STRING, CMD_OPEN_RECORDS, self.ui.get("records_menu", "加班与打卡记录..."))
        user32.AppendMenuW(hmenu, MF_STRING, CMD_TOGGLE_CARD, card_toggle_lbl)
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)

        mood_labels = self.ui.get("moods", {})
        cur_mood = self.cfg.data.get("mood_mode", "auto")
        for idx, mkey in enumerate(MOOD_KEYS):
            lbl = ("✓ " if mkey == cur_mood else "") + mood_labels.get(mkey, POSE_LABELS.get(mkey, mkey))
            user32.AppendMenuW(hmood, MF_STRING, CMD_MOOD_BASE + idx, lbl)
        user32.AppendMenuW(hmenu, MF_POPUP, hmood, self.ui.get("pose_menu", "换姿态"))

        breed_labels = self.ui.get("breeds", {})
        cur_breed = str(self.cfg.data.get("cat_breed", "cow"))
        for idx, bkey in enumerate(BREED_KEYS):
            lbl = ("✓ " if bkey == cur_breed else "") + breed_labels.get(bkey, BREED_LABELS.get(bkey, bkey))
            user32.AppendMenuW(hbreed, MF_STRING, CMD_BREED_BASE + idx, lbl)
        user32.AppendMenuW(hmenu, MF_POPUP, hbreed, self.ui.get("breed_menu", "换猫猫"))

        htheme = user32.CreatePopupMenu()
        theme_labels = {"cream": "奶油拿铁", "dark": "星夜暗黑", "matcha": "青柠抹茶"}
        cur_theme = str(self.cfg.data.get("theme", "cream"))
        for idx, tkey in enumerate(THEME_KEYS):
            lbl = ("✓ " if tkey == cur_theme else "") + theme_labels.get(tkey, tkey)
            user32.AppendMenuW(htheme, MF_STRING, CMD_THEME_BASE + idx, lbl)
        user32.AppendMenuW(hmenu, MF_POPUP, htheme, "切换主题")

        hcard = user32.CreatePopupMenu()
        card_labels = {"full": "完整翻页卡", "mini": "迷你胶囊", "hidden": "纯猫咪极简"}
        cur_card = str(self.cfg.data.get("card_style", "hidden"))
        for idx, ckey in enumerate(CARD_STYLE_KEYS):
            lbl = ("✓ " if ckey == cur_card else "") + card_labels.get(ckey, ckey)
            user32.AppendMenuW(hcard, MF_STRING, CMD_CARD_BASE + idx, lbl)
        user32.AppendMenuW(hmenu, MF_POPUP, hcard, "卡片样式")

        hplay = user32.CreatePopupMenu()
        feed_b = self.poses.binding("feed")
        play_b = self.poses.binding("play")
        user32.AppendMenuW(hplay, MF_STRING, CMD_CAT_HOUSE, "喵星小屋 (衣橱/背包/图鉴)...")
        user32.AppendMenuW(hplay, MF_STRING, CMD_TOGGLE_LASER, "停止激光笔" if self.toy.mode == "laser" else "激光笔逗猫")
        user32.AppendMenuW(hplay, MF_STRING, CMD_TOGGLE_FEATHER, "停止羽毛逗猫棒" if self.toy.mode == "feather" else "羽毛逗猫棒")
        user32.AppendMenuW(hplay, MF_STRING, CMD_START_FISH_GAME, "停止接小鱼干小游戏" if self.toy.mode == "fish_catch" else "20 秒接小鱼干小游戏")
        user32.AppendMenuW(hplay, MF_STRING, CMD_TRIGGER_QUIZ, "小猫主动出题互动")
        user32.AppendMenuW(hplay, MF_STRING, CMD_EXPEDITION, "派小猫去寻宝")
        user32.AppendMenuW(hplay, MF_STRING, CMD_TOGGLE_HOVER_BAR, ("✓ " if self.life.data.get("hover_bar_enabled", True) else "") + "悬停快捷图标")
        user32.AppendMenuW(hplay, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hplay, MF_STRING, CMD_FEED_FISH, self._ui("feed_fish", delta=int(feed_b.get("affection", 3))))
        user32.AppendMenuW(hplay, MF_STRING, CMD_PLAY_TOY, self._ui("play_toy", delta=int(play_b.get("affection", 2))))
        user32.AppendMenuW(hplay, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hplay, MF_STRING, CMD_TOGGLE_PARTNER, self._ui("partner_on" if self.partner_enabled else "partner_off"))
        hpartner_breed = user32.CreatePopupMenu()
        cur_pb = str(self.cfg.data.get("partner_breed", "auto"))
        user32.AppendMenuW(hpartner_breed, MF_STRING, CMD_PARTNER_BREED_BASE, ("✓ " if cur_pb == "auto" else "") + "自动搭配")
        for idx, bkey in enumerate(BREED_KEYS, start=1):
            lbl = ("✓ " if bkey == cur_pb else "") + breed_labels.get(bkey, BREED_LABELS.get(bkey, bkey))
            user32.AppendMenuW(hpartner_breed, MF_STRING, CMD_PARTNER_BREED_BASE + idx, lbl)
        user32.AppendMenuW(hplay, MF_POPUP, hpartner_breed, "小伙伴品种")
        user32.AppendMenuW(hplay, MF_STRING, CMD_TOGGLE_POMO, self._ui("pomo_stop" if (self.pomo_active or self.pomo_on_break) else "pomo_start"))
        if self.pomo_active or self.pomo_on_break:
            user32.AppendMenuW(hplay, MF_STRING, CMD_POMO_PAUSE, self._ui("pomo_resume" if self.pomo_paused else "pomo_pause"))
        water_min = int(self.cfg.data.get("water_reminder_min", 45))
        user32.AppendMenuW(hplay, MF_STRING, CMD_TOGGLE_WATER, self._ui("water_on" if water_min > 0 else "water_off", water_min=water_min or int(self.cfg.data.get("water_reminder_last_min", 45) or 45)))
        user32.AppendMenuW(hplay, MF_STRING, CMD_TOGGLE_DND, self._ui("dnd_on" if self._dnd else "dnd_off"))
        user32.AppendMenuW(hmenu, MF_POPUP, hplay, "互动与玩耍")

        user32.AppendMenuW(hmenu, MF_STRING, CMD_OPEN_CUSTOMIZE, self._ui("customize_menu"))
        user32.AppendMenuW(hmenu, MF_STRING, CMD_SETTINGS, self.ui["settings"])
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)

        user32.AppendMenuW(hmenu, MF_STRING, CMD_TOGGLE_DOCK, dock_lbl)
        user32.AppendMenuW(hmenu, MF_STRING, CMD_TOGGLE_AUTOSTART, auto_lbl)
        user32.AppendMenuW(hmenu, MF_STRING, CMD_TOGGLE_PIN, pin_lbl)
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING, CMD_EXIT, self.ui["close"])

        prev_fg_hwnd = self.last_fg_hwnd
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenuEx(hmenu, TPM_RETURNCMD | TPM_RIGHTBUTTON, pt.x, pt.y, self.hwnd, None)
        user32.DestroyMenu(hmenu)
        if cmd not in (CMD_SETTINGS, CMD_OPEN_RECORDS, CMD_OPEN_CUSTOMIZE, CMD_CAT_HOUSE, CMD_EXIT) and prev_fg_hwnd and user32.IsWindow(prev_fg_hwnd) and user32.IsWindowVisible(prev_fg_hwnd) and not user32.IsIconic(prev_fg_hwnd):
            user32.SetForegroundWindow(prev_fg_hwnd)
        self._dispatch_menu_cmd(cmd)
        if cmd != CMD_EXIT:
            self._ensure_topmost()

    def _dispatch_menu_cmd(self, cmd: 'int') -> 'None':
        if cmd == CMD_TOGGLE_DOCK:
            self.cfg.data["dock_to_window"] = not bool(self.cfg.data.get("dock_to_window", True))
            self.cfg.save()
        elif cmd == CMD_FEED_FISH:
            self._feed_fish_action()
        elif cmd == CMD_CAT_HOUSE:
            self._open_cat_house_dialog()
        elif cmd == CMD_TOGGLE_LASER:
            self._toggle_laser_action()
        elif cmd == CMD_TOGGLE_FEATHER:
            self._toggle_feather_action()
        elif cmd == CMD_TRIGGER_QUIZ:
            self._trigger_quiz_action()
        elif cmd == CMD_START_FISH_GAME:
            self._start_fish_game_action()
        elif cmd == CMD_EXPEDITION:
            self._expedition_action()
        elif cmd == CMD_TOGGLE_HOVER_BAR:
            cur_hb = bool(self.life.data.get("hover_bar_enabled", True))
            self.life.data["hover_bar_enabled"] = not cur_hb
            if cur_hb:
                self._hover_bar_alpha = 0.0
                self._hover_btn_boxes = {}
            self.life.save()
        elif cmd == CMD_PLAY_TOY:
            self._play_toy_action()
        elif cmd == CMD_TOGGLE_POMO:
            self._stop_pomo() if (self.pomo_active or self.pomo_on_break) else self._start_pomo()
        elif cmd == CMD_POMO_PAUSE:
            self._toggle_pomo_pause()
        elif cmd == CMD_TOGGLE_WATER:
            cur = int(self.cfg.data.get("water_reminder_min", 45))
            if cur > 0:
                self.cfg.data["water_reminder_last_min"] = cur
                new_val = 0
            else:
                new_val = int(self.cfg.data.get("water_reminder_last_min", 45) or 45) or 45
            self.cfg.data["water_reminder_min"] = new_val
            self.water_timer = float(new_val) * 60.0
            self.cfg.save()
            self._show_bubble(self._ui("water_on" if new_val > 0 else "water_off").lstrip("✓ "), 2.2, force=True, priority=70)
        elif cmd == CMD_TOGGLE_DND:
            self._dnd = not self._dnd
            self.cfg.data.setdefault("quiet", {})["dnd"] = self._dnd
            self.cfg.save()
            binding = self.poses.binding("dnd_on" if self._dnd else "dnd_off")
            actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
            self._apply_binding_pose(binding, actors)
            self._spawn_binding_particles(binding, actors)
            self._show_bubble(self._binding_phrase(binding, "dnd_on" if self._dnd else "dnd_off", ctx=self._phrase_ctx()), 2.8, force=True, priority=90)
            self._pill_cache_key = None
        elif cmd == CMD_TOGGLE_PARTNER:
            self.partner_enabled = not self.partner_enabled
            self.cfg.data["partner_enabled"] = self.partner_enabled
            self.cfg.save()
            self._sync_partner_positions()
            if self.partner_enabled:
                self.cat2.pose = self.cat1.pose
                self.cat2.override_pose = None
                self.cat2.override_timer = 0.0
                self.cat2._plan = []
                self._update_window_docking(0.1)
                self._render_frame()
            key = "partner_join" if self.partner_enabled else "partner_leave"
            binding = self.poses.binding(key)
            actors = [self.cat1] + ([self.cat2] if self.partner_enabled else [])
            self._apply_binding_pose(binding, actors)
            self._show_bubble(self._binding_phrase(binding, key, ctx=self._phrase_ctx()), 3.0, priority=60)
        elif cmd == CMD_TOGGLE_PIN:
            pinned = not bool(self.cfg.data.get("always_on_top", True))
            self.cfg.data["always_on_top"] = pinned
            self._set_window_topmost(pinned)
            self.cfg.save()
        elif cmd == CMD_TOGGLE_AUTOSTART:
            new_state = not bool(self.cfg.data.get("autostart", False))
            if set_windows_autostart(new_state):
                self.cfg.data["autostart"] = new_state
                self.cfg.save()
        elif cmd == CMD_CLOCK_OUT:
            self._clock_out_action()
        elif cmd == CMD_UNDO_CLOCK_OUT:
            from tkinter import messagebox
            root = self._get_tk_root()
            ok = messagebox.askyesno(str(self.ui.get("undo_clock_out", "撤销今日打卡")), "确认撤销今日打卡记录吗？备注也会一起删除。", parent=root)
            if ok:
                self._undo_clock_out_action()
        elif cmd == CMD_OPEN_RECORDS:
            self._open_records_dialog()
        elif cmd == CMD_OPEN_CUSTOMIZE:
            self._open_customize_dialog()
        elif cmd == CMD_SETTINGS:
            self._open_settings_dialog()
        elif cmd == CMD_EXIT:
            self._sync_unclocked_heartbeat()
            self.cfg.data["pet_state"] = self.pet_state.to_dict()
            self.cfg.save()
            self.life.save()
            self._request_close_window()
        elif CMD_MOOD_BASE <= cmd < CMD_MOOD_BASE + len(MOOD_KEYS):
            self.cfg.data["mood_mode"] = MOOD_KEYS[cmd - CMD_MOOD_BASE]
            self.cfg.save()
        elif CMD_BREED_BASE <= cmd < CMD_BREED_BASE + len(BREED_KEYS):
            breed = BREED_KEYS[cmd - CMD_BREED_BASE]
            self._apply_breed(breed)
            label = str((self.ui.get("breeds") or {}).get(breed) or BREED_LABELS.get(breed, breed))
            self._show_bubble("喵~ 我是%s啦" % label, 2.4, force=True, priority=80)
        elif CMD_PARTNER_BREED_BASE <= cmd <= CMD_PARTNER_BREED_BASE + len(BREED_KEYS):
            pidx = cmd - CMD_PARTNER_BREED_BASE
            pbreed = "auto" if pidx == 0 else BREED_KEYS[pidx - 1]
            self._apply_partner_breed(pbreed)
            resolved = self._partner_breed_key()
            label = str((self.ui.get("breeds") or {}).get(resolved) or BREED_LABELS.get(resolved, resolved))
            self._show_bubble("小伙伴已切换为%s啦~" % label, 2.4, force=True, priority=80, speaker="cat2" if self.partner_enabled else "cat1")
        elif CMD_THEME_BASE <= cmd < CMD_THEME_BASE + len(THEME_KEYS):
            self.cfg.data["theme"] = THEME_KEYS[cmd - CMD_THEME_BASE]
            self._pill_cache_key = self._bubble_cache_key = None
            self.cfg.save()
        elif cmd == CMD_TOGGLE_CARD:
            self._toggle_card_visibility()
        elif CMD_CARD_BASE <= cmd < CMD_CARD_BASE + len(CARD_STYLE_KEYS):
            chosen = CARD_STYLE_KEYS[cmd - CMD_CARD_BASE]
            self.cfg.data["card_style"] = chosen
            if chosen != "hidden":
                self.cfg.data["last_visible_card_style"] = chosen
            self.temp_card_timer = 0.0
            self._pill_cache_key = None
            self.cfg.save()

    def _dialog_colors(self) -> 'dict[str, str]':
        if str(self.cfg.data.get("theme", "cream")) == "dark":
            return {"bg": "#1C1F2A", "fg": "#F2F5FF", "sub": "#A8B2CE", "card": "#262B3A", "entry": "#2A2F3D", "btn": "#3A4258", "btn2": "#4A5368", "ok": "#2F5D4A", "warn": "#5A3A3A"}
        return {"bg": "#FFF9F2", "fg": "#4E301E", "sub": "#8A6B52", "card": "#FFFFFF", "entry": "#FFFFFF", "btn": "#FFE8CC", "btn2": "#EFE6DD", "ok": "#E2F0E6", "warn": "#FFE0CC"}

    def _open_records_dialog(self) -> 'None':
        if self._dialog_open:
            return
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk

        col = self._dialog_colors()
        parent = self._get_tk_root()
        root = tk.Toplevel(parent)
        root.title(self.ui.get("records_title", "Clock-Out & Overtime Log"))
        root.attributes("-topmost", True)
        root.geometry("690x440")
        root.minsize(620, 380)
        root.configure(bg=col["bg"], padx=14, pady=12)

        summary_var, total_var = tk.StringVar(), tk.StringVar()
        tk.Label(root, textvariable=summary_var, bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold"), anchor="w").pack(fill=tk.X, pady=(0, 2))
        tk.Label(root, textvariable=total_var, bg=col["bg"], fg=col["sub"], font=("Microsoft YaHei UI", 9), anchor="w").pack(fill=tk.X, pady=(0, 8))

        cols = ("date", "planned", "actual", "overtime", "status", "note")
        tree_frame = tk.Frame(root, bg=col["bg"])
        tree_frame.pack(fill=tk.BOTH, expand=True)
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=12)
        for col_id, (txt, width, anchor) in {
            "date": (self.ui.get("col_date", "Date"), 96, "center"),
            "planned": (self.ui.get("col_planned", "Planned"), 74, "center"),
            "actual": (self.ui.get("col_actual", "Clock Out"), 92, "center"),
            "overtime": (self.ui.get("col_overtime", "Overtime"), 86, "center"),
            "status": (self.ui.get("col_status", "Status"), 102, "center"),
            "note": (self.ui.get("col_note", "Note"), 190, "w"),
        }.items():
            tree.heading(col_id, text=txt)
            tree.column(col_id, width=width, anchor=anchor)
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        def refresh_view() -> 'None':
            for item in tree.get_children():
                tree.delete(item)
            grace_min = max(0, int(self.cfg.data.get("overtime_grace_min", 5)))
            st = self.record_store.summarize(schedule=self.cfg.data.get("schedule"))
            summary_var.set(cat_custom.safe_format(str(self.ui.get("records_summary_tpl", "This Month: {month_late} late | {month_ot}")), {
                "month_late": st["month_late_days"], "month_ot": format_overtime_hm(st["month_overtime_min"]),
                "month_ontime": st["month_on_time_days"], "month_early": st.get("month_early_days", 0), "streak": st["on_time_streak"],
            }))
            total_var.set(cat_custom.safe_format(str(self.ui.get("records_total_tpl", "All-Time: {total_late} late | {total_ot}")), {
                "total_late": st["total_late_days"], "total_ot": format_overtime_hm(st["total_overtime_min"]), "grace": grace_min,
            }))
            for rec in self.record_store.list_records():
                status_key = str(rec.get("status", ""))
                actual = str(rec.get("clock_out_time", "") or "") or (f"~{rec['last_seen_time']}" if rec.get("last_seen_time") else "")
                ot_min = int(rec.get("overtime_min", 0))
                ot_txt = f"+{format_overtime_hm(ot_min)}" if (status_key in LATE_STATUSES and ot_min > 0) else "-"
                tree.insert("", tk.END, iid=str(rec.get("date", "")), values=(rec.get("date", ""), rec.get("work_end", ""), actual or "-", ot_txt, self.ui.get(f"rec_status_{status_key}", status_key), rec.get("note", "")))

        def on_clock_now() -> 'None':
            self._clock_out_action()
            refresh_view()

        def on_edit_record() -> 'None':
            sel = tree.selection()
            sel_date = sel[0] if sel else datetime.now().strftime("%Y-%m-%d")
            existing = self.record_store.get_record(sel_date)
            dlg = tk.Toplevel(root)
            dlg.transient(root)
            dlg.title(self.ui.get("edit_rec_title", "Add / Edit Clock-Out"))
            dlg.attributes("-topmost", True)
            dlg.resizable(False, False)
            dlg.configure(bg=col["bg"], padx=14, pady=12)
            dlg.grab_set()

            v_date = tk.StringVar(value=sel_date)
            v_time = tk.StringVar(value=str(existing.get("clock_out_time") or existing.get("last_seen_time") or "") if existing else datetime.now().strftime("%H:%M"))
            v_note = tk.StringVar(value=str(existing.get("note", "")) if existing else "")
            rows = [(self.ui.get("edit_label_date", "Date (YYYY-MM-DD):"), v_date), (self.ui.get("edit_label_time", "Clock-Out Time (HH:MM):"), v_time), (self.ui.get("edit_label_note", "Note (optional):"), v_note)]
            for i, (lbl, var) in enumerate(rows):
                tk.Label(dlg, text=lbl, bg=col["bg"], fg=col["fg"]).grid(row=i, column=0, sticky="w", pady=4)
                tk.Entry(dlg, textvariable=var, width=18, bg=col["entry"], fg=col["fg"], insertbackground=col["fg"]).grid(row=i, column=1, pady=4, padx=(8, 0))

            def save_edit() -> 'None':
                target_date = v_date.get().strip()
                try:
                    datetime.strptime(target_date, "%Y-%m-%d")
                    parse_hhmm(v_time.get().strip())
                except ValueError as exc:
                    messagebox.showerror("错误", str(exc), parent=dlg)
                    return
                target_existing = self.record_store.get_record(target_date)
                rec_ws = str(target_existing.get("work_start") or self.cfg.data["work_start"]) if target_existing else self.cfg.data["work_start"]
                rec_we = str(target_existing.get("work_end") or self.cfg.data["work_end"]) if target_existing else self.cfg.data["work_end"]
                grace_min = max(0, int(target_existing.get("grace_min", 5))) if (target_existing and "grace_min" in target_existing) else max(0, int(self.cfg.data.get("overtime_grace_min", 5)))
                self.record_store.upsert_manual_record(target_date, rec_ws, rec_we, v_time.get().strip(), grace_min, v_note.get())
                self._pill_cache_key = None
                self._update_countdown()
                dlg.destroy()
                refresh_view()

            btn_f = tk.Frame(dlg, bg=col["bg"])
            btn_f.grid(row=len(rows), column=0, columnspan=2, pady=(10, 0))
            tk.Button(btn_f, text=self.ui["btn_save"], command=save_edit, bg=col["btn"], fg=col["fg"], bd=0, padx=12, pady=4).pack(side=tk.LEFT, padx=5)
            tk.Button(btn_f, text=self.ui["btn_cancel"], command=dlg.destroy, bg=col["btn2"], fg=col["fg"], bd=0, padx=12, pady=4).pack(side=tk.LEFT, padx=5)

        def on_delete_record() -> 'None':
            sel = tree.selection()
            if not sel:
                return
            date_key = sel[0]
            if messagebox.askyesno(self.ui.get("btn_del_rec", "Delete"), self.ui.get("confirm_delete", "Delete record for {date}?").format(date=date_key), parent=root):
                self.record_store.delete_record(date_key)
                self._pill_cache_key = None
                self._update_countdown()
                refresh_view()

        def on_export_csv() -> 'None':
            target = filedialog.asksaveasfilename(parent=root, initialdir=str(BASE_DIR), initialfile=f"offwork_records_{datetime.now().strftime('%Y%m%d')}.csv", defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
            if not target:
                return
            cnt = self.record_store.export_csv(Path(target))
            messagebox.showinfo(self.ui.get("btn_export_csv", "Export CSV"), self.ui.get("export_ok", "Exported {count} record(s) to:\n{path}").format(count=cnt, path=target), parent=root)

        btn_row = tk.Frame(root, bg=col["bg"])
        btn_row.pack(fill=tk.X, pady=(10, 0))
        tk.Button(btn_row, text=self.ui.get("btn_clock_now", "Clock Out Now"), command=on_clock_now, bg=col["warn"], fg=col["fg"], bd=0, padx=10, pady=5).pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(btn_row, text=self.ui.get("btn_edit_rec", "Add / Edit"), command=on_edit_record, bg=col["btn2"], fg=col["fg"], bd=0, padx=10, pady=5).pack(side=tk.LEFT, padx=4)
        tk.Button(btn_row, text=self.ui.get("btn_del_rec", "Delete"), command=on_delete_record, bg=col["btn2"], fg=col["fg"], bd=0, padx=10, pady=5).pack(side=tk.LEFT, padx=4)
        tk.Button(btn_row, text=self.ui.get("btn_export_csv", "Export CSV"), command=on_export_csv, bg=col["ok"], fg=col["fg"], bd=0, padx=10, pady=5).pack(side=tk.LEFT, padx=4)
        tk.Button(btn_row, text=self.ui.get("btn_close", "Close"), command=root.destroy, bg=col["btn2"], fg=col["fg"], bd=0, padx=12, pady=5).pack(side=tk.RIGHT)

        refresh_view()
        self._dialog_open = True
        try:
            root.wait_window()
        finally:
            self._dialog_open = False
            self._hide_hover_and_purr()
            self._ensure_topmost()
            self._render_frame()

    def _ensure_editable_persona(self) -> 'tuple[str, Path]':
        custom = self.cfg.data.setdefault("customization", {})
        pid = str(custom.get("active_persona", "default"))
        if pid in ("", "default"):
            pid = "my-cat"
            pdir = BASE_DIR / "custom" / "personas" / pid
            try:
                pdir.mkdir(parents=True, exist_ok=True)
                if not (pdir / "persona.json").exists():
                    doc = copy.deepcopy(self.persona_rt.persona)
                    doc["id"] = pid
                    doc["_note"] = "由应用创建，可自由修改。"
                    (pdir / "persona.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                pass
            custom["active_persona"] = pid
            self.cfg.save()
            self._reload_persona(show_notice=False)
        else:
            pdir = BASE_DIR / "custom" / "personas" / pid
            try:
                pdir.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        return pid, pdir

    def _save_core_profile(self, pid: 'str', pdir: 'Path', name: 'str', user: 'str', breed: 'str', phrases: 'list[str]') -> 'bool':
        def read_doc(fname: 'str') -> 'dict[str, Any]':
            p = pdir / fname
            if not p.exists():
                return {}
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
                return doc if isinstance(doc, dict) else {}
            except (OSError, ValueError):
                return {}

        def write_doc(fname: 'str', doc: 'dict[str, Any]') -> 'bool':
            p = pdir / fname
            try:
                if p.exists():
                    bdir = BASE_DIR / "custom" / "backups" / pid / datetime.now().strftime("%Y%m%d_%H%M%S")
                    bdir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(str(p), str(bdir / fname))
                tmp = p.with_name(p.name + ".tmp")
                tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(str(tmp), str(p))
                return True
            except OSError:
                return False

        clean = [t.strip() for t in phrases if isinstance(t, str) and t.strip()][:MAX_PHRASE_COUNT]
        if not clean:
            return False
        if breed not in BREED_KEYS:
            breed = "cow"
        pdoc = read_doc("persona.json")
        pdoc.setdefault("schema_version", cat_custom.SCHEMA_VERSION)
        pdoc.update({"id": pid, "name": name.strip() or "小猫", "user_name": user.strip() or "铲屎官", "breed": BREED_LABELS.get(breed, breed)})
        if not write_doc("persona.json", pdoc):
            return False
        phr = read_doc("phrases.json")
        phr.setdefault("schema_version", cat_custom.SCHEMA_VERSION)
        phr.setdefault("buckets", {})["single_click"] = {"mode": "replace", "items": [{"text": t, "weight": 1.0, "enabled": True} for t in clean]}
        if not write_doc("phrases.json", phr):
            return False
        self.cfg.data["cat_breed"] = breed
        self.cfg.save()
        self._apply_breed()
        return self._reload_persona(show_notice=True)

    def _open_customize_dialog(self) -> 'None':
        if self._dialog_open:
            return
        import tkinter as tk
        from tkinter import messagebox

        col = self._dialog_colors()
        accent = "#FF9A56"
        # Defer creating/mutating custom persona until Save is clicked (Cancel leaves disk untouched)
        cur_pid = str(self.cfg.data.get("customization", {}).get("active_persona", "default") or "default").strip()
        pdir = (BASE_DIR / "custom" / "personas" / cur_pid) if cur_pid != "default" else None
        parent = self._get_tk_root()
        root = tk.Toplevel(parent)
        root.title("猫咪与语句")
        root.attributes("-topmost", True)
        root.geometry("720x700")
        root.minsize(700, 660)
        root.configure(bg=col["bg"])

        def read_doc(name: 'str') -> 'dict[str, Any]':
            if pdir is None:
                return {}
            p = pdir / name
            if not p.exists():
                return {}
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
                return doc if isinstance(doc, dict) else {}
            except (OSError, ValueError):
                return {}

        persona_doc = copy.deepcopy(self.persona_rt.persona)
        persona_doc.update(read_doc("persona.json"))
        cur_breed = str(self.cfg.data.get("cat_breed", "cow"))
        if cur_breed not in BREED_KEYS:
            cur_breed = "cow"
        v_name = tk.StringVar(value=str(persona_doc.get("name") or "小猫"))
        v_user = tk.StringVar(value=str(persona_doc.get("user_name") or "铲屎官"))
        v_breed = tk.StringVar(value=cur_breed)
        status_var = tk.StringVar(value="")

        head = tk.Frame(root, bg=col["bg"])
        head.pack(fill=tk.X, padx=18, pady=(14, 6))
        tk.Label(head, text="🐾 猫咪与语句", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
        tk.Label(head, text="给小猫起个名字，教它怎么叫你，再挑几句想听它说的话。", bg=col["bg"], fg=col["sub"], font=("Microsoft YaHei UI", 9)).pack(anchor="w", pady=(2, 0))

        card1 = tk.Frame(root, bg=col["card"], highlightthickness=1, highlightbackground=col["btn"])
        card1.pack(fill=tk.X, padx=18, pady=(4, 8))
        form = tk.Frame(card1, bg=col["card"])
        form.pack(fill=tk.X, padx=14, pady=12)
        tk.Label(form, text="小猫名字", bg=col["card"], fg=col["fg"], font=("Microsoft YaHei UI", 9)).grid(row=0, column=0, sticky="w", pady=4)
        tk.Entry(form, textvariable=v_name, width=18, bg=col["entry"], fg=col["fg"], insertbackground=col["fg"]).grid(row=0, column=1, sticky="w", padx=(10, 24), pady=4)
        tk.Label(form, text="它怎么称呼你", bg=col["card"], fg=col["fg"], font=("Microsoft YaHei UI", 9)).grid(row=0, column=2, sticky="w", pady=4)
        tk.Entry(form, textvariable=v_user, width=18, bg=col["entry"], fg=col["fg"], insertbackground=col["fg"]).grid(row=0, column=3, sticky="w", padx=(10, 0), pady=4)
        tk.Label(form, text="小猫品种", bg=col["card"], fg=col["fg"], font=("Microsoft YaHei UI", 9)).grid(row=1, column=0, sticky="w", pady=(8, 2))
        breed_row = tk.Frame(form, bg=col["card"])
        breed_row.grid(row=1, column=1, columnspan=3, sticky="w", padx=(10, 0), pady=(8, 2))
        for bkey in BREED_KEYS:
            tk.Radiobutton(breed_row, text=BREED_LABELS[bkey], value=bkey, variable=v_breed, bg=col["card"], fg=col["fg"], selectcolor=col["entry"], font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT, padx=(0, 10))

        preview_lbl = tk.Label(card1, bg=col["card"])
        preview_lbl.place(relx=1.0, x=-12, y=14, anchor="ne")
        preview_ref: 'list[Any]' = []

        def refresh_preview(_evt: 'Any' = None) -> 'None':
            try:
                from PIL import ImageTk
                breed = v_breed.get() if v_breed.get() in BREED_KEYS else "cow"
                p = ASSETS_DIR / "breeds" / breed / "sit.png"
                if not p.exists():
                    return
                im = Image.open(p).convert("RGBA")
                im = im.resize((max(1, int(im.width * 0.78)), max(1, int(im.height * 0.78))), _RES.LANCZOS)
                photo = ImageTk.PhotoImage(im)
                preview_ref[:] = [photo]
                preview_lbl.configure(image=photo)
            except Exception:
                pass

        bottom = tk.Frame(root, bg=col["bg"])
        bottom.pack(side=tk.BOTTOM, fill=tk.X, padx=18, pady=(0, 12))

        card2 = tk.Frame(root, bg=col["card"], highlightthickness=1, highlightbackground=col["btn"])
        card2.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 8))
        tk.Label(card2, text="互动语句（建议 20 句）", bg=col["card"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", padx=14, pady=(10, 0))
        tk.Label(card2, text="点小猫、或者倒计时卡片轮播时，它会随机说这些句子。点一句就能改。", bg=col["card"], fg=col["sub"], font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=14, pady=(2, 6))

        body = tk.Frame(card2, bg=col["card"])
        body.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 8))
        listbox = tk.Listbox(body, height=12, width=42, bg=col["entry"], fg=col["fg"], exportselection=False, font=("Microsoft YaHei UI", 10))
        listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        edit = tk.Frame(body, bg=col["card"])
        edit.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0))
        tk.Label(edit, text="选中后在这里修改", bg=col["card"], fg=col["sub"], font=("Microsoft YaHei UI", 9)).pack(anchor="w")
        txt = tk.Text(edit, height=5, width=26, bg=col["entry"], fg=col["fg"], insertbackground=col["fg"], wrap="word", font=("Microsoft YaHei UI", 10))
        txt.pack(fill=tk.X, pady=(4, 8))
        edit_btns = tk.Frame(edit, bg=col["card"])
        edit_btns.pack(fill=tk.X)

        default_phrases = list(DEFAULT_CONFIG["interactions"]["single_click"])
        items = [str(ent.get("text", "")).strip() for ent in self.phrases.buckets.get("single_click", []) if isinstance(ent, dict) and ent.get("enabled", True) and str(ent.get("text", "")).strip()] or list(default_phrases)

        def on_select(_evt: 'Any' = None) -> 'None':
            sel = listbox.curselection()
            if sel and sel[0] < len(items):
                txt.delete("1.0", tk.END)
                txt.insert("1.0", items[sel[0]])

        def refresh_list(select: 'int | None' = None) -> 'None':
            listbox.delete(0, tk.END)
            for i, t in enumerate(items, 1):
                listbox.insert(tk.END, "%2d. %s" % (i, cat_custom.truncate_display(t, 40, "…")))
            if select is not None and items:
                idx = max(0, min(len(items) - 1, select))
                listbox.selection_clear(0, tk.END)
                listbox.selection_set(idx)
                listbox.see(idx)
                on_select()

        def apply_item() -> 'bool':
            sel = listbox.curselection()
            if not sel or sel[0] >= len(items):
                return True
            text = txt.get("1.0", "end-1c").strip()
            if not text:
                messagebox.showwarning("提示", "语句不能为空哦", parent=root)
                return False
            if len(text) > 80:
                messagebox.showwarning("提示", "一句话最多 80 个字，短一点小猫更好念~", parent=root)
                return False
            items[sel[0]] = text
            refresh_list(sel[0])
            return True

        def add_item() -> 'None':
            if len(items) >= MAX_PHRASE_COUNT:
                messagebox.showinfo("提示", "最多 %d 句就够啦" % MAX_PHRASE_COUNT, parent=root)
                return
            if not apply_item():
                return
            items.append("喵~ 今天也要开开心心的")
            refresh_list(len(items) - 1)

        def del_item() -> 'None':
            sel = listbox.curselection()
            if not sel or sel[0] >= len(items):
                return
            if len(items) <= 1:
                messagebox.showinfo("提示", "至少留一句给小猫说呀~", parent=root)
                return
            items.pop(sel[0])
            refresh_list(min(sel[0], len(items) - 1))

        def reset_defaults() -> 'None':
            if messagebox.askyesno("恢复默认", "把互动语句恢复成默认的 20 句吗？", parent=root):
                items[:] = list(default_phrases)
                refresh_list(0)

        for label, cmd, bg in (
            ("保存这句", lambda: apply_item() and status_var.set("改好啦，记得点“保存并生效”"), col["btn"]),
            ("添加一句", add_item, col["btn2"]),
            ("删除选中", del_item, col["btn2"]),
            ("恢复默认", reset_defaults, col["btn2"]),
        ):
            tk.Button(edit_btns, text=label, command=cmd, bg=bg, fg=col["fg"], bd=0, padx=9, pady=4, font=("Microsoft YaHei UI", 9)).pack(fill=tk.X, pady=2)

        def save_all() -> 'None':
            if not apply_item():
                return
            name = v_name.get().strip() or "小猫"
            user = v_user.get().strip() or "铲屎官"
            breed = v_breed.get() if v_breed.get() in BREED_KEYS else "cow"
            pid_save, pdir_save = self._ensure_editable_persona()
            if self._save_core_profile(pid_save, pdir_save, name, user, breed, items):
                status_var.set("保存好啦：%s 现在叫「%s」，会叫你「%s」，共 %d 句。" % (BREED_LABELS.get(breed, breed), name, user, len(items)))
                root.title("猫咪与语句 - " + self.persona_rt.name)
                refresh_list(0)
            else:
                status_var.set("保存失败：请检查 custom/personas 目录是否可写。")

        tk.Button(bottom, text="保存并生效", command=save_all, bg=accent, fg="#FFFFFF", bd=0, padx=22, pady=7, font=("Microsoft YaHei UI", 10, "bold")).pack(side=tk.RIGHT)
        tk.Label(bottom, textvariable=status_var, bg=col["bg"], fg=col["sub"], font=("Microsoft YaHei UI", 9), anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)

        listbox.bind("<<ListboxSelect>>", on_select)
        v_breed.trace_add("write", lambda *_: refresh_preview())
        refresh_list(0)
        refresh_preview()
        self._dialog_open = True
        try:
            root.wait_window()
        finally:
            self._dialog_open = False
            self._hide_hover_and_purr()
            self._ensure_topmost()
            self._render_frame()

    def _open_cat_house_dialog(self) -> 'None':
        """4-tab cozy raising hub: Quests/Home, Snacks/Toys, Wardrobe, Treasures/Diary."""
        if self._dialog_open:
            return
        import tkinter as tk
        from tkinter import messagebox, ttk

        col = self._dialog_colors()
        parent = self._get_tk_root()
        win = tk.Toplevel(parent)
        win.title("喵星小屋 · %s" % self.persona_rt.name)
        win.attributes("-topmost", True)
        win.geometry("740x560")
        win.minsize(680, 500)
        win.configure(bg=col["bg"], padx=14, pady=12)

        top_var = tk.StringVar()
        tk.Label(win, textvariable=top_var, bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold"), anchor="w").pack(fill=tk.X, pady=(0, 8))

        nb = ttk.Notebook(win)
        nb.pack(fill=tk.BOTH, expand=True)

        tab_home = tk.Frame(nb, bg=col["bg"], padx=12, pady=10)
        tab_snack = tk.Frame(nb, bg=col["bg"], padx=12, pady=10)
        tab_ward = tk.Frame(nb, bg=col["bg"], padx=12, pady=10)
        tab_coll = tk.Frame(nb, bg=col["bg"], padx=12, pady=10)
        nb.add(tab_home, text=" 主页与成长 ")
        nb.add(tab_snack, text=" 零食与玩法 ")
        nb.add(tab_ward, text=" 喵星衣橱 ")
        nb.add(tab_coll, text=" 图鉴与徽章 ")

        ward_target = {"who": "cat1"}  # "cat1" or "cat2"
        preview_ref: 'list[Any]' = []

        status_var = tk.StringVar(value="")
        tk.Label(win, textvariable=status_var, bg=col["bg"], fg=col["sub"], font=("Microsoft YaHei UI", 9), anchor="w").pack(fill=tk.X, pady=(6, 0))

        def update_header() -> 'None':
            aff = int(self.cfg.data.get("affection", 0))
            stage = self.life.growth_stage(aff)
            trait = self.life.primary_trait()
            coins = int(self.life.data["coins"])
            days = self.life.companion_days()
            best = int(self.life.data.get("best_fish_score", 0))
            badges_n = len(self.life.data.get("unlocked_badges") or [])
            top_var.set("阶段: %s  |  性格: %s  |  陪伴 %d 天  |  小鱼干币: %d  |  接鱼最高: %d  |  徽章: %d/%d" % (
                stage, trait, days, coins, best, badges_n, len(cat_life.BADGE_CATALOG)))

        def rebuild_home() -> 'None':
            for w in tab_home.winfo_children():
                w.destroy()
            self.life.touch_today()
            daily = self.life.data["daily"]
            # Cozy status bars (satiety / mood / energy)
            st_row = tk.Frame(tab_home, bg=col["entry"], padx=10, pady=8)
            st_row.pack(fill=tk.X, pady=(0, 8))
            for lbl, val, bcol in (
                ("饱食", self.pet_state.satiety, "#59B8F2"),
                ("心情", self.pet_state.mood, "#FF8CA8"),
                ("精力", self.pet_state.energy, "#F6B94E"),
            ):
                cell = tk.Frame(st_row, bg=col["entry"])
                cell.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
                tk.Label(cell, text="%s %d%%" % (lbl, int(val)), bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w")
                cv = tk.Canvas(cell, height=10, bg=col["bg"], highlightthickness=0)
                cv.pack(fill=tk.X, pady=(2, 0))
                pct = max(0.05, min(1.0, float(val) / 100.0))
                def _redraw_bar(evt: 'Any', c: 'Any' = cv, p: 'float' = pct, bc: 'str' = bcol) -> 'None':
                    c.delete("all")
                    w_px = max(12, int(evt.width * p))
                    c.create_rectangle(0, 0, w_px, 10, fill=bc, outline="")
                cv.bind("<Configure>", _redraw_bar)
                cv.create_rectangle(0, 0, int(160 * pct), 10, fill=bcol, outline="")

            # Daily check-in & fortune row
            ci_row = tk.Frame(tab_home, bg=col["bg"])
            ci_row.pack(fill=tk.X, pady=(0, 8))
            today = datetime.now().strftime("%Y-%m-%d")
            checked = self.life.data.get("checkin_date") == today
            if checked:
                ftxt = str(self.life.data.get("today_fortune") or cat_life.CHECKIN_FORTUNES[0])
                tk.Label(ci_row, text="今日运势：%s" % ftxt, bg=col["bg"], fg=col["sub"], font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
            else:
                def _checkin() -> 'None':
                    ok, rew, fortune = self.life.daily_checkin()
                    if ok:
                        status_var.set("签到成功 +%d 币！%s" % (rew, fortune))
                        self._trigger_blush("cat1", 2.4)
                        self._spawn_particles(self.cat1.x, self.cat1.y - 150, "heart", 6)
                        refresh_all()
                tk.Button(ci_row, text="每日贴贴签到 (+10 币 & 今日喵运签)", command=_checkin, bg=col["ok"], fg=col["fg"], bd=0, padx=12, pady=4).pack(side=tk.LEFT)

            tk.Label(tab_home, text="每日轻松任务（零焦虑，随时做）", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
            for q in cat_life.DAILY_QUEST_DEFS:
                qid = q["id"]
                cur = int(daily["progress"].get(qid, 0))
                tgt = int(q["target"])
                claimed = qid in daily["claimed"]
                row = tk.Frame(tab_home, bg=col["entry"], padx=10, pady=5)
                row.pack(fill=tk.X, pady=2)
                tk.Label(row, text="%s  (%d/%d)" % (q["label"], min(cur, tgt), tgt), bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
                if claimed:
                    tk.Label(row, text="已领取", bg=col["entry"], fg=col["sub"], font=("Microsoft YaHei UI", 9)).pack(side=tk.RIGHT)
                elif cur >= tgt:
                    def _claim(q_id: 'str' = qid) -> 'None':
                        ok, rew = self.life.claim_quest(q_id)
                        if ok:
                            status_var.set("领取任务奖励 +%d 小鱼干币！" % rew)
                            self._spawn_particles(self.cat1.x, self.cat1.y - 150, "star", 6)
                            refresh_all()
                    tk.Button(row, text="领 +%d 币" % q["reward"], command=_claim, bg=col["ok"], fg=col["fg"], bd=0, padx=10, pady=2).pack(side=tk.RIGHT)
                else:
                    tk.Label(row, text="奖励 +%d 币" % q["reward"], bg=col["entry"], fg=col["sub"], font=("Microsoft YaHei UI", 9)).pack(side=tk.RIGHT)

            all_done = {q["id"] for q in cat_life.DAILY_QUEST_DEFS}.issubset(set(daily["claimed"]))
            bonus_row = tk.Frame(tab_home, bg=col["bg"], pady=6)
            bonus_row.pack(fill=tk.X)
            if daily.get("all_bonus_claimed"):
                tk.Label(bonus_row, text="今日全勤礼已领取（+15 币 & 免费寻宝券）", bg=col["bg"], fg=col["sub"], font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
            elif all_done:
                def _claim_all() -> 'None':
                    ok, rew, _ = self.life.claim_all_bonus()
                    if ok:
                        status_var.set("今日全勤！+%d 小鱼干币，并获赠 1 次免费寻宝！" % rew)
                        refresh_all()
                tk.Button(bonus_row, text="领取全勤奖励 (+15 币 + 免费寻宝)", command=_claim_all, bg=col["warn"], fg=col["fg"], bd=0, padx=12, pady=4).pack(side=tk.LEFT)

            free_n = int(daily.get("free_expedition", 0))
            exp_txt = "派小猫去寻宝（免费 ×%d）" % free_n if free_n > 0 else "派小猫去寻宝（%d 币）" % cat_life.CatLifeStore.EXPEDITION_COST
            def _exp() -> 'None':
                _, msg = self._expedition_action()
                status_var.set(msg)
                self._check_badges()
                refresh_all()
            tk.Button(bonus_row, text=exp_txt, command=_exp, bg=col["btn"], fg=col["fg"], bd=0, padx=14, pady=4).pack(side=tk.RIGHT)

            # Milestones row (1/3/7/14/30 days)
            tk.Label(tab_home, text="累计陪伴里程碑（零断签惩罚）", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(6, 4))
            m_row = tk.Frame(tab_home, bg=col["bg"])
            m_row.pack(fill=tk.X)
            days_now = self.life.companion_days()
            claimed_ms = set(self.life.data.get("claimed_milestones") or [])
            for ms in cat_life.MILESTONE_REWARDS:
                req_d = int(ms["days"])
                if req_d in claimed_ms:
                    tk.Label(m_row, text="%d天已领" % req_d, bg=col["entry"], fg=col["sub"], padx=8, pady=4, font=("Microsoft YaHei UI", 8)).pack(side=tk.LEFT, padx=3)
                elif days_now >= req_d:
                    def _cms(d_req: 'int' = req_d) -> 'None':
                        _, m_msg = self.life.claim_milestone(d_req)
                        status_var.set(m_msg)
                        refresh_all()
                    tk.Button(m_row, text="领 %d天礼" % req_d, command=_cms, bg=col["warn"], fg=col["fg"], bd=0, padx=8, pady=3, font=("Microsoft YaHei UI", 8, "bold")).pack(side=tk.LEFT, padx=3)
                else:
                    tk.Label(m_row, text="%d天礼" % req_d, bg=col["entry"], fg=col["sub"], padx=8, pady=4, font=("Microsoft YaHei UI", 8)).pack(side=tk.LEFT, padx=3)

            # Talents row
            tk.Label(tab_home, text="已解锁专属才艺（点击在桌面表演）", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(8, 4))
            t_row = tk.Frame(tab_home, bg=col["bg"])
            t_row.pack(fill=tk.X)
            unlocked_t = {t["id"] for t in self.life.unlocked_talents()}
            for t in cat_life.TALENT_CATALOG:
                tid = t["id"]
                if tid in unlocked_t:
                    tk.Button(t_row, text=t["name"], command=lambda t_id=tid: (win.destroy(), self._perform_talent_action(t_id)),
                              bg=col["ok"], fg=col["fg"], bd=0, padx=10, pady=4, font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT, padx=3)
                else:
                    tk.Label(t_row, text="%s(%s%d)" % (t["name"], cat_life.TRAIT_LABELS.get(t["trait"], ""), int(t["req"])),
                             bg=col["entry"], fg=col["sub"], padx=7, pady=4, font=("Microsoft YaHei UI", 8)).pack(side=tk.LEFT, padx=3)

        def rebuild_snacks() -> 'None':
            for w in tab_snack.winfo_children():
                w.destroy()
            tk.Label(tab_snack, text="零食背包（点击抛喂立即在桌面演出）", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
            for sid, spec in cat_life.SNACK_CATALOG.items():
                cnt = int(self.life.data["inventory"].get(sid, 0))
                row = tk.Frame(tab_snack, bg=col["entry"], padx=10, pady=6)
                row.pack(fill=tk.X, pady=3)
                tk.Label(row, text="%s  ×%d  —  %s" % (spec["name"], cnt, spec["desc"]), bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
                def _buy(s_id: 'str' = sid) -> 'None':
                    _, msg = self.life.buy_snack(s_id, 1)
                    status_var.set(msg)
                    refresh_all()
                def _toss(s_id: 'str' = sid, s_name: 'str' = str(spec["name"])) -> 'None':
                    if int(self.life.data["inventory"].get(s_id, 0)) <= 0:
                        status_var.set("「%s」已吃完，先点击「买」补货吧~" % s_name)
                        return
                    win.destroy()
                    self._toss_snack_action(s_id)
                toss_state = tk.NORMAL if cnt > 0 else tk.DISABLED
                toss_bg = col["ok"] if cnt > 0 else col["btn2"]
                tk.Button(row, text="抛喂", command=_toss, state=toss_state, bg=toss_bg, fg=col["fg"], bd=0, padx=10, pady=3).pack(side=tk.RIGHT, padx=(6, 0))
                tk.Button(row, text="买 (%d币)" % spec["price"], command=_buy, bg=col["btn2"], fg=col["fg"], bd=0, padx=8, pady=3).pack(side=tk.RIGHT)

            tk.Label(tab_snack, text="桌面互动玩具与小事件", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", pady=(14, 6))
            prow = tk.Frame(tab_snack, bg=col["bg"])
            prow.pack(fill=tk.X)
            laser_txt = "停止激光笔" if self.toy.mode == "laser" else "激光笔逗猫"
            feather_txt = "停止羽毛棒" if self.toy.mode == "feather" else "羽毛逗猫棒"
            fish_txt = "停止接小鱼干" if self.toy.mode == "fish_catch" else "20 秒接小鱼干"
            tk.Button(prow, text=laser_txt, command=lambda: (win.destroy(), self._toggle_laser_action()), bg=col["btn"], fg=col["fg"], bd=0, padx=12, pady=6).pack(side=tk.LEFT, padx=(0, 8))
            tk.Button(prow, text=feather_txt, command=lambda: (win.destroy(), self._toggle_feather_action()), bg=col["ok"], fg=col["fg"], bd=0, padx=12, pady=6).pack(side=tk.LEFT, padx=(0, 8))
            tk.Button(prow, text=fish_txt, command=lambda: (win.destroy(), self._start_fish_game_action()), bg=col["warn"], fg=col["fg"], bd=0, padx=12, pady=6).pack(side=tk.LEFT, padx=(0, 8))
            tk.Button(prow, text="小猫出题互动", command=lambda: (win.destroy(), self._trigger_quiz_action()), bg=col["btn2"], fg=col["fg"], bd=0, padx=12, pady=6).pack(side=tk.LEFT)

        def rebuild_wardrobe() -> 'None':
            for w in tab_ward.winfo_children():
                w.destroy()
            owned = set(self.life.data["owned_accessories"])
            owned_beds = set(self.life.data.get("owned_beds") or [])
            who = ward_target["who"]
            eq = self.life.data["equipped"] if who == "cat1" else self.life.data.setdefault("partner_equipped", {"head": "", "neck": ""})

            top_bar = tk.Frame(tab_ward, bg=col["bg"])
            top_bar.pack(fill=tk.X, pady=(0, 6))
            tk.Button(top_bar, text="主猫衣橱", command=lambda: (ward_target.update({"who": "cat1"}), rebuild_wardrobe()),
                      bg=col["ok"] if who == "cat1" else col["btn2"], fg=col["fg"], bd=0, padx=12, pady=3).pack(side=tk.LEFT, padx=(0, 6))
            tk.Button(top_bar, text="小伙伴衣橱", command=lambda: (ward_target.update({"who": "cat2"}), rebuild_wardrobe()),
                      bg=col["ok"] if who == "cat2" else col["btn2"], fg=col["fg"], bd=0, padx=12, pady=3).pack(side=tk.LEFT)
            if who == "cat2" and not self.partner_enabled:
                tk.Label(top_bar, text="提示：右键「互动与玩耍 → 开启小伙伴」即可在桌面看到穿搭效果",
                         bg=col["bg"], fg=col["sub"], font=("Microsoft YaHei UI", 8)).pack(side=tk.LEFT, padx=(10, 0))

            body = tk.Frame(tab_ward, bg=col["bg"])
            body.pack(fill=tk.BOTH, expand=True)

            # Live preview canvas on left
            pv_frame = tk.Frame(body, bg=col["entry"], padx=6, pady=6)
            pv_frame.grid(row=0, column=0, sticky="ns", padx=(0, 8))
            tk.Label(pv_frame, text="实时试穿预览", bg=col["entry"], fg=col["sub"], font=("Microsoft YaHei UI", 8)).pack()
            pv_lbl = tk.Label(pv_frame, bg=col["entry"])
            pv_lbl.pack(pady=6)
            try:
                from PIL import ImageTk
                pv_img = Image.new("RGBA", (180, 176), (0, 0, 0, 0))
                p_breed = str(self.cfg.data.get("cat_breed", "cow")) if who == "cat1" else self._partner_breed_key()
                p_actor = PetActor("pv", 90.0, 162.0, self.poses, None, 0.92, sprite_dir=ASSETS_DIR / "breeds" / p_breed)
                p_actor.pose = "sit"
                # Zero breath phase so wardrobe preview aligns deterministically with accessories
                p_actor.phase = 0.0
                has_pv_bed = bool(who == "cat1" and eq.get("bed"))
                if has_pv_bed:
                    self.acc_renderer.render_bed_on_actor(pv_img, p_actor, str(eq.get("bed")))
                    p_actor.y = 153.0
                p_actor.render_to(pv_img, draw_shadow=not has_pv_bed)
                self.acc_renderer.render_on_actor(pv_img, p_actor, eq, p_breed)
                photo = ImageTk.PhotoImage(pv_img)
                preview_ref[:] = [photo]
                pv_lbl.configure(image=photo)
            except Exception:
                pass

            slots_spec = (("head", "头饰"), ("neck", "颈饰")) if who == "cat2" else (("head", "头饰"), ("neck", "颈饰"), ("bed", "猫窝坐垫"))
            for col_i, (slot, title) in enumerate(slots_spec, start=1):
                box = tk.Frame(body, bg=col["bg"], padx=4)
                box.grid(row=0, column=col_i, sticky="nsew")
                body.columnconfigure(col_i, weight=1)
                tk.Label(box, text=title, bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
                if slot == "bed":
                    for bid, spec in cat_life.BED_CATALOG.items():
                        row = tk.Frame(box, bg=col["entry"], padx=6, pady=4)
                        row.pack(fill=tk.X, pady=2)
                        tk.Label(row, text=spec["name"], bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 8, "bold")).pack(side=tk.LEFT)
                        if bid in owned_beds:
                            worn = eq.get("bed") == bid
                            def _tb(b_id: 'str' = bid) -> 'None':
                                _, msg = self.life.toggle_equip_bed(b_id)
                                status_var.set(msg)
                                self._check_badges()
                                self._render_frame()
                                refresh_all()
                            tk.Button(row, text="收起" if worn else "铺上", command=_tb, bg=col["ok"] if worn else col["btn"], fg=col["fg"], bd=0, padx=7, pady=1, font=("Microsoft YaHei UI", 8)).pack(side=tk.RIGHT)
                        else:
                            def _bb(b_id: 'str' = bid) -> 'None':
                                _, msg = self.life.buy_bed(b_id)
                                status_var.set(msg)
                                self._check_badges()
                                self._render_frame()
                                refresh_all()
                            tk.Button(row, text="%d币" % spec["price"], command=_bb, bg=col["btn2"], fg=col["fg"], bd=0, padx=7, pady=1, font=("Microsoft YaHei UI", 8)).pack(side=tk.RIGHT)
                else:
                    for aid, spec in cat_life.ACCESSORY_CATALOG.items():
                        if spec["slot"] != slot:
                            continue
                        row = tk.Frame(box, bg=col["entry"], padx=6, pady=4)
                        row.pack(fill=tk.X, pady=2)
                        tk.Label(row, text=spec["name"], bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 8, "bold")).pack(side=tk.LEFT)
                        if aid in owned:
                            worn = eq.get(slot) == aid
                            def _tog(a_id: 'str' = aid, w_who: 'str' = who) -> 'None':
                                if w_who == "cat2":
                                    _, msg = self.life.toggle_partner_equip(a_id)
                                else:
                                    _, msg = self.life.toggle_equip(a_id)
                                status_var.set(msg)
                                self._check_badges()
                                self._render_frame()
                                refresh_all()
                            tk.Button(row, text="摘下" if worn else "穿戴", command=_tog, bg=col["ok"] if worn else col["btn"], fg=col["fg"], bd=0, padx=7, pady=1, font=("Microsoft YaHei UI", 8)).pack(side=tk.RIGHT)
                        else:
                            def _buy_a(a_id: 'str' = aid, w_who: 'str' = who) -> 'None':
                                _, msg = self.life.buy_accessory(a_id, target=w_who)
                                status_var.set(msg)
                                self._check_badges()
                                self._render_frame()
                                refresh_all()
                            tk.Button(row, text="%d币" % spec["price"], command=_buy_a, bg=col["btn2"], fg=col["fg"], bd=0, padx=7, pady=1, font=("Microsoft YaHei UI", 8)).pack(side=tk.RIGHT)

        def rebuild_collection() -> 'None':
            for w in tab_coll.winfo_children():
                w.destroy()
            got = set(self.life.data["treasures"])
            tk.Label(tab_coll, text="奇遇宝物图鉴（已收集 %d / %d）" % (len(got), len(cat_life.TREASURE_CATALOG)), bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", pady=(0, 3))
            lb = tk.Listbox(tab_coll, height=6, bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 8))
            lb.pack(fill=tk.X, pady=(0, 6))
            for tr in cat_life.TREASURE_CATALOG:
                if tr["id"] in got:
                    lb.insert(tk.END, "[%s] %s — %s" % (tr["rarity"], tr["name"], tr["note"]))
                else:
                    lb.insert(tk.END, "[%s] ??? （派小猫出门寻宝解锁）" % tr["rarity"])

            got_b = set(self.life.data.get("unlocked_badges") or [])
            tk.Label(tab_coll, text="喵生纪念徽章（已解锁 %d / %d）" % (len(got_b), len(cat_life.BADGE_CATALOG)), bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", pady=(0, 3))
            bl = tk.Listbox(tab_coll, height=5, bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 8))
            bl.pack(fill=tk.X, pady=(0, 6))
            for b in cat_life.BADGE_CATALOG:
                mark = "[已解锁]" if b["id"] in got_b else "[未解锁]"
                bl.insert(tk.END, "%s %s (+%d币) — %s" % (mark, b["name"], int(b["reward"]), b["desc"]))

            tk.Label(tab_coll, text="最近成长手账", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", pady=(0, 3))
            dl = tk.Listbox(tab_coll, height=5, bg=col["entry"], fg=col["fg"], font=("Microsoft YaHei UI", 8))
            dl.pack(fill=tk.BOTH, expand=True)
            for line in reversed(self.life.data.get("diary") or []):
                dl.insert(tk.END, line)

        def refresh_all() -> 'None':
            update_header()
            rebuild_home()
            rebuild_snacks()
            rebuild_wardrobe()
            rebuild_collection()

        refresh_all()
        self._dialog_open = True
        try:
            win.wait_window()
        finally:
            self._dialog_open = False
            self._hide_hover_and_purr()
            self._ensure_topmost()
            self._render_frame()

    def _open_settings_dialog(self) -> 'None':
        if self._dialog_open:
            return
        import tkinter as tk
        from tkinter import messagebox

        col = self._dialog_colors()
        parent = self._get_tk_root()
        root = tk.Toplevel(parent)
        root.title(self.ui.get("settings_title", "上下班与设置"))
        root.attributes("-topmost", True)
        root.resizable(False, False)
        root.configure(bg=col["bg"], padx=20, pady=16)

        v_start = tk.StringVar(value=self.cfg.data["work_start"])
        v_end = tk.StringVar(value=self.cfg.data["work_end"])
        v_grace = tk.StringVar(value=str(self.cfg.data.get("overtime_grace_min", 5)))
        v_opacity = tk.StringVar(value=str(self.cfg.data.get("opacity", 0.96)))
        v_autostart = tk.BooleanVar(value=bool(self.cfg.data.get("autostart", False)))
        v_dock = tk.BooleanVar(value=bool(self.cfg.data.get("dock_to_window", True)))
        v_pin = tk.BooleanVar(value=bool(self.cfg.data.get("always_on_top", True)))

        tk.Label(root, text="上下班时间", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        for idx, (label, var) in enumerate([
            ("上班时间 (HH:MM)", v_start), ("下班时间 (HH:MM)", v_end),
            ("下班后多久算加班 (分钟)", v_grace), ("透明度 (0.5-1.0)", v_opacity),
        ], start=1):
            tk.Label(root, text=label, bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 9)).grid(row=idx, column=0, sticky="w", pady=4)
            tk.Entry(root, textvariable=var, width=12, bg=col["entry"], fg=col["fg"], insertbackground=col["fg"]).grid(row=idx, column=1, sticky="e", pady=4, padx=(14, 0))

        tk.Label(root, text="桌面行为", bg=col["bg"], fg=col["fg"], font=("Microsoft YaHei UI", 10, "bold")).grid(row=5, column=0, columnspan=2, sticky="w", pady=(12, 4))
        for idx, (label, var) in enumerate([
            ("开机自动启动", v_autostart), ("自动趴在工作窗口上", v_dock), ("窗口置顶", v_pin),
        ], start=6):
            tk.Checkbutton(root, text=label, variable=var, bg=col["bg"], fg=col["fg"], selectcolor=col["entry"], font=("Microsoft YaHei UI", 9)).grid(row=idx, column=0, columnspan=2, sticky="w", pady=2)

        def save_and_close() -> 'None':
            try:
                sh, sm = parse_hhmm(v_start.get())
                eh, em = parse_hhmm(v_end.get())
                grace_m = int(v_grace.get())
                op = float(v_opacity.get())
            except ValueError as exc:
                messagebox.showerror("错误", str(exc), parent=root)
                return
            if (sh, sm) == (eh, em):
                messagebox.showerror("错误", "上班时间与下班时间不能相同", parent=root)
                return
            if not (0 <= grace_m <= 120) or not (0.5 <= op <= 1.0):
                messagebox.showerror("错误", "数值超出有效范围", parent=root)
                return

            self.cfg.data.update({
                "work_start": f"{sh:02d}:{sm:02d}", "work_end": f"{eh:02d}:{em:02d}",
                "overtime_grace_min": grace_m, "opacity": op,
                "dock_to_window": bool(v_dock.get()), "always_on_top": bool(v_pin.get()),
            })
            new_auto = bool(v_autostart.get())
            if new_auto != bool(self.cfg.data.get("autostart", False)):
                if set_windows_autostart(new_auto):
                    self.cfg.data["autostart"] = new_auto
                else:
                    messagebox.showwarning("提示", "开机自启动设置失败，请检查系统权限。", parent=root)
            self._set_window_topmost(bool(self.cfg.data["always_on_top"]))
            self._pill_cache_key = None
            self.cfg.save()
            self._update_countdown()
            root.destroy()

        btn_row = tk.Frame(root, bg=col["bg"])
        btn_row.grid(row=9, column=0, columnspan=2, pady=(14, 0), sticky="e")
        tk.Button(btn_row, text=self.ui.get("btn_save", "保存"), command=save_and_close, bg=col["btn"], fg=col["fg"], bd=0, padx=16, pady=5).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_row, text=self.ui.get("btn_cancel", "取消"), command=root.destroy, bg=col["btn2"], fg=col["fg"], bd=0, padx=16, pady=5).pack(side=tk.LEFT, padx=5)
        self._dialog_open = True
        try:
            root.wait_window()
        finally:
            self._dialog_open = False
            self._hide_hover_and_purr()
            self._ensure_topmost()
            self._render_frame()

    def _wnd_proc(self, hwnd: 'int', msg: 'int', wparam: 'int', lparam: 'int') -> 'int':
        if msg == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if msg == WM_TIMER:
            self._on_tick()
            return 0
        if msg == WM_LBUTTONDBLCLK:
            return 0
        if msg == WM_LBUTTONDOWN:
            lx = ctypes.c_short(lparam & 0xFFFF).value
            ly = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            self._suppress_drag = bool(
                self.toy.mode in ("laser", "feather", "fish_catch")
                and self._point_in_box(lx, ly, self.toy.hud_close_box)
            )
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            self._press_screen = (pt.x, pt.y)
            self._drag_offset_x = pt.x - int(self.win_x)
            self._drag_offset_y = pt.y - int(self.win_y)
            self._last_drag_x = float(pt.x)
            self._dragging = False
            user32.SetCapture(hwnd)
            return 0
        if msg == WM_MOUSEMOVE:
            if (wparam & 0x0001) and not self._suppress_drag:
                pt = POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                if abs(pt.x - self._press_screen[0]) > 10 or abs(pt.y - self._press_screen[1]) > 10:
                    self._dragging = True
                if self._dragging:
                    dx = float(pt.x) - self._last_drag_x
                    self._last_drag_x = float(pt.x)
                    swing = max(-14.0, min(14.0, dx * 0.85))
                    self.cat1.is_dragged = True
                    self.cat1.drag_tilt_target = swing
                    if self.partner_enabled:
                        self.cat2.is_dragged = True
                        self.cat2.drag_tilt_target = swing * 0.85
                    self.win_x = self.target_win_x = float(pt.x - self._drag_offset_x)
                    self.win_y = self.target_win_y = float(pt.y - self._drag_offset_y)
                    self._render_frame()
            return 0
        if msg == WM_LBUTTONUP:
            user32.ReleaseCapture()
            self._suppress_drag = False
            if self._dragging:
                self._dragging = False
                self.cat1.is_dragged = False
                self.cat1.drag_tilt_target = 0.0
                self.cat1.nudge_impulse(tilt_impulse=0.0, squish_impulse=3.2, hop_impulse=0.0)
                if self.partner_enabled:
                    self.cat2.is_dragged = False
                    self.cat2.drag_tilt_target = 0.0
                    self.cat2.nudge_impulse(tilt_impulse=0.0, squish_impulse=2.8, hop_impulse=0.0)
                baseline_y = self.win_y + self.CAT_BASELINE_Y
                keep_docked = False
                if self.last_fg is not None and not self.last_fg.is_fullscreen:
                    wa_t = self.last_fg.work_area[1]
                    near_nonmax = abs(baseline_y - self.last_fg.top) <= 65
                    near_max = self.last_fg.top < wa_t + 65 and (abs(baseline_y - wa_t) <= 90 or abs(self.win_y - (wa_t - 78)) <= 90)
                    keep_docked = near_nonmax or near_max
                if keep_docked and self.last_fg is not None:
                    self.cfg.data["dock_to_window"] = True
                    self.cfg.data["dock_offset_right"] = max(8, int(self.last_fg.right - self.WIN_W - self.win_x))
                else:
                    self.cfg.data["dock_to_window"] = False
                    self._show_bubble(self.phrases.pick("dock_disabled_hint", self._phrase_ctx(), fallback_text="已切换为自由摆放，右键可重新趴回窗口~"), 3.0)
                self.cfg.data["window_x"] = int(self.win_x)
                self.cfg.data["window_y"] = int(self.win_y)
                self.cfg.save()
            else:
                lx = ctypes.c_short(lparam & 0xFFFF).value
                ly = ctypes.c_short((lparam >> 16) & 0xFFFF).value
                self._handle_click(lx, ly)
            return 0
        if msg == WM_RBUTTONUP:
            if self.toy.mode == "fish_catch":
                self._stop_fish_game_action()
                return 0
            if self.toy.mode == "laser":
                self._toggle_laser_action()
                return 0
            if self.toy.mode == "feather":
                self._toggle_feather_action()
                return 0
            self._show_context_menu()
            return 0
        if msg == WM_KEYDOWN:
            if wparam == VK_ESCAPE:
                if self.toy.mode == "fish_catch":
                    self._stop_fish_game_action()
                    return 0
                if self.toy.mode == "laser":
                    self._toggle_laser_action()
                    return 0
                if self.toy.mode == "feather":
                    self._toggle_feather_action()
                    return 0
            return 0
        if msg == WM_MBUTTONUP:
            self._toggle_card_visibility()
            self._render_frame()
            return 0
        if msg == WM_ENDSESSION:
            if wparam:
                self._save_all_state()
            return 0
        if msg == WM_DESTROY:
            user32.KillTimer(hwnd, 1)
            self._release_dib_buffer()
            self._save_all_state()
            self.hwnd = 0
            if getattr(self, "_tk_root", None) is not None:
                try:
                    self._tk_root.destroy()
                except Exception:
                    pass
                self._tk_root = None
            user32.PostQuitMessage(0)
            self.running = False
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _save_all_state(self) -> 'None':
        try:
            self._sync_unclocked_heartbeat()
        except Exception:
            pass
        try:
            self.cfg.data["pet_state"] = self.pet_state.to_dict()
            self.cfg.save()
        except Exception:
            pass
        try:
            self.life.save()
        except Exception:
            pass
        try:
            self.record_store.save()
        except Exception:
            pass

    def run(self) -> 'None':
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


def run_self_tests() -> 'None':
    s_before = CountdownEngine.compute(datetime(2026, 12, 7, 8, 30, 0), "09:00", "18:00")
    assert s_before.phase == "before_work" and s_before.remaining_seconds == 1800
    s_lunch = CountdownEngine.compute(datetime(2026, 12, 7, 12, 15, 0), "09:00", "18:00")
    assert s_lunch.prompt_bucket == "lunch_break"
    s_tea = CountdownEngine.compute(datetime(2026, 12, 7, 15, 0, 0), "09:00", "18:00")
    assert s_tea.prompt_bucket == "afternoon_tea"
    s_soon = CountdownEngine.compute(datetime(2026, 12, 7, 17, 45, 0), "09:00", "18:00")
    assert s_soon.phase == "working_soon" and s_soon.remaining_seconds == 900
    s_late = CountdownEngine.compute(datetime(2026, 12, 7, 21, 0, 0), "09:00", "18:00")
    assert s_late.phase == "off_work" and s_late.prompt_bucket == "overtime_care"
    s_night = CountdownEngine.compute(datetime(2026, 12, 7, 23, 0, 0), "22:00", "06:00")
    assert s_night.phase == "working_early" and s_night.remaining_seconds == 7 * 3600

    assert get_affection_level_index(0) == 0
    assert get_affection_level_index(15) == 1
    assert get_affection_level_index(250) == 5

    rt = OffWorkReminderTracker()
    assert rt.check("2026-12-07", "working_soon", 1200, [30, 15, 5]) is None
    assert rt.check("2026-12-07", "working_soon", 900, [30, 15, 5]) == 15
    assert rt.check("2026-12-07", "off_work", 0, [30, 15, 5]) == 0

    for prefix in ("cat_main", "cat_partner"):
        for pose in ("peek", "sleep", "loaf", "fishing", "lie", "play", "sit"):
            p = ASSETS_DIR / f"{prefix}_{pose}.png"
            assert p.exists(), f"Missing sprite: {p}"
    # Multi-frame breed sprite integrity check (4 breeds x 5 core poses x 4 frames)
    for breed in BREED_KEYS:
        bdir = ASSETS_DIR / "breeds" / breed
        for pose in ("sit", "loaf", "sleep", "play", "eat"):
            for fi in range(1, 5):
                fp = bdir / f"{pose}_f{fi}.png"
                assert fp.exists(), f"Missing multi-frame sprite: {fp}"
                im = Image.open(fp).convert("RGBA")
                assert im.size == (176, 176), f"Unexpected normalized size for {fp}: {im.size}"
                assert im.getbbox() is not None, f"Empty sprite frame: {fp}"

    # Anti-anxiety PetNeedsState invariants (72h offline decay keeps soft floors)
    st = PetNeedsState(satiety=80.0, mood=85.0, energy=80.0, last_ts=1000.0)
    st.step(72 * 3600.0, is_sleeping=False, phase="overtime")
    assert st.satiety >= PetNeedsState.SATIETY_MIN
    assert st.mood >= PetNeedsState.MOOD_MIN
    assert st.energy >= PetNeedsState.ENERGY_MIN
    st_off = PetNeedsState.from_dict({"satiety": 90.0, "mood": 90.0, "energy": 90.0, "last_ts": 1000.0}, now_ts=1000.0 + 999999.0)
    assert st_off.satiety > 50.0, f"Offline cap failed: {st_off.satiety}"

    # Offscreen rendering & falsifiable bug-fix verification across themes, fonts, toys & layouts
    def _box_overlap(a: 'tuple[int, int, int, int]', b: 'tuple[int, int, int, int]') -> 'int':
        ox = max(0, min(a[2], b[2]) - max(a[0], b[0]))
        oy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
        return ox * oy

    def _check_no_tofu(font_obj: Any, chars: 'str', label: 'str') -> 'None':
        def _glyph(ch: 'str') -> 'bytes':
            im = Image.new("L", (28, 28), 0)
            ImageDraw.Draw(im).text((4, 4), ch, fill=255, font=font_obj)
            return im.tobytes()

        tofu = _glyph("\ufffd")
        seen: 'dict[str, bytes]' = {}
        for ch in chars:
            bmp = _glyph(ch)
            assert bmp != tofu, f"Tofu glyph detected in {label} for {ch!r}"
            assert bmp not in seen.values(), f"Duplicate/collapsed glyph in {label} for {ch!r}"
            seen[ch] = bmp

    cfg = ConfigManager()
    dummy = object.__new__(OffWorkCatLayeredApp)
    dummy.cfg = cfg
    dummy.ui = cfg.data["ui_text"]
    dummy.record_store = OffWorkRecordStore()
    dummy.hwnd = 0
    dummy.last_fg = None
    dummy.win_x = dummy.win_y = 0.0
    dummy._init_fonts()
    dummy._font_cache = {}
    dummy._emote_cache = {}
    dummy._pill_cache_key = dummy._pill_cache_img = None
    dummy._bubble_cache_key = dummy._bubble_cache_img = None
    dummy._persona_revision = 1
    dummy.persona_rt = cat_custom.build_default_runtime({}, 2, 36, 72)
    dummy.poses = dummy.persona_rt.poses
    dummy.partner_enabled = True
    dummy._partner_offset = 58
    dummy.cat1 = PetActor("cat_main", 122.0, float(OffWorkCatLayeredApp.CAT_BASELINE_Y), dummy.poses, None, 1.0, sprite_dir=ASSETS_DIR / "breeds" / "cow")
    dummy.cat2 = PetActor("cat_partner", 238.0, float(OffWorkCatLayeredApp.CAT_BASELINE_Y), dummy.poses, None, 1.0, sprite_dir=ASSETS_DIR / "breeds" / "orange")
    dummy.cat1.trigger_emote("heart_pop", 2.0)
    dummy.cat2.trigger_emote("sparkle", 2.0)
    dummy.acc_renderer = cat_life.AccessoryRenderer()
    dummy.toy = cat_life.ToySession()
    dummy._dragging = False
    dummy._suppress_drag = False
    dummy._dialog_open = False
    dummy._hover_over_sec = 0.0
    dummy._hover_leave_sec = 0.0
    dummy._hover_bar_alpha = 0.0
    dummy._hover_btn_boxes = {}
    dummy._hover_rub_dist = 0.0
    dummy._purr_charge = 0.0
    dummy._purr_target = "cat1"
    dummy._last_purr_box = (0, 0, 0, 0)
    dummy._last_bubble_box = (0, 0, 0, 0)
    dummy._cursor_local_pt = None
    dummy._blush_timer = 0.0
    dummy._blush_target = "cat1"
    dummy._float_texts = []
    dummy._quiz_active = None
    dummy._quiz_timer = 0.0
    dummy._quiz_cd = 1500.0
    dummy._quiz_boxes = ((0, 0, 0, 0), (0, 0, 0, 0))
    dummy._active_work_sec = 0.0
    dummy._talent_cd = 1000.0
    dummy._last_bed_box = (0, 0, 0, 0)
    dummy._user_away = False
    dummy._dnd = False
    dummy.pet_state = PetNeedsState()
    dummy.particles = [Particle(180.0, 120.0, 10.0, -30.0, "confetti", 1.0, 1.5), Particle(140.0, 110.0, 0.0, -20.0, "coffee_steam", 1.0, 1.5)]
    dummy.bubble_text = "测试气泡弹出"
    dummy.bubble_timer = 2.0
    dummy.bubble_total = 3.0
    dummy.bubble_priority = 0
    dummy.bubble_speaker = "cat2"
    dummy.pomo_active = dummy.pomo_on_break = dummy.pomo_long_break = False
    dummy.pomo_round = 0
    dummy.temp_card_timer = 0.0
    dummy.is_rest_day = dummy.clocked_out_today = dummy.is_overtime_unclocked = dummy.is_pending_clockout = False
    dummy.clocked_out_time_str = ""
    dummy.current_phase = "working_mid"
    dummy.display_time = "01:23:45"
    dummy.display_prompt = "测试卡片流光渲染"
    dummy.progress_ratio = 0.65
    dummy._anim_clock = 0.8
    dummy._digit_pop_timer = 0.1
    dummy._digit_pop_mask = (False, False, True)
    saved_frames: 'list[Image.Image]' = []
    dummy._push_rgba_to_window = lambda im: saved_frames.append(im)
    orig_theme = cfg.data.get("theme")
    orig_style = cfg.data.get("card_style")

    # Real production font CJK glyph check (prevents tofu regressions like □□)
    _check_no_tofu(dummy.font_hud, "得分激光笔扑中", "font_hud")
    _check_no_tofu(dummy.font_tip, "喂食激光接鱼小屋", "font_tip")
    _check_no_tofu(dummy.font_small, "得分喂食小屋", "font_small")

    with tempfile.TemporaryDirectory() as tmpdir:
        dummy.life = cat_life.CatLifeStore(Path(tmpdir) / "life.json")
        dummy.life.data["equipped"] = {"head": "crown_gold", "neck": "bell_collar"}
        try:
            for th in THEME_KEYS:
                for cs in CARD_STYLE_KEYS:
                    cfg.data["theme"] = th
                    cfg.data["card_style"] = cs
                    dummy._pill_cache_key = dummy._bubble_cache_key = None
                    dummy._render_frame()
            assert len(saved_frames) == len(THEME_KEYS) * len(CARD_STYLE_KEYS)
            for im in saved_frames:
                assert im.size == (OffWorkCatLayeredApp.WIN_W, OffWorkCatLayeredApp.WIN_H)
                assert im.getbbox() is not None

            # Zero-overlap checks: solo, duo, and maximized-docked (win_y=-78)
            for solo, win_y_val, purr_tgt in ((True, 0.0, "cat1"), (False, 0.0, "cat1"), (False, 0.0, "cat2"), (True, -78.0, "cat1")):
                dummy.partner_enabled = not solo
                dummy.win_y = win_y_val
                dummy.last_fg = None
                dummy._sync_partner_positions()
                dummy.cat1.x = dummy.cat1.target_x
                dummy.cat2.x = dummy.cat2.target_x
                dummy._purr_charge = 0.65
                dummy._purr_target = purr_tgt
                dummy._hover_bar_alpha = 1.0
                dummy.bubble_text = "测试气泡不遮挡呼噜环"
                dummy.bubble_timer = 2.0
                dummy.bubble_total = 3.0
                dummy._render_frame()
                assert dummy._last_purr_box[2] > dummy._last_purr_box[0], "Purr ring box missing"
                assert _box_overlap(dummy._last_bubble_box, dummy._last_purr_box) == 0, (
                    f"Bubble {dummy._last_bubble_box} overlaps purr ring {dummy._last_purr_box}"
                )
                for bid, b_box in dummy._hover_btn_boxes.items():
                    assert _box_overlap(dummy._last_bubble_box, b_box) == 0, (
                        f"Bubble {dummy._last_bubble_box} overlaps hover button {bid} {b_box}"
                    )
                    if not solo:
                        assert b_box[0] >= dummy.cat2_box[2] - 24 or _box_overlap(b_box, dummy.cat2_box) == 0, (
                            f"Duo hover button {bid} {b_box} collides with cat2 {dummy.cat2_box}"
                        )
                        assert b_box[2] <= OffWorkCatLayeredApp.WIN_W, f"Hover button {bid} clips right edge"

            # Toy HUD zero-overlap, edge-clipping & exit cleanup checks
            dummy.win_y = 0.0
            dummy._purr_charge = 0.0
            dummy._hover_bar_alpha = 0.0
            for mode in ("fish_catch", "laser"):
                for solo in (True, False):
                    dummy.partner_enabled = not solo
                    dummy._sync_partner_positions()
                    if mode == "fish_catch":
                        expected_pose = "knead" if solo else "loaf"
                        dummy.cat1.pose = expected_pose
                        dummy._start_fish_game_action()
                        assert dummy.cat1.pose == expected_pose and dummy.cat1.override_pose == expected_pose, (
                            f"fish_catch changed pose from {expected_pose} to {dummy.cat1.pose}/{dummy.cat1.override_pose}"
                        )
                    else:
                        dummy._toggle_laser_action()
                    for ext_x in (-100.0, 600.0):
                        for _ in range(15 if mode == "fish_catch" else 45):
                            dummy.toy.step(0.016 if mode == "fish_catch" else 0.033, (ext_x, 120.0), dummy.cat1, OffWorkCatLayeredApp.WIN_W, top_y=8)
                        assert 82.0 <= dummy.cat1.x <= (OffWorkCatLayeredApp.WIN_W - 82.0), f"{mode} x out of bounds: {dummy.cat1.x}"
                        if mode == "fish_catch":
                            exp_edge = 82.0 if ext_x < 0 else (OffWorkCatLayeredApp.WIN_W - 82.0)
                            assert abs(dummy.cat1.x - exp_edge) < 8.0, f"fish_catch tracking too slow: x={dummy.cat1.x} vs {exp_edge}"
                        saved_frames.clear()
                        dummy._render_frame()
                        assert _box_overlap(dummy._last_bubble_box, dummy.toy.hud_box) == 0, (
                            f"{mode} bubble {dummy._last_bubble_box} overlaps HUD {dummy.toy.hud_box}"
                        )
                        # Check cat sprite alone (no particles/cards) doesn't touch left/right edges
                        cat_only = Image.new("RGBA", (OffWorkCatLayeredApp.WIN_W, OffWorkCatLayeredApp.WIN_H), (0, 0, 0, 0))
                        dummy.cat1.render_to(cat_only, draw_shadow=False)
                        alpha_band = cat_only.split()[3]
                        assert alpha_band.crop((0, 0, 1, OffWorkCatLayeredApp.WIN_H)).getbbox() is None, f"{mode} clipped left edge"
                        assert alpha_band.crop((OffWorkCatLayeredApp.WIN_W - 1, 0, OffWorkCatLayeredApp.WIN_W, OffWorkCatLayeredApp.WIN_H)).getbbox() is None, f"{mode} clipped right edge"

                    # Exit via HUD [x] click for fish_catch or toggle for laser
                    cx = (dummy.toy.hud_close_box[0] + dummy.toy.hud_close_box[2]) // 2
                    cy = (dummy.toy.hud_close_box[1] + dummy.toy.hud_close_box[3]) // 2
                    dummy._handle_click(cx, cy)
                    assert dummy.toy.mode == "", f"{mode} failed to exit on HUD [x] click"
                    assert dummy.cat1._plan == [] and dummy.cat1.override_pose is None and not dummy.cat1.facing_flip
                    exp_x = 180.0 if solo else 122.0
                    assert abs(dummy.cat1.target_x - exp_x) < 1e-6, f"{mode} target_x {dummy.cat1.target_x} != {exp_x}"

            # v2 regression assertions: bed strictly above card y=204, blush below eyes, feather wand flick & [x] exit, quiz protection
            dummy.partner_enabled = False
            dummy._sync_partner_positions()
            dummy.cat1.x = dummy.cat1.target_x
            dummy.cat1.pose = "sit"
            dummy.life.data["equipped"]["bed"] = "donut_cream"
            dummy._blush_timer = 2.0
            dummy._blush_target = "cat1"
            dummy._render_frame()
            assert dummy._last_bed_box[3] <= 203, f"Bed clipped by countdown card: {dummy._last_bed_box}"
            bx_c, by_c = dummy.acc_renderer.render_blush_on_actor(Image.new("RGBA", (360, 344)), dummy.cat1, 1.0, "cow")
            assert by_c >= 124, f"Sit blush too high (on eyes): y={by_c}"

            dummy._toggle_feather_action()
            assert dummy.toy.mode == "feather"
            # Left click on body flicks feather instead of quitting
            dummy._handle_click(180, 140)
            assert dummy.toy.mode == "feather", "Feather mode should flick, not exit on non-[x] click"
            fcx = (dummy.toy.hud_close_box[0] + dummy.toy.hud_close_box[2]) // 2
            fcy = (dummy.toy.hud_close_box[1] + dummy.toy.hud_close_box[3]) // 2
            dummy._handle_click(fcx, fcy)
            assert dummy.toy.mode == "" and dummy.cat1._plan == []

            dummy._trigger_quiz_action()
            assert dummy._quiz_active is not None
            # Low priority bubble must not overwrite active quiz
            q_before = dummy.bubble_text
            dummy._show_bubble("普通闲聊", 3.0, priority=30)
            assert dummy._quiz_active is not None and dummy.bubble_text == q_before
            # High priority bubble clears active quiz cleanly
            dummy._show_bubble("高优先级通知", 3.0, force=True, priority=85)
            assert dummy._quiz_active is None
        finally:
            cfg.data["theme"] = orig_theme
            cfg.data["card_style"] = orig_style
    # Exhaustive 20-line click shuffle-bag test (0 repeats within full cycle, no boundary repeat)
    raw_sc = list(DEFAULT_CONFIG["interactions"]["single_click"])
    assert len(raw_sc) == 20
    pe_rt = cat_custom.build_default_runtime({"single_click": raw_sc}, 2, 36, 72)
    picks = [pe_rt.phrases.pick("single_click", {}) for _ in range(21)]
    assert len(set(picks[:20])) == 20, f"Expected 20 unique click phrases, got {len(set(picks[:20]))}"
    assert picks[20] != picks[19], "Boundary repeat detected across shuffle-bag reset"

    # Batch 1 regression checks: atomic/corrupt-safe stores, spring stability, ticket rollover
    with tempfile.TemporaryDirectory() as reg_tmp:
        reg_dir = Path(reg_tmp)
        # 1. ConfigManager tolerates UTF-8 BOM and malformed schedule/version types
        bad_cfg_p = reg_dir / "cfg.json"
        bad_cfg_p.write_text(
            '\ufeff{"config_version": "bad", "schedule": {"lunch_window": [1130, 1330]}, "quiet": {"dnd_windows": [[null, "13:00"]]}}',
            encoding="utf-8",
        )
        cm = ConfigManager(bad_cfg_p)
        assert cm.data["schedule"]["lunch_window"] == ["11:30", "13:30"]
        assert cm.data["quiet"]["dnd_windows"] == []

        # 2. OffWorkRecordStore backs up corrupt JSON and preserves BOM JSON
        rec_p = reg_dir / "rec.json"
        rec_p.write_text("{corrupt", encoding="utf-8")
        rs_bad = OffWorkRecordStore(rec_p)
        assert rs_bad.records == {}
        assert list(reg_dir.glob("rec.json.bak_corrupt_*")), "Corrupt records backup missing"
        rec_p.write_text('\ufeff{"version": 1, "records": {"2026-12-07": {"date": "2026-12-07", "status": "on_time"}}}', encoding="utf-8")
        rs_bom = OffWorkRecordStore(rec_p)
        assert "2026-12-07" in rs_bom.records

        # 3. CatLifeStore preserves unused milestone expedition tickets across midnight & backs up corrupt JSON
        life_p = reg_dir / "life.json"
        life_p.write_text("{corrupt", encoding="utf-8")
        ls_bad = cat_life.CatLifeStore(life_p)
        assert list(reg_dir.glob("life.json.bak_corrupt_*")), "Corrupt life backup missing"
        ls_bad.data["daily"]["date"] = "2026-12-01"
        ls_bad.data["daily"]["free_expedition"] = 3
        ls_bad.touch_today("2026-12-02")
        assert ls_bad.data["daily"]["free_expedition"] == 3, f"Milestone tickets wiped: {ls_bad.data['daily']['free_expedition']}"
        ls_bad.data["daily"]["free_expedition"] = 0
        ls_bad.touch_today("2026-12-03")
        assert ls_bad.data["daily"]["free_expedition"] == 1

    # 4. Spring physics stability at 6 fps (dt=0.1) over 60 steps
    sp_actor = PetActor("cat_main", 180.0, 208.0, dummy.poses, None, 1.0, sprite_dir=ASSETS_DIR / "breeds" / "cow")
    sp_actor.squish_vel = 3.2
    for _ in range(60):
        sp_actor.update(0.1, "sit")
    assert abs(sp_actor.squish) < 0.02 and abs(sp_actor.squish_vel) < 0.05, (
        f"Spring diverged at dt=0.1: squish={sp_actor.squish}, vel={sp_actor.squish_vel}"
    )

    # Batch 2 regression checks: cross-midnight shifts/reminders, streak, partner wardrobe, custom engine
    sched_wd = {"workdays": [0, 1, 2, 3, 4], "holidays": [], "makeup_workdays": []}
    # Friday 2026-12-11 night shift 22:00-06:00 checked at Saturday 01:00 stays working
    s_fri_night = CountdownEngine.compute(datetime(2026, 12, 12, 1, 0, 0), "22:00", "06:00", sched_wd)
    assert s_fri_night.phase.startswith("working") and s_fri_night.shift_date == "2026-12-11", f"Night shift broken: {s_fri_night}"
    # Monday 2026-12-14 01:00 after rest Sunday stays rest_day (no fabricated Sunday night shift)
    s_sun_night = CountdownEngine.compute(datetime(2026, 12, 14, 1, 0, 0), "22:00", "06:00", sched_wd)
    assert s_sun_night.phase == "rest_day", f"Fabricated Sunday shift: {s_sun_night}"

    # Reminder tracker must not fire false working milestone on before_work -> working transition
    rt2 = OffWorkReminderTracker()
    assert rt2.check("2026-12-07", "before_work", 3600, [30, 15, 5]) is None
    assert rt2.check("2026-12-07", "working_early", 1200, [30, 15, 5]) is None

    with tempfile.TemporaryDirectory() as reg2_tmp:
        reg2_dir = Path(reg2_tmp)
        # on_time_streak counts "early" as on-time and respects schedule
        rs2 = OffWorkRecordStore(reg2_dir / "rec2.json")
        rs2.records = {
            "2026-12-10": {"date": "2026-12-10", "status": "early", "clock_out_time": "17:55", "overtime_min": 0},
            "2026-12-11": {"date": "2026-12-11", "status": "on_time", "clock_out_time": "18:02", "overtime_min": 0},
        }
        sm2 = rs2.summarize(ref_date=datetime(2026, 12, 11, 18, 5, 0), schedule=sched_wd)
        assert sm2["on_time_streak"] == 2, f"Expected streak 2, got {sm2}"

        # Partner wardrobe purchase equips onto cat2, not cat1
        ls2 = cat_life.CatLifeStore(reg2_dir / "life2.json")
        ls2.data["coins"] = 200
        ok_b, _ = ls2.buy_accessory("sunglasses", target="cat2")
        assert ok_b and ls2.data["partner_equipped"]["head"] == "sunglasses" and ls2.data["equipped"]["head"] != "sunglasses"

        # Custom engine: wrap_display termination, ID_RE newline rejection, pool weight preservation, non-destructive migration
        assert cat_custom.wrap_display("小猫", max_units=1, max_lines=0) == ["小", "猫"]
        assert not cat_custom.ID_RE.match("my-cat\n")
        _, _, m_pools, _ = cat_custom.merge_poses({"idle_pools": {"working_mid": [{"pose": "sleep", "weight": 3.5}]}})
        assert m_pools["working_mid"][0]["weight"] == 3.5
        v_errs = cat_custom.validate_poses(
            {"poses": {"sit": {"breath": "bad", "particles": 123, "hit_zones": {"head": [0.8, 0.1, 0.2, 0.5]}}},
             "bindings": {"pet": {"by_zone": ["not-a-dict"]}}},
            reg2_dir,
        )
        assert len(v_errs) >= 4, f"Expected >=4 validation errors, got {v_errs}"

        # Existing my-cat persona must not be overwritten by legacy migration
        existing_mc = reg2_dir / "custom" / "personas" / "my-cat"
        existing_mc.mkdir(parents=True, exist_ok=True)
        (existing_mc / "persona.json").write_text('{"id": "my-cat", "name": "KeepMe"}', encoding="utf-8")
        mig_cfg = {"customization": {"migrated": False, "active_persona": "default"}, "prompts": {"off_work": ["Custom!"]}, "interactions": {}}
        mig_id, mig_ok = cat_custom.migrate_legacy_config(mig_cfg, reg2_dir, {"off_work": ["Default"]}, {})
        assert mig_ok and mig_id and mig_id != "my-cat"
        assert "KeepMe" in (existing_mc / "persona.json").read_text(encoding="utf-8")

    assert set(THEMES.keys()) == set(THEME_KEYS)
    print("All self-tests passed (fonts/glyphs, zero-overlap, edge-bounds, toy exits, 20-cycle phrases, 3x3 render, batch1+2-regressions).")


def main() -> 'int':
    parser = argparse.ArgumentParser(description="Lightweight Win32 Desktop Cat Companion")
    parser.add_argument("--test", action="store_true", help="Run self-tests and exit")
    parser.add_argument("--safe", action="store_true", help="Ignore custom/ personas and use built-in defaults")
    parser.add_argument("--persona", default="", help="Override active persona id for this run")
    args = parser.parse_args()

    rc = 0
    try:
        if args.test:
            run_self_tests()
        elif not IS_WINDOWS:
            print("offwork_cat.py GUI requires Windows. On macOS, run: python3 macos/offwork_cat_mac.py")
            rc = 1
        else:
            cfg = ConfigManager()
            if args.safe:
                cfg.data.setdefault("customization", {})["enabled"] = False
            if args.persona:
                cfg.data.setdefault("customization", {})["active_persona"] = args.persona
            app = OffWorkCatLayeredApp(cfg)
            app.run()
    except Exception:
        traceback.print_exc()
        rc = 1

    if len(sys.argv) == 1 and sys.stdout is not None and sys.stdout.isatty():
        input("\nPress Enter to close ...")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())