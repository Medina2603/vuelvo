import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.stamps.models import CardEvent
from apps.stamps.services import (
    CooldownError,
    NoRewardError,
    StampError,
    add_stamps,
    adjust_stamps,
    expire_rewards,
    redeem_reward,
)


def test_add_stamp_counts_visit(member, owner):
    result = add_stamps(member, staff=owner)
    member.refresh_from_db()
    assert member.current_stamps == 1
    assert member.total_visits == 1
    assert member.first_visit_at and member.last_visit_at
    assert result.event.kind == CardEvent.STAMP and result.event.staff == owner


def test_cooldown_blocks_second_stamp(member):
    now = timezone.now()
    add_stamps(member, now=now)
    with pytest.raises(CooldownError) as exc:
        add_stamps(member, now=now + timedelta(minutes=12))
    assert "hace 12 min" in str(exc.value)
    add_stamps(member, now=now + timedelta(minutes=61))
    member.refresh_from_db()
    assert member.current_stamps == 2


def test_force_skips_cooldown(member):
    now = timezone.now()
    add_stamps(member, now=now)
    add_stamps(member, now=now + timedelta(minutes=1), force=True)
    member.refresh_from_db()
    assert member.current_stamps == 2


def test_zero_cooldown_means_no_limit(member, program):
    program.stamp_cooldown_minutes = 0
    program.save()
    add_stamps(member)
    add_stamps(member)
    member.refresh_from_db()
    assert member.current_stamps == 2


def test_multiple_stamps_rules(member, program):
    with pytest.raises(StampError):
        add_stamps(member, count=3)
    program.allow_multiple_stamps = True
    program.max_stamps_per_visit = 3
    program.save()
    with pytest.raises(StampError):
        add_stamps(member, count=4)
    add_stamps(member, count=3)
    member.refresh_from_db()
    assert member.current_stamps == 3
    assert member.total_visits == 1  # one visit even with several stamps


def test_reward_and_redeem_keep_leftovers(member, program):
    program.stamp_cooldown_minutes = 0
    program.allow_multiple_stamps = True
    program.max_stamps_per_visit = 5
    program.save()
    add_stamps(member, count=5)
    result = add_stamps(member, count=5)
    member.refresh_from_db()
    assert result.reward_unlocked
    assert member.current_stamps == 10
    assert member.rewards_available == 1
    assert member.rewards_earned == 1
    assert member.reward_available_at is not None
    redeem_reward(member)
    member.refresh_from_db()
    assert member.current_stamps == 2
    assert member.rewards_redeemed == 1
    assert member.rewards_available == 0
    assert member.reward_available_at is None
    assert member.progress_label == "2/8"
    with pytest.raises(NoRewardError):
        redeem_reward(member)


def test_changing_goal_keeps_stamps(member, program):
    member.current_stamps = 6
    member.save()
    program.stamps_required = 5
    program.save()
    member.refresh_from_db()
    assert member.current_stamps == 6
    assert member.rewards_available == 1


def test_adjust_requires_note_and_logs(member, owner):
    with pytest.raises(StampError):
        adjust_stamps(member, staff=owner, delta=2, note="")
    adjust_stamps(member, staff=owner, delta=2, note="Sello olvidado")
    event = CardEvent.objects.get(kind="adjust")
    assert event.staff == owner and event.note == "Sello olvidado" and event.stamps_delta == 2
    with pytest.raises(StampError):
        adjust_stamps(member, staff=owner, delta=-5, note="error")


def test_expire_rewards(member, program):
    program.reward_expiration_days = 10
    program.save()
    member.current_stamps = 9
    member.reward_available_at = timezone.now() - timedelta(days=11)
    member.save()
    assert expire_rewards() == 1
    member.refresh_from_db()
    assert member.current_stamps == 1
    assert member.reward_available_at is None
    assert CardEvent.objects.filter(kind="expire").count() == 1


def test_stamp_enqueues_pass_update(member, monkeypatch, settings):
    settings.CELERY_TASK_ALWAYS_EAGER = False  # with a broker the task goes to the worker
    calls = []
    from apps.stamps import tasks

    monkeypatch.setattr(tasks.update_member_passes, "delay", lambda *a, **k: calls.append(a))
    add_stamps(member)
    assert calls == [(str(member.pk),)]


@pytest.mark.skipif(
    connection.vendor != "postgresql", reason="Row locks need PostgreSQL (SQLite ignores them)"
)
@pytest.mark.django_db(transaction=True)
def test_concurrent_stamps_do_not_lose_updates():
    from .factories import MemberFactory, make_business

    business = make_business()
    business.program.stamp_cooldown_minutes = 0
    business.program.save()
    member = MemberFactory(business=business)
    errors = []

    def worker():
        try:
            add_stamps(member.pk)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    member.refresh_from_db()
    assert not errors
    assert member.current_stamps == 8
    assert member.total_visits == 8


# ---- Scanner API ----


def test_scanner_page(staff_client):
    assert staff_client.get(reverse("stamps:scanner")).status_code == 200


