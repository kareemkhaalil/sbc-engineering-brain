## Baseline Comparison (B0-B3)

| Tier | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Prec (%) | Refusal Rec (%) | Repeatability (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| B2 (gemini-3.5-flash-lite) | 20.0 | 50.0 | 20.84 | 50.0 | 100.0 | 0.0 | 100.0 |
| B3-Live (gemini-3.5-flash-lite) | 60.0 | 75.0 | 4.04 | 50.0 | 100.0 | 100.0 | 100.0 |
| B3-Oracle (Kernel Ceiling) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 | 100.0 | 100.0 |

## Ablation Study (Per-Suite & Combined)

| Configuration | Suite | Full-Case Pass (%) | Numeric Acc (%) | MRE (%) | False PASS Unsafe (%) | Refusal Rec (%) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Full Atomic Kernel (B3) | SBC-Bench (4) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | 3D Adv + Topo (1) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Full Atomic Kernel (B3) | Combined (5) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | SBC-Bench (4) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | 3D Adv + Topo (1) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o Topology & Mechanism Validators | Combined (5) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o No-Silent-Assumptions Gate | SBC-Bench (4) | 75.0 | 100.0 | 0.0 | 100.0 | 0.0 |
| w/o No-Silent-Assumptions Gate | 3D Adv + Topo (1) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o No-Silent-Assumptions Gate | Combined (5) | 80.0 | 100.0 | 0.0 | 50.0 | 0.0 |
| w/o DesignGroup Separation | SBC-Bench (4) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o DesignGroup Separation | 3D Adv + Topo (1) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| w/o DesignGroup Separation | Combined (5) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | SBC-Bench (4) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | 3D Adv + Topo (1) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
| Single Solver Only (no Dual-Solver parity gate) | Combined (5) | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 |
