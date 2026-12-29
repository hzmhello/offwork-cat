"""Native macOS AppKit runner for OffWork Cat (灵魂喵伴).

Reuses the cross-platform core engine from ``offwork_cat.py``, persona engine
from ``offwork_cat_custom.py``, and gamification engine from ``offwork_cat_life.py``.
Provides:
- Borderless, non-activating, per-pixel alpha ``NSPanel`` floating across Spaces
- macOS menu bar icon (``NSStatusItem``) with live-updating ``NSMenu``
- Full right-click context menu matching Windows commands
- ``Quartz`` window top-edge docking & idle detection (graceful fallback)
- Native ``NSAlert`` dialogs (zero Tcl/Tk conflicts inside AppKit run loop)
- Headless ``--test`` and timed ``--smoke-gui-sec`` verification flags
"""

from __future__ import annotations

import argparse
from datetime import datetime
import io
import math
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
import traceback
from typing import Any

# Ensure repo root is importable when running from source
if not getattr(sys, "frozen", False):
    _REPO_ROOT = Path(__file__).resolve().parent.parent
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))

import offwork_cat as oc  # noqa: E402
import offwork_cat_custom as cat_custom  # noqa: E402
import offwork_cat_life as cat_life  # noqa: E402

from PIL import Image  # noqa: E402

# Optional native macOS bindings (absent only when syntax-checking on non-macOS)
try:
    import AppKit  # type: ignore
    import Foundation  # type: ignore
    import objc  # type: ignore
    from PyObjCTools import AppHelper  # type: ignore
    HAS_APPKIT = True
except Exception:
    AppKit = None  # type: ignore
    Foundation = None  # type: ignore
    objc = None  # type: ignore
    AppHelper = None  # type: ignore
    HAS_APPKIT = False

try:
    import Quartz  # type: ignore
    HAS_QUARTZ = True
except Exception:
    Quartz = None  # type: ignore
    HAS_QUARTZ = False


# Extra macOS-local menu tags for theme & card mode quick access
CMD_MAC_THEME_BASE = 3100
CMD_MAC_CARD_BASE = 3200
CMD_MAC_CHECKIN = 3301
CMD_MAC_CLAIM_QUESTS = 3302
CMD_MAC_EXPORT_CSV = 3303
CMD_MAC_OPEN_DATA_DIR = 3304
CMD_MAC_RELOAD_PERSONA = 3305
CMD_MAC_SNACK_BASE = 3400
CMD_MAC_RESET_POS = 3306

IGNORED_MAC_OWNERS = frozenset({
    "Window Server", "Dock", "Control Center", "Notification Center",
    "SystemUIServer", "Spotlight", "WindowManager", "loginwindow",
    "ScreenSaverEngine", "灵魂喵伴", "OffWorkCat", "Python",
})


def get_mac_idle_seconds() -> float:
    """Return seconds since last keyboard/mouse event via Quartz, or 0.0."""
    if not HAS_QUARTZ:
        return 0.0
    try:
        ev = getattr(Quartz, "kCGAnyInputEventType", 0xFFFFFFFF)
        state = getattr(Quartz, "kCGEventSourceStateCombinedSessionState", 0)
        return max(0.0, float(Quartz.CGEventSourceSecondsSinceLastEventType(state, ev)))
    except Exception:
        return 0.0


def _primary_screen_height() -> float:
    """Return primary display height in points (Cocoa origin reference)."""
    if not HAS_APPKIT:
        return 900.0
    screens = AppKit.NSScreen.screens()
    if screens and len(screens) > 0:
        return float(screens[0].frame().size.height)
    return 900.0


def _tl_to_cocoa_origin(x_tl: float, y_tl: float, height: float, primary_h: float | None = None) -> tuple[float, float]:
    """Convert top-left global coords to Cocoa bottom-left window origin."""
    ph = _primary_screen_height() if primary_h is None else float(primary_h)
    return float(x_tl), float(ph - y_tl - height)


def _cocoa_to_tl_point(x_cocoa: float, y_cocoa: float, primary_h: float | None = None) -> tuple[float, float]:
    """Convert Cocoa bottom-left point to top-left global coords."""
    ph = _primary_screen_height() if primary_h is None else float(primary_h)
    return float(x_cocoa), float(ph - y_cocoa)


def _cocoa_rect_to_tl(rect: Any, primary_h: float | None = None) -> tuple[int, int, int, int]:
    """Convert an NSRect (bottom-left) to (left, top, right, bottom) top-left."""
    ph = _primary_screen_height() if primary_h is None else float(primary_h)
    ox = float(rect.origin.x)
    oy = float(rect.origin.y)
    rw = float(rect.size.width)
    rh = float(rect.size.height)
    top = ph - (oy + rh)
    return int(round(ox)), int(round(top)), int(round(ox + rw)), int(round(top + rh))


def _screen_areas_for_tl_rect(left: int, top: int, right: int, bottom: int) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """Return (full_monitor_tl, work_area_tl) for the screen intersecting rect."""
    ph = _primary_screen_height()
    if not HAS_APPKIT:
        return (0, 0, 1440, 900), (0, 25, 1440, 840)
    screens = AppKit.NSScreen.screens()
    if not screens:
        return (0, 0, 1440, 900), (0, 25, 1440, 840)
    cx = (left + right) / 2.0
    cy = (top + bottom) / 2.0
    chosen = screens[0]
    for scr in screens:
        ml, mt, mr, mb = _cocoa_rect_to_tl(scr.frame(), ph)
        if ml <= cx <= mr and mt <= cy <= mb:
            chosen = scr
            break
    mon = _cocoa_rect_to_tl(chosen.frame(), ph)
    work = _cocoa_rect_to_tl(chosen.visibleFrame(), ph)
    return mon, work


