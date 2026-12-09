# WHOOP platform references

[openapi.json](openapi.json) is the preserved original OpenAPI specification. Use the [official WHOOP API documentation](https://developer.whoop.com/api/) to verify resources, authorization, and current platform requirements before integration. WHOOP integration is not implemented.

## Snapshot metadata

- Review date: 2026-11-26; this is not a claim about the original file's publication or download date.
- Title: WHOOP API; OpenAPI format: 3.0.1.
- The file contains 22 paths and 45 `$ref` occurrences; local references resolve.
- SHA-256: `de135299f59318bf87700fa8b9c9d439a72804a1f53d9b636f2762852364cc06`.

## Scope and access

The specification includes ordinary user OAuth resources, v1/v2 activity-ID mapping, and trusted-partner resources. Initial user-health integration targets profile, body measurement, cycle, sleep, recovery, and workout. The complete file does not imply ordinary user authorization grants partner access; official documentation treats these authorization classes separately.

Before implementing a Link, check versions, scopes, pagination, updates/deletion, rate limits, and event semantics. Produce a separate mapping/capability inventory. Follow the [source integration guide](../agent-guides/source-integration.md).

## Validation and limits

JSON parsing and local `$ref` resolution have been checked. The original `info` object lacks the OpenAPI-required `version` field, so this is not a fully semantically validated specification. Preserve the original file, check official specifications before integration, and record how omissions are handled rather than inventing a platform version.

Syntax check from the repository root:

```sh
.venv/bin/python -m json.tool docs/whoop-api/openapi.json > /dev/null
```
