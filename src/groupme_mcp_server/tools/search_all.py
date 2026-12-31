"""The ``search_all_conversations`` tool: one search across many chats."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated

from fastmcp import Context
from pydantic import Field

from groupme_mcp_server.errors import GroupMeApiError, GroupMeAuthError, GroupMeRateLimitError
from groupme_mcp_server.models import ConversationRef, TopicRef
from groupme_mcp_server.rendering import (
    AllConversationsSearchPage,
    ResponseFormat,
    build_all_search_page,
)
from groupme_mcp_server.search import SearchFilters, SearchScan, validate_search_filters
from groupme_mcp_server.search_all import (
    ConversationScan,
    SearchTarget,
    named_targets,
    search_targets,
)
from groupme_mcp_server.tools import common
from groupme_mcp_server.tools.search import scan_history

if TYPE_CHECKING:
    from collections.abc import Sequence

    from groupme_mcp_server.client import GroupMeClient

logger = logging.getLogger(__name__)

MAX_CONVERSATIONS = 50
"""Most conversations one call may search."""

MAX_DEPTH = 500
"""Most messages one call may examine per conversation."""

_CONCURRENCY = 4  # parallel conversation scans; gentle on GroupMe's rate limits
_EXAMPLE = 'search_all_conversations(query="retreat", max_conversations=20)'


async def _choose_targets(
    client: GroupMeClient, refs: Sequence[ConversationRef] | None
) -> tuple[list[SearchTarget], list[str]]:
    """List what to search, and the groups whose topics could not be listed."""
    groups = await common.all_groups(client, omit_memberships=True)
    chats = await common.all_chats(client)
    if refs is None:
        topics, failed = await common.topics_by_group(client, groups)
        return search_targets(groups, chats, topics), failed
    parents = {ref.parent_group_id for ref in refs if isinstance(ref, TopicRef)}
    topics, _ = await common.topics_by_group(client, [g for g in groups if g.id in parents])
    return named_targets(refs, search_targets(groups, chats, topics)), []


async def _scan_all(
    client: GroupMeClient,
    targets: Sequence[SearchTarget],
    filters: SearchFilters,
    *,
    limit: int,
    max_messages_scanned: int,
    ctx: Context | None,
) -> list[ConversationScan]:
    """Scan every target, keeping partial progress when one of them fails.

    A failure is recorded on its own conversation. Being rate limited (after
    the client's own retries) also stops the scans that have not started, and
    a rejected token fails the whole call.
    """
    gate = asyncio.Semaphore(_CONCURRENCY)
    stopped: GroupMeApiError | None = None
    finished = 0

    async def scan_one(target: SearchTarget) -> ConversationScan:
        nonlocal stopped, finished
        progress = SearchScan()

        async def remember(scan: SearchScan) -> None:
            nonlocal progress
            progress = scan

        error: str | None = None
        async with gate:
            if stopped is not None:
                return ConversationScan(target=target, error="Not searched: GroupMe rate limit.")
            try:
                await scan_history(
                    client,
                    target.ref,
                    filters,
                    limit=limit,
                    max_messages_scanned=max_messages_scanned,
                    on_page=remember,
                )
            except GroupMeApiError as exc:
                error = str(exc)
                if isinstance(exc, GroupMeAuthError | GroupMeRateLimitError):
                    stopped = exc
        finished += 1
        if ctx is not None:
            await ctx.report_progress(
                finished, len(targets), f"Searched {finished} of {len(targets)} conversation(s)."
            )
        return ConversationScan(target=target, scan=progress, error=error)

    scans = await asyncio.gather(*(scan_one(target) for target in targets))
    if isinstance(stopped, GroupMeAuthError):
        raise stopped
    return scans


async def search_all_conversations(  # noqa: PLR0913, PLR0917 - the search contract needs each knob; ctx is injected
    query: str,
    sender_name: str | None = None,
    conversations: Annotated[
        list[ConversationRef] | None, Field(min_length=1, max_length=MAX_CONVERSATIONS)
    ] = None,
    max_conversations: Annotated[int, Field(ge=1, le=MAX_CONVERSATIONS)] = 20,
    max_messages_per_conversation: Annotated[int, Field(ge=1, le=MAX_DEPTH)] = 200,
    limit_per_conversation: Annotated[int, Field(ge=1, le=20)] = 5,
    response_format: ResponseFormat = "concise",
    ctx: Context | None = None,
) -> AllConversationsSearchPage:
    """Search many conversations at once, with matches grouped by conversation.

    Use this when the user does not know (or say) which chat something was
    in: "did anyone mention the retreat date?". When the conversation is
    known, ``search_messages`` is faster and reaches further back.

    GroupMe has no search API, so this reads recent history from each of the
    most recently active groups, topics, and direct-message chats and filters
    it, matching like ``search_messages``. It covers recent history, not
    everything: unless ``complete`` is true, report "not in the recent
    messages searched" rather than "never said". ``searched`` lists exactly
    which conversations were covered and how far back.

    Args:
        query: Text to look for in message text. May be empty only when
            ``sender_name`` is given (a sender-only search).
        sender_name: Only match messages whose sender's display name
            contains this.
        conversations: Search exactly these conversations (1-50) instead of
            the most recently active ones; same form as ``search_messages``
            takes. Listing a group covers its main chat only, not its topics.
        max_conversations: How many of the most recently active
            conversations to search (1-50); each topic counts as one. Ignored
            when ``conversations`` is given.
        max_messages_per_conversation: How many messages to examine in each
            conversation (1-500), newest first.
        limit_per_conversation: Stop searching a conversation after this many
            matches (1-20).
        response_format: ``"concise"`` (default) for sender names, text,
            relative ages, and like counts; ``"detailed"`` adds sender ids,
            conversation ids, and ISO timestamps.
        ctx: The request context, injected by FastMCP, used for progress
            reporting.

    Returns:
        Matches grouped by conversation (most recently active first, newest
        match first), coverage for every conversation searched, and a
        ``note`` for anything skipped, cut short, or failed.
    """
    now = datetime.now(tz=UTC)
    filters = SearchFilters(query=query, sender_name=sender_name)
    async with common.tool_client(_EXAMPLE) as client:
        validate_search_filters(filters)
        targets, failed_topic_groups = await _choose_targets(client, conversations)
        chosen = targets if conversations is not None else targets[:max_conversations]
        scans = await _scan_all(
            client,
            chosen,
            filters,
            limit=limit_per_conversation,
            max_messages_scanned=max_messages_per_conversation,
            ctx=ctx,
        )
    logger.info(
        "Searched %d conversation(s): %d match(es) in %d message(s), %d failure(s).",
        len(scans),
        sum(len(s.scan.matches) for s in scans),
        sum(s.scan.scanned for s in scans),
        sum(s.error is not None for s in scans),
    )
    return build_all_search_page(
        scans,
        not_searched=len(targets) - len(chosen),
        failed_topic_groups=failed_topic_groups,
        now=now,
        detailed=response_format == "detailed",
    )
