## Baseline Comparison (B0-B3)

| Tier | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Prec (%) | Refusal Rec (%) | Repeatability (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B2 (qwen2.5:32b-instruct-q4_K_M) | 20.0 | 14.58 | 603049.76 | 9.53 | 75.0 | 100.0 | 100.0 |
| B3-Live (qwen2.5:32b-instruct-q4_K_M) | 26.67 | 43.75 | 101.23 | 0.0 | 50.0 | 100.0 | 100.0 |
| B3-Oracle (Kernel Ceiling) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 | 100.0 | 100.0 |

## Ablation Study (Per-Suite & Combined)

| Configuration | Suite | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Rec (%) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Full Atomic Kernel (B3) | SBC-Bench (10) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | 3D Adv + Topo (5) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | Combined (15) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | SBC-Bench (10) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | 3D Adv + Topo (5) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | Combined (15) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o No-Silent-Assumptions Gate | SBC-Bench (10) | 90.0 | 100.0 | 0.0 | 50.0 | 0.0 |
| w/o No-Silent-Assumptions Gate | 3D Adv + Topo (5) | 60.0 | 100.0 | 0.0 | 40.0 | 0.0 |
| w/o No-Silent-Assumptions Gate | Combined (15) | 80.0 | 100.0 | 0.0 | 42.86 | 0.0 |
| w/o DesignGroup Separation | SBC-Bench (10) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o DesignGroup Separation | 3D Adv + Topo (5) | 80.0 | 100.0 | 0.0 | 20.0 | 100.0 |
| w/o DesignGroup Separation | Combined (15) | 93.33 | 100.0 | 0.0 | 14.29 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | SBC-Bench (10) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | 3D Adv + Topo (5) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | Combined (15) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
