from __future__ import annotations

import sys

from .cuda_catalog import create_cuda_course
from .linux_catalog import create_linux_course
from .machine import collect_machine_profile
from .schemas import CommandSpec, Course, ExpectedFile, MachineProfile, Project, TestFile


def _commands(prefix: str, test_name: str, test_purpose: str, guidance: str) -> list[CommandSpec]:
    return [
        CommandSpec(
            id=f"{prefix}-python",
            title="Verify Python",
            purpose="Confirms the interpreter for this project is available.",
            executable=sys.executable,
            args=["--version"],
            failure_guidance="Restart Journey from an environment with Python 3.11 or newer.",
            kind="environment",
        ),
        CommandSpec(
            id=f"{prefix}-tests",
            title="Run project tests",
            purpose=test_purpose,
            executable=sys.executable,
            args=[f"{{tests_dir}}/{test_name}", "{workspace}"],
            timeout_seconds=60,
            failure_guidance=guidance,
            kind="test",
        ),
    ]


def _c_commands(prefix: str, test_name: str, test_purpose: str, guidance: str) -> list[CommandSpec]:
    return [
        CommandSpec(
            id=f"{prefix}-compiler",
            title="Verify the C toolchain",
            purpose="Confirms a C11 compiler is available on PATH.",
            executable="cc",
            args=["--version"],
            platforms=["linux", "darwin"],
            failure_guidance=(
                "Install a C toolchain providing `cc` (GCC or Clang), then restart Journey "
                "from a terminal where the compiler is on PATH."
            ),
            kind="environment",
        ),
        CommandSpec(
            id=f"{prefix}-tests",
            title="Build and run integration tests",
            purpose=test_purpose,
            executable=sys.executable,
            args=[f"{{tests_dir}}/{test_name}", "{workspace}", "{tests_dir}"],
            timeout_seconds=90,
            platforms=["linux", "darwin"],
            failure_guidance=guidance,
            kind="test",
        ),
    ]


def _file(path: str, purpose: str, language: str = "python") -> ExpectedFile:
    return ExpectedFile(path=path, purpose=purpose, language=language)


def create_builtin_courses(profile: MachineProfile | None = None) -> list[Course]:
    machine = profile or collect_machine_profile("Journey built-in course catalog.")
    return [
        _systems_course(machine),
        _simulation_course(machine),
        _ml_course(machine),
        _c_course(machine),
        create_linux_course(machine),
        create_cuda_course(machine),
    ]


def _systems_course(machine: MachineProfile) -> Course:
    return Course(
        id="builtin-systems-algorithms-v1",
        title="Algorithms for Reliable Systems",
        topic="Data structures and systems design",
        description=(
            "Build an eviction cache, dependency scheduler, and consistent hash ring while "
            "reasoning about invariants, complexity, determinism, and failure modes."
        ),
        learner_assumptions=[
            "Comfortable writing Python classes and functions.",
            "Familiar with dictionaries, sets, and basic asymptotic complexity.",
            "Ready to derive implementation invariants from behavioral requirements.",
        ],
        machine_profile=machine,
        generator="journey:builtin-catalog-v1",
        projects=[
            Project(
                id="systems-lru",
                title="An O(1) LRU Cache",
                summary="Design a bounded cache whose lookup, update, and eviction operations remain constant-time.",
                theory_markdown="""# State, policy, and invariants

A cache combines a key-value store with an **eviction policy**. Least-recently-used
eviction sounds simple, but a straightforward list makes either lookup or recency updates
linear in the cache size. The standard design combines a hash map with a doubly linked
ordering. The map answers “where is this key?” in expected constant time; the linked
structure moves and removes known nodes without searching.

## Define the invariant first

At every public method boundary, each cached key must appear exactly once in the map and
exactly once in the recency ordering. The front and back of that ordering need explicit
meaning—choose most-recent or least-recent and keep it consistent. Updating an existing key
must not create a second node. Reading a key is a mutation of policy state even though its
value does not change.

## Boundary behavior

Capacity zero, repeated writes, missing reads, and eviction followed by reinsertion are not
side cases to bolt on later; they reveal whether the invariant is real. Sentinel nodes can
remove special branches for empty and one-element lists. Before coding, write down which
pointer assignments detach a node and which insert it.

## Complexity as a requirement

“Usually fast” is different from O(1). Any scan over cache entries violates the contract.
Your implementation should be explainable as a fixed number of dictionary operations and
pointer rewrites per method, independent of capacity.
""",
                requirements_markdown="""## Implement `lru_cache.py`

Create `LRUCache(capacity)` with:

- `put(key, value)`: insert or update a value and mark it most recently used;
- `get(key)`: return its value and mark it most recently used, or return `None`;
- `__len__()`: return the current number of entries.

When insertion exceeds capacity, evict exactly the least recently used entry. Capacity must
be non-negative; reject negative values with `ValueError`. Capacity zero stores nothing.

Do not use `collections.OrderedDict`, `functools.lru_cache`, or a scan over entries. Implement
the recency structure yourself. Add `DESIGN.md` documenting your ordering convention, core
invariant, and why each public operation is O(1).
""",
                expected_files=[
                    _file("lru_cache.py", "Your cache and recency data structure."),
                    _file("DESIGN.md", "Invariant and complexity analysis.", "markdown"),
                ],
                test_files=[TestFile(path="test_lru.py", content=_TEST_LRU)],
                commands=_commands(
                    "systems-lru",
                    "test_lru.py",
                    "Checks eviction order, updates, edge cases, and the public API.",
                    "Trace the recency ordering after each operation. Updating or reading a key must move the existing node rather than duplicate it.",
                ),
                estimated_minutes=100,
                environment_depth="introductory",
            ),
            Project(
                id="systems-scheduler",
                title="A Deterministic Dependency Scheduler",
                summary="Turn a dependency graph into a stable execution order and report invalid graphs precisely.",
                theory_markdown="""# Dependencies form a directed graph

A build target, workflow step, or data transformation can run only after its prerequisites.
Representing tasks as vertices and prerequisites as directed edges exposes the central
question: does a valid ordering exist? A **topological order** exists exactly when the graph
is acyclic.

## Kahn's algorithm

Count each task's unmet prerequisites. Tasks with count zero are ready. Removing a ready
task conceptually removes its outgoing edges; any dependent whose count reaches zero becomes
ready in turn. If tasks remain after the ready set empties, those tasks participate in or
depend on a cycle.

## Determinism is an engineering feature

Many topological orders may be correct. Build systems and test pipelines benefit from stable
output: identical input should produce identical ordering across runs and machines. Use a
lexicographically ordered ready structure instead of relying on set or dictionary iteration.
This changes the ready operation from O(1) to O(log V), but buys reproducibility.

## Validate the model

An undeclared prerequisite is usually a configuration error, not a task to invent silently.
Separate graph validation from traversal so error behavior is intentional. Preserve the
caller's data rather than deleting edges from it in place.
""",
                requirements_markdown="""## Implement `scheduler.py`

Implement `topological_order(tasks)` where `tasks` maps each task name to a set of prerequisite
task names. Return every task exactly once, with prerequisites before their dependents.

Requirements:

- choose the lexicographically smallest currently-ready task;
- return `[]` for an empty graph;
- raise `ValueError` containing `unknown dependency` for undeclared prerequisites;
- raise `ValueError` containing `cycle` when no complete ordering exists;
- do not mutate the supplied dictionary or sets.

In `ANALYSIS.md`, derive the time and space complexity and explain why deterministic ordering
is useful in production systems.
""",
                expected_files=[
                    _file("scheduler.py", "Deterministic topological scheduling implementation."),
                    _file("ANALYSIS.md", "Correctness and complexity argument.", "markdown"),
                ],
                test_files=[TestFile(path="test_scheduler.py", content=_TEST_SCHEDULER)],
                commands=_commands(
                    "systems-scheduler",
                    "test_scheduler.py",
                    "Checks stable ordering, graph validation, cycle detection, and input preservation.",
                    "Inspect indegree updates and the ready queue. If output is valid but unstable, the ready structure is not ordered.",
                ),
                estimated_minutes=110,
                environment_depth="intermediate",
            ),
            Project(
                id="systems-hash-ring",
                title="Consistent Hashing Under Churn",
                summary="Implement a virtual-node hash ring and measure how membership changes remap keys.",
                theory_markdown="""# Partitioning without global remapping

Modulo partitioning maps a key with `hash(key) % node_count`. It is balanced when hashes are
uniform, but changing the node count changes the divisor and remaps most keys. Distributed
caches and sharded stores often need a stronger property: membership changes should move only
a bounded fraction of keys.

Consistent hashing places both keys and nodes in a circular hash space. A key belongs to the
first node clockwise from its position. Adding a node captures only the preceding interval;
removing one hands its interval to its successor.

## Virtual nodes

A single position per physical node can produce severe imbalance. Virtual nodes give each
physical node many positions around the ring. More positions generally improve balance but
consume memory and make membership updates more expensive. The hash function and token format
must be deterministic—Python's built-in string hash is intentionally randomized between
processes and is unsuitable.

## Reasoning about churn

Correctness includes more than returning a node. Existing keys should remain stable when no
membership changes occur, duplicate additions should be harmless, and removing the final node
should restore the empty-ring behavior. Instrumenting key movement turns the algorithm's
promise into something measurable.
""",
                requirements_markdown="""## Implement `hash_ring.py`

Create `HashRing(nodes=(), virtual_nodes=64)` with:

- `add_node(name)` and `remove_node(name)`;
- `get_node(key)`, returning a node name or `None` for an empty ring;
- deterministic tokens produced with a standard-library cryptographic hash;
- `ValueError` when `virtual_nodes` is less than one.

Adding a node already present and removing a missing node must be no-ops. Use sorted tokens
and binary search rather than scanning the full ring for each lookup.

Create `REPORT.md` with a small experiment over at least 10,000 keys. Report load distribution
before and after adding one node and the fraction of keys that moved.
""",
                expected_files=[
                    _file("hash_ring.py", "Virtual-node consistent hash ring."),
                    _file("REPORT.md", "Distribution and key-movement experiment.", "markdown"),
                ],
                test_files=[TestFile(path="test_hash_ring.py", content=_TEST_HASH_RING)],
                commands=_commands(
                    "systems-ring",
                    "test_hash_ring.py",
                    "Checks determinism, membership operations, distribution, and bounded key movement.",
                    "Use deterministic digest bytes, keep ring tokens sorted, and wrap lookups from the largest token to the first.",
                ),
                estimated_minutes=140,
                environment_depth="advanced",
            ),
        ],
    )


