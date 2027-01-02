# Changelog

This file is maintained by [Release Please](https://github.com/googleapis/release-please)
from [Conventional Commit](https://www.conventionalcommits.org/) subjects, and
this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Do not edit entries by hand — they are regenerated from commit history. See
[CONTRIBUTING.md](CONTRIBUTING.md#releasing) for how a release is cut.

## [0.6.0](https://github.com/oddrationale/groupme-mcp-server/compare/v0.5.0...v0.6.0) (2027-01-02)


### Features

* find people by name across chats and group members ([#107](https://github.com/oddrationale/groupme-mcp-server/issues/107)) ([6eda557](https://github.com/oddrationale/groupme-mcp-server/commit/6eda55746b7982a965dbd22ce28ea39dc4d30ca1))
* search all conversations at once ([#109](https://github.com/oddrationale/groupme-mcp-server/issues/109)) ([d114d94](https://github.com/oddrationale/groupme-mcp-server/commit/d114d94225be3d99bd4dce6c840e5b20d0110a61))

## [0.5.0](https://github.com/oddrationale/groupme-mcp-server/compare/v0.4.0...v0.5.0) (2026-12-13)


### Features

* warn at startup without a token; rebuild the README ([#84](https://github.com/oddrationale/groupme-mcp-server/issues/84)) ([2c297c6](https://github.com/oddrationale/groupme-mcp-server/commit/2c297c691ff937047a91194c06ca56763c49fe7e))

## [0.4.0](https://github.com/oddrationale/groupme-mcp-server/compare/v0.3.0...v0.4.0) (2026-11-23)


### Features

* **send:** attach images from any URL; add a manual live-smoke workflow ([#81](https://github.com/oddrationale/groupme-mcp-server/issues/81)) ([ccc75f3](https://github.com/oddrationale/groupme-mcp-server/commit/ccc75f38817df203668f6cabb346bcb0cd529ff4))

## [0.3.0](https://github.com/oddrationale/groupme-mcp-server/compare/v0.2.2...v0.3.0) (2026-11-23)


### Features

* **topics:** support group topics across all tools ([#78](https://github.com/oddrationale/groupme-mcp-server/issues/78)) ([fe59ced](https://github.com/oddrationale/groupme-mcp-server/commit/fe59cedf305ab5a364e519c4b9d69e8eedde0b06)), closes [#73](https://github.com/oddrationale/groupme-mcp-server/issues/73)

## [0.2.2](https://github.com/oddrationale/groupme-mcp-server/compare/v0.2.1...v0.2.2) (2026-11-14)


### Bug Fixes

* **deps:** bump authlib, dnspython, and certifi for security fixes ([#54](https://github.com/oddrationale/groupme-mcp-server/issues/54)) ([db3e7d1](https://github.com/oddrationale/groupme-mcp-server/commit/db3e7d1891476778e6af3b60ad81f0d41384e684))
* **deps:** bump fastmcp from 4.0.10 to 4.1.2 for GHSA-vqqp-x5qm-5qp4 and GHSA-7xgj-8392-5q4r ([#50](https://github.com/oddrationale/groupme-mcp-server/issues/50)) ([7c28bfe](https://github.com/oddrationale/groupme-mcp-server/commit/7c28bfed8b3cbcfb696be35e5fb56367c94d87df))
* **deps:** bump joserfc to 1.7.6 and roll up Dependabot updates ([#61](https://github.com/oddrationale/groupme-mcp-server/issues/61)) ([4b17e16](https://github.com/oddrationale/groupme-mcp-server/commit/4b17e16f7e5a12f34bde48d3fbfcbeee68606523))
* **deps:** require fastmcp&gt;=4.1.2 ([#56](https://github.com/oddrationale/groupme-mcp-server/issues/56)) ([f5ee63b](https://github.com/oddrationale/groupme-mcp-server/commit/f5ee63b2ec086a0e7ed85e8db99d282d7403d1c3))

## [0.2.1](https://github.com/oddrationale/groupme-mcp-server/compare/v0.2.0...v0.2.1) (2026-09-30)


### Documentation

* point the Scorecard badge at the canonical api.scorecard.dev host ([#20](https://github.com/oddrationale/groupme-mcp-server/issues/20)) ([17b3140](https://github.com/oddrationale/groupme-mcp-server/commit/17b31405572ee7098d675a6746b342559a680a4b))

## [0.2.0](https://github.com/oddrationale/groupme-mcp-server/compare/v0.1.0...v0.2.0) (2026-08-29)


### Features

* add read tools for conversations, messages, and group context ([5e4f453](https://github.com/oddrationale/groupme-mcp-server/commit/5e4f4533569a9b02e2801fd27552b1bf90ef1413))
* add search_messages and get_highlights agentic tools ([c1bdb46](https://github.com/oddrationale/groupme-mcp-server/commit/c1bdb4658c99ea127669735ac20e00de1fd93478))
* add send_message and react_to_message tools ([26f8edc](https://github.com/oddrationale/groupme-mcp-server/commit/26f8edcfea74c174d50cb43954b91245e868925a))
* add typed GroupMe client, settings, and observability foundation ([83fbc71](https://github.com/oddrationale/groupme-mcp-server/commit/83fbc7160a4bf9330197494b2f36889bd87fccae))


### Bug Fixes

* harden token validation and OTel header sanitization against leaks ([7bc74fe](https://github.com/oddrationale/groupme-mcp-server/commit/7bc74feb19524f8963e80e8bd9897cffd75630ac))


### Documentation

* document usage, auth model, configuration, and observability ([13b9143](https://github.com/oddrationale/groupme-mcp-server/commit/13b914324a826705ab03319742fee211f0bb3418))
* record why three Scorecard checks are dismissed ([#10](https://github.com/oddrationale/groupme-mcp-server/issues/10)) ([6d91c9b](https://github.com/oddrationale/groupme-mcp-server/commit/6d91c9b02daa1e0075d719e8bfc140f660caf3de))

## [0.1.0](https://github.com/oddrationale/groupme-mcp-server/releases/tag/v0.1.0) (2026-08-29)

Initial release. This is **scaffolding only** — the project structure, tooling,
deployment, and CI/CD are in place, but no GroupMe tools are implemented yet.
It was published to claim the name and to prove the release pipeline end to end.

### Features

* a `uv` src-layout package targeting Python 3.13+, with a FastMCP server
  instance at `src/groupme_mcp_server/server.py:mcp` exposing no tools yet
* a `groupme-mcp-server` console script that runs the server over stdio
* environment-driven configuration via `pydantic-settings` (`GROUPME_MCP_*`)
* deployment to Prefect Horizon at <https://groupme.fastmcp.app/mcp>, tracking
  `main` and deploying only after CI passes, with a preview deployment per pull
  request
* releases published to PyPI with Trusted Publishing (OIDC, no API tokens) and
  build provenance attestations

### Documentation

* README, contributing guide, security policy, Contributor Covenant code of
  conduct, and agent instructions
