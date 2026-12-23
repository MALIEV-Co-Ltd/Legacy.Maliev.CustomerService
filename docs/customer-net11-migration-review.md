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