def pil_to_nsimage(rgba_img: Image.Image) -> Any:
    """Convert a Pillow RGBA image to an AppKit NSImage without temp files."""
    if not HAS_APPKIT:
        raise RuntimeError("AppKit is not available")
    if rgba_img.mode != "RGBA":
        rgba_img = rgba_img.convert("RGBA")
    w, h = rgba_img.size
    # AppKit NSBitmapImageRep defaults to premultiplied alpha (bitmapFormat=0);
    # premultiply via Pillow "RGBa" to prevent bright halos on translucent edges.
    raw_premul = rgba_img.convert("RGBa").tobytes()

    # Fast path: allocate owned bitmap plane inside NSBitmapImageRep and copy bytes
    try:
        rep = AppKit.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
            None, w, h, 8, 4, True, False, AppKit.NSCalibratedRGBColorSpace, w * 4, 32
        )
        if rep is not None:
            buf = rep.bitmapData()
            buf[:len(raw_premul)] = raw_premul
            img = AppKit.NSImage.alloc().initWithSize_(Foundation.NSMakeSize(w, h))
            img.addRepresentation_(rep)
            return img
    except Exception:
        pass

    # Portable fallback: encode PNG in memory and let NSImage decode
    bio = io.BytesIO()
    rgba_img.save(bio, format="PNG")
    data = Foundation.NSData.dataWithBytes_length_(bio.getvalue(), bio.tell())
    img = AppKit.NSImage.alloc().initWithData_(data)
    if img is not None:
        img.setSize_(Foundation.NSMakeSize(w, h))
    return img


class MacWindowTracker:
    """Best-effort active window & work-area tracker using Quartz + AppKit."""

    @staticmethod
    def get_work_area() -> tuple[int, int, int, int]:
        if not HAS_APPKIT:
            return 0, 25, 1440, 840
        screens = AppKit.NSScreen.screens()
        if not screens:
            return 0, 25, 1440, 840
        return _cocoa_rect_to_tl(screens[0].visibleFrame(), _primary_screen_height())

    @staticmethod
    def get_foreground_info(own_pid: int) -> oc.TargetWindowInfo | None:
        if not HAS_QUARTZ or not HAS_APPKIT:
            return None
        try:
            opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
            win_list = Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID)
            if not win_list:
                return None
            # Prefer frontmost regular application PID when available
            front_app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            front_pid = int(front_app.processIdentifier()) if front_app is not None else 0
            best_win = None
            for w in win_list:
                if int(w.get("kCGWindowLayer", 1)) != 0:
                    continue
                pid = int(w.get("kCGWindowOwnerPID", 0))
                if pid <= 0 or pid == own_pid:
                    continue
                owner = str(w.get("kCGWindowOwnerName", "") or "")
                if owner in IGNORED_MAC_OWNERS:
                    continue
                alpha = float(w.get("kCGWindowAlpha", 1.0))
                if alpha <= 0.05:
                    continue
                bounds = w.get("kCGWindowBounds") or {}
                bw = float(bounds.get("Width", 0))
                bh = float(bounds.get("Height", 0))
                if bw < 220 or bh < 140:
                    continue
                if front_pid and pid == front_pid:
                    best_win = w
                    break
                if best_win is None:
                    best_win = w
            if best_win is None:
                return None
            b = best_win["kCGWindowBounds"]
            left = int(round(float(b["X"])))
            top = int(round(float(b["Y"])))
            right = int(round(left + float(b["Width"])))
            bottom = int(round(top + float(b["Height"])))
            wid = int(best_win.get("kCGWindowNumber", 0))
            mon, work = _screen_areas_for_tl_rect(left, top, right, bottom)
            is_full = (
                left <= mon[0] + 2 and top <= mon[1] + 2
                and right >= mon[2] - 2 and bottom >= mon[3] - 2
            )
            return oc.TargetWindowInfo(wid, left, top, right, bottom, is_full, work)
        except Exception:
            return None


if HAS_APPKIT:
    class _TimerProxy(Foundation.NSObject):
        """Weakly coordinated timer target to avoid retain cycles."""

        def initWithApp_(self, app: Any) -> Any:
            self = objc.super(_TimerProxy, self).init()
            if self is None:
                return None
            self._app = app
            return self

        def onTick_(self, timer: Any) -> None:
            if self._app is not None and self._app.running:
                try:
                    self._app._on_tick()
                except Exception:
                    traceback.print_exc()

        def onSmokeQuit_(self, timer: Any) -> None:
            if self._app is not None:
                self._app._request_close_window()

        def onMenuCommand_(self, sender: Any) -> None:
            if self._app is not None and sender is not None:
                try:
                    self._app._dispatch_menu_cmd(int(sender.tag()))
                except Exception:
                    traceback.print_exc()

        def menuNeedsUpdate_(self, menu: Any) -> None:
            if self._app is not None and menu is not None:
                try:
                    self._app._populate_menu(menu)
                except Exception:
                    traceback.print_exc()


    class _CatCanvasView(AppKit.NSView):
        """Flipped transparent NSView displaying rendered RGBA pet frames."""

        def initWithFrame_app_(self, frame: Any, app: Any) -> Any:
            self = objc.super(_CatCanvasView, self).initWithFrame_(frame)
            if self is None:
                return None
            self._app = app
            self._ns_image = None
            self._tracking_area = None
            self._left_pressed = False
            self.setWantsLayer_(True)
            return self

        def isFlipped(self) -> bool:
            return True

        def acceptsFirstMouse_(self, event: Any) -> bool:
            return True

        def acceptsFirstResponder(self) -> bool:
            return True

        def updateTrackingAreas(self) -> None:
            objc.super(_CatCanvasView, self).updateTrackingAreas()
            if self._tracking_area is not None:
                self.removeTrackingArea_(self._tracking_area)
            opts = (
                AppKit.NSTrackingMouseEnteredAndExited
                | AppKit.NSTrackingMouseMoved
                | AppKit.NSTrackingActiveAlways
                | AppKit.NSTrackingInVisibleRect
            )
            self._tracking_area = AppKit.NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
                self.bounds(), opts, self, None
            )
            self.addTrackingArea_(self._tracking_area)

        def setImage_(self, ns_img: Any) -> None:
            self._ns_image = ns_img
            self.setNeedsDisplay_(True)

        def drawRect_(self, rect: Any) -> None:
            AppKit.NSColor.clearColor().set()
            AppKit.NSRectFill(rect)
            if self._ns_image is not None:
                # View is flipped (top-left origin); pass respectFlipped=True so
                # the cat and countdown card render right-side-up.
                self._ns_image.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
                    self.bounds(),
                    Foundation.NSZeroRect,
                    AppKit.NSCompositingOperationSourceOver,
                    1.0,
                    True,
                    None,
                )

        def _event_local_xy(self, event: Any) -> tuple[int, int]:
            pt = self.convertPoint_fromView_(event.locationInWindow(), None)
            return int(round(float(pt.x))), int(round(float(pt.y)))

        def _event_screen_tl(self, event: Any) -> tuple[int, int]:
            ml = AppKit.NSEvent.mouseLocation()
            x, y = _cocoa_to_tl_point(float(ml.x), float(ml.y))
            return int(round(x)), int(round(y))

        def mouseDown_(self, event: Any) -> None:
            if self._app._dialog_open:
                return
            if event.modifierFlags() & AppKit.NSEventModifierFlagControl:
                self._left_pressed = False
                self.rightMouseUp_(event)
                return
            self._left_pressed = True
            self._app._on_mac_mouse_down(*self._event_local_xy(event), *self._event_screen_tl(event))

        def mouseDragged_(self, event: Any) -> None:
            if not self._left_pressed or self._app._dialog_open:
                return
            self._app._on_mac_mouse_drag(*self._event_screen_tl(event))

        def mouseUp_(self, event: Any) -> None:
            if not self._left_pressed:
                return
            self._left_pressed = False
            self._app._on_mac_mouse_up(*self._event_local_xy(event))

        def rightMouseUp_(self, event: Any) -> None:
            if self._app._dialog_open:
                return
            self._app._on_mac_right_click(event)

        def otherMouseUp_(self, event: Any) -> None:
            if self._app._dialog_open:
                return
            if int(event.buttonNumber()) == 2:
                self._app._toggle_card_visibility()
                self._app._render_frame()

        def keyDown_(self, event: Any) -> None:
            if int(event.keyCode()) == 53:  # Escape
                self._app._exit_active_toy_mode()
            else:
                objc.super(_CatCanvasView, self).keyDown_(event)


