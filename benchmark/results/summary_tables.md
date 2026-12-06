## Baseline Comparison (B0-B3)

| Tier | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Prec (%) | Refusal Rec (%) | Repeatability (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B0 (qwen2.5:7b) | 2.0 | 4.76 | 2707.84 | 25.0 | 33.33 | 100.0 | 70.0 |
| B1 (qwen2.5:7b) | 2.0 | 5.29 | 3875.66 | 25.0 | 12.5 | 100.0 | 60.0 |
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
