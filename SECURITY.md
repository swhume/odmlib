# Security Policy

## Reporting a vulnerability

Please report security vulnerabilities **privately**, through GitHub's private vulnerability
reporting:

**<https://github.com/swhume/odmlib/security/advisories/new>**

You can also use the **Report a vulnerability** button on the repository's
[Security tab](https://github.com/swhume/odmlib/security). Only you and the maintainers can see
the report. Please do **not** report a suspected vulnerability in a public issue, pull request
or discussion.

A useful report includes:

- the odmlib version (`python -c "import odmlib; print(odmlib.__version__)"`) and the Python
  version;
- a minimal document or code snippet that reproduces the problem;
- what an attacker could achieve, as far as you know (for example, denial of service from a
  crafted document).

## What to expect

- **Acknowledgement within 7 days** of your report.
- An assessment, and a plan for a fix or advisory, once the report has been triaged.
  Vulnerabilities of medium severity or higher are fixed, or mitigated and disclosed, within
  60 days of the report.
- Credit in the advisory and the changelog, unless you would rather stay anonymous.

## Supported versions

Security fixes are made in the **latest minor release line** only: currently 0.2.x, and 0.3.x
once 0.3.0 is released. Upgrade to the latest release to receive them.

## Disclosure process

1. The report is confirmed and assessed in a private GitHub security advisory.
2. The fix is developed privately and released as a new version.
3. The advisory is published, with a CVE ID requested through GitHub, and the fix is listed
   under **Security** in [CHANGELOG.md](CHANGELOG.md) with that CVE ID.

## Security model

odmlib reads and writes ODM-family XML and JSON documents. If you process documents you do not
control, keep the following in mind.

- **DTDs are rejected.** When odmlib reads XML from a file path or a string, it rejects any
  document that contains a `<!DOCTYPE>` declaration before parsing it, raising
  `OdmlibParsingError`. The supported standards never need a DTD, and DTDs are how
  entity-expansion ("billion laughs") attacks work. The check is skipped when an open file
  object is passed instead of a path, and `ODMSchemaValidator.validate_file()` does not run it,
  so pass a path or a string for untrusted input. Python's XML parser (expat 2.4.1 and later)
  also limits entity expansion, and it does not resolve external entities.
- **No network access.** odmlib makes no network requests, and the XSD schemas it validates
  against are bundled with the package. If you supply your own schema (`xsd_file=`) that
  imports a remote schema, or pass a URL to `validate_file()`, the xmlschema library may fetch
  it.
- **Model packages are imported by name.** The loaders' `model_package` argument (and
  `local_model=True`) imports a Python module by that name, which runs its code. Never build
  these arguments from untrusted input.
- **No size limits.** odmlib does not limit the size of a document, or the decompressed size of
  a compressed Dataset-JSON file read with `DatasetJSON.read_dsjc()`. Check the size of
  untrusted input before loading it.

## Verifying a release

Every odmlib release on PyPI since 0.2.0rc1 is built and uploaded by GitHub Actions through
[PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/). Each wheel and sdist has a
Sigstore-signed [PEP 740](https://peps.python.org/pep-0740/) attestation that records who
published it:

| | |
|---|---|
| Repository | `swhume/odmlib` |
| Workflow | `.github/workflows/publish.yml` |
| Environment | `pypi` |

PyPI shows this provenance on each file's details page, under
<https://pypi.org/project/odmlib/#files>. To check a file yourself, use
[pypi-attestations](https://pypi.org/project/pypi-attestations/), giving the name of the file
you install:

```bash
pip install pypi-attestations
pypi-attestations verify pypi --repository https://github.com/swhume/odmlib \
    pypi:odmlib-0.2.1-py3-none-any.whl
# OK: odmlib-0.2.1-py3-none-any.whl
```

A file published from any other repository fails with `Verification failed`. Releases before
0.2.0rc1 (the 0.1.x line) have no attestations.