def test_lookup_by_qr_message(staff_client, member):
    r = staff_client.post(
        reverse("stamps:api_lookup"),
        {"code": f"SC1:{member.short_code}"},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert r.json()["member"]["progress"] == "0/8"


def test_lookup_other_business_code_404(staff_client, other_member):
    r = staff_client.post(
        reverse("stamps:api_lookup"),
        {"code": other_member.short_code},
        content_type="application/json",
    )
    assert r.status_code == 404


def test_api_stamp_and_cooldown(staff_client, member):
    url = reverse("stamps:api_stamp")
    r = staff_client.post(url, {"member_id": str(member.pk)}, content_type="application/json")
    assert r.status_code == 200 and r.json()["member"]["current_stamps"] == 1
    r = staff_client.post(url, {"member_id": str(member.pk)}, content_type="application/json")
    assert r.status_code == 409
    assert r.json()["can_force"] is False
    # Staff cannot force
    r = staff_client.post(
        url, {"member_id": str(member.pk), "force": True}, content_type="application/json"
    )
    assert r.status_code == 409


def test_owner_can_force(owner_client, member):
    url = reverse("stamps:api_stamp")
    owner_client.post(url, {"member_id": str(member.pk)}, content_type="application/json")
    r = owner_client.post(
        url, {"member_id": str(member.pk), "force": True}, content_type="application/json"
    )
    assert r.status_code == 200 and r.json()["member"]["current_stamps"] == 2


def test_api_stamp_other_business_member_404(staff_client, other_member):
    r = staff_client.post(
        reverse("stamps:api_stamp"),
        {"member_id": str(other_member.pk)},
        content_type="application/json",
    )
    assert r.status_code == 404
    other_member.refresh_from_db()
    assert other_member.current_stamps == 0


def test_api_redeem(staff_client, member):
    url = reverse("stamps:api_redeem")
    r = staff_client.post(url, {"member_id": str(member.pk)}, content_type="application/json")
    assert r.status_code == 400
    member.current_stamps = 8
    member.save()
    r = staff_client.post(url, {"member_id": str(member.pk)}, content_type="application/json")
    assert r.status_code == 200 and r.json()["member"]["current_stamps"] == 0


def test_api_search_scoped(staff_client, member, other_member):
    r = staff_client.get(reverse("stamps:api_search") + f"?q={member.name[:5]}")
    ids = [m["id"] for m in r.json()["results"]]
    assert str(member.pk) in ids and str(other_member.pk) not in ids
    r = staff_client.get(reverse("stamps:api_search") + f"?q={other_member.short_code}")
    assert r.json()["results"] == []


def test_api_enroll_from_counter(staff_client, business):
    r = staff_client.post(
        reverse("stamps:api_enroll"),
        {"name": "Pedro", "email": "pedro@example.com", "consent": True},
        content_type="application/json",
    )
    assert r.status_code == 201
    from apps.members.models import Member

    assert Member.objects.get(email="pedro@example.com").source == "staff"
    r = staff_client.post(
        reverse("stamps:api_enroll"),
        {"name": "Pedro", "email": "x@example.com", "consent": False},
        content_type="application/json",
    )
    assert r.status_code == 400


def test_api_requires_login(client, member):
    r = client.post(
        reverse("stamps:api_lookup"), {"code": member.short_code}, content_type="application/json"
    )
    assert r.status_code in (401, 403)


# ---- Clients ----


def test_clients_list_and_filters(owner_client, member, other_member):
    html = owner_client.get(reverse("members_app:list")).content.decode()
    assert member.name in html and other_member.name not in html
    member.current_stamps = 8
    member.save()
    html = owner_client.get(reverse("members_app:list") + "?filtro=premio").content.decode()
    assert member.name in html


def test_adjust_view_owner_only(owner_client, staff_client, member):
    url = reverse("members_app:adjust", args=[member.pk])
    staff_resp = staff_client.post(url, {"delta": 3, "note": "x"})
    assert staff_resp.status_code == 403


def test_adjust_view(owner_client, member):
    owner_client.post(
        reverse("members_app:adjust", args=[member.pk]), {"delta": 3, "note": "Promo"}
    )
    member.refresh_from_db()
    assert member.current_stamps == 3


def test_csv_export(owner_client, member, other_member):
    response = owner_client.get(reverse("members_app:export"))
    body = b"".join(response.streaming_content).decode()
    assert member.short_code in body and other_member.short_code not in body
    assert member.email not in body  # contact data never leaves the platform
    assert body.startswith("﻿Nombre")


def test_delete_member_anonymizes(owner_client, member):
    owner_client.post(reverse("members_app:delete", args=[member.pk]))
    member.refresh_from_db()
    assert not member.is_active
    assert member.name == "Cliente eliminado"
    assert "@invalid" in member.email


def test_without_broker_tasks_run_in_background_thread(member, monkeypatch, settings):
    from apps.core import tasks_util

    settings.ENQUEUE_IN_THREAD = True
    started = []
    monkeypatch.setattr(tasks_util, "_run_in_thread", lambda task, a, k: started.append(task.name))
    add_stamps(member)
    assert started == ["apps.stamps.tasks.update_member_passes"]
