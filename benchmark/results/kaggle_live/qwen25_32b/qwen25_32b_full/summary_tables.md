## Baseline Comparison (B0-B3)

| Tier | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Prec (%) | Refusal Rec (%) | Repeatability (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B0 (qwen2.5:32b-instruct-q4_K_M) | 6.15 | 11.86 | 113.52 | 17.65 | 66.67 | 57.14 | 100.0 |
| B1 (qwen2.5:32b-instruct-q4_K_M) | 7.69 | 13.4 | 213.11 | 17.65 | 71.43 | 71.43 | 100.0 |
| B2 (qwen2.5:32b-instruct-q4_K_M) | 4.62 | 9.79 | 324498951.44 | 11.76 | 75.0 | 42.86 | 100.0 |
| B3-Live (qwen2.5:32b-instruct-q4_K_M) | 20.0 | 42.27 | 312.14 | 5.88 | 33.33 | 100.0 | 100.0 |
| B3-Oracle (Kernel Ceiling) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 | 100.0 | 100.0 |

## Ablation Study (Per-Suite & Combined)

| Configuration | Suite | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Rec (%) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Full Atomic Kernel (B3) | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | 3D Adv + Topo (15) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | Combined (65) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | 3D Adv + Topo (15) | 73.33 | 100.0 | 0.0 | 23.08 | 50.0 |
| w/o Topology & Mechanism Validators | Combined (65) | 93.85 | 100.0 | 0.01 | 17.65 | 57.14 |
| w/o No-Silent-Assumptions Gate | SBC-Bench (50) | 98.0 | 100.0 | 0.01 | 25.0 | 0.0 |
| w/o No-Silent-Assumptions Gate | 3D Adv + Topo (15) | 80.0 | 100.0 | 0.0 | 23.08 | 50.0 |
| w/o No-Silent-Assumptions Gate | Combined (65) | 93.85 | 100.0 | 0.01 | 23.53 | 42.86 |
| w/o DesignGroup Separation | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| w/o DesignGroup Separation | 3D Adv + Topo (15) | 93.33 | 100.0 | 0.0 | 7.69 | 100.0 |
| w/o DesignGroup Separation | Combined (65) | 98.46 | 100.0 | 0.01 | 5.88 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | SBC-Bench (50) | 100.0 | 100.0 | 0.01 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | 3D Adv + Topo (15) | 93.33 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | Combined (65) | 98.46 | 100.0 | 0.01 | 0.0 | 100.0 |