class MacOffWorkCatApp(oc.OffWorkCatLayeredApp):
    """Native macOS AppKit subclass sharing the full OffWork Cat engine."""

    def __init__(self, cfg: oc.ConfigManager, smoke_gui_sec: float = 0.0) -> None:
        self._smoke_gui_sec = max(0.0, float(smoke_gui_sec))
        self._ns_app = None
        self._panel = None
        self._canvas = None
        self._status_item = None
        self._status_menu = None
        self._proxy = None
        self._timer = None
        self._last_ns_bytes = b""
        self._last_ns_pos = (-99999, -99999)
        self._frames_pushed = 0
        self._own_pid = os.getpid()
        self._dock_supported = HAS_QUARTZ
        # Route idle detection through Quartz on macOS
        oc.get_idle_seconds = get_mac_idle_seconds
        self._seed_bundled_custom()
        super().__init__(cfg)

    @staticmethod
    def _seed_bundled_custom() -> None:
        """Seed bundled template personas into writable BASE_DIR/custom on frozen macOS."""
        if not getattr(sys, "frozen", False):
            return
        src_root = oc.BUNDLE_DIR / "custom"
        dst_root = oc.BASE_DIR / "custom"
        if not src_root.is_dir() or src_root.resolve() == dst_root.resolve():
            return
        for fp in src_root.rglob("*"):
            if not fp.is_file():
                continue
            rel = fp.relative_to(src_root)
            target = dst_root / rel
            if target.exists():
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(fp.read_bytes())
            except OSError:
                pass

    def _create_window(self) -> None:
        if not HAS_APPKIT:
            raise RuntimeError(
                "PyObjC AppKit is required on macOS. Run: python3 -m pip install -r macos/requirements-mac.txt"
            )
        self._ns_app = AppKit.NSApplication.sharedApplication()
        self._ns_app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
        self._proxy = _TimerProxy.alloc().initWithApp_(self)

        # Ensure initial window sits inside visible primary screen
        _, wa_t, wa_r, wa_b = MacWindowTracker.get_work_area()
        if self.win_x < -self.WIN_W + 40 or self.win_x > wa_r - 40 or self.win_y < wa_t - 100 or self.win_y > wa_b - 40:
            self.win_x = self.target_win_x = float(wa_r - self.WIN_W - 24)
            self.win_y = self.target_win_y = float(wa_b - self.WIN_H - 12)

        ox, oy = _tl_to_cocoa_origin(self.win_x, self.win_y, self.WIN_H)
        rect = Foundation.NSMakeRect(ox, oy, self.WIN_W, self.WIN_H)
        style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, style, AppKit.NSBackingStoreBuffered, False
        )
        panel.setOpaque_(False)
        panel.setBackgroundColor_(AppKit.NSColor.clearColor())
        panel.setHasShadow_(False)
        panel.setHidesOnDeactivate_(False)
        panel.setReleasedWhenClosed_(False)
        panel.setAcceptsMouseMovedEvents_(True)
        panel.setIgnoresMouseEvents_(False)
        panel.setTitle_("灵魂喵伴")
        behavior = (
            AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
            | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
            | AppKit.NSWindowCollectionBehaviorStationary
        )
        panel.setCollectionBehavior_(behavior)

        canvas = _CatCanvasView.alloc().initWithFrame_app_(
            Foundation.NSMakeRect(0, 0, self.WIN_W, self.WIN_H), self
        )
        panel.setContentView_(canvas)
        self._panel = panel
        self._canvas = canvas
        self.hwnd = 1  # Non-zero sentinel expected by base class guards

        self._set_window_topmost(bool(self.cfg.data.get("always_on_top", True)))
        panel.orderFrontRegardless()
        self._setup_status_item()

        self._current_timer_ms = 80
        self._schedule_timer(self._current_timer_ms)
        self._render_frame()

    def _setup_status_item(self) -> None:
        sb = AppKit.NSStatusBar.systemStatusBar()
        item = sb.statusItemWithLength_(AppKit.NSVariableStatusItemLength)
        btn = item.button()
        ico_path = oc.ASSETS_DIR / "app_icon.png"
        icon_set = False
        if ico_path.exists():
            try:
                pil_ico = Image.open(ico_path).convert("RGBA").resize((18, 18), oc._RES.LANCZOS)
                ns_ico = pil_to_nsimage(pil_ico)
                if ns_ico is not None:
                    btn.setImage_(ns_ico)
                    btn.setToolTip_("灵魂喵伴 (OffWork Cat)")
                    icon_set = True
            except Exception:
                icon_set = False
        if not icon_set:
            btn.setTitle_("喵")

        menu = AppKit.NSMenu.alloc().initWithTitle_("OffWorkCat")
        menu.setDelegate_(self._proxy)
        item.setMenu_(menu)
        self._status_item = item
        self._status_menu = menu

    def _schedule_timer(self, interval_ms: int) -> None:
        if self._timer is not None:
            self._timer.invalidate()
            self._timer = None
        sec = max(0.016, float(interval_ms) / 1000.0)
        self._timer = Foundation.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            sec, self._proxy, "onTick:", None, True
        )

    def _update_timer_cadence(self) -> None:
        if not self._panel:
            return
        base_fps = max(10, min(30, int(self.cfg.data.get("fps", 30))))
        if self.hidden_for_fullscreen or self._user_away:
            target_fps = 6
        else:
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
                or self._effective_card_style() == "mini"
            )
            target_fps = base_fps if busy else min(base_fps, 12)
        target_ms = 16 if (self.toy.mode in ("fish_catch", "laser", "feather") and not self.hidden_for_fullscreen) else max(30, int(1000 / max(1, target_fps)))
        if target_ms != self._current_timer_ms:
            self._current_timer_ms = target_ms
            self._schedule_timer(target_ms)

    def _push_rgba_to_window(self, rgba_img: Image.Image) -> None:
        if self._panel is None or self._canvas is None:
            return
        w, h = rgba_img.size
        pos = (int(self.win_x), int(self.win_y))
        if pos != self._last_ns_pos:
            self._last_ns_pos = pos
            ox, oy = _tl_to_cocoa_origin(pos[0], pos[1], h)
            self._panel.setFrameOrigin_(Foundation.NSMakePoint(ox, oy))

        opacity = max(0.5, min(1.0, float(self.cfg.data.get("opacity", 0.96))))
        self._panel.setAlphaValue_(opacity)

        raw = rgba_img.tobytes()
        if raw == self._last_ns_bytes:
            return
        self._last_ns_bytes = raw
        ns_img = pil_to_nsimage(rgba_img)
        if ns_img is not None:
            self._canvas.setImage_(ns_img)
            self._frames_pushed += 1

    def _get_cursor_screen_pos(self) -> tuple[int, int] | None:
        if not HAS_APPKIT:
            return None
        ml = AppKit.NSEvent.mouseLocation()
        x, y = _cocoa_to_tl_point(float(ml.x), float(ml.y))
        return int(round(x)), int(round(y))

    def _set_window_topmost(self, pinned: bool) -> None:
        if self._panel is None:
            return
        level = AppKit.NSFloatingWindowLevel if pinned else AppKit.NSNormalWindowLevel
        self._panel.setLevel_(level)

    def _set_window_visible(self, visible: bool) -> None:
        if self._panel is None:
            return
        if visible:
            self._panel.orderFrontRegardless()
        else:
            self._panel.orderOut_(None)

    def _request_close_window(self) -> None:
        self.running = False
        if self._timer is not None:
            self._timer.invalidate()
            self._timer = None
        try:
            self.cfg.save()
            self.life.save()
        except Exception:
            pass
        if self._panel is not None:
            self._panel.orderOut_(None)
        if self._ns_app is not None:
            self._ns_app.stop_(None)
        if AppHelper is not None:
            AppHelper.stopEventLoop()

    def _update_window_docking(self, dt: float) -> None:
        if self._dragging:
            return
        fg = MacWindowTracker.get_foreground_info(self._own_pid)
        self.last_fg = fg
        if self.cfg.data.get("hide_in_fullscreen", True):
            should_hide = bool(fg and fg.is_fullscreen)
            if should_hide and not self.hidden_for_fullscreen:
                self._set_window_visible(False)
                self.hidden_for_fullscreen = True
                return
            if not should_hide and self.hidden_for_fullscreen:
                self._set_window_visible(True)
                self.hidden_for_fullscreen = False
                self._ensure_topmost()

        if not self.cfg.data.get("dock_to_window", True):
            self.docked_now = False
            return

        if fg and not fg.is_fullscreen:
            _, wa_t, wa_r, _ = fg.work_area
            self.docked_now = True
            offset_r = int(self.cfg.data.get("dock_offset_right", 150))
            desired_x = max(fg.left + 8, min(fg.right - self.WIN_W - offset_r, wa_r - self.WIN_W - 8))
            desired_y = (fg.top - self.CAT_BASELINE_Y + 10) if fg.top >= wa_t + 65 else (wa_t + 6)
            if self.toy.mode in ("laser", "feather", "fish_catch"):
                desired_y = max(wa_t, desired_y)
            self.target_win_x, self.target_win_y = float(desired_x), float(desired_y)
        else:
            _, _, wa_r, wa_b = MacWindowTracker.get_work_area()
            self.docked_now = False
            self.target_win_x = float(wa_r - self.WIN_W - 24)
            self.target_win_y = float(wa_b - self.WIN_H - 12)

        ease = min(1.0, dt * 14.0)
        self.win_x = self.target_win_x if abs(self.target_win_x - self.win_x) < 1.5 else self.win_x + (self.target_win_x - self.win_x) * ease
        self.win_y = self.target_win_y if abs(self.target_win_y - self.win_y) < 1.5 else self.win_y + (self.target_win_y - self.win_y) * ease

    # ------------------------------------------------------------------
    # Mouse & keyboard handlers bridged to base OffWorkCatLayeredApp
    # ------------------------------------------------------------------

    def _exit_active_toy_mode(self) -> bool:
        if self.toy.mode == "fish_catch":
            self._stop_fish_game_action()
            return True
        if self.toy.mode == "laser":
            self._toggle_laser_action()
            return True
        if self.toy.mode == "feather":
            self._toggle_feather_action()
            return True
        return False

    def _on_mac_mouse_down(self, lx: int, ly: int, sx: int, sy: int) -> None:
        self._suppress_drag = bool(
            self.toy.mode in ("laser", "feather", "fish_catch")
            and self._point_in_box(lx, ly, self.toy.hud_close_box)
        )
        self._press_screen = (sx, sy)
        self._drag_offset_x = sx - int(self.win_x)
        self._drag_offset_y = sy - int(self.win_y)
        self._last_drag_x = float(sx)
        self._dragging = False

    def _on_mac_mouse_drag(self, sx: int, sy: int) -> None:
        if self._suppress_drag:
            return
        if abs(sx - self._press_screen[0]) > 10 or abs(sy - self._press_screen[1]) > 10:
            self._dragging = True
        if self._dragging:
            dx = float(sx) - self._last_drag_x
            self._last_drag_x = float(sx)
            swing = max(-14.0, min(14.0, dx * 0.85))
            self.cat1.is_dragged = True
            self.cat1.drag_tilt_target = swing
            if self.partner_enabled:
                self.cat2.is_dragged = True
                self.cat2.drag_tilt_target = swing * 0.85
            self.win_x = self.target_win_x = float(sx - self._drag_offset_x)
            self.win_y = self.target_win_y = float(sy - self._drag_offset_y)
            self._render_frame()

    def _on_mac_mouse_up(self, lx: int, ly: int) -> None:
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
                horiz_ok = (self.last_fg.left - self.WIN_W // 2) <= self.win_x <= (self.last_fg.right - self.WIN_W // 2)
                near_nonmax = abs(baseline_y - self.last_fg.top) <= 65
                near_max = self.last_fg.top < wa_t + 65 and (abs(baseline_y - wa_t) <= 90 or abs(self.win_y - (wa_t + 6)) <= 90)
                keep_docked = horiz_ok and (near_nonmax or near_max)
            if keep_docked and self.last_fg is not None:
                self.cfg.data["dock_to_window"] = True
                max_off = max(8, int(self.last_fg.right - self.last_fg.left - self.WIN_W))
                self.cfg.data["dock_offset_right"] = max(8, min(max_off, int(self.last_fg.right - self.WIN_W - self.win_x)))
            else:
                self.cfg.data["dock_to_window"] = False
                self._show_bubble(
                    self.phrases.pick("dock_disabled_hint", self._phrase_ctx(), fallback_text="已切换为自由摆放，右键可重新趴回窗口~"),
                    3.0,
                )
            self.cfg.data["window_x"] = int(self.win_x)
            self.cfg.data["window_y"] = int(self.win_y)
            self.cfg.save()
        else:
            self._handle_click(lx, ly)

    def _on_mac_right_click(self, event: Any) -> None:
        if self._exit_active_toy_mode():
            return
        menu = AppKit.NSMenu.alloc().initWithTitle_("OffWorkCatContext")
        self._populate_menu(menu)
        AppKit.NSMenu.popUpContextMenu_withEvent_forView_(menu, event, self._canvas)

    # ------------------------------------------------------------------
    # Native NSMenu (shared by right-click & macOS menu bar status item)
    # ------------------------------------------------------------------

    def _add_menu_item(self, menu: Any, title: str, tag: int) -> Any:
        item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "onMenuCommand:", "")
        item.setTarget_(self._proxy)
        item.setTag_(tag)
        menu.addItem_(item)
        return item

    def _add_submenu(self, parent: Any, title: str) -> Any:
        sub = AppKit.NSMenu.alloc().initWithTitle_(title)
        holder = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
        holder.setSubmenu_(sub)
        parent.addItem_(holder)
        return sub

    def _populate_menu(self, menu: Any) -> None:
        menu.removeAllItems()
        clock_lbl = self._ui("clock_out_done", time=self.clocked_out_time_str) if self.clocked_out_today else self._ui("clock_out")
        self._add_menu_item(menu, clock_lbl, oc.CMD_CLOCK_OUT)
        if self.clocked_out_today:
            self._add_menu_item(menu, self.ui.get("undo_clock_out", "撤销今日打卡"), oc.CMD_UNDO_CLOCK_OUT)
        self._add_menu_item(menu, self.ui.get("records_menu", "加班与打卡记录..."), oc.CMD_OPEN_RECORDS)
        card_toggle_lbl = (
            self.ui.get("card_toggle_show", "显示倒计时卡片")
            if self.cfg.data.get("card_style", "hidden") == "hidden"
            else self.ui.get("card_toggle_hide", "隐藏倒计时卡片")
        )
        self._add_menu_item(menu, card_toggle_lbl, oc.CMD_TOGGLE_CARD)
        menu.addItem_(AppKit.NSMenuItem.separatorItem())

        # Quick theme & card style submenus
        theme_labels = {"cream": "奶油暖色", "dark": "深夜暗色", "matcha": "清新抹茶"}
        cur_theme = self.cfg.data.get("theme", "cream")
        sub_theme = self._add_submenu(menu, "切换主题")
        for idx, tkey in enumerate(oc.THEME_KEYS):
            lbl = ("✓ " if tkey == cur_theme else "") + theme_labels.get(tkey, tkey)
            self._add_menu_item(sub_theme, lbl, CMD_MAC_THEME_BASE + idx)

        card_labels = {"full": "完整倒计时卡", "mini": "迷你胶囊", "hidden": "纯猫咪极简"}
        cur_card = self.cfg.data.get("card_style", "hidden")
        sub_card = self._add_submenu(menu, "卡片样式")
        for idx, ckey in enumerate(oc.CARD_STYLE_KEYS):
            lbl = ("✓ " if ckey == cur_card else "") + card_labels.get(ckey, ckey)
            self._add_menu_item(sub_card, lbl, CMD_MAC_CARD_BASE + idx)

        # Pose submenu
        mood_labels = self.ui.get("moods", {})
        cur_mood = self.cfg.data.get("mood_mode", "auto")
        sub_mood = self._add_submenu(menu, self.ui.get("pose_menu", "换姿态"))
        for idx, mkey in enumerate(oc.MOOD_KEYS):
            lbl = ("✓ " if mkey == cur_mood else "") + mood_labels.get(mkey, oc.POSE_LABELS.get(mkey, mkey))
            self._add_menu_item(sub_mood, lbl, oc.CMD_MOOD_BASE + idx)

        # Breed submenu
        breed_labels = self.ui.get("breeds", {})
        cur_breed = str(self.cfg.data.get("cat_breed", "cow"))
        sub_breed = self._add_submenu(menu, self.ui.get("breed_menu", "换猫猫"))
        for idx, bkey in enumerate(oc.BREED_KEYS):
            lbl = ("✓ " if bkey == cur_breed else "") + breed_labels.get(bkey, oc.BREED_LABELS.get(bkey, bkey))
            self._add_menu_item(sub_breed, lbl, oc.CMD_BREED_BASE + idx)

        # Play & interact submenu
        sub_play = self._add_submenu(menu, "互动与玩耍")
        feed_b = self.poses.binding("feed")
        play_b = self.poses.binding("play")
        self._add_menu_item(sub_play, "喵星小屋 (状态/签到/图鉴)...", oc.CMD_CAT_HOUSE)
        self._add_menu_item(sub_play, "停止激光笔" if self.toy.mode == "laser" else "激光笔逗猫", oc.CMD_TOGGLE_LASER)
        self._add_menu_item(sub_play, "停止羽毛逗猫棒" if self.toy.mode == "feather" else "羽毛逗猫棒", oc.CMD_TOGGLE_FEATHER)
        self._add_menu_item(sub_play, "停止接小鱼干小游戏" if self.toy.mode == "fish_catch" else "20 秒接小鱼干小游戏", oc.CMD_START_FISH_GAME)
        self._add_menu_item(sub_play, "小猫主动出题互动", oc.CMD_TRIGGER_QUIZ)
        self._add_menu_item(sub_play, "派小猫去寻宝", oc.CMD_EXPEDITION)
        self._add_menu_item(sub_play, "每日签运签到", CMD_MAC_CHECKIN)
        self._add_menu_item(sub_play, ("✓ " if self.life.data.get("hover_bar_enabled", True) else "") + "悬停快捷图标", oc.CMD_TOGGLE_HOVER_BAR)
        sub_play.addItem_(AppKit.NSMenuItem.separatorItem())
        self._add_menu_item(sub_play, self._ui("feed_fish", delta=int(feed_b.get("affection", 3))), oc.CMD_FEED_FISH)
        self._add_menu_item(sub_play, self._ui("play_toy", delta=int(play_b.get("affection", 2))), oc.CMD_PLAY_TOY)
        sub_play.addItem_(AppKit.NSMenuItem.separatorItem())
        self._add_menu_item(sub_play, self._ui("partner_on" if self.partner_enabled else "partner_off"), oc.CMD_TOGGLE_PARTNER)
        sub_pb = self._add_submenu(sub_play, "小伙伴品种")
        cur_pb = str(self.cfg.data.get("partner_breed", "auto"))
        self._add_menu_item(sub_pb, ("✓ " if cur_pb == "auto" else "") + "自动搭配", oc.CMD_PARTNER_BREED_BASE)
        for idx, bkey in enumerate(oc.BREED_KEYS, start=1):
            lbl = ("✓ " if bkey == cur_pb else "") + breed_labels.get(bkey, oc.BREED_LABELS.get(bkey, bkey))
            self._add_menu_item(sub_pb, lbl, oc.CMD_PARTNER_BREED_BASE + idx)
        self._add_menu_item(sub_play, self._ui("pomo_stop" if (self.pomo_active or self.pomo_on_break) else "pomo_start"), oc.CMD_TOGGLE_POMO)
        if self.pomo_active or self.pomo_on_break:
            self._add_menu_item(sub_play, self._ui("pomo_resume" if self.pomo_paused else "pomo_pause"), oc.CMD_POMO_PAUSE)
        water_min = int(self.cfg.data.get("water_reminder_min", 45))
        self._add_menu_item(sub_play, self._ui("water_on" if water_min > 0 else "water_off", water_min=water_min or int(self.cfg.data.get("water_reminder_last_min", 45) or 45)), oc.CMD_TOGGLE_WATER)
        self._add_menu_item(sub_play, self._ui("dnd_on" if self._dnd else "dnd_off"), oc.CMD_TOGGLE_DND)

        self._add_menu_item(menu, self._ui("customize_menu"), oc.CMD_OPEN_CUSTOMIZE)
        self._add_menu_item(menu, self.ui["settings"], oc.CMD_SETTINGS)
        self._add_menu_item(menu, "回到屏幕右下角", CMD_MAC_RESET_POS)
        menu.addItem_(AppKit.NSMenuItem.separatorItem())

        dock_lbl = self.ui["dock_on"] if self.cfg.data.get("dock_to_window", True) else self.ui["dock_off"]
        auto_lbl = self.ui["autostart_on"] if self.cfg.data.get("autostart", False) else self.ui["autostart_off"]
        pin_lbl = self.ui["pin_on"] if self.cfg.data.get("always_on_top", True) else self.ui["pin_off"]
        self._add_menu_item(menu, dock_lbl, oc.CMD_TOGGLE_DOCK)
        self._add_menu_item(menu, auto_lbl, oc.CMD_TOGGLE_AUTOSTART)
        self._add_menu_item(menu, pin_lbl, oc.CMD_TOGGLE_PIN)
        menu.addItem_(AppKit.NSMenuItem.separatorItem())
        self._add_menu_item(menu, self.ui["close"], oc.CMD_EXIT)

    def _dispatch_menu_cmd(self, cmd: int) -> None:
        if CMD_MAC_THEME_BASE <= cmd < CMD_MAC_THEME_BASE + len(oc.THEME_KEYS):
            self.cfg.data["theme"] = oc.THEME_KEYS[cmd - CMD_MAC_THEME_BASE]
            self._pill_cache_key = self._bubble_cache_key = None
            self.cfg.save()
            self._render_frame()
            return
        if CMD_MAC_CARD_BASE <= cmd < CMD_MAC_CARD_BASE + len(oc.CARD_STYLE_KEYS):
            style = oc.CARD_STYLE_KEYS[cmd - CMD_MAC_CARD_BASE]
            self.cfg.data["card_style"] = style
            if style != "hidden":
                self.cfg.data["last_visible_card_style"] = style
            self.temp_card_timer = 0.0
            self._pill_cache_key = None
            self.cfg.save()
            self._render_frame()
            return
        if cmd == oc.CMD_UNDO_CLOCK_OUT:
            if self._dialog_open:
                return
            resp = self._run_alert(
                str(self.ui.get("undo_clock_out", "撤销今日打卡")),
                "确认撤销今日打卡记录吗？备注也会一起删除。",
                ("确认撤销", "取消"),
            )
            if resp == AppKit.NSAlertFirstButtonReturn:
                self._undo_clock_out_action()
                self._render_frame()
            return
        if cmd == CMD_MAC_CHECKIN:
            ok, reward, fortune = self.life.daily_checkin()
            msg = f"今日签运 +{reward} 币：{fortune}" if ok else f"今天已签到：{fortune}"
            self._show_bubble(msg, 4.5, force=True, priority=80)
            self._render_frame()
            return
        if cmd == CMD_MAC_RESET_POS:
            _, _, wa_r, wa_b = MacWindowTracker.get_work_area()
            self.cfg.data["dock_to_window"] = False
            self.win_x = self.target_win_x = float(wa_r - self.WIN_W - 24)
            self.win_y = self.target_win_y = float(wa_b - self.WIN_H - 12)
            self.cfg.data["window_x"] = int(self.win_x)
            self.cfg.data["window_y"] = int(self.win_y)
            self._set_window_visible(True)
            self.hidden_for_fullscreen = False
            self.cfg.save()
            self._render_frame()
            return
        super()._dispatch_menu_cmd(cmd)
        self._render_frame()

    # ------------------------------------------------------------------
    # Native AppKit dialogs (avoids Tcl/Tk conflicts inside NSApp loop)
    # ------------------------------------------------------------------

    def _run_alert(self, title: str, message: str, buttons: tuple[str, ...] = ("好",), accessory: Any = None) -> int:
        if self._dialog_open:
            return int(AppKit.NSAlertSecondButtonReturn)
        self._dialog_open = True
        try:
            self._ns_app.activateIgnoringOtherApps_(True)
            alert = AppKit.NSAlert.alloc().init()
            alert.setMessageText_(title)
            alert.setInformativeText_(message)
            for label in buttons:
                alert.addButtonWithTitle_(label)
            if accessory is not None:
                alert.setAccessoryView_(accessory)
            return int(alert.runModal())
        finally:
            self._dialog_open = False
            self._ensure_topmost()

    def _open_records_dialog(self) -> None:
        if self._dialog_open:
            return
        summary = self.record_store.summarize()
        rows = self.record_store.list_records()[:14]
        lines = [
            f"本月加班：{summary['month_late_days']} 天 / {oc.format_overtime_hm(summary['month_overtime_min'])}",
            f"本月准点：{summary['month_on_time_days']} 天  早退：{summary['month_early_days']} 天  连续准点：{summary['on_time_streak']} 天",
            f"累计记录：{summary['total_records']} 天 / 累计加班 {oc.format_overtime_hm(summary['total_overtime_min'])}",
            "",
        ]
        if rows:
            for rec in rows:
                co = rec.get("clock_out_time") or "未打卡"
                ot = int(rec.get("overtime_min", 0) or 0)
                lines.append(f"{rec.get('date')}  下班 {rec.get('work_end')}  打卡 {co}  加班 {ot}分")
        else:
            lines.append("暂无打卡记录，点击「打卡下班」后会自动累计。")
        resp = self._run_alert("加班与打卡记录", "\n".join(lines), ("关闭", "导出 CSV 到桌面"))
        if resp == AppKit.NSAlertSecondButtonReturn:
            out_path = Path.home() / "Desktop" / f"offwork_records_{datetime.now().strftime('%Y%m%d')}.csv"
            try:
                count = self.record_store.export_csv(out_path)
                self._show_bubble(f"已导出 {count} 条记录到桌面 CSV", 3.2, force=True, priority=78)
            except OSError as exc:
                self._run_alert("导出失败", f"无法写入桌面文件（请检查 macOS 桌面目录权限）：\n{exc}", ("好",))

    def _open_cat_house_dialog(self) -> None:
        if self._dialog_open:
            return
        st = self.life.data
        days = self.life.companion_days()
        affection = int(self.cfg.data.get("affection", 0))
        stage = self.life.growth_stage(affection)
        coins = int(st.get("coins", 0))
        inv = st.get("inventory", {})
        inv_txt = "、".join(f"{cat_life.SNACK_CATALOG[k]['name']}×{int(v)}" for k, v in inv.items() if k in cat_life.SNACK_CATALOG and int(v) > 0) or "空"
        tr_cnt = len(st.get("treasures", []))
        bd_cnt = len(st.get("unlocked_badges", []))
        msg = "\n".join([
            f"成长阶段：{stage}（陪伴 {days} 天 · 亲密度 {affection}）",
            f"鱼干币：{coins}   寻宝券：{int((st.get('daily') or {}).get('free_expedition', 0))}",
            f"零食背包：{inv_txt}",
            f"收集进度：宝物 {tr_cnt}/{len(cat_life.TREASURE_CATALOG)} · 徽章 {bd_cnt}/{len(cat_life.BADGE_CATALOG)}",
            f"接鱼最高分：{int(st.get('best_fish_score', 0))}（最高连击 {int(st.get('best_fish_combo', 0))}）",
            f"当前装扮：头饰 {st.get('equipped', {}).get('head') or '无'} / 颈饰 {st.get('equipped', {}).get('neck') or '无'} / 猫窝 {st.get('equipped', {}).get('bed') or '无'}",
        ])
        resp = self._run_alert("喵星小屋", msg, ("关闭", "每日签到", "派去寻宝"))
        if resp == AppKit.NSAlertSecondButtonReturn:
            self._dispatch_menu_cmd(CMD_MAC_CHECKIN)
        elif resp == AppKit.NSAlertThirdButtonReturn:
            self._expedition_action()
            self._check_badges()
            self._render_frame()

    def _open_customize_dialog(self) -> None:
        if self._dialog_open:
            return
        custom_dir = oc.BASE_DIR / "custom" / "personas"
        custom_dir.mkdir(parents=True, exist_ok=True)
        pid = str((self.cfg.data.get("customization") or {}).get("active_persona", "default"))
        err_cnt = len(self._persona_errors)
        msg = "\n".join([
            f"当前人格包：{pid}（校验问题：{err_cnt}）",
            f"数据目录：{oc.BASE_DIR}",
            f"人格目录：{custom_dir}",
            "",
            "可编辑 persona.json / phrases.json 后点击「重新加载」。",
        ])
        resp = self._run_alert("猫咪与语句", msg, ("关闭", "打开目录", "重新加载"))
        if resp == AppKit.NSAlertSecondButtonReturn:
            url = Foundation.NSURL.fileURLWithPath_(str(custom_dir))
            AppKit.NSWorkspace.sharedWorkspace().openURL_(url)
        elif resp == AppKit.NSAlertThirdButtonReturn:
            self._reload_persona(show_notice=True)
            self._render_frame()

    def _open_settings_dialog(self) -> None:
        if self._dialog_open:
            return
        view = AppKit.NSView.alloc().initWithFrame_(Foundation.NSMakeRect(0, 0, 320, 152))

        def _row(label: str, y: float, value: str) -> Any:
            lbl = AppKit.NSTextField.labelWithString_(label)
            lbl.setFrame_(Foundation.NSMakeRect(0, y + 2, 118, 22))
            fld = AppKit.NSTextField.alloc().initWithFrame_(Foundation.NSMakeRect(126, y, 184, 24))
            fld.setStringValue_(str(value))
            view.addSubview_(lbl)
            view.addSubview_(fld)
            return fld

        f_start = _row("上班时间 (HH:MM)", 122, self.cfg.data.get("work_start", "09:00"))
        f_end = _row("下班时间 (HH:MM)", 92, self.cfg.data.get("work_end", "18:00"))
        f_pomo = _row("番茄钟 (分钟)", 62, str(self.cfg.data.get("pomodoro_min", 25)))
        f_water = _row("喝水提醒 (0=关)", 32, str(self.cfg.data.get("water_reminder_min", 45)))
        f_opacity = _row("透明度 (0.5–1.0)", 2, f"{float(self.cfg.data.get('opacity', 0.96)):.2f}")

        resp = self._run_alert("灵魂喵伴设置", "修改后立即生效并保存到本地配置：", ("保存", "取消"), accessory=view)
        if resp != AppKit.NSAlertFirstButtonReturn:
            return
        try:
            ws = str(f_start.stringValue()).strip()
            we = str(f_end.stringValue()).strip()
            oc.parse_hhmm(ws)
            oc.parse_hhmm(we)
            pomo = max(5, min(120, int(str(f_pomo.stringValue()).strip())))
            water = max(0, min(240, int(str(f_water.stringValue()).strip())))
            op = max(0.5, min(1.0, float(str(f_opacity.stringValue()).strip())))
        except Exception as exc:
            self._run_alert("输入有误", f"请检查时间格式 HH:MM 或数字范围：{exc}", ("好",))
            return

        self.cfg.data["work_start"] = ws
        self.cfg.data["work_end"] = we
        self.cfg.data["pomodoro_min"] = pomo
        self.cfg.data["water_reminder_min"] = water
        if water > 0:
            self.cfg.data["water_reminder_last_min"] = water
        self.water_timer = float(water) * 60.0
        self.cfg.data["opacity"] = op
        self._pill_cache_key = None
        self.cfg.save()
        self._update_countdown()
        self._show_bubble("设置已保存~", 2.0, force=True, priority=75)
        self._render_frame()

    def run(self) -> None:
        if self._smoke_gui_sec > 0.0:
            Foundation.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                self._smoke_gui_sec, self._proxy, "onSmokeQuit:", None, False
            )
        self.running = True
        AppHelper.runEventLoop()


