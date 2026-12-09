# The Rust job

The `rust` job of `ci.yml` runs `cargo fmt`, `clippy` and the tests. Some crates (`ring`, `aws-lc-sys`)
build C code, and the self-hosted runner has no C compiler. So the checks run in the `rust:1` image with
`docker run`, on both runner kinds.

- Not `docker build`: a build cannot keep a folder between runs that Docker's build cache trim leaves
  alone, and that trim deleted the whole cache after every job.
- The checkout goes in read-only and is copied inside the container, so the container (root) never writes
  into the runner's checkout. The copy is from the repository root, because a setup test reads the
  template's `agents.yaml`.
- The job's last step removes this job's container, and nothing else. A cancelled job can leave it
  running.

## Memory

The container has a hard limit of 6 GB, with no extra swap (`--memory` and `--memory-swap` are equal).
When a build needs more, Linux stops a program inside the container, and the job fails. Without the limit,
Linux stops the biggest program on the machine, and on the self-hosted runner that can be a production
program. GitHub's runner for a private repository has 8 GB, so the same limit fits there too.

The build makes no debug info (`CARGO_PROFILE_DEV_DEBUG=0`, `CARGO_PROFILE_TEST_DEBUG=0`). Debug info makes
the linker use much more memory, and CI does not need it. Cargo builds with two jobs (`-j 2`), for the same
reason.

## The build cache

The job keeps one build cache in one named Docker volume, `hub-rust-ci-cache`, so a run does not build
every dependency from zero. Every branch and pull request shares it. It is the only thing the job leaves
on the self-hosted runner. The job never touches any other image, container or volume. A GitHub machine
is new for each job, so there the volume starts empty and the job builds every dependency.

- The volume holds the cargo registry and git files, and one target folder per `Cargo.lock`, Rust version
  and debug setting (the `-nodebug` end of the folder name). Builds with and without debug info never mix
  in one folder.
- `flock` on `/cache/.lock` makes a second run wait, so two runs never write the volume together.
- Before cargo runs, a volume over 20 GB is emptied. Cargo never deletes old build files, so old target
  folders stay until then.
- `CARGO_INCREMENTAL=0` keeps the incremental files out of the cache: they are large and CI does not reuse
  them.
