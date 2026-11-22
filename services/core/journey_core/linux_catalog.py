from __future__ import annotations

import sys

from .schemas import CommandSpec, Course, ExpectedFile, MachineProfile, Project, TestFile


def _commands(prefix: str, purpose: str, guidance: str) -> list[CommandSpec]:
    return [
        CommandSpec(
            id=f"linux-{prefix}-bash",
            title="Verify Bash and Linux",
            purpose="Confirms GNU Bash and the Linux proc filesystem are available.",
            executable="bash",
            args=["-c", 'printf "Bash %s\\n" "$BASH_VERSION"; test -r /proc/self/status'],
            platforms=["linux"],
            failure_guidance="This course requires Linux, Bash, and a readable /proc filesystem.",
            kind="environment",
        ),
        CommandSpec(
            id=f"linux-{prefix}-tests",
            title="Run project integration tests",
            purpose=purpose,
            executable=sys.executable,
            args=["{tests_dir}/run_tests.py", "{workspace}"],
            timeout_seconds=90,
            platforms=["linux"],
            failure_guidance=guidance,
            kind="test",
        ),
    ]


def _project(
    *,
    project_id: str,
    title: str,
    summary: str,
    theory: str,
    requirements: str,
    script: str,
    script_purpose: str,
    document: str,
    document_purpose: str,
    tests: str,
    minutes: int,
    depth: str,
    guidance: str,
    extra_files: list[ExpectedFile] | None = None,
) -> Project:
    return Project(
        id=project_id,
        title=title,
        summary=summary,
        theory_markdown=(
            theory
            + _REFERENCE_CHAPTERS.get(project_id, "")
            + _SUPPLEMENTAL_REFERENCE.get(project_id, "")
            + _SYNTAX_REFERENCE.get(project_id, "")
        ),
        requirements_markdown=requirements,
        expected_files=[
            ExpectedFile(path=script, purpose=script_purpose, language="shell"),
            ExpectedFile(path=document, purpose=document_purpose, language="markdown"),
            *(extra_files or []),
        ],
        test_files=[TestFile(path="run_tests.py", content=tests)],
        commands=_commands(project_id, f"Exercises the real behavior of {script} with isolated fixtures.", guidance),
        estimated_minutes=minutes,
        environment_depth=depth,
    )


def create_linux_course(machine: MachineProfile) -> Course:
    return Course(
        id="builtin-linux-bash-internals-v1",
        title="Linux from the Shell: Twenty Lessons and Systems Projects",
        topic="Bash, Linux interfaces, and operating-system internals",
        description=(
            "Learn Bash from first principles in eight tutorial projects, then use it in twelve "
            "larger projects that examine Linux files, permissions, processes, descriptors, "
            "hardware, networks, mounts, logs, services, backups, and incident evidence."
        ),
        learner_assumptions=[
            "You know basic shell navigation and can edit a Bash script.",
            "You are using Linux without requiring root access for the projects.",
            "You want to understand mechanisms and interfaces, not memorize command recipes.",
        ],
        machine_profile=machine,
        generator="journey:builtin-linux-catalog-v1",
        projects=[
            _shell_model_project(),
            _quoting_project(),
            _paths_project(),
            _streams_project(),
            _structured_scripts_project(),
            _control_flow_project(),
            _text_tools_project(),
            _robust_scripts_project(),
            _filesystem_project(),
            _permissions_project(),
            _proc_project(),
            _descriptors_project(),
            _pipelines_project(),
            _inventory_project(),
            _network_project(),
            _mounts_project(),
            _logs_project(),
            _supervisor_project(),
            _backup_project(),
            _incident_project(),
        ],
    )


def _shell_model_project() -> Project:
    return _project(
        project_id="bash-shell-model",
        title="Lesson 1: The Shell, Commands, and Exit Status",
        summary="Learn what Bash does, how commands are resolved, and how Linux programs report success or failure.",
        theory="""# What a shell is

A shell is a program that reads command language, performs a defined sequence of expansions,
and starts or invokes commands. Bash is both an interactive shell and a programming language.
It is not the terminal window, the Linux kernel, or the command being run. A terminal provides
an input/output device. Bash runs inside that terminal. Programs such as `ls`, `mkdir`, and
`python` are separate processes that Bash can start.

At an interactive prompt, Bash reads a command line. The first word normally identifies a
command and later words become arguments. The command itself receives an argument vector; it
does not receive the original quoting characters. For example, in `printf '%s\\n' "a b"`, Bash
uses quotes while parsing, removes them, and passes two arguments to `printf`: the format and
the three-character string `a b`.

## Builtins, functions, and external programs

Some commands are implemented by Bash itself. `cd` must be a builtin because an external child
cannot change its parent's working directory. Other common builtins include `printf`, `read`,
`test`, `type`, `help`, `source`, and `exit`. Shell functions are user-defined commands in the
current shell. External programs are executable files found through a pathname or by searching
the directories in `PATH`.

Bash command resolution has an order. Reserved words and syntax are recognized while parsing.
Aliases may be expanded in interactive contexts. Functions, builtins, hashed command locations,
and PATH search are then considered. The `type` command explains what Bash would execute;
`command -V` provides similar information. Use `command` to bypass functions in some contexts,
and `builtin` when a specific Bash builtin is required.

## PATH and executable lookup

`PATH` is a colon-separated list of directories. Bash searches them from left to right when a
command name contains no slash. An empty PATH element means the current directory and is usually
undesirable. The current directory is not searched automatically on a typical secure setup;
use `./program` to name a file there. A file also needs execute permission and a usable format,
such as a binary executable or script with a valid shebang.

## Documentation is part of command use

Use `help name` for Bash builtins, `man name` for installed manual pages, and `command --help`
when supported. Manuals distinguish synopsis notation from literal text: brackets usually mean
optional, an ellipsis means repetition, and alternatives may be separated by a vertical bar.
Do not copy the brackets themselves unless the manual says they are literal.

## Exit status

Every foreground command produces an integer status from 0 through 255. Zero conventionally
means success; nonzero means some form of failure or negative result. `$?` expands to the status
of the most recently completed foreground pipeline, so it must be captured immediately.
Commands such as `grep` use status 1 for “no match,” which is not necessarily an operational
error. A script should document its statuses rather than treating all nonzero values alike.

The operators `&&` and `||` make later execution conditional on status. In `build && test`,
testing happens only if building succeeds. In `attempt || recover`, recovery runs only if the
attempt fails. A semicolon or newline sequences commands regardless of status.

## The first script

A script is a text file containing shell language. `#!/usr/bin/env bash` asks `env` to locate
Bash through PATH; `#!/bin/bash` names one fixed location. Running `bash script.sh` does not
require execute permission or use the shebang. Running `./script.sh` requires execute permission
and lets the kernel use the shebang. For this course, invoke tests with Bash explicitly while
still writing a correct shebang.
""",
        requirements="""## Build `command_report.sh`

Accept one or more command names. For each name, print one tab-separated record:

`name category resolved status`

`category` must be `builtin`, `function`, `file`, or `missing`. `resolved` is the executable
pathname for external files, the command name for builtins/functions, and `-` when missing.
`status` is the exit status from running the command with `--version`, or `127` when missing.
Capture only the first output line from the version probe and discard it after determining
status; the report itself must remain the only stdout.

Do not use `which`; use Bash's own command-resolution facilities. Command names beginning with
`-` are data, not options. Continue after missing commands and return `0` if every command was
found, `1` if any were missing, and `2` for no arguments.

Write `SHELL.md` explaining terminal versus shell, builtins versus external commands, PATH
search, shebangs, argument vectors, documentation sources, and exit status. Include examples
of `&&`, `||`, and immediate `$?` capture.
""",
        script="command_report.sh",
        script_purpose="Command-resolution and exit-status reporter.",
        document="SHELL.md",
        document_purpose="Reference notes for the shell execution model.",
        tests=_TEST_SHELL_MODEL,
        minutes=120,
        depth="introductory",
        guidance="Use type or command -V for resolution, capture status immediately, and quote the command name.",
    )


def _quoting_project() -> Project:
    return _project(
        project_id="bash-quoting",
        title="Lesson 2: Variables, Expansion, and Quoting",
        summary="Understand Bash's expansion order and preserve exact argument boundaries.",
        theory="""# Shell source is transformed before execution

Many Bash errors arise from treating a command line as if it were passed directly to a program.
Bash first parses shell syntax and then performs expansions. The resulting words become the
argument vector. A useful simplified order is brace expansion; tilde, parameter, arithmetic,
and command substitution; word splitting; pathname expansion; and quote removal. The exact
rules have contexts and exceptions, but this model explains why quoting matters.

## Variables and parameters

Assign without spaces: `name=value`. Spaces around `=` would instead form a command and
arguments. Expand with `$name` or `${name}`. Braces disambiguate adjacent text:
`${name}_suffix`. Shell variables exist in the shell; exported variables are copied into the
environment of child processes. Children cannot modify the parent's variables.

Unset and empty are different states. `${value-default}` substitutes a default only when unset;
`${value:-default}` also treats empty as absent. `${value:?message}` stops expansion with a
diagnostic when a required value is missing or empty. `readonly` prevents later assignment.

## Unquoted expansion

An unquoted parameter expansion is subject to word splitting and pathname expansion. If
`value='a b *'`, then `$value` can become several arguments and `*` may expand to filenames.
This is rarely what a script intends. `"$value"` produces exactly one argument containing the
original bytes, except that Bash strings cannot contain NUL.

Single quotes preserve every enclosed character literally and cannot contain a single quote.
Double quotes preserve spaces and wildcard characters while still allowing parameter,
arithmetic, and command substitution. Backslash quotes one following character in appropriate
contexts. ANSI-C quoting such as `$'line\\n'` interprets escapes and is useful but Bash-specific.

## Arrays preserve lists

A scalar string is not a safe representation of a command or list of pathnames. Indexed arrays
store elements separately: `args=(--flag "two words")`. Expand all elements with `"${args[@]}"`.
The form `"${args[*]}"` joins elements into one word using the first character of `IFS`, which
is a different operation.

## Command and arithmetic substitution

`$(command)` captures stdout and removes trailing newlines. It should be quoted unless deliberate
splitting is required. Status still belongs to the substitution command, but assignment
constructs can obscure which status is observed. Arithmetic expansion `$(( expression ))`
produces a number; arithmetic commands `(( expression ))` return failure when the expression
evaluates to zero.

## Safe diagnostic representation

`printf '%q'` emits a Bash-readable representation of one argument. It is useful for logs and
learning because invisible spaces and shell metacharacters become apparent. It is not a general
serialization format for other languages.
""",
        requirements="""## Build `arglens.sh`

Print one line per argument in this exact format:

`INDEX<TAB>BYTE_LENGTH<TAB>SHELL_ESCAPED_VALUE`

Indexes start at zero. Measure bytes under `LC_ALL=C`, not characters under the user's locale.
Use `printf '%q'` for the final field. With no arguments, print nothing and succeed.

Add option `--from-env NAME` which reports the value of environment variable NAME as one
argument after any ordinary arguments. Distinguish unset from set-but-empty: print an additional
final field `unset` or `set`. Reject an invalid variable name without eval or indirect command
execution; Bash indirect parameter expansion may be used after validation.

The test passes empty strings, spaces, wildcard characters, quotes, backslashes, leading dashes,
and newlines. Exact argument boundaries must survive.

Write `QUOTING.md` as a reference for expansion order, assignment, exported environment,
single/double/ANSI-C quotes, unset versus empty defaults, arrays, command substitution, arithmetic
expansion, IFS, word splitting, globbing, and why `"$@"` differs from `$*`.
""",
        script="arglens.sh",
        script_purpose="Exact argument and environment-value visualizer.",
        document="QUOTING.md",
        document_purpose="Bash expansion and quoting reference.",
        tests=_TEST_QUOTING,
        minutes=150,
        depth="introductory",
        guidance="Iterate over quoted \"$@\", set LC_ALL=C for byte length, and never pass user data through eval.",
    )


def _paths_project() -> Project:
    return _project(
        project_id="bash-paths",
        title="Lesson 3: Paths, Globs, Tests, and Safe File Operations",
        summary="Work with pathnames safely and understand shell pathname expansion.",
        theory="""# A pathname is not necessarily a simple word

Linux pathnames are sequences of bytes separated by `/`. Components may contain spaces, tabs,
newlines, wildcard characters, and leading dashes. NUL and `/` are the only bytes forbidden
inside one component. A relative path is interpreted from the process working directory; an
absolute path begins at `/`.

`.` names the current directory and `..` names its parent in pathname resolution. Hidden names
begin with a dot by convention. A trailing slash requires the target to resolve as a directory.
The kernel resolves symbolic links during lookup subject to limits and operation-specific rules.

## Globbing is performed by Bash

Patterns such as `*.txt` are expanded by Bash before the program starts. `*` matches any string
within one pathname component, `?` one character, and bracket expressions one member or range.
By default a pattern that matches nothing remains literal, which can surprise loops. Bash
options `nullglob`, `failglob`, `dotglob`, and `globstar` alter behavior and should be set
locally and deliberately.

Globs are not regular expressions. Quoting a glob prevents expansion. A variable containing
`*.txt` behaves differently quoted and unquoted because unquoted expansion can later trigger
pathname expansion.

## Test expressions

`[[ ... ]]` is Bash syntax with safer parsing than the historical `[` command. Within `[[ ]]`,
unquoted variable expansions do not undergo word splitting or glob expansion. Operators test
file type, existence, permissions, string relationships, and pattern matching. A check can
become stale before the following operation; this time-of-check/time-of-use race means checks
are for user feedback, not security guarantees.

## Safe command operands

Quote path expansions. Use `--` before operands when supported so a leading dash cannot become
an option. When a tool lacks `--`, prefix relative names with `./` or use another documented
interface. Do not parse `ls`; request machine-readable data from `find`, `stat`, or the shell's
own expansion.
""",
        requirements="""## Build `select_files.sh`

Interface:

`select_files.sh ROOT GLOB [--type file|dir|link] [--include-hidden]`

Search directly beneath ROOT (not recursively) and print matching basenames as NUL-delimited
records in bytewise sorted order. GLOB applies to basenames using Bash pattern semantics.
Default type is `file`. Do not follow symbolic links.

The output must safely represent spaces, tabs, newlines, wildcards, and leading dashes. ROOT may
also contain those characters. Reject invalid type, missing root, non-directory root, and extra
arguments. An empty result is successful and produces zero bytes.

Do not parse `ls` and do not store a NUL-delimited stream in a Bash variable. You may use
`find -print0` and `sort -z`, or Bash globbing with carefully scoped shell options. Explain any
GNU-specific dependency.

Write `PATHS.md` covering absolute/relative paths, working directory, dot names, `..`, symbolic
links, glob syntax, nullglob/failglob/dotglob, `[[ ]]` file tests, quoting, leading-dash operands,
TOCTOU limitations, and NUL-delimited interfaces.
""",
        script="select_files.sh",
        script_purpose="NUL-safe pathname selector using explicit glob policy.",
        document="PATHS.md",
        document_purpose="Path resolution, globbing, and safe operand reference.",
        tests=_TEST_BASH_PATHS,
        minutes=180,
        depth="introductory",
        guidance="Keep records NUL-delimited through sorting and use -- before path operands whenever the command supports it.",
    )


