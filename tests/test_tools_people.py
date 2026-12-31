from __future__ import annotations

from typing import TYPE_CHECKING, Any

import httpx2
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from groupme_mcp_server.server import mcp
from groupme_mcp_server.tools import common

if TYPE_CHECKING:
    from collections.abc import Callable

    TransportInstaller = Callable[..., list[httpx2.Request]]

MY_ID = "1"


def raw_group(group_id: str, members: dict[str, str]) -> dict[str, Any]:
    return {
        "id": group_id,
        "name": f"Group {group_id}",
        "members": [{"user_id": uid, "nickname": nick} for uid, nick in members.items()],
    }


def raw_chat(user_id: str, name: str) -> dict[str, Any]:
    return {"other_user": {"id": user_id, "name": name}}


def account(
    groups: list[dict[str, Any]], chats: list[dict[str, Any]]
) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        page = int(request.url.params.get("page", "1"))
        window = slice((page - 1) * 50, page * 50)
        data: object
        if request.url.path == "/v3/users/me":
            data = {"id": MY_ID, "name": "Me Myself"}
        elif request.url.path == "/v3/groups":
            data = groups[window]
        else:
            assert request.url.path == "/v3/chats"
            data = chats[window]
        return httpx2.Response(200, json={"response": data, "meta": {"code": 200}})

    return handler


async def find(**arguments: object) -> dict[str, Any]:
    async with Client(mcp) as client:
        result = await client.call_tool("find_person", arguments)
    assert result.structured_content is not None
    return result.structured_content


async def test_finds_someone_never_messaged_through_a_shared_group(
    groupme_transport: TransportInstaller,
) -> None:
    requests = groupme_transport(
        account([raw_group("g1", {MY_ID: "Me", "8": "Alex Kim"})], [raw_chat("7", "Ada")])
    )
    page = await find(name="alex")
    assert page["people"] == [
        {
            "user_id": "8",
            "name": "Alex Kim",
            "other_names": [],
            "is_you": False,
            "has_direct_chat": False,
            "shared_group_count": 1,
            "shared_groups": [{"name": "Group g1", "group_id": None, "nickname": None}],
        }
    ]
    assert page["total_matches"] == 1
    assert page["direct_chats_checked"] == 1
    assert page["groups_checked"] == 1
    assert page["note"] is None
    assert {r.method for r in requests} == {"GET"}
    # Member lists are the point: the group listing must not omit them.
    assert all("omit" not in r.url.params for r in requests)


async def test_detailed_lists_every_group_with_ids_and_nicknames(
    groupme_transport: TransportInstaller,
) -> None:
    groups = [raw_group(f"g{i}", {"7": f"Ada {i}"}) for i in range(6)]
    groupme_transport(account(groups, [raw_chat("7", "Ada Lovelace")]))
    (concise,) = (await find(name="ada"))["people"]
    assert concise["name"] == "Ada Lovelace"
    assert concise["has_direct_chat"] is True
    assert concise["other_names"] == [f"Ada {i}" for i in range(6)]
    assert concise["shared_group_count"] == 6
    assert len(concise["shared_groups"]) == 5
    (detailed,) = (await find(name="ada", response_format="detailed"))["people"]
    assert len(detailed["shared_groups"]) == 6
    assert detailed["shared_groups"][5] == {
        "name": "Group g5",
        "group_id": "g5",
        "nickname": "Ada 5",
    }


async def test_marks_the_users_own_entry(groupme_transport: TransportInstaller) -> None:
    groupme_transport(account([raw_group("g1", {MY_ID: "Alex Me", "8": "Alex Kim"})], []))
    page = await find(name="alex")
    assert {p["user_id"]: p["is_you"] for p in page["people"]} == {MY_ID: True, "8": False}


async def test_reports_matches_beyond_the_limit(groupme_transport: TransportInstaller) -> None:
    groupme_transport(account([raw_group("g1", {str(i): f"Alex {i}" for i in range(3)})], []))
    page = await find(name="alex", limit=2)
    assert len(page["people"]) == 2
    assert page["total_matches"] == 3
    assert "Showing 2 of 3 matches" in page["note"]


async def test_no_match_explains_where_it_looked(groupme_transport: TransportInstaller) -> None:
    groupme_transport(account([raw_group("g1", {"8": "Bob"})], []))
    page = await find(name="alex")
    assert page["people"] == []
    assert page["total_matches"] == 0
    assert "Nobody matched" in page["note"]


async def test_names_groups_whose_member_list_is_missing(
    groupme_transport: TransportInstaller,
) -> None:
    groupme_transport(account([{"id": "g1", "name": "Hidden"}], [raw_chat("7", "Ada")]))
    page = await find(name="ada")
    assert page["note"] == "GroupMe returned no member list for: Hidden."


async def test_reads_every_page_of_both_listings(groupme_transport: TransportInstaller) -> None:
    groups = [raw_group(f"g{i}", {"8": "Bob"}) for i in range(50)]
    groups.append(raw_group("last", {"9": "Alex Group"}))
    chats = [raw_chat(f"c{i}", "Bob") for i in range(50)] + [raw_chat("10", "Alex Chat")]
    groupme_transport(account(groups, chats))
    page = await find(name="alex")
    assert [p["user_id"] for p in page["people"]] == ["10", "9"]
    assert page["groups_checked"] == 51
    assert page["direct_chats_checked"] == 51


async def test_says_so_when_a_listing_hits_the_safety_cap(
    groupme_transport: TransportInstaller, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(common, "LISTING_CAP", 1)
    groupme_transport(account([], [raw_chat("7", "Ada")]))
    page = await find(name="ada")
    assert page["note"] == "Only the first 1 chats and groups were checked."


async def test_blank_name_fails_before_any_request(groupme_transport: TransportInstaller) -> None:
    requests = groupme_transport(account([], []))
    with pytest.raises(ToolError, match=r"name is empty.*find_person\(name="):
        await find(name="  ")
    assert requests == []


async def test_logs_counts_but_never_names(
    groupme_transport: TransportInstaller, caplog: pytest.LogCaptureFixture
) -> None:
    groupme_transport(account([raw_group("g1", {"8": "Alex Kim"})], []))
    with caplog.at_level("INFO", logger="groupme_mcp_server"):
        await find(name="alex")
    assert "Found 1 matching people" in caplog.text
    assert "alex" not in caplog.text.lower()
