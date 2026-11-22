from __future__ import annotations

from .schemas import CommandSpec, Course, ExpectedFile, MachineProfile, Project, TestFile


def _commands(prefix: str, binding: bool = False) -> list[CommandSpec]:
    environment_script = (
        'set -e; command -v nvcc; nvidia-smi --query-gpu=name,driver_version '
        '--format=csv,noheader; python3 --version'
    )
    if binding:
        environment_script += (
            '; python3 -c "import numpy, pybind11; '
            "print('numpy', numpy.__version__, 'pybind11', pybind11.__version__)\""
        )
    return [
        CommandSpec(
            id=f"cuda-{prefix}-environment",
            title="Verify the CUDA development environment",
            purpose="Checks the CUDA compiler, NVIDIA driver/GPU, Python, and required binding packages.",
            executable="bash",
            args=["-c", environment_script],
            platforms=["linux"],
            failure_guidance=(
                "Follow this lesson's environment section. Confirm the NVIDIA driver works "
                "before installing a toolkit, and ensure nvcc and python3 are inherited by Journey."
            ),
            kind="environment",
        ),
        CommandSpec(
            id=f"cuda-{prefix}-tests",
            title="Build and run project tests",
            purpose="Compiles the learner's CUDA project and executes correctness checks on the GPU.",
            executable="python3",
            args=["{tests_dir}/run_tests.py", "{workspace}", "{tests_dir}"],
            timeout_seconds=300,
            platforms=["linux"],
            failure_guidance=(
                "Start with the first compiler or CUDA runtime error. Check every CUDA API result "
                "and synchronize at the point where asynchronous errors must become visible."
            ),
            kind="test",
        ),
    ]


def _native_runner(source: str, marker: str) -> str:
    return f'''import os, pathlib, subprocess, sys, tempfile
workspace = pathlib.Path(sys.argv[1])
source = workspace / {source!r}
assert source.is_file(), f"missing {{source}}"
with tempfile.TemporaryDirectory() as temporary:
    executable = pathlib.Path(temporary) / "project_test"
    command = [
        os.environ.get("NVCC", "nvcc"), "-std=c++17", "-O2", "-lineinfo",
        "-Xcompiler", "-Wall,-Wextra,-Werror", str(source), "-o", str(executable),
    ]
    compiled = subprocess.run(command, capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    result = subprocess.run([str(executable), "--self-test"], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert {marker!r} in result.stdout, result.stdout
print("CUDA build and self-test passed.")
'''


def _binding_runner(module: str, assertions: str) -> str:
    return f'''import os, pathlib, subprocess, sys, tempfile
workspace = pathlib.Path(sys.argv[1])
required = ["CMakeLists.txt", "bindings.cpp", "kernels.cu", "kernels.cuh"]
for name in required:
    assert (workspace / name).is_file(), f"missing {{name}}"
with tempfile.TemporaryDirectory() as temporary:
    build = pathlib.Path(temporary) / "build"
    cmake_dir = subprocess.run(
        ["python3", "-m", "pybind11", "--cmakedir"], capture_output=True, text=True, check=True
    ).stdout.strip()
    configured = subprocess.run(
        ["cmake", "-S", str(workspace), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release",
         f"-Dpybind11_DIR={{cmake_dir}}"], capture_output=True, text=True
    )
    assert configured.returncode == 0, configured.stdout + configured.stderr
    compiled = subprocess.run(["cmake", "--build", str(build), "-j2"], capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    sys.path.insert(0, str(build))
    import numpy as np
    module = __import__({module!r})
{assertions}
print("CUDA Python extension tests passed.")
'''


def _project(
    *,
    project_id: str,
    title: str,
    summary: str,
    theory: str,
    requirements: str,
    files: list[ExpectedFile],
    test_source: str,
    minutes: int,
    depth: str,
    binding: bool = False,
) -> Project:
    return Project(
        id=project_id,
        title=title,
        summary=summary,
        theory_markdown=theory + _CUDA_REFERENCE.get(project_id, ""),
        requirements_markdown=requirements,
        expected_files=files,
        test_files=[TestFile(path="run_tests.py", content=test_source)],
        commands=_commands(project_id, binding),
        estimated_minutes=minutes,
        environment_depth=depth,
    )


def create_cuda_course(machine: MachineProfile) -> Course:
    return Course(
        id="builtin-cuda-python-simulations-v1",
        title="From NumPy Simulations to CUDA Python Extensions",
        topic="CUDA C++, numerical simulation, NumPy, and pybind11",
        description=(
            "A twelve-project path from CUDA's execution and memory model to optimized simulation "
            "kernels packaged as safe Python extensions accepting NumPy arrays."
        ),
        learner_assumptions=[
            "You can write basic C functions, loops, arrays, and structs.",
            "You can write Python and NumPy simulations but do not need prior C++ or GPU experience.",
            "You are using Linux with an NVIDIA GPU, compatible driver, and permission to install development tools.",
        ],
        machine_profile=machine,
        generator="journey:builtin-cuda-catalog-v1",
        projects=[
            _device_project(),
            _vector_project(),
            _stencil_project(),
            _reduction_project(),
            _particles_project(),
            _random_project(),
            _simulation_project(),
            _streams_project(),
            _profiling_project(),
            _binding_project(),
            _numpy_project(),
            _capstone_project(),
        ],
    )


def _device_project() -> Project:
    return _project(
        project_id="cuda-device-model",
        title="Project 1: Inspect the CUDA Machine and Execute a Kernel",
        summary="Build a device-reporting program and a minimal kernel while learning CUDA C++ syntax and asynchronous error handling.",
        theory=r"""# CUDA as a heterogeneous programming model

A CUDA program contains host code executed by the CPU and device code executed by an NVIDIA
GPU. The host controls allocation, transfer, launch, synchronization, and cleanup. A kernel is
a device function launched over many logical threads. Those threads are grouped into blocks,
and blocks form a grid.

The GPU is not simply a faster CPU. It is designed to keep many similar operations in flight.
Threads execute in groups called warps, normally 32 threads. The hardware schedules warps onto
streaming multiprocessors (SMs). A block is assigned to one SM for its lifetime, which allows
threads in that block to cooperate through shared memory and barriers. Blocks must otherwise be
independent so the scheduler may run them in any order.

## Driver, runtime, toolkit, and architecture

The NVIDIA kernel driver communicates with the device. The CUDA toolkit provides `nvcc`,
headers, libraries, and development tools. `nvcc` separates host and device compilation and
invokes a host C++ compiler. A toolkit can be installed while the loaded driver remains
incompatible, so verify `nvidia-smi` before assuming a compiler installation fixes runtime
access.

GPU architectures are identified by compute capability, such as 8.6. Compilation can embed
machine code for selected `sm_XX` targets and/or PTX intermediate code for future driver JIT
compilation. Device properties report limits—threads per block, grid dimensions, shared memory,
registers, warp size—and capabilities that later design choices depend on.

## CUDA C++ rather than plain C

CUDA source normally uses C++ even when the kernel style resembles C. C++ adds references,
constructors, templates, namespaces, and deterministic resource-management patterns. This
course introduces only the C++ needed for safe CUDA and Python bindings.

## CUDA syntax reference

Include the runtime API and define a kernel:

```cpp
#include <cuda_runtime.h>

__global__ void write_value(int *output) {
    if (threadIdx.x == 0 && blockIdx.x == 0) {
        *output = 42;
    }
}
```

`__global__` means the function is called from host code and runs on the device. Built-in
`threadIdx`, `blockIdx`, `blockDim`, and `gridDim` have `.x`, `.y`, and `.z` components.

Allocate device memory, launch, synchronize, and copy:

```cpp
int *device_output = nullptr;
cudaError_t error = cudaMalloc(&device_output, sizeof(int));
if (error != cudaSuccess) { /* report cudaGetErrorString(error) */ }

write_value<<<1, 1>>>(device_output);
error = cudaGetLastError();       // validates launch configuration
error = cudaDeviceSynchronize();  // waits and surfaces execution errors

int host_output = 0;
cudaMemcpy(&host_output, device_output, sizeof(int), cudaMemcpyDeviceToHost);
cudaFree(device_output);
```

The triple-chevron syntax is `kernel<<<grid, block, shared_bytes, stream>>>(arguments)`.
Launches are asynchronous with respect to the host. `cudaGetLastError` catches immediate launch
errors; execution faults become visible at synchronization or a later synchronizing API call.

Use a checked helper or macro without evaluating expressions twice:

```cpp
#define CUDA_CHECK(call) do { \
    cudaError_t status_ = (call); \
    if (status_ != cudaSuccess) { \
        std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, \
                     cudaGetErrorString(status_)); \
        std::exit(EXIT_FAILURE); \
    } \
} while (0)
```

Device properties come from `cudaGetDeviceCount` and `cudaGetDeviceProperties`. A program must
handle zero devices and permission/driver errors distinctly.
""",
        requirements=r"""## Build `device_report.cu`

Print a valid JSON report for every CUDA device containing name, compute capability, SM count,
warp size, maximum threads per block, maximum block/grid dimensions, global memory bytes, shared
memory per block, registers per block, and whether managed memory is supported.

Then allocate one integer, launch a one-thread kernel that writes `42`, copy it back, and include
`"kernel_probe":42` in the report. Check every CUDA runtime call and both launch and asynchronous
execution errors. Return a clear nonzero error when no usable device exists.

Implement `--self-test`, which runs the probe, validates all positive limits and the value 42,
then prints `DEVICE_MODEL_OK`. Create `ENVIRONMENT.md` documenting this machine's driver,
toolkit, compiler, Python, GPU model, compute capability, and the difference among them. Include
the exact `nvcc` architecture flags you would use and why.
""",
        files=[
            ExpectedFile(path="device_report.cu", purpose="Device inventory, checked runtime calls, and probe kernel.", language="cpp"),
            ExpectedFile(path="ENVIRONMENT.md", purpose="Driver/toolkit/device compatibility and architecture notes.", language="markdown"),
        ],
        test_source=_native_runner("device_report.cu", "DEVICE_MODEL_OK"),
        minutes=240,
        depth="introductory",
    )