def _streams_project() -> Project:
    return _project(
        project_id="bash-streams",
        title="Lesson 4: Standard Streams, Redirection, and Pipelines",
        summary="Learn how stdin, stdout, stderr, pipes, and redirections connect programs.",
        theory="""# Programs inherit open streams

Processes conventionally begin with file descriptors 0, 1, and 2 connected to standard input,
standard output, and standard error. A program reads and writes descriptors; it does not know
whether they refer to a terminal, regular file, pipe, or device unless it asks.

Bash applies redirections before running the command. `>file` opens stdout with truncation,
`>>file` appends, `<file` supplies stdin, and `2>file` redirects stderr. `2>&1` duplicates the
current destination of stdout onto stderr. Because redirections are processed left to right,
`>all.log 2>&1` combines both streams while `2>&1 >out.log` leaves stderr pointing to stdout's
old destination.

## Pipes connect processes

`producer | consumer` creates a pipe, connects producer stdout to its write end and consumer
stdin to its read end, then runs both concurrently. Stderr is not piped unless explicitly
redirected or `|&` is used. Pipes have bounded kernel buffers, so a fast producer blocks when
the consumer falls behind. EOF appears after every writer descriptor is closed.

The default pipeline status is the final command's status. `set -o pipefail` instead reports a
failure when any stage fails. `PIPESTATUS` records each stage's status but is overwritten by
the next command, so copy it immediately.

## Here-documents and here-strings

A here-document supplies a block of text as stdin. Quoting its delimiter controls whether
expansions occur in the body. A here-string supplies one expanded string and appends a newline.
Neither is a substitute for safely handling arbitrary binary data.

## Keep data and diagnostics separate

Composable tools emit primary machine-readable results to stdout and human diagnostics to
stderr. This allows callers to pipe or capture results without stripping error messages.
""",
        requirements="""## Build `stream_summary.sh`

Read arbitrary text from stdin. Write the original input unchanged to the path given by
`--copy FILE`. On stdout emit exactly one JSON object with byte count, line count, and SHA-256.
On stderr emit a one-line human summary. The copy and metrics must come from the same single
pass through stdin; stdin may be a non-seekable pipe.

Support input without a final newline and empty input. Do not store the complete stream in a
shell variable. Use a private temporary file or a carefully designed tee pipeline. Preserve
the status of every pipeline stage and publish the copy atomically through a temporary file in
the destination directory. Clean temporary state on exit and signals.

Return `0` on success, `2` for usage, and another nonzero value for I/O or hashing failure. A
failed operation must not replace an existing copy.

Write `STREAMS.md` covering descriptors 0/1/2, inheritance, truncation versus append,
left-to-right descriptor duplication, pipes and EOF, buffering/backpressure, pipefail and
PIPESTATUS, process substitution, here-documents, command substitution newline removal, and
stdout/stderr interface design.
""",
        script="stream_summary.sh",
        script_purpose="Single-pass stream copier and JSON digest reporter.",
        document="STREAMS.md",
        document_purpose="Standard streams, descriptors, and pipeline reference.",
        tests=_TEST_BASH_STREAMS,
        minutes=210,
        depth="introductory",
        guidance="Do not capture stdin in a variable. Copy through a private file, preserve pipeline status, then rename atomically.",
    )


def _structured_scripts_project() -> Project:
    return _project(
        project_id="bash-structure",
        title="Lesson 5: Script Inputs, Arrays, Functions, and Scope",
        summary="Structure a Bash program with explicit interfaces, arrays, functions, and local state.",
        theory="""# A script has an argument interface

The script name is `$0`; positional parameters begin at `$1`; `$#` is the count. `"$@"` expands
to one word per argument and is the normal way to forward an argument vector. `shift` removes
processed positional parameters. Option parsing is part of the public interface and must reject
unknown, duplicate, or incomplete options rather than guessing.

Short options can be parsed with `getopts`; long options usually require a documented loop and
case statement. `--` conventionally ends option parsing so later leading-dash values are data.

## Arrays model lists

Indexed arrays use numeric indexes; associative arrays map strings to strings. Quote
`"${array[@]}"` to preserve every element. Array assignments and appends should be explicit.
Because Bash variables cannot contain NUL, arrays still cannot represent every possible binary
record.

## Functions and return values

Functions execute in the current shell unless placed in a subshell. `local` limits variable
scope dynamically: called functions can see caller locals, which differs from lexical scope in
many languages. `return` carries only an integer status, not arbitrary data. Functions normally
return data through stdout, a named output variable, or mutation of a documented global/array.
Mixing diagnostics with stdout corrupts command substitution.

## Source versus execute

Executing a script creates a child process. `source file` reads it into the current shell, so
variable assignments, functions, options, and directory changes persist. Source only trusted,
purpose-built libraries and avoid top-level side effects in them.
""",
        requirements="""## Build `manifest_tool.sh`

Manage a simple tab-separated manifest with subcommands:

- `add MANIFEST --name NAME --path PATH [--tag TAG ...]`
- `remove MANIFEST --name NAME`
- `list MANIFEST [--tag TAG]`
- `get MANIFEST --name NAME`

Names are unique and contain no tab/newline. Paths and tags may contain spaces but no
tab/newline. Store tags as a comma-separated sorted unique list. `add` must atomically replace
an existing record with the same name. `list` sorts by name. `get` returns `3` when absent;
usage/validation returns `2`.

Organize the script into functions for usage, validation, loading, writing, and each subcommand.
Use local variables, indexed/associative arrays, and `"$@"` correctly. Do not use eval. Publish
changes through a same-directory temporary file and preserve an existing manifest on failure.

Write `STRUCTURE.md` covering positional parameters, shift, `--`, getopts versus long-option
parsing, indexed/associative arrays, `"$@"`, functions, local/dynamic scope, statuses versus
stdout data, command substitution, source versus execute, and atomic update organization.
""",
        script="manifest_tool.sh",
        script_purpose="Structured multi-command manifest application.",
        document="STRUCTURE.md",
        document_purpose="Bash program organization and interface reference.",
        tests=_TEST_BASH_STRUCTURE,
        minutes=270,
        depth="intermediate",
        guidance="Parse into arrays and local variables, keep stdout reserved for command results, and update via same-directory rename.",
    )


def _control_flow_project() -> Project:
    return _project(
        project_id="bash-control-flow",
        title="Lesson 6: Conditions, Loops, Case Analysis, and Arithmetic",
        summary="Use Bash control structures deliberately and distinguish string, numeric, pattern, and command conditions.",
        theory="""# In shell, conditions are commands

`if` evaluates a command list and chooses a branch from its exit status. The condition need not
be a bracket expression. `if grep -q pattern file; then ...` directly uses grep's contract.
`while` repeats while a command succeeds; `until` repeats while it fails.

`[[ ... ]]` provides string, file, pattern, and regular-expression conditions with Bash parsing.
`(( ... ))` evaluates integer arithmetic and succeeds when the result is nonzero. Confusing
lexicographic string comparison with numeric comparison is a common bug.

## Loop forms

`for item in "$@"` iterates arguments. A C-style arithmetic loop handles integer sequences.
`while IFS= read -r line` reads text without trimming whitespace or treating backslashes as
escapes. It still cannot represent embedded NUL and needs care for a final unterminated line.
NUL records use `read -r -d ''`.

Piping into a loop often executes it in a subshell, so variable changes are lost. Redirect from
a file or process substitution when the loop must update current-shell state.

## Case is structured dispatch

`case` matches one word against shell patterns and is suitable for subcommands, file suffixes,
and enumerated values. Patterns are not regular expressions. Branch terminators normally stop
after one match; Bash also has fall-through variants that should be used sparingly.

`break` and `continue` affect loops; `return` exits a function; `exit` terminates the script.
Choose the smallest control transfer that expresses the intent.
""",
        requirements="""## Build `classify_paths.sh`

Accept pathnames as arguments and emit one TSV line per argument:

`path class readable writable executable size_bucket`

Class is `missing`, `regular`, `directory`, `symlink`, or `other`. Test symlinks before their
targets so broken links remain `symlink`. Permission fields are `yes`/`no` for the current
effective user. Size bucket for regular files is `empty`, `small` (<1 KiB), `medium`
(<1 MiB), or `large`; use `-` otherwise.

Preserve input order and continue after missing paths. Return `1` if anything is missing, `0`
otherwise, and `2` for no arguments. Escape tab/newline/backslash in the displayed path. Handle
leading dashes safely.

Use functions, `case`, `if`/`elif`, arithmetic conditions, and a quoted argument loop. Do not
parse `ls`.

Write `CONTROL.md` explaining command-status conditions, `[ ]` versus `[[ ]]`, string/numeric
tests, pattern and regex contexts, while/until/for, safe read loops, pipeline subshells, case,
arithmetic evaluation, short-circuit lists, and break/continue/return/exit.
""",
        script="classify_paths.sh",
        script_purpose="Control-flow exercise over real filesystem objects.",
        document="CONTROL.md",
        document_purpose="Bash conditions, loops, case, and arithmetic reference.",
        tests=_TEST_BASH_CONTROL,
        minutes=210,
        depth="intermediate",
        guidance="Order file-type checks deliberately, quote each argument, and separate numeric arithmetic from string comparisons.",
    )


def _text_tools_project() -> Project:
    return _project(
        project_id="bash-text-tools",
        title="Lesson 7: grep, sed, awk, sort, and Structured Text",
        summary="Learn the Unix text-processing toolbox while preserving clear record and field contracts.",
        theory="""# Text tools are small languages

`grep` selects records matching regular expressions. Basic and extended regular expressions
differ in metacharacter syntax; fixed-string mode avoids regex interpretation when the pattern
is literal. Status 0 means a match, 1 means no match, and greater values indicate errors.

`sed` applies editing commands to a stream, commonly substitution, selection, deletion, and
limited multi-line operations. Shell quoting and sed syntax are separate layers, so interpolating
arbitrary data into a sed program is unsafe unless escaped for that language.

`awk` processes records and fields with pattern-action rules. It has variables, arithmetic,
associative arrays, functions, and BEGIN/END blocks. It is often clearer than chains of `cut`,
`grep`, and shell loops for structured line-oriented data. Set field separators and output
formats explicitly.

`sort` ordering depends on locale and key definitions. `uniq` only combines adjacent equal
records and therefore often follows sort. `cut` selects simple delimited fields but does not
understand quoting. `tr` translates bytes/characters and can delete or squeeze sets.

## Choose a record format

Line-oriented tools work when one line equals one record and delimiters cannot occur
ambiguously in fields. CSV, JSON, NUL-delimited paths, and multiline logs need parsers or
format-aware tools. A pipeline is only correct when every stage agrees on record boundaries,
encoding, locale, and malformed-input policy.
""",
        requirements="""## Build `passwd_report.sh`

Accept an optional passwd-format file, default `/etc/passwd`. Parse seven colon-separated
fields and emit JSON with: total accounts; counts by shell; accounts with UID 0; accounts whose
shell basename is `nologin` or `false`; duplicate UIDs; and interactive accounts sorted by
numeric UID then username.

A valid record has seven fields, numeric UID/GID, nonempty username, absolute home, and absolute
shell. Send malformed lines to stderr with line number, continue, and exit `1` when any exist.
Exit `0` otherwise. Do not use Python, jq, eval, or source the file.

Use awk for validation/aggregation and other standard text tools only where they improve
clarity. Produce valid JSON escaping at least quote, backslash, tab, CR, and LF. Force stable
locale and numeric ordering.

Write `TEXT_TOOLS.md` as a reference for grep modes/statuses, BRE versus ERE, sed's model, awk
records/fields/pattern-actions/arrays, sort keys and locale, uniq adjacency, cut limitations,
tr, pipeline format contracts, and when line tools are inappropriate.
""",
        script="passwd_report.sh",
        script_purpose="Validated passwd-format aggregation using the Unix text toolbox.",
        document="TEXT_TOOLS.md",
        document_purpose="grep, sed, awk, sort, and record-format reference.",
        tests=_TEST_BASH_TEXT,
        minutes=270,
        depth="intermediate",
        guidance="Let awk own field validation and aggregation, set LC_ALL=C, and escape every JSON string explicitly.",
    )


def _robust_scripts_project() -> Project:
    return _project(
        project_id="bash-robustness",
        title="Lesson 8: Errors, Traps, Temporary State, and Atomic Changes",
        summary="Build a robust transactional script and understand the limits of strict mode.",
        theory="""# Reliability requires explicit invariants

Shell scripts coordinate programs and filesystem changes. Reliability comes from checking the
operations that matter, maintaining recoverable state, and defining cleanup—not from one magic
option. `set -u` catches many unset expansions, `set -o pipefail` improves pipeline reporting,
and `set -e` can stop on some unhandled failures. However, `errexit` is suppressed in several
conditional contexts and can make control flow difficult to review. Use these options with an
understanding of their rules and still handle expected failures explicitly.

## Traps

`trap` associates shell code with EXIT or signals. An EXIT trap is useful for releasing private
temporary state. Signal traps can set flags or perform small idempotent cleanup. A trap should
preserve the intended status and avoid recursively triggering itself. Quoting trap code at
definition time versus execution time changes when variables expand.

## Temporary files and race resistance

Predictable names in shared directories allow symlink and clobbering attacks. `mktemp` creates
an unpredictable file or directory atomically. Restrictive umask protects contents. Keep
temporary output on the same filesystem as its final destination when atomic rename is needed.

## Atomic publication

For one file, write and validate a temporary sibling, set required metadata, flush when the
durability model requires it, then rename over the destination. Rename within one filesystem is
atomic with respect to pathname lookup: observers see old or new, not a partial file. Atomicity
does not by itself guarantee persistence after power loss.

## Concurrency and locking

Atomic rename prevents partial publication but does not prevent two writers from losing each
other's updates. Locks, compare-and-swap metadata, or application-specific coordination are
separate concerns. `flock` is useful on Linux but has advisory semantics.
""",
        requirements="""## Build `atomic_transform.sh`

Interface:

`atomic_transform.sh --input FILE --output FILE -- COMMAND [ARG...]`

Run COMMAND with FILE as stdin and a private temporary sibling of OUTPUT as stdout. Send command
stderr through unchanged. Only replace OUTPUT if the command exits zero and the temporary output
is a regular file no larger than 16 MiB. Preserve the existing output mode when replacing it;
for a new output use mode 0600 subject to stricter umask.

Input and output may be the same pathname. Reject missing/non-regular input, symlink output,
invalid arguments, and output directories that are not writable. Do not use eval. Clean the
temporary file on normal failure, EXIT, INT, TERM, and HUP. Preserve the transform's nonzero
status; use `125` for wrapper failures.

Optional `--lock FILE` acquires a nonblocking `flock` and returns `75` when busy. Document that
the lock is advisory and only coordinates cooperating writers.

Write `ROBUSTNESS.md` covering nounset, pipefail, errexit caveats, explicit error handling,
traps and status preservation, mktemp, umask, symlink threats, same-filesystem rename, atomicity
versus durability, advisory locks, idempotence, and cleanup testing.
""",
        script="atomic_transform.sh",
        script_purpose="Transactional command-output publication wrapper.",
        document="ROBUSTNESS.md",
        document_purpose="Bash failure, cleanup, temporary-state, and atomicity reference.",
        tests=_TEST_BASH_ROBUST,
        minutes=300,
        depth="intermediate",
        guidance="Create the temporary sibling with mktemp, install cleanup immediately, run an argument array, and rename only after validation.",
    )


def _filesystem_project() -> Project:
    return _project(
        project_id="fs-map",
        title="Project 1: Map the Filesystem as Data",
        summary="Build a metadata crawler that distinguishes names, inodes, links, types, allocation, and apparent size.",
        theory="""# Paths are names; inodes are objects

Linux filesystems separate directory entries from the underlying inode. A pathname is a route
through directories to an inode; hard links are multiple names for one inode, while symbolic
links contain another pathname. Removing one hard link does not remove the object while another
link remains. This distinction explains surprising disk usage, atomic replacement, and why
tools must decide whether to follow links.

`stat` exposes mode, owner, group, inode number, link count, timestamps, logical size, and
allocated blocks. Logical size and disk consumption differ for sparse files, compression, and
filesystem metadata. `du` usually reasons about allocated blocks; `ls -l` usually displays
logical size.

## Filenames are byte strings

Spaces, tabs, leading dashes, wildcard characters, and newlines are legal in filenames. Scripts
that parse `ls` or split `find` output on whitespace are structurally incorrect. GNU tools use
NUL-delimited records (`find -print0`, `read -d ''`) because NUL is the one byte forbidden in a
pathname. Always terminate option processing or prefix paths so a filename cannot become an
option.

## Traversal is a policy decision

Crossing mount points can turn a local scan into a walk through network or virtual filesystems.
Following symbolic links can create cycles and escape the requested root. Your tool will stay
on one filesystem and report links without following them. It will emit machine-readable TSV
with escaped paths so later projects can consume it.
""",
        requirements="""## Build `fsmap.sh`

Accept exactly one root directory. Recursively report every entry on the same filesystem without
following symbolic links. Emit a header and tab-separated columns:

`type mode uid gid inode links logical_bytes allocated_bytes path`

Use `regular`, `directory`, `symlink`, or `other` for type. Modes are octal permission bits.
Allocated bytes are `512 * blocks`. Escape backslash, tab, carriage return, and newline in the
path field. Sort output by escaped path for reproducibility.

Reject missing/non-directory roots and unexpected arguments. Handle spaces, leading dashes,
hard links, symlinks, empty files, and sparse files. Do not parse `ls`; use NUL-delimited
traversal and `stat`. Do not invoke `eval`.

In `FILESYSTEM.md`, explain directory entries versus inodes, hard versus symbolic links,
logical versus allocated size, mount boundaries, sparse files, and why NUL-delimited traversal
is necessary. Include the complexity in number of entries and subprocesses.
""",
        script="fsmap.sh",
        script_purpose="NUL-safe, one-filesystem metadata crawler.",
        document="FILESYSTEM.md",
        document_purpose="Filesystem object model and traversal analysis.",
        tests=_TEST_FSMAP,
        minutes=180,
        depth="introductory",
        guidance="Do not parse ls. Feed find -print0 into a NUL-aware read loop and quote every pathname expansion.",
    )