def _simulation_course(machine: MachineProfile) -> Course:
    return Course(
        id="builtin-discrete-event-simulation-v1",
        title="Discrete-Event Simulation Engineering",
        topic="Modeling and simulation",
        description=(
            "Build a deterministic event engine, validate a queueing model, and design statistically "
            "sound replicated experiments using only the Python standard library."
        ),
        learner_assumptions=[
            "Comfortable with Python classes, functions, and probability basics.",
            "Understands averages and random sampling.",
            "Wants to distinguish simulation mechanics from model assumptions.",
        ],
        machine_profile=machine,
        generator="journey:builtin-catalog-v1",
        projects=[
            Project(
                id="sim-event-engine",
                title="A Deterministic Event Engine",
                summary="Implement simulation time, stable event ordering, cancellation, and bounded execution.",
                theory_markdown="""# Time advances by events

A discrete-event simulation does not update every possible instant. It jumps directly from
one scheduled event to the next, making sparse systems efficient. The engine maintains a
future-event list ordered by simulation time, removes the earliest event, advances the clock,
and dispatches it.

## Stable ordering is part of the model

Two events can share a timestamp. Their order can change outcomes when one releases a resource
that another requests. Heap implementations therefore need a monotonic sequence number as a
secondary key. Comparing arbitrary payloads is both unstable and often invalid.

## Simulation time is not wall time

No sleeping is required. The clock is a numeric model variable. Scheduling an event in the
past violates causality and should fail immediately. A run horizon should leave later events
queued rather than discarding them.

## Engine versus model

The engine knows time, ordering, and events; it should not know customers, servers, packets, or
factories. Keeping model state outside the engine makes the scheduler reusable and testable.
""",
                requirements_markdown="""## Implement `event_engine.py`

Create an `EventEngine` with:

- read-only `now`, initially `0.0`;
- `schedule(delay, kind, payload=None)` returning a unique integer event id;
- `cancel(event_id)` returning whether a pending event was cancelled;
- `run(until=None)` returning dispatched events as `(time, kind, payload)` tuples;
- `__len__()` returning the number of pending, non-cancelled events.

Reject negative delays. Preserve insertion order for equal timestamps. `run(until=t)` must
dispatch events through `t`, leave later events pending, and never move time backwards.
Cancelled events must never be returned.

Document the event-list invariant and cancellation strategy in `ENGINE.md`.
""",
                expected_files=[
                    _file("event_engine.py", "Reusable future-event-list engine."),
                    _file("ENGINE.md", "Engine invariants and design decisions.", "markdown"),
                ],
                test_files=[TestFile(path="test_event_engine.py", content=_TEST_EVENT_ENGINE)],
                commands=_commands(
                    "sim-engine",
                    "test_event_engine.py",
                    "Checks time progression, stable ties, cancellation, horizons, and causality.",
                    "Keep a sequence counter in each heap entry and skip cancelled ids when popping.",
                ),
                estimated_minutes=120,
                environment_depth="introductory",
            ),
            Project(
                id="sim-single-server",
                title="A Single-Server Queue",
                summary="Model arrivals and service, then derive waiting-time, utilization, and queue-length metrics.",
                theory_markdown="""# Turn assumptions into state transitions

A single-server queue has two event types: arrivals and departures. An arrival starts service
immediately if the server is idle; otherwise it joins a FIFO queue. A departure releases the
server and starts the next waiting job, if any.

The model state should make every transition explicit: current time, server status, waiting
customers, arrival timestamps, accumulated busy time, and area under the queue-length curve.
Metrics are consequences of transitions, not values to estimate afterward from incomplete logs.

## Time-weighted statistics

Average queue length is not the arithmetic mean of queue lengths observed at events. Long
intervals must count more than short ones. Before each transition, accumulate
`previous_queue_length * elapsed_time`. Divide the final area by the observation horizon.

## Validate before trusting

Hand-computable traces catch errors hidden by large random runs. For deterministic arrivals
at 0, 1, and 2 with service time 2, write the complete timeline before coding. Conservation
checks—arrivals equal completed plus remaining—are useful invariants.
""",
                requirements_markdown="""## Implement `queue_model.py`

Implement `simulate(arrival_times, service_times)` for one FIFO server. Inputs are equal-length
sequences; arrivals are non-negative and sorted; service times are positive. Raise `ValueError`
for invalid inputs.

Return a dictionary containing:

- `departure_times`: one value per customer;
- `waiting_times`: time from arrival until service begins;
- `mean_wait`;
- `max_queue_length`;
- `utilization`: busy time divided by final departure time;
- `mean_queue_length`: time-weighted waiting-queue length.

An empty input should return empty lists and zero-valued metrics. Do not use an external
simulation library. Add `VALIDATION.md` containing one hand-worked trace.
""",
                expected_files=[
                    _file("queue_model.py", "Deterministic FIFO queue simulation."),
                    _file("VALIDATION.md", "Hand-worked trace and conservation checks.", "markdown"),
                ],
                test_files=[TestFile(path="test_queue_model.py", content=_TEST_QUEUE_MODEL)],
                commands=_commands(
                    "sim-queue",
                    "test_queue_model.py",
                    "Checks deterministic timelines, metrics, empty inputs, and validation.",
                    "Draw the arrival/departure timeline and update time-weighted queue area before each state transition.",
                ),
                estimated_minutes=150,
                environment_depth="intermediate",
            ),
            Project(
                id="sim-experiments",
                title="Replications and Confidence Intervals",
                summary="Separate random streams, run reproducible replications, and quantify Monte Carlo uncertainty.",
                theory_markdown="""# A simulation output is an estimator

One stochastic run is one sample from a distribution of possible runs. Reporting it as the
answer confuses process variability with evidence. Independent replications produce a sample
of run-level metrics from which uncertainty can be estimated.

## Reproducibility and independence

Every replication needs an explicit seed. A local `random.Random(seed)` avoids contaminating
or depending on global random state. Record seeds with results so anomalies can be replayed.
Using the same random stream for unrelated mechanisms can introduce accidental correlation;
larger models often split streams by purpose.

## Confidence intervals

For replication means that are approximately normal, a 95% interval is
`mean ± t * sample_standard_deviation / sqrt(n)`. Small samples require a Student-t critical
value rather than 1.96. This course supplies a compact critical-value table so you can focus
on experimental reasoning.

## Stopping rules

Precision should be planned. An adaptive experiment can add batches until the relative
half-width falls below a target, but it also needs minimum and maximum replication counts and
clear behavior near a zero mean.
""",
                requirements_markdown="""## Implement `experiments.py`

Implement:

- `confidence_interval(values, confidence=0.95)` returning `(mean, low, high)` using sample
  standard deviation and the supplied 95% t critical values for 2–30 samples, then 1.96;
- `run_replications(model, seeds)` calling `model(random.Random(seed))` once per seed and
  returning results in seed order without changing global random state;
- `required_replications(stddev, absolute_half_width, confidence=0.95)` using a normal
  approximation and rounding upward.

Reject fewer than two values for an interval, non-95% confidence for this implementation,
non-positive precision, and negative standard deviation. Create `EXPERIMENT.md` describing
how you would choose seeds and detect inadequate precision.
""",
                expected_files=[
                    _file("experiments.py", "Replication and uncertainty utilities."),
                    _file("EXPERIMENT.md", "Experimental design and stopping rationale.", "markdown"),
                ],
                test_files=[TestFile(path="test_experiments.py", content=_TEST_EXPERIMENTS)],
                commands=_commands(
                    "sim-experiments",
                    "test_experiments.py",
                    "Checks statistics, validation, deterministic seeds, and global RNG isolation.",
                    "Use sample variance with n-1 in the denominator, a local Random per seed, and math.ceil for replication counts.",
                ),
                estimated_minutes=150,
                environment_depth="advanced",
            ),
        ],
    )


