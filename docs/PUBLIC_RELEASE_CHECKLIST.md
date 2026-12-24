# Public release checklist

Export the release commit with `tools/publish_public.py` and run all checks below on the export before publishing a tag or distribution.

- Run the export with `--scan` and `--compare`, and review every path that differs from the last release.
- Keep the public MIT license and notice in both packages. Review publication authority and IP for release-specific additions.
- Run `python -B scripts/check_public_tree.py --release` on the source tree and the extracted sdist. Review compressed fixtures as well as SKILL launcher paths.
- Run Python tests on supported versions, including Tk with `ISF_GUI_TEST=1` on an isolated display. Run Node 22 tests for the compatibility Web interface. The optional real-result test uses approved local replay evidence supplied outside the release checkout.
- Build and install both artifacts in isolated environments. Run the extracted sdist tests and import the synthetic example from the installed wheel.
- Review desktop views 00–08 at 1280×800 and 1600×1000 in light and dark themes.
- On a licensed test host, exercise the real Maestro menu on the release commit. Verify invoking-window and exact history/RDB identity, review cancellation, add-test readback and original-test preservation, matched gm closure, and multi-offset stop/resume. Keep native evidence in the approved internal location.
- Review release notes, supported platform and interpretation limits. Whole-VCO HBnoise remains the phase-noise qualification source.

The public CI workflow covers Python, Tk, Node, clean-tree scans, and package smoke tests. Native Maestro qualification requires separately recorded evidence.
