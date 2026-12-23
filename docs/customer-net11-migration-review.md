# CustomerService .NET 11 candidate: review and release gates

This proposal migrates only the Customer runtime and the compatible dependency/test harness.
No Customer, Company or Address service behavior, authorization, cache, EF migrations,
serializer 13.0.3 oracle, or focused test identities are rewritten. The native tests remain
required and are not presumed to pass.

The four previously approved focused manifests and all historical verifier modules are
retained verbatim. The new `*-focused-net11-manifest.json` profiles retain every active
identity/policy field and the original active path order. Their exact digests, archive digest,
predecessor index and current inventory are anchored as literals in the versioned
`customer_net11_successor.py` review root. The latter intentionally cannot be self-hashed:
the immutable candidate diff and independent review are its external trust anchor.
No live data or production deployment grant is used.

The predecessor index covers all files of the exact base and its two frozen dependencies.
Only changed historical bytes are separately archived; unchanged bytes must match their
original SHA-256. The original verifier authenticates the reconstructed predecessor.
The original optional-contact control harness is run unchanged on that predecessor and
new adversarial controls run on the current successor. No historical result is a substitute
for current runtime evidence. A modified archive, manifest, input roster, source file, or
unlisted buildable file must fail admission.

The dependency successor introduces shared IAM, diagnostics, middleware and logging changes;
review these independently together with the Customer authentication and privacy contracts.
Before merge: run ordinary PR validation, all focused workflows, both optional-contact
groups, Address and Company cases, full solution/coverage, current restore and build without
warnings, vulnerability scan, and an actual container startup using the signed-off dependency
versions. Recheck the deployment gate, obtain independent review, and preserve exact CI
evidence. No production rollout is authorized by this proposal.


## Native restore feedback (PR 119, initial head 29e09b3)

All five native focused/ordinary workflows reached SDK 11 restore after strict successor
admission. They reported NU1510 for two redundant framework-provided package references
(cache and logging abstractions in the Data project), and NU1903 for a high severity
YamlDotNet 16.3.0 advisory. Removed the redundant package references and updated the
test-only YamlDotNet dependency to 18.1.2, the first patched version specified in
[GHSA-r5w3-c3gf-w53h](https://github.com/advisories/GHSA-r5w3-c3gf-w53h); no warnings
were suppressed or guards relaxed. All five require fresh native CI on the resulting
exact candidate. The predecessor archive/index remain byte-identical.

## Exact email result display evidence (head 939395d)

Email workflow run 51229209168 tested all 77 cases successfully with SDK11; the
historical display-name gate then refused five cases. Original artifact 17618718550
SHA-256 `4757c52b11a548b445c4119ab0892a8d5565a51a612add49cfe3e33dcf0a782f`,
TRX SHA-256 `fa3f517a0275b2e6915058b740ec19b7634db21044669991e825175dbf385d4e`.
All 77 original GUIDs exactly match, 72 labels match byte-for-byte; the remaining
five display the same two Deseret Unicode scalars literally rather than as escaped
UTF-16 surrogate pairs. Admit only the observed five exact old/new label tuples,
keyed to their original unchanged GUID. The historical selected roster and old
manifests are unmodified. The successor also requires exact compiled class, method,
and Release/net11.0 Customer test DLL for all 77 cases. All outcome, count and
execution joins remain mandatory. Fresh native CI on the changed candidate is
required; the observed run's 77 passes do not make the new head a native pass.

## Full native suite feedback (head 939395d)

The exact ordinary SDK11 job passed guarded restore/build, the ten optional-contact
boundary facts and two comparison cases, and 1167 of 1168 full tests. The single
failure was padded LastName search (expected one target, returned two). A terminal
URI-encoded space dropped by TestServer explains the exact decoy: its computed
FullName contains the leading separator but not the trailing padded space.
Consistent with independently observed TestServer transport behavior in other
.NET11 migrated services, the fixture URI helper retains the encoded query literal
before an ignored parameter; all prior expected search counts/results are unchanged.
The original cases now inspect the actual EF ILIKE parameter. A separate real
Kestrel raw socket, bound to an explicit ephemeral loopback endpoint, sends the
same authorized query ending in encoded space without a sentinel and asserts the
same one target plus exact database parameter and unchanged persisted graph.
No Customer application query, binding, or repository behavior is changed.
The separate native literal-search workflow captures original TRX evidence quickly;
all ordinary and focused validations still must pass freshly.

## Exact no-publication Docker startup proof

The actual API Dockerfile now pins official Microsoft MCR SDK 11.0.101 and
ASP.NET 11.0.1 multiarch manifest digests, observed from registry metadata.
The new PR-only container smoke workflow admits the exact candidate/dependency
tree and runs its real nonroot entrypoint, not an SDK substitute. Its isolated
runner network uses immutable PostgreSQL and Redis image digests; neither
publishes ports. A separate disposable fixture executable applies the actual
Customer migrations and one synthetic row, then the API uses a SELECT-only
database login and a one-use fixture JWT/key. Require anonymous liveness and
all sanitized readiness checks (including PostgreSQL and Redis), unauthenticated
Customer denial, authorized exact synthetic Customer projection without private
fields, and unchanged database snapshot. No image publication, production IAM,
deployment gate or real customer data are used.

Initial actual Docker workflow run 51234661592 successfully built the immutable
Customer API image and inspected the exact .NET11.0.1 runtimes; the separate
seed utility then failed compilation with MSB3277/CS1705 because its transitive
EF Core 10.0.15 assembly selection conflicted with the real Data project
10.0.16. Explicitly align only the fixture's Core, Relational and Abstractions
references to 10.0.16. Do not suppress assembly warnings or claim startup until
a fresh actual container health proof succeeds.