def _permissions_project() -> Project:
    return _project(
        project_id="permission-audit",
        title="Project 2: Audit Unix Permissions and Trust Boundaries",
        summary="Create a permission auditor that explains risky modes, ownership, sticky directories, and execution context.",
        theory="""# Access is a decision over identity and metadata

For traditional Unix permissions, the kernel chooses exactly one class: owner, group, or other.
It does not combine the most favorable bits. Directory permissions have special meaning: read
lists names, write changes directory entries, and execute traverses or resolves names. A file
can be readable yet unreachable because an ancestor directory lacks execute permission.

`umask` removes bits from requested creation modes; it does not directly assign a final mode.
Special bits change semantics. Setuid/setgid executables alter effective identity, setgid
directories inherit group ownership, and the sticky bit restricts deletion in shared writable
directories such as `/tmp`.

## Security is contextual

A world-writable regular file is usually suspicious. A world-writable directory with sticky
bit may be intentional. A secret readable by a broad group may or may not violate policy.
Auditing therefore separates factual findings from severity and explanation.

Modern Linux can also apply POSIX ACLs, capabilities, namespaces, and mandatory controls such
as SELinux or AppArmor. Your unprivileged tool reports the traditional layer and clearly states
what it cannot conclude.
""",
        requirements="""## Build `permaudit.sh`

Accept one directory and recursively emit TSV findings with:

`severity rule mode uid gid path explanation`

Implement rules for world-writable regular files, world-writable directories without sticky
bit, setuid files, setgid files, files executable by others, and private-looking files
(`*.key`, `*.pem`, `.env`) readable by group or others. Stay on one filesystem, do not follow
symlinks, and escape unsafe pathname bytes as in Project 1.

Exit `0` when no high-severity finding exists, `1` when one or more high findings exist, and
`2` for usage or traversal failure. Never change permissions. Results must be sorted by path
then rule and remain useful when numeric owners have no passwd entry.

In `PERMISSIONS.md`, explain owner/group/other selection, directory r/w/x, umask, setuid,
setgid, sticky bit, effective IDs, and the limitations introduced by ACLs, capabilities,
namespaces, and mandatory-access-control systems.
""",
        script="permaudit.sh",
        script_purpose="Read-only permission and ownership policy auditor.",
        document="PERMISSIONS.md",
        document_purpose="Linux access-control model and audit limitations.",
        tests=_TEST_PERMISSIONS,
        minutes=210,
        depth="introductory",
        guidance="Use numeric stat fields and bit tests. Treat sticky world-writable directories differently from ordinary writable paths.",
    )


def _proc_project() -> Project:
    return _project(
        project_id="proc-inspector",
        title="Project 3: Reconstruct a Process from `/proc`",
        summary="Build a process inspector from kernel pseudo-files instead of wrapping ps.",
        theory="""# `/proc` is a live kernel API

Linux exposes process and system state through virtual files. `/proc/PID/status` contains
identity, state, memory counters, capabilities, namespace-related IDs, and signal masks.
`cmdline` and `environ` are NUL-separated, `fd` contains symbolic links to open objects, and
`stat` is a compact positional format used by monitoring tools.

Reads are inherently racy. A process may exit between listing its directory and reading a
field; a descriptor may close before `readlink`; counters can change between files. Robust
inspection treats disappearance as normal rather than corruption.

## Identity has layers

A process has a PID, parent, process group, session, real/effective/saved IDs, namespaces, and
cgroups. PID namespaces mean the same process can have different visible IDs. Effective IDs
drive many permission checks; real IDs describe origin. Threads share many resources but have
individual task IDs below `/proc/PID/task`.

## State is not activity

Running, sleeping, stopped, and zombie describe scheduling/lifecycle state. CPU time comes from
tick counters and must be interpreted with the system clock-tick rate. Resident memory is not
the same as virtual address-space size, and shared pages complicate attribution.
""",
        requirements="""## Build `procview.sh`

Accept a PID, defaulting to the script's parent process. Read `/proc` directly and emit sorted
`key=value` lines for pid, ppid, state, threads, real/effective uid and gid, virtual/resident
memory, process group, session, start ticks, user/system CPU ticks, executable, escaped command
arguments, cgroup entries, namespace link targets, and open descriptor targets.

Represent each descriptor as `fd.<number>=<escaped-target>`. Do not fail the complete report
because one optional file, namespace, or descriptor disappears. Return a distinct nonzero code
when the PID never existed or is inaccessible. Do not invoke `ps`, `lsof`, or `top`.

Correctly parse `/proc/PID/stat` even when the parenthesized command name contains spaces or
parentheses. Treat `cmdline` as NUL-separated rather than whitespace. Avoid reading `environ`,
which can expose secrets.

In `PROCESS.md`, cover process lifecycle, fork/exec, zombies, sessions/groups, real/effective
IDs, threads, namespaces, cgroups, scheduler states, procfs races, CPU ticks, and RSS versus
virtual memory.
""",
        script="procview.sh",
        script_purpose="Race-tolerant process report assembled from procfs.",
        document="PROCESS.md",
        document_purpose="Process model, procfs interfaces, and metric interpretation.",
        tests=_TEST_PROCVIEW,
        minutes=270,
        depth="intermediate",
        guidance="Read cmdline with NUL delimiters and isolate the final ')' before parsing positional stat fields.",
    )


def _descriptors_project() -> Project:
    return _project(
        project_id="fd-lab",
        title="Project 4: File Descriptors, Redirection, and Signals",
        summary="Write a command runner that controls descriptor routing, timeouts, signals, and exit status without eval.",
        theory="""# A descriptor is a process-local handle

File descriptors are small integers referencing kernel open-file descriptions, pipes, sockets,
devices, and other objects. Descriptors 0, 1, and 2 conventionally carry standard input,
output, and error. Redirection changes descriptor bindings before a program executes; it does
not change the program's code.

A pipe is a bounded kernel buffer with a reader and writer. EOF arrives only when every write
descriptor is closed. Forgotten inherited descriptors can keep pipelines alive indefinitely.
Shell redirections are processed left to right, so `>file 2>&1` and `2>&1 >file` differ.

## Processes and signals

The shell launches external commands as child processes. Exit codes encode normal termination;
signal termination is commonly represented as 128 plus signal number by shells. Timeouts
require tracking a child PID, sending TERM, allowing a grace period, then KILL if necessary.
Signals should be forwarded so stopping the wrapper also stops its workload.

Arrays preserve argument boundaries. Building a command string and passing it to `eval` mixes
data with shell syntax and creates injection bugs.
""",
        requirements="""## Build `runbox.sh`

Interface:

`runbox.sh --stdout FILE --stderr FILE [--stdin FILE] [--timeout SECONDS] -- COMMAND [ARG...]`

Execute the exact argument vector without `eval`. Redirect streams to the requested files,
creating parent-independent files with the caller's umask. Print no command output through the
wrapper. Return the child's exit status, `124` on timeout, and `125` for wrapper/setup errors.

On timeout send SIGTERM to the child's process group, wait up to two seconds, then SIGKILL the
group. Forward INT, TERM, and HUP received by the wrapper. Validate positive numeric timeout,
required options, and a nonempty command. Do not accidentally signal the wrapper's own process
group.

Write `DESCRIPTORS.md` explaining open-file descriptions, descriptor duplication, left-to-right
redirection, pipe EOF, inheritance across exec, process groups, signal dispositions, and why
argument arrays are safer than command strings.
""",
        script="runbox.sh",
        script_purpose="Argument-safe command runner with stream routing and timeout control.",
        document="DESCRIPTORS.md",
        document_purpose="Descriptor, pipe, process-group, and signal semantics.",
        tests=_TEST_RUNBOX,
        minutes=300,
        depth="intermediate",
        guidance="Store the command in an array, create a separate process group, and forward signals to that group rather than using eval.",
    )


def _pipelines_project() -> Project:
    return _project(
        project_id="stream-analytics",
        title="Project 5: Streaming Pipelines That Fail Correctly",
        summary="Create a bounded-memory log analytics pipeline with explicit parsing and reliable pipeline status.",
        theory="""# Unix composition depends on contracts

Pipelines connect stdout to stdin, allowing each stage to transform a stream. This supports
bounded memory and independent tools, but only when record formats and failures are explicit.
Text streams are not automatically structured: separators, encodings, quoting, and malformed
records still require a grammar.

By default Bash reports the status of the last pipeline command. `set -o pipefail` surfaces the
rightmost failing stage, while `PIPESTATUS` preserves every status immediately after execution.
`set -e` is not a universal error-handling strategy; its behavior depends on syntactic context.

Subshells are another source of surprises. A loop fed by a pipe often runs in a child shell, so
variable updates vanish. Process substitution or a final reducer can preserve intended state.
Locale affects sort order, character classes, and numeric formatting, so machine-readable output
should choose a locale deliberately.

## Backpressure and termination

When a downstream stage reads slowly, the pipe fills and the upstream writer blocks. This
backpressure bounds memory but means stages can deadlock if they also wait on side channels.
When a consumer exits early, writers receive SIGPIPE or an `EPIPE` error; treating that expected
condition as a mysterious crash makes tools difficult to compose. A production pipeline needs
clear ownership of temporary state and a deliberate answer for which stage's failure wins.
""",
        requirements="""## Build `logstats.sh`

Read newline-delimited access records from stdin:

`TIMESTAMP METHOD PATH STATUS LATENCY_MS BYTES`

Fields are separated by one or more spaces; PATH contains no spaces. Validate every field and
write malformed records to stderr with line numbers. Continue processing and exit `1` if any
record was malformed, `0` otherwise.

Emit deterministic JSON containing total valid requests, total bytes, counts by status class,
method counts, top five paths by request count, mean latency, and p50/p95/p99 nearest-rank
latencies. Empty input produces zero counts and null latency percentiles.

Use bounded memory except for the distinct-path counts and latency sample needed for exact
percentiles. Do not create predictable temporary files; if you use a temporary directory,
create it with `mktemp -d` and remove it through a trap. Set a deterministic locale and preserve
the malformed-input status through every pipeline.

In `PIPELINES.md`, explain pipe buffers, backpressure, SIGPIPE, pipefail, PIPESTATUS, subshell
scope, process substitution, locale, exact versus streaming percentiles, and cleanup traps.
""",
        script="logstats.sh",
        script_purpose="Validated streaming access-log analytics pipeline.",
        document="PIPELINES.md",
        document_purpose="Pipeline execution, failure, buffering, and aggregation analysis.",
        tests=_TEST_LOGSTATS,
        minutes=300,
        depth="intermediate",
        guidance="Capture pipeline statuses immediately, keep diagnostics on stderr, and make JSON generation deterministic.",
    )


def _inventory_project() -> Project:
    return _project(
        project_id="kernel-inventory",
        title="Project 6: Inventory the Kernel, CPU, Memory, and Devices",
        summary="Assemble a JSON hardware and kernel inventory from procfs and sysfs with explicit units.",
        theory="""# Linux publishes mechanisms through virtual filesystems

Procfs mixes process directories with system-wide files such as `meminfo`, `cpuinfo`, `uptime`,
and `loadavg`. Sysfs presents kernel objects—devices, buses, drivers, block queues, network
interfaces—as a hierarchy of attributes. These are text-oriented APIs, but fields can be absent
across kernel versions, architectures, containers, and permissions.

Memory counters require careful units and semantics. `MemAvailable` estimates memory usable
without swapping; `MemFree` alone is misleading because Linux uses spare memory for caches.
Load average counts runnable and uninterruptible tasks, not CPU percentage. CPU topology can
distinguish logical processors, cores, sockets, and NUMA nodes.

Containers may see host kernel identity while receiving constrained cgroup CPU and memory.
An inventory must distinguish observed hardware from effective limits. Never label a value
without recording its source and unit.

## A stable report over unstable interfaces

Kernel files are individually readable snapshots, not one transaction. CPUs can be hot-plugged,
interfaces renamed, and counters updated during collection. A useful inventory defines a stable
output schema while allowing values to be absent or internally separated by a few milliseconds.
Consumers should distinguish `null` (not available) from zero (observed and empty), and the
collector should never invent precision that its sources do not provide.
""",
        requirements="""## Build `sysinventory.sh`

Emit one valid JSON object containing kernel release and command line, architecture, hostname,
boot ID, uptime seconds, load averages, logical CPU count, available CPU model names, total and
available memory bytes, swap bytes, cgroup version and effective memory/CPU limits, block
devices with logical block sizes, and network interfaces with MTU and operational state.

Read procfs and sysfs directly where practical. Missing optional attributes become JSON null or
empty arrays rather than fatal errors. Convert kB fields to bytes explicitly. Escape all JSON
strings without assuming jq or Python. Output keys and arrays in stable order.

Do not expose serial numbers, MAC addresses, environment variables, or other unnecessary unique
identifiers. Return nonzero only when core interfaces such as `/proc` are unavailable or valid
JSON cannot be produced.

In `INVENTORY.md`, explain procfs versus sysfs, CPU topology, load average, Linux memory
accounting, block-device queues, cgroup v1/v2 limits, container visibility, units, and the
privacy choices in your report.
""",
        script="sysinventory.sh",
        script_purpose="Privacy-conscious JSON inventory from procfs, sysfs, and cgroups.",
        document="INVENTORY.md",
        document_purpose="Kernel interface and metric-semantics guide.",
        tests=_TEST_INVENTORY,
        minutes=330,
        depth="intermediate",
        guidance="Track source units before conversion and use a dedicated JSON-escaping function for every string.",
    )


def _network_project() -> Project:
    return _project(
        project_id="network-inspector",
        title="Project 7: Explain the Host Network Stack",
        summary="Build a read-only network report from interfaces, routes, sockets, and resolver configuration.",
        theory="""# Packets cross layered decisions

An application writes a socket. The kernel chooses a route, source address, next hop, interface,
and neighbor resolution before a link-layer frame leaves the host. Return traffic is matched to
socket state and delivered to a process descriptor. DNS resolution is a separate naming system,
not evidence of packet reachability.

Linux exposes interfaces in sysfs, routes and sockets in `/proc/net`, and often richer views
through `ip` and `ss`. Proc representations encode addresses and ports in hexadecimal and use
numeric TCP states. IPv4 values in `/proc/net/tcp` require byte-order interpretation.

Network namespaces give processes separate interfaces, routes, firewall state, and socket
tables. Containers commonly use virtual Ethernet pairs and namespace-local loopback. A report
must describe the namespace it runs inside rather than claiming a global machine view.

Listening sockets, established connections, routing, DNS configuration, and counters answer
different diagnostic questions. The tool will report facts without sending traffic.
""",
        requirements="""## Build `netreport.sh`

Emit valid JSON containing interfaces (name, state, MTU, RX/TX byte and error counters), IPv4
routes from `/proc/net/route`, TCP listeners from `/proc/net/tcp` and `tcp6`, UDP bound sockets,
configured resolver nameservers/search domains, and the current network namespace identifier.

Decode IPv4 route destinations, masks, and gateways to dotted decimal. Decode socket ports and
TCP state, but numeric addresses may remain clearly labeled hex for IPv6 if you document the
choice. Never perform DNS queries, connect to remote hosts, or require root.

Handle interfaces or sockets disappearing during collection. Sort arrays deterministically.
Do not report MAC addresses or remote established-connection endpoints; this is a privacy-aware
host report.

In `NETWORK.md`, explain interfaces, loopback, routes and longest-prefix selection, gateways,
ARP/neighbor discovery, TCP states, listening versus connected sockets, DNS configuration,
network namespaces, virtual Ethernet, and what packet filters are outside the report's scope.
""",
        script="netreport.sh",
        script_purpose="Read-only JSON view of interfaces, routes, sockets, and resolver state.",
        document="NETWORK.md",
        document_purpose="Layered Linux networking and namespace explanation.",
        tests=_TEST_NETWORK,
        minutes=360,
        depth="advanced",
        guidance="Treat proc hex fields as encoded kernel data, not text addresses, and keep output privacy constraints explicit.",
    )


