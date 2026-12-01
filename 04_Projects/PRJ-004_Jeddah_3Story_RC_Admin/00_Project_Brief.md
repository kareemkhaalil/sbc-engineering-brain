# PRJ-004: 3-Story Reinforced Concrete Administrative Office Building (Jeddah, KSA)

## 1. Project Identity & Administrative Context
- **Project ID**: `PRJ-004_Jeddah_3Story_RC_Admin`
- **Project Name**: 3-Story Reinforced Concrete Administrative Building (12x10m - 360 m² Gross Area)
- **Location**: Jeddah Northern Corniche / Obhur District, Western Province, Kingdom of Saudi Arabia.
- **Client / Occupancy**: Regional Branch Administrative Office (Business / Corporate Class B Occupancy).
- **Primary Design Code**: **Saudi Building Code (SBC 304 - Concrete Structures & SBC 301 - Loads, 2024 Edition)**.
- **Secondary Reference**: ACI 318-19 (Building Code Requirements for Structural Concrete).
- **Engineering Engine**: SBC Engineering Brain v2.0 (Multi-Story 3D Topology & RC Design Core).

---

## 2. Geometric Architecture & Framing Topology
- **Building Footprint**: $12.00\text{ m} \times 10.00\text{ m} = 120.0\text{ m}^2$ per floor.
- **Number of Stories**: 3 Above-Ground Floors (Ground Floor, First Floor, Roof).
- **Total Gross Built-Up Area (BUA)**: $3 \times 120.0 = 360.0\text{ m}^2$.
- **Story Heights**:
  * Ground Story: $+3.50\text{ m}$ elevation.
  * First Story: $+7.00\text{ m}$ elevation.
  * Roof Level: $+10.50\text{ m}$ elevation.
  * Total Building Height ($H_n$): $10.50\text{ m}$.
- **Structural Bay Grid**:
  * X-Direction (12.0m): 3 Equal Spans of $4.00\text{ m}$ (Grids 1, 2, 3, 4).
  * Y-Direction (10.0m): 2 Equal Spans of $5.00\text{ m}$ (Grids A, B, C).
  * Total Columns: 12 Columns per floor $\times$ 3 floors = **36 RC Column Elements**.
  * Total Beams: 17 Beams per floor $\times$ 3 floors = **51 RC Beam Elements** (300x600 mm).
  * Floor System: Two-Way Cast-in-Place Solid Slab ($h_s = 160\text{ mm}$).

---

## 3. Materials Specification (SBC 304 & Coastal Durability LL-001)
- **Concrete Grade**: C35 High-Performance Concrete.
  * Specified Cylinder Compressive Strength: $f'_c = 35.0\text{ MPa}$ ($f_{cu} \approx 45\text{ MPa}$).
  * Cement Type: ASTM C150 Type V (Sulfate Resisting Portland Cement - SRC) for substructure; Type I with Microsilica (SF) for superstructure.
  * Modulus of Elasticity: $E_c = 4700 \sqrt{f'_c} = 27,805\text{ MPa}$.
- **Steel Reinforcement**:
  * High-Strength Deformed Rebar: ASTM A615 Grade 60 / SASO ($f_y = 420.0\text{ MPa}$).
  * Stirrups & Ties: Grade 60 ($f_{yt} = 420.0\text{ MPa}$).
- **Cracked Section Modifiers (SBC 304 Table 6.6.3.1.1(a))**:
  * Beams: $0.35 I_g$
  * Columns: $0.70 I_g$
  * Flat/Solid Slabs: $0.25 I_g$

---

## 4. Design Gravity & Environmental Loads (SBC 301)
1. **Floor Gravity Loads (Levels 1 & 2 - Administrative Office)**:
   * Reinforced Slab Self-Weight (160mm): $0.16 \times 25.0 = 4.00\text{ kN/m}^2$.
   * Superimposed Dead Load (Floor tiling, mortar bed, MEP ducts, ceiling, drywall partitions): $1.50\text{ kN/m}^2$.
   * **Total Floor Dead Load ($D$)**: $5.50\text{ kN/m}^2$.
   * **Floor Live Load ($L$)**: $2.50\text{ kN/m}^2$ (SBC 301 Table 4.3-1 Office Occupancy).
2. **Roof Gravity Loads (Level 3 - Flat Roof)**:
   * Reinforced Slab Self-Weight (160mm): $4.00\text{ kN/m}^2$.
   * Superimposed Dead Load (Lightweight foam concrete slope screed, thermal insulation, waterproofing membrane): $1.00\text{ kN/m}^2$.
   * **Total Roof Dead Load ($D_{roof}$)**: $5.00\text{ kN/m}^2$.
   * **Roof Live Load ($L_r$)**: $1.00\text{ kN/m}^2$ (SBC 301 Table 4.3-1 Flat Maintenance Roof).
3. **Wind Loading (Jeddah Marine Zone - SBC 301 Chapter 6)**:
   * Basic Wind Speed: $V = 45.0\text{ m/s}$ ($162\text{ km/h}$).
   * Exposure Category: C (Open Coastal Terrain).
   * Directionality Factor: $K_d = 0.85$.
   * Velocity Pressure at Top ($10.5\text{ m}$): $q_z = 0.98\text{ kPa}$.
4. **Seismic Loading (Equivalent Lateral Force ELF - SBC 301 Chapter 10)**:
   * Location: Jeddah ($S_s = 0.15\text{g}$, $S_1 = 0.05\text{g}$, Site Class D).
   * Design Spectral Parameters: $S_{DS} = 0.160\text{g}$, $S_{D1} = 0.080\text{g}$.
   * Seismic Force Resisting System: Intermediate Reinforced Concrete Moment Frame (IMRF, $R = 5.0, \Omega_0 = 3.0, C_d = 4.5$).
   * Seismic Response Coefficient: $C_s = 0.032$.
   * Base Shear: $V = C_s W = 76.8\text{ kN}$.

---

## 5. Geotechnical & Foundation System (SBC 303 & LL-003)
- **Soil Bearing Capacity**: $q_{all} = 150.0\text{ kPa}$ (SBC 303 Table 4.1 Class 4 / Marine Sandy Gravel).
- **Foundation System**: Isolated Footings with Continuous Rigid Tie Beams ($B_f \times L_f \times H_f = 2.0\text{m} \times 2.0\text{m} \times 0.50\text{m}$).
- **Ground Water Table**: High GWT at $-1.20\text{ m}$ below natural ground (Marine Reclaimed Soil per LL-003).