def _vector_project() -> Project:
    return _project(
        project_id="cuda-vector-kernels",
        title="Project 2: Port NumPy Vector Expressions to CUDA",
        summary="Implement elementwise kernels, launch geometry, bounds checks, validation, and CPU/GPU numerical comparison.",
        theory=r"""# From vectorized NumPy to an explicit kernel

NumPy expressions describe operations over arrays, while compiled loops and SIMD execute them
on the CPU. In CUDA, you explicitly assign array elements to GPU threads. A common one-dimensional
mapping computes one global index per thread:

```cpp
std::size_t index =
    static_cast<std::size_t>(blockIdx.x) * blockDim.x + threadIdx.x;
if (index < count) {
    output[index] = alpha * x[index] + y[index];
}
```

`blockDim.x` is threads per block. `blockIdx.x * blockDim.x` is the first logical element for
that block. The cast to `std::size_t` prevents narrow signed arithmetic for large arrays.

## Launch geometry

Choose a block size such as 128 or 256 threads, then round the grid upward:

```cpp
constexpr unsigned threads = 256;
unsigned blocks = static_cast<unsigned>((count + threads - 1) / threads);
kernel<<<blocks, threads>>>(...);
```

The final block usually has more threads than remaining elements, so the bounds check is
mandatory. Do not launch a grid with zero blocks for an empty array; treat empty input on the
host.

## Memory and transfer

`cudaMalloc` returns untyped device storage. `cudaMemcpyHostToDevice` and
`cudaMemcpyDeviceToHost` describe transfer direction. Multiplication of element count and
element size must be checked for overflow before allocation.

```cpp
float *device_x = nullptr;
CUDA_CHECK(cudaMalloc(&device_x, count * sizeof(float)));
CUDA_CHECK(cudaMemcpy(device_x, host_x.data(), bytes, cudaMemcpyHostToDevice));
```

RAII is the C++ technique of tying cleanup to an object's destructor. Even before writing a
full wrapper, structure code so every successful allocation is freed on every exit path.

## Floating-point comparison

GPU and CPU results may differ in final bits because instruction fusion and evaluation order
can differ. Compare with combined absolute and relative tolerance:

`abs(a-b) <= atol + rtol * abs(reference)`.

NaN requires explicit handling because every ordinary comparison with NaN is false. Correctness
tests need varied sizes around block boundaries: 0, 1, 255, 256, 257, and larger nonmultiples.

## CUDA syntax reference

Device pointer parameters are ordinary pointer syntax but point to device memory:

```cpp
__global__ void saxpy(float alpha, const float *x, const float *y,
                      float *output, std::size_t count);
```

`const float *` promises not to modify through that pointer. Host and device pointers are not
interchangeable merely because both are represented as addresses.
""",
        requirements=r"""## Build `vector_ops.cu`

Implement CUDA and CPU reference versions of:

- SAXPY: `out = alpha*x + y`;
- affine clamp: `out = min(max(scale*x + bias, low), high)`;
- one Euler step: `state += dt * derivative`.

Use float32 arrays, checked byte-size arithmetic, configurable block size, explicit bounds, and
complete CUDA error checks. Reuse device allocations across repeated Euler steps rather than
allocating inside the step loop.

The normal CLI should accept a length and iteration count and print transfer time, kernel time,
and maximum CPU/GPU error. Timing must use CUDA events around kernels and a host monotonic clock
around transfers.

`--self-test` must cover empty input and lengths around block boundaries, deterministic random
values, in-place Euler updates, NaN/Inf policy, and tolerance comparison. Print
`VECTOR_KERNELS_OK` only after all cases pass. Write `MAPPING.md` explaining the index formula,
round-up division, bounds check, asynchronous launch, transfer ownership, and tolerance choices.
""",
        files=[
            ExpectedFile(path="vector_ops.cu", purpose="Elementwise kernels, host references, timing, and self-tests.", language="cpp"),
            ExpectedFile(path="MAPPING.md", purpose="Thread mapping and numerical-correctness reference.", language="markdown"),
        ],
        test_source=_native_runner("vector_ops.cu", "VECTOR_KERNELS_OK"),
        minutes=360,
        depth="introductory",
    )


def _stencil_project() -> Project:
    return _project(
        project_id="cuda-stencil",
        title="Project 3: A Two-Dimensional Heat-Diffusion Stencil",
        summary="Port a NumPy grid update to a 2D CUDA launch with explicit boundary conditions and ping-pong state.",
        theory=r"""# Structured grids and stencil updates

Many simulations update each cell from a fixed neighborhood. A five-point heat stencil uses the
center and four axial neighbors. A NumPy implementation often uses slices; CUDA maps cells to a
two-dimensional grid of threads.

```cpp
int x = static_cast<int>(blockIdx.x * blockDim.x + threadIdx.x);
int y = static_cast<int>(blockIdx.y * blockDim.y + threadIdx.y);
if (x >= width || y >= height) return;
std::size_t index = static_cast<std::size_t>(y) * width + x;
```

C/C++ row-major arrays flatten `(y, x)` as `y*width+x`. Width, height, and pitch are distinct.
This project uses tightly packed rows first; pitched allocation is discussed as an optimization
for alignment and 2D copies.

## Boundary conditions are model semantics

Dirichlet boundaries hold fixed values. Neumann boundaries specify a derivative, often modeled
as a mirrored neighbor for zero flux. Periodic boundaries wrap opposite edges. Choose one policy
and make it explicit rather than allowing out-of-bounds reads.

## Time stepping and stability

For explicit diffusion with equal spacing, a common update is

`next = center + coefficient * (left + right + up + down - 4*center)`.

The coefficient combines diffusivity, timestep, and spacing. Stability constrains its value;
for this simple 2D scheme it should generally not exceed 0.25. GPU acceleration does not correct
an unstable numerical method.

## Ping-pong buffers

Every output cell must read the same old timestep. Updating in place introduces order dependence.
Allocate `current` and `next`, launch one step, then swap pointers:

```cpp
heat_step<<<grid, block>>>(current, next, width, height, coefficient);
CUDA_CHECK(cudaGetLastError());
std::swap(current, next);
```

After an odd number of swaps, the latest state may reside in the originally named second buffer.
Track ownership rather than assuming one pointer always holds the answer.

## CUDA syntax reference

```cpp
dim3 block(16, 16);
dim3 grid((width + block.x - 1) / block.x,
          (height + block.y - 1) / block.y);
```

`dim3` stores x/y/z unsigned dimensions. A 16×16 block has 256 threads. Adjacent x threads read
adjacent row-major values, which supports coalesced accesses.
""",
        requirements=r"""## Build `heat2d.cu`

Implement CPU and CUDA solvers for a float32 2D heat equation using a five-point stencil and
fixed Dirichlet boundary values. Accept width, height, step count, and coefficient. Reject
dimensions below 3, negative steps, and coefficient outside `[0, 0.25]`.

Allocate and transfer the initial grid once, execute all steps with two reusable device buffers,
and transfer the final grid once. Use a 2D launch, 64-bit-safe flattened indexes, explicit edge
handling, launch checks, and final synchronization.

`--self-test` must compare CPU/GPU results for rectangular grids, odd dimensions, one/many steps,
zero coefficient, and known impulse diffusion. Verify boundaries remain unchanged and print
`STENCIL_OK`.

Write `STENCIL.md` explaining row-major indexing, 2D grids/blocks, boundary conditions, numerical
stability, ping-pong ownership, transfer amortization, and how a shared-memory tiled version
would load halo cells.
""",
        files=[
            ExpectedFile(path="heat2d.cu", purpose="CPU and CUDA heat simulation with testable CLI.", language="cpp"),
            ExpectedFile(path="STENCIL.md", purpose="Numerical method, mapping, and boundary reference.", language="markdown"),
        ],
        test_source=_native_runner("heat2d.cu", "STENCIL_OK"),
        minutes=420,
        depth="intermediate",
    )