def _mounts_project() -> Project:
    return _project(
        project_id="mount-inspector",
        title="Project 8: Decode Mounts, Filesystems, and Storage",
        summary="Parse mountinfo and correlate filesystem topology with capacity and block-device attributes.",
        theory="""# One tree can contain many filesystems

Linux presents a single pathname hierarchy assembled from mounts. A mount attaches a filesystem
root at a directory. Bind mounts attach an existing subtree elsewhere. Mount namespaces let
process groups see different trees, which is foundational to containers.

`/proc/self/mountinfo` is the authoritative per-process view. It includes mount IDs, parent IDs,
major/minor device numbers, root within the filesystem, mount point, options, optional
propagation fields, filesystem type, source, and superblock options. Spaces and special bytes
are octal-escaped, so ordinary whitespace splitting needs a deliberate decoder.

Capacity belongs to a mounted filesystem, while block devices have sectors, partitions,
rotational attributes, and queues. Pseudo-filesystems such as proc, sysfs, tmpfs, and cgroup do
not map cleanly to persistent disks. Overlay filesystems combine layers and complicate apparent
ownership and usage.

Disk space and inodes are separate resources. A filesystem can have free bytes but no available
inodes. Reserved blocks and quotas can make total/free/available differ by identity.
""",
        requirements="""## Build `mountreport.sh`

Parse `/proc/self/mountinfo` and emit TSV:

`mount_id parent_id major_minor fs_type source mount_point root options propagation bytes_total bytes_available inodes_total inodes_available`

Decode mountinfo octal escapes. Obtain capacity/inode values for each mount point without
parsing human-formatted `df`; `stat -f` is acceptable. Preserve pseudo-filesystems and clearly
represent unavailable values. Sort by mount point and do not collapse bind or overlay mounts.

Support optional `--json` output with equivalent data. Remain inside the current mount namespace
and require no privileges. Handle a mount disappearing during the scan with a warning and
continue; malformed mountinfo input is fatal.

In `MOUNTS.md`, explain VFS, mount and superblock concepts, mount namespaces, bind mounts,
propagation, pseudo-filesystems, overlayfs, block devices and partitions, byte versus inode
exhaustion, reserved space, and why `du` and filesystem free-space totals answer different
questions.
""",
        script="mountreport.sh",
        script_purpose="Mountinfo decoder and filesystem capacity report.",
        document="MOUNTS.md",
        document_purpose="VFS, mount namespace, and storage-resource guide.",
        tests=_TEST_MOUNTS,
        minutes=330,
        depth="advanced",
        guidance="Find the '-' separator in mountinfo instead of assuming fixed optional fields, then decode octal path escapes.",
    )


def _logs_project() -> Project:
    return _project(
        project_id="log-triage",
        title="Project 9: Triage Logs Without Losing Evidence",
        summary="Build a streaming incident timeline that normalizes timestamps, correlates services, and preserves malformed evidence.",
        theory="""# Logs are observations, not ground truth

Linux logs may come from journald, syslog files, kernel rings, service-specific JSON, and
application stdout. Rotation, rate limiting, clock changes, buffering, and crashes create gaps.
Timestamps can describe event creation, ingestion, or local formatting.

Incident analysis needs ordering while preserving source and original text. Normalization should
add fields rather than rewrite evidence. UTC removes timezone ambiguity, but equal timestamps
still need deterministic source/line tie-breaking.

Traditional syslog uses priority facility/severity encoding and several timestamp formats.
Structured logs reduce parsing ambiguity but can still contain untrusted fields. Grep-only
analysis often loses multiline context and silently skips malformed records.

Your tool operates on supplied files rather than requiring journal privileges. It will combine
two defined formats, preserve parse failures, filter by time and severity, and emit a timeline
plus summary.
""",
        requirements="""## Build `logtriage.sh`

Accept `--since ISO8601`, optional `--until ISO8601`, optional `--min-severity LEVEL`, and one
or more files. Support:

1. RFC3339 lines: `TIMESTAMP SERVICE SEVERITY MESSAGE`
2. JSON lines containing `timestamp`, `service`, `severity`, and `message`.

Normalize valid records to UTC and emit TSV:
`epoch timestamp_utc severity service source line message`
sorted by epoch, source, then line. Escape tabs/newlines/backslashes. Severity order is debug,
info, notice, warning, error, critical. Emit malformed original records to a separate file
specified by `--rejects`, and exit `1` when rejects exist while still producing valid output.

Print a stderr summary of counts by service and severity. Process inputs incrementally; temporary
files must be private and cleaned by traps. Never execute or evaluate log content.

In `LOGGING.md`, cover journald/syslog/application streams, facilities and severities, rotation,
rate limits, clock sources, UTC normalization, evidence preservation, multiline ambiguity,
structured logging, privacy, and reasons logs can be incomplete.
""",
        script="logtriage.sh",
        script_purpose="Evidence-preserving multi-format log timeline builder.",
        document="LOGGING.md",
        document_purpose="Linux logging pipeline and incident-evidence analysis.",
        tests=_TEST_LOGS,
        minutes=360,
        depth="advanced",
        guidance="Keep source and line metadata through sorting, never eval JSON or message text, and preserve malformed records verbatim.",
    )


def _supervisor_project() -> Project:
    return _project(
        project_id="service-supervisor",
        title="Project 10: Build a Small Service Supervisor",
        summary="Manage one long-running process with PID safety, readiness, restart policy, logs, and graceful shutdown.",
        theory="""# Starting a process is not supervising a service

A supervisor owns lifecycle: start, readiness, liveness, restart decisions, logs, and shutdown.
It must distinguish its child from an unrelated process that later reuses the same PID. Process
groups allow signals to reach descendants, while readiness indicates the service can actually
accept work rather than merely existing.

Daemonization is often counterproductive under a supervisor; the service should remain in the
foreground so parentage and status are observable. PID files are coordination hints, not proof.
Atomic creation, stale detection, and ownership matter.

Restart loops need policy. Immediate unlimited restart can consume CPU and flood logs. Exponential
backoff, stable-run reset, and maximum attempts provide bounded behavior. Expected clean exits
may differ from crashes.

Signal handlers in Bash run between commands, not asynchronously like kernel handlers, but traps
still need minimal, idempotent cleanup. The supervisor should forward TERM, wait a grace period,
then force the process group down.
""",
        requirements="""## Build `minisv.sh`

Interface:

`minisv.sh --pidfile FILE --log FILE [--ready FILE] [--max-restarts N] -- COMMAND [ARG...]`

Run the exact command in its own process group with stdout/stderr appended to the log. Atomically
claim the pidfile and reject an already-live supervisor; recover a stale pidfile. If `--ready`
is supplied, require the child to create that path within ten seconds or treat startup as failed.

Restart nonzero exits with delays 1, 2, 4, 8, then 16 seconds capped, stopping after the configured
maximum. A run lasting at least 30 seconds resets backoff. Exit zero ends supervision normally.
On INT/TERM/HUP forward TERM to the child group, wait five seconds, then KILL, remove owned
pid/readiness files, and exit with signal-derived status.

Do not use eval. Prefix supervisor-generated log records with UTC timestamps, but leave child
output unchanged. Avoid killing a reused PID by retaining the live child relationship.

In `SUPERVISION.md`, compare foreground services, daemonization, systemd, PID files, process
groups, readiness/liveness, restart backoff, log ownership, signal forwarding, zombies, and
limitations of a Bash supervisor.
""",
        script="minisv.sh",
        script_purpose="Single-service foreground supervisor with bounded restart policy.",
        document="SUPERVISION.md",
        document_purpose="Service lifecycle, readiness, process-group, and restart analysis.",
        tests=_TEST_SUPERVISOR,
        minutes=420,
        depth="advanced",
        guidance="Never eval the command. Track the actual child, isolate its process group, and make cleanup idempotent.",
    )


def _backup_project() -> Project:
    return _project(
        project_id="verified-backup",
        title="Project 11: Create Verifiable, Atomic Backups",
        summary="Build snapshot, verification, and restore workflows with manifests, checksums, and traversal defenses.",
        theory="""# A backup is only useful if it can be restored

Copying files is not a complete backup design. You need a scope, consistency model, metadata
policy, integrity evidence, retention policy, and tested restore path. A live directory can
change while being archived, producing a snapshot that never existed at one instant.

Tar archives preserve hierarchy and selected metadata, but extraction can be dangerous. Absolute
paths, `..` components, symlinks, and special files can escape or alter the destination. Listing
and validating members before extraction is a security boundary.

Checksums detect accidental change but do not authenticate an attacker-controlled archive.
Manifests should define exactly which bytes are hashed and be stored/verified separately or
within a signed envelope. Atomic publication writes a temporary artifact, syncs, then renames.

Hard links, sparse files, permissions, timestamps, extended attributes, ACLs, devices, and open
files force explicit policy choices. This project handles regular files, directories, and
symlinks without privilege, and documents what it omits.
""",
        requirements="""## Build `safe_backup.sh`

Subcommands:

- `create SOURCE ARCHIVE`: produce a gzip tar archive and `ARCHIVE.sha256`;
- `verify ARCHIVE`: verify checksum, validate every member path, and test archive readability;
- `restore ARCHIVE DESTINATION`: verify first, require an empty/new destination, then extract.

Create through private temporary files in the destination directory and atomically rename both
archive and checksum into place. SOURCE must be a directory. Archive relative paths beneath one
top-level directory without absolute names. Exclude sockets, devices, and the destination
artifacts if they fall below source.

Before restore, reject absolute paths, any `..` component, and unsafe link targets. Never extract
before complete validation. Preserve ordinary permissions and timestamps subject to the caller's
privileges. Return distinct statuses for usage, verification failure, unsafe archive, and I/O
failure. Clean temporary files on every signal/exit path.

In `BACKUPS.md`, explain snapshot consistency, crash consistency, atomic rename, fsync boundaries,
checksums versus authentication, hard/symbolic links, sparse files, metadata omissions, archive
traversal attacks, retention, and how restore drills establish confidence.
""",
        script="safe_backup.sh",
        script_purpose="Atomic archive creation, integrity verification, and defensive restoration.",
        document="BACKUPS.md",
        document_purpose="Backup consistency, integrity, metadata, and restore threat model.",
        tests=_TEST_BACKUP,
        minutes=420,
        depth="advanced",
        guidance="Publish through same-directory temporary files, validate every archive member before extraction, and clean through traps.",
    )


def _incident_project() -> Project:
    return _project(
        project_id="incident-bundle",
        title="Project 12: Capstone Linux Incident Bundle",
        summary="Combine previous collectors into a bounded, privacy-aware diagnostic artifact with provenance and redaction.",
        theory="""# Diagnostics are a product with a threat model

An incident bundle captures enough evidence to investigate a host after the fact. More data is
not automatically better: environment variables, command lines, network endpoints, usernames,
paths, logs, and configuration can contain secrets or personal information. Collection must be
purpose-limited and reviewable.

Reliable collectors isolate failures. One missing interface should produce a recorded warning,
not an empty bundle. Every artifact needs provenance: command/tool version, source interface,
collection time, host-relative context, status, and truncation. Time and size bounds prevent a
diagnostic tool from becoming an outage amplifier.

Redaction is difficult because secrets have many forms. Prefer not collecting sensitive sources.
Then apply explicit patterns to remaining text, record that redaction occurred, and allow the
operator to inspect a staging directory before archive publication.

## Tie the operating system together

The capstone integrates kernel identity, CPU/memory, mounts, process summaries, service state,
network counters, recent kernel messages when permitted, and selected application logs. It uses
descriptors, pipelines, procfs, sysfs, signals, temporary storage, checksums, and archive safety.

The result is not “every fact about Linux.” It is a coherent cross-section of interfaces and
resource state, with explicit omissions and enough structure for another person to interpret.
""",
        requirements="""## Build `incident_bundle.sh`

Interface:

`incident_bundle.sh --output ARCHIVE [--logs DIRECTORY] [--max-bytes N]`

Create a private staging directory and collect separate, UTF-8 text/JSON artifacts for manifest,
kernel/inventory, memory, mounts, filesystem capacity, process summary, network counters/routes,
current limits, cgroup constraints, and warnings. If `--logs` is supplied, include at most the
newest 2 MiB of regular `.log` files without following links.

Each collector has a five-second timeout and records success, failure, unavailable, or truncated
in `manifest.json`, including UTC collection time, script version, command/source, byte count,
and SHA-256. Enforce an overall default limit of 20 MiB before compression.

Do not collect environment variables, file contents outside explicit logs, MAC addresses,
established remote endpoints, shadow/passwd databases, SSH material, or kernel pointers. Redact
case-insensitive token/password/secret/API-key assignments and private-key blocks from included
logs. Set staging/archive permissions to owner-only.

Write a deterministic tar.gz plus external checksum through atomic temporary files. Keep the
staging directory on collector failure only when `JOURNEY_KEEP_FAILED_BUNDLE=1`; otherwise clean
all temporary state. A denied optional source is a warning, while manifest/archive/checksum
failure is fatal.

Create `RUNBOOK.md` describing collection scope, privacy model, redaction limitations, how to
verify and unpack safely, interpretation of every artifact, escalation questions, and which
additional privileged evidence an operator might collect manually.
""",
        script="incident_bundle.sh",
        script_purpose="Bounded, redacted, provenance-rich Linux diagnostic collector.",
        document="RUNBOOK.md",
        document_purpose="Incident collection scope, interpretation, privacy, and escalation guide.",
        tests=_TEST_INCIDENT,
        minutes=600,
        depth="advanced",
        guidance="Prefer non-collection over redaction, isolate collector failures, enforce byte/time limits, and build the manifest before publication.",
        extra_files=[
            ExpectedFile(
                path="redaction_patterns.txt",
                purpose="Documented patterns applied to explicitly included logs.",
                language="plaintext",
            )
        ],
    )


