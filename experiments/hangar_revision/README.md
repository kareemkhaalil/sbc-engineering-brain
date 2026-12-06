# Hangar revision pilot

Run from the checkout that contains this experiment. Use an absolute path for the original checkout containing the Riyadh architectural DXF. Set the variables to your engineering Python and OpenSees Python executables. The output should be a new directory on each end-to-end run.

~~~powershell
& $engineeringPython -X utf8 experiments/hangar_revision/generate.py --input-root $originalCheckout --output $newPilotOutput --opensees $openSeesPython --jobs 3 --compare
~~~

## What the experiment generates

- From each original project, build an unmodified baseline and three independent input revisions. The purlin-family switch is a supported way to request a real change in section. The material scenario changes concrete grade and strength together. The wind scenario raises speed 10% in both unit fields.
- Each engine run has its own input and empty output directory. Save checksums, versions, evidence and logs. The Riyadh source is the existing architectural DXF. Dammam uses its geometry graph as supplied.
- Each revised project produces four comparison bundles. A working control, one file from the earlier revision, one changed value in a current file, or missing OpenSees evidence. The stale wind evidence uses the earlier solver report with its original lineage.
- Run the original QA checks on each bundle, then add direct presence and value comparisons, then add file provenance. Structural optimizations and solver comparisons are recorded independently and cannot be inferred from the bundle result.
- The original source-output mismatches are kept in full. Where a nominally clean fixture needed a known material label corrected, the revision stores both hashes and the fixture describes the correction. The fixture cost estimates do not have updated material prices. This experiment does not estimate savings.

Use the generated CSV, detailed JSON and Arabic report to interpret results. Cases are synthetic and clustered within two projects. A repeated result demonstrates the scripted experiment's reproducibility for these bundles.
