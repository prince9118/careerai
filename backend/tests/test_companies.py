from typing import Any

import httpx

from tests.conftest import (
    API,
    Actors,
    ClientFactory,
    create_company,
    invite_and_join,
    last_token,
    register,
)


async def test_create_company_makes_caller_admin(client: httpx.AsyncClient) -> None:
    await register(client, "company_member")
    company = await create_company(client, "Acme Corp")
    assert company["slug"] == "acme-corp"
    me = (await client.get(f"{API}/auth/me")).json()
    assert me["company"] == {
        "id": company["id"],
        "name": "Acme Corp",
        "slug": "acme-corp",
        "role": "admin",
    }
    assert (await client.get(f"{API}/onboarding/state")).json()["next_step"] is None


async def test_slug_is_unique(make_client: ClientFactory) -> None:
    slugs = []
    for _ in range(3):
        c = await make_client()
        await register(c, "company_member")
        slugs.append((await create_company(c, "Acme"))["slug"])
    assert slugs == ["acme", "acme-2", "acme-3"]


async def test_cannot_create_second_company(client: httpx.AsyncClient) -> None:
    await register(client, "company_member")
    await create_company(client, "First")
    r = await client.post(f"{API}/companies", json={"name": "Second"})
    assert r.status_code == 409 and r.json()["code"] == "already_in_company"


async def test_candidate_cannot_create_company(client: httpx.AsyncClient) -> None:
    await register(client, "candidate")
    r = await client.post(f"{API}/companies", json={"name": "Nope"})
    assert r.status_code == 403 and r.json()["code"] == "company_only"


async def test_public_company_profile(actors: Actors) -> None:
    r = await actors.anon.get(f"{API}/companies/{actors.company_a['slug']}")
    assert r.status_code == 200
    assert r.json()["name"] == "Company A"
    assert "id" not in r.json()


async def test_admin_updates_profile_recruiter_cannot(actors: Actors) -> None:
    r = await actors.admin_a.patch(
        f"{API}/company/profile",
        json={
            "description": "We build things",
            "hq_country": "us",
            "website": "https://a.example.com",
        },
    )
    assert r.status_code == 200
    assert r.json()["hq_country"] == "US"
    assert r.json()["website"] == "https://a.example.com/"

    r = await actors.recruiter_a.patch(f"{API}/company/profile", json={"description": "hijack"})
    assert r.status_code == 403
    # Recruiters can still read the profile.
    r = await actors.recruiter_a.get(f"{API}/company/profile")
    assert r.json()["description"] == "We build things"


async def test_invitation_flow(make_client: ClientFactory, outbox: list[Any]) -> None:
    admin = await make_client()
    await register(admin, "company_member", full_name="Alice")
    await create_company(admin, "Acme")

    invitee = await make_client()
    invitee_me = await register(invitee, "company_member", email="new.hire@example.com")
    r = await admin.post(f"{API}/company/invitations", json={"email": "New.Hire@example.com"})
    assert r.status_code == 201
    assert r.json()["email"] == "new.hire@example.com" and r.json()["role"] == "recruiter"
    assert outbox[-1].to == "new.hire@example.com"
    token = last_token(outbox, "/invite/")

    listed = (await admin.get(f"{API}/company/invitations")).json()
    assert [i["email"] for i in listed] == ["new.hire@example.com"]
    assert "token" not in listed[0] and "token_hash" not in listed[0]

    anon = await make_client()
    preview = await anon.get(f"{API}/invitations/{token}")
    assert preview.status_code == 200
    assert preview.json() == {
        "company_name": "Acme",
        "role": "recruiter",
        "email": "new.hire@example.com",
    }

    r = await invitee.post(f"{API}/invitations/{token}/accept")
    assert r.status_code == 200
    assert r.json()["company"]["role"] == "recruiter"

    members = (await admin.get(f"{API}/company/members")).json()
    assert {m["user_id"] for m in members} >= {invitee_me["id"]}
    # Token is single-use; the invitation is no longer pending.
    assert (await anon.get(f"{API}/invitations/{token}")).status_code == 404
    assert (await admin.get(f"{API}/company/invitations")).json() == []


async def test_invitation_email_must_match(make_client: ClientFactory, outbox: list[Any]) -> None:
    admin = await make_client()
    await register(admin, "company_member")
    await create_company(admin)
    await admin.post(f"{API}/company/invitations", json={"email": "intended@example.com"})
    token = last_token(outbox, "/invite/")

    other = await make_client()
    await register(other, "company_member", email="someone.else@example.com")
    r = await other.post(f"{API}/invitations/{token}/accept")
    assert r.status_code == 403 and r.json()["code"] == "invitation_email_mismatch"


async def test_candidate_cannot_accept_invitation(
    make_client: ClientFactory, outbox: list[Any]
) -> None:
    admin = await make_client()
    await register(admin, "company_member")
    await create_company(admin)
    cand = await make_client()
    cand_me = await register(cand, "candidate")
    await admin.post(f"{API}/company/invitations", json={"email": cand_me["email"]})
    r = await cand.post(f"{API}/invitations/{last_token(outbox, '/invite/')}/accept")
    assert r.status_code == 403 and r.json()["code"] == "company_only"


async def test_reinvite_replaces_previous_token(
    make_client: ClientFactory, outbox: list[Any]
) -> None:
    admin = await make_client()
    await register(admin, "company_member")
    await create_company(admin)
    await admin.post(f"{API}/company/invitations", json={"email": "x@example.com"})
    first = last_token(outbox, "/invite/")
    await admin.post(f"{API}/company/invitations", json={"email": "x@example.com", "role": "admin"})
    second = last_token(outbox, "/invite/")
    anon = await make_client()
    assert (await anon.get(f"{API}/invitations/{first}")).status_code == 404
    assert (await anon.get(f"{API}/invitations/{second}")).json()["role"] == "admin"