_SYNTAX_REFERENCE = {
    "bash-shell-model": r"""

## Syntax reference for this project

### Comments, commands, and arguments

A comment begins with `#` when that character starts a shell word. The shebang is a special
first-line comment interpreted by the kernel:

```bash
#!/usr/bin/env bash
# Everything after this # is a comment.
printf '%s\n' 'hello world'
```

A simple command is written as a command name followed by zero or more words. Whitespace
separates words unless quoting prevents it. `printf` is preferable to `echo` in scripts because
its format is explicit:

```bash
printf 'name=%s count=%d\n' "$name" "$count"
```

The first argument is a format string. Each `%s` consumes a string argument and `%d` consumes
an integer. `\n` in the format emits a newline.

### Positional parameters

Inside a script, `$0` is the invoked script name, `$1` is the first argument, and `$#` is the
number of arguments. `"$@"` expands to every argument while preserving boundaries.

```bash
if (( $# == 0 )); then
    printf 'usage: %s COMMAND...\n' "$0" >&2
    exit 2
fi

for name in "$@"; do
    printf 'checking %s\n' "$name"
done
```

`(( ... ))` is Bash integer arithmetic. The `if` body runs when the condition has status zero.
Every `if` ends with `fi`; every `for` loop ends with `done`.

### Command discovery

Use `type -t -- "$name"` to obtain a category such as `builtin`, `function`, or `file`.
Use `command -v -- "$name"` to obtain the resolved command. The `--` marks the end of options.

```bash
category=$(type -t -- "$name") || category=
resolved=$(command -v -- "$name") || resolved=
```

`$(...)` runs a command and substitutes its stdout with trailing newlines removed. The assignment
syntax has no spaces around `=`. The `||` branch runs only when the left command fails.

### Running a dynamically named command without eval

After validation, a variable can occupy command position:

```bash
"$name" --version >/dev/null 2>&1
status=$?
```

Quotes preserve the command name as one word. `>/dev/null` discards stdout and `2>&1` sends
stderr to stdout's current destination. `$?` must be assigned immediately. Do not write
`eval "$name --version"`; eval parses data as new shell source.

### Accumulating the final result

```bash
overall=0
if [[ -z $category ]]; then
    overall=1
fi
exit "$overall"
```

`[[ -z $value ]]` is true when the value is empty. Variables inside `[[ ... ]]` do not need
quotes to prevent splitting, though consistent quoting elsewhere remains essential.
""",
    "bash-quoting": r"""

## Syntax reference for this project

### Assignment and expansion

```bash
value='two words'
copy=$value
printf '%s\n' "$copy"
```

Assignments cannot contain spaces around `=`. On the right side of an assignment, ordinary
word splitting and pathname expansion are not performed. When passing the value to a command,
write `"$copy"` so it remains one argument.

`${#value}` returns the character count under the current locale. This project needs bytes, so
set the locale first:

```bash
export LC_ALL=C
length=${#value}
```

### Iterating arguments with an index

```bash
index=0
for argument in "$@"; do
    printf '%d\t%d\t%q\n' "$index" "${#argument}" "$argument"
    ((index += 1))
done
```

`"$@"` expands each original argument separately. `%q` asks Bash's `printf` builtin for a
shell-escaped representation. `((index += 1))` performs integer assignment. Avoid the standalone
form `((index++))` under `set -e`: its status is nonzero when the old value is zero.

### Parsing `--from-env`

Use a loop and `case` to recognize the option while preserving ordinary values:

```bash
while (( $# > 0 )); do
    case $1 in
        --from-env)
            (( $# >= 2 )) || { printf 'missing variable name\n' >&2; exit 2; }
            env_name=$2
            shift 2
            ;;
        --)
            shift
            break
            ;;
        *)
            arguments+=("$1")
            shift
            ;;
    esac
done
```

`shift 2` removes two positional parameters. `arguments+=("$1")` appends one array element.
The brace group `{ ...; }` groups commands in the current shell and requires the final semicolon.

### Validate and indirectly expand an environment name

```bash
if [[ $env_name != [a-zA-Z_]* || $env_name == *[!a-zA-Z0-9_]* ]]; then
    printf 'invalid variable name\n' >&2
    exit 2
fi

if [[ -v $env_name ]]; then
    env_value=${!env_name}
    state=set
else
    env_value=
    state=unset
fi
```

`[[ -v name ]]` tests whether a variable is set, including set-to-empty. `${!env_name}` is
indirect expansion: its value names the variable to read. Validate first so unexpected parameter
syntax cannot be introduced.

### Quote behavior examples

```bash
literal='a * b'
printf '%s\n' '$literal'   # prints the characters $literal
printf '%s\n' "$literal"   # expands once, preserving spaces and *
printf '%s\n' $literal     # unsafe: splits words and may expand *
```

Use single quotes for fixed text and double quotes around expansions.
""",
    "bash-paths": r"""

## Syntax reference for this project

### Validating arguments and file types

```bash
(( $# >= 2 )) || { printf 'usage: ...\n' >&2; exit 2; }
root=$1
pattern=$2
shift 2

[[ -d $root ]] || { printf 'not a directory: %s\n' "$root" >&2; exit 2; }
```

`[[ -d path ]]` tests for a directory after following symlinks. Other useful tests are `-f`
regular file, `-L` symbolic link, `-e` existing target, `-r` readable, and `-w` writable. For
a broken symlink, `-L` is true while `-e` is false.

### Pattern matching without accidental expansion

Inside `[[ ... ]]`, the right side of `==` is a pattern when unquoted:

```bash
if [[ $basename == $pattern ]]; then
    ...
fi
```

Do not quote `$pattern` here, because that would require literal equality. Quote it everywhere
it is ordinary data. A `case` alternative is:

```bash
case $basename in
    $pattern) selected=yes ;;
    *) selected=no ;;
esac
```

### Reading NUL-delimited pathnames

```bash
while IFS= read -r -d '' path; do
    basename=${path##*/}
    ...
done < <(find "$root" -mindepth 1 -maxdepth 1 -print0)
```

`IFS=` prevents trimming. `-r` prevents backslash escapes. `-d ''` tells Bash `read` to use NUL.
`${path##*/}` removes the longest prefix ending in `/`, yielding a basename. `< <(...)` is
process substitution: the loop runs in the current shell while reading the command's output.

### NUL-safe output and sorting

```bash
printf '%s\0' "$basename"
```

Never place this output in a variable. To sort safely, pipe records to `LC_ALL=C sort -z`.
If collecting before sort, write them to a private temporary file. `sort -z` is a GNU interface;
document that Linux dependency.

### Option parsing

```bash
case $1 in
    --type) type=$2; shift 2 ;;
    --include-hidden) include_hidden=yes; shift ;;
    --) shift; break ;;
    *) printf 'unknown option: %s\n' "$1" >&2; exit 2 ;;
esac
```

Check that `$2` exists before consuming an option value.
""",
    "bash-streams": r"""

## Syntax reference for this project

### Creating temporary state and cleanup

```bash
output=$1
output_dir=$(dirname -- "$output")
temp=$(mktemp --tmpdir="$output_dir" '.stream-summary.XXXXXX') || exit 1

cleanup() {
    rm -f -- "$temp"
}
trap cleanup EXIT INT TERM HUP
```

`mktemp` atomically creates an unpredictable file. Keeping it in the output directory permits
same-filesystem rename. A function is defined with `name() { commands; }`. `trap` arranges for
cleanup when the shell exits or receives listed signals.

### One-pass copying

`tee` copies stdin to a file and stdout. Redirect tee's stdout into a hash/count pipeline or
into another temporary file:

```bash
set -o pipefail
tee -- "$temp" | sha256sum
pipeline_status=("${PIPESTATUS[@]}")
```

`${PIPESTATUS[@]}` must be copied immediately. Each array element is one pipeline stage's status.
For exact byte and line counting, operating on the completed private file after tee is still a
single read of the original stdin:

```bash
bytes=$(wc -c <"$temp") || exit 1
lines=$(awk 'END { print NR + (NR == 0 ? 0 : 0) }' "$temp")
digest=$(sha256sum -- "$temp")
digest=${digest%% *}
```

Be explicit about the definition of “line.” POSIX text lines end in newline; the project counts
a final unterminated record as a line, so inspect the final byte or use an awk/read strategy that
implements that definition.

### Atomic publication

```bash
chmod --reference="$output" "$temp" 2>/dev/null || chmod 600 "$temp"
mv -f -- "$temp" "$output"
temp=
```

After successful rename, clear the variable so cleanup does not remove an unrelated later file.
Quote every path and use `--`.

### JSON output

Numeric fields need no quotes:

```bash
printf '{"bytes":%d,"lines":%d,"sha256":"%s"}\n' \
    "$bytes" "$lines" "$digest"
```

The digest contains only hexadecimal characters, so no additional JSON escaping is needed.
""",
    "bash-structure": r"""

## Syntax reference for this project

### Dispatching subcommands

```bash
(( $# >= 2 )) || { usage >&2; exit 2; }
subcommand=$1
manifest=$2
shift 2

case $subcommand in
    add) command_add "$manifest" "$@" ;;
    remove) command_remove "$manifest" "$@" ;;
    list) command_list "$manifest" "$@" ;;
    get) command_get "$manifest" "$@" ;;
    *) usage >&2; exit 2 ;;
esac
```

`"$@"` forwards all remaining arguments unchanged. Functions receive their own positional
parameters.

### Functions and local variables

```bash
command_add() {
    local manifest=$1
    shift
    local name= path=
    local -a tags=()
    ...
}
```

`local` prevents accidental global assignment. `local -a` creates an indexed array. Keep
declaration separate from command substitution when status matters:

```bash
local output
output=$(some_command) || return
```

### Associative arrays

```bash
declare -A paths=()
declare -A tags_by_name=()
paths["$name"]=$path

if [[ -v 'paths[$name]' ]]; then
    printf '%s\n' "${paths[$name]}"
fi
```

Associative arrays map string keys to string values. Quote expansions; do not assume key
iteration order.

### Reading tab-separated records

```bash
while IFS=$'\t' read -r name path tags || [[ -n $name ]]; do
    [[ -n $name ]] || continue
    paths["$name"]=$path
    tags_by_name["$name"]=$tags
done <"$manifest"
```

This project forbids tabs/newlines in fields, making TSV a valid format. `$'\t'` is ANSI-C
quoted tab. The condition after `||` preserves a final unterminated record.

### Stable writes

Extract keys, sort them, and look up each value:

```bash
printf '%s\n' "${!paths[@]}" | LC_ALL=C sort |
while IFS= read -r name; do
    printf '%s\t%s\t%s\n' "$name" "${paths[$name]}" "${tags_by_name[$name]}"
done >"$temp"
```

Be aware that a loop after `|` runs in a subshell; that is fine when it only emits output.
""",
    "bash-control-flow": r"""

## Syntax reference for this project

### Ordered type classification

```bash
if [[ -L $path ]]; then
    class=symlink
elif [[ -f $path ]]; then
    class=regular
elif [[ -d $path ]]; then
    class=directory
elif [[ -e $path ]]; then
    class=other
else
    class=missing
fi
```

Order matters because `-f` and `-d` follow symlinks. Testing `-L` first preserves the requested
classification.

### Permission checks

```bash
[[ -r $path ]] && readable=yes || readable=no
[[ -w $path ]] && writable=yes || writable=no
[[ -x $path ]] && executable=yes || executable=no
```

These checks ask whether the current process appears able to access the path. They are not the
same as inspecting one mode bit and can be affected by identity and policy.

### Numeric size classification

```bash
size=$(stat -c %s -- "$path") || exit 1
if (( size == 0 )); then
    bucket=empty
elif (( size < 1024 )); then
    bucket=small
elif (( size < 1024 * 1024 )); then
    bucket=medium
else
    bucket=large
fi
```

`(( ... ))` is numeric. `[[ $a < $b ]]` would be a lexicographic string comparison and is wrong
for sizes.

### Returning aggregate status

```bash
overall=0
for path in "$@"; do
    if [[ ! -e $path && ! -L $path ]]; then
        overall=1
    fi
    ...
done
exit "$overall"
```

The `!` operator negates a condition. Check both `-e` and `-L` so a broken symlink is not treated
as missing.

### Escaping one displayed field

```bash
escape_path() {
    local value=$1
    value=${value//\\/\\\\}
    value=${value//$'\t'/\\t}
    value=${value//$'\n'/\\n}
    printf '%s' "$value"
}
```

`${value//pattern/replacement}` replaces every match.
""",
    "bash-text-tools": r"""

## Syntax reference for this project

### Invoking awk

```bash
LC_ALL=C awk -F: '
BEGIN {
    OFS = "\t"
    malformed = 0
}
NF != 7 {
    printf "line %d: expected 7 fields\n", NR > "/dev/stderr"
    malformed = 1
    next
}
{
    username = $1
    uid = $3
    shell = $7
    total += 1
    shell_count[shell] += 1
}
END {
    # Emit intermediate records or a complete result.
    exit malformed
}
' "$input"
```

`-F:` sets the input field separator. `$1` is the first field; `$0` is the complete record;
`NF` is field count and `NR` input record number. Awk arrays are associative. `next` skips to
the next record. Redirecting to `"/dev/stderr"` is a common awk diagnostic technique.

### Validating numeric fields in awk

```awk
$3 !~ /^[0-9]+$/ || $4 !~ /^[0-9]+$/ {
    print "invalid numeric id" > "/dev/stderr"
    malformed = 1
    next
}
```

`~` applies an extended regular expression; `!~` negates it. Anchors require the whole field to
match.

### Stable sorting

Awk arrays are unordered. Emit sortable intermediate TSV and use:

```bash
LC_ALL=C sort -t $'\t' -k2,2n -k1,1
```

`-t` chooses the delimiter, `-k2,2n` sorts field two numerically, and `-k1,1` breaks ties by
field one.

### Producing JSON safely

Define a JSON string function in awk:

```awk
function json(s) {
    gsub(/\\/, "\\\\", s)
    gsub(/"/, "\\\"", s)
    gsub(/\t/, "\\t", s)
    gsub(/\r/, "\\r", s)
    gsub(/\n/, "\\n", s)
    return "\"" s "\""
}
```

Commas between array/object members need explicit first-item state. Numeric JSON values are not
quoted. Never interpolate an unescaped field into JSON source.
""",
    "bash-robustness": r"""

## Syntax reference for this project

### Parsing into a command array

```bash
declare -a command=()
while (( $# > 0 )); do
    case $1 in
        --input) input=$2; shift 2 ;;
        --output) output=$2; shift 2 ;;
        --lock) lock=$2; shift 2 ;;
        --) shift; command=("$@"); break ;;
        *) printf 'unknown option\n' >&2; exit 2 ;;
    esac
done
(( ${#command[@]} > 0 )) || exit 2
```

Run it with `"${command[@]}"`, not by joining a string.

### Status-preserving cleanup

```bash
temp=
cleanup() {
    local status=$?
    [[ -z $temp ]] || rm -f -- "$temp"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
```

The EXIT trap reads `$?` before any other command. Signal traps choose explicit statuses, which
then flow through EXIT cleanup.

### Running the transform

```bash
if "${command[@]}" <"$input" >"$temp"; then
    :
else
    status=$?
    exit "$status"
fi
```

The `if` context intentionally handles nonzero status, avoiding ambiguous errexit behavior.
Validate size with `stat -c %s` before publication.

### Mode preservation and atomic rename

```bash
if [[ -e $output ]]; then
    mode=$(stat -c %a -- "$output") || exit 125
    chmod "$mode" -- "$temp" || exit 125
else
    chmod 600 -- "$temp" || exit 125
fi
mv -f -- "$temp" "$output" || exit 125
temp=
```

Reject `[[ -L $output ]]` before writing. Create `temp` using `mktemp` in `dirname "$output"`.

### Advisory locking

```bash
exec 9>"$lock" || exit 125
flock -n 9 || exit 75
```

Descriptor 9 remains open for the script lifetime and therefore holds the advisory lock.
""",
    "fs-map": r"""

## Syntax reference for the filesystem mapper

Use GNU `find` to stay on one filesystem and emit NUL records:

```bash
find "$root" -xdev -mindepth 0 -print0 |
while IFS= read -r -d '' path; do
    ...
done
```

For each path, one GNU `stat` format can return tab-separated raw fields:

```bash
stat -c '%F\t%a\t%u\t%g\t%i\t%h\t%s\t%b' -- "$path"
```

`%F` is descriptive type, `%a` octal mode, `%u/%g` numeric IDs, `%i` inode, `%h` link count,
`%s` logical bytes, and `%b` allocated 512-byte blocks. Compute allocated bytes with
`$((blocks * 512))`.

Do not store the NUL stream in a variable. Write escaped TSV records to a private file, sort
under `LC_ALL=C`, then emit the fixed header and sorted records. Use the replacement syntax
shown in Lesson 6 to escape backslash, tab, carriage return, and newline in the final path field.
Check every `stat`; a disappearing entry can produce a warning and continue, while failure to
traverse the root is fatal.
""",
    "permission-audit": r"""

## Syntax reference for permission rules

Retrieve numeric mode and type with `stat`:

```bash
read -r mode uid gid type < <(stat -c '%a %u %g %F' -- "$path")
```

Convert an octal mode string explicitly:

```bash
mode_value=$((8#$mode))
if (( mode_value & 0002 )); then
    world_writable=yes
fi
if (( mode_value & 01000 )); then
    sticky=yes
fi
if (( mode_value & 04000 )); then
    setuid=yes
fi
```

`8#` specifies base eight. `&` is bitwise AND. Traditional bits are owner `0700`, group `0070`,
other `0007`, setuid `04000`, setgid `02000`, and sticky `01000`.

Emit findings through a function so every rule has the same schema:

```bash
finding() {
    local severity=$1 rule=$2 path=$3 explanation=$4
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$severity" "$rule" "$mode" "$uid" "$gid" "$path" "$explanation"
    [[ $severity != high ]] || high_found=1
}
```

Use pathname suffix patterns inside `case` for `.env`, `*.key`, and `*.pem`. Apply file-type
conditions before mode rules so directory semantics are not confused with regular-file rules.
""",
    "proc-inspector": r"""

## Syntax reference for procfs collection

Read colon-delimited status keys without executing content:

```bash
while IFS=: read -r key value; do
    value=${value#"${value%%[![:space:]]*}"}
    case $key in
        Name|State|PPid|Threads|Uid|Gid|VmSize|VmRSS) ... ;;
    esac
done <"/proc/$pid/status"
```

For Uid/Gid, use `read -r real effective saved filesystem <<<"$value"` after trimming.

Read NUL-separated command arguments:

```bash
declare -a argv=()
while IFS= read -r -d '' argument; do
    argv+=("$argument")
done <"/proc/$pid/cmdline"
```

Escape each argument and join deliberately; do not use unquoted command substitution.

To parse `stat`, read the complete line, remove the prefix through the final structural `) `,
then split the remaining fixed fields into an array:

```bash
stat_line=$(<"/proc/$pid/stat") || exit 1
rest=${stat_line##*) }
read -r -a fields <<<"$rest"
```

Because `##*) ` uses the longest matching prefix, it tolerates `)` inside the command name.
Document field indexes relative to the post-command remainder and obtain clock ticks with
`getconf CLK_TCK` when converting them.

Enumerate descriptors with `/proc/$pid/fd/*`, test `[[ -e $fd || -L $fd ]]`, and use
`readlink -- "$fd"` while accepting that it may disappear.
""",
    "fd-lab": r"""

## Syntax reference for `runbox.sh`

After parsing options, retain the command as `command=("$@")`. Redirect it directly:

```bash
setsid -- "${command[@]}" <"$stdin" >"$stdout" 2>"$stderr" &
child=$!
```

`&` starts the command asynchronously and `$!` is its PID. On Linux, `setsid` creates a new
session/process group when possible, allowing `kill -- "-$child"` to target the whole group.
Verify the actual group with `ps -o pgid= -p "$child"` or use a small launcher if `setsid`
behavior is unsuitable.

Wait with a watchdog process or a polling deadline. Bash's `wait "$child"` returns the child
status and reaps it. A typical timeout branch is:

```bash
kill -TERM -- "-$pgid" 2>/dev/null || true
for ((i=0; i<20; i++)); do
    kill -0 "$child" 2>/dev/null || break
    sleep 0.1
done
kill -KILL -- "-$pgid" 2>/dev/null || true
wait "$child" 2>/dev/null || true
exit 124
```

`kill -0` checks existence/permission without delivering a signal. Trap INT, TERM, and HUP to
forward TERM to the known live group. Never derive a signal target from an unvalidated pidfile.
""",
    "stream-analytics": r"""

## Syntax reference for the analytics pipeline

An awk program can validate and aggregate most fields:

```bash
awk '
NF != 6 { printf "line %d: malformed: %s\n", NR, $0 > "/dev/stderr"; bad=1; next }
$4 !~ /^[0-9][0-9][0-9]$/ { bad=1; next }
$5 !~ /^[0-9]+$/ || $6 !~ /^[0-9]+$/ { bad=1; next }
{
    total++
    bytes += $6
    class = substr($4, 1, 1) "xx"
    classes[class]++
    methods[$2]++
    paths[$3]++
    print $5 > latency_file
}
END { exit bad }
' latency_file="$latency_file"
```

Pass temporary path through `-v latency_file="$latency_file"` in real code. Capture awk's
status before subsequent commands. Sort latency numerically with `sort -n`, obtain count with
`wc -l`, and select nearest-rank indexes `ceil(p*n)` using integer arithmetic
`(p_numerator*n + denominator - 1)/denominator`.

For top paths, emit `count<TAB>path`, then `sort -t $'\t' -k1,1nr -k2,2 | head -n 5`.
Generate JSON in one final awk stage or carefully escape keys before `printf`. Keep diagnostics
on stderr and reserve stdout for the JSON object.
""",
    "kernel-inventory": r"""

## Syntax reference for procfs and sysfs inventory

Parse key/value proc files with a colon delimiter:

```bash
while IFS=: read -r key value; do
    value=${value#"${value%%[![:space:]]*}"}
    case $key in
        MemTotal) mem_total_bytes=$(( ${value%% *} * 1024 )) ;;
        MemAvailable) mem_available_bytes=$(( ${value%% *} * 1024 )) ;;
    esac
done </proc/meminfo
```

`$(<file)` is Bash shorthand for reading a small text file, but check readability first:

```bash
if [[ -r $attribute ]]; then
    value=$(<"$attribute")
else
    value=
fi
```

Iterate sysfs directories with a quoted array/glob and guard unmatched patterns:

```bash
shopt -s nullglob
for interface_dir in /sys/class/net/*; do
    name=${interface_dir##*/}
    ...
done
```

Write a reusable `json_string` function that replaces backslash, quote, and control characters,
then prints surrounding quotes. Manage commas with `first=yes`; before every later item print a
comma. JSON null is the literal `null`, not `"null"`.

Read cgroup v2 paths from `/proc/self/cgroup`, locate the cgroup2 mount from mountinfo, and join
the relative path without assuming the process is at the hierarchy root.
""",
    "network-inspector": r"""

## Syntax reference for network proc files

Interface counters in `/proc/net/dev` have a name followed by receive and transmit fields:

```bash
while IFS=: read -r raw_name counters; do
    name=${raw_name//[[:space:]]/}
    read -r rx_bytes rx_packets rx_errors rx_drop _ _ _ _ \
        tx_bytes tx_packets tx_errors tx_drop _ <<<"$counters"
done </proc/net/dev
```

Skip the two header lines. Read MTU/state from `/sys/class/net/$name/mtu` and `operstate`.

For `/proc/net/route`, fields are whitespace-separated and IPv4 values are little-endian hex.
Convert one eight-digit value by extracting byte pairs in reverse order and using arithmetic
`$((16#$pair))`. Validate hexadecimal text before arithmetic expansion.

Socket local addresses have `HEX_ADDRESS:HEX_PORT`. Port is `16#$hex_port`. TCP state `0A`
means LISTEN. Skip the header and only report listeners, avoiding established remote endpoints.

Parse `/etc/resolv.conf` with `read -r directive rest`, ignore blank/comment lines, and accept
only `nameserver` and `search` directives. JSON-escape every emitted value.
""",
    "mount-inspector": r"""

## Syntax reference for mountinfo

Read each mountinfo line into an array:

```bash
read -r -a fields <<<"$line"
separator=
for index in "${!fields[@]}"; do
    [[ ${fields[index]} == - ]] && { separator=$index; break; }
done
[[ -n $separator ]] || { printf 'malformed mountinfo\n' >&2; exit 1; }
```

Fixed fields before optional data are indexes 0 mount ID, 1 parent ID, 2 major:minor, 3 root,
4 mount point, and 5 options. Filesystem type is `separator+1`, source `separator+2`, and
superblock options `separator+3`.

Decode mount escapes in a controlled function. The standard sequences include `\040` space,
`\011` tab, `\012` newline, and `\134` backslash. Do not use `eval` or an unrestricted
`printf %b` on untrusted text; replace only recognized sequences.

GNU `stat -f -c` can return filesystem block and inode values:

```bash
read -r blocks block_size available files free_files < <(
    stat -f -c '%b %S %a %c %d' -- "$mountpoint"
)
bytes_total=$((blocks * block_size))
bytes_available=$((available * block_size))
```

Treat failure as an unavailable/raced mount and continue with a warning.
""",
    "log-triage": r"""

## Syntax reference for log normalization

Parse command options with a loop and store input files in an array. Convert the boundary times
once with GNU date:

```bash
since_epoch=$(date --date="$since" +%s) || exit 2
```

For RFC3339 text records, split the first three fields and leave the remainder as message:

```bash
IFS=' ' read -r timestamp service severity message <<<"$line"
```

This only works because the defined format fixes the first fields and assigns all remaining text
to the last variable. Validate severity with `case`.

Full JSON parsing is not safe with regex. For the project, either use an available documented
JSON-aware tool after checking it, or implement only the exact flat schema with a state-aware
parser that handles JSON string escapes. Do not source or eval a log line.

Emit intermediate TSV including epoch, source, and line number into a private file. Sort with:

```bash
LC_ALL=C sort -t $'\t' -k1,1n -k5,5 -k6,6n
```

Write rejects with `printf '%s\n' "$line"` so leading dashes and percent signs remain data.
Track `had_rejects=1`, finish valid output, then exit with that aggregate status.
""",
    "service-supervisor": r"""

## Syntax reference for supervision

Store the service command as an array and launch asynchronously:

```bash
setsid -- "${command[@]}" >>"$log" 2>&1 &
child=$!
pgid=$child
```

Record the supervisor PID atomically:

```bash
umask 077
temp=$(mktemp "${pidfile}.XXXXXX") || exit 1
printf '%d\n' "$$" >"$temp"
mv -n -- "$temp" "$pidfile" || exit 1
```

For stronger exclusion, hold `flock` on a dedicated descriptor. Validate a preexisting pid with
digits-only pattern and `kill -0`, while recognizing that a pidfile alone cannot defeat reuse.

Wait for readiness with a deadline:

```bash
for ((tenths=0; tenths<100; tenths++)); do
    [[ -e $ready ]] && break
    kill -0 "$child" 2>/dev/null || break
    sleep 0.1
done
```

Reap with `wait "$child"` inside an `if` so nonzero status can be captured:

```bash
if wait "$child"; then status=0; else status=$?; fi
```

Trap cleanup forwards TERM to `-$pgid`, waits with a bounded loop, sends KILL if still alive,
waits to reap, and removes only files this supervisor created.
""",
    "verified-backup": r"""

## Syntax reference for archive operations

Create an archive from the parent directory so members are relative:

```bash
source_parent=$(dirname -- "$source")
source_name=$(basename -- "$source")
tar -C "$source_parent" -czf "$temp_archive" -- "$source_name"
```

Checksum the completed temporary archive:

```bash
digest=$(sha256sum -- "$temp_archive")
digest=${digest%% *}
printf '%s  %s\n' "$digest" "$(basename -- "$archive")" >"$temp_checksum"
```

Verification should parse the expected hex digest and compare it to a newly computed digest,
not run a checksum file containing an attacker-controlled pathname without validation.

List archive members with `tar -tzf`. For each name, reject a leading `/`, any component equal
to `..`, and empty/ambiguous forms according to policy. Inspect verbose/link metadata as needed
before extraction. Store names in files/streams rather than variables if arbitrary newlines are
in scope; this course may explicitly reject newline-containing archive names.

Extract only after checksum and member validation:

```bash
mkdir -- "$destination" || exit 1
tar -C "$destination" -xzf "$archive"
```

Publish archive and checksum from same-directory temporary siblings with `mv`; install cleanup
traps immediately after creation.
""",
    "incident-bundle": r"""

## Syntax reference for collector orchestration

Represent collectors as functions that write one artifact:

```bash
collect_memory() {
    cp -- /proc/meminfo "$1"
}

run_collector() {
    local name=$1 destination=$2
    shift 2
    if timeout 5s "$@" "$destination"; then
        status=success
    else
        code=$?
        status=failed
        printf '%s\t%d\n' "$name" "$code" >>"$warnings"
    fi
    # Record byte count and digest when the artifact exists.
}
```

Functions cannot be invoked directly by external `timeout` unless exported into a child Bash;
an alternative is for `run_collector` to launch `bash -c` with a declared subcommand, or have
the script support an internal collector mode. Do not generate shell source from collector names.

Create staging with `umask 077` and `mktemp -d`. Track total bytes after every artifact:

```bash
size=$(stat -c %s -- "$artifact")
(( total += size ))
(( total <= max_bytes )) || { status=truncated; rm -f -- "$artifact"; }
```

Redaction can use an awk state machine for private-key blocks and assignment-name patterns.
Write redacted output to a new file and rename; never edit evidence in place.

Build `manifest.json` from validated metadata using a JSON-escape function, sort artifact entries
by name, then archive the staging directory with deterministic ordering and timestamps where
supported. Compute the external checksum only after the final archive exists.
""",
}


