"""The ``list_conversations`` tool: a unified, recency-sorted inbox view."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field

from groupme_mcp_server.errors import GroupMeApiError
from groupme_mcp_server.models import Group
from groupme_mcp_server.rendering import (
    ConversationPage,
    ResponseFormat,
    conversation_summary,
    merge_conversations,
)
from groupme_mcp_server.tools import common

if TYPE_CHECKING:
    from collections.abc import Sequence

    from groupme_mcp_server.client import GroupMeClient
    from groupme_mcp_server.models import GroupId, Topic

logger = logging.getLogger(__name__)

_EXAMPLE = 'list_conversations(kind="all", limit=10)'
_EMPTY_NOTE = "No conversations found for this account and kind filter."
_TOPIC_CONCURRENCY = 4  # parallel topic lookups; gentle on GroupMe's rate limits


async def _topics_by_group(
    client: GroupMeClient, groups: Sequence[Group]
) -> tuple[dict[GroupId, list[Topic]], list[str]]:
    """Fetch the topics of every listed group that has any.

    Only groups GroupMe reports as having topics are queried, so the cost is
    bounded by the listing's ``limit``. Topic discovery relies on an
    undocumented endpoint, so a failure for one group is reported, never
    allowed to fail the whole listing.

    Args:
        client: Open GroupMe client.
        groups: The groups being listed.

    Returns:
        Topics keyed by parent group id, and the names of groups whose topics
        could not be loaded.
    """
    gate = asyncio.Semaphore(_TOPIC_CONCURRENCY)

    async def fetch(group: Group) -> list[Topic] | None:
        async with gate:
            try:
                return await client.list_topics(group.id)
            except GroupMeApiError as exc:
                logger.warning("Could not load topics of group %s: %s", group.id, exc)
                return None

    parents = [group for group in groups if group.topic_count > 0]
    results = await asyncio.gather(*(fetch(group) for group in parents))
    topics = {g.id: r for g, r in zip(parents, results, strict=True) if r is not None}
    failed = [g.name for g, r in zip(parents, results, strict=True) if r is None]
    return topics, failed


def _page_note(count: int, failed_topic_groups: Sequence[str]) -> str | None:
    if not count:
        return _EMPTY_NOTE
    if failed_topic_groups:
        names = ", ".join(failed_topic_groups)
        return (
            f"Topics could not be loaded for: {names}. Their main chats are listed; "
            "retry later to see their topics."
        )
    return None


async def list_conversations(
    kind: Literal["groups", "dms", "all"] = "all",
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
    response_format: ResponseFormat = "concise",
) -> ConversationPage:
    """List the user's GroupMe conversations, most recently active first.

    Use this first, whenever you need to find a conversation or the ids the
    other tools take: it merges groups and direct-message chats into one
    recency-sorted list with last-message previews and member counts. Every
    entry carries the ``group_id`` or ``other_user_id`` that ``read_messages``
    and ``get_conversation_context`` need. Groups with topics (separate chats
    inside a group, such as announcements) list them under ``topics``, most
    recently active first; address one as ``{"kind": "topic",
    "parent_group_id": ..., "topic_id": ...}``. A group's main chat does not
    contain its topics' messages.

    Args:
        kind: Which conversations to include - ``"groups"``, ``"dms"``, or
            ``"all"`` (default).
        limit: Maximum conversations to return (1-100).
        response_format: ``"concise"`` (default) for names, previews, and
            relative ages; ``"detailed"`` adds descriptions (topics' too),
            share URLs, creator ids, and ISO timestamps.

    Returns:
        The merged conversation listing, most recently active first.
    """
    now = datetime.now(tz=UTC)
    detailed = response_format == "detailed"
    async with common.tool_client(_EXAMPLE) as client:
        groups = await common.all_groups(client) if kind != "dms" else []
        chats = await common.all_chats(client, limit) if kind != "groups" else []
        merged = merge_conversations(groups, chats, limit)
        topics, failed = await _topics_by_group(client, [c for c in merged if isinstance(c, Group)])
    summaries = tuple(
        conversation_summary(
            c,
            now,
            detailed=detailed,
            topics=topics.get(c.id) if isinstance(c, Group) else None,
        )
        for c in merged
    )
    return ConversationPage(
        conversations=summaries,
        count=len(summaries),
        note=_page_note(len(summaries), failed),
    )
