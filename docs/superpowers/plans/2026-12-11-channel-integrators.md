# Channel integrator implementation plan

**Goal** — Give each channel its own integrator and persist a single source association for every unified record.

**Design** — [Channel integrators and mappings](../specs/2026-12-11-channel-integrators-design.md). The user approved the design and authorized clearing historical health data instead of migrating it. Keep account and authorization state.

- [x] Specify channel integration in the architecture and health model. Add failing tests for bidirectional lookup, source isolation, and replacement.
- [x] Define and register the integrator contract. Replace candidate groups with indexed source associations, atomic replacement, receipts, lookup, and offline reintegration.
- [x] Move Oura rules into a channel integrator with domain dispatch. Verify the collector, field semantics, recovery, and scope guarantees with synthetic inputs.
- [x] Update reset, runtime docs, and the source case. Clear historical health data using the selective reset. Verify the new workflow and commit locally.
