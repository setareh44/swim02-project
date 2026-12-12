# -*- coding: utf-8 -*-
"""نقطه ورود اپلیکیشن دسکتاپ Setargan-Darya (ستارگان دریا)."""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime

from . import branding, diagnostics

def _log_dir() -> str:
    """پوشه‌ای که همیشه قابل نوشتن است (نسخه نصب‌شده در Program Files نیست)."""
    return diagnostics.log_dir()


CRASH_LOG = os.path.join(_log_dir(), "crash_log.txt")
CRASH_LOG_MAX_BYTES = 1_000_000
_REPEAT_WINDOW_S = 10.0
_CLICK_FILTER = None   # global ref: keeps the click-sound filter alive

# وضعیت تشخیص خطاهای تکراری (نظیر خطای رندر در هر فریم)
_last_signature = None
_last_error_at = 0.0
_repeat_count = 0
_last_box_at = 0.0


def _write_crash(exc: BaseException) -> str:
    text = "%s crash report - %s\n%s\n" % (
        branding.APP_TAG,
        datetime.now().isoformat(timespec="seconds"), "=" * 60)
    text += "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    try:
        with open(CRASH_LOG, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass
    return text


def _pause_if_double_clicked() -> None:
    """اگر کاربر run.py را دابل‌کلیک کرده، پنجره را باز نگه دار تا خطا دیده شود.

    run.bat خودش pause می‌کند و SETARGAN_NO_PAUSE=1 ست می‌کند تا دو بار Enter نخواهیم.
    """
    if branding.pause_disabled():
        return
    if not sys.platform.startswith("win"):
        return
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            input("\nPress Enter to close this window / Enter بزنید...")
    except Exception:
        pass


def _signature(exc_type, tb) -> str:
    """امضای کوتاه خطا: نوع + آخرین قاب، برای تشخیص تکرار.
    """
    frame = ""
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    if tb is not None:
        frame = "%s:%d:%s" % (os.path.basename(tb.tb_frame.f_code.co_filename),
                              tb.tb_lineno, tb.tb_frame.f_code.co_name)
    return "%s|%s" % (getattr(exc_type, "__name__", "?"), frame)


def _rotate_crash_log() -> None:
    """جلوگیری از بزرگ شدن بی‌سقف crash_log.txt."""
    try:
        if os.path.isfile(CRASH_LOG) and os.path.getsize(CRASH_LOG) > CRASH_LOG_MAX_BYTES:
            os.replace(CRASH_LOG, CRASH_LOG + ".1")
    except Exception:
        pass


def _excepthook(exc_type, exc, tb):
    """نمایش و ثبت خطا، با مهار خطاهای تکراری.

    خطاهای رندر (مثلاً در paintGL) ممکن است ۳۰ بار در ثانیه تکرار شوند؛
    قبلاً برای هر تکرار یک فایل و یک پنجره خطا ساخته می‌شد و برنامه
    غیرقابل استفاده می‌شد. اینجا فقط اولین خطا کامل ثبت/نمایش داده
    می‌شود و تکرارهای بعدی به شمارش خلاصه می‌شوند.
    """
    global _last_signature, _last_error_at, _repeat_count, _last_box_at
    import time

    now = time.monotonic()
    sig = _signature(exc_type, tb)
    repeated = (sig == _last_signature and now - _last_error_at < _REPEAT_WINDOW_S)
    _repeat_count = _repeat_count + 1 if repeated else 0
    _last_signature, _last_error_at = sig, now

    if repeated:
        # فقط یک خط کوتاه؛ نه فایل، نه پنجره جدید
        try:
            print("[%s] same error repeated %d time(s): %s: %s"
                  % (branding.APP_TAG, _repeat_count, exc_type.__name__, exc))
        except Exception:
            pass
        return

    if _repeat_count:
        try:
            print("[%s] previous error was repeated %d more time(s)."
                  % (branding.APP_TAG, _repeat_count))
        except Exception:
            pass
    _repeat_count = 0

    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        sys.stderr.write(text)
        sys.stderr.flush()
    except Exception:
        pass
    _rotate_crash_log()
    try:
        with open(CRASH_LOG, "a", encoding="utf-8") as f:
            f.write("\n%s unhandled error - %s\n%s\n"
                    % (branding.APP_TAG,
                       datetime.now().isoformat(timespec="seconds"), text))
    except Exception:
        pass

    # نمایش حداکثر یک پنجره در ۳۰ ثانیه؛ خودِ خطا قبلاً در کنسول/فایل هست
    if now - _last_box_at < 30.0:
        return
    _last_box_at = now
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        app = QApplication.instance()
        if app is None:
            return
        box = QMessageBox()
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("خطای برنامه Setargan-Darya")
        box.setText("خطای غیرمنتظره‌ای رخ داد. جزئیات در crash_log.txt ذخیره شد.")
        box.setDetailedText(text[:4000])
        box.exec()
    except Exception:
        pass


class _Tee:
    """هم به کنسول و هم به فایل بنویس (برای ثبت پیام‌های Qt/PySide)."""

    encoding = "utf-8"
    errors = "replace"

    def __init__(self, *streams):
        self._streams = [s for s in streams if s is not None]

    def write(self, text):
        for s in self._streams:
            try:
                s.write(text)
                s.flush()
            except Exception:
                pass
        return len(text)

    def flush(self):
        for s in self._streams:
            try:
                s.flush()
            except Exception:
                pass

    def isatty(self):
        return False

    def fileno(self):
        raise OSError("stream has no fileno")


def _ensure_std_streams() -> None:
    """در بیلد پنجره‌ای (بدون کنسول) sys.stdout برابر None است.

    بدون این محافظ، هر ``print`` در برنامه (گزارش فینگلیش پایپلاین) با
    ``AttributeError: 'NoneType' object has no attribute 'write'`` می‌شکست.
    """
    try:
        log = open(os.path.join(_log_dir(), "console.log"), "a",
                   encoding="utf-8", errors="replace", buffering=1)
    except Exception:
        import io
        log = io.StringIO()

    if sys.stdout is None:
        sys.stdout = log
    elif not isinstance(sys.stdout, _Tee):
        sys.stdout = _Tee(sys.stdout, log)

    if sys.stderr is None:
        sys.stderr = log
    elif not isinstance(sys.stderr, _Tee):
        sys.stderr = _Tee(sys.stderr, log)


def _show_startup_error(text: str) -> None:
    """خطای شروع برنامه را به‌صورت پنجرهٔ فارسی هم نشان بده (نه فقط کنسول).

    کاربر ممکن است پنجرهٔ کنسول را نبندد/نبیند؛ این پنجره همیشه دیده می‌شود و
    دقیقاً می‌گوید چه فایلی را برای پشتیبانی بفرستد.
    """
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QMessageBox
    except Exception:
        return
    if QApplication.instance() is None:
        return
    try:
        box = QMessageBox()
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("Setargan-Darya — برنامه باز نشد")
        box.setText("متأسفانه برنامه نتوانست پنجرهٔ اصلی را بسازد و بسته شد.")
        box.setInformativeText(
            "این خطا در فایل زیر ذخیره شد. لطفاً همین فایل را برای پشتیبانی "
            "بفرستید:\n\n%s" % CRASH_LOG)
        box.setDetailedText(text)
        box.setLayoutDirection(Qt.RightToLeft)
        box.exec()
    except Exception:
        pass


def _build_window(cls):
    """پنجرهٔ اصلی را بساز؛ اگر ساخت شکست خورد، یک بار بدون OpenGL تلاش کن.

    تجربه نشان داده بیشتر خطاهای «پنجره باز نمی‌شود» یا از بخش ظاهری است یا
    از OpenGL. این تابع تضمین می‌کند در صورت امکان، برنامه در حالت نرم‌افزاری
    باز شود و خطا هم در کنسول/فایل ثبت شود.
    """
    try:
        return cls()
    except BaseException as exc:            # noqa: BLE001
        print("[%s] window construction failed: %r"
              % (branding.APP_TAG, exc), flush=True)
        traceback.print_exc()
        if branding.gl_disabled():
            raise
        print("[%s] retrying with software rendering (no OpenGL) ..."
              % branding.APP_TAG, flush=True)
        os.environ["SWIM_NO_GL"] = "1"
        return cls()


def _auth_required() -> bool:
    """Login gate is on unless explicitly disabled (tests / legacy use)."""
    if "--no-auth" in sys.argv:
        return False
    return not branding.auth_disabled()


def main() -> int:
    if "--no-gl" in sys.argv:
        os.environ["SWIM_NO_GL"] = "1"
    if "--no-auth" in sys.argv:
        os.environ["SETARGAN_NO_AUTH"] = "1"
    _ensure_std_streams()
    sys.excepthook = _excepthook
    # ثبت کرش‌های نیتیو (MediaPipe/OpenCV/Qt) در fatal.log — پیش از هر کار دیگر
    diagnostics.install_faulthandler()
    diagnostics.install_thread_excepthook(lambda text: print(text, flush=True))
    diagnostics.write_system_info()
    # اگر اجرای قبلی وسط تحلیل کرش کرده بود، پیش از پاک‌کردن نشانگر بخوانش
    previous_crash = diagnostics.previous_analysis_crash()
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtWidgets import QApplication, QDialog

        from . import prefs
        from .audio import ClickSoundFilter
        from .auth import AuthService
        from .login_dialog import LoginDialog, QuoteDialog
        from .main_window import MainWindow
        from .messaging import MessageStore
        from .rtl import RtlEnforcer
        from .sound import play_startup_sound
        from .theme import QSS, apply_font, apply_palette
        from .toast import notify

        app = QApplication(sys.argv)
        app.setApplicationName(branding.ORG_NAME)
        app.setOrganizationName(branding.ORG_NAME)
        prefs.migrate_legacy_settings()
        app.setLayoutDirection(Qt.RightToLeft)
        apply_font(app)
        apply_palette(app)
        app.setStyleSheet(QSS)
        # هر ویجتی که ساخته و نمایش داده شود، راست‌چین می‌شود
        RtlEnforcer.install(app)
        # صدای کلیک برای همه دکمه‌ها و آیتم‌های ناوبری. ارجاع سراسری نگه
        # داشته می‌شود تا فیلتر توسط garbage collector پاک نشود (در غیر این
        # صورت override پایتونی eventFilter از بین می‌رود).
        global _CLICK_FILTER
        _CLICK_FILTER = ClickSoundFilter()
        _CLICK_FILTER.install(app)

        # دروازه ورود (RBAC): شناگر با PIN، مربی با رمز مادر
        auth = AuthService()
        session, quote_info = None, None
        need_auth = _auth_required()
        if need_auth:
            login = LoginDialog(auth)
            # NOTE: QDialog.Accepted is a class-level enum in PySide6; the
            # instance form (login.Accepted) raises AttributeError and used
            # to crash the app every time the login gate closed.
            if login.exec() != QDialog.Accepted or login.session is None:
                return 0                      # user closed the gate: clean exit
            session, quote_info = login.session, login.quote_info

        win = _build_window(MainWindow)
        # RBAC session handover (kept separate so the GL-retry path in
        # _build_window stays untouched): the login gate already ran above.
        win.auth = auth
        win.auth_required = need_auth
        win.set_session(session)
        win.show()

        # پیام انگیزشی شخصی‌سازی‌شده بعد از ورود شناگر
        if session is not None and session.is_athlete and quote_info:
            fa, personal, speak = quote_info
            win.athlete.refresh(session, auth)
            win.athlete.show_quote_card(fa, personal, speak)
            QTimer.singleShot(900, lambda: QuoteDialog(fa, personal, speak,
                                                       win).exec())
        # صندوق پیام مربی: اگر گزارش خوانده‌نشده دارد، همان اول باخبر شود
        if session is not None and session.is_admin:
            try:
                unread = MessageStore().unread_count()
            except Exception:
                unread = 0
            if unread:
                QTimer.singleShot(
                    1400, lambda: notify(
                        win, "📬 %d گزارش روزانه خوانده‌نشده از شاگردان دارید"
                             % unread, "info", 6000))

        # موزیک کوتاه شروع (تم آب/استخر)؛ اگر کاربر خاموش کرده باشد پخش نمی‌شود
        QTimer.singleShot(120, play_startup_sound)
        # اولین اجرا: پنجرهٔ «درباره» با تیک «دیگر نمایش نده»
        QTimer.singleShot(600, win.maybe_show_first_run)
        # اگر اجرای قبلی وسط تحلیل بسته شده بود، علتش را کامل نشان بده
        if previous_crash:
            diagnostics.clear_analysis_marker()
            QTimer.singleShot(900,
                              lambda: win.show_previous_crash(previous_crash))
        # نگهبان هنگ: اگر حلقه رویداد >۶۰ ثانیه قفل شود، استک نخ‌ها در
        # fatal.log می‌افتد تا اجرای بعدی علت را نشان بدهد
        diagnostics.install_hang_watchdog()
        app.aboutToQuit.connect(diagnostics.cancel_hang_watchdog)
        return app.exec()
    except BaseException as exc:  # noqa: BLE001
        text = _write_crash(exc)
        print("\n" + "=" * 60)
        print("  %s failed to start. Full error:" % branding.APP_TAG)
        print("=" * 60)
        print(text)
        print("Log saved to: %s" % CRASH_LOG)
        _show_startup_error(text)
        _pause_if_double_clicked()
        return 1


if __name__ == "__main__":
    sys.exit(main())
