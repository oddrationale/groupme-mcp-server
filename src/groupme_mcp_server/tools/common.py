"""Shared plumbing for the MCP tool layer (imperative shell).

Provides the client factory the tools use (tests replace it to inject a mock
transport) and the mapping from the typed error hierarchy to actionable
``ToolError`` text.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastmcp.exceptions import ToolError

from groupme_mcp_server.client import GroupMeClient
from groupme_mcp_server.errors import (
    GroupMeApiError,
    GroupMeAuthError,
    GroupMeNotFoundError,
    GroupMeRateLimitError,
)
from groupme_mcp_server.media import ImageFetcher
from groupme_mcp_server.models import TopicRef
from groupme_mcp_server.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Sequence

    from groupme_mcp_server.models import DirectChat, Group, GroupId, GroupRef, Topic

logger = logging.getLogger(__name__)

READ_ONLY_ANNOTATIONS: dict[str, bool] = {
    "read_only_hint": True,
    "destructive_hint": False,
    "idempotent_hint": True,
    "open_world_hint": True,
}
"""Honest annotations shared by every read-only tool: they never write, and
they talk to the external GroupMe service."""

SEND_MESSAGE_ANNOTATIONS: dict[str, bool] = {
    "read_only_hint": False,
    "destructive_hint": False,
    "idempotent_hint": False,
    "open_world_hint": True,
}
"""Honest annotations for ``send_message``: it writes (but destroys nothing),
repeating it sends duplicate messages, and it talks to GroupMe."""

REACTION_ANNOTATIONS: dict[str, bool] = {
    "read_only_hint": False,
    "destructive_hint": False,
    "idempotent_hint": True,
    "open_world_hint": True,
}
"""Honest annotations for ``react_to_message``: liking or unliking twice lands
in the same state, and an unlike only removes this user's own like."""


TOPIC_NOT_FOUND_DETAIL = (
    "GroupMe could not find that topic. Check both ids - call list_conversations: each "
    "group entry lists its topics with their topic_id and parent_group_id. Keep the topic "
    "destination rather than switching to the parent group's main chat."
)
"""404 guidance for calls addressed to a topic."""


_PAGE_SIZE = 50
_TOPIC_CONCURRENCY = 4  # parallel topic lookups; gentle on GroupMe's rate limits
_MAX_PAGES = 100  # safety valve against an upstream that never sends a short page

LISTING_CAP = _PAGE_SIZE * _MAX_PAGES
"""Most groups, or direct chats, one listing fetches."""


async def all_groups(client: GroupMeClient, *, omit_memberships: bool = False) -> list[Group]:
    """Fetch every group page (up to a safety cap).

    GroupMe documents ``/groups`` as paginated but does not promise any
    ordering, so all pages must be seen before sorting locally - stopping
    early could drop a recently active group that sits on a later page.

    Args:
        client: Open GroupMe client.
        omit_memberships: Skip the (large) member lists.

    Returns:
        The account's groups, at most ``LISTING_CAP``.
    """
    groups: list[Group] = []
    for page in range(1, _MAX_PAGES + 1):
        batch = await client.list_groups(
            page=page, per_page=_PAGE_SIZE, omit_memberships=omit_memberships
        )
        groups.extend(batch)
        if len(batch) < _PAGE_SIZE:
            break
    return groups


async def all_chats(client: GroupMeClient, limit: int = LISTING_CAP) -> list[DirectChat]:
    """Fetch up to ``limit`` direct chats, stitching upstream pages as needed.

    GroupMe documents ``/chats`` as sorted by most recent activity, so it is
    safe to stop once ``limit`` chats are in hand.

    Args:
        client: Open GroupMe client.
        limit: Stop fetching once this many chats are in hand.

    Returns:
        The most recently active direct chats, in whole pages.
    """
    chats: list[DirectChat] = []
    page = 1
    while len(chats) < limit:
        batch = await client.list_chats(page=page, per_page=_PAGE_SIZE)
        chats.extend(batch)
        if len(batch) < _PAGE_SIZE:
            break
        page += 1
    return chats


