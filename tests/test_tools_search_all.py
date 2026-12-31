from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

import httpx2
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from groupme_mcp_server.server import mcp
from groupme_mcp_server.tools.search_all import search_all_conversations

if TYPE_CHECKING:
    from collections.abc import Callable

    TransportInstaller = Callable[..., list[httpx2.Request]]
    History = list[dict[str, Any]] | int

NOW = int(time.time())
TRIP = {"kind": "group", "group_id": "1"}
FOOD = {"kind": "topic", "parent_group_id": "1", "topic_id": "11"}
WORK = {"kind": "group", "group_id": "2"}
ADA = {"kind": "direct", "other_user_id": "7"}


def raw_message(message_id: str, text: str, *, age: int = 60, name: str = "Ada") -> dict[str, Any]:
    return {
        "id": message_id,
        "sender_id": "22",
        "name": name,
        "text": text,
        "created_at": NOW - age,
        "favorited_by": [],
        "attachments": [],
    }


def account(
    histories: dict[str, History], *, topics: History | None = None
) -> Callable[[httpx2.Request], httpx2.Response]:
    """Serve a fixed account whose histories are keyed by group, topic, or user id.

    The account holds group 1 "Trip" (with topic 11 "Food"), group 2 "Work",
    and a direct chat with user 7 "Ada", most recently active first in the
    order Food, Trip, Ada, Work. An int in place of data is an HTTP status.
    """
    groups = [
        {"id": "1", "name": "Trip", "updated_at": NOW - 200, "children_count": 1},
        {"id": "2", "name": "Work", "updated_at": NOW - 400},
    ]
    food = {
        "id": "11",
        "parent_id": "1",
        "topic": "Food",
        "type": "private",
        "updated_at": NOW - 100,
    }
    chats = [{"other_user": {"id": "7", "name": "Ada"}, "updated_at": NOW - 300}]

    def reply(data: object) -> httpx2.Response:
        if isinstance(data, int):
            return httpx2.Response(data, json={"meta": {"code": data, "errors": ["nope"]}})
        return httpx2.Response(200, json={"response": data, "meta": {"code": 200}})

    def history(key: str, request: httpx2.Request, field: str) -> httpx2.Response:
        messages = histories.get(key, [])
        if isinstance(messages, int):
            return reply(messages)
        before = request.url.params.get("before_id")
        start = 0 if before is None else [m["id"] for m in messages].index(before) + 1
        size = int(request.url.params.get("limit", "20"))
        page = messages[start : start + size]
        return reply({field: page}) if page else httpx2.Response(304)

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path.removeprefix("/v3")
        if path == "/groups":
            return reply(groups)
        if path == "/chats":
            return reply(chats)
        if path == "/groups/1/subgroups":
            return reply([food] if topics is None else topics)
        if path == "/direct_messages":
            return history(request.url.params["other_user_id"], request, "direct_messages")
        return history(path.split("/")[2], request, "messages")

    return handler


async def search(**arguments: object) -> dict[str, Any]:
    async with Client(mcp) as client:
        result = await client.call_tool("search_all_conversations", arguments)
    assert result.structured_content is not None
    return result.structured_content


async def test_groups_matches_by_conversation_and_covers_topics_and_dms(
    groupme_transport: TransportInstaller,
) -> None:
    requests = groupme_transport(
        account(
            {
                "1": [raw_message("t1", "hello")],
                "11": [raw_message("f1", "Retreat menu"), raw_message("f2", "other")],
                "7": [raw_message("d1", "the RETREAT date?")],
                "2": [raw_message("w1", "budget")],
            }
        )
    )
    page = await search(query="retreat")
    assert [(r["name"], r["conversation"]) for r in page["results"]] == [
        ("Trip / Food", FOOD),
        ("Ada", ADA),
    ]
    assert [m["id"] for r in page["results"] for m in r["matches"]] == ["f1", "d1"]
    assert page["total_matches"] == 2
    assert page["messages_scanned"] == 5
    assert [s["name"] for s in page["searched"]] == ["Trip / Food", "Trip", "Ada", "Work"]
    assert page["complete"] is True
    assert page["note"] is None
    assert {r.method for r in requests} == {"GET"}
    listing = next(r for r in requests if r.url.path == "/v3/groups")
    assert listing.url.params["omit"] == "memberships"


async def test_no_match_is_trustworthy_only_when_everything_was_read(
    groupme_transport: TransportInstaller,
) -> None:
    groupme_transport(account({"1": [raw_message(f"t{i}", "hi") for i in range(5)]}))
    full = await search(query="retreat")
    assert full["complete"] is True
    assert "entire history" in full["note"]
    shallow = await search(query="retreat", max_messages_per_conversation=3)
    assert shallow["complete"] is False
    assert shallow["messages_scanned"] == 3
    assert "NOT searched in 1 of 4 conversation(s)" in shallow["note"]


async def test_max_conversations_keeps_the_most_recent_and_reports_the_rest(
    groupme_transport: TransportInstaller,
) -> None:
    requests = groupme_transport(account({"2": [raw_message("w1", "retreat")]}))
    page = await search(query="retreat", max_conversations=2)
    assert [s["name"] for s in page["searched"]] == ["Trip / Food", "Trip"]
    assert page["conversations_not_searched"] == 2
    assert page["complete"] is False
    assert "2 less recently active conversation(s) were NOT searched" in page["note"]
    assert not any("/groups/2/" in r.url.path for r in requests)


