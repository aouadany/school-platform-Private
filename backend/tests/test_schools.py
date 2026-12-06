"""Schools: the owner's CRUD and slug rules, a school admin's settings, the per-school Arabic switch, and the branding
images (PNG and WebP only, limits, safe serving). Plan: docs/GROUP-3-PLAN.md sections 5-7."""
import struct
import zlib

from app.db import AsyncSessionLocal
from app.models import School

from .conftest import bearer, make_school, make_user, token_for


def png(w: int, h: int) -> bytes:
    """A real (tiny, blank) PNG of the given size, made here: no image files are committed."""
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def webp_lossless(w: int, h: int) -> bytes:
    bits = (w - 1) | ((h - 1) << 14)
    body = b"\x2f" + bits.to_bytes(4, "little") + b"\x00" * 8
    chunk = b"VP8L" + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", 4 + len(chunk)) + b"WEBP" + chunk


async def as_owner(client):
    await make_user("owner", email="owner@example.test")
    return bearer(await token_for(client, "owner@example.test"))


async def test_owner_creates_edits_and_lists_schools(client):
    h = await as_owner(client)
    r = await client.post("/api/admin/schools", headers=h, json={"name": "  Riverside School ", "slug": "Riverside"})
    assert r.status_code == 201
    s = r.json()
    assert s["name"] == "Riverside School" and s["slug"] == "riverside" and s["active"] is True and s["arabic_enabled"] is False
    assert (await client.post("/api/admin/schools", headers=h, json={"name": "Other", "slug": "RIVERSIDE"})).status_code == 409
    for bad in ("-bad", "bad-", "has space", "Bad_Name", "x" * 64, "www", "api", "content", "cdn", "admin", "app", "mail", "static"):
        assert (await client.post("/api/admin/schools", headers=h, json={"name": "X", "slug": bad})).status_code == 422, bad
    assert (await client.post("/api/admin/schools", headers=h, json={"name": "No slug"})).json()["slug"] is None
    assert (await client.post("/api/admin/schools", headers=h, json={"name": "Also no slug", "slug": ""})).status_code == 201  # empty = none; many may have none
    done = await client.patch(f"/api/admin/schools/{s['id']}", headers=h, json={"name": "Riverside", "active": False, "slug": None})
    assert done.json()["name"] == "Riverside" and done.json()["active"] is False and done.json()["slug"] is None
    assert len((await client.get("/api/admin/schools", headers=h)).json()) == 3
    assert (await client.patch("/api/admin/schools/00000000-0000-0000-0000-000000000000", headers=h, json={"name": "x"})).status_code == 404


async def test_a_school_admin_edits_name_arabic_and_colour_but_not_slug_or_the_on_off_switch(client):
    school = await make_school("Mine", slug="mine")
    await make_user("school_admin", email="sa@example.test", school=school)
    h = bearer(await token_for(client, "sa@example.test"))
    r = await client.patch(f"/api/schools/{school.id}/settings", headers=h,
                           json={"name": "Mine Renamed", "arabic_enabled": True, "brand_color": "#1A2B3C", "slug": "hijack", "active": False})
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Mine Renamed" and body["arabic_enabled"] is True and body["brand_color"] == "#1a2b3c"
    assert body["slug"] == "mine" and body["active"] is True  # the extra fields were ignored
    for bad in ("red", "#12345", "#gggggg", "1a2b3c"):
        assert (await client.patch(f"/api/schools/{school.id}/settings", headers=h, json={"brand_color": bad})).status_code == 422
    assert (await client.patch(f"/api/schools/{school.id}/settings", headers=h, json={"brand_color": None})).json()["brand_color"] is None
    assert (await client.patch(f"/api/schools/{school.id}/settings", headers=h, json={"name": ""})).status_code == 422


async def test_settings_need_a_school_admin_a_coordinator_only_reads(client):
    school = await make_school("S")
    await make_user("coordinator", email="c@example.test", school=school)
    await make_user("teacher", email="t@example.test", school=school)
    hc = bearer(await token_for(client, "c@example.test"))
    assert (await client.get(f"/api/schools/{school.id}", headers=hc)).json()["my_roles"] == ["coordinator"]
    assert (await client.patch(f"/api/schools/{school.id}/settings", headers=hc, json={"name": "x"})).status_code == 403
    ht = bearer(await token_for(client, "t@example.test"))
    assert (await client.patch(f"/api/schools/{school.id}/settings", headers=ht, json={"name": "x"})).status_code == 403
    async with AsyncSessionLocal() as s:
        assert (await s.get(School, school.id)).name == "S"


async def test_arabic_is_off_by_default_per_school(client):
    a, b = await make_school("A"), await make_school("B")
    await make_user("school_admin", email="sa@example.test", school=a, also=())
    h = bearer(await token_for(client, "sa@example.test"))
    assert (await client.get(f"/api/schools/{a.id}", headers=h)).json()["arabic_enabled"] is False
    await client.patch(f"/api/schools/{a.id}/settings", headers=h, json={"arabic_enabled": True})
    async with AsyncSessionLocal() as s:
        assert (await s.get(School, a.id)).arabic_enabled is True and (await s.get(School, b.id)).arabic_enabled is False