def _ml_course(machine: MachineProfile) -> Course:
    return Course(
        id="builtin-ml-first-principles-v1",
        title="Machine Learning from First Principles",
        topic="Optimization and supervised learning",
        description=(
            "Implement numerical primitives, linear regression, and logistic classification "
            "without a framework so every gradient, loss, and convergence decision is visible."
        ),
        learner_assumptions=[
            "Comfortable with Python functions and algebra.",
            "Familiar with vectors, derivatives, and averages.",
            "No NumPy or machine-learning framework is required.",
        ],
        machine_profile=machine,
        generator="journey:builtin-catalog-v1",
        projects=[
            Project(
                id="ml-linalg",
                title="Numerical Primitives with Shape Contracts",
                summary="Build vector and matrix operations with explicit validation and numerical tests.",
                theory_markdown="""# Shapes are part of the type

Machine-learning code manipulates arrays whose dimensions carry meaning: examples, features,
classes, and parameters. Plain Python lists do not encode that meaning, so operations must
validate rectangularity and compatible dimensions explicitly.

## Small primitives, strong contracts

A dot product requires equal vector lengths. Matrix-vector multiplication requires each row
width to match the vector. Transposition requires a rectangular matrix. Silent truncation via
`zip` is especially dangerous because plausible numbers can emerge from invalid inputs.

## Floating-point comparison

Binary floating point cannot represent most decimal fractions exactly. Tests should compare
with tolerances rather than exact equality, while still rejecting materially wrong values.
Numerically stable implementations also avoid unnecessary intermediate values and define
behavior for empty shapes.

## Why begin without NumPy

Production ML should normally use optimized array libraries. Implementing the primitives once
exposes shape reasoning and computational cost. You will later recognize which loops a tensor
library is executing and why vectorized kernels matter.
""",
                requirements_markdown="""## Implement `linalg.py`

Implement:

- `dot(left, right)`;
- `matvec(matrix, vector)`;
- `transpose(matrix)`;
- `mean_squared_error(actual, predicted)`;
- `add_scaled(vector, direction, scale)`.

Accept integers or floats and return numeric results without mutating inputs. Raise `ValueError`
for incompatible shapes, ragged matrices, empty MSE inputs, or mismatched target lengths.
Define `transpose([])` as `[]`.

In `SHAPES.md`, state each operation's input/output shape and derive its time complexity.
Do not use NumPy or another numerical package. Use ordinary Python arithmetic and return new
lists rather than aliases to either input. Preserve row order in all matrix operations.
Numerical tests will use tolerance-based comparison, but shape validation must be exact and
must happen before partial output is returned.
""",
                expected_files=[
                    _file("linalg.py", "Validated vector and matrix primitives."),
                    _file("SHAPES.md", "Shape contracts and complexity derivations.", "markdown"),
                ],
                test_files=[TestFile(path="test_linalg.py", content=_TEST_LINALG)],
                commands=_commands(
                    "ml-linalg",
                    "test_linalg.py",
                    "Checks numerical results, shape errors, empty behavior, and input immutability.",
                    "Validate complete shapes before computing; do not rely on zip when mismatched lengths should fail.",
                ),
                estimated_minutes=110,
                environment_depth="introductory",
            ),
            Project(
                id="ml-regression",
                title="Linear Regression by Gradient Descent",
                summary="Derive and implement batched gradients, convergence tracking, and feature standardization.",
                theory_markdown="""# Learning as optimization

Linear regression predicts `w · x + b`. Mean squared error measures the average squared
residual. Differentiating that loss gives a gradient for every weight and the bias; gradient
descent moves parameters opposite that gradient.

## Scale controls optimization

If one feature ranges near 1 and another near 100, their gradients have very different
magnitudes. A learning rate safe for one may diverge for the other. Standardization subtracts
the training mean and divides by training standard deviation, producing comparable scales.
Statistics must come from training data and be reused for later predictions.

## Observe convergence

Optimization code should expose a loss history. A decreasing loss is not a proof of correctness,
but exploding or oscillating values quickly reveal sign and scale errors. Stopping can use a
fixed iteration budget for reproducibility or a tolerance on improvement.

## Guard against leakage

Fitting preprocessing statistics on evaluation examples leaks information. Encapsulate learned
means, scales, weights, and bias in a model returned by `fit`, and make `predict` consume that
model without refitting anything.
""",
                requirements_markdown="""## Implement `linear_regression.py`

Implement `fit(features, targets, learning_rate=0.05, iterations=1000)` and
`predict(model, features)`.

`fit` must:

- validate a non-empty rectangular feature matrix and matching targets;
- standardize each feature, treating zero-variance features with scale `1.0`;
- initialize weights and bias to zero;
- use full-batch mean-squared-error gradients;
- return a dictionary with `weights`, `bias`, `means`, `scales`, and `loss_history`;
- avoid mutating caller data.

`predict` applies stored preprocessing and returns one prediction per row. Create `DERIVATION.md`
showing the gradients for weights and bias and explaining the factor of two in MSE.
""",
                expected_files=[
                    _file("linear_regression.py", "Training and inference implementation."),
                    _file("DERIVATION.md", "Gradient derivation and convergence notes.", "markdown"),
                ],
                test_files=[TestFile(path="test_regression.py", content=_TEST_REGRESSION)],
                commands=_commands(
                    "ml-regression",
                    "test_regression.py",
                    "Checks fitting, prediction, convergence, scaling, and validation.",
                    "Recheck the average gradient, its sign, and whether prediction reuses the training means and scales.",
                ),
                estimated_minutes=180,
                environment_depth="intermediate",
            ),
            Project(
                id="ml-logistic",
                title="A Numerically Stable Logistic Classifier",
                summary="Train a probabilistic binary classifier and evaluate it beyond raw accuracy.",
                theory_markdown="""# Scores become probabilities

Logistic regression computes a linear score and maps it through the sigmoid function. The
result is interpretable as a class-one probability under the model. Cross-entropy penalizes
confident wrong predictions much more strongly than uncertain ones and yields a convenient
gradient: predicted probability minus target.

## Numerical stability

Directly evaluating `exp(-score)` overflows for a large negative score. A branch-stable
sigmoid evaluates an equivalent expression using an exponent with non-positive argument.
Cross-entropy also needs probabilities clipped away from exactly zero and one before taking
logarithms.

## Metrics encode decisions

Accuracy can hide failure on imbalanced data. A confusion matrix separates true positives,
false positives, true negatives, and false negatives. Precision asks how trustworthy positive
predictions are; recall asks how many actual positives were found. The classification threshold
controls their trade-off.

## Separate probability from policy

The model should produce probabilities. A separate prediction function applies a threshold.
This keeps training independent of a deployment decision that may change with operational costs.
""",
                requirements_markdown="""## Implement `logistic_regression.py`

Implement:

- stable `sigmoid(score)`;
- `fit(features, labels, learning_rate=0.1, iterations=1500)` using full-batch
  cross-entropy gradients and returning weights, bias, and loss history;
- `predict_proba(model, features)`;
- `predict(model, features, threshold=0.5)`;
- `classification_metrics(labels, predictions)` returning accuracy, precision, recall, and
  counts `tp`, `fp`, `tn`, `fn`.

Validate rectangular features, binary labels, matching lengths, and thresholds in `[0, 1]`.
Metrics with a zero denominator should return `0.0`. Do not use an ML or numerical library.
Create `EVALUATION.md` discussing a case where accuracy is misleading.
""",
                expected_files=[
                    _file("logistic_regression.py", "Stable binary classifier and metrics."),
                    _file("EVALUATION.md", "Threshold and metric analysis.", "markdown"),
                ],
                test_files=[TestFile(path="test_logistic.py", content=_TEST_LOGISTIC)],
                commands=_commands(
                    "ml-logistic",
                    "test_logistic.py",
                    "Checks sigmoid stability, training, probabilities, thresholds, and metrics.",
                    "Use a branch-stable sigmoid, average gradients over examples, and verify confusion-matrix count definitions.",
                ),
                estimated_minutes=200,
                environment_depth="advanced",
            ),
        ],
    )


