# VCO ISF Explorer 1.3.1

A compatibility and fix release.

- **Works with VCO Design Studio 1.3.8.** That version moved its modules into folders by layer, and the generated Design
  Lab entry and the optimizer of ISF Explorer 1.3.0 could not import them. Older Design Studio versions keep working.
- Selected points of a corner whose own variables hold several values are matched to the Maestro results. Needs VCO TB
  Generator 1.2.0 or later; 1.5.10 is the current release.
- `metrics compare` reads single-offset result files, whose harmonic table is stored as text.
- Personal settings can live in a separate folder. See [personal settings](docs/OVERLAY.md).
- New scripts check portability and the release tree. See [CHANGELOG](CHANGELOG.md).

Results and file formats are the same as in 1.3.0. This release was checked with the test suite; native Cadence runs were
not repeated.