def _reduction_project() -> Project:
    return _project(
        project_id="cuda-reduction",
        title="Project 4: Parallel Reductions and Simulation Diagnostics",
        summary="Implement sums, extrema, and norms using shared memory and multi-stage reduction.",
        theory=r"""# Reductions have dependencies

An elementwise operation assigns independent output elements to threads. A reduction combines
many values into fewer values and therefore requires coordination. Examples include total mass,
maximum velocity, energy, residual norm, and convergence criteria.

A block reduction loads one or more values per thread into shared memory, synchronizes, and
combines pairs until one partial result remains. Shared memory is on-chip storage visible to
threads in one block.

```cpp
extern __shared__ float scratch[];
unsigned tid = threadIdx.x;
std::size_t index = blockIdx.x * blockDim.x + tid;
scratch[tid] = index < count ? input[index] : 0.0f;
__syncthreads();

for (unsigned stride = blockDim.x / 2; stride > 0; stride /= 2) {
    if (tid < stride) scratch[tid] += scratch[tid + stride];
    __syncthreads();
}
if (tid == 0) partial[blockIdx.x] = scratch[0];
```

Every thread in the block must reach each `__syncthreads()` in the same phase. Placing a barrier
inside a branch taken by only some threads can deadlock or produce undefined behavior.

## Multi-stage reduction

One block cannot generally reduce an arbitrary array. First produce one partial per block, then
reduce partials in another launch until one remains. The host can finish a small final set, but
that adds transfer/synchronization.

## Numerical behavior

Floating-point addition is not associative. Parallel tree order differs from sequential NumPy
order, so final bits differ. Double accumulation, pairwise structure, and compensated summation
can improve error at cost. Define accepted tolerance and NaN policy.

## Synchronization and dynamic shared memory

The third launch parameter allocates shared bytes:

```cpp
reduce_sum<<<blocks, threads, threads * sizeof(double)>>>(input, partial, count);
```

Shared memory lifetime is one block. It is not initialized automatically. Atomics can combine
block results but may serialize and produce nondeterministic order.
""",
        requirements=r"""## Build `reductions.cu`

Implement reusable reductions for float32 input:

- sum with double-precision accumulation;
- maximum absolute value;
- L2 norm;
- count of non-finite values.

Support any nonnegative length, including non-powers of two and arrays larger than one grid.
Use shared-memory block reductions and repeated device-side stages. Reuse temporary storage
across calls through a workspace object rather than allocating per stage.

Provide CPU references and event timing. `--self-test` must exercise 0, 1, powers of two,
off-by-one sizes, large arrays, negative values, extreme magnitudes, NaN/Inf policy, and repeated
workspace use. Print `REDUCTION_OK`.

Write `REDUCTION.md` covering dependency structure, shared memory, barrier convergence,
multi-stage design, neutral elements, floating-point order, occupancy costs, atomics versus
staging, and how reductions become simulation stopping criteria.
""",
        files=[
            ExpectedFile(path="reductions.cu", purpose="Shared-memory reductions and reusable workspace.", language="cpp"),
            ExpectedFile(path="REDUCTION.md", purpose="Reduction algorithms and numerical analysis.", language="markdown"),
        ],
        test_source=_native_runner("reductions.cu", "REDUCTION_OK"),
        minutes=480,
        depth="intermediate",
    )


def _particles_project() -> Project:
    return _project(
        project_id="cuda-particle-layout",
        title="Project 5: Particle State, Coalescing, and Memory Layout",
        summary="Compare array-of-structures and structure-of-arrays layouts in a particle update.",
        theory=r"""# Memory access often determines GPU performance

Global device memory has high bandwidth but high latency. A warp accesses memory most efficiently
when its threads request adjacent addresses that can be served by a small number of memory
transactions. This is coalescing.

An array of structures (AoS) stores all fields for particle 0, then particle 1. A structure of
arrays (SoA) stores all x positions contiguously, then y positions, and so on. If one kernel
reads only x positions, SoA gives adjacent x values to adjacent threads; AoS introduces a stride
of the whole structure.

```cpp
struct ParticleArrays {
    float *x;
    float *y;
    float *vx;
    float *vy;
};
```

This struct exists on the host and its pointer members must contain device addresses before being
passed by value to a kernel. Never copy a host pointer into device code and dereference it.

## Warp execution and divergence

Threads in a warp share instruction issue. If a branch condition differs, paths are executed
serially under masks. Short branches are not automatically disastrous, but particle boundary
logic and inactive-particle branches can reduce efficiency.

## Alignment and vector types

CUDA types such as `float2` provide aligned two-component storage. They can simplify loads when
all components are used, but alignment/padding must match host representation. Measure rather
than assuming a vector type is faster.

## CUDA syntax reference

One thread per particle:

```cpp
__global__ void advance(float *x, float *y, const float *vx, const float *vy,
                        float dt, std::size_t count) {
    std::size_t i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < count) {
        x[i] += dt * vx[i];
        y[i] += dt * vy[i];
    }
}
```

Use events for kernel timing after warmup. Synchronize the stop event before reading elapsed
milliseconds. Compare equal work and avoid including allocation/transfer in kernel-only metrics.
""",
        requirements=r"""## Build `particles.cu`

Implement CPU, CUDA AoS, CUDA SoA, and optional `float2` versions of a two-dimensional particle
integrator with position, velocity, mass, and active flag. Apply acceleration, advance velocity
and position, and reflect particles at rectangular boundaries.

Generate deterministic initial state on the host. Allocate once and run at least 1,000 steps.
Report allocation/transfer time separately from warmup-adjusted kernel time and effective bytes
processed per second for each layout.

`--self-test` compares every layout to the CPU for varied sizes, inactive particles, boundary
collisions, zero timestep, and many accumulated steps. Print `PARTICLE_LAYOUT_OK`.

Write `LAYOUT.md` with byte diagrams for AoS/SoA, warp coalescing analysis for each field,
alignment/padding, branch divergence, arithmetic intensity, timing methodology, and measured
results for at least three particle counts.
""",
        files=[
            ExpectedFile(path="particles.cu", purpose="Particle integrators and layout benchmark.", language="cpp"),
            ExpectedFile(path="LAYOUT.md", purpose="Memory-transaction and benchmark analysis.", language="markdown"),
        ],
        test_source=_native_runner("particles.cu", "PARTICLE_LAYOUT_OK"),
        minutes=540,
        depth="advanced",
    )


def _random_project() -> Project:
    return _project(
        project_id="cuda-random-simulation",
        title="Project 6: Reproducible Parallel Random Walks",
        summary="Implement deterministic per-trajectory random state and a Monte Carlo simulation.",
        theory=r"""# Parallel randomness is a state-allocation problem

Simulation needs random streams that are reproducible and sufficiently independent. A single
global generator would serialize threads and make results scheduling-dependent. Instead assign
state by logical trajectory or thread.

cuRAND provides host and device APIs. Device generators initialize a `curandState` from seed,
sequence, and offset:

```cpp
curand_init(seed, sequence_id, 0, &states[index]);
```

The seed selects an experiment; sequence separates logical streams; offset advances within one
stream. Persist states between kernels rather than reinitializing every timestep.

```cpp
curandState local = states[i];
float sample = curand_uniform(&local); // (0, 1]
states[i] = local;
```

Copying state to a local variable often reduces repeated global-memory traffic. Include
`<curand_kernel.h>` and link the required library when using host-side cuRAND APIs.

## Reproducibility choices

Reproducibility can mean same result for the same GPU/build or bitwise equality across all
architectures and toolkit versions. Library generators may not guarantee the latter. Store seed,
mapping, generator type, and version with results.

## Statistical validation

Exact sequence tests catch mapping mistakes. Distribution tests check mean/variance within
probabilistic tolerances but must avoid flaky thresholds. A Monte Carlo result also has sampling
uncertainty; increasing GPU speed does not eliminate it.

## Random-walk mapping

One thread can own one trajectory and perform all steps, producing regular memory behavior but
limited parallelism when trajectory count is small. Alternative mappings parallelize within a
trajectory and require scans/reductions. Begin with one trajectory per thread.
""",
        requirements=r"""## Build `random_walks.cu`

Simulate independent 2D random walks. One CUDA thread owns one walk, maintains persistent cuRAND
state, performs a configurable number of unit steps, and writes final x/y plus squared distance.

Expose seed, number of walks, and steps. Reusing a seed and mapping must reproduce outputs within
the documented toolkit/device scope. A second kernel should continue existing states for more
steps and match one uninterrupted run.

Compute mean x/y, mean squared displacement, and fraction returning to origin using your
reduction approach. Compare mean squared displacement to the theoretical step count with a
statistically justified tolerance.

`--self-test` checks repeatability, different-seed difference, continuation, zero steps, odd
sizes, state bounds, and distribution sanity. Print `RANDOM_WALKS_OK`.

Write `RANDOMNESS.md` covering pseudorandom state, seed/sequence/offset, per-thread ownership,
state persistence, reproducibility scope, Monte Carlo uncertainty, statistical versus exact
tests, and alternatives such as counter-based generators.
""",
        files=[
            ExpectedFile(path="random_walks.cu", purpose="cuRAND state management, simulation, and statistics.", language="cpp"),
            ExpectedFile(path="RANDOMNESS.md", purpose="Parallel RNG and statistical-validation reference.", language="markdown"),
        ],
        test_source=_native_runner("random_walks.cu", "RANDOM_WALKS_OK"),
        minutes=540,
        depth="advanced",
    )