def _c_course(machine: MachineProfile) -> Course:
    return Course(
        id="builtin-c-systems-projects-v1",
        title="C Systems Programming: Four Complete Projects",
        topic="C11, memory, files, processes, and network services",
        description=(
            "A substantial POSIX-oriented C course built around four real, multi-file programs: "
            "a reusable byte-buffer library, streaming CSV query tool, durable key-value store, "
            "and small HTTP server."
        ),
        learner_assumptions=[
            "You can read basic C syntax, loops, functions, structs, and pointers.",
            "You are working on Linux or macOS with a C11 compiler available as `cc`.",
            "You want to practice explicit ownership, defensive interfaces, binary I/O, and OS APIs.",
        ],
        machine_profile=machine,
        generator="journey:builtin-catalog-v1",
        projects=[
            Project(
                id="c-byte-buffer",
                title="Project 1: A Production-Quality Byte Buffer Library",
                summary=(
                    "Build a reusable dynamic byte buffer with explicit ownership, overflow-safe "
                    "growth, binary file loading, a public header, and strict compilation."
                ),
                theory_markdown="""# A library is a contract, not just an implementation

The first project establishes habits that every later C project depends on. You will build a
small dynamic byte-buffer library—similar in spirit to the storage beneath a string builder,
packet encoder, or file loader. The data structure is simple enough to understand completely,
but its edge cases expose the central disciplines of systems programming: ownership, capacity
management, integer overflow, partial failure, and interface stability.

## Represent three different facts

A dynamic buffer normally stores a pointer, a logical length, and an allocated capacity.
These are not interchangeable. `len` tells callers how many initialized bytes exist. `cap`
tells the implementation how many bytes can be stored before allocation. The pointer is either
`NULL` or owns a heap allocation that must eventually be passed to `free`. A useful invariant
is `len <= cap`, with `data == NULL` exactly when `cap == 0`.

Do not hide invariant violations by continuing. Design each operation so the original buffer
remains valid when allocation fails. `realloc` returning `NULL` does not free the old block;
assigning its result directly to the only pointer loses the allocation. Use a temporary pointer
and commit state only after success.

## Growth and arithmetic safety

Growing by one byte per append is correct but produces quadratic copying. Geometric growth
amortizes repeated appends, commonly by doubling capacity. Doubling itself can overflow
`size_t`, and `len + additional` can wrap before comparison. Check arithmetic before computing
the result. When geometric growth would overflow but the exact required capacity is valid, grow
to that exact capacity.

## Binary data is not a C string

The buffer stores arbitrary bytes. Embedded zero bytes are ordinary data, and no terminator is
implied. Functions therefore take explicit lengths and use `memcpy`, not `strcpy`. This
distinction matters in every parser and network protocol you will build later.

## File I/O and failure cleanup

A file reader must handle empty files, short reads, seek failures, and close the stream on every
path. Files are not guaranteed to be seekable, so a robust implementation can read fixed-size
chunks and append them. The function should either append all bytes successfully or leave the
buffer valid and report failure; document whether partial data may remain.

## Headers and compilation boundaries

The public header describes what callers may rely on. Implementation-only helpers remain
`static` in the `.c` file. Include guards, `const` correctness, and documented return values
are part of the API. Compiling with `-Wall -Wextra -Werror -pedantic` turns suspicious code into
an immediate task instead of latent debt.
""",
                requirements_markdown="""## Deliver a reusable library

Create `buffer.h` and `buffer.c`. The public header must define:

```c
typedef struct {
    unsigned char *data;
    size_t len;
    size_t cap;
} Buffer;

int buffer_init(Buffer *buffer);
void buffer_free(Buffer *buffer);
int buffer_reserve(Buffer *buffer, size_t capacity);
int buffer_append(Buffer *buffer, const void *data, size_t length);
int buffer_append_byte(Buffer *buffer, unsigned char value);
int buffer_read_file(Buffer *buffer, const char *path);
```

All mutating functions return `0` on success and nonzero on failure. `buffer_free` must be
idempotent and restore the zero-state. Appending zero bytes must succeed even when the data
pointer argument is `NULL`. Reject invalid nonzero appends, preserve existing content when
allocation fails, and guard every capacity calculation against `size_t` overflow.

`buffer_read_file` must support empty and binary files and close its file handle on every path.
Do not assume the file fits in a signed `long`, and do not use string functions for payload
data. The library must compile cleanly as C11 with strict warnings.

Create a `Makefile` with `all`, `test`, and `clean` targets, plus `DESIGN.md` covering:

- the ownership and representation invariant;
- the capacity growth rule and overflow checks;
- failure atomicity for each operation;
- how you tested embedded zero bytes and empty files;
- what an allocator-injection seam would look like for deterministic failure testing.

This is a library project: callers must be able to compile against `buffer.h` without knowing
any private helper or relying on global state.
""",
                expected_files=[
                    _file("buffer.h", "Public byte-buffer API.", "c"),
                    _file("buffer.c", "Ownership, growth, append, and file-loading implementation.", "c"),
                    _file("Makefile", "Strict build, test, and cleanup targets.", "makefile"),
                    _file("DESIGN.md", "Invariants, failure behavior, and test analysis.", "markdown"),
                ],
                test_files=[
                    TestFile(path="run_buffer_tests.py", content=_RUN_BUFFER_TESTS),
                    TestFile(path="buffer_harness.c", content=_BUFFER_HARNESS),
                ],
                commands=_c_commands(
                    "c-buffer",
                    "run_buffer_tests.py",
                    "Compiles the library under strict C11 warnings and exercises growth, binary data, files, and cleanup.",
                    "Start with the first compiler diagnostic. Keep len/cap unchanged until allocation succeeds and treat payloads as counted bytes.",
                ),
                estimated_minutes=300,
                environment_depth="introductory",
            ),
            Project(
                id="c-streaming-csv",
                title="Project 2: A Streaming CSV Query Tool",
                summary=(
                    "Build a command-line program that parses quoted CSV records incrementally, "
                    "selects rows by named column, and operates on files or standard input."
                ),
                theory_markdown="""# Parsing is state, not splitting

Real CSV cannot be parsed correctly with `strtok` or a single `strchr`. A comma can separate
fields or appear inside a quoted field. A quote can open a field, close it, or represent a
literal quote when doubled. Newlines can even occur inside quoted fields, so a physical input
line is not always a logical record. This project turns those rules into a finite-state parser.

## Model the grammar explicitly

Define parser states such as field-start, unquoted-field, quoted-field, and after-quote. For
every input byte, decide which transitions are legal and whether the byte belongs to field
content, separates fields, or terminates a record. Invalid transitions—such as a bare quote in
an unquoted field—should produce a diagnostic with a record number.

The parser owns temporary field and record buffers. The application owns the selected header
index and output policy. Keeping these layers separate lets the same parser feed future tools.
Your byte-buffer library from Project 1 is conceptually relevant, but implement this project
as independently buildable source so its contract remains clear.

## Streaming and bounded memory

The program must not load the whole input file. It may retain one logical record and its
fields. This allows it to process inputs much larger than available memory. Incremental input
also means every read can end in the middle of a quoted field or doubled-quote sequence.

## Command-line interfaces are APIs

Exit status, standard output, and standard error are observable contracts. Successful matches
go to stdout. Malformed input, unknown columns, invalid options, and file failures go to
stderr with nonzero status. A pipeline must be able to distinguish “no rows matched” from
“the parser failed.”

## Preserve or normalize?

This tool emits matching rows in normalized CSV form. Every output field should be quoted only
when necessary, and embedded quotes doubled. Separating parsed values from serialization avoids
accidentally echoing malformed source text and makes behavior deterministic.

## Testing beyond happy paths

Use tiny adversarial fixtures: empty fields, trailing empty fields, commas and quotes inside
values, CRLF input, a final record without newline, multiline quoted values, malformed quotes,
and input arriving through stdin. These cases exercise the parser more effectively than one
large ordinary file.
""",
                requirements_markdown="""## Build the `csvq` command

Create `csvq.c`, `csv_parser.c`, and `csv_parser.h`. The executable interface is:

```text
csvq --column COLUMN --equals VALUE [FILE|-]
```

Read from `FILE`, or stdin when the path is omitted or `-`. Treat the first logical record as
the header, locate `COLUMN` by exact case-sensitive match, and emit every subsequent complete
record whose selected field equals `VALUE`.

Support the core RFC 4180 rules:

- commas separate unquoted fields;
- fields may be enclosed in double quotes;
- doubled quotes inside quoted fields represent one quote;
- CRLF and LF terminate records outside quotes;
- quoted fields may contain commas, CRLF/LF, and doubled quotes;
- the final record may omit its line ending;
- every record must have the same field count as the header.

Emit normalized CSV: quote fields containing comma, quote, CR, or LF and double embedded quotes.
Return `0` for a successful query even when no data rows match. Return nonzero with a useful
stderr diagnostic for malformed CSV, duplicate or missing options, unknown columns, inconsistent
field counts, allocation failures, or file errors.

Process incrementally using bounded-size reads. You may retain one logical record but must not
read the complete file into memory or impose an arbitrary field-length limit. Use checked
dynamic allocation and free every owned object on all exit paths.

Provide a `Makefile`, and write `PARSER.md` containing:

- a state-transition table;
- ownership rules for fields and records;
- the maximum memory usage in terms of largest record size;
- error and exit-status behavior;
- five malformed inputs and the states in which they fail.

Compile as C11 with `-Wall -Wextra -Werror -pedantic`. The integration test invokes both files
and stdin and checks quoting, multiline fields, malformed records, and exit statuses.
""",
                expected_files=[
                    _file("csvq.c", "CLI parsing, file handling, filtering, and output.", "c"),
                    _file("csv_parser.h", "Streaming parser interface and record types.", "c"),
                    _file("csv_parser.c", "CSV state machine and serializer.", "c"),
                    _file("Makefile", "Strict multi-file build and cleanup.", "makefile"),
                    _file("PARSER.md", "State transitions, ownership, and malformed-input analysis.", "markdown"),
                ],
                test_files=[TestFile(path="run_csv_tests.py", content=_RUN_CSV_TESTS)],
                commands=_c_commands(
                    "c-csv",
                    "run_csv_tests.py",
                    "Builds csvq and tests files, stdin, quoted data, multiline records, and malformed input.",
                    "Do not split physical lines. Trace bytes through explicit quoted/unquoted states and serialize parsed fields separately.",
                ),
                estimated_minutes=480,
                environment_depth="intermediate",
            ),
            Project(
                id="c-tinykv",
                title="Project 3: An Append-Only Key-Value Store",
                summary=(
                    "Design a durable binary log, recover state across processes, detect corrupt "
                    "records, implement deletion, and compact live data."
                ),
                theory_markdown="""# Storage begins with a format

A durable program must define bytes on disk before writing code. Native structs are not a file
format: padding, alignment, integer width, and endianness can vary. Define each field's exact
width and byte order, then encode and decode explicitly. A record in this project contains a
magic value, operation, key length, value length, checksum, and payload.

## Append-only mutation

Updating in place creates difficult crash states. An append-only log records each `set` or
`delete` as a new fact. Recovery scans from the beginning and applies valid records; the last
operation for a key wins. This trades read/recovery cost and disk growth for simple writes and
a clear history.

## Short I/O and durability boundaries

`fread` and `fwrite` may process fewer bytes than requested. Implement exact-read and exact-write
helpers that loop, distinguish clean EOF from truncation, and propagate errors. `fflush` moves
stdio buffers toward the OS; `fsync` requests persistence from the kernel, but full durability
also depends on filesystem and hardware. Document the guarantee you actually implement.

## Detecting torn or corrupt records

A checksum cannot repair data, but it prevents corrupted lengths or payloads from being treated
as trustworthy. Compute a deterministic checksum over operation and payload bytes. Enforce
maximum key and value lengths before allocating. A truncated final record can result from a
crash; decide whether recovery ignores that tail or reports it. Corruption in the middle must
not be silently skipped because record boundaries can no longer be trusted.

## Reconstructing an index

Recovery builds an in-memory index from keys to the newest live value or file offset. For this
small project a simple dynamic array is acceptable, but its complexity must be documented.
Production engines use hash tables, sorted string tables, bloom filters, and multiple levels.

## Compaction as a transaction

Compaction writes only current live keys to a new file. Never rewrite the active file in place.
Write a temporary file in the same directory, flush and sync it, close it, atomically rename it
over the database, and consider syncing the directory. If any earlier step fails, leave the
original usable and remove the temporary artifact.

## A CLI makes persistence testable

Each command runs in a new process, forcing state to come from disk rather than accidental
globals. The integration tests set, overwrite, delete, reopen, compact, and corrupt databases.
""",
                requirements_markdown="""## Build `tinykv`

Create `tinykv.c`, `storage.c`, and `storage.h` with this CLI:

```text
tinykv DATABASE set KEY VALUE
tinykv DATABASE get KEY
tinykv DATABASE delete KEY
tinykv DATABASE list
tinykv DATABASE compact
```

`set` appends a value. `get` prints the current value and returns `0`, or returns `2` without
stdout when absent. `delete` appends a tombstone and succeeds even for a missing key. `list`
prints live keys in lexicographic order, one per line. `compact` replaces the log with records
for live values only.

Design and document a versioned binary record format using fixed-width integers and an explicit
byte order. Include a magic value, operation, key length, value length, and 32-bit FNV-1a
checksum over operation plus payload. Keys are nonempty UTF-8 byte strings up to 1024 bytes;
values may be empty and are limited to 16 MiB. Reject embedded NUL bytes from CLI arguments.

Implement exact I/O helpers. Detect invalid magic, impossible lengths, checksum mismatch, and
truncated records. A truncated final record must produce a clear nonzero error rather than a
crash or unbounded allocation. Never trust lengths before validating them.

Compaction must write a temporary file in the database directory, flush it, call `fsync`, close
it, and atomically `rename` it. A failed compaction must leave the original database readable.
Use only the C/POSIX standard library and OS calls available on Linux/macOS.

Create `Makefile` and `FORMAT.md`. The document must include:

- a byte-offset table for every record field;
- checksum input and byte-order definitions;
- recovery behavior for every corruption class;
- the in-memory index representation and complexity;
- the compaction commit sequence and its crash windows;
- limitations of the durability guarantee.

Compile cleanly under strict C11 warnings. The tests invoke separate processes, compare database
size before/after compaction, and inject truncation and corruption.
""",
                expected_files=[
                    _file("tinykv.c", "Command-line interface and operation dispatch.", "c"),
                    _file("storage.h", "Storage engine types and public operations.", "c"),
                    _file("storage.c", "Binary log, recovery, checksum, index, and compaction.", "c"),
                    _file("Makefile", "Strict build and cleanup targets.", "makefile"),
                    _file("FORMAT.md", "On-disk format, recovery, and durability analysis.", "markdown"),
                ],
                test_files=[TestFile(path="run_tinykv_tests.py", content=_RUN_TINYKV_TESTS)],
                commands=_c_commands(
                    "c-tinykv",
                    "run_tinykv_tests.py",
                    "Builds the database and tests persistence, overwrite, deletion, listing, compaction, and corruption handling.",
                    "Validate record lengths before allocation, loop exact I/O, and make compaction commit with a synced temporary file plus rename.",
                ),
                estimated_minutes=600,
                environment_depth="advanced",
            ),
            Project(
                id="c-http-server",
                title="Project 4: A Defensive Static HTTP Server",
                summary=(
                    "Build a real socket server with incremental request parsing, safe path "
                    "resolution, bounded resources, correct responses, and graceful shutdown."
                ),
                theory_markdown="""# A server is a parser attached to resource limits

Opening a socket is the easy part. A network service receives attacker-controlled bytes in
arbitrary fragments and must turn them into bounded, validated requests without blocking
forever or escaping its authority. This capstone combines memory management, streaming parsing,
files, processes/signals, and explicit protocol behavior.

## Socket lifecycle

The server creates a TCP socket, enables address reuse, binds, listens, and accepts connections.
Binding port zero asks the kernel for an available port; `getsockname` reveals it. Every accepted
descriptor must be closed exactly once. Calls can fail or be interrupted by signals, and writes
can be partial.

## TCP has no message boundaries

One `recv` may return half a request line, several headers, or one byte. Accumulate until the
header terminator appears, while enforcing a maximum. Parse CRLF-delimited lines only after they
are complete. A peer that sends nothing must not occupy the server forever, so configure a
receive timeout or poll deadline.

## Implement a deliberately small HTTP subset

Support HTTP/1.0 and the request forms needed for static files: `GET` and `HEAD`, a path beginning
with `/`, and headers that can be ignored after syntax validation. Return a status line, explicit
`Content-Length`, a conservative `Content-Type`, `Connection: close`, a blank line, and body for
GET. HEAD returns identical metadata without body.

## Filesystem confinement

Concatenating document root and request path allows `../` traversal. Percent encoding can hide
the same attack. Decode valid percent escapes, reject NUL and malformed escapes, normalize path
segments, and ensure resolution cannot leave the configured root. Symbolic links introduce a
second escape route; for this course reject serving a resolved path whose `realpath` is outside
the root's `realpath`.

## Resource and error discipline

Bound request headers, decoded path length, file size, and per-connection time. Ignore `SIGPIPE`
or use a no-signal send option so a disconnected client does not terminate the process. Map
expected failures to 400, 403, 404, 405, or 500 without leaking local paths. Log one concise line
per request to stderr.

## Graceful shutdown

A `SIGINT` or `SIGTERM` handler should set a `volatile sig_atomic_t` flag, not call complex
library functions. Arrange for the accept loop to observe that flag, close the listening socket,
and exit after releasing resources. Signal handlers operate under unusually strict rules.

## Scope and honest limitations

The server handles one connection at a time and closes each response. It does not implement TLS,
keep-alive, request bodies, ranges, or production concurrency. Those omissions are explicit
boundaries, not accidental behavior. The goal is a small server whose complete behavior you can
reason about and test.
""",
                requirements_markdown="""## Build `minihttpd`

Create `httpd.c`, `http_parser.c`, and `http_parser.h`. The interface is:

```text
minihttpd --root DIRECTORY --port PORT
```

`PORT` may be zero. After binding, print exactly `LISTENING <actual-port>` followed by a newline
to stdout and flush it. Serve one connection at a time until SIGINT/SIGTERM.

Protocol requirements:

- accept request headers up to 16 KiB, even when split across many `recv` calls;
- support GET and HEAD for HTTP/1.0 and HTTP/1.1;
- return 400 for malformed requests, 405 plus `Allow: GET, HEAD` for other methods;
- percent-decode paths, reject invalid escapes and NUL, remove query strings;
- block `..` traversal and symlink escapes from the canonical document root;
- map `/` to `/index.html`;
- return 404 for missing/non-regular files;
- include `Content-Length`, `Content-Type`, and `Connection: close`;
- send full responses despite partial `send` calls;
- cap served files at 16 MiB and use binary file I/O;
- apply a five-second receive timeout and ignore SIGPIPE safely.

Recognize at least `.html`, `.txt`, `.css`, `.js`, `.json`, `.png`, and `.jpg` content types,
using `application/octet-stream` otherwise. Error bodies must be short plain text and must not
include absolute filesystem paths.

Create a `Makefile` and `SECURITY.md` documenting:

- request-parser states and size bounds;
- path decoding, normalization, and canonical-root checks;
- descriptor ownership on every success/failure path;
- partial read/write handling;
- signal-handler restrictions and shutdown flow;
- unsupported HTTP features and why this is not an internet-facing production server;
- how concurrency could be added without sharing unsafe mutable request state.

Compile with strict C11 warnings. The integration tests launch the real server on an ephemeral
port and verify GET, HEAD, MIME types, missing files, unsupported methods, fragmented requests,
encoded traversal, raw traversal, and graceful termination.
""",
                expected_files=[
                    _file("httpd.c", "Socket lifecycle, request handling, files, and responses.", "c"),
                    _file("http_parser.h", "Bounded HTTP request parser interface.", "c"),
                    _file("http_parser.c", "Incremental request-line and header parsing.", "c"),
                    _file("Makefile", "Strict multi-file server build.", "makefile"),
                    _file("SECURITY.md", "Threat model, resource limits, and protocol boundaries.", "markdown"),
                ],
                test_files=[TestFile(path="run_http_tests.py", content=_RUN_HTTP_TESTS)],
                commands=_c_commands(
                    "c-http",
                    "run_http_tests.py",
                    "Builds and launches the server, then tests protocol behavior, path security, fragmented input, and shutdown.",
                    "First reproduce the failing raw request. Bound every buffer, loop send/recv correctly, and canonicalize both root and candidate paths.",
                ),
                estimated_minutes=720,
                environment_depth="advanced",
            ),
        ],
    )


