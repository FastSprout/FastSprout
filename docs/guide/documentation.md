# Documentation publishing

GitLab Pages hosts the guides, examples, and API reference at
[fastsprout.dev](https://fastsprout.dev/).

The `docs` stage publishes on pushes to `development` or `main` and on release
tags. CI verifies changes before they enter `development`. It skips repeat
verification on those refs and on promotion from `development` to `main`.
Release tags also publish packages.

The Pages build reads the Python source for API signatures and snippets,
uses committed example output, and packages the Modular download. Readers
can use those files without cloning the repository.
The GitHub Actions `Docs` workflow builds documentation for pull requests
targeting `development`, or when started manually, and retains the rendered
site as a workflow artifact named `documentation`.

Material's `privacy` plugin downloads the three GitLab CI badges at build time
so the published site can serve them directly. If GitLab is unavailable during
the build, the site uses the original badge URLs. The version, Python, and
license badges use metadata from the build.

Build the complete versioned site from the repository root:

```bash
uv run --locked --all-extras --all-groups python scripts/build_docs.py \
  --dev-ref HEAD --output public
```

Omit `--dev-ref HEAD` to include uncommitted changes in the development
version. Open `public/index.html` to choose a release or the development
version. To serve the build locally:

```bash
python -m http.server --directory public
```

Use a new output directory for each build. Historical releases retain their
own documentation; changes to current guides appear in the development
version until the next release.
