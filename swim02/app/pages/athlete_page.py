# -*- coding: utf-8 -*-
"""صفحه پرونده شناگر: مشخصات، برنامه‌ها، تاریخچه و پیام انگیزشی."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ..audio import AudioService
from ..auth import Session, SKILL_FA, User
from ..compliance import ComplianceStore
from ..history import HistoryStore, ProgressTracker
from ..messaging import ComplianceNotifier, MessageStore
from ..plans import PlanStore
from ..theme import C
from ..toast import notify
from ..widgets import card, KpiTile, SectionHeader


def _lab(text: str, obj: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
    lab.setWordWrap(True)
    if obj:
        lab.setObjectName(obj)
    return lab


class AthletePage(QWidget):
    """Athlete dashboard (own profile, plans, history, quote)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._user: Optional[User] = None
        self._history = HistoryStore()
        self._plans = PlanStore()
        self._compliance = ComplianceStore()
        self._notifier = ComplianceNotifier()
        self._messages = MessageStore()
        self._chk_diet: Optional[QCheckBox] = None
        self._chk_work: Optional[QCheckBox] = None
        self._note_edit: Optional[QLineEdit] = None
        self._comp_status: Optional[QLabel] = None
        self._comp_streak: Optional[QLabel] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 22, 26, 22)
        outer.setSpacing(14)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setObjectName("pageScroll")
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(4, 4, 4, 4)
        self.lay.setSpacing(14)

        self.lay.addWidget(SectionHeader("پرونده شناگر", "user"))
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        self.lay.addLayout(self.grid)
        self._cards: list = []

    # ------------------------------------------------------------------
    def refresh(self, session: Optional[Session],
                auth=None) -> None:
        """Rebuild the page for the logged-in athlete (or chosen athlete)."""
        for c in self._cards:
            c.setParent(None)
            c.deleteLater()
        self._cards = []
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        user = None
        if session is not None and session.is_athlete and auth is not None:
            user = auth.store.get(session.user_id)
        if user is None:
            f, lay = card()
            lay.addWidget(_lab("برای دیدن پرونده، با PIN شناگر وارد شوید."))
            self.lay.addWidget(f)
            self._cards.append(f)
            return
        self._user = user
        uid = user.user_id
        summaries = self._history.list(uid)
        tracker = ProgressTracker(summaries)

        # KPI row
        last = summaries[-1] if summaries else None
        kpis = [
            ("جلسات ثبت‌شده", str(len(summaries)), "", "report", C.CYAN),
            ("آخرین SWOLF",
             "%.1f" % last.swolf if last and last.swolf else "—",
             "", "gauge", C.TEAL),
            ("آخرین SPM",
             "%.1f" % last.spm if last and last.spm else "—",
             "", "wave", C.BLUE),
            ("روند کلی",
             {"improving": "رو به بهبود ↑", "declining": "نیازمند توجه ↓",
              "stable": "ثابت →"}[tracker.overall()] if summaries else "—",
             "", "chart",
             {"improving": C.GREEN, "declining": C.RED,
              "stable": C.YELLOW}[tracker.overall()] if summaries else C.MUTED),
        ]
        for i, (t, v, u, ic, ac) in enumerate(kpis):
            self.grid.addWidget(KpiTile(t, v, u, ic, ac), 0, i)

        # 👑 elite banner: the club pays special attention to VIP members
        if user.is_vip:
            f, lay = card()
            f.setObjectName("vipCard")
            lay.addWidget(_lab("👑 عضو VIP باشگاه نخبگان ستارگان دریا",
                               "goldTitle"))
            lay.addWidget(_lab("مربی شما برای پیشرفت شما توجه ویژه دارد؛ "
                               "گزارش‌ها و پیام‌های شما در اولویت بررسی است.",
                               "pearl"))
            self.lay.addWidget(f)
            self._cards.append(f)

        # 💝 encouragements from the coach (unread ones burst into hearts)
        hearts = self._messages.for_recipient(uid, kind="hearts")
        if hearts:
            f, lay = card()
            f.setObjectName("vipCard")
            lay.addWidget(SectionHeader("💝 پیام‌های تشویقی مربی", "info"))
            for m in hearts[:3]:
                t = _lab("«%s»" % (m.body_fa or m.title_fa))
                t.setStyleSheet("font-size:14px; color:%s;" % C.CHAMPAGNE)
                lay.addWidget(t)
                lay.addWidget(_lab("— %s | %s"
                                   % (m.from_name, m.created_at[:16]), "faint"))
            self.lay.addWidget(f)
            self._cards.append(f)
            if self.isVisible() and any(not m.read for m in hearts):
                try:
                    from ..celebration import celebrate
                    celebrate(self, "hearts")
                except Exception:                  # noqa: BLE001 - confetti
                    pass                           # must never break the page
                for m in hearts:
                    self._messages.mark_read(m.msg_id)

        # daily compliance tracker -> auto message to the coach
        f, lay = card()
        lay.addWidget(SectionHeader("گزارش روزانه رژیم و تمرین", "check"))
        comp = self._compliance
        entry = comp.get_day(uid)
        self._comp_status = _lab(
            "وضعیت امروز: %s" % ("ثبت شده ✓ (قابل ویرایش و ثبت مجدد)"
                                 if entry else "هنوز ثبت نشده"))
        self._comp_status.setStyleSheet(
            "font-weight:700; color:%s;" % (C.GREEN if entry else C.YELLOW))
        lay.addWidget(self._comp_status)
        self._chk_diet = QCheckBox("امروز رژیمم را رعایت کردم")
        self._chk_diet.setLayoutDirection(Qt.RightToLeft)
        self._chk_diet.setChecked(bool(entry and entry.diet_done))
        self._chk_work = QCheckBox("امروز تمرینم را کامل انجام دادم")
        self._chk_work.setLayoutDirection(Qt.RightToLeft)
        self._chk_work.setChecked(bool(entry and entry.workout_done))
        lay.addWidget(self._chk_diet)
        lay.addWidget(self._chk_work)
        self._note_edit = QLineEdit()
        self._note_edit.setPlaceholderText("یادداشت کوتاه (اختیاری)")
        self._note_edit.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        if entry and entry.note:
            self._note_edit.setText(entry.note)
        lay.addWidget(self._note_edit)
        btn_send = QPushButton("📩 ثبت و ارسال برای مربی")
        btn_send.setObjectName("primary")
        btn_send.clicked.connect(self._submit_compliance)
        lay.addWidget(btn_send)
        self._comp_streak = _lab(comp.summary_fa(uid), "muted")
        lay.addWidget(self._comp_streak)
        self.lay.addWidget(f)
        self._cards.append(f)

        # profile + progress
        f, lay = card()
        lay.addWidget(SectionHeader("مشخصات", "user"))
        lay.addWidget(_lab("نام: %s" % user.name))
        lay.addWidget(_lab("شناسه: %s" % user.user_id))
        lay.addWidget(_lab("سن: %s" % (user.age or "—")))
        lay.addWidget(_lab("سابقه: %s سال" % user.experience_years))
        lay.addWidget(_lab("سطح: %s" % SKILL_FA.get(user.skill_tier, "")))
        self.lay.addWidget(f)
        self._cards.append(f)

        f, lay = card()
        f.setObjectName("vipCard")          # elite progress card
        lay.addWidget(SectionHeader("روند پیشرفت", "chart"))
        lay.addWidget(_lab(tracker.report_text_fa()))
        self.lay.addWidget(f)
        self._cards.append(f)

        # workouts
        f, lay = card()
        lay.addWidget(SectionHeader("برنامه‌های تمرینی من", "report"))
        workouts = self._plans.workouts(uid)
        if not workouts:
            lay.addWidget(_lab("هنوز برنامه‌ای از طرف مربی ثبت نشده است.",
                               "muted"))
        for plan in workouts:
            row = QHBoxLayout()
            chk = QCheckBox("انجام شد")
            chk.setLayoutDirection(Qt.RightToLeft)
            chk.setChecked(plan.done)
            chk.toggled.connect(
                lambda on, p=plan: self._mark_workout(p.plan_id, on))
            title = _lab("🏋 %s (%s جلسه در هفته)%s" % (
                plan.title, plan.sessions_per_week,
                " ✓" if plan.done else ""))
            title.setStyleSheet("font-weight:700;")
            row.addWidget(title, 1)
            row.addWidget(chk)
            lay.addLayout(row)
            for item in plan.items:
                lay.addWidget(_lab("• %s — %s" % (item["title"],
                                                 item["detail"]), "muted"))
            if plan.notes:
                lay.addWidget(_lab("یادداشت مربی: %s" % plan.notes, "faint"))
        self.lay.addWidget(f)
        self._cards.append(f)

        # meals
        f, lay = card()
        lay.addWidget(SectionHeader("برنامه‌های غذایی من", "report"))
        meals = self._plans.meals(uid)
        if not meals:
            lay.addWidget(_lab("هنوز برنامه غذایی ثبت نشده است.", "muted"))
        for plan in meals:
            row = QHBoxLayout()
            chk = QCheckBox("انجام شد")
            chk.setLayoutDirection(Qt.RightToLeft)
            chk.setChecked(plan.done)
            chk.toggled.connect(
                lambda on, p=plan: self._mark_meal(p.plan_id, on))
            title = _lab("🥗 %s%s" % (plan.title, " ✓" if plan.done else ""))
            title.setStyleSheet("font-weight:700;")
            row.addWidget(title, 1)
            row.addWidget(chk)
            lay.addLayout(row)
            for name, desc in plan.meals.items():
                lay.addWidget(_lab("• %s: %s" % (name, desc), "muted"))
            if plan.hydration_note:
                lay.addWidget(_lab("💧 %s" % plan.hydration_note, "faint"))
        self.lay.addWidget(f)
        self._cards.append(f)

        # history
        f, lay = card()
        lay.addWidget(SectionHeader("تاریخچه تحلیل‌ها", "report"))
        if not summaries:
            lay.addWidget(_lab("هنوز تحلیلی ثبت نشده است.", "muted"))
        for s in reversed(summaries[-12:]):
            lay.addWidget(_lab(
                "📅 %s — سبک %s | SPM %s | SWOLF %s | سرعت %s | تقارن %s%%" % (
                    s.date_iso[:10], s.style or "—",
                    "%.1f" % s.spm if s.spm else "—",
                    "%.1f" % s.swolf if s.swolf else "—",
                    "%.2f" % s.mean_speed if s.mean_speed else "—",
                    "%.0f" % s.symmetry if s.symmetry else "—"),
                "muted"))
        self.lay.addWidget(f)
        self._cards.append(f)

        # 👪 parents corner: plain-language summary, real data only
        f, lay = card()
        lay.addWidget(SectionHeader("👪 گوشهٔ والدین", "user"))
        lay.addWidget(_lab("انضباط روزانه (رژیم و تمرین): %s"
                           % self._compliance.summary_fa(uid), "pearl"))
        if last:
            lay.addWidget(_lab(
                "آخرین تحلیل ثبت‌شده: %s — سبک %s | SPM %s | SWOLF %s" % (
                    last.date_iso[:10], last.style or "—",
                    "%.1f" % last.spm if last.spm else "—",
                    "%.1f" % last.swolf if last.swolf else "—"), "pearl"))
        else:
            lay.addWidget(_lab("هنوز تحلیلی برای فرزند شما ثبت نشده است.",
                               "pearl"))
        trend_fa = {"improving": "رو به بهبود ↑", "declining": "نیازمند توجه ↓",
                    "stable": "ثابت →"}.get(tracker.overall(), "—")
        lay.addWidget(_lab("روند کلی پیشرفت: %s (بر اساس %d جلسه ثبت‌شده)"
                           % (trend_fa, len(summaries)), "pearl"))
        lay.addWidget(_lab("💡 برای برنامهٔ اختصاصی بعدی، با مربی در میان "
                           "بگذارید.", "faint"))
        self.lay.addWidget(f)
        self._cards.append(f)

    # ------------------------------------------------------------------
    def show_quote_card(self, quote_fa: str, personal_fa: str,
                        speak_text: str) -> None:
        f, lay = card()
        lay.addWidget(SectionHeader("پیام انگیزشی امروز", "info"))
        q = _lab("«%s»" % quote_fa)
        q.setStyleSheet("font-size:15px; color:%s;" % C.CYAN)
        lay.addWidget(q)
        lay.addWidget(_lab(personal_fa, "muted"))
        btn = QPushButton("🔊 خواندن با صدا")
        btn.setObjectName("ghost")
        btn.clicked.connect(lambda: AudioService().speak(speak_text))
        lay.addWidget(btn, 0, Qt.AlignLeft)
        self.lay.insertWidget(1, f)
        self._cards.append(f)

    def _submit_compliance(self) -> None:
        if not self._user:
            return
        uid = self._user.user_id
        entry = self._compliance.submit(
            uid, self._chk_diet.isChecked(), self._chk_work.isChecked(),
            self._note_edit.text())
        self._notifier.notify(uid, self._user.name, entry.day,
                              entry.diet_done, entry.workout_done,
                              entry.note)
        if self._comp_status is not None:
            self._comp_status.setText(
                "وضعیت امروز: ثبت شده ✓ (قابل ویرایش و ثبت مجدد)")
            self._comp_status.setStyleSheet(
                "font-weight:700; color:%s;" % C.GREEN)
        if self._comp_streak is not None:
            self._comp_streak.setText(self._compliance.summary_fa(uid))
        notify(self, "گزارش امروز برای مربی ارسال شد ✓", "success")
        AudioService().play_success()

    def _mark_workout(self, plan_id: str, on: bool) -> None:
        if self._user and self._plans.set_workout_done(self._user.user_id,
                                                       plan_id, on):
            notify(self, "وضعیت برنامه تمرینی ثبت شد", "success", 1800)

    def _mark_meal(self, plan_id: str, on: bool) -> None:
        if self._user and self._plans.set_meal_done(self._user.user_id,
                                                    plan_id, on):
            notify(self, "وضعیت برنامه غذایی ثبت شد", "success", 1800)
