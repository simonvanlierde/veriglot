# Developing veriglot

How to set up the project, run its checks and look after it. [The README](README.md) is for the people who use it.

## Set up

You need [uv](https://docs.astral.sh/uv/) 0.13.9 or later and [just](https://just.systems).

```sh
uv sync
uv tool install prek==0.5.7   # once per machine, the version CI uses
prek install     # git hooks
```

## Check

```sh
just check       # lint, types and tests for every stack here
just fmt         # apply each stack's fixes and formatting
just hooks       # run commit hooks on all files (some hooks rewrite files)
```

`just` lists every local task. CI workflows in [.github/workflows/](.github/workflows/) run additional checks beyond `just check`.

## Maintainer tasks

Run `just repo-settings` once after pushing to protect `main` and `v*` tags.

Run `just release X.Y.Z` to cut a release. [Publishing](https://github.com/simonvanlierde/project-templates/blob/main/docs/setup.md#publishing) has the steps and the one-time setup.
