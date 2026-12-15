## Baseline Comparison (B0-B3)

| Tier | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Prec (%) | Refusal Rec (%) | Repeatability (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B3-Oracle (Kernel Ceiling) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 | 100.0 | 100.0 |

## Ablation Study (Per-Suite & Combined)

| Configuration | Suite | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Rec (%) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Full Atomic Kernel (B3) | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | 3D Adv + Topo (15) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | Combined (65) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | 3D Adv + Topo (15) | 73.33 | 100.0 | 0.0 | 15.38 | 50.0 |
| w/o Topology & Mechanism Validators | Combined (65) | 93.85 | 100.0 | 0.01 | 11.76 | 57.14 |
| w/o No-Silent-Assumptions Gate | SBC-Bench (50) | 98.0 | 100.0 | 0.01 | 25.0 | 0.0 |
| w/o No-Silent-Assumptions Gate | 3D Adv + Topo (15) | 80.0 | 100.0 | 0.0 | 23.08 | 50.0 |
| w/o No-Silent-Assumptions Gate | Combined (65) | 93.85 | 100.0 | 0.01 | 23.53 | 42.86 |
| w/o DesignGroup Separation | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| w/o DesignGroup Separation | 3D Adv + Topo (15) | 93.33 | 100.0 | 0.0 | 7.69 | 100.0 |
| w/o DesignGroup Separation | Combined (65) | 98.46 | 100.0 | 0.01 | 5.88 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | 3D Adv + Topo (15) | 93.33 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | Combined (65) | 98.46 | 100.0 | 0.01 | 0.0 | 100.0 |