_SUPPLEMENTAL_REFERENCE = {
    "bash-paths": """

## Reference: expansion contexts and pathname edge cases

Pathname expansion happens after word splitting, which is why an unquoted variable can first
become several words and then treat wildcard characters in each word as patterns. Within
`[[ ... ]]`, the right side of `==` is a pattern when unquoted but a literal when quoted.
Within `case`, patterns are inherent syntax. These contexts are related but not interchangeable.

Canonicalization is also operation-specific. `realpath` normally requires resolution through
existing components and follows symbolic links; lexical removal of `.` and `..` does not prove
confinement. A pathname can be replaced between inspection and use. Secure programs prefer
descriptor-relative kernel operations and restrictive directory ownership instead of trying
to make a check-then-use sequence race-free in shell.

When iterating names from external tools, choose a record separator that cannot appear in the
data. Newline-delimited output is for human-oriented names with a stated restriction. NUL
records are required for arbitrary pathnames. Bash variables cannot hold NUL, so streams must
flow directly between NUL-aware commands or into `read -d ''`.
""",
    "bash-streams": """

## Reference: descriptor operations in Bash

Redirections can be attached to a simple command, a group, a loop, or an entire script. A brace
group `{ commands; } >file` runs in the current shell with redirected output; `( commands )`
runs in a subshell. `exec 3>file` changes the current shell's descriptor table and gives later
commands descriptor 3. Always close custom descriptors with `exec 3>&-` when their lifetime ends.

Process substitution such as `<(producer)` exposes a producer through a path backed by a pipe
or `/dev/fd`; it is Bash-specific and its asynchronous status is less direct than an ordinary
pipeline. Coprocesses provide bidirectional asynchronous descriptors but require explicit
lifecycle management.

stdio libraries may buffer differently when stdout is a terminal versus a pipe or file. A
pipeline that appears stalled can be waiting in user-space buffering rather than the kernel
pipe. Tools such as `stdbuf` are implementation-specific adjustments, not protocol fixes.

Command substitution removes all trailing newline bytes and stores the remainder in a variable,
so it cannot faithfully capture arbitrary text or binary data. Redirect to a file when exact
bytes matter.
""",
    "bash-structure": """

## Reference: data modeling and function interfaces

Bash variables are strings unless used in arithmetic contexts or declared with attributes.
`declare -i` requests arithmetic assignment; `declare -a` and `declare -A` create indexed and
associative arrays; `readonly` limits mutation. Attributes are shell state and are not exported
as rich types to child processes.

Associative-array iteration order is not a stable serialization order. Extract keys, sort under
a chosen locale, and then emit. Empty arrays need guarded expansion under some strict-mode
combinations. A missing key and a key with empty value are distinct and should be tested with
the `+` parameter-expansion forms when that distinction matters.

Functions share descriptors, options, traps, directory, and global variables with their caller.
`local` uses dynamic scope: a helper can observe a local variable in its call chain even if not
passed. This can be useful but makes hidden dependencies possible. Prefer explicit arguments
and narrowly named outputs.

Libraries intended for `source` should define functions and constants without parsing the
caller's positional parameters or exiting the shell. A common guard compares `${BASH_SOURCE[0]}`
with `$0` to distinguish execution from sourcing.
""",
    "bash-control-flow": """

## Reference: status-oriented program logic

Negation with `! command` reverses status but also changes what `$?` represents. AND/OR lists
associate left-to-right and are control structures, not Boolean values stored in variables.
Store a status as an integer only when delayed interpretation is necessary.

`[[ string =~ regex ]]` uses an extended regular expression and populates `BASH_REMATCH`.
Quoting the regex changes how it is interpreted. Shell patterns used by `case` and `==` support
globs and optional extended-glob operators when enabled; they are not regex syntax.

Arithmetic in Bash uses signed machine-sized integers with implementation-dependent width and
no floating point. Numbers with leading zero may be interpreted as octal; force base ten with
`10#` after validating digits. Arithmetic expansion can perform assignments, so never place
untrusted text directly into an arithmetic expression.

`read` returns failure at EOF even when it assigned a final unterminated record. The standard
text loop handles this with `while IFS= read -r line || [[ -n $line ]]; do ...`. For arbitrary
paths, use a NUL-aware loop instead.
""",
    "bash-text-tools": """

## Reference: regular expressions and awk execution

Regular expressions describe text, while shell quoting determines which regex bytes reach the
tool. Put a fixed regex in single quotes. For user-provided literal search text, use `grep -F`
rather than attempting incomplete escaping. Anchor with `^` and `$` when the whole record must
match.

Awk executes BEGIN rules before input, then evaluates each pattern-action pair for every record,
then END rules. `FS` controls input field splitting, `OFS` output joining, `RS` records, and
`ORS` output terminators. Numeric strings can participate in arithmetic; explicit validation is
needed when malformed data must not silently become zero.

Awk associative arrays are unordered. Sorting requires GNU awk extensions or emission into a
separate `sort` stage. Passing shell values with `awk -v name="$value"` is safer than constructing
program source, but backslash processing rules still deserve attention.

JSON and CSV are not simple delimiter formats. A colon or comma may occur inside quoted data,
and JSON strings have escape rules. Use a format-aware parser in production when the full format
is allowed; a shell assignment should explicitly constrain any subset it implements.
""",
    "bash-robustness": """

## Reference: strict mode and transaction boundaries

`set -e` does not exit for every nonzero status. Conditions of `if`, `while`, and `until`, most
commands in AND/OR lists, negated commands, and non-final pipeline stages have special behavior.
Functions called from ignored-status contexts can inherit surprising errexit behavior. Review
status flow explicitly instead of assuming “strict mode” proves correctness.

An EXIT trap can capture the incoming status with `status=$?`, perform best-effort cleanup, then
`exit "$status"`. Cleanup should tolerate partially initialized variables and repeated calls.
Signal traps may choose a conventional `128+signal` status after cleanup.

Atomic rename applies only within one filesystem. It protects readers from partial pathname
content, not concurrent logical lost updates and not necessarily crash durability. Stronger
publication writes and flushes data, applies metadata, renames, and flushes the directory. Bash
can orchestrate these steps but cannot make every participating utility transactional.
""",
    "fd-lab": """

## Reference: terminal job control

An interactive terminal tracks one foreground process group. Reads by background groups can
trigger SIGTTIN, and terminal-generated characters can send signals such as SIGINT or SIGTSTP
to the foreground group. Bash job control creates groups and uses `tcsetpgrp` to transfer the
terminal. Noninteractive scripts commonly run without job control, so a supervisor must create
or identify process groups deliberately rather than relying on interactive behavior.

Descriptor leaks are both correctness and security issues. A child inheriting a listening
socket, lock file, or secret temporary file can extend object lifetime and authority. Close-on-
exec and minimal descriptor inheritance are fundamental process-launch hygiene.
""",
    "network-inspector": """

## Reference: configuration and packet filtering boundaries

Addresses can be assigned dynamically and interfaces can have several IPv4/IPv6 addresses.
Routes may depend on source, marks, and policy rules rather than one main table. Neighbor caches
have state machines and expire entries. A snapshot is therefore explanatory, not permanent.

Netfilter hooks can accept, drop, reject, modify, or track packets before and after routing.
Connection tracking and NAT influence observed endpoints. Unprivileged proc reports cannot
fully explain firewall policy, so the report should identify that missing layer rather than
infer reachability from routes alone.
""",
    "mount-inspector": """

## Reference: block and filesystem layers

A block device can contain a partition table; partitions can become filesystems, swap, RAID
members, or physical volumes. Device-mapper can stack encryption, logical volumes, snapshots,
and thin provisioning. The mounted filesystem's major/minor number may refer to a virtual
device rather than hardware.

Writeback caching separates application writes from durable media. `sync`, filesystem journals,
barriers, and drive caches participate in crash behavior. Capacity reports do not describe I/O
latency, queue saturation, or physical health. Those require separate metrics and permissions.
""",
    "log-triage": """

## Reference: journal and rotation semantics

The systemd journal indexes structured fields and cursor positions. A cursor is more reliable
for continuation than wall-clock time alone. Persistent versus volatile journal storage depends
on configuration. Readers may lack access to system or other-user entries.

File rotation can rename an active file and create a new pathname while a process continues
writing through the old descriptor. Copy-truncate rotation has a different loss/duplication
window. Collectors should record inode/source identity when continuity matters.
""",
    "service-supervisor": """

## Reference: resource ownership

A supervisor should define working directory, umask, environment, inherited descriptors, and
resource limits before launch. Leaving these implicit makes service behavior depend on the
operator's shell. Production managers also set credentials, namespaces, cgroups, capabilities,
and security policy.

Shutdown ordering matters when descendants hold data or sockets. TERM communicates a request,
the grace period permits cleanup, and KILL is a last resort that prevents cleanup. The final
status should distinguish operator stop from repeated failure where the interface requires it.
""",
    "verified-backup": """

## Reference: recovery objectives

Recovery point objective describes acceptable data loss measured in time; recovery time objective
describes acceptable restoration duration. Backup frequency, transfer, verification, retention,
and restore automation should be designed from these objectives rather than from archive syntax.

The 3-2-1 guideline recommends three copies, two media types, and one offsite copy, but threat
models also require immutability or isolation from credentials that can delete production data.
Encryption protects confidentiality only when keys are backed up and recoverable separately.
""",
}