_RUN_BUFFER_TESTS = r'''import os, pathlib, subprocess, sys, tempfile

workspace = pathlib.Path(sys.argv[1])
tests = pathlib.Path(sys.argv[2])
with tempfile.TemporaryDirectory() as temporary:
    root = pathlib.Path(temporary)
    binary_file = root / "binary.dat"
    binary_file.write_bytes(b"\x00abc\x00\xff")
    executable = root / "buffer_test"
    command = [
        os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
        "-pedantic", str(workspace / "buffer.c"), str(tests / "buffer_harness.c"),
        "-I", str(workspace), "-o", str(executable),
    ]
    compiled = subprocess.run(command, capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    result = subprocess.run([str(executable), str(binary_file)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "passed" in result.stdout.lower()
print("Strict buffer build and integration tests passed.")
'''

_BUFFER_HARNESS = r'''#include "buffer.h"
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv) {
    Buffer buffer;
    unsigned char initial[] = {0, 1, 0, 2};
    assert(argc == 2);
    assert(buffer_init(&buffer) == 0);
    assert(buffer.data == NULL && buffer.len == 0 && buffer.cap == 0);
    assert(buffer_append(&buffer, NULL, 0) == 0);
    assert(buffer_append(&buffer, initial, sizeof(initial)) == 0);
    assert(buffer.len == sizeof(initial));
    assert(memcmp(buffer.data, initial, sizeof(initial)) == 0);
    for (size_t index = 0; index < 10000; ++index) {
        assert(buffer_append_byte(&buffer, (unsigned char)(index % 251)) == 0);
    }
    assert(buffer.len == 10004 && buffer.cap >= buffer.len);
    assert(buffer_reserve(&buffer, buffer.cap + 100) == 0);
    assert(memcmp(buffer.data, initial, sizeof(initial)) == 0);
    buffer_free(&buffer);
    buffer_free(&buffer);
    assert(buffer.data == NULL && buffer.len == 0 && buffer.cap == 0);

    assert(buffer_init(&buffer) == 0);
    assert(buffer_read_file(&buffer, argv[1]) == 0);
    {
        unsigned char expected[] = {0, 'a', 'b', 'c', 0, 255};
        assert(buffer.len == sizeof(expected));
        assert(memcmp(buffer.data, expected, sizeof(expected)) == 0);
    }
    buffer_free(&buffer);
    puts("Buffer harness passed.");
    return 0;
}
'''