def run_mac_self_tests() -> None:
    """Run shared engine self-tests plus macOS-specific platform checks."""
    oc.run_self_tests()

    # 1. Verify coordinate conversion round-trip
    ph = 1080.0
    ox, oy = _tl_to_cocoa_origin(120.0, 80.0, 344.0, primary_h=ph)
    tx, ty = _cocoa_to_tl_point(ox, oy + 344.0, primary_h=ph)
    assert abs(tx - 120.0) < 1e-6 and abs(ty - 80.0) < 1e-6, f"Coord round-trip mismatch: {(tx, ty)}"

    # 2. Verify record_store and life_store APIs used by macOS dialogs
    with tempfile.TemporaryDirectory() as tmp:
        rs = oc.OffWorkRecordStore(Path(tmp) / "records.json")
        sm = rs.summarize()
        assert "month_late_days" in sm and "total_overtime_min" in sm
        ls = cat_life.CatLifeStore(Path(tmp) / "life.json")
        assert isinstance(ls.companion_days(), int)
        assert isinstance(ls.growth_stage(25), str)
        ok, rew, fort = ls.daily_checkin()
        assert ok is True and rew > 0 and isinstance(fort, str)

    # 3. Verify macOS font resolution (only enforced on Darwin)
    if sys.platform == "darwin":
        cjk_fonts = [p for p in oc._platform_font_candidates("bubble") if Path(p).exists()]
        assert len(cjk_fonts) >= 1, f"No macOS CJK font found: {oc._platform_font_candidates('bubble')}"
        print(f"[macOS test] Detected CJK font(s): {cjk_fonts}")

        # 3. Verify LaunchAgent plist serialization in isolated temp dir
        with tempfile.TemporaryDirectory() as tmp:
            plist_path = Path(tmp) / f"{oc.MAC_LAUNCH_AGENT_LABEL}.plist"
            payload = {
                "Label": oc.MAC_LAUNCH_AGENT_LABEL,
                "ProgramArguments": [sys.executable, str(Path(__file__).resolve())],
                "RunAtLoad": True,
                "KeepAlive": False,
            }
            with open(plist_path, "wb") as fh:
                plistlib.dump(payload, fh)
            loaded = plistlib.loads(plist_path.read_bytes())
            assert loaded["Label"] == oc.MAC_LAUNCH_AGENT_LABEL and loaded["RunAtLoad"] is True

        # 4. Verify AppKit NSImage premultiplied conversion & Quartz idle probe
        if HAS_APPKIT:
            test_im = Image.new("RGBA", (64, 64), (200, 100, 50, 128))
            ns_im = pil_to_nsimage(test_im)
            assert ns_im is not None and int(ns_im.size().width) == 64 and int(ns_im.size().height) == 64
            reps = ns_im.representations()
            assert reps and len(reps) >= 1
            rep0 = reps[0]
            if hasattr(rep0, "bitmapData"):
                px = bytes(rep0.bitmapData()[:4])
                # Premultiplied alpha: R should be ~100 (<=128), NOT straight 200
                assert px[0] <= 128 and px[3] == 128, f"Expected premultiplied RGBA pixel, got {list(px)}"
            print("[macOS test] AppKit NSImage premultiplied conversion OK")
        if HAS_QUARTZ:
            idle = get_mac_idle_seconds()
            assert math.isfinite(idle) and idle >= 0.0
            print(f"[macOS test] Quartz idle probe OK (idle={idle:.2f}s)")

    print("All macOS platform checks passed.")


