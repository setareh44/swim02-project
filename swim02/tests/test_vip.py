# -*- coding: utf-8 -*-
"""VIP club + 💝 encouragements + parents data (no Qt)."""
from __future__ import annotations

import pytest

from app.auth import AuthService, User
from app.messaging import Message, MessageStore


@pytest.fixture()
def auth(tmp_path, monkeypatch):
    monkeypatch.setenv("SETARGAN_DATA_DIR", str(tmp_path))
    return AuthService()


@pytest.fixture()
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("SETARGAN_DATA_DIR", str(tmp_path))
    return MessageStore()


# ------------------------------------------------------------------ VIP flag
def test_vip_flag_roundtrip_and_legacy_default(auth):
    u = auth.create_athlete("Sara", "1234", is_vip=True)
    assert u.is_vip
    assert AuthService(auth.store).store.get(u.user_id).is_vip
    legacy = User.from_dict({"user_id": "X", "name": "Old"})  # pre-VIP DB row
    assert legacy.is_vip is False


def test_set_vip_toggles_and_persists(auth):
    u = auth.create_athlete("Ali", "1234")
    assert auth.set_vip(u.user_id, True).is_vip
    assert auth.set_vip(u.user_id, False).is_vip is False
    assert AuthService(auth.store).store.get(u.user_id).is_vip is False


def test_vip_first_lists_elite_members_on_top(auth):
    auth.create_athlete("Zebra", "1111")
    auth.create_athlete("Sara", "2222", is_vip=True)
    auth.create_athlete("Mina", "3333", is_vip=True)
    names = [u.name for u in auth.list_athletes(vip_first=True)]
    assert names == ["Mina", "Sara", "Zebra"]
    plain = [u.name for u in auth.list_athletes()]
    assert sorted(plain) == ["Mina", "Sara", "Zebra"]  # default order kept


def test_login_session_knows_vip(auth):
    u = auth.create_athlete("VIP Kid", "9999", username="vipkid", is_vip=True)
    s = auth.login_athlete("vipkid", "9999")
    assert s.is_vip and s.user_id == u.user_id
    auth.create_athlete("Normal", "0000", username="normal")
    assert auth.login_athlete("normal", "0000").is_vip is False


# ------------------------------------------------------------------ hearts
def test_encouragement_reaches_only_its_swimmer(box):
    box.send_encouragement("ATH-1", "Sara", "آفرین! 💪")
    box.send_encouragement("ATH-2", "Ali", "عالی!")
    mine = box.for_recipient("ATH-1")
    assert len(mine) == 1 and mine[0].kind == "hearts"
    assert "آفرین" in mine[0].body_fa and mine[0].read is False
    assert box.for_recipient("ATH-1", unread_only=True) != []
    assert box.for_recipient("ATH-9") == []


def test_hearts_do_not_pollute_the_coach_inbox(box):
    box.send("ATH-1", "Sara", "روزانه", "daily")          # inbound report
    box.send_encouragement("ATH-1", "Sara", "آفرین! 💪")   # outbound hearts
    assert box.unread_count() == 1                        # coach sees 1
    assert box.unread_count(inbound_only=False) == 2
    legacy = Message.from_dict({"msg_id": "X", "created_at": "t",
                                "from_id": "A", "from_name": "N"})
    assert legacy.to_id == ""                             # legacy = inbound


def test_hearts_mark_read_per_message(box):
    m = box.send_encouragement("ATH-1", "Sara", "نکته")
    assert box.for_recipient("ATH-1", unread_only=True) != []
    assert box.mark_read(m.msg_id)
    assert box.for_recipient("ATH-1", unread_only=True) == []
