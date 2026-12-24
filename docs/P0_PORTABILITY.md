# P0: topology, occurrence-local instrumentation and shared selection

The implementation targets the existing Python/Tk application. It does not
change `isf_tool/calculation.py` or `isf_tool/thermal.py`, introduce a Maestro
backend, or enable generated thermal execution. Offline preparation is not an
electrical/Spectre validation claim.

## Shared topology

`isf_tool.core.spectre_topology.SpectreTopology(entry, text=None)` owns parsing,
active include/section closure, lexical definitions, source spans, parameters,
formal/actual connections and occurrence paths. `resolve_instance('/A/B/M1')`
and `resolve_instance('A.B.M1')` use the same identity. Identifiers are case
sensitive; keywords and primitive TYPEs are case insensitive. Escaped angle
brackets are normalized, bus formal/actuals are expanded, and iterated instances
are mapped to scalar occurrences and nets before editing.

MOS identity comes from model TYPE (including BSIM3v3/BSIM4/PSP) and recursive
unique-primitive model connectivity. R/L paths prove the roles of the four
external terminals. A port called `d` is not evidence of drain identity.
Supported permutations are reordered in the fixture's **actual connections**,
while the original definition's formal order remains intact. Inventory rows
retain both original connection order and semantic D/G/S/B order.

`generated_fixture(..., text=...)` consumes the supplied effective text for
geometry as well as includes/options. Circuit-parent expressions are evaluated
with a restricted arithmetic evaluator. Unresolved expressions report the
parameter and expression. Multiplicity inherited through the circuit chain is
preserved. Overrides are evaluated in the caller, then callee defaults and
all derived defaults are resolved against those overrides. A shadowed caller
value cannot satisfy an unresolved callee dependency. Model internals retain
their model definitions and equations. Effective intrinsic m includes each
ancestor multiplier once, including when the selected wrapper is copied.

Lexically nested four-terminal wrappers export their visible model/subckt
siblings into the copied wrapper and freeze referenced enclosing parameters at
the selected occurrence. Generated fixtures are reparsed and their effective
w/l/m/nf are compared against the source before setup can report success.
Dynamic templates copy the selected root model's reachable declaration owners;
unused circuit definitions and their local includes remain excluded.

The parser hashes the original bytes of each Spectre dependency, including
legacy comments that do not decode as UTF-8. Syntax caches are keyed by content,
not filesystem timestamps. Repeated binds cannot retain a changed include AST.

## Instrumentation

```python
plan = plan_instance_instrumentation(tree, '/A/B/M1',
    {'p': 'BUFFER.out', 'n': '0'}, names={
        'probe': 'V_ISF_DRAIN', 'node': 'ISF_DRAIN',
        'injection': 'I_ISF_INJECT'})
manifest = materialize_patch(plan, tree, destination)
```

The plan records the exact source span, dependency hash and selected occurrence.
Only the ancestor master chain is cloned and rebound. Other instances of each
master retain their original connections. Included circuit definitions are
rendered into the private unit; external PDK includes keep absolute paths and
active sections. A stale plan, collision or instrumentation outside the selected
occurrence fails. The executor patches analysis statements by source spans and
supports continued or unparenthesized headers and custom analysis instance names.

Output P/N is independent of the selected MOS drain and may use a hierarchical
net or ground. Injection remains D to S at the selected device. The replica's
PAC source is placed at the recursively identified MOS primitive. Inline aliases
and direct-model noise traces remain distinct from the ordinary private wrapper.
Main-netlist materialization retains the original inline headers, including
unselected definitions. Only the dynamic injected model is intentionally an
ordinary subcircuit, with an explicit intrinsic contributor path.

## Shared selection contract

```python
from isf_tool.core.component_selection import (
    discover_components, selection_request, resolve_selection, apply_selection)

catalog = discover_components(spec, provider=tree)
request = selection_request(spec, catalog=catalog)
selection = resolve_selection(request, {
    'gm.target': '/A/B/M1', 'output.p': 'BUFFER.out', 'output.n': '0'})
updated_spec = apply_selection(spec, selection, provider=tree)
```

`formats/isf-selection.schema.json` retains the original selection contract and
adds optional `gm.parameter_sources` evidence. SelectionRequest has `roles` and `candidates`, without
the report-only `role/current/required` fields. Results include formal/local/
resolved terminals. Catalog identity includes the complete Spectre dependency
hashes; apply rejects stale spec, stale source and forged terminal evidence.

Existing Maestro mapping reports expose the same request/catalog. Tk consumes
that request for selection and keeps its existing mapping-overrides persistence.
The main form provides an editable path, hierarchy tree, independently editable
output P/N, and a post-binding model/terminal/geometry card. Only ambiguous or
missing roles need user input; no modal reconfirmation was added.

## Silent-error policy

- Raw traces must share an origin, have finite strictly increasing coordinates,
  cover the complete period and close at its measured endpoints. The sampler
  neither adds a sample at T nor replaces its value with the first sample.
  Exported PWL metadata retains the common origin and raw coverage.
- Missing `int_d/int_s` is an error unless terminal/model evidence explicitly
  proves the corresponding access resistance is zero. Missing data is not
  interpreted as a physical elimination.
