"""The ``find_person`` tool: resolve a name to a user id."""

from __future__ import annotations

import logging
from typing import Annotated

from pydantic import Field

from groupme_mcp_server.people import collect_people, find_people, query_words
from groupme_mcp_server.rendering import PersonPage, ResponseFormat, build_person_page
from groupme_mcp_server.tools import common

logger = logging.getLogger(__name__)

_EXAMPLE = 'find_person(name="Alex", limit=5)'


async def find_person(
    name: str,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
    response_format: ResponseFormat = "concise",
) -> PersonPage:
    """Find a person by name across direct-message chats and group members.

    Use this when the user names someone ("message Alex") and you need their
    user id, including for people they have never messaged: a member of any
    shared group can be found. Pass the resulting ``user_id`` to
    ``send_message`` as ``{"kind": "direct", "other_user_id": ...}``. When
    several people match, ask the user which one they mean before sending;
    the shared groups help tell them apart.

    Nicknames differ per group, so a person matches when any one of their
    names contains every word of ``name`` (case-insensitive, any order).
    GroupMe has no wider directory: people who share no direct chat or group
    with the user cannot be found.

    Args:
        name: The name, or part of it, to look for.
        limit: Maximum people to return (1-50); more matches are reported in
            ``note``, never dropped silently.
        response_format: ``"concise"`` (default) for names, ids, and up to
            five shared groups per person; ``"detailed"`` lists every shared
            group with its id and the person's nickname there.

    Returns:
        The matching people, likeliest first, with how many chats and groups
        were checked.
    """
    async with common.tool_client(_EXAMPLE) as client:
        query_words(name)  # reject a blank name before fetching anything
        me = await client.get_me()
        groups = await common.all_groups(client)
        chats = await common.all_chats(client)
    matches = find_people(collect_people(chats, groups), name)
    logger.info(
        "Found %d matching people in %d chat(s) and %d group(s).",
        len(matches),
        len(chats),
        len(groups),
    )
    return build_person_page(
        matches,
        limit=limit,
        my_id=me.id,
        chats=chats,
        groups=groups,
        listing_cap=common.LISTING_CAP,
        detailed=response_format == "detailed",
    )
