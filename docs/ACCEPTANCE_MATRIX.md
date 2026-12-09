# Order 005 acceptance matrix

The historical RC3 evidence is in [the release test matrix](TEST_MATRIX.md).

| Gate | Evidence |
| --- | --- |
| Repository | Private draft PRs #16, #17 and #19 remain open in the stack from `main` through portable foundation and Order 004 to Order 005. Current Order 005 head `20ab1e2` matches the private remote and passed hosted Windows, Ubuntu and dashboard/package CI run 48208508733. RC14 package evidence is recorded separately below. |
| Managed CPU backend | Checksum rejection, authenticated startup handshake and post-launch memory rejection passed with fixtures. A real guardian process exited after its owning pipe closed. |
| Managed downloads | Fixture tests passed authenticated approval, byte progress, cancellation and resumption after restart via validated HTTP range, exact checksum completion and unapproved redirect denial. No actual vendor model was downloaded for this checkpoint. |
| Managed switching | Fixtures covered rejecting an unknown model before stopping, measuring memory after stopping, restoring the previous model after denied admission, and successful replacement. Live switching remains open. |
| Managed health | Fixture verified the continuous identity probe detects failure and recovery without dashboard polling and ends on shutdown. |
| Managed CLI compatibility | Fixture tests selected both generations of UI and proxy flag names and rejected a missing safeguard. The installed Windows llama.cpp executable passed the bounded help probe. Live inference with an additional backend build remains unverified. |
| Managed startup fallback | Fixture auto-selection tried the next approved model after failure. Explicit selection returned the failure without substituting a model. |
| Model recommendations | Fixture verified the dashboard uses the capped context and recommends the fitting conversational entry even when a technical model appears first. |
| GGUF metadata | CLI inspected the existing Stories260K file. Binary fixtures covered both v3 byte orders and truncation with a tokenizer array present. Tensor and backend compatibility remain separate. |
| Conversational inference | Pending positive measured RAM for Qwen. The latest Windows hardware probe measured 2,378,330,112 bytes available and 230,846,464 bytes of inference budget after the reserve; the Qwen workflow requires 764,029,792 bytes. Order 004's Stories260K test was technical inference only. |
| Frontend | Type checking and production build passed. Managed controls use the real API. |
| Persistent goals | DAG validation, owner access, dependency order, approval, checkpoint recovery, stale result rejection and explicit evidence confirmation passed local tests. |
| Model-generated graphs | Fixtures rejected an unauthorized capability and cyclic graph. Valid output remained pending owner approval. Live model acceptance remains open. |
| Planner instruction boundary | A fixture objective requested file inspection while granting only conversation-memory capability. Unauthorized model output was rejected without a goal; a valid response remained constrained to the granted capability and awaited owner approval. Live model behavior remains open. |
| Pending plan edits | API tests rejected cross-project, unauthorized, cyclic, stale and already-approved edits. Authenticated Edge edited and approved a plan, then reached evidence review. |
| Model plan revision | Fixture rejected capability expansion, accepted a valid replacement pending owner approval, rejected stale input and enforced two attempts. Live model revision remains open. |
| Live goal timeline | Authenticated Edge edited and approved a goal, then showed worker progress and evidence review via automatic refresh. |
| Recovery after step failure | Local fixture classified resource failure, preserved completed evidence across restart, rejected changing completed steps and required owner approval before resuming within the original deadline. Live model recovery remains open. |
| Read-only goal timeout | Fixture confirmed that the expired result is discarded and the worker retains the execution slot until the underlying callable returns. |
| Multi-capability goals | Authenticated Edge created a goal with two capabilities and criteria, edited its dependency, approved it, and observed both results in the live timeline. |
| Role delegation | Twelve registered role profiles. Fixture tests verified role capability gates, persisted assignments and dependency-only evidence review. |
| Developer workspace | Fixture-based calculator repair passed the trusted test after approval. Verified traversal denial, syntax without execution, revision replay denial and rollback. Live planning and general sandboxed execution are open. |
| Curated context | Local tests passed deduplication, expiry, source scope, byte budget, explicit opt-in and original-message preservation. Edge saved a note. Live retrieval quality remains open. |
| Untrusted retrieved context | API fixtures verified escaped line separators, omission of a stored credential-pattern fixture and exclusion of unrelated project notes. A model fixture emitted action-shaped text, which remained chat output with no task, tool audit or file write. Live model behavior remains open. |
| Computer tools | Provider tests covered previews, scope, grant changes, replay, timeout, stop, scoped DOCX extraction and a real hardware probe. Windows Edge passed local-site navigation, viewport capture and redirect denial. Native desktop launch was fixture-tested. |
| Session and vault | API tests passed tool token isolation across replacement sessions, discard, cross-origin metadata denial, authenticated vault locking and the lock/dispatch race with a mock transport. A locked configured vault denied credential use despite an environment value for the same account. |
| Project access | Authenticated API tests covered permitted project discovery, denied project routes and excluded jobs, schedules and goals after restart. Allowed work completed through the real local worker. |
| Project discovery | Local API fixture created projects only through each scoped store and verified that goals, schedules, jobs, business proposals, developer workspaces and context notes all appear in discovery. |
| Workspace identity | A local Windows filesystem fixture verified that the broker denies an alias with different case and still resolves the correctly spelled project. Case-sensitive filesystems support separate directories for distinct IDs. |
| First-run owner setup | API tests verified setup lockout, incorrect and expired codes, origin checks, one-time use and persisted login. Edge verified the dashboard setup and sign-in with a disposable code. |
| Encrypted SQLite recovery | Offline tests covered authenticated round trip, wrong passphrase, tampering, truncation, SQLite sidecars and preservation of an existing backup. |
| RC11 package | Two local builds matched. Packaged Windows commands restored the encrypted fixture conversation, and staged assets, tools, shutdown and plaintext restore passed. |
| Clipboard and desktop | Local fixtures covered owner sign-in, file scope, preview and one-use approval. Hosted Windows passed Unicode clipboard write/readback with the exclusion format and the native Explorer selection call for a disposable file. |
| Portable browser | Extracted RC12 ran the packaged worker in Edge against a disposable loopback site. Inspection, link following, screenshot and blocked redirect passed. |
| RC13 package | Matching local builds and staged Windows verification passed. After restoring the fixture database, the packaged runtime limited discovery to the allowed project, denied reads and writes for the excluded project, and preserved its stored conversation. |
| Tool history | API tests passed newest-first order, limit, scope, interrupted-line handling and omission of paths, contents and tokens. Authenticated Edge used the real preview, approval and history controls. |
| RC6 package | Two local archives matched. Windows staged dashboard, tool approval, diagnostics, audit history, graceful shutdown, restart and SQLite backup restoration passed. |
| Portable Debian | Windows staging verified all nine declared input SHA-256 values and the GPT/FAT32/ext4/NTFS layout. Hosted CI passed on current head. WSL's registered Ubuntu VHDX is missing and Hyper-V VM enumeration is denied to this account. No ISO was built. Actual ISO reproducibility, VM/firmware boot and removable storage acceptance remain open. |
| Offline runtime | Windows downloaded the real pinned wheels, installed into a fresh CPython 3.12 environment with package indexes disabled, passed dependency and import checks, and initialized SQLite storage. Tampered manifest and package fixtures were denied before environment creation. |
| RC7 package | Two local archives matched. Windows staged dashboard, tools, shutdown and SQLite backup restoration passed. The Windows wheelhouse passed offline installation from an extracted candidate. |
| RC8 package | Two local archives matched. Windows staged startup, assets, tools, shutdown and SQLite backup restoration passed. |
| Authenticated goal UI | Windows Edge completed create, approve, refresh, evidence review and explicit confirmation using the real local API. |
| Project approvals inbox | Authenticated Edge opened a pending goal from the inbox, approved and completed it on the goal screen, and saw the inbox clear. API tests covered pending tasks and invoice drafts, scope, owner access and removal after resolution. No provider action was sent. |
| Saved developer patch review | Authenticated Edge opened a patch from Approvals, reloaded and signed back in, reviewed the saved diff and applied it to a disposable snapshot. API tests verified exact diff reconstruction, cross-project denial and rejection of consumed or stale patches. |
| Pending tool review | Authenticated Edge proposed a disposable file write in Terminal, approved it in Approvals and verified the Terminal audit result. API tests covered no-store responses, project and session scope, expiry, discard and single use. |
| RC14 package | Matching local builds and staged Windows checks passed. Packaged owner initialization and sign-in protected the pending approvals endpoints. The runtime listed original previews, removed resolved requests and rejected replay. Project access, dashboard assets, tool history, shutdown and both SQLite recovery paths passed. |
| Production | Remaining intelligence, isolation, boot and release gates are open. |