- Automatic pairing checks lexical definition identity, model type/chain, effective primitive w/l/m/nf, inherited
  multiplicity, common S/B and cross-coupled D/G bias topology. A mismatch keeps
  the single-device result. Per-point private manifests recheck that evidence.
  Export, canonical recomputation, harmonic presentation and Tk preserve the
  single-device policy; they cannot silently duplicate its PSD into a peer.

## Explicit limits

Three/five-terminal macros, multiple intrinsic MOS primitives, unproven terminal
connectivity and unsupported conditional elaboration are rejected. A manually
selected primitive whose model is lexical to a wrapper is rejected with an
instruction to select the four-terminal wrapper; it is never lifted into an
incorrect model scope. A lexical wrapper whose name shadows an existing root model is rejected with
its specific promotion conflict; it is never duplicated under that root name.
Models that require extra implicit global bias nodes need a manual reference. The evaluator does not interpret arbitrary functions,
statistical/Monte-Carlo context or native config/CDF semantics.

Pair topology evidence is conservative. It does not establish load symmetry,
waveform symmetry, startup equivalence or statistical independence by simulation.
F04 external versus intrinsic injection equivalence, phase-candidate correctness,
convergence and PSF numerical precision remain physical validation work. The
existing optional thermal family/version and passive-root coverage restrictions
remain in place. The dependency manifest covers Spectre includes; transitive
Verilog-A compiler dependencies are not a new supported contract in P0.

## Regression commands

Use a task-owned existing TMPDIR and `PYTHONDONTWRITEBYTECODE=1`.

```sh
python -m unittest discover -s tests
node --test tests/*.js
# With a display of your own:
DISPLAY=:N ISF_GUI_TEST=1 python -m unittest discover -s tests
python scripts/check_portability_audit.py --out AUDIT_OUTPUT
python scripts/check_portability_corpus.py --corpus EXISTING_CORPUS --out CORPUS_OUTPUT [--cases N]
```

The audit command checks 76 portability observations against P0 expectations. Its
annotations distinguish fixed behavior, explicit rejection and deferred thermal/
capability boundaries. `tests/test_p0_review_regressions.py` additionally covers the four review
counterexamples through resolved geometry, selector choices, DC fixture parsing,
dynamic replica parsing, inline trace contracts and final main-netlist receipts.
It also checks scoped same-spelled models, caller shadowing, unresolved overrides,
local includes, reachable sibling models and inherited multiplicity.
The corpus command takes a folder of `<id>/tb.scs` netlists and exercises each root and
its core-device fixtures, plus selector, plan, private write and source-byte hash
checks. Neither command invokes Spectre or modifies the source corpus/PDKs.

## Private write validation and geometry evidence

Model edits carry `(source file, start, end, replacement)` identities. Edited
include branches are expanded in their active sections; all other copied
`include`/`ahdl_include` statements point to their original absolute paths.
Original dependency files remain read-only. Unmatched or overlapping edits fail.
This includes local, lexical and transitive model declarations, independently
of each source file's offsets.

Every private netlist writer uses `private_validation`: parse at the destination,
validate the intended occurrence set/connectivity/parameters, write, re-read the
actual file and dependency hashes, then repeat validation. This covers the main
instrumented tree and its final analysis pass, generated fixture, dynamic
replica, DC samples, analysis-only thermal copies and operating-point writes.
Main writes compare every occurrence, allowing only the selected ancestor master
rebinding and selected drain split. The drain split changes its port index and
propagates through each descendant's formal bindings. Local terminal identities
are also compared, preserving legal shared D/G nets and detecting pin swaps
hidden by shorted external nodes. Resolved leaf model declarations are compared
in full, including opaque bin content and lexical model lookup, across main,
analysis-only and MOS-copy validation. MOS copies compare the complete selected
model subtree against independent formal D/G/S/B connections (so shorted VCO
source/body nodes cannot mask a swapped fixture pin), geometry, and exactly one
unit PAC source at the primitive. Analysis-only copies preserve all devices.
Operating-point restoration remains an authorized parameter change and checks
the final parsed bytes against the preview hash.

Preflight validates fixture text under a distinct private pathname, never under
the original directory. Materialization supplies the actual destination to
`generated_fixture(..., destination=...)`, which writes and re-reads it before
returning success. A missing dependency or malformed boundary cannot produce a
successful setup or preparation result.

Selector bindings and the Tk card use `effective_mos_parameters`, including
w/l/m/nf and additional intrinsic parameters (for example ad/as/pd/ps). Parameter
source records retain expressions, occurrence paths and dependencies, marking
instance assignments, defaults and parent expressions. Inherited m records its
factors. Forwarding a default preserves its origin; derived defaults retain
their override dependencies. These records are included in catalog/selection
hashes and the existing anti-forgery check.

`tests/test_p0_private_writes.py` adds relative and absolute internal includes,
transitive sectioned includes, all four private preparation paths, effective
defaults/overrides/extra dimensions, derived-default/inherited-m provenance,
untargeted mutations, passive additions, swapped pins, missing dependencies,
out-of-file edits and corruption of actual written bytes. The Tk regression
checks visible effective values and origin labels. Existing preservation tests
now use syntactically valid synthetic models rather than mocking out the model
that the final parser must resolve. No Spectre execution is claimed.

The final review regressions cover tied D/G primitive and wrapper instances,
permuted wrapper ports, nested targets, local S/B swaps hidden by ground ties,
shared and binned model mutations, lexical declarations, fixture model changes
and dynamic replica model changes.
