from __future__ import annotations

from datetime import UTC, datetime, timedelta

from groupme_mcp_server.models import (
    DirectChat,
    DirectRef,
    Group,
    GroupId,
    GroupRef,
    Message,
    Topic,
    TopicRef,
)
from groupme_mcp_server.rendering import all_search_note, build_all_search_page
from groupme_mcp_server.search import SearchScan
from groupme_mcp_server.search_all import (
    ConversationScan,
    SearchTarget,
    named_targets,
    search_targets,
)

NOW = datetime(2026, 12, 31, 12, 0, 0, tzinfo=UTC)


def ago(minutes: int) -> datetime:
    return NOW - timedelta(minutes=minutes)


def conversation_scan(
    name: str = "Trip",
    *,
    matches: int = 0,
    oldest_reached: bool = True,
    error: str | None = None,
) -> ConversationScan:
    message = Message(
        id="m1",
        sender_id="22",
        sender_name="Ada",
        text="retreat",
        created_at=ago(5),
        favorited_by_count=0,
    )
    return ConversationScan(
        target=SearchTarget(ref=GroupRef(group_id="1"), name=name),
        scan=SearchScan(
            matches=(message,) * matches,
            scanned=10,
            oldest_reached=oldest_reached,
            last_scanned_at=ago(120),
        ),
        error=error,
    )


def test_targets_interleave_groups_topics_and_chats_by_recency() -> None:
    targets = search_targets(
        [
            Group(id="1", name="Trip", updated_at=ago(30)),
            Group(id="2", name="Silent"),
        ],
        [DirectChat(other_user_id="7", other_user_name="Ada", updated_at=ago(20))],
        {
            GroupId("1"): [
                Topic(id="11", parent_id="1", name="Food", type="private", updated_at=ago(10))
            ]
        },
    )
    assert [t.name for t in targets] == ["Trip / Food", "Ada", "Trip", "Silent"]
    assert [t.ref for t in targets] == [
        TopicRef(parent_group_id="1", topic_id="11"),
        DirectRef(other_user_id="7"),
        GroupRef(group_id="1"),
        GroupRef(group_id="2"),
    ]


def test_named_targets_keep_the_callers_order_and_drop_repeats() -> None:
    known = [SearchTarget(ref=GroupRef(group_id="1"), name="Trip")]
    targets = named_targets(
        [
            DirectRef(other_user_id="7"),
            GroupRef(group_id="1"),
            DirectRef(other_user_id="7"),
            GroupRef(group_id="9"),
            TopicRef(parent_group_id="1", topic_id="11"),
        ],
        known,
    )
    assert [t.name for t in targets] == ["user 7", "Trip", "group 9", "topic 11"]


def test_note_is_silent_only_when_everything_was_covered() -> None:
    assert (
        all_search_note([conversation_scan(matches=1)], not_searched=0, failed_topic_groups=[])
        is None
    )


def test_note_for_a_trustworthy_no_match() -> None:
    note = all_search_note([conversation_scan()], not_searched=0, failed_topic_groups=[])
    assert note == "No messages matched; the entire history of every conversation was searched."


def test_note_reports_every_gap() -> None:
    note = all_search_note(
        [
            conversation_scan("A", oldest_reached=False),
            conversation_scan("B", oldest_reached=False, error="boom"),
            conversation_scan("C"),
        ],
        not_searched=4,
        failed_topic_groups=["D"],
    )
    assert note is not None
    assert note.startswith("No messages matched in the history searched.")
    assert "NOT searched in 1 of 3 conversation(s)" in note
    assert "4 less recently active conversation(s) were NOT searched" in note
    assert "cut short in: B." in note
    assert "Topics could not be listed, so were NOT searched, for: D." in note


def test_page_groups_matches_and_accounts_for_every_conversation() -> None:
    page = build_all_search_page(
        [conversation_scan("A", matches=2, oldest_reached=False), conversation_scan("B")],
        not_searched=0,
        failed_topic_groups=[],
        now=NOW,
        detailed=False,
    )
    (result,) = page.results
    assert result.name == "A"
    assert len(result.matches) == 2
    assert result.more_may_exist is True
    assert page.total_matches == 2
    assert page.messages_scanned == 20
    assert [(s.name, s.searched_back_to) for s in page.searched] == [
        ("A", "2h ago"),
        ("B", "2h ago"),
    ]
    assert page.complete is False


def test_page_is_complete_only_without_any_gap() -> None:
    def complete(
        scan: ConversationScan, *, not_searched: int = 0, failed: tuple[str, ...] = ()
    ) -> bool:
        return build_all_search_page(
            [scan],
            not_searched=not_searched,
            failed_topic_groups=failed,
            now=NOW,
            detailed=False,
        ).complete

    assert complete(conversation_scan())
    assert not complete(conversation_scan(), not_searched=1)
    assert not complete(conversation_scan(), failed=("D",))
    assert not complete(conversation_scan(oldest_reached=False))
    assert not complete(conversation_scan(error="boom"))
