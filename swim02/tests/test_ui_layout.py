# -*- coding: utf-8 -*-
"""تست‌های ایستا برای اندازه و رنگ ویجت‌های رابط کاربری.

Qt در محیط توسعه این پروژه اجرا نمی‌شود (کتابخانه‌های گرافیکی نصب نیستند)،
پس اندازه/رنگ دکمه‌ها را از روی کد بررسی می‌کنیم تا تنظیم‌های درخواستی کاربر
دوباره از دست نروند:
  * دکمهٔ پخش و توقف ویدیو: بزرگ، رنگی و گِرد (نه آیکون کوچک سیاه)
  * دکمه‌های کارت گزارش: هر سه یک اندازه
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: قالب QSS داخل app/theme.py به‌صورت متن خوانده می‌شود (Qt لازم نیست)
#: در قالب، آکولادها دوتایی هستند ({{ }})
RAW_STYLE = (ROOT / "app" / "theme.py").read_text(encoding="utf-8")
QSS = RAW_STYLE.replace("{{", "{").replace("}}", "}")


def _rule(selector: str) -> str:
    """بدنهٔ یک قاعدهٔ QSS (بدون آکولادها)."""
    match = re.search(re.escape(selector) + r"\s*\{\{(.*?)\}\}",
                      RAW_STYLE, re.S)
    return match.group(1) if match else ""


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# --------------------------------------------------------------- video player
def test_play_button_is_big_and_round():
    text = _src("app/video_player.py")
    assert 'setObjectName("playBtn")' in text
    assert "_PLAY_SIZE" in text
    size = int(re.search(r"_PLAY_SIZE\s*=\s*(\d+)", text).group(1))
    assert size >= 48, "دکمهٔ پخش باید حداقل ۴۸ پیکسل باشد"
    assert size == int(re.search(r"_STOP_SIZE\s*=\s*(\d+)", text).group(1)) or \
        size > int(re.search(r"_STOP_SIZE\s*=\s*(\d+)", text).group(1))


def test_play_and_stop_use_fixed_square_geometry():
    text = _src("app/video_player.py")
    assert "setFixedSize(_PLAY_SIZE, _PLAY_SIZE)" in text
    assert "setFixedSize(_STOP_SIZE, _STOP_SIZE)" in text


def test_media_buttons_use_the_glossy_images():
    """دکمه‌ها تصویر گویِ براق دارند، نه آیکون سادهٔ SVG."""
    text = _src("app/video_player.py")
    assert "icons.media_icon(name)" in text
    assert 'icons.media_icon("stop")' in text
    assert 'self._set_play_icon("play")' in text
    assert 'self._set_play_icon("pause")' in text
    # دیگر از آیکون‌های سادهٔ SVG برای این دکمه‌ها استفاده نمی‌شود
    assert 'styled_icon("media_stop"' not in text


def test_media_asset_files_exist_and_are_square():
    from PIL import Image  # noqa: PLC0415 - فقط برای این تست

    media = ROOT / "app" / "assets" / "media"
    for glyph in ("play", "pause", "stop"):
        for variant in ("normal", "hover", "disabled"):
            name = glyph if variant == "normal" else "%s_%s" % (glyph, variant)
            path = media / ("%s.png" % name)
            assert path.exists(), path.name
            with Image.open(path) as im:
                assert im.size == (112, 112), (path.name, im.size)
                assert im.mode == "RGBA", path.name


def test_media_images_have_the_glossy_structure():
    """گویِ براق: رینگ فلزی روشن در بالا، گوی بنفش، نماد تیره در مرکز."""
    from PIL import Image  # noqa: PLC0415

    with Image.open(ROOT / "app" / "assets" / "media" / "play.png") as im:
        im = im.convert("RGBA")
        w, h = im.size
        ring = im.getpixel((w // 2, int(h * 0.055)))   # نوک بالای رینگ
        middle = im.getpixel((w // 2 + 12, h // 2))  # بدنهٔ گوی
        glyph = im.getpixel((w // 2, h // 2))      # مرکز نماد
    assert ring[3] > 200 and min(ring[:3]) > 200, ring      # فلز روشن
    assert middle[2] > middle[0], middle                    # گوی آبی/بنفش
    assert sum(glyph[:3]) < 330, glyph                      # نماد تیره


def test_media_states_are_visibly_different():
    """هوور روشن‌تر و غیرفعال محوتر از حالت عادی باشد (سه حالتِ واقعی، نه کپی)."""
    from PIL import Image  # noqa: PLC0415

    def mean_brightness(name):
        with Image.open(ROOT / "app" / "assets" / "media" / ("%s.png" % name)) as im:
            im = im.convert("RGBA")
            vals = [sum(im.getpixel((x, y))[:3]) / 3.0
                    for y in range(im.height) for x in range(im.width)
                    if im.getpixel((x, y))[3] > 200]
        return sum(vals) / len(vals)

    normal = mean_brightness("play")
    assert mean_brightness("play_hover") > normal + 6
    assert mean_brightness("play_disabled") < normal - 25


def test_media_buttons_are_transparent_so_the_image_shows():
    rule = _rule("QPushButton#playBtn, QPushButton#stopBtn")
    assert re.search(r"background:\s*transparent", rule), rule
    assert re.search(r"border:\s*none", rule), rule


def test_theme_has_media_button_rules():
    assert "QPushButton#playBtn" in QSS
    assert "QPushButton#stopBtn" in QSS
    tail = QSS.split("QPushButton#stopBtn")[1][:200]
    assert "rgba(244, 63, 94" not in tail, "قرمز برای توقف استفاده نشود"


def test_media_button_art_can_be_regenerated():
    """ابزار ساخت تصویرها در مخزن باشد (بازتولید طرح بدون Qt)."""
    script = ROOT / "tools" / "make_media_buttons.py"
    text = script.read_text(encoding="utf-8")
    assert "def build(" in text
    assert "app" in text and "assets" in text


def test_old_small_icon_style_is_gone_from_the_player():
    text = _src("app/video_player.py")
    assert 'setObjectName("icon")\n        self.btn_play' not in text
    assert 'icons.icon("play", C.CYAN, 20)' not in text


# --------------------------------------------------------------- report page
def test_report_buttons_share_one_size():
    text = _src("app/pages/report_page.py")
    assert re.search(r"_BTN_H\s*=\s*\d+", text)
    assert re.search(r"_BTN_W\s*=\s*\d+", text)
    # هر سه دکمه در یک حلقه با اندازهٔ یکسان تنظیم می‌شوند
    block = text.split("for btn in (self.btn_pdf_color, self.btn_pdf_bw,")[1]
    block = block.split("row2.addLayout(btns")[0]
    for call in ("setFixedHeight(_BTN_H)", "setMinimumWidth(_BTN_W)",
                 "QSizePolicy.Expanding"):
        assert call in block, call
    # کشش برابر ⇒ عرض یکسان
    assert "btns.addWidget(btn, 1)" in block


def test_report_buttons_have_a_shared_font_rule():
    assert _rule('QPushButton[rp="pdf"]')
    assert 'btn.setProperty("rp", "pdf")' in _src("app/pages/report_page.py")


# ------------------------------------------------------------------- RTL use
def test_report_and_about_apply_rtl_without_waiting_for_show_events():
    assert "apply_rtl_tree(self.dyn)" in _src("app/pages/report_page.py")
    assert "self._apply_rtl()" in _src("app/about_dialog.py")


def test_log_box_stays_left_to_right():
    text = _src("app/pages/analyze_page.py")
    assert 'self.log.setProperty("keepAlign", True)' in text
    assert "self.log.setLayoutDirection(Qt.LeftToRight)" in text


# ---------------------------------------------------------------- icon colour
def test_svg_defines_color_for_currentcolor_glyphs():
    """رگرسیون: بدون ویژگی color، شکل‌های currentColor **مشکی** رسم می‌شدند."""
    text = _src("app/icons.py")
    assert 'f\'color="{color}" \'' in text
    # هر شکلی که currentColor دارد باید رنگش از همین ویژگی بیاید
    assert text.count("currentColor") >= 5


def test_media_glyphs_exist():
    text = _src("app/icons.py")
    for name in ("media_play", "media_pause", "media_stop"):
        assert '"%s"' % name in text, name


# ------------------------------------------------------- login gate contrast
def test_login_gate_uses_the_light_card_stylesheet():
    text = _src("app/login_dialog.py")
    assert 'setObjectName("loginGate")' in text
    assert "LOGIN_GATE_QSS" in text
    assert "QDialog#loginGate" in RAW_STYLE


def test_login_gate_rules_cover_every_widget_kind():
    # labels, fields, tabs and dialog buttons must all be restyled -
    # anything left on the dark theme would be unreadable on the card.
    for selector in ("QDialog#loginGate QLabel {",
                     "QDialog#loginGate QLineEdit {",
                     "QDialog#loginGate QTabWidget::pane {",
                     "QDialog#loginGate QTabBar::tab {",
                     "QDialog#loginGate QTabBar::tab:selected {",
                     "QDialog#loginGate QDialogButtonBox QPushButton {"):
        assert selector in RAW_STYLE, selector


def test_login_gate_text_is_black_on_light():
    assert "background: #eef3f9" in RAW_STYLE      # the light card
    assert "background: #ffffff" in RAW_STYLE      # fields / active tab
    assert "color: #101418" in RAW_STYLE           # near-black labels
    assert "color: #000000" in RAW_STYLE           # active tab


def test_login_status_colors_are_dark_for_the_light_card():
    text = _src("app/login_dialog.py")
    # inline styles beat stylesheets, so the status label must carry
    # dark-on-light colors itself (the neon C.RED/C.GREEN are for dark UI).
    assert "#c81e1e" in text and "#15803d" in text
    assert "C.RED" not in text and "C.GREEN" not in text


# ---------------------------------------- dialog & message-box readability
def test_dialogs_have_an_explicit_dark_background():
    # no rule -> native light background + light QWidget text = unreadable
    assert "QDialog, QMessageBox {{" in RAW_STYLE
    assert "QDialog QLabel, QMessageBox QLabel {{" in RAW_STYLE
    assert "panel=C.PANEL" in RAW_STYLE or 'background: #0a1f36' in QSS


def test_login_gate_light_card_still_wins_over_dark_dialogs():
    # the login gate keeps its own light card via a more specific selector
    assert "QDialog#loginGate {" in QSS
    assert "background: #eef3f9" in QSS


# --------------------------------------------- dark tabs & lists (coach panel)
def test_coach_panel_tabs_are_dark_and_readable():
    for selector in ("QTabWidget::pane {{",
                     "QTabBar::tab {{",
                     "QTabBar::tab:hover {{",
                     "QTabBar::tab:selected {{"):
        assert selector in RAW_STYLE, selector
    pane = _rule("QTabWidget::pane")
    assert "{panel}" in pane                    # dark panel, not native white
    selected = _rule("QTabBar::tab:selected")
    assert "{panel}" in selected and "{text}" in selected


def test_athlete_list_is_dark_with_visible_selection():
    for selector in ("QListWidget {{",
                     "QListWidget::item:selected {{"):
        assert selector in RAW_STYLE, selector
    assert "{panel}" in _rule("QListWidget")


def test_login_gate_light_tabs_still_win():
    # app-level tab rules must not bleach the login card's white tabs
    assert "QDialog#loginGate QTabWidget::pane {" in QSS
    assert "QDialog#loginGate QTabBar::tab:selected {" in QSS


# ------------------------------------------------- VIP luxury accents
def test_vip_palette_and_styles_exist():
    theme = _src("app/theme.py")
    for const in ('GOLD = "#d9b45c"', 'CHAMPAGNE = "#ecd9a8"',
                  'PEARL = "#f4eedd"'):
        assert const in theme, const
    for selector in ("QFrame#vipCard {{", "QLabel#goldTitle {{",
                     "QLabel#pearl {{", "QPushButton#gold {{"):
        assert selector in RAW_STYLE, selector


def test_vip_styles_are_used_in_parent_facing_pages():
    report = _src("app/pages/report_page.py")
    assert 'setObjectName("vipCard")' in report
    assert 'setObjectName("goldTitle")' in report
    assert "C.GOLD" in report and "confr.reliability" in report
    athlete = _src("app/pages/athlete_page.py")
    assert 'setObjectName("vipCard")' in athlete
    assert "روند پیشرفت" in athlete


# ------------------------------------------------- video lightbox
def test_lightbox_is_wired_and_player_supports_it():
    page = _src("app/pages/analyze_page.py")
    assert "VideoLightbox.attach(self.player)" in page
    assert "_lightbox_filter" in page            # filter ref stays alive
    player = _src("app/video_player.py")
    for api in ("def current_display_frame", "def has_media",
                "def is_playing", "def time_text", "def _compose_frame"):
        assert api in player, api


def test_lightbox_returns_cleanly_and_mirrors_state():
    box = _src("app/video_lightbox.py")
    assert "frame_changed.connect(self._on_frame)" in box
    assert "frame_changed.disconnect(self._on_frame)" in box
    assert "showFullScreen" in box and "showNormal" in box
    assert "self.reject" in box                  # Esc / close button
    assert "has_media" in box                    # no media -> no popup


def test_reliability_kpi_is_shown_after_analysis():
    page = _src("app/pages/analyze_page.py")
    assert "confr.reliability" in page and "C.GOLD" in page


# ------------------------------------------------- celebration engine
def test_celebration_overlay_is_safe_and_self_cleaning():
    box = _src("app/celebration.py")
    for kind in ('"hearts"', '"vip"', '"sparkles"'):
        assert kind in box, kind
    assert "WA_TransparentForMouseEvents" in box   # clicks pass through
    assert "deleteLater" in box                    # never leaks
    assert "def celebrate" in box
    assert "_heart_path" in box and "fillPath" in box


# ------------------------------------------------- VIP club wiring
def test_coach_panel_manages_vip_and_hearts():
    page = _src("app/pages/coach_page.py")
    assert "chk_vip" in page and '"is_vip"' in page
    assert "btn_vip" in page and "_toggle_vip" in page
    assert "btn_hearts" in page and "_send_hearts" in page
    assert "send_encouragement" in page
    assert 'celebrate(self, "vip")' in page
    assert 'celebrate(self, "hearts")' in page
    assert "vip_first=True" in page and "👑" in page
    assert "if not m.to_id" in page               # outbound hidden from inbox


def test_athlete_page_pampers_vip_and_shows_hearts():
    page = _src("app/pages/athlete_page.py")
    assert "user.is_vip" in page
    assert '"goldTitle"' in page and '"pearl"' in page
    assert 'for_recipient(uid, kind="hearts")' in page
    assert "mark_read" in page and 'celebrate(self, "hearts")' in page


def test_parents_corners_use_real_data_and_pearl():
    athlete = _src("app/pages/athlete_page.py")
    assert "👪 گوشهٔ والدین" in athlete
    assert "summary_fa(uid)" in athlete and "tracker.overall()" in athlete
    report = _src("app/pages/report_page.py")
    assert "self._parents(r)" in report and "👪 خلاصهٔ والدین" in report
    assert "setObjectName(\"pearl\")" in report
    assert "confr.reliability" in report and "evalr.events" in report


def test_vip_welcome_is_deferred_and_guarded():
    win = _src("app/main_window.py")
    assert "_vip_welcome" in win and 'celebrate(self, "vip")' in win
    assert "singleShot(900" in win                    # window may be hidden
    assert "is_vip" in win and "👑 VIP" in win


# ------------------------------------------------- athlete locked to own page
def test_athlete_session_can_only_open_own_file():
    win = _src("app/main_window.py")
    assert "def _is_athlete_session" in win
    gate = win.split("def _page_allowed")[1].split("def _refresh_nav_access")[0]
    assert "_is_athlete_session()" in gate and "return idx == 4" in gate


def test_forbidden_pages_are_hidden_and_guarded():
    win = _src("app/main_window.py")
    refresh = win.split("def _refresh_nav_access")[1].split("def set_page")[0]
    assert "setVisible(ok if athlete else True)" in refresh
    assert "navs[i].setEnabled" not in win          # no gate bypass left
    assert "حساب شاگرد فقط به " in win and "پرونده خودش دسترسی دارد" in win
    assert "اجرای تحلیل فقط برای مربی/مدیر است" in win


def test_athletes_land_inside_their_own_file():
    win = _src("app/main_window.py")
    session = win.split("def set_session")[1].split("def _vip_welcome")[0]
    assert "_is_athlete_session()" in session
    assert "self.set_page(4, quiet=True)" in session


# ------------------------------------------------- section colors
def test_each_sidebar_section_has_its_own_accent():
    win = _src("app/main_window.py")
    assert 'ROSE = "#f472a0"' in _src("app/theme.py")
    assert "ACCENTS = " in win and "accent=NavItem.ACCENTS[i]" in win
    assert "_accent_color" in win
    for name in ("cyan", "teal", "violet", "gold", "green", "rose"):
        assert '"%s"' % name in win, name
    for accent in ("teal", "violet", "gold", "green", "rose"):
        sel = ('QFrame#navItem[accent="%s"][selected="true"] {{' % accent)
        assert sel in RAW_STYLE, sel


def test_new_button_styles_exist_and_are_used():
    for selector in ("QPushButton#success {{", "QPushButton#violet {{",
                     "QPushButton#danger {{"):
        assert selector in RAW_STYLE, selector
    assert 'setObjectName("violet")' in _src("app/pages/analyze_page.py")
    assert _src("app/pages/coach_page.py").count(
        'setObjectName("success")') == 2
    assert 'setObjectName("danger")' in _src("app/pages/coach_page.py")


def test_tabs_and_progress_got_color_accents():
    assert "border-top: 2px solid {cyan}" in RAW_STYLE
    assert "stop:1 {violet}" in RAW_STYLE
    assert "violet=C.VIOLET" in RAW_STYLE


# ------------------------------------------------- VIP obsidian & gold skin
def test_vip_addon_overrides_the_whole_app_in_gold():
    assert "VIP_QSS_ADDON" in RAW_STYLE
    addon = RAW_STYLE.split("VIP_QSS_ADDON")[1]
    for selector in ("QWidget {{", "QPushButton#primary {{",
                     "QTabBar::tab:selected {{", "QProgressBar::chunk {{",
                     "QDialog, QMessageBox {{", "QTabWidget::pane {{",
                     "QListWidget {{", "QFrame#sidebar {{"):
        assert selector in addon, selector
    for accent in ("cyan", "teal", "violet", "gold", "green", "rose"):
        sel = '[accent="%s"][selected="true"]' % accent
        assert sel in addon, sel
    assert "{gold}" in addon and "{pearl}" in addon
    assert ".format(gold=C.GOLD, pearl=C.PEARL)" in RAW_STYLE


def test_vip_palette_and_theme_switch_exist():
    theme = _src("app/theme.py")
    assert "def apply_vip_palette" in theme
    assert "def apply_theme" in theme
    assert "QSS + VIP_QSS_ADDON" in theme
    # near-black surfaces + pearl text = readable gold-on-black
    assert '"#050403"' in theme and "C.PEARL" in theme


def test_vip_skin_is_applied_from_the_session():
    win = _src("app/main_window.py")
    assert "apply_theme" in win
    assert "apply_theme(app, vip=vip)" in win
    assert "set_vip_mode(vip)" in win
    assert "def set_vip_mode" in win
    assert "_vip_mode" in win