_REFERENCE_CHAPTERS = {
    "fs-map": """

## Reference: pathname resolution and filesystem metadata

Path lookup begins from the process root for an absolute path or its current working directory
for a relative path. Each non-final component must resolve to a directory and permit search
(`x`) access. Symbolic links substitute stored path text into this process. The kernel limits
link traversals to prevent infinite cycles. A process can have a root different from the host
root because of `chroot` or mount namespaces.

An inode stores file type, mode, ownership, timestamps, link count, size, and block mappings;
the filename lives in a directory entry. Open descriptors continue referencing an inode after
its final name is unlinked, so disk space may remain allocated until the last descriptor closes.
`mtime` tracks content modification, `ctime` inode metadata change, and `atime` access subject
to mount policy. None is a universal creation timestamp.

Filesystems allocate blocks rather than exactly the logical byte count. Sparse regions read as
zeros without allocated blocks. Hard links share all inode metadata. A symbolic link has its own
inode and metadata, and operations differ in whether they act on the link or target. A robust
inventory states which behavior it uses.

Mount points replace the visible subtree at one path with another filesystem tree. `find -xdev`
compares device identity to avoid crossing these boundaries, but bind mounts and modern virtual
filesystems make “one device” an approximation of intended scope. Record the policy rather than
assuming traversal is neutral.
""",
    "permission-audit": """

## Reference: credentials and permission checks

A process carries real, effective, saved, and filesystem user/group IDs plus supplementary
groups. Effective or filesystem credentials normally drive discretionary access checks. For a
file, the kernel selects owner bits when the effective UID matches, otherwise group bits when
any effective/supplementary group matches, otherwise other bits. It does not merge classes.
Root and capabilities can alter normal checks.

Directory read permits listing entry names; execute permits lookup through known names; write
permits entry creation/removal subject to execute and sticky restrictions. File write permission
does not control deletion—the containing directory does. Renaming similarly depends on source
and destination directories.

Setuid and setgid executable behavior is constrained by filesystem mount options, script rules,
and security policy. Linux capabilities divide some traditional root powers into units attached
to processes or files. POSIX ACLs add named users/groups and a mask that changes effective
permissions. `stat` mode bits alone cannot report those layers.

User namespaces can map IDs, mount namespaces change visible paths, and LSMs apply policy after
discretionary checks. An auditor should therefore phrase findings as mode-bit observations, not
proof that access is possible or impossible.
""",
    "proc-inspector": """

## Reference: process creation and observation

`fork` creates a child with copied process state using copy-on-write memory. `execve` replaces
the current program image while preserving the PID and selected descriptors. The parent learns
termination through `wait`; an exited child remains a zombie until reaped so its status is not
lost. Orphans are reparented to a subreaper or PID 1 in their namespace.

Threads are tasks sharing an address space, descriptor table, and other resources. Linux exposes
them under `/proc/PID/task/TID`. Signals may target a process or a specific thread, and masks are
thread-local. Process state letters compress scheduler conditions and should be interpreted with
their kernel documentation.

`/proc/PID/stat` is fast but positional. The second field is parenthesized and can contain spaces
or right parentheses, so parsing must identify the matching structural boundary before indexing.
`status` is easier to read but not a replacement for every field. Values can change between reads;
there is no transaction spanning proc files.

Permissions to inspect another process depend on credentials, dumpability, ptrace policy,
namespaces, and procfs mount options. A missing field can mean process exit, kernel variation,
or denied access. Reports should preserve that distinction where possible.
""",
    "fd-lab": """

## Reference: descriptors, open files, and signals

A descriptor table entry points to an open-file description containing offset and status flags.
Descriptors duplicated by `dup`, redirection, or fork can share that description and therefore
share offsets. Separate `open` calls generally create separate descriptions. Descriptor flags
such as close-on-exec belong to the descriptor, while append/nonblocking status belongs to the
open-file description.

After fork, parent and child inherit descriptor references. `exec` preserves them unless marked
close-on-exec. This is why shells must close unused pipe ends in every process: one surviving
writer prevents readers from observing EOF.

Signals have dispositions (default, ignored, or handler) and per-thread masks. Standard signals
are not queued repeatedly. SIGKILL and SIGSTOP cannot be caught. A process group lets a terminal
or supervisor signal a job rather than one PID. Sessions and controlling terminals add job-control
semantics for foreground/background groups.

Timeout logic is a state machine: start child, wait with a deadline, request graceful termination,
wait a bounded grace period, then force termination and reap. PID reuse means an unrelated PID
must never be signaled after the original child has been reaped.
""",
    "stream-analytics": """

## Reference: execution and data flow in pipelines

Bash creates all pipeline connections before waiting, and usually starts each stage as a separate
process. Builtins in pipelines may execute in subshells. The `lastpipe` option changes limited
behavior in non-job-control shells but is not a portable design foundation.

Writes no larger than `PIPE_BUF` are atomic with respect to other writers, but larger records can
interleave. Pipe capacity is finite and kernel-dependent. Blocking propagates pressure upstream;
it does not imply a hang. A reader that exits closes its end, causing writers to receive SIGPIPE
or EPIPE.

Text aggregation must define malformed records, numeric locale, overflow, and empty input.
Exact percentiles require retaining or externally sorting samples; approximate streaming
algorithms trade memory for bounded error. Nearest-rank percentile index is `ceil(p*n)` under
one common definition, but other tools interpolate. State the method.

Temporary files can convert an unbounded in-memory operation into bounded external processing.
Use private directories, deterministic sort locale, checked statuses, and cleanup traps. Capture
`PIPESTATUS` before any command—including an assignment that invokes a command—overwrites it.
""",
    "kernel-inventory": """

## Reference: interpreting system-wide metrics

Kernel release identifies the running kernel, while distribution release describes user space.
The boot command line configures early kernel behavior and may contain sensitive values. Boot ID
distinguishes boots without exposing hardware identity.

Logical CPU count reflects schedulable threads visible to the process, not necessarily its cgroup
quota. Topology files distinguish package, core, and thread siblings. CPU affinity and cpusets can
further restrict a process. Load average measures runnable and uninterruptible tasks over time;
divide-by-CPU heuristics are contextual, not CPU utilization.

Memory `MemTotal`, `MemFree`, `MemAvailable`, caches, reclaimable slab, swap, and cgroup limits
answer different questions. Containers can observe host-like proc values while being limited by
cgroups. Cgroup v2 typically uses `memory.max`, `cpu.max`, and effective cpuset files; `max`
means unlimited within that hierarchy.

Sysfs attributes are one-value kernel interfaces but are not guaranteed across device classes
or versions. Read failures and disappearing devices are expected races. A schema should preserve
source, unit, and unavailable state rather than substituting zero.
""",
    "network-inspector": """

## Reference: Linux packet path

Sockets bind protocol endpoints to descriptors. For an outbound IPv4 packet, routing performs
longest-prefix selection over policy rules and routing tables, chooses a next hop and interface,
then neighbor discovery resolves link-layer delivery on local media. Loopback bypasses physical
links but still traverses much of the network stack.

TCP progresses through states for connection establishment, data transfer, and teardown. A
LISTEN socket is distinct from accepted connected sockets. TIME_WAIT protects delayed segments
and port reuse semantics. UDP has no connection handshake, though a socket may still be
“connected” to establish a default peer and error routing.

Network namespaces isolate interfaces, routes, sockets, netfilter, and related state. A veth pair
acts like a cable between namespaces. Bridges switch frames among interfaces; routing forwards
packets between networks. NAT rewrites addresses/ports and is separate from route selection.

Resolver configuration describes how names may be resolved; it does not guarantee DNS reachability
or application success. `/proc/net` encodings are kernel interfaces whose byte order and state
codes must be decoded from documentation.
""",
    "mount-inspector": """

## Reference: VFS and mount topology

The VFS provides common inode, dentry, file, and superblock abstractions over filesystem
implementations. A mount associates a superblock/subtree with a mountpoint in one mount namespace.
Mount IDs and parent IDs describe this topology more accurately than device numbers alone.

Bind mounts expose an existing subtree at another point. Shared, slave, private, and unbindable
propagation control how mount events cross related namespaces. Containers rely on these rules to
assemble views without changing the host namespace.

`mountinfo` places optional propagation fields before a `-` separator; fields after it describe
filesystem type, source, and superblock options. Paths use octal escapes such as `\\040`. A parser
must locate the separator rather than assume indexes after the fixed prefix.

Filesystem capacity uses blocks and inode counts. “Free” and “available” differ because reserved
space may not be available to an unprivileged process. Tmpfs consumes memory/swap, overlayfs
combines upper/lower layers, and pseudo-filesystems represent kernel objects rather than storage.
""",
    "log-triage": """

## Reference: time, severity, and evidence

The kernel ring buffer, journald, syslog daemons, service managers, and applications have separate
buffering and persistence. Journald stores structured fields and can forward to syslog. Rotation
renames/compresses files while writers may continue through open descriptors. Rate limiting can
deliberately discard messages.

Wall clocks can jump due to synchronization or administrator action; monotonic clocks do not map
directly to civil time. Distributed systems add clock skew. Normalize timestamps for comparison
while preserving original source text and order metadata.

Syslog priority combines facility and severity. Severity names are ordered conventions, but
applications often apply them inconsistently. Filtering should be explicit and should not erase
lower-severity context from source evidence.

Logs can contain credentials, personal data, terminal control sequences, and attacker-crafted
text. Treat them as untrusted data: never eval fields, escape output, limit sizes, and preserve
rejects separately. Hashing or read-only copies can support chain-of-custody claims, but collection
itself changes access metadata and cannot prove completeness.
""",
    "service-supervisor": """

## Reference: service lifecycle

A service manager establishes environment, working directory, credentials, resource limits,
descriptor activation, readiness, restart policy, dependencies, logging, and shutdown. A Bash
supervisor implements only a subset and should document that boundary.

PID files are vulnerable to stale values and PID reuse. Holding a lock for the supervisor
lifetime is stronger coordination. Parent-child relationships and process groups provide safer
signal targets while the child remains owned. Reaping every child prevents zombies.

Readiness means able to serve; liveness means not irrecoverably stuck. A process existing is
neither proof. Readiness files must be created atomically and removed between attempts. Timeouts
turn startup into a bounded state transition.

Restart policy distinguishes clean exit, configured failure codes, signals, operator stop, and
rapid crash loops. Backoff with jitter is common in distributed fleets; a maximum limits damage.
systemd provides cgroups, dependency ordering, socket activation, watchdogs, and structured
status that this educational script does not reproduce.
""",
    "verified-backup": """

## Reference: backup correctness and security

Backup scope should define included paths, filesystem boundaries, consistency point, metadata,
encryption, retention, and restore objectives. Copying a changing tree without snapshots can
capture mutually inconsistent files. Filesystem/LVM/application snapshots or coordinated quiesce
provide stronger consistency.

Tar stores names and metadata but formats differ in path length, numeric IDs, sparse files, ACLs,
and extended attributes. Extraction runs filesystem operations described by untrusted archive
members. Validate normalized member paths and link targets before creating anything, and avoid
privileged extraction.

A cryptographic checksum detects accidental change when the expected digest is trusted. It does
not authenticate an archive and cannot protect a checksum replaced by the same attacker. Signing
or authenticated storage addresses provenance.

Atomic rename publishes one completed file but archive and checksum are two artifacts; a manifest
or versioned directory can make multi-file publication coherent. Durability may require syncing
file data and the containing directory. Restore drills test permissions, tooling, documentation,
and operator assumptions that creation alone cannot validate.
""",
    "incident-bundle": """

## Reference: collection architecture

An incident collector should use a declared schema and independent collectors. Each collector
has a deadline, byte budget, status, source description, and deterministic destination. The
orchestrator records failures rather than hiding them and reserves space for the manifest even
when other budgets are exhausted.

Data minimization is the strongest privacy control. Process command lines can contain tokens;
environment files almost certainly can; network peers reveal relationships; hardware identifiers
enable tracking. Collect only fields tied to investigation questions. Redaction is a secondary
layer and should record which rules changed content.

Provenance includes UTC and monotonic timing where useful, kernel/tool versions, namespace and
cgroup context, collector version, status, truncation, byte count, and digest. A bundle from a
container does not describe the complete host. Unprivileged denial is evidence about collection
scope, not a reason to escalate automatically.

Archive creation must preserve owner-only permissions, reject unsafe names on later extraction,
and publish checksum/artifact coherently. Diagnostic scripts themselves consume CPU, memory, I/O,
and descriptors, so limits and sequential collection reduce observer impact.
""",
}


