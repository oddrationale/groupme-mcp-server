"""Pure selection logic for the ``search_all_conversations`` tool.

This module is part of the functional core: it decides which conversations a
cross-conversation search covers and records how each one's scan ended. The
per-conversation matching and stopping rules are the ones ``search_messages``
uses, in [`groupme_mcp_server.search`][]. Nothing here performs IO.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from groupme_mcp_server.models import (
    ConversationRef,
    DirectRef,
    GroupMeModel,
    GroupRef,
    TopicRef,
)
from groupme_mcp_server.rendering import last_activity
from groupme_mcp_server.search import SearchScan

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from groupme_mcp_server.models import DirectChat, Group, GroupId, Topic


class SearchTarget(GroupMeModel):
    """One conversation to search, with a name a person would recognize."""

    ref: ConversationRef
    name: str


class ConversationScan(GroupMeModel):
    """How the search of one conversation went.

    ``error`` is set when the scan was cut short by a failure (or never
    started); ``scan`` still holds whatever was examined before that.
    """

    target: SearchTarget
    scan: SearchScan = SearchScan()
    error: str | None = None


def search_targets(
    groups: Iterable[Group],
    chats: Iterable[DirectChat],
    topics: Mapping[GroupId, Sequence[Topic]],
) -> list[SearchTarget]:
    """List every searchable conversation, most recently active first.

    A group's topics are separate chats, so each is a target of its own.

    Args:
        groups: The account's groups.
        chats: The account's direct-message chats.
        topics: Topics keyed by parent group id.

    Returns:
        The targets; conversations with no known activity come last.
    """
    found: list[tuple[Group | DirectChat | Topic, SearchTarget]] = []
    for group in groups:
        found.append((group, SearchTarget(ref=GroupRef(group_id=group.id), name=group.name)))
        found.extend(
            (
                topic,
                SearchTarget(
                    ref=TopicRef(parent_group_id=group.id, topic_id=topic.id),
                    name=f"{group.name} / {topic.name}",
                ),
            )
            for topic in topics.get(group.id, ())
        )
    found.extend(
        (
            chat,
            SearchTarget(
                ref=DirectRef(other_user_id=chat.other_user_id), name=chat.other_user_name
            ),
        )
        for chat in chats
    )

    def recency(entry: tuple[Group | DirectChat | Topic, SearchTarget]) -> float:
        activity = last_activity(entry[0])
        return activity.timestamp() if activity is not None else float("-inf")

    return [target for _, target in sorted(found, key=recency, reverse=True)]


def named_targets(
    refs: Iterable[ConversationRef], known: Iterable[SearchTarget]
) -> list[SearchTarget]:
    """Turn the caller's explicit references into targets, dropping repeats.

    Args:
        refs: The conversations the caller asked for.
        known: Targets built from the account's listings, used for names.

    Returns:
        One target per distinct reference, in the caller's order. A
        reference missing from the listings is still searched, under its id.
    """
    names = {target.ref: target.name for target in known}
    return [SearchTarget(ref=ref, name=names.get(ref, _id_of(ref))) for ref in dict.fromkeys(refs)]


def _id_of(ref: GroupRef | DirectRef | TopicRef) -> str:
    if isinstance(ref, GroupRef):
        return f"group {ref.group_id}"
    if isinstance(ref, TopicRef):
        return f"topic {ref.topic_id}"
    return f"user {ref.other_user_id}"