def _simulation_project() -> Project:
    return _project(
        project_id="cuda-simulation-loop",
        title="Project 7: Architect a Multi-Kernel Simulation Timestep",
        summary="Turn a NumPy particle simulation into a persistent-device-state CUDA pipeline.",
        theory=r"""# Port the algorithm, not each NumPy line

A poor GPU port copies arrays to the GPU for one operation and immediately copies them back.
PCIe transfer and synchronization can dominate. A simulation should keep authoritative state on
the device across timesteps and transfer only initialization, checkpoints, diagnostics, and
final results.

Break a timestep into kernels according to data dependencies: compute forces, integrate state,
apply boundaries, and reduce diagnostics. Kernel launches in one stream execute in order, so a
later kernel sees earlier writes without a host synchronization. Synchronize only when the host
needs results or errors must be observed.

## Double buffering and state ownership

Some updates can be in place; neighborhood or all-pairs updates often need old/new buffers.
Document which arrays are inputs and outputs for each stage. Explicit ownership prevents stale
copies between Python, host C++, and device.

## All-pairs interactions

An N-body-style force is O(N²). A simple kernel assigns one target particle per thread and loops
over sources. Shared-memory tiling loads a block of source particles once, synchronizes, then
lets every target thread reuse them:

```cpp
extern __shared__ float2 tile[];
for (int base = 0; base < count; base += blockDim.x) {
    int source = base + threadIdx.x;
    tile[threadIdx.x] = source < count ? positions[source] : make_float2(0, 0);
    __syncthreads();
    int valid = min(static_cast<int>(blockDim.x), count - base);
    for (int j = 0; j < valid; ++j) { /* accumulate */ }
    __syncthreads();
}
```

Both barriers must be reached by every thread, including threads whose target index is out of
range. Bounds checks must surround target writes, not the entire tiled loop.

## Verification over time

Small per-step error can accumulate. Compare trajectories, conserved quantities, bounds, and
statistics over many steps. Decide whether exact trajectory agreement or bounded physical error
is the actual requirement.
""",
        requirements=r"""## Build `particle_sim.cu`

Implement a softened two-dimensional gravitational particle simulation with SoA state. Provide:

- CPU double-loop reference;
- naive one-target-thread CUDA force kernel;
- shared-memory tiled force kernel;
- semi-implicit Euler integration;
- reusable device-resident simulation object and diagnostics reductions.

The host transfers initial state once, runs many timesteps without full-state synchronization,
optionally samples energy every K steps, and copies final state once. Reject invalid mass,
timestep, softening, and sizes.

`--self-test` compares CPU, naive, and tiled forces for small nonmultiple sizes, checks one/many
steps, finite outputs, deterministic initialization, zero timestep, and bounded energy drift.
Print `SIMULATION_LOOP_OK`.

Write `SIMULATION.md` describing the NumPy reference, kernel dependency graph, synchronization
points, device-state ownership, tiled algorithm/barriers, numerical integrator, O(N²) scaling,
verification strategy, and future spatial-decomposition approaches.
""",
        files=[
            ExpectedFile(path="particle_sim.cu", purpose="CPU/naive/tiled simulation and persistent GPU state.", language="cpp"),
            ExpectedFile(path="SIMULATION.md", purpose="Algorithm, ownership, synchronization, and numerical reference.", language="markdown"),
        ],
        test_source=_native_runner("particle_sim.cu", "SIMULATION_LOOP_OK"),
        minutes=720,
        depth="advanced",
    )


def _streams_project() -> Project:
    return _project(
        project_id="cuda-streams",
        title="Project 8: Streams, Pinned Memory, and Overlapped Simulation Batches",
        summary="Build a double-buffered batch pipeline that overlaps transfer and execution.",
        theory=r"""# CUDA streams express ordered work queues

Operations submitted to one stream execute in order. Different streams may overlap when
dependencies and hardware resources permit. The default stream has special synchronization
semantics depending on compilation/runtime mode; use explicit non-default streams for a pipeline.

`cudaMemcpyAsync` is only meaningfully asynchronous for host-device transfers when host memory
is page-locked (pinned). Pageable memory may require staging and synchronization. Allocate pinned
buffers with `cudaMallocHost` or register suitable existing memory with `cudaHostRegister`.
Pinned memory is a limited system resource and should be reused and freed promptly.

## Double buffering

For batches `k`, use slot `k % 2`. Each slot owns pinned host input/output, device buffers, a
stream, and a completion event. Before reusing a slot, wait for its previous completion event.
Then fill input, enqueue H2D, kernel, D2H, and event record in that slot's stream.

```cpp
CUDA_CHECK(cudaStreamWaitEvent(stream, dependency, 0));
CUDA_CHECK(cudaMemcpyAsync(d_in, h_in, bytes, cudaMemcpyHostToDevice, stream));
kernel<<<grid, block, 0, stream>>>(d_in, d_out, count);
CUDA_CHECK(cudaMemcpyAsync(h_out, d_out, bytes, cudaMemcpyDeviceToHost, stream));
CUDA_CHECK(cudaEventRecord(done, stream));
```

Events can express cross-stream dependencies without globally synchronizing the device.

## Measuring overlap

GPU events measure elapsed time along stream timelines. Host wall time measures end-to-end
pipeline throughput. A timeline or Nsight Systems trace is stronger evidence of overlap than
adding separate stage times.

## Correctness and lifetime

The host must not modify pinned input or read output until the relevant operation is complete.
Every asynchronous operation captures pointer lifetimes beyond the call that enqueued it.
""",
        requirements=r"""## Build `stream_pipeline.cu`

Process many independent simulation batches with a configurable batch size. Each batch performs
H2D transfer, a compute-heavy deterministic kernel, and D2H transfer.

Implement serial and two-stream double-buffered paths with two complete resource slots. Use
pinned host buffers, per-slot device buffers, streams, and completion events. Handle a final
short batch without reading/writing beyond it. Reuse resources across the full run.

Report end-to-end wall time, throughput, individual stage event measurements, and whether the
device reports concurrent copy/execute capability. Do not claim overlap solely from capability;
include an Nsight Systems capture or event/timeline evidence in `STREAMS.md`.

`--self-test` compares serial/pipelined outputs for empty, one, two, many, and short-final batches,
then stresses slot reuse. Print `STREAM_PIPELINE_OK`.
""",
        files=[
            ExpectedFile(path="stream_pipeline.cu", purpose="Serial and overlapped batch pipeline.", language="cpp"),
            ExpectedFile(path="STREAMS.md", purpose="Stream ordering, pinned memory, lifetime, and overlap evidence.", language="markdown"),
        ],
        test_source=_native_runner("stream_pipeline.cu", "STREAM_PIPELINE_OK"),
        minutes=600,
        depth="advanced",
    )