_TEST_SHELL_MODEL = r'''import pathlib, subprocess, sys
s=pathlib.Path(sys.argv[1])/"command_report.sh"
r=subprocess.run(["bash",str(s),"printf","sh","definitely_missing_journey_command"],capture_output=True,text=True)
assert r.returncode==1,r.stderr
rows=[line.split("\t") for line in r.stdout.splitlines()]
assert len(rows)==3 and rows[0][0]=="printf" and rows[0][1]=="builtin"
assert rows[1][1] in {"file","builtin"} and rows[2][1]=="missing" and rows[2][3]=="127"
assert subprocess.run(["bash",str(s)]).returncode==2
print("shell model tutorial tests passed")
'''

_TEST_QUOTING = r'''import os, pathlib, subprocess, sys
s=pathlib.Path(sys.argv[1])/"arglens.sh"
env={**os.environ,"JOURNEY_SAMPLE":""}
args=["","two words","*","-n","line\nbreak","quote'back\\slash"]
r=subprocess.run(["bash",str(s),*args,"--from-env","JOURNEY_SAMPLE"],capture_output=True,text=True,env=env)
assert r.returncode==0,r.stderr
lines=r.stdout.splitlines(); assert len(lines)==7
assert lines[0].split("\t")[1]=="0" and "two\\ words" in lines[1]
assert lines[-1].endswith("\tset")
missing=subprocess.run(["bash",str(s),"--from-env","JOURNEY_UNSET_X"],capture_output=True,text=True)
assert missing.stdout.rstrip().endswith("\tunset")
print("quoting tutorial tests passed")
'''

_TEST_BASH_PATHS = r'''import pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1])/"select_files.sh"
with tempfile.TemporaryDirectory() as td:
 r=pathlib.Path(td); (r/"a.txt").write_text("a"); (r/"space name.txt").write_text("b")
 (r/".hidden.txt").write_text("h"); (r/"dir.txt").mkdir(); (r/"other").write_text("o")
 out=subprocess.run(["bash",str(s),str(r),"*.txt"],capture_output=True)
 assert out.returncode==0,out.stderr
 assert out.stdout.split(b"\0")[:-1]==[b"a.txt",b"space name.txt"]
 hidden=subprocess.run(["bash",str(s),str(r),"*.txt","--include-hidden"],capture_output=True)
 assert b".hidden.txt\0" in hidden.stdout
 dirs=subprocess.run(["bash",str(s),str(r),"*.txt","--type","dir"],capture_output=True)
 assert dirs.stdout==b"dir.txt\0"
print("path tutorial tests passed")
'''

_TEST_BASH_STREAMS = r'''import hashlib, json, pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1])/"stream_summary.sh"
with tempfile.TemporaryDirectory() as td:
 out=pathlib.Path(td)/"copy"; data=b"a\nb without final newline"
 r=subprocess.run(["bash",str(s),"--copy",str(out)],input=data,capture_output=True)
 assert r.returncode==0,r.stderr
 value=json.loads(r.stdout); assert value["bytes"]==len(data) and value["lines"]==2
 assert value["sha256"]==hashlib.sha256(data).hexdigest() and out.read_bytes()==data
 empty=subprocess.run(["bash",str(s),"--copy",str(out)],input=b"",capture_output=True)
 assert json.loads(empty.stdout)["bytes"]==0 and out.read_bytes()==b""
print("stream tutorial tests passed")
'''

_TEST_BASH_STRUCTURE = r'''import pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1])/"manifest_tool.sh"
with tempfile.TemporaryDirectory() as td:
 m=pathlib.Path(td)/"manifest"
 def run(*a): return subprocess.run(["bash",str(s),*a],capture_output=True,text=True)
 assert run("add",str(m),"--name","alpha","--path","two words","--tag","b","--tag","a").returncode==0
 assert run("add",str(m),"--name","beta","--path","/tmp/b","--tag","b").returncode==0
 assert run("get",str(m),"--name","alpha").stdout=="alpha\ttwo words\ta,b\n"
 assert run("list",str(m),"--tag","a").stdout=="alpha\ttwo words\ta,b\n"
 assert run("remove",str(m),"--name","alpha").returncode==0
 assert run("get",str(m),"--name","alpha").returncode==3
print("structured script tutorial tests passed")
'''

_TEST_BASH_CONTROL = r'''import os, pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1])/"classify_paths.sh"
with tempfile.TemporaryDirectory() as td:
 r=pathlib.Path(td); f=r/"small file"; f.write_text("x"); d=r/"dir"; d.mkdir()
 link=r/"broken"; link.symlink_to("missing"); missing=r/"absent"
 out=subprocess.run(["bash",str(s),str(f),str(d),str(link),str(missing)],capture_output=True,text=True)
 assert out.returncode==1,out.stderr
 rows=[line.split("\t") for line in out.stdout.splitlines()]
 assert [row[1] for row in rows]==["regular","directory","symlink","missing"]
 assert rows[0][-1]=="small"
print("control flow tutorial tests passed")
'''

_TEST_BASH_TEXT = r'''import json, pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1])/"passwd_report.sh"
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td)/"passwd"
 p.write_text("root:x:0:0:root:/root:/bin/bash\nalice:x:1000:1000:A:/home/alice:/bin/bash\n"
              "svc:x:999:999:S:/srv:/usr/sbin/nologin\nother:x:1000:1001:O:/home/o:/bin/sh\nbad\n")
 r=subprocess.run(["bash",str(s),str(p)],capture_output=True,text=True)
 assert r.returncode==1 and "line 5" in r.stderr.lower()
 value=json.loads(r.stdout)
 assert value["total_accounts"]==4 and value["uid_zero"]==["root"]
 assert "1000" in {str(k) for k in value["duplicate_uids"]}
print("text tools tutorial tests passed")
'''

_TEST_BASH_ROBUST = r'''import pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1])/"atomic_transform.sh"
with tempfile.TemporaryDirectory() as td:
 r=pathlib.Path(td); source=r/"in"; output=r/"out"; source.write_text("hello\n"); output.write_text("old")
 ok=subprocess.run(["bash",str(s),"--input",str(source),"--output",str(output),"--","tr","a-z","A-Z"])
 assert ok.returncode==0 and output.read_text()=="HELLO\n"
 before=output.read_bytes()
 fail=subprocess.run(["bash",str(s),"--input",str(source),"--output",str(output),"--","bash","-c","cat; exit 9"])
 assert fail.returncode==9 and output.read_bytes()==before
 same=subprocess.run(["bash",str(s),"--input",str(source),"--output",str(source),"--","tr","a-z","A-Z"])
 assert same.returncode==0 and source.read_text()=="HELLO\n"
print("robust script tutorial tests passed")
'''


_TEST_FSMAP = r'''import os, pathlib, subprocess, sys, tempfile
w = pathlib.Path(sys.argv[1]); script = w / "fsmap.sh"
with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td); (root / "space name").write_text("x")
    os.link(root / "space name", root / "hard"); os.symlink("space name", root / "sym")
    (root / "empty").touch()
    result = subprocess.run(["bash", str(script), str(root)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("type\tmode\tuid\tgid\tinode\tlinks\tlogical_bytes\tallocated_bytes\tpath\n")
    assert "space name" in result.stdout and "symlink" in result.stdout
    rows = [line.split("\t") for line in result.stdout.splitlines()[1:]]
    inodes = [row[4] for row in rows if row[-1].endswith(("space name", "hard"))]
    assert len(inodes) == 2 and len(set(inodes)) == 1
print("filesystem map tests passed")
'''

_TEST_PERMISSIONS = r'''import os, pathlib, subprocess, sys, tempfile
w = pathlib.Path(sys.argv[1]); script = w / "permaudit.sh"
with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td); risky = root / ".env"; risky.write_text("SECRET=x")
    risky.chmod(0o644); shared = root / "shared"; shared.mkdir(); shared.chmod(0o777)
    result = subprocess.run(["bash", str(script), str(root)], capture_output=True, text=True)
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert ".env" in result.stdout and "shared" in result.stdout
    shared.chmod(0o1777); risky.chmod(0o600)
    clean = subprocess.run(["bash", str(script), str(root)], capture_output=True, text=True)
    assert clean.returncode == 0, clean.stdout + clean.stderr
print("permission audit tests passed")
'''

_TEST_PROCVIEW = r'''import os, pathlib, subprocess, sys, time
w = pathlib.Path(sys.argv[1]); script = w / "procview.sh"
child = subprocess.Popen(["sleep", "5"])
try:
    result = subprocess.run(["bash", str(script), str(child.pid)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    for key in ["pid", "ppid", "state", "threads", "uid.real", "uid.effective", "cmdline"]:
        assert key in values, key
    assert values["pid"] == str(child.pid) and "sleep" in values["cmdline"]
finally:
    child.terminate(); child.wait()
print("proc inspector tests passed")
'''

_TEST_RUNBOX = r'''import pathlib, subprocess, sys, tempfile, time
w = pathlib.Path(sys.argv[1]); script = w / "runbox.sh"
with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td); out = root/"out"; err = root/"err"
    result = subprocess.run(["bash", str(script), "--stdout", str(out), "--stderr", str(err), "--",
                             "bash", "-c", 'printf "%s" "$1"; printf err >&2; exit 7', "_", "a b"])
    assert result.returncode == 7 and out.read_text() == "a b" and err.read_text() == "err"
    started = time.monotonic()
    timed = subprocess.run(["bash", str(script), "--stdout", str(out), "--stderr", str(err),
                            "--timeout", "1", "--", "sleep", "10"])
    assert timed.returncode == 124 and time.monotonic() - started < 6
print("descriptor runner tests passed")
'''

_TEST_LOGSTATS = r'''import json, pathlib, subprocess, sys
w = pathlib.Path(sys.argv[1]); script = w / "logstats.sh"
data = "2026-01-01T00:00:00Z GET /a 200 10 100\n2026-01-01T00:00:01Z POST /b 503 30 20\n"
r = subprocess.run(["bash", str(script)], input=data, capture_output=True, text=True)
assert r.returncode == 0, r.stderr
value = json.loads(r.stdout)
assert value["total_requests"] == 2 and value["total_bytes"] == 120
assert value["status_classes"]["2xx"] == 1 and value["status_classes"]["5xx"] == 1
bad = subprocess.run(["bash", str(script)], input=data+"broken\n", capture_output=True, text=True)
assert bad.returncode == 1 and "broken" in bad.stderr and json.loads(bad.stdout)["total_requests"] == 2
print("stream analytics tests passed")
'''

_TEST_INVENTORY = r'''import json, pathlib, subprocess, sys
script = pathlib.Path(sys.argv[1]) / "sysinventory.sh"
r = subprocess.run(["bash", str(script)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
value = json.loads(r.stdout)
for key in ["kernel", "architecture", "uptime_seconds", "cpus", "memory", "interfaces"]:
    assert key in value, key
assert value["cpus"]["logical"] >= 1 and value["memory"]["total_bytes"] > 0
print("system inventory tests passed")
'''

_TEST_NETWORK = r'''import json, pathlib, subprocess, sys
script = pathlib.Path(sys.argv[1]) / "netreport.sh"
r = subprocess.run(["bash", str(script)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
value = json.loads(r.stdout)
for key in ["interfaces", "routes_ipv4", "tcp_listeners", "udp_sockets", "resolver", "namespace"]:
    assert key in value, key
assert any(item["name"] == "lo" for item in value["interfaces"])
assert all("mac" not in str(key).lower() for key in value for _ in [0])
print("network report tests passed")
'''

_TEST_MOUNTS = r'''import json, pathlib, subprocess, sys
script = pathlib.Path(sys.argv[1]) / "mountreport.sh"
tsv = subprocess.run(["bash", str(script)], capture_output=True, text=True)
assert tsv.returncode == 0, tsv.stderr
assert "mount_id\tparent_id\tmajor_minor\tfs_type" in tsv.stdout.splitlines()[0]
assert any(line.split("\t")[6] == "/" for line in tsv.stdout.splitlines()[1:])
j = subprocess.run(["bash", str(script), "--json"], capture_output=True, text=True)
assert j.returncode == 0 and isinstance(json.loads(j.stdout), list)
print("mount report tests passed")
'''

_TEST_LOGS = r'''import pathlib, subprocess, sys, tempfile
w = pathlib.Path(sys.argv[1]); script = w / "logtriage.sh"
with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td); source = root/"events.log"; rejects = root/"rejects.log"
    source.write_text('2026-01-01T00:00:02Z api error failed\n'
                      '{"timestamp":"2026-01-01T00:00:01Z","service":"db","severity":"warning","message":"slow"}\n'
                      'malformed\n')
    r = subprocess.run(["bash", str(script), "--since", "2026-01-01T00:00:00Z",
                        "--rejects", str(rejects), str(source)], capture_output=True, text=True)
    assert r.returncode == 1 and rejects.read_text() == "malformed\n"
    lines = r.stdout.splitlines(); assert len(lines) == 2 and "db" in lines[0] and "api" in lines[1]
print("log triage tests passed")
'''

_TEST_SUPERVISOR = r'''import os, pathlib, signal, subprocess, sys, tempfile, time
w = pathlib.Path(sys.argv[1]); script = w / "minisv.sh"
with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td); pidfile=root/"sv.pid"; log=root/"sv.log"; ready=root/"ready"
    child = root/"child.sh"
    child.write_text('#!/usr/bin/env bash\ntrap "exit 0" TERM\ntouch "$1"\nwhile :; do sleep 1; done\n')
    child.chmod(0o755)
    process = subprocess.Popen(["bash", str(script), "--pidfile", str(pidfile), "--log", str(log),
                                "--ready", str(ready), "--max-restarts", "0", "--", str(child), str(ready)])
    try:
        for _ in range(50):
            if ready.exists() and pidfile.exists(): break
            time.sleep(.1)
        assert ready.exists() and pidfile.exists()
        process.terminate(); process.wait(timeout=8)
        assert not pidfile.exists()
    finally:
        if process.poll() is None: process.kill(); process.wait()
print("service supervisor tests passed")
'''

_TEST_BACKUP = r'''import pathlib, subprocess, sys, tempfile
w = pathlib.Path(sys.argv[1]); script = w / "safe_backup.sh"
with tempfile.TemporaryDirectory() as td:
    root=pathlib.Path(td); source=root/"source"; source.mkdir()
    (source/"a.txt").write_text("alpha"); (source/"nested").mkdir(); (source/"nested"/"b").write_bytes(b"\0x")
    archive=root/"snapshot.tar.gz"
    create=subprocess.run(["bash",str(script),"create",str(source),str(archive)],capture_output=True,text=True)
    assert create.returncode==0,create.stderr
    assert archive.exists() and pathlib.Path(str(archive)+".sha256").exists()
    assert subprocess.run(["bash",str(script),"verify",str(archive)]).returncode==0
    restore=root/"restore"
    assert subprocess.run(["bash",str(script),"restore",str(archive),str(restore)]).returncode==0
    matches=list(restore.rglob("a.txt")); assert len(matches)==1 and matches[0].read_text()=="alpha"
    with archive.open("ab") as stream: stream.write(b"corrupt")
    assert subprocess.run(["bash",str(script),"verify",str(archive)]).returncode!=0
print("verified backup tests passed")
'''

_TEST_INCIDENT = r'''import hashlib, json, pathlib, subprocess, sys, tarfile, tempfile
w=pathlib.Path(sys.argv[1]); script=w/"incident_bundle.sh"
with tempfile.TemporaryDirectory() as td:
    root=pathlib.Path(td); logs=root/"logs"; logs.mkdir()
    (logs/"app.log").write_text("ok\napi_key=should_be_redacted\n")
    archive=root/"bundle.tar.gz"
    r=subprocess.run(["bash",str(script),"--output",str(archive),"--logs",str(logs),"--max-bytes","10485760"],
                     capture_output=True,text=True)
    assert r.returncode==0,r.stderr
    checksum=pathlib.Path(str(archive)+".sha256"); assert archive.exists() and checksum.exists()
    with tarfile.open(archive) as tar:
        names=tar.getnames(); assert any(name.endswith("manifest.json") for name in names)
        for member in tar.getmembers():
            assert not member.name.startswith("/") and ".." not in pathlib.PurePosixPath(member.name).parts
        log_members=[m for m in tar.getmembers() if m.name.endswith("app.log")]
        assert log_members and b"should_be_redacted" not in tar.extractfile(log_members[0]).read()
print("incident bundle tests passed")
'''