_RUN_CSV_TESTS = r'''import os, pathlib, subprocess, sys, tempfile

workspace = pathlib.Path(sys.argv[1])
with tempfile.TemporaryDirectory() as temporary:
    root = pathlib.Path(temporary)
    executable = root / "csvq"
    command = [
        os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
        "-pedantic", str(workspace / "csvq.c"), str(workspace / "csv_parser.c"),
        "-I", str(workspace), "-o", str(executable),
    ]
    compiled = subprocess.run(command, capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr

    data = 'name,note\r\nAlice,"hello, world"\r\nBob,"line1\nline2"\r\nEve,"said ""hi"""\r\n'
    source = root / "people.csv"
    source.write_text(data)

    result = subprocess.run(
        [str(executable), "--column", "name", "--equals", "Alice", str(source)],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == 'Alice,"hello, world"\n', repr(result.stdout)

    result = subprocess.run(
        [str(executable), "--column", "note", "--equals", 'said "hi"', "-"],
        input=data, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == 'Eve,"said ""hi"""\n'

    unknown = subprocess.run(
        [str(executable), "--column", "missing", "--equals", "x", str(source)],
        capture_output=True, text=True,
    )
    assert unknown.returncode != 0 and unknown.stderr

    malformed = subprocess.run(
        [str(executable), "--column", "name", "--equals", "x", "-"],
        input='name,note\nx,"unterminated\n', capture_output=True, text=True,
    )
    assert malformed.returncode != 0 and malformed.stderr
print("CSV query integration tests passed.")
'''