def _profiling_project() -> Project:
    return _project(
        project_id="cuda-profiling",
        title="Project 9: Profile and Optimize a Memory-Bound Simulation Kernel",
        summary="Use measurements, occupancy, and a roofline-style model to optimize without changing results.",
        theory=r"""# Optimization begins with a falsifiable bottleneck

Wall-clock timing says whether the application improved; profilers explain where time went.
Nsight Systems shows CPU/GPU timelines, launches, transfers, and synchronization. Nsight Compute
collects kernel metrics such as memory throughput, occupancy, instruction mix, and warp behavior.

## Bandwidth and arithmetic intensity

Arithmetic intensity is useful operations per byte transferred from a memory level. A kernel
with low intensity is limited by available bandwidth once access is efficient. Estimate bytes
from the algorithm, measure runtime, and compute effective bandwidth:

`bytes_read_and_written / seconds`.

Compare to a device baseline, but remember caches, write allocation, and instruction overhead
make the model approximate.

## Occupancy is not the objective

Occupancy is active warps relative to hardware capacity. Registers, shared memory, block size,
and architecture limits constrain it. Enough warps help hide latency; maximum occupancy can
reduce per-thread resources and performance. Use `cudaOccupancyMaxPotentialBlockSize` as input,
not an unquestioned answer.

## Compiler and profiler syntax

Compile line information with `-lineinfo`; use optimization reports such as:

```text
nvcc -O3 -lineinfo -Xptxas=-v source.cu -o program
nsys profile -o timeline ./program ...
ncu --set full --kernel-name regex:kernel ./program ...
```

Profiler availability and permissions vary. Record exact commands, toolkit, clock/power state,
warmup, repetitions, and input.

## Controlled changes

Change one hypothesis at a time: access order, layout, redundant loads, branch structure, block
size, register pressure, shared memory, or fusion. Re-run correctness before performance.
""",
        requirements=r"""## Build `optimized_sim.cu`

Start with a deliberately straightforward memory-bound particle-field update. Preserve a
baseline kernel and implement at least three justified variants addressing measured issues,
such as SoA layout, load reuse, kernel fusion, read-only access, block-size tuning, or reduced
temporary traffic.

Provide deterministic CPU/reference validation and a benchmark harness with warmup, at least 20
timed repetitions, median/minimum, effective bandwidth, and result checks after every variant.
Avoid timing allocation, initialization, or transfers in kernel-only results.

`--self-test` validates all variants for boundary sizes and prints `PROFILING_OK`.

Write `PROFILE.md` as a reproducible report: device/tool versions, compile flags, input, profiler
commands, timeline observations, per-kernel metrics, arithmetic-intensity estimate, resource
usage, hypotheses, changes, correctness evidence, and final end-to-end speedup. Explain why
occupancy alone is insufficient.
""",
        files=[
            ExpectedFile(path="optimized_sim.cu", purpose="Baseline, optimized variants, validation, and benchmark.", language="cpp"),
            ExpectedFile(path="PROFILE.md", purpose="Reproducible profiler-driven optimization report.", language="markdown"),
        ],
        test_source=_native_runner("optimized_sim.cu", "PROFILING_OK"),
        minutes=720,
        depth="advanced",
    )


def _binding_project() -> Project:
    assertions = """    values = np.arange(257, dtype=np.float32)
    result = module.scale(values, 2.5)
    assert isinstance(result, np.ndarray) and result.dtype == np.float32
    np.testing.assert_allclose(result, values * 2.5, rtol=1e-6, atol=1e-6)
    assert result.flags.c_contiguous
    try:
        module.scale(values.astype(np.float64), 2.5)
        raise AssertionError("float64 input must be rejected")
    except (TypeError, ValueError):
        pass"""
    return _project(
        project_id="cuda-pybind-basics",
        title="Project 10: Expose a CUDA Kernel as a Python Extension",
        summary="Build a pybind11/CMake extension with explicit errors, resource ownership, and NumPy input validation.",
        theory=r"""# A Python extension is a native shared library

CPython imports a platform-specific shared object containing an initialization symbol. pybind11
generates the CPython API glue from C++ declarations but does not manage CUDA design for you.
The extension must validate Python objects, obtain array memory safely, allocate/copy/launch,
translate failures into Python exceptions, and release every resource.

## Build layers

CMake configures C++ and CUDA compilation, finds Python/pybind11, compiles `.cu` and `.cpp`
translation units, and links one extension module. Device declarations shared with C++ binding
code belong in a header compiled correctly under both compilers.

```cmake
cmake_minimum_required(VERSION 3.24)
project(cuda_sim LANGUAGES CXX CUDA)
find_package(pybind11 CONFIG REQUIRED)
pybind11_add_module(cuda_sim bindings.cpp kernels.cu)
target_compile_features(cuda_sim PRIVATE cxx_std_17)
set_target_properties(cuda_sim PROPERTIES CUDA_STANDARD 17)
```

## Binding syntax

```cpp
#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
namespace py = pybind11;

PYBIND11_MODULE(cuda_sim, module) {
    module.def("scale", &scale, py::arg("values"), py::arg("factor"));
}
```

`PYBIND11_MODULE` defines the import entry point. `py::array_t<float>` expresses a NumPy array
with float-compatible dtype. Flags can require C-contiguous storage and force casting, but silent
copies can hide performance and ownership. This project rejects incompatible inputs explicitly.

## Exceptions and RAII

Throw `py::value_error` for invalid Python arguments and `std::runtime_error` for CUDA failure;
pybind11 translates them. Device allocations should be owned by a C++ RAII class whose destructor
calls `cudaFree`. Destructors must not throw.

## GIL

The Global Interpreter Lock protects CPython state. Long CUDA synchronization blocks other Python
threads if held. Validate/access Python objects while holding the GIL, then use
`py::gil_scoped_release` around native work that does not touch Python APIs. Reacquire implicitly
when returning or throwing into Python.
""",
        requirements=r"""## Build module `cuda_scale`

Create `CMakeLists.txt`, `bindings.cpp`, `kernels.cu`, and `kernels.cuh`. Expose:

`scale(values: numpy.ndarray[float32], factor: float) -> numpy.ndarray[float32]`

Require one-dimensional, C-contiguous, native float32 input. Reject other dtype, dimensions, and
noncontiguous views without silently copying. Empty arrays return empty float32 arrays. Allocate
a new output; do not mutate input.

Use checked byte arithmetic, RAII device allocation, explicit H2D/kernel/D2H, launch/error checks,
and release the GIL around CUDA work after extracting safe pointers/metadata. Translate errors
into informative Python exceptions.

The supplied integration test configures CMake using `python3 -m pybind11 --cmakedir`, builds,
imports, validates numerical results and dtype/layout rejection.

Write `BINDINGS.md` covering CPython extensions, pybind11 module syntax, CMake CUDA linking,
Python exceptions, GIL boundaries, RAII, array validation, copies, and why returning a new NumPy
owner is simpler than exposing device memory.
""",
        files=[
            ExpectedFile(path="CMakeLists.txt", purpose="CMake C++/CUDA/pybind11 extension build.", language="cmake"),
            ExpectedFile(path="bindings.cpp", purpose="Python API, validation, exceptions, and GIL handling.", language="cpp"),
            ExpectedFile(path="kernels.cu", purpose="CUDA scale kernel and checked launcher.", language="cpp"),
            ExpectedFile(path="kernels.cuh", purpose="C++ declarations shared across translation units.", language="cpp"),
            ExpectedFile(path="BINDINGS.md", purpose="Python extension architecture and ownership reference.", language="markdown"),
        ],
        test_source=_binding_runner("cuda_scale", assertions),
        minutes=720,
        depth="advanced",
        binding=True,
    )