async def test_logo_upload_png_and_webp_with_limits_and_safe_serving(client):
    school = await make_school("Pics")
    await make_user("school_admin", email="sa@example.test", school=school)
    await make_user("student", email="st@example.test", school=school)
    h = bearer(await token_for(client, "sa@example.test"))
    url = f"/api/schools/{school.id}/assets/logo"
    ok = await client.put(url, headers={**h, "Content-Type": "application/octet-stream"}, content=png(64, 64))
    assert ok.status_code == 200 and ok.json()["assets"] == ["logo"]
    got = await client.get(url, headers=bearer(await token_for(client, "st@example.test")))  # any member may see it
    assert got.status_code == 200 and got.headers["content-type"] == "image/png" and got.content == png(64, 64)
    assert got.headers["x-content-type-options"] == "nosniff" and "default-src 'none'" in got.headers["content-security-policy"]
    assert (await client.put(url, headers=h, content=webp_lossless(100, 40))).status_code == 200  # replaces
    assert (await client.get(url, headers=h)).headers["content-type"] == "image/webp"
    # Refused: SVG, JPEG, a script, wrong shapes and sizes.
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    for data, why in ((svg, "svg"), (b"\xff\xd8\xff\xe0" + b"0" * 100, "jpeg"), (b"<script>x</script>", "html"), (b"", "empty"),
                      (png(16, 16), "small"), (png(2000, 40), "wide"), (png(1025, 1025), "too big"), (png(1000, 50), "thin")):
        r = await client.put(url, headers=h, content=data)
        assert r.status_code == 422, why
    assert (await client.put(url, headers=h, content=b"\x00" * (600 * 1024))).status_code in (413, 422)
    assert (await client.put(f"/api/schools/{school.id}/assets/avatar", headers=h, content=png(64, 64))).status_code == 404
    assert (await client.delete(url, headers=h)).json()["assets"] == []
    assert (await client.get(url, headers=h)).status_code == 404


async def test_favicon_must_be_square_and_sign_in_image_has_its_own_limits(client):
    school = await make_school("Pics2")
    await make_user("school_admin", email="sa@example.test", school=school)
    h = bearer(await token_for(client, "sa@example.test"))
    base = f"/api/schools/{school.id}/assets"
    assert (await client.put(f"{base}/favicon", headers=h, content=png(32, 32))).status_code == 200
    assert (await client.put(f"{base}/favicon", headers=h, content=png(32, 48))).status_code == 422
    assert (await client.put(f"{base}/sign_in_image", headers=h, content=png(800, 600))).status_code == 200
    assert (await client.put(f"{base}/sign_in_image", headers=h, content=png(100, 100))).status_code == 422
    assert sorted((await client.get(f"/api/schools/{school.id}", headers=h)).json()["assets"]) == ["favicon", "sign_in_image"]


async def test_only_a_school_admin_uploads(client):
    school = await make_school("Pics3")
    await make_user("coordinator", email="c@example.test", school=school)
    hc = bearer(await token_for(client, "c@example.test"))
    assert (await client.put(f"/api/schools/{school.id}/assets/logo", headers=hc, content=png(64, 64))).status_code == 403


async def test_reserved_names_get_a_clear_message_and_slugs_are_saved_lowercase(client):
    h = await as_owner(client)
    r = await client.post("/api/admin/schools", headers=h, json={"name": "X", "slug": "WWW"})
    assert r.status_code == 422 and "reserved" in r.text
    assert "reserved" not in (await client.post("/api/admin/schools", headers=h, json={"name": "X", "slug": "a" * 64})).text
    ok = await client.post("/api/admin/schools", headers=h, json={"name": "Y", "slug": "My-School9"})
    assert ok.json()["slug"] == "my-school9"
    assert (await client.post("/api/admin/schools", headers=h, json={"name": "Z", "slug": "a"})).status_code == 201  # 1 character is allowed


async def test_the_database_itself_refuses_bad_slugs_roles_and_oversized_images():
    """The CHECKs of migration 0002, bypassing the app."""
    import pytest
    from sqlalchemy.exc import IntegrityError

    from app.models import MembershipEvent, SchoolAsset
    school = await make_school("Checks")
    cases = [School(name="Bad", slug="Has_Caps"), School(name="Bad2", slug="-lead"), School(name="Bad3", slug="a" * 64),
             MembershipEvent(school_id=school.id, role="owner", action="added"),
             SchoolAsset(school_id=school.id, kind="logo", content_type="image/png", data=b"\x00" * (2 * 1024 * 1024 + 1), width=64, height=64)]
    for bad in cases:
        async with AsyncSessionLocal() as s:
            s.add(bad)
            with pytest.raises(IntegrityError):
                await s.commit()


async def test_a_school_with_memberships_cannot_be_deleted_but_one_without_can():
    """No Delete school in the app; and even a hand-written DELETE is refused while people hold roles in it (RESTRICT).
    The images go with the school (CASCADE); the audit rows stay (SET NULL)."""
    import pytest
    from sqlalchemy import delete, select
    from sqlalchemy.exc import IntegrityError

    from app.models import Membership, MembershipEvent, SchoolAsset
    school = await make_school("Held")
    await make_user("teacher", email="held@example.test", school=school)
    async with AsyncSessionLocal() as s:
        with pytest.raises(IntegrityError):
            await s.execute(delete(School).where(School.id == school.id))
            await s.commit()
    async with AsyncSessionLocal() as s:
        assert await s.get(School, school.id) is not None
        assert (await s.execute(select(Membership).where(Membership.school_id == school.id))).first() is not None
    empty = await make_school("Empty")
    async with AsyncSessionLocal() as s:
        s.add(SchoolAsset(school_id=empty.id, kind="logo", content_type="image/png", data=b"\x00" * 10, width=64, height=64))
        s.add(MembershipEvent(school_id=empty.id, role="teacher", action="added"))
        await s.commit()
        await s.execute(delete(School).where(School.id == empty.id))
        await s.commit()
    async with AsyncSessionLocal() as s:
        assert (await s.execute(select(SchoolAsset).where(SchoolAsset.school_id == empty.id))).first() is None
        ev = (await s.execute(select(MembershipEvent).where(MembershipEvent.school_id.is_(None)))).scalars().all()
        assert len(ev) == 1 and ev[0].role == "teacher"