_RUN_TINYKV_TESTS = r'''import os, pathlib, subprocess, sys, tempfile

workspace = pathlib.Path(sys.argv[1])
with tempfile.TemporaryDirectory() as temporary:
    root = pathlib.Path(temporary)
    executable = root / "tinykv"
    command = [
        os.environ.get("CC", "cc"), "-std=c11", "-D_POSIX_C_SOURCE=200809L",
        "-Wall", "-Wextra", "-Werror", "-pedantic",
        str(workspace / "tinykv.c"), str(workspace / "storage.c"),
        "-I", str(workspace), "-o", str(executable),
    ]
    compiled = subprocess.run(command, capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    database = root / "data.kv"

    def run(*args):
        return subprocess.run([str(executable), str(database), *args], capture_output=True, text=True)

    assert run("set", "alpha", "one").returncode == 0
    assert run("set", "beta", "two").returncode == 0
    assert run("set", "alpha", "updated").returncode == 0
    fetched = run("get", "alpha")
    assert fetched.returncode == 0 and fetched.stdout == "updated\n"
    assert run("delete", "beta").returncode == 0
    assert run("get", "beta").returncode == 2
    listed = run("list")
    assert listed.returncode == 0 and listed.stdout == "alpha\n"

    for index in range(20):
        assert run("set", "alpha", f"value-{index}").returncode == 0
    before = database.stat().st_size
    assert run("compact").returncode == 0
    after = database.stat().st_size
    assert after < before
    assert run("get", "alpha").stdout == "value-19\n"

    with database.open("ab") as stream:
        stream.write(b"\x00\x01")
    corrupt = run("get", "alpha")
    assert corrupt.returncode != 0 and corrupt.stderr
print("tinykv persistence and corruption tests passed.")
'''

_RUN_HTTP_TESTS = r'''import os, pathlib, select, socket, subprocess, sys, tempfile, time

workspace = pathlib.Path(sys.argv[1])
with tempfile.TemporaryDirectory() as temporary:
    root = pathlib.Path(temporary)
    executable = root / "minihttpd"
    command = [
        os.environ.get("CC", "cc"), "-std=c11", "-D_POSIX_C_SOURCE=200809L",
        "-Wall", "-Wextra", "-Werror", "-pedantic",
        str(workspace / "httpd.c"), str(workspace / "http_parser.c"),
        "-I", str(workspace), "-o", str(executable),
    ]
    compiled = subprocess.run(command, capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr

    webroot = root / "www"
    webroot.mkdir()
    (webroot / "index.html").write_text("<h1>Journey</h1>\n")
    (webroot / "note.txt").write_text("systems programming\n")
    outside = root / "secret.txt"
    outside.write_text("not public")

    process = subprocess.Popen(
        [str(executable), "--root", str(webroot), "--port", "0"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        ready, _, _ = select.select([process.stdout], [], [], 5)
        assert ready, "server did not announce its port"
        line = process.stdout.readline().strip()
        assert line.startswith("LISTENING "), line
        port = int(line.split()[1])

        def request(parts):
            with socket.create_connection(("127.0.0.1", port), timeout=3) as connection:
                if isinstance(parts, str):
                    parts = [parts.encode()]
                for part in parts:
                    connection.sendall(part)
                    if len(parts) > 1:
                        time.sleep(0.01)
                connection.shutdown(socket.SHUT_WR)
                response = bytearray()
                while True:
                    chunk = connection.recv(4096)
                    if not chunk:
                        return bytes(response)
                    response.extend(chunk)

        get = request("GET / HTTP/1.0\r\n\r\n")
        assert get.startswith(b"HTTP/1.0 200") or get.startswith(b"HTTP/1.1 200")
        assert b"Content-Length: 17" in get and get.endswith(b"<h1>Journey</h1>\n")

        head = request("HEAD /note.txt HTTP/1.0\r\n\r\n")
        assert b" 200 " in head and head.endswith(b"\r\n\r\n")
        assert b"systems programming" not in head

        assert b" 404 " in request("GET /missing HTTP/1.0\r\n\r\n")
        method = request("POST / HTTP/1.0\r\n\r\n")
        assert b" 405 " in method and b"Allow: GET, HEAD" in method
        assert b" 403 " in request("GET /../secret.txt HTTP/1.0\r\n\r\n")
        assert b" 403 " in request("GET /%2e%2e/secret.txt HTTP/1.0\r\n\r\n")
        fragmented = request([b"GET /note", b".txt HTTP/1.0\r\n", b"\r\n"])
        assert b" 200 " in fragmented and fragmented.endswith(b"systems programming\n")
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        if process.returncode not in (0, -15):
            stderr = process.stderr.read()
            raise AssertionError(f"server exited unexpectedly: {process.returncode}\n{stderr}")
print("HTTP server integration and security tests passed.")
'''