def _numpy_project() -> Project:
    assertions = """    base = np.arange(60, dtype=np.float32).reshape(10, 6)
    out = module.step(base.copy(), 0.25)
    assert out.shape == base.shape and out.dtype == np.float32
    assert np.isfinite(out).all()
    view = base[:, ::2]
    try:
        module.step(view, 0.25)
        raise AssertionError("strided input must be explicitly rejected")
    except (TypeError, ValueError):
        pass
    assert module.device_total(base) == np.testing.assert_allclose(module.device_total(base), base.sum(), rtol=1e-5)"""
    # Replace the intentionally expression-hostile last assertion with valid executable source.
    assertions = assertions.replace(
        "assert module.device_total(base) == np.testing.assert_allclose(module.device_total(base), base.sum(), rtol=1e-5)",
        "np.testing.assert_allclose(module.device_total(base), base.sum(), rtol=1e-5)",
    )
    return _project(
        project_id="cuda-numpy-contracts",
        title="Project 11: NumPy Shape, Stride, Lifetime, and Asynchronous Contracts",
        summary="Design a binding that treats dtype, shape, strides, ownership, GIL, and CUDA lifetime as public API.",
        theory=r"""# A NumPy array is metadata plus storage

An ndarray has a data pointer, dtype, shape, strides, flags, and an owner/base chain. A
two-dimensional C-contiguous float32 array has row stride `columns*sizeof(float)` and column
stride `sizeof(float)`. Slices and transposes may be noncontiguous or have negative strides.
Passing only a pointer and element count can silently misinterpret them.

pybind11 buffer information exposes:

```cpp
py::buffer_info info = array.request();
info.ptr; info.itemsize; info.ndim; info.shape; info.strides;
```

Validate dtype format, dimensions, nonnegative expected shape, and exact strides before native
code. Decide whether the API rejects, copies, or supports arbitrary strides; document it.

## Ownership and lifetime

A pointer borrowed from NumPy remains valid only while its owning Python objects live and are
not resized. Synchronous code can keep a `py::array` local until completion. Asynchronous CUDA
work that outlives the call must retain a Python owner and pinned-memory registration, or copy
into independently owned storage. Returning while DMA still uses a temporary pointer is a
use-after-free.

## GIL and threads

Extract and validate Python metadata under the GIL. Releasing it allows other Python threads,
but native code must not call Python APIs until reacquired. CUDA contexts are host-thread
associated through runtime state; document how extension calls choose device and stream.

## Zero-copy terminology

Ordinary NumPy memory is host memory and cannot become device global memory without transfer.
Pinned mapped host memory can be device-addressable on supported systems but has very different
latency/bandwidth. Unified memory is another allocation model, not automatic zero-copy for any
ndarray. CUDA Array Interface and DLPack describe device arrays from GPU-aware libraries; NumPy
itself conventionally represents host arrays.

## Reductions and synchronization

A Python scalar return requires the host to receive the final value, so `device_total` must
synchronize before constructing a Python float. An array-returning synchronous API similarly
must complete D2H before return unless it exposes an explicit future/event object.
""",
        requirements=r"""## Build module `cuda_array_ops`

Expose:

- `step(state, dt)` for a two-dimensional C-contiguous float32 state array, returning new output;
- `step_inplace(state, dt)` with clearly documented mutation and synchronous completion;
- `device_total(state)` using a CUDA reduction and returning Python float;
- `device_info()` returning a Python dictionary with current device and relevant limits.

Reject wrong dtype, rank, noncontiguous/negative-stride arrays, invalid dt, and overflowed byte
counts. Handle empty dimensions. Keep Python owners alive through all transfers, release the GIL
only after validation, and do not touch Python APIs while released.

Use CMake/pybind11 and RAII wrappers for device memory, streams, and events. The tests build/import
the module, exercise normal and strided arrays, check shape/dtype, finite results, and reduction.

Write `ARRAY_CONTRACTS.md` as an API reference for ndarray dtype/shape/strides/flags, ownership
and base chains, GIL release, asynchronous lifetime, pinned/mapped/unified memory, synchronization,
and future interoperability with CUDA Array Interface or DLPack.
""",
        files=[
            ExpectedFile(path="CMakeLists.txt", purpose="Build for cuda_array_ops.", language="cmake"),
            ExpectedFile(path="bindings.cpp", purpose="NumPy contract validation and Python API.", language="cpp"),
            ExpectedFile(path="kernels.cu", purpose="State update, reduction, and RAII implementation.", language="cpp"),
            ExpectedFile(path="kernels.cuh", purpose="Shared declarations.", language="cpp"),
            ExpectedFile(path="ARRAY_CONTRACTS.md", purpose="NumPy/CUDA ownership and layout reference.", language="markdown"),
        ],
        test_source=_binding_runner("cuda_array_ops", assertions),
        minutes=780,
        depth="advanced",
        binding=True,
    )


def _capstone_project() -> Project:
    assertions = """    positions = np.array([[0., 0.], [1., 0.], [0., 1.]], dtype=np.float32)
    velocities = np.zeros_like(positions)
    masses = np.ones(3, dtype=np.float32)
    sim = module.Simulation(positions, velocities, masses, softening=0.05)
    sim.step(0.001, steps=5)
    output = sim.positions()
    assert output.shape == (3, 2) and output.dtype == np.float32
    assert np.isfinite(output).all()
    stats = sim.diagnostics()
    assert {"kinetic_energy", "potential_energy", "steps"} <= set(stats)
    assert stats["steps"] == 5"""
    return _project(
        project_id="cuda-python-capstone",
        title="Project 12: Package a NumPy Simulation as a CUDA Extension",
        summary="Deliver a tested Python package with persistent GPU state, explicit synchronization, profiling, and a NumPy reference.",
        theory=r"""# A production-shaped simulation boundary

The capstone combines numerical design, kernels, memory ownership, Python API design, building,
testing, and profiling. The goal is not merely a fast kernel; it is a usable Python component
whose behavior can replace a NumPy simulation without hidden lifetime or correctness surprises.

## Define the Python contract first

A `Simulation` object owns persistent device arrays and step count. Construction validates and
copies initial NumPy state. `step(dt, steps)` advances device state without copying complete
arrays to host. `positions()` is an explicit synchronization/copy boundary.
`diagnostics()` computes compact reductions. This makes transfer cost visible in the API.

pybind11 class syntax:

```cpp
py::class_<Simulation>(module, "Simulation")
    .def(py::init<py::array, py::array, py::array, float>())
    .def("step", &Simulation::step, py::arg("dt"), py::arg("steps") = 1)
    .def("positions", &Simulation::positions)
    .def("diagnostics", &Simulation::diagnostics);
```

The C++ class follows the rule of five or disables copying. CUDA resources need one owner.
Move construction can transfer pointer ownership and null the source. Destruction frees resources
without throwing. Python object destruction may occur during interpreter shutdown, so cleanup
should avoid Python callbacks.

## Build and packaging

CMake produces the extension. A modern Python package can use `scikit-build-core` in
`pyproject.toml` to drive CMake and build a wheel. The wheel is platform-, Python-ABI-, and CUDA-
environment-specific unless dependencies are bundled under a deliberate policy. Record supported
Python, NumPy, driver, toolkit, GPU architectures, and Linux ABI expectations.

## Testing layers

1. CPU/NumPy reference tests for model equations.
2. Kernel tests for small known states and awkward sizes.
3. Binding tests for dtype, shape, lifetime, exceptions, and repeated calls.
4. Long-run numerical tests for drift/invariants.
5. Performance tests with warmup and separate transfer/kernel/end-to-end timing.
6. Packaging tests in a clean virtual environment.

## Performance interpretation

Report break-even size versus NumPy, not only the largest speedup. Include extension import and
construction separately from steady-state stepping. Avoid synchronizing each step merely for
timing. Use events or profiler ranges around logical phases.

NVTX ranges can label profiler timelines:

```cpp
nvtxRangePushA("simulation_step");
// launches
nvtxRangePop();
```

## Failure and device policy

Allow explicit device selection or document current-device behavior. Report allocation failure,
invalid device, launch error, and context loss as informative exceptions. Do not leave partially
constructed resources. A CUDA error can poison later operations; fail clearly rather than
returning stale arrays.
""",
        requirements=r"""## Build package `cuda_particle_sim`

Start with a readable NumPy reference package. Implement a pybind11 `Simulation` class owning
SoA device position, velocity, mass, force, workspace, stream, and events.

Required Python API:

- constructor `(positions, velocities, masses, softening, device=0)`;
- `step(dt, steps=1)` with persistent device state and GIL release;
- `positions()` and `velocities()` returning new float32 NumPy arrays;
- `diagnostics()` returning step count, kinetic energy, potential energy, and finite-state flag;
- `synchronize()` and a meaningful `repr`.

Validate all dtype/shape/contiguity/value constraints. Implement naive and tiled force kernels
selectable for validation, semi-implicit integration, reduction diagnostics, RAII, move-safe
ownership, checked APIs, and explicit synchronization boundaries.

Add `pyproject.toml`, `CMakeLists.txt`, package Python files, tests, and README. Build a wheel with
scikit-build-core, install it into a clean virtual environment, and run tests there. Include a
benchmark comparing NumPy and CUDA over sizes/step counts, with warmup, medians, transfer versus
kernel versus end-to-end time, and break-even analysis.

The supplied integration test builds the core CMake extension and validates construction,
stepping, finite output, shape/dtype, and diagnostics. Your own tests must additionally cover
invalid arrays, zero particles, repeated extraction, multiple instances, exceptions, and the
NumPy trajectory reference.

Write `PORTING_GUIDE.md` as a reference documenting equations, data layout, ownership across
Python/host/device, API synchronization, kernels, numerical tolerances, profiler evidence,
packaging compatibility, and a repeatable method for porting another NumPy simulation.
""",
        files=[
            ExpectedFile(path="CMakeLists.txt", purpose="CUDA/pybind11 extension build.", language="cmake"),
            ExpectedFile(path="pyproject.toml", purpose="Wheel build and Python package metadata.", language="toml"),
            ExpectedFile(path="bindings.cpp", purpose="Simulation Python class and validation.", language="cpp"),
            ExpectedFile(path="kernels.cu", purpose="Simulation kernels, reductions, and resource implementation.", language="cpp"),
            ExpectedFile(path="kernels.cuh", purpose="Simulation class and launcher declarations.", language="cpp"),
            ExpectedFile(path="cuda_particle_sim/__init__.py", purpose="Public Python package API.", language="python"),
            ExpectedFile(path="cuda_particle_sim/reference.py", purpose="NumPy reference simulation.", language="python"),
            ExpectedFile(path="tests/test_simulation.py", purpose="Python behavior and numerical tests.", language="python"),
            ExpectedFile(path="PORTING_GUIDE.md", purpose="Complete NumPy-to-CUDA porting reference.", language="markdown"),
        ],
        test_source=_binding_runner("cuda_particle_sim_core", assertions),
        minutes=1200,
        depth="advanced",
        binding=True,
    )


