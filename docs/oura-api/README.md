# Oura platform references

| File | Purpose |
| --- | --- |
| [openapi.json](openapi.json) | Preserved original OpenAPI snapshot, identifier 1.43, `info.version` `2.0` |
| [oauth-discovery.json](oauth-discovery.json) | Public modern-server OpenID Connect discovery snapshot, captured 2026-12-08 |
| [binding.md](binding.md) | Implemented binding flow, authorization database, and recovery details |
| [runtime.md](runtime.md) | Channel commands, authorization behavior, paging budgets, storage, and maintenance |
| [Integration case](../agent-guides/oura-integration-case.md) | Binding/sync development items and lessons for future platform connectors |

OpenAPI SHA-256: `235e5f2f762756fc37ea24a894d184a4cdb92743c7d2b909b13ace924bd8a73d`.
Discovery SHA-256: `3745bbd517f11d9184c83489d610064ea2381c34ac718a08ee51ecf72f3ae530`.

Before integration, check the [official v2 documentation](https://cloud.ouraring.com/v2/docs) for resources, scopes, pagination, updates/deletion, and rate limits. Record the API and mapping versions actually used. Oura binding and serial channel-first synchronization are implemented. See the [mapping inventory](mapping.md) and [runtime behavior](runtime.md) for complete channel collection, unified coverage, consent extension, automatic refresh and limits. Use the [source integration guide](../agent-guides/source-integration.md) for engineering rules.

Keep the original specification unchanged; consult its JSON and official documentation directly rather than maintaining duplicate exports. Syntax check:

```sh
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
```

Parsing is not full OpenAPI semantic validation or real-platform integration testing.

## Authorization review: 2026-12-07

The implementation used snapshot 1.43 / API `2.0`, Link component version `1`, and authorization-store schema `1`. No health mapper or mapping coverage was claimed. The original snapshot was unchanged. Review of the [official OAuth documentation](https://cloud.ouraring.com/docs/authentication) and v2 documentation recorded:

- Legacy authorization uses `https://cloud.ouraring.com/oauth/authorize`, token exchange uses `https://api.ouraring.com/oauth/token`, and identity uses `/v2/usercollection/personal_info`. The official documentation also offers a universal-link entry; the initial implementation used the snapshot's Web entry.
- Official OAuth guidance recommends S256 PKCE, which the snapshot security schemes do not express. Binding uses a Secret, random state, and PKCE together.
- Callback scope is deprecated and may be absent; token responses may also omit scope. Store requested scopes and nullable granted scopes separately. Unknown does not mean fully authorized.
- Refresh tokens are single-use. They are stored encrypted; automatic refresh/rotation is not implemented.
- Platform requests include User-Agent. API 401, 403, 429, network failures, and invalid responses produce separate safe errors without echoing payloads or credentials.
- Only the stable personal-info ID is retained for control-plane binding, not email, height, or weight. This is not a health synchronization archive. Binding requests personal-information permission only.
- Acceptance of local HTTP loopback registration, real OAuth, and system-keyring integration remained subject to separate user-authorized testing. Tests use platform doubles and temporary keys.

## Authorization-server compatibility correction: 2026-12-08

Historical diagnosis used only a locally saved nonsensitive Client ID and callback address for unauthenticated entry requests. It did not exchange tokens or access health data. For the new-platform application examined, the legacy cloud authorization endpoint returned `400 invalid_request` with or without `scope=personal`; `developer.ouraring.com/authorize` redirected to that legacy entry. Direct access to `moi.ouraring.com/oauth/v2/ext/oauth-authorize` returned `302` to the login page. The user had confirmed the matching callback URI; the diagnosis identified application/server incompatibility.

At that time, the default changed to `modern`: authorization at `https://moi.ouraring.com/oauth/v2/ext/oauth-authorize` and tokens at `https://moi.ouraring.com/oauth/v2/ext/oauth-token`. `legacy` retains the snapshot's cloud/api endpoints. Each session fixes its server pair; token exchange does not retry across servers. If a callback includes `iss`, it must match that session's issuer; modern uses `https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous`.

OpenAPI 1.43 does not fully describe these differences and was preserved unchanged. Historical cross-references: [Home Assistant compatibility report](https://github.com/louispires/Oura-Home-Assistant-Integration/issues/71) and [HealthLog server notes](https://docs.healthlog.dev/guides/connect-oura/). That investigation established login-page reachability, not real login, consent, or token exchange.

Authorization schema remains `1` with a compatible `authorization_server` column. Existing sessions and bindings default to legacy so already issued codes are not sent to a new endpoint; existing application configurations default to modern on retry. Encryption, Account ownership, and connection IDs remain unchanged. Public operations can list Client ID, callback, and server and reuse encrypted Secrets without returning a Secret to applications.

The correction shipped as application/consumer Skill `0.1.1`. Historical validation recorded 80 synthetic/temporary-directory tests with ResourceWarning treated as errors, covering endpoint pairing, issuer, transactional old-store migration, unbound Secret correction, duplicate callbacks, idle connections, cancellation, and interrupted shutdown. Editable installation, pip check, synthetic demo, wheel execution outside source, guide packaging, and original JSON syntax checks passed. A synthetic callback success page was checked in a browser for display, query-parameter removal, and close countdown. No real login, token exchange, or health collection was performed in those checks.

## Scope and callback error correction: 2026-12-08

The earlier unauthenticated probe established login-page reachability but did not establish scope acceptance after login. The user later reported `error=invalid_scope` with `No valid scope was requested.` The implementation had incorrectly classified all callback errors as user denial; that classification was corrected too.

The [official OIDC discovery document](https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous/.well-known/openid-configuration) was then read and preserved as the public discovery snapshot above. It advertises `extapi:personal`, not bare `personal`; its token endpoint, issuer, S256 support, and client_secret_post match the modern configuration. The response contains no user information, credentials, or tokens. Original OpenAPI 1.43 remains unchanged.

At that time, modern explicitly requested `extapi:personal`; legacy retained `personal`. Both request only the identity permission required for binding, without dropping scope or broadening access. Token permission checks accept either spelling while retaining raw granted scopes; absent scope remains unknown. Sessions store the actual wire scope; historical sessions default compatibly to the previous `personal`. Reauthorization updates requested scopes while preserving connection and owner.

Only `access_denied` produces `OAUTH_DENIED`; `invalid_scope` produces `OAUTH_SCOPE_INVALID`, and `invalid_request` produces `OAUTH_REQUEST_INVALID`. Other errors follow a safe whitelist. Error callbacks do not exchange tokens and mark the session failed. Terminal/browser output shows safe codes and guidance without reflecting raw error descriptions or arbitrary unknown text.

## User-selected consent correction: 2026-12-09

The previous default binding sent only personal identity scope; resource-selected binding also narrowed the consent request. New binding URLs omit the `scope` parameter entirely for modern and legacy servers, leaving choice to the user. The bind CLI and prepare operation no longer accept resource selection; sync `--items` remains a data filter. Existing grants remain unchanged until explicit reauthorization. New session/binding requested_scopes is empty (parameter omitted), with derived status scope_request_mode=user_choice; historical explicit values are preserved and granted_scopes is never inferred from omission.

The [official Cloud authentication documentation](https://cloud.ouraring.com/docs/authentication) marks scope optional and states that an unspecified scope offers all available permissions for user selection. Modern discovery lists supported scopes but does not establish how a particular application’s consent page handles omission. Both generated URLs are verified with synthetic tests; no real login, grant exchange or health access is part of this correction. A modern-server rejection remains explicit and never triggers a hidden fixed-scope fallback.

## Cloud consent and endpoint verification correction: 2026-12-10

A user-confirmed reference URL uses Cloud `/oauth/authorize`, with response_type, client_id, redirect_uri, state, code_challenge and code_challenge_method only. New bindings now default to that Cloud profile (`legacy`), including saved-application reuse; `--oauth-server modern` remains explicit. Existing sessions and bindings retain their server pair for exchange and refresh. Redirect URIs must still exactly match the locally displayed registered callback; reference state/challenge values are never reused.

The reported `OAUTH_SCOPE_REQUIRED` originated in a local token-scope precheck before personal_info was called. It therefore did not establish a real identity permission denial. Binding now verifies the stable identity through personal_info. Collection likewise checks actual resource API responses, without interpreting OAuth/OIDC scope metadata as a complete resource permission list. Raw granted_scopes remain metadata, absent values remain unknown, and actual identity errors, invalid IDs, ownership conflicts and resource 403 responses still fail safely. No scope parameter or implicit permission fallback is added. Link component version is `4`; mapper and data schemas are unchanged. Synthetic tests exercise both profiles and endpoint denials; real login, consent, synchronization and keyring behavior still require the user's manual test.

## Exact callback-path correction: 2026-12-10

Comparing the working OuraApp source showed its fixed redirect is `http://localhost:8765/callback`; Health Weave had used `/oura/callback`. Both generate state with token_urlsafe(32), a verifier with token_urlsafe(64), and an unpadded base64url SHA256 challenge. State and challenge are expected to differ between sessions. No scope is sent.

An unauthenticated, no-cookie, no-follow comparison held the user-supplied public Client ID, state, challenge and remaining parameters constant. Changing only the callback path reproduced Cloud 400 for `/oura/callback` and 302 into authorization for `/callback`. No Secret, login, callback code, token exchange or health request was used, and no response body or credential-bearing redirect was retained. This isolates the reported entry failure to the registered callback mismatch; it does not establish completed real authorization. The earlier server-compatibility diagnosis was incomplete because the callback path was not isolated.

New CLI sessions now default to `/callback`, including saved-application reuse. `--callback-path /oura/callback` preserves explicit support for applications registered with the previous path. Both paths are validated as exact localhost HTTP callbacks with an explicit nonzero port and no credentials, query or fragment. Authorization URL and listener use the session URI, and exchange retains that exact persisted URI and original verifier. In-flight sessions and existing bindings are not rewritten. Synthetic tests cover default and previous-path loopback completion, saved-app reuse, exact exchange URI, RFC 7636 challenge/verifier pairing, and CLI forwarding. Consumer SKILL remains unchanged.

## Cloud gateway callback issuer correction: 2026-12-10

After the callback-path correction, the user reached consent but the local receiver rejected a callback whose issuer was `https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous`. The Cloud entry had redirected into the modern server. Both the receiver and Link incorrectly equated the Cloud entry URL with a Cloud-only issuer, so token exchange had not started. The previously observed public 302 and the [modern discovery document](https://moi.ouraring.com/oauth/v2/ext/oauth-anonymous/.well-known/openid-configuration) confirm this distinction; discovery advertises this exact issuer and authorization-response iss support. The user's code and state were not reused or retained in fixtures.

Cloud sessions now accept an exact fixed issuer allowlist: that modern issuer plus the historical `https://cloud.ouraring.com` value. Explicit modern sessions accept only their own issuer. prepare exposes a canonical expected_issuer and the full expected_issuers list; the loopback receiver and Link independently enforce the same profile policy. Missing iss remains compatible with legacy callbacks, while unexpected/empty/similar-prefix issuers, repeated parameters, wrong state, owner conflicts and invalid PKCE remain rejected. No issuer from callback input can choose an endpoint.

The Cloud profile retains the documented `https://api.ouraring.com/oauth/token` exchange/refresh endpoint, matching OuraApp; modern retains its own endpoint. A public protocol check using entirely synthetic invalid client/secret/code/verifier values returned errors without redirects at both token endpoints. This does not prove acceptance of a real grant. Tests cover Cloud entry → modern-issuer loopback → identity/owner binding, the exact persisted exchange URI, pinned refresh, wrong-issuer rejection before any exchange and strict modern behavior. Real login/token exchange/synchronization and cleanup remain outside these synthetic checks; consumer SKILL is unchanged.
