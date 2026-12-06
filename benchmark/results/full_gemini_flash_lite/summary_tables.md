## Baseline Comparison (B0-B3)

| Tier | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Prec (%) | Refusal Rec (%) | Repeatability (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B0 (gemini-3.5-flash-lite) | 10.77 | 28.35 | 20.24 | 29.41 | 87.5 | 100.0 | 100.0 |
| B1 (gemini-3.5-flash-lite) | 13.85 | 26.8 | 28.1 | 23.53 | 87.5 | 100.0 | 100.0 |
| B2 (gemini-3.5-flash-lite) | 16.92 | 67.01 | 653.95 | 11.76 | 100.0 | 42.86 | 100.0 |
| B3-Live (gemini-3.5-flash-lite) | 23.08 | 57.22 | 16.27 | 23.53 | 40.0 | 85.71 | 100.0 |
| B3-Oracle (Kernel Ceiling) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 | 100.0 | 100.0 |

## Ablation Study (Per-Suite & Combined)

| Configuration | Suite | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Rec (%) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Full Atomic Kernel (B3) | SBC-Bench (50) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | 3D Adv + Topo (15) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | Combined (65) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | SBC-Bench (50) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | 3D Adv + Topo (15) | 73.33 | 100.0 | 0.0 | 23.08 | 50.0 |
| w/o Topology & Mechanism Validators | Combined (65) | 93.85 | 100.0 | 0.0 | 17.65 | 57.14 |
| w/o No-Silent-Assumptions Gate | SBC-Bench (50) | 98.0 | 100.0 | 0.0 | 25.0 | 0.0 |
| w/o No-Silent-Assumptions Gate | 3D Adv + Topo (15) | 80.0 | 100.0 | 0.0 | 23.08 | 50.0 |
| w/o No-Silent-Assumptions Gate | Combined (65) | 93.85 | 100.0 | 0.0 | 23.53 | 42.86 |
| w/o DesignGroup Separation | SBC-Bench (50) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o DesignGroup Separation | 3D Adv + Topo (15) | 93.33 | 100.0 | 0.0 | 7.69 | 100.0 |
| w/o DesignGroup Separation | Combined (65) | 98.46 | 100.0 | 0.0 | 5.88 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | SBC-Bench (50) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | 3D Adv + Topo (15) | 93.33 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | Combined (65) | 98.46 | 100.0 | 0.0 | 0.0 | 100.0 |