_CUDA_REFERENCE = {
    "cuda-device-model": r"""

## Reference: compilation and execution lifecycle

`nvcc` is a compiler driver. It separates device-decorated code, invokes CUDA compilation for
device targets, and invokes a supported host C++ compiler for host code. File extension `.cu`
enables CUDA language handling. A command such as

```text
nvcc -std=c++17 -O2 -lineinfo -arch=sm_86 device_report.cu -o device_report
```

selects C++17, optimization, profiler line information, and one GPU machine-code target.
For distributable binaries, use `-gencode` entries to include several SASS targets and optionally
PTX. Larger target sets increase binary size and build time.

The CUDA runtime lazily creates a context on first substantial use. Context initialization can
make the first operation much slower than later operations; warm up before benchmarking. Runtime
device numbers reflect visibility after `CUDA_VISIBLE_DEVICES`, not necessarily physical labels
shown elsewhere.

Kernel arguments are copied into launch parameter storage. Passing a pointer copies the address,
not the pointed-to data. That address must refer to memory valid in the selected device context.
Host stack/heap addresses are normally not device-dereferenceable.

`cudaDeviceSynchronize` waits for all preceding work on the current device and is useful during
bring-up, but global synchronization after every launch destroys overlap. Later lessons replace
it with stream/event dependencies and synchronize only at API boundaries.
""",
    "cuda-vector-kernels": r"""

## Reference: allocation, indexing, and timing

CUDA runtime allocation signatures take `void **`, while C++ does not implicitly convert a typed
double pointer. A common explicit form is:

```cpp
CUDA_CHECK(cudaMalloc(reinterpret_cast<void **>(&device_x), bytes));
```

Modern CUDA headers may provide typed overload behavior in some contexts, but understanding the
underlying untyped allocation is important. Check `count > SIZE_MAX / sizeof(float)` before
computing `bytes`.

Grid dimensions have finite integer limits. For very large arrays, use a grid-stride loop:

```cpp
for (std::size_t i = blockIdx.x * blockDim.x + threadIdx.x;
     i < count;
     i += static_cast<std::size_t>(blockDim.x) * gridDim.x) {
    output[i] = alpha * x[i] + y[i];
}
```

This lets a bounded grid process arbitrary length and gives each thread multiple elements.

CUDA events are recorded into a stream. Event elapsed time measures GPU timeline duration between
completed event records:

```cpp
cudaEventRecord(start);
kernel<<<grid, block>>>(...);
cudaEventRecord(stop);
cudaEventSynchronize(stop);
cudaEventElapsedTime(&milliseconds, start, stop);
```

Events do not measure ordinary CPU allocation or pageable-host preparation. Use
`std::chrono::steady_clock` for host wall time. Run warmup iterations to exclude context creation,
JIT compilation, and cold caches from steady-state measurements.

NumPy defaults can differ in dtype: Python literals may promote expressions. Keep a float32
reference explicitly (`np.float32`) when validating float CUDA kernels.
""",
    "cuda-stencil": r"""

## Reference: multidimensional memory and stencil correctness

A C/C++ pointer contains no shape. Width and height must travel with it, and every indexing
expression must use the same convention. `cudaMallocPitch` can return a row stride larger than
`width*sizeof(T)`; kernels then address rows through byte arithmetic:

```cpp
char *row = reinterpret_cast<char *>(data) + y * pitch;
float value = reinterpret_cast<float *>(row)[x];
```

Do not use tight `y*width+x` indexing on pitched storage.

For Dirichlet boundaries, either copy the old boundary to output or write configured values every
step. Threads outside the interior still need deterministic output. For periodic boundaries,
modulo with negative indexes needs care; explicit conditional wrap is often clearer.

The finite-difference derivation begins from
`du/dt = diffusivity * (d²u/dx² + d²u/dy²)`. Centered spatial differences and forward Euler time
produce the five-point formula. With equal spacing, coefficient is
`diffusivity*dt/(dx*dx)`. The stability bound is a property of this discretization, not CUDA.

Shared-memory tiling allocates a block interior plus halo. Threads cooperatively load center and
edge values, synchronize, compute, then leave. Corner/edge blocks need bounds. The halo overhead
is proportionally smaller for larger tiles, while larger tiles consume more threads/shared memory.
Bank conflicts and occupancy also matter.

To compare many timesteps, examine maximum absolute/relative error and physically meaningful
properties. A one-step match does not reveal pointer-swap mistakes that appear on odd/even counts.
""",
    "cuda-reduction": r"""

## Reference: reduction design choices

The simple halving loop assumes a power-of-two block size. Either enforce that launch invariant
or implement a reduction that correctly handles arbitrary active counts. Loading two input
elements per thread can halve blocks and improve work per synchronization:

```cpp
std::size_t first = blockIdx.x * (blockDim.x * 2) + threadIdx.x;
double value = first < count ? input[first] : 0.0;
if (first + blockDim.x < count) value += input[first + blockDim.x];
scratch[threadIdx.x] = value;
```

Use neutral elements appropriate to each operation: zero for sum/count, negative infinity for
maximum. L2 norm should accumulate squares then take square root once. Squaring extreme values
can overflow even when inputs are finite; document numeric range.

Warp shuffle instructions exchange register values without shared memory:

```cpp
value += __shfl_down_sync(0xffffffffu, value, offset);
```

The mask must identify participating lanes, especially for partial warps. A common optimized
design reduces within warps, stores one value per warp in shared memory, then lets one warp reduce
those partials. Begin with the fully synchronized version and optimize only after correctness.

Temporary storage size changes as partial count shrinks. A workspace can allocate two partial
buffers sized for the first stage and ping-pong them. Do not overwrite input unless the API says
so. Each stage launch is ordered in one stream; host synchronization is needed only before reading
the scalar.

Determinism depends on reduction tree, block size, and scheduling of atomics. Fixed staged trees
are more reproducible than global atomic accumulation.
""",
    "cuda-particle-layout": r"""

## Reference: transactions, caches, and layout measurement

Global memory requests from a warp are combined into naturally aligned memory transactions.
Exact transaction sectors depend on architecture and cache level, but adjacent, aligned access
is the durable design principle. A stride equal to a large particle struct can make each lane
touch a different transaction.

AoS can be appropriate when every thread consumes every field together and structures are
compact/aligned. SoA is usually favorable when kernels use subsets of fields or when adjacent
threads consume the same field. Array-of-structures-of-arrays (AoSoA) groups particles in
warp-sized tiles and can balance locality with object grouping.

`float2` generally has 8-byte size/alignment; `float4` 16. Never assume a host-defined struct's
padding matches a serialized or foreign layout without `static_assert(sizeof(...))` and alignment
checks. pybind11/NumPy structured dtypes later add another layout contract.

Effective bandwidth for one update estimates bytes actually required by the algorithm, for
example reads of x/y/vx/vy/mass/active and writes of updated fields. Cache reuse and write traffic
make this an estimate. Compare kernels under the same state, timestep, warmup, iteration count,
and synchronization.

Branches are executed per warp under active masks. Reorganizing active particles can reduce
divergence but costs compaction and changes ordering. Measure active fraction and branch efficiency
before adding complexity.

Use Nsight Compute memory metrics to distinguish requested load/store bytes from DRAM traffic and
to identify uncoalesced sectors. Wall-time differences alone do not prove the proposed mechanism.
""",
    "cuda-random-simulation": r"""

## Reference: random-stream engineering

Pseudorandom generators deterministically transform state. Independence is an analytical property
of stream construction, not merely different seed integers. cuRAND generator families have
different state sizes, periods, skip-ahead properties, and statistical/performance tradeoffs.
`curandStatePhilox4_32_10_t` is counter-based and can generate several values efficiently;
XORWOW is historically common with a larger mutable-state workflow.

State arrays consume global memory and initialization time. Initialize once:

```cpp
__global__ void init_rng(curandStatePhilox4_32_10_t *states,
                         unsigned long long seed, std::size_t n) {
    std::size_t i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) curand_init(seed, i, 0, &states[i]);
}
```

The sequence identifier should be a stable logical trajectory ID, not a transient hardware
schedule property. A grid-stride thread processing several trajectories needs one distinct state
per trajectory or a documented assignment.

`curand_uniform` returns values in `(0,1]`; mapping to discrete directions must avoid a boundary
bias. For four equiprobable directions, transform a random integer or divide the interval with
care. Persist the updated local state back exactly once after all steps.

Statistical tests have false-positive rates. Test exact repeatability first, then broad moment
bounds chosen from sampling theory. For N independent 2D unit walks of S steps, expected squared
distance is S, while finite-sample deviation scales with sample count. Record N, S, generator,
seed, toolkit, and mapping in results.

Counter-based generation can derive values from `(seed, trajectory, timestep)` without a large
state array, which simplifies random access and reproducibility in simulation pipelines.
""",
    "cuda-simulation-loop": r"""

## Reference: simulation kernel graphs and numerical validation

Write a data-dependency table before kernels. Force calculation reads all old positions and
masses and writes force/acceleration. Integration reads old velocity plus new acceleration and
writes new velocity/position. Diagnostics read a coherent chosen state. This table determines
where in-place updates are legal.

Semi-implicit Euler updates velocity before position:

`v_(n+1) = v_n + a(x_n) dt`

`x_(n+1) = x_n + v_(n+1) dt`

It often behaves better for mechanical systems than forward Euler but is still first order.
Softening replaces a singular distance term with something like
`(r² + epsilon²)^(3/2)`; its value changes the model and must be validated.

In a tiled N-body kernel, threads without a valid target must still participate in tile loads and
barriers. Use `target_valid` to guard force accumulation/write, not an early return before
`__syncthreads`. Source loads beyond N receive neutral values, and the loop's valid source count
prevents using them.

Persistent state can be represented by a C++ class holding device pointers and workspace. Its
constructor allocates after validation; destructor frees; copying is deleted; movement transfers
ownership. A `step(stream)` method launches ordered kernels without implicit global sync. A
diagnostic method can enqueue reductions and synchronize only its compact outputs.

Validate pairwise forces for symmetry, net-force behavior, finite values, and CPU agreement.
Trajectory comparisons need tolerances that grow with steps; conserved energy/momentum reveal
systematic defects that pointwise snapshots can miss.
""",
    "cuda-streams": r"""

## Reference: stream ordering and host-memory registration

The legacy default stream can synchronize with work in other streams. Per-thread default-stream
mode changes this behavior. Explicitly created streams make dependencies visible:

```cpp
cudaStream_t stream = nullptr;
CUDA_CHECK(cudaStreamCreateWithFlags(&stream, cudaStreamNonBlocking));
```

Destroy a stream only after its work is complete. RAII wrappers should synchronize or otherwise
enforce lifetime before destruction.

`cudaMallocHost` allocates pinned host memory owned by CUDA. `cudaHostRegister` pins an existing
range, but alignment, ownership, and unregister timing matter. Registering arbitrary NumPy
buffers later requires ensuring the array outlives every transfer and avoiding excessive pinned
memory that reduces OS paging flexibility.

An event recorded in stream A becomes complete after all earlier A work. Stream B can wait without
blocking the host:

```cpp
cudaEventRecord(ready, stream_a);
cudaStreamWaitEvent(stream_b, ready, 0);
```

Event timing is meaningful when events are in a compatible timeline. Disable timing on pure
dependency events with `cudaEventDisableTiming` to reduce overhead.

Overlap requires hardware copy engines, sufficient independent work, pinned memory, and absence
of hidden synchronization. The pageable allocator, default stream, synchronous copies,
`cudaFree` behavior, or immediate event synchronization can serialize the pipeline.

Use Nsight Systems to verify H2D, kernel, and D2H regions overlap. End-to-end throughput should
include slot filling/draining and final synchronization.
""",
    "cuda-profiling": r"""

## Reference: interpreting profiler evidence

Nsight Systems answers “when and where did CPU/GPU work occur?” It reveals launch gaps, Python
overhead, synchronization, transfers, stream overlap, and repeated allocations. Nsight Compute
answers “how did one kernel use the GPU?” It replays kernels to collect counters, which changes
wall time and should not be used as an application timing run.

Important kernel quantities include achieved memory bandwidth, requested versus transferred
sectors, cache hit rates, eligible/active warps, branch efficiency, instructions, registers per
thread, shared memory per block, and occupancy limiters. Metric names vary by architecture/tool
version; record the exact report rather than presenting one name as universal.

The roofline model compares arithmetic intensity with compute and memory ceilings. Count useful
operations consistently (for example whether fused multiply-add is one instruction or two FLOPs)
and count algorithmic bytes at the intended memory level. A point near the bandwidth roof is not
improved by adding occupancy unless latency or access inefficiency remains.

Compiler `-Xptxas=-v` reports register and shared-memory use. Limiting registers with
`--maxrregcount` can increase occupancy but spill into local memory, which resides in device
memory and may make performance worse.

Benchmark variance comes from clocks, power, other processes, thermal state, context warmup, and
input. Use repetitions, medians/minima, fixed inputs, correctness checks, and end-to-end results.
An optimized kernel that increases Python transfer overhead may not improve the simulation.
""",
    "cuda-pybind-basics": r"""

## Reference: extension compilation and error boundaries

`bindings.cpp` is compiled as host C++; it cannot contain launch syntax unless compiled by nvcc.
Expose ordinary host launcher declarations in `kernels.cuh` and implement launches in
`kernels.cu`. CMake's CUDA language support handles device linking when required.

A minimal launcher boundary:

```cpp
void launch_scale(const float *input, float *output, std::size_t count,
                  float factor, cudaStream_t stream) {
    if (count == 0) return;
    scale_kernel<<<grid_for(count), 256, 0, stream>>>(...);
    CUDA_CHECK(cudaGetLastError());
}
```

The binding function validates `py::array` while holding the GIL. `request()` returns metadata;
`mutable_data()`/`data()` provide host pointers under the array's lifetime. Create the output
array before releasing the GIL, then copy and synchronize without Python calls.

```cpp
py::array_t<float> output(input.size());
{
    py::gil_scoped_release release;
    // CUDA work using previously captured plain pointers and sizes.
}
return output;
```

If native work throws while the GIL is released, destructors run and pybind11 reacquires at scope
exit before translating the exception. Ensure CUDA RAII destructors do not throw or call Python.

Module filename includes Python ABI/platform tags. Import errors can arise from missing shared
libraries, incorrect initialization name, incompatible ABI, or unresolved CUDA runtime. Inspect
with `ldd` and match `PYBIND11_MODULE` name to the built target.

Use `py::array_t<float, py::array::c_style>` for strict contiguous representation, but verify
whether pybind11's flags allow conversion. Omitting `forcecast` and checking dtype explicitly
prevents hidden copies.
""",
    "cuda-numpy-contracts": r"""

## Reference: ndarray validation and ownership

NumPy dtype is more than element size: kind, width, byte order, alignment, and structured fields
matter. pybind11's typed array normally handles native float32, but document native-endian
requirements. Validate `info.ndim`, every `shape` dimension, `itemsize`, and strides.

For a C-contiguous `(rows, columns)` float32 array:

```cpp
info.strides[1] == static_cast<py::ssize_t>(sizeof(float))
info.strides[0] == static_cast<py::ssize_t>(columns * sizeof(float))
```

Empty dimensions can make multiple stride patterns valid, so use NumPy flags or a policy that
special-cases zero-size. Multiply dimensions with overflow checks before converting to `size_t`.

An in-place function needs a writable array. Check `array.writeable()` (or relevant pybind11 API)
and finish D2H before return. A returned new array owns its host memory through Python.

Releasing the GIL does not pin or preserve an object by itself. The C++ `py::array` local remains
alive through scope, but no Python API may be used while released. Capture plain pointer, shape,
and count first. Asynchronous return would require an object owning the array, stream/event,
device allocation, and completion protocol.

For repeated simulation, copying full state for each function call is inefficient. A Python-
visible C++ class can own device state. NumPy methods then become explicit upload/download
boundaries. CUDA Array Interface or DLPack can later accept device-resident arrays without
round-tripping through NumPy host memory, but require producer lifetime and stream coordination.
""",
    "cuda-python-capstone": r"""

## Reference: package architecture and release validation

Separate layers: pure Python reference/API, pybind11 translation, C++ resource-owning simulation,
CUDA launchers/kernels, and build metadata. This makes each layer testable and prevents Python
details from leaking into numerical kernels.

The C++ simulation class should delete copying:

```cpp
Simulation(const Simulation &) = delete;
Simulation &operator=(const Simulation &) = delete;
Simulation(Simulation &&other) noexcept;
Simulation &operator=(Simulation &&other) noexcept;
~Simulation() noexcept;
```

Move operations transfer every pointer/stream/event and reset the source. Partial constructor
failure is safest when members are RAII objects constructed independently.

`pyproject.toml` declares a build backend such as scikit-build-core and build requirements.
CMake installs the extension into the Python package destination. Test both editable/developer
build and a wheel installed into a clean virtual environment. Do not assume the build machine's
`LD_LIBRARY_PATH` exists for users.

CUDA compatibility has layers: wheel Python ABI and platform, C++ runtime/glibc expectations,
CUDA runtime linkage, minimum driver, embedded GPU architectures/PTX, and optional libraries.
Document what is linked dynamically and inspect the built extension with `ldd`.

For benchmarking, time NumPy reference, object construction/upload, repeated `step`, diagnostics,
and download separately. Warm both paths, use synchronized CUDA events for GPU phases and host
steady clock for API wall time. Report correctness tolerance and break-even particle/step counts.

Use semantic versioning for the Python API and preserve model equations/configuration in saved
metadata. Performance changes must rerun numerical regression tests; compiler fast-math flags
are model-affecting choices, not free optimization.
""",
}
