"""Pure lookup logic for the ``find_person`` tool.

GroupMe has no people search, so a name is resolved against the two places the
account already sees people: its direct-message chats and its groups' member
lists. This module is part of the functional core: the tool fetches both
listings and [`find_people`][groupme_mcp_server.people.find_people] merges them
into one ranked entry per person. Nothing here performs IO.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from groupme_mcp_server.models import GroupId, GroupMeModel, UserId

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from groupme_mcp_server.models import DirectChat, Group


class GroupMembership(GroupMeModel):
    """One group a person belongs to, with the nickname they use there."""

    group_id: GroupId
    group_name: str
    nickname: str


class Person(GroupMeModel):
    """Everything the account's listings say about one GroupMe user.

    GroupMe nicknames are per group, so one person can go by several names.
    ``direct_name`` is their name in an existing direct-message chat, or
    ``None`` when there is no such chat yet.
    """

    user_id: UserId
    direct_name: str | None = None
    memberships: tuple[GroupMembership, ...] = ()

    def names(self) -> tuple[str, ...]:
        """List the distinct names this person goes by, direct-chat name first."""
        names = [] if self.direct_name is None else [self.direct_name]
        names.extend(membership.nickname for membership in self.memberships)
        return tuple(dict.fromkeys(names))


def query_words(query: str) -> tuple[str, ...]:
    """Split a name query into the case-folded words that must all match.

    Args:
        query: The name as the caller typed it.

    Returns:
        The query's words.

    Raises:
        ValueError: If the query is blank, which would match everyone.
    """
    words = tuple(query.casefold().split())
    if not words:
        msg = "name is empty; provide the name (or part of it) to look for"
        raise ValueError(msg)
    return words


def name_matches(name: str, words: Sequence[str]) -> bool:
    """Decide whether one name contains every query word, in any order.

    Args:
        name: A display name or group nickname.
        words: Case-folded words from
            [`query_words`][groupme_mcp_server.people.query_words].

    Returns:
        True when each word appears somewhere in the name.
    """
    folded = name.casefold()
    return all(word in folded for word in words)


def collect_people(chats: Iterable[DirectChat], groups: Iterable[Group]) -> list[Person]:
    """Merge direct chats and member lists into one entry per user id.

    Args:
        chats: The account's direct-message chats.
        groups: The account's groups, with their member lists.

    Returns:
        Everyone found, in first-seen order.
    """
    direct_names = {chat.other_user_id: chat.other_user_name for chat in chats}
    memberships: dict[UserId, list[GroupMembership]] = {user_id: [] for user_id in direct_names}
    for group in groups:
        for member in group.members or ():
            memberships.setdefault(member.user_id, []).append(
                GroupMembership(group_id=group.id, group_name=group.name, nickname=member.nickname)
            )
    return [
        Person(user_id=user_id, direct_name=direct_names.get(user_id), memberships=tuple(found))
        for user_id, found in memberships.items()
    ]


def find_people(people: Iterable[Person], query: str) -> list[Person]:
    """Pick the people a name could refer to, likeliest first.

    A person matches when any single name they go by contains every word of
    the query. Exact names rank first, then people with an existing direct
    chat, then those who share the most groups.

    Args:
        people: The candidates, one entry per user.
        query: The name to look for.

    Returns:
        The matching people, best match first.

    Raises:
        ValueError: If the query is blank.
    """
    words = query_words(query)
    exact = " ".join(words)

    def rank(person: Person) -> tuple[bool, bool, int, str]:
        folded = [" ".join(name.casefold().split()) for name in person.names()]
        return (
            exact not in folded,
            person.direct_name is None,
            -len(person.memberships),
            folded[0],
        )

    matches = [p for p in people if any(name_matches(name, words) for name in p.names())]
    return sorted(matches, key=rank)