async def test_named_conversations_are_searched_exactly(
    groupme_transport: TransportInstaller,
) -> None:
    requests = groupme_transport(
        account({"11": [raw_message("f1", "retreat")], "2": [raw_message("w1", "retreat")]})
    )
    page = await search(query="retreat", conversations=[WORK, FOOD, WORK], max_conversations=1)
    assert [s["name"] for s in page["searched"]] == ["Work", "Trip / Food"]
    assert page["total_matches"] == 2
    assert page["conversations_not_searched"] == 0
    assert page["complete"] is True
    read = [r.url.path for r in requests if "messages" in r.url.path]
    assert sorted(read) == ["/v3/groups/11/messages", "/v3/groups/2/messages"]


async def test_naming_no_topic_skips_the_topic_lookup(
    groupme_transport: TransportInstaller,
) -> None:
    requests = groupme_transport(account({}))
    await search(query="retreat", conversations=[TRIP])
    assert not any("subgroups" in r.url.path for r in requests)


async def test_sender_only_search_and_match_limit(groupme_transport: TransportInstaller) -> None:
    messages = [raw_message(f"t{i}", "hi", name="Ada" if i % 2 else "Bob") for i in range(9)]
    groupme_transport(account({"1": messages}))
    page = await search(query="", sender_name="ada", limit_per_conversation=2)
    (result,) = page["results"]
    assert [m["id"] for m in result["matches"]] == ["t1", "t3"]
    assert result["more_may_exist"] is True
    assert page["complete"] is False


async def test_one_failing_conversation_does_not_sink_the_rest(
    groupme_transport: TransportInstaller,
) -> None:
    groupme_transport(account({"1": 500, "2": [raw_message("w1", "retreat")]}))
    page = await search(query="retreat")
    assert page["total_matches"] == 1
    errors = {s["name"]: s["error"] for s in page["searched"] if s["error"]}
    assert list(errors) == ["Trip"]
    assert "HTTP 500" in errors["Trip"]
    assert page["complete"] is False
    assert "cut short in: Trip." in page["note"]


async def test_a_failure_part_way_keeps_what_was_already_found(
    groupme_transport: TransportInstaller,
) -> None:
    messages = [raw_message(f"d{i}", "retreat" if i == 0 else "hi") for i in range(20)]
    working = account({"7": messages})

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.params.get("before_id") == "d19":
            return httpx2.Response(500, json={"meta": {"code": 500, "errors": ["nope"]}})
        return working(request)

    groupme_transport(handler)
    page = await search(query="retreat", conversations=[ADA])
    assert page["total_matches"] == 1
    (searched,) = page["searched"]
    assert searched["messages_scanned"] == 20
    assert "HTTP 500" in searched["error"]


async def test_rate_limiting_stops_the_searches_not_yet_started(
    groupme_transport: TransportInstaller, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("groupme_mcp_server.tools.search_all._CONCURRENCY", 1)
    requests = groupme_transport(account({"11": [raw_message("f1", "retreat")], "1": 429}))
    page = await search(query="retreat")
    assert page["total_matches"] == 1
    errors = [s["error"] for s in page["searched"]]
    assert errors == [
        None,
        "GroupMe rate limit exceeded",
        "Not searched: GroupMe rate limit.",
        "Not searched: GroupMe rate limit.",
    ]
    assert not any(r.url.path == "/v3/direct_messages" for r in requests)


async def test_a_rejected_token_fails_the_whole_call(
    groupme_transport: TransportInstaller,
) -> None:
    groupme_transport(account({"1": 401}))
    with pytest.raises(ToolError, match="GROUPME_ACCESS_TOKEN"):
        await search(query="retreat")


async def test_unlistable_topics_are_reported(groupme_transport: TransportInstaller) -> None:
    groupme_transport(account({}, topics=500))
    page = await search(query="retreat")
    assert [s["name"] for s in page["searched"]] == ["Trip", "Ada", "Work"]
    assert page["complete"] is False
    assert "Topics could not be listed, so were NOT searched, for: Trip." in page["note"]


async def test_detailed_adds_ids_to_matches(groupme_transport: TransportInstaller) -> None:
    groupme_transport(account({"2": [raw_message("w1", "retreat")]}))
    concise = await search(query="retreat")
    detailed = await search(query="retreat", response_format="detailed")
    assert concise["results"][0]["matches"][0]["sender_id"] is None
    assert detailed["results"][0]["matches"][0]["sender_id"] == "22"


async def test_empty_filters_fail_before_any_request(
    groupme_transport: TransportInstaller,
) -> None:
    requests = groupme_transport(account({}))
    with pytest.raises(ToolError, match=r"query is empty.*search_all_conversations\(query="):
        await search(query="  ")
    assert requests == []


async def test_reports_progress_per_conversation(groupme_transport: TransportInstaller) -> None:
    groupme_transport(account({}))
    seen: list[tuple[float, float | None]] = []

    async def on_progress(progress: float, total: float | None, _message: str | None) -> None:
        seen.append((progress, total))

    async with Client(mcp) as client:
        await client.call_tool(
            "search_all_conversations", {"query": "x"}, progress_handler=on_progress
        )
    assert seen == [(1, 4), (2, 4), (3, 4), (4, 4)]


async def test_works_without_a_request_context(groupme_transport: TransportInstaller) -> None:
    groupme_transport(account({}))
    page = await search_all_conversations(query="x")
    assert len(page.searched) == 4


async def test_logs_counts_but_never_content(
    groupme_transport: TransportInstaller, caplog: pytest.LogCaptureFixture
) -> None:
    groupme_transport(account({"2": [raw_message("w1", "secret retreat")]}))
    with caplog.at_level("INFO", logger="groupme_mcp_server"):
        await search(query="retreat")
    assert "Searched 4 conversation(s): 1 match(es)" in caplog.text
    assert "retreat" not in caplog.text
    assert "Work" not in caplog.text
