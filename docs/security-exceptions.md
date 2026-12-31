# Security Exceptions and Dependency Risk Register

**Project:** IncidentHub — FastAPI Incident Management Platform

Security exceptions are bounded risk-management decisions, not vulnerability
patches. Keep dependency scanning enabled; exceptions must be specific,
justified, reviewed, time-limited and removed when remediated.

## Exception register

| ID | Dependency | Severity | Status | Review / expiration |
| --- | --- | --- | --- | --- |
| CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9 | Pillow 13.0.0 | Moderate, CVSS 5.7 v4 | Temporary exception proposed / verify applied CI and approval | 2027-01-13 UTC |

## SEC-001: Pillow ImageMath integer arithmetic vulnerability

### Identification

- Detected by: pip-audit in GitHub Actions.
- Installed version identified in the report: Pillow 13.0.0.
- Advisory: [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).
- CVE: CVE-2026-137940.
- Reviewed advisory affected version range: Pillow through 13.0.0.
- Listed patched release: none as of the advisory check on 2026-12-31.
- First documented CI finding: 2026-12-30.
- Temporary exception review deadline: 2027-01-13 UTC.
- Owner / risk approver: Project maintainer — record approval and date before use.

### Risk and impact

The advisory describes an overflow in integer divide/modulo operations
in Pillow ImageMath. Under the affected conditions an application using
those operations on untrusted image values can crash, disrupting
availability. It is not being treated as a confidentiality disclosure
or an authorization bypass based on the cited advisory.

### Application applicability

IncidentHub uses Pillow for screenshot validation and image re-encoding.
The developer ran a tracked-source search for direct references to the
affected functionality:

```bash
git grep -n -E "ImageMath|_imagingmath|lambda_eval|unsafe_eval" -- src tests
```

Observed result: no matches in the tracked files searched.

The upload module also showed an allowlist of PNG, JPEG and WebP. This
is supporting evidence, **not proof that the vulnerable functionality
is unreachable**. A textual search does not prove transitive behavior,
and an allowlist alone does not prove that actual formats are validated
before pixel decoding.

### Required mitigation verification

- [x] Direct ImageMath references search returned no matches.
- [x] Screenshot allowlist includes PNG, JPEG and WebP.
- [ ] Review the actual upload validation and image-decoding path.
- [ ] Confirm unsupported actual formats, including TIFF renamed to PNG,
  are rejected before full pixel decoding.
- [ ] Confirm file-size, pixel-count and content-type safeguards.
- [ ] Confirm no user-controlled image arithmetic or dynamic evaluation.
- [ ] Run authenticated upload regression tests and review dependencies.
- [ ] Record project maintainer's explicit risk approval.
- [ ] Verify the actual CI workflow contains the intended time limit.

If these checks do not support the exception, keep the strict audit
gate failing until remediation or remove the exposed functionality.

### Temporary CI exception (conditional on approval)

Use a CVE-specific, automatically expiring exception only after mitigation
verification. The existing workflow is .github/workflows/ci.yaml.

```yaml
- name: Audit Python dependencies
  shell: bash
  # Temporary exception; see docs/security-exceptions.md.
  # Strict audit resumes on 2027-01-13 UTC.
  run: |
    if [[ "$(date -u +%F)" < "2027-01-13" ]]; then
      python -m pip_audit --ignore-vuln CVE-2026-137940
    else
      python -m pip_audit
    fi
```

Preserve the workflow's existing indentation when inserting this step.
This excludes only the specified advisory during the approved interval.
Other known vulnerabilities continue to fail the audit. Never use
continue-on-error or a blanket shell success override for dependency
security checks. Do not extend the deadline automatically.

Local strict check:

```bash
python -m pip_audit
```

Approved temporary check, only while the exception is justified and active:

```bash
python -m pip_audit --ignore-vuln CVE-2026-137940
```

### Remediation plan

1. Review the advisory and available Pillow releases regularly and before
   each release. The advisory state can change.
2. Confirm a patched version is actually published and applicable.
3. Update the dependency specification and install the reviewed version.
4. Run upload, image validation, API, browser and Docker regression checks.
5. Restore the strict pip-audit step and verify it passes.
6. Mark the exception resolved with date, fixed dependency, commit SHA
   and a link to CI evidence.

Do not downgrade to another affected version as a supposed fix.

### Approval and change log

| Date | Event | Evidence / owner |
| --- | --- | --- |
| 2026-12-30 | Finding detected in CI; temporary CI change prepared | Developer audit output |
| 2026-12-31 | Advisory reviewed; no patched release listed | GitHub advisory |
| Pending | Mitigation review, formal approval and actual CI validation | Project maintainer |
| Pending | Patched dependency installed and exception removed | Release evidence |

## Standard process for new vulnerabilities

1. Record package, version, advisory ID, severity and fix availability.
2. Determine reachable application functionality and actual threat model.
3. Prefer an upgrade or removal of affected functionality.
4. If temporary acceptance is justified, document compensating controls,
   consequences, an owner, approval, expiration and removal conditions.
5. Preserve scanning and fail all findings outside approved exceptions.
6. Verify remediation and close the entry when a fix is available.

## Related operational security controls

Use private buckets and least-privilege IAM, separate application secrets,
restricted service ports and protected environment files. Do not store
secrets, raw request tokens, sensitive logs or production data in Git.
Treat any accidentally disclosed credential as exposed; coordinate rotation
with affected services, and review audit logs where appropriate. Do not
record secret values in this document.

## References

- [GitHub Advisory: Pillow CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- [pip-audit: ignoring individual vulnerability reports](https://github.com/pypa/pip-audit#troubleshooting)
- [AWS operations and troubleshooting](aws-operations.md)