_TEST_LRU = r'''import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from lru_cache import LRUCache

try:
    LRUCache(-1)
    raise AssertionError("negative capacity must fail")
except ValueError:
    pass

cache = LRUCache(2)
assert len(cache) == 0 and cache.get("missing") is None
cache.put("a", 1); cache.put("b", 2)
assert cache.get("a") == 1
cache.put("c", 3)
assert cache.get("b") is None and cache.get("a") == 1 and cache.get("c") == 3
cache.put("a", 10); cache.put("d", 4)
assert cache.get("c") is None and cache.get("a") == 10 and len(cache) == 2
zero = LRUCache(0); zero.put("x", 1)
assert zero.get("x") is None and len(zero) == 0
print("LRU cache tests passed.")
'''

_TEST_SCHEDULER = r'''import copy, sys
sys.path.insert(0, sys.argv[1])
from scheduler import topological_order

tasks = {"test": {"build"}, "deploy": {"test"}, "build": set(), "docs": set()}
original = copy.deepcopy(tasks)
assert topological_order(tasks) == ["build", "docs", "test", "deploy"]
assert tasks == original
assert topological_order({}) == []
try:
    topological_order({"a": {"missing"}})
    raise AssertionError("unknown dependency must fail")
except ValueError as error:
    assert "unknown dependency" in str(error).lower()
try:
    topological_order({"a": {"b"}, "b": {"a"}})
    raise AssertionError("cycle must fail")
except ValueError as error:
    assert "cycle" in str(error).lower()
print("Scheduler tests passed.")
'''

_TEST_HASH_RING = r'''import sys
sys.path.insert(0, sys.argv[1])
from hash_ring import HashRing

try:
    HashRing(virtual_nodes=0)
    raise AssertionError("invalid virtual node count")
except ValueError:
    pass
ring = HashRing(["a", "b", "c"], virtual_nodes=64)
before = {str(i): ring.get_node(str(i)) for i in range(4000)}
assert set(before.values()) == {"a", "b", "c"}
assert all(ring.get_node(key) == node for key, node in before.items())
ring.add_node("d"); ring.add_node("d")
after = {key: ring.get_node(key) for key in before}
moved = sum(before[key] != after[key] for key in before) / len(before)
assert 0.05 < moved < 0.50, moved
ring.remove_node("d"); ring.remove_node("missing")
assert all(ring.get_node(key) == node for key, node in before.items())
for node in ["a", "b", "c"]: ring.remove_node(node)
assert ring.get_node("anything") is None
print("Hash ring tests passed.")
'''

_TEST_EVENT_ENGINE = r'''import sys
sys.path.insert(0, sys.argv[1])
from event_engine import EventEngine

engine = EventEngine()
assert engine.now == 0.0 and len(engine) == 0
first = engine.schedule(2, "same", 1)
engine.schedule(1, "early")
engine.schedule(2, "same", 2)
cancelled = engine.schedule(1.5, "cancel")
assert engine.cancel(cancelled) is True and engine.cancel(cancelled) is False
assert engine.run(until=1.5) == [(1.0, "early", None)]
assert engine.now == 1.0 and len(engine) == 2
assert engine.run() == [(2.0, "same", 1), (2.0, "same", 2)]
assert engine.now == 2.0 and len(engine) == 0
try:
    engine.schedule(-1, "past")
    raise AssertionError("negative delay must fail")
except ValueError:
    pass
print("Event engine tests passed.")
'''

_TEST_QUEUE_MODEL = r'''import math, sys
sys.path.insert(0, sys.argv[1])
from queue_model import simulate

empty = simulate([], [])
assert empty["departure_times"] == [] and empty["mean_wait"] == 0
result = simulate([0, 1, 2], [2, 2, 2])
assert result["departure_times"] == [2, 4, 6]
assert result["waiting_times"] == [0, 1, 2]
assert math.isclose(result["mean_wait"], 1.0)
assert result["max_queue_length"] == 1
assert math.isclose(result["utilization"], 1.0)
for args in [([1, 0], [1, 1]), ([0], [0]), ([0], [1, 2])]:
    try:
        simulate(*args)
        raise AssertionError("invalid input must fail")
    except ValueError:
        pass
print("Queue model tests passed.")
'''

_TEST_EXPERIMENTS = r'''import math, random, sys
sys.path.insert(0, sys.argv[1])
from experiments import confidence_interval, required_replications, run_replications

mean, low, high = confidence_interval([1, 2, 3, 4, 5])
assert math.isclose(mean, 3.0) and low < mean < high
state = random.getstate()
values = run_replications(lambda rng: rng.random(), [10, 20, 30])
assert values == [random.Random(seed).random() for seed in [10, 20, 30]]
assert random.getstate() == state
assert required_replications(2.0, 0.5) == math.ceil((1.96 * 2.0 / 0.5) ** 2)
for values in [[], [1]]:
    try:
        confidence_interval(values)
        raise AssertionError("too few values must fail")
    except ValueError:
        pass
print("Experiment tests passed.")
'''

_TEST_LINALG = r'''import copy, math, sys
sys.path.insert(0, sys.argv[1])
from linalg import add_scaled, dot, matvec, mean_squared_error, transpose

assert dot([1, 2], [3, 4]) == 11
matrix = [[1, 2], [3, 4]]; original = copy.deepcopy(matrix)
assert matvec(matrix, [2, 1]) == [4, 10] and matrix == original
assert transpose(matrix) == [[1, 3], [2, 4]]
assert transpose([]) == []
assert math.isclose(mean_squared_error([1, 3], [2, 1]), 2.5)
assert add_scaled([1, 2], [3, -1], 0.5) == [2.5, 1.5]
for call in [lambda: dot([1], [1, 2]), lambda: transpose([[1], [2, 3]]), lambda: mean_squared_error([], [])]:
    try:
        call(); raise AssertionError("invalid shape must fail")
    except ValueError:
        pass
print("Linear algebra tests passed.")
'''

_TEST_REGRESSION = r'''import sys
sys.path.insert(0, sys.argv[1])
from linear_regression import fit, predict

features = [[x, 5] for x in range(-5, 6)]
targets = [3 * x + 2 for x in range(-5, 6)]
model = fit(features, targets, learning_rate=0.05, iterations=1200)
predictions = predict(model, [[-2, 5], [0, 5], [4, 5]])
expected = [-4, 2, 14]
assert max(abs(a-b) for a, b in zip(predictions, expected)) < 0.1
assert len(model["loss_history"]) == 1200
assert model["loss_history"][-1] < model["loss_history"][0] * 0.001
assert model["scales"][1] == 1.0
try:
    fit([[1], [2, 3]], [1, 2])
    raise AssertionError("ragged features must fail")
except ValueError:
    pass
print("Linear regression tests passed.")
'''

_TEST_LOGISTIC = r'''import math, sys
sys.path.insert(0, sys.argv[1])
from logistic_regression import classification_metrics, fit, predict, predict_proba, sigmoid

assert 0 <= sigmoid(-1000) < 1e-10
assert 1 - 1e-10 < sigmoid(1000) <= 1
features = [[-3], [-2], [-1], [1], [2], [3]]
labels = [0, 0, 0, 1, 1, 1]
model = fit(features, labels, learning_rate=0.2, iterations=1000)
probabilities = predict_proba(model, features)
assert all(0 <= value <= 1 for value in probabilities)
predictions = predict(model, features)
assert predictions == labels
metrics = classification_metrics(labels, predictions)
assert metrics["accuracy"] == metrics["precision"] == metrics["recall"] == 1.0
assert (metrics["tp"], metrics["fp"], metrics["tn"], metrics["fn"]) == (3, 0, 3, 0)
try:
    predict(model, features, threshold=2)
    raise AssertionError("invalid threshold must fail")
except ValueError:
    pass
print("Logistic regression tests passed.")
'''