async def topics_by_group(
    client: GroupMeClient, groups: Sequence[Group]
) -> tuple[dict[GroupId, list[Topic]], list[str]]:
    """Fetch the topics of every listed group that has any.

    Only groups GroupMe reports as having topics are queried, so the cost is
    one request per such group. Topic discovery relies on an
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


def message_group_id(conversation: GroupRef | TopicRef) -> GroupId:
    """Pick the id whose ``/groups/{id}/messages`` holds a conversation's messages.

    A topic's messages live under the topic's own id, never the parent's.

    Args:
        conversation: A group or topic reference.

    Returns:
        The topic id for a topic, otherwise the group id.
    """
    if isinstance(conversation, TopicRef):
        return conversation.topic_id
    return conversation.group_id


def not_found_detail_for(conversation: object) -> str | None:
    """Choose the 404 guidance for a conversation reference.

    Args:
        conversation: The reference a tool was called with.

    Returns:
        Topic-specific guidance for a topic, else ``None`` (the default
        conversation guidance).
    """
    return TOPIC_NOT_FOUND_DETAIL if isinstance(conversation, TopicRef) else None


def create_image_fetcher() -> ImageFetcher:
    """Build the fetcher ``send_message`` uses to download images to re-host.

    Tests replace this factory to inject a mock transport and resolver.

    Returns:
        A new, unopened image fetcher.
    """
    return ImageFetcher()


def create_client() -> GroupMeClient:
    """Build a GroupMe client from the process-wide settings.

    Tool modules call this through the module (``common.create_client``) so
    tests can replace it with a factory that injects a mock transport.

    Returns:
        A fresh client; close it with ``async with`` or ``aclose``.
    """
    return GroupMeClient(get_settings())


def tool_error_message(
    exc: GroupMeApiError, example: str, *, not_found_detail: str | None = None
) -> str:
    """Translate a client error into actionable tool-facing text.

    Pure mapping: what went wrong, what to do about it, and what a valid
    call looks like. Never includes credentials.

    Args:
        exc: The typed error raised by the client layer.
        example: A valid example call for the failing tool.
        not_found_detail: Tool-specific guidance for a 404; the default
            points at ``list_conversations`` for conversation ids.

    Returns:
        The message to raise as a ``ToolError``.
    """
    if isinstance(exc, GroupMeAuthError):
        detail = str(exc)
    elif isinstance(exc, GroupMeRateLimitError):
        detail = "GroupMe is rate limiting this client; wait about 30 seconds and retry."
    elif isinstance(exc, GroupMeNotFoundError):
        detail = (
            not_found_detail
            if not_found_detail is not None
            else (
                "GroupMe could not find that conversation. Check the id - "
                "call list_conversations to discover valid group_id / other_user_id values."
            )
        )
    else:
        detail = str(exc)
    return f"{detail} A valid call looks like: {example}"


@asynccontextmanager
async def tool_client(
    example: str, *, not_found_detail: str | None = None
) -> AsyncGenerator[GroupMeClient]:
    """Yield an open client, mapping failures to actionable ``ToolError`` text.

    Args:
        example: A valid example call for the tool, included in every error.
        not_found_detail: Tool-specific guidance for a 404, forwarded to
            [`tool_error_message`][groupme_mcp_server.tools.common.tool_error_message].

    Yields:
        An open GroupMe client; its connection pool closes on exit.

    Raises:
        ToolError: For any ``GroupMeApiError`` from the client, or a
            ``ValueError`` from argument validation (e.g. conflicting
            pagination cursors).
    """
    try:
        async with create_client() as client:
            yield client
    except GroupMeApiError as exc:
        raise ToolError(
            tool_error_message(exc, example, not_found_detail=not_found_detail)
        ) from exc
    except ValueError as exc:
        msg = f"Invalid arguments: {exc}. A valid call looks like: {example}"
        raise ToolError(msg) from exc