def main() -> int:
    parser = argparse.ArgumentParser(description="OffWork Cat native macOS companion")
    parser.add_argument("--test", action="store_true", help="Run self-tests and exit")
    parser.add_argument("--safe", action="store_true", help="Ignore custom/ personas and use built-in defaults")
    parser.add_argument("--persona", default="", help="Override active persona id for this run")
    parser.add_argument("--smoke-gui-sec", type=float, default=0.0, help="Run GUI event loop for N seconds then exit")
    args = parser.parse_args()

    rc = 0
    try:
        if args.test:
            run_mac_self_tests()
        else:
            cfg = oc.ConfigManager()
            if args.safe:
                cfg.data.setdefault("customization", {})["enabled"] = False
            if args.persona:
                cfg.data.setdefault("customization", {})["active_persona"] = args.persona
            app = MacOffWorkCatApp(cfg, smoke_gui_sec=args.smoke_gui_sec)
            app.run()
            if args.smoke_gui_sec > 0.0:
                print(f"[macOS smoke] frames_pushed={app._frames_pushed}, config_path={cfg.path}")
                assert app._frames_pushed >= 1, "Expected at least 1 rendered frame during GUI smoke test"
    except Exception:
        traceback.print_exc()
        rc = 1

    if len(sys.argv) == 1 and sys.stdout is not None and sys.stdout.isatty():
        input("\nPress Enter to close ...")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
