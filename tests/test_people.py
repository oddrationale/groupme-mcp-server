from __future__ import annotations

import pytest

from groupme_mcp_server.models import DirectChat, Group, Member
from groupme_mcp_server.people import (
    GroupMembership,
    Person,
    collect_people,
    find_people,
    name_matches,
    query_words,
)


def chat(user_id: str, name: str) -> DirectChat:
    return DirectChat(other_user_id=user_id, other_user_name=name)


def group(group_id: str, members: dict[str, str] | None) -> Group:
    return Group(
        id=group_id,
        name=f"Group {group_id}",
        members=None
        if members is None
        else tuple(Member(user_id=uid, nickname=nick) for uid, nick in members.items()),
    )


def ids(people: list[Person]) -> list[str]:
    return [str(person.user_id) for person in people]


def test_query_words_folds_case_and_whitespace() -> None:
    assert query_words("  Ada   LOVELACE ") == ("ada", "lovelace")


@pytest.mark.parametrize("query", ["", "   ", "\n\t"])
def test_query_words_rejects_a_blank_name(query: str) -> None:
    with pytest.raises(ValueError, match="name is empty"):
        query_words(query)


@pytest.mark.parametrize(
    ("name", "query", "expected"),
    [
        ("Ada Lovelace", "ada", True),
        ("Ada Lovelace", "lovelace ada", True),
        ("Ada Lovelace", "love", True),
        ("Ada Lovelace", "ada byron", False),
        ("Jörg STRASSE", "straße", True),
        ("", "ada", False),
    ],
)
def test_name_matches(name: str, query: str, *, expected: bool) -> None:
    assert name_matches(name, query_words(query)) is expected


def test_collect_people_merges_one_person_across_chats_and_groups() -> None:
    people = collect_people(
        [chat("7", "Ada Lovelace")],
        [group("g1", {"7": "Ada", "8": "Bob"}), group("g2", {"7": "Countess"})],
    )
    assert ids(people) == ["7", "8"]
    ada, bob = people
    assert ada.direct_name == "Ada Lovelace"
    assert ada.memberships == (
        GroupMembership(group_id="g1", group_name="Group g1", nickname="Ada"),
        GroupMembership(group_id="g2", group_name="Group g2", nickname="Countess"),
    )
    assert ada.names() == ("Ada Lovelace", "Ada", "Countess")
    assert bob.direct_name is None


def test_collect_people_tolerates_a_group_without_a_member_list() -> None:
    assert collect_people([], [group("g1", None)]) == []


def test_names_drops_repeats() -> None:
    (person,) = collect_people([chat("7", "Ada")], [group("g1", {"7": "Ada"})])
    assert person.names() == ("Ada",)


def test_find_people_matches_any_nickname() -> None:
    people = collect_people([chat("7", "Ada")], [group("g1", {"7": "Countess", "8": "Bob"})])
    assert ids(find_people(people, "countess")) == ["7"]


def test_find_people_does_not_combine_words_from_different_names() -> None:
    people = collect_people([], [group("g1", {"7": "Ada"}), group("g2", {"7": "Bob"})])
    assert find_people(people, "ada bob") == []


def test_find_people_ranks_exact_then_direct_chat_then_shared_groups_then_name() -> None:
    people = collect_people(
        [chat("dm", "Alexandra")],
        [
            group("g1", {"zoe": "Alex Zoe", "amy": "Alex Amy", "two": "Alex Two", "exact": "ALEX"}),
            group("g2", {"two": "Alex Two"}),
        ],
    )
    assert ids(find_people(people, "alex")) == ["exact", "dm", "two", "amy", "zoe"]


def test_find_people_rejects_a_blank_name() -> None:
    with pytest.raises(ValueError, match="name is empty"):
        find_people([], " ")