async def test_revoke_invitation(actors: Actors, outbox: list[Any]) -> None:
    r = await actors.admin_a.post(f"{API}/company/invitations", json={"email": "later@example.com"})
    token = last_token(outbox, "/invite/")
    assert (
        await actors.admin_a.delete(f"{API}/company/invitations/{r.json()['id']}")
    ).status_code == 204
    assert (await actors.anon.get(f"{API}/invitations/{token}")).status_code == 404


async def test_cannot_invite_existing_member(actors: Actors) -> None:
    r = await actors.admin_a.post(
        f"{API}/company/invitations", json={"email": actors.recruiter_a_me["email"]}
    )
    assert r.status_code == 409 and r.json()["code"] == "already_member"


async def test_role_change_and_last_admin_guard(actors: Actors) -> None:
    rid = actors.recruiter_a_me["id"]
    admin_id = (await actors.admin_a.get(f"{API}/auth/me")).json()["id"]

    # Only admin cannot be demoted or removed.
    r = await actors.admin_a.patch(f"{API}/company/members/{admin_id}", json={"role": "recruiter"})
    assert r.status_code == 409 and r.json()["code"] == "last_admin"
    r = await actors.admin_a.delete(f"{API}/company/members/{admin_id}")
    assert r.status_code == 409

    # Promote the recruiter; now the original admin may step down.
    r = await actors.admin_a.patch(f"{API}/company/members/{rid}", json={"role": "admin"})
    assert r.status_code == 200 and r.json()["role"] == "admin"
    # The promotion takes effect on the recruiter's very next request.
    assert (await actors.recruiter_a.get(f"{API}/company/audit-logs")).status_code == 200

    r = await actors.admin_a.patch(f"{API}/company/members/{admin_id}", json={"role": "recruiter"})
    assert r.status_code == 200
    assert (await actors.admin_a.get(f"{API}/company/audit-logs")).status_code == 403


async def test_removed_member_loses_access_immediately(actors: Actors, outbox: list[Any]) -> None:
    rid = actors.recruiter_a_me["id"]
    assert (await actors.recruiter_a.get(f"{API}/company/profile")).status_code == 200
    assert (await actors.admin_a.delete(f"{API}/company/members/{rid}")).status_code == 204

    r = await actors.recruiter_a.get(f"{API}/company/profile")
    assert r.status_code == 403 and r.json()["code"] == "no_company"
    assert (await actors.recruiter_a.get(f"{API}/auth/me")).json()["company"] is None

    # They can be re-invited and re-join.
    await actors.admin_a.post(
        f"{API}/company/invitations", json={"email": actors.recruiter_a_me["email"]}
    )
    r = await actors.recruiter_a.post(f"{API}/invitations/{last_token(outbox, '/invite/')}/accept")
    assert r.status_code == 200
    assert (await actors.recruiter_a.get(f"{API}/company/profile")).status_code == 200


async def test_member_of_one_company_cannot_join_another(actors: Actors, outbox: list[Any]) -> None:
    await actors.admin_b.post(
        f"{API}/company/invitations", json={"email": actors.recruiter_a_me["email"]}
    )
    r = await actors.recruiter_a.post(f"{API}/invitations/{last_token(outbox, '/invite/')}/accept")
    assert r.status_code == 409 and r.json()["code"] == "already_in_company"


async def test_audit_log_records_actions(actors: Actors) -> None:
    await actors.admin_a.patch(f"{API}/company/profile", json={"industry": "Fintech"})
    r = await actors.admin_a.get(f"{API}/company/audit-logs")
    assert r.status_code == 200
    actions = [e["action"] for e in r.json()["items"]]
    assert actions[0] == "company.updated"
    assert {"company.created", "member.invited", "member.joined"} <= set(actions)
    updated = r.json()["items"][0]
    assert updated["metadata"] == {"fields": ["industry"]}
    assert updated["actor"]["name"] == "Alice Admin"

    # Company B's log contains none of A's events.
    b_items = (await actors.admin_b.get(f"{API}/company/audit-logs")).json()["items"]
    assert all(e["action"] != "company.updated" for e in b_items)


async def test_audit_log_pagination_and_filter(actors: Actors) -> None:
    for i in range(5):
        await actors.admin_a.patch(f"{API}/company/profile", json={"description": f"v{i}"})
    page1 = (
        await actors.admin_a.get(
            f"{API}/company/audit-logs", params={"limit": 3, "action": "company.updated"}
        )
    ).json()
    assert len(page1["items"]) == 3 and page1["next_cursor"]
    page2 = (
        await actors.admin_a.get(
            f"{API}/company/audit-logs",
            params={"limit": 3, "action": "company.updated", "cursor": page1["next_cursor"]},
        )
    ).json()
    assert len(page2["items"]) == 2 and page2["next_cursor"] is None
    ids = [e["id"] for e in page1["items"] + page2["items"]]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == 5


async def test_second_company_admin_invites_in_their_own_tenant(
    actors: Actors, outbox: list[Any]
) -> None:
    joiner = await invite_and_join(actors.admin_b, actors.anon, outbox)
    assert joiner["company"]["id"] == actors.company_b["id"]
    members_a = (await actors.admin_a.get(f"{API}/company/members")).json()
    assert joiner["id"] not in {m["user_id"] for m in members_a}
