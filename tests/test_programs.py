import pytest
from django.urls import reverse

from apps.programs.categories import CATEGORY_DEFAULTS
from apps.programs.forms import ProgramForm
from apps.programs.images import render_strip


def form_data(program, **overrides):
    data = {
        "name": program.name,
        "stamps_required": program.stamps_required,
        "reward_title": program.reward_title,
        "reward_description": "",
        "stamp_icon": program.stamp_icon,
        "background_color": "#E2572B",
        "foreground_color": "#FFFFFF",
        "label_color": "#FDE3D6",
        "welcome_stamps": 0,
        "max_stamps_per_visit": 3,
        "stamp_cooldown_minutes": 60,
        "reward_expiration_days": "",
        "terms": "",
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize("value,ok", [(2, False), (3, True), (20, True), (21, False)])
def test_stamps_required_range(program, value, ok):
    form = ProgramForm(form_data(program, stamps_required=value), instance=program)
    assert form.is_valid() is ok
    if not ok:
        assert "stamps_required" in form.errors


def test_reward_required(program):
    form = ProgramForm(form_data(program, reward_title="   "), instance=program)
    assert not form.is_valid()
    assert "reward_title" in form.errors


def test_reward_max_length(program):
    form = ProgramForm(form_data(program, reward_title="x" * 41), instance=program)
    assert not form.is_valid()


def test_invalid_color(program):
    form = ProgramForm(form_data(program, background_color="rojo"), instance=program)
    assert not form.is_valid()


def test_category_defaults_cover_all_categories():
    from apps.businesses.models import CATEGORY_CHOICES

    assert {c for c, _ in CATEGORY_CHOICES} == set(CATEGORY_DEFAULTS)


def test_editor_save_bumps_design_version(owner_client, program):
    version = program.design_version
    response = owner_client.post(
        reverse("programs:editor"), form_data(program, stamps_required=10, reward_title="Un combo")
    )
    assert response.status_code == 302
    program.refresh_from_db()
    assert program.design_version == version + 1
    assert program.stamps_required == 10


def test_editor_onboarding_redirects_to_publish(owner_client, program):
    data = form_data(program, paso="2")
    response = owner_client.post(reverse("programs:editor") + "?paso=2", data)
    assert response.url == "/app/publicar/?paso=3"


def test_editor_renders_preview_tabs(owner_client):
    html = owner_client.get(reverse("programs:editor")).content.decode()
    for tab in ("Apple", "Google", "En línea"):
        assert tab in html


def test_preview_strip_png(owner_client):
    url = reverse("programs:preview_strip") + "?n=8&filled=3&icon=coffee&bg=%23112233&fg=%23FFFFFF"
    response = owner_client.get(url)
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize("qs", ["n=2", "n=30", "icon=nope", "bg=red", "n=abc", "pattern=nope"])
def test_preview_strip_rejects_bad_params(owner_client, qs):
    assert owner_client.get(reverse("programs:preview_strip") + "?" + qs).status_code == 400


def test_render_strip_dimensions():
    from io import BytesIO

    from PIL import Image

    for scale, size in [(1, (375, 123)), (2, (750, 246)), (3, (1125, 369))]:
        png = render_strip(
            required=12,
            filled=5,
            icon="star",
            background="#000000",
            foreground="#FFFFFF",
            scale=scale,
        )
        assert Image.open(BytesIO(png)).size == size


def test_staff_cannot_open_editor(staff_client):
    assert staff_client.get(reverse("programs:editor")).status_code == 403


def test_editor_initial_state_is_an_object(owner_client, program):
    import json
    import re

    html = owner_client.get(reverse("programs:editor")).content.decode()
    pattern = r'<script id="editor-initial" type="application/json">(.*?)</script>'
    raw = re.search(pattern, html).group(1)
    data = json.loads(raw)
    assert isinstance(data, dict)
    assert data["background_color"] == program.background_color


def test_pattern_is_saved_and_rendered(owner_client, program, member):
    owner_client.post(reverse("programs:editor"), form_data(program, pattern="stripes"))
    program.refresh_from_db()
    assert program.pattern == "stripes"
    html = owner_client.get(member.card_url(absolute=False)).content.decode()
    assert "repeating-linear-gradient(45deg" in html


def test_every_pattern_renders_everywhere(program, business):
    from apps.programs.patterns import PATTERNS, css
    from apps.public.poster import poster_pdf, social_png

    for p in PATTERNS:
        program.pattern = p
        program.save()
        assert (css(program) == "") == (p == "none")
        assert social_png(business)[:4] == b"\x89PNG"
    assert poster_pdf(business, "media").startswith(b"%PDF")


def test_wallet_strip_includes_card_pattern():
    from apps.programs.images import strip_key

    base = dict(required=8, filled=3, icon="star", background="#10241F", foreground="#F5E9D3")
    plain = render_strip(**base, pattern="none")
    images = {
        p: render_strip(**base, pattern=p) for p in ["dots", "grid", "stripes", "waves", "icons"]
    }
    assert all(png != plain for png in images.values())
    assert len(set(images.values())) == 5
    assert strip_key(**base, pattern="dots") != strip_key(**base, pattern="waves")


def test_preview_strip_accepts_pattern(owner_client):
    url = reverse("programs:preview_strip") + "?n=8&filled=2&icon=star&pattern=waves"
    r = owner_client.get(url)
    assert r.status_code == 200 and r["Content-Type"] == "image/png"
