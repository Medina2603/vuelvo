from django.urls import reverse

from .factories import MemberFactory


def test_business_never_sees_contact_data(owner_client, business):
    m = MemberFactory(business=business, email="secreto@example.com", phone="3001234567")
    for url in [reverse("members_app:list"), reverse("members_app:detail", args=[m.pk])]:
        html = owner_client.get(url).content.decode()
        assert "secreto@example.com" not in html and "3001234567" not in html
    r = owner_client.post(
        reverse("stamps:api_lookup"), {"code": m.short_code}, content_type="application/json"
    )
    assert "email" not in r.json()["member"] and "secreto" not in r.content.decode()


def test_search_by_contact_requires_exact_value(staff_client, business):
    m = MemberFactory(
        business=business, name="Laura", email="laura.p@example.com", phone="300 123 4567"
    )
    url = reverse("stamps:api_search")
    assert staff_client.get(url + "?q=example.com").json()["results"] == []
    assert staff_client.get(url + "?q=laura.p@").json()["results"] == []
    ids = [r["id"] for r in staff_client.get(url + "?q=laura.p@example.com").json()["results"]]
    assert str(m.pk) in ids
    ids = [r["id"] for r in staff_client.get(url + "?q=3001234567").json()["results"]]
    assert str(m.pk) in ids
    assert staff_client.get(url + "?q=1234").json()["results"] == []


def test_privacy_pages(client, business):
    for url in [reverse("public:privacy"), reverse("members:privacy", args=[business.slug])]:
        html = client.get(url).content.decode()
        assert "Ley 1581" in html and "No tiene acceso a tu correo" in html


def test_consent_text_names_platform(client, business):
    html = client.get(reverse("members:join", args=[business.slug])).content.decode()
    assert "Autorizo a Vuelvo" in html and "no tendrá mi correo ni mi celular" in html
