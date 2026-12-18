# EU PPWR Art. 24 Empty-Space Audit CLI (`<= 50%` Legal Ceiling)

Zero-dependency Python 3.9+ CLI for auditing European e-commerce, grouped, and transport packaging against **Regulation (EU) 2025/40 (PPWR) Article 24(1) & 24(3)** — the **maximum 50% empty-space ratio** rule where bubble wrap, air pillows, kraft paper, and loose void fill count **strictly as empty space**.

Calls the live zero-auth deterministic pure-Rust [PackOpt MCP](https://github.com/bittee/packopt-mcp) solver (`https://packopt.xyz/mcp`, tool `audit_ppwr_compliance`) for 3D cartonization & K-box FEFCO fleet optimization, and includes an **offline exact-integer CI gate** with zero floating-point rounding drift at the `50.0%` boundary.

> **Interactive EU PPWR Calculator (no login):** https://packopt.xyz/calculators/eu-ppwr  
> **Free 100-Order CSV Box-Fleet Audit:** https://packopt.xyz/carton-audit  
> **Self-Hosted Pure-Rust OEM Source / Enterprise Spec:** https://packopt.xyz/acquire

---

## Why Exact Integer Math Matters for PPWR Art. 24(3)

Under **Regulation (EU) 2025/40 Article 24(3)**, filling materials (paper cuttings, air cushions, bubble wraps, sponge fillers, foam fillers, wood wool, polystyrene or styrofoam chips) are treated as **empty space**, not product volume:

$$\text{Empty-Space Ratio} = 1 - \frac{\sum V_{\text{product, inner}}}{V_{\text{carton, inner}}} \le 50\%$$

Rounding floats to 1 decimal place (`50.04% -> 50.0%`) can silently pass non-compliant parcels. Both PackOpt's Rust core and this CLI's offline gate enforce the exact integer millimeter invariant:

```text
2 * sum(item_l_mm * item_w_mm * item_h_mm * qty) >= box_inner_l_mm * box_inner_w_mm * box_inner_h_mm
```

---

## Quick Start (1-Line `uvx` / `pip` or Clone — Zero Dependencies)

```bash
# Run immediately via uvx (no clone required)
uvx --from git+https://github.com/bittee/eu-ppwr-art24-empty-space-audit.git packopt-ppwr --demo-single

# Or install globally with pip
pip install git+https://github.com/bittee/eu-ppwr-art24-empty-space-audit.git
packopt-ppwr --offline-gate --box 350x250x180 --items 180x120x90x2,120x80x70x1
```

Or clone to run with the bundled 15-order EU CSV:

```bash
git clone https://github.com/bittee/eu-ppwr-art24-empty-space-audit.git
cd eu-ppwr-art24-empty-space-audit

# 1. Audit the included 15-order EU DTC dataset (live 3D solver + K=2..7 FEFCO fleet curve)
python3 audit_ppwr.py sample_eu_orders.csv --monthly-orders 5000

# 2. Audit a single order comparing an oversized EU carton vs right-sized 3D carton
python3 audit_ppwr.py --demo-single

# 3. Offline exact-integer CI/CD gate (returns exit code 0 on PASS, 1 on FAIL)
python3 audit_ppwr.py --check-box 300x220x150 --item 235x140x90:2
python3 audit_ppwr.py --check-box 400x300x200 --item 235x140x90:2
```

---

## Verified Output (`sample_eu_orders.csv`, 5,000 EU orders/mo)

```text
EU PPWR Art. 24(3) Fleet Empty-Space Audit (via PackOpt Pure-Rust Engine)
==============================================================================
Dataset          : sample_eu_orders.csv (15 orders, scaled to 5,000 orders/mo)
Regulation       : EU PPWR Art. 24(3) (<=50% empty-space ratio per parcel, raw product volume)
Baseline fleet   : 65.5% avg void | 12/15 non-compliant (20.0% pass)
Right-sized fleet: 42.8% avg void | 4/15 non-compliant (73.3% pass)
Violations cut   : 8 orders eliminated | Recommended K = 6 boxes

 K | Avg Void | PPWR Pass | Violations |   Annualized Net | EU FEFCO Stock Fleet
----------------------------------------------------------------------------------------------------------
 2 |    59.4% |     33.3% |   10/15    |   +EUR 33,840.00 | EU-280190200, EU-350250150
 3 |    52.3% |     53.3% |    7/15    |   +EUR 66,520.00 | EU-280190200, EU-300200120, EU-350250150
 4 |    49.7% |     60.0% |    6/15    |   +EUR 83,880.00 | EU-POLY-300220, EU-280190200, EU-300200120, EU-350250150
 5 |    48.3% |     60.0% |    6/15    |   +EUR 92,760.00 | EU-POLY-300220, EU-280190200, EU-300200120, EU-350250072, EU-350250150
 6 |    44.3% |     66.7% |    5/15    |  +EUR 100,160.00 | EU-POLY-300220, EU-POLY-380280, EU-280190200, EU-300200120, EU-350250072, EU-350250150
 7 |    42.8% |     73.3% |    4/15    |  +EUR 101,360.00 | EU-POLY-300220, EU-POLY-380280, EU-200150100, EU-280190200, EU-300200120, EU-350250072, EU-350250150
```

### Single-Order Audit (`--demo-single`)

```text
EU PPWR Art. 24(3) Single-Order 3D Cartonization Audit
====================================================================
Order ID         : EU-DEMO-PPWR-01 (EU)
Baseline status  : FAIL (>50% empty space)
  Baseline box #1: EU-500400250 -> 82.3% empty (FAIL)
Optimal status   : PASS
  Optimal box  #1: EU-350250150 -> 32.7% empty (PASS)
Void air removed : 36.88 L
Parcel savings   : +EUR 6.51
```

---

## Use Your Own Merchant Order CSV

Prepare a standard CSV with millimeter dimensions and gram weights (same format as `sample_eu_orders.csv`):

```csv
order_id,sku,qty,length_mm,width_mm,height_mm,weight_g
ORD-1001,SKU-A,2,235,140,90,1040
ORD-1001,SKU-B,1,115,115,110,430
```

Run with an optional CI compliance threshold (`--fail-below-compliance`):

```bash
python3 audit_ppwr.py my_orders.csv --monthly-orders 12000 --fail-below-compliance 70
```

Emit machine-readable JSON for dashboards or ERP pipelines:

```bash
python3 audit_ppwr.py sample_eu_orders.csv --json
```

---

## Related Open-Source Tools & Production Engine

- **PackOpt Remote MCP Server (8 tools: 3D bin-packing, EU PPWR, 2027 UPS/FedEx/DHL/DPD/InPost DIM, Pallet Ti-Hi):** https://github.com/bittee/packopt-mcp
- **Dec 21 UPS 50-lb AHS-Dimension Cliff Benchmark CLI:** https://github.com/bittee/ups-2027-50lb-ahs-cliff-benchmark
- **Live 3D Cartonization Workbench & OpenAPI 3.1:** https://packopt.xyz · https://packopt.xyz/openapi.json
- **Self-Hosted Pure-Rust OEM License (`~34 µs p50`, `<50 MB` RAM, zero per-call fees):** https://packopt.xyz/acquire

## GitHub Actions CI/CD Gate (Drop-In Offline Check)

Enforce the EU PPWR Article 24(3) `<=50%` empty-space rule on every pull request touching your box or SKU catalog with zero external dependencies — see [`examples/github-action-ppwr-gate.yml`](examples/github-action-ppwr-gate.yml) (verified locally via [`examples/test_ppwr_gate.sh`](examples/test_ppwr_gate.sh): `40.18%` passes exit `0`, `75.33%` blocks PR with exit `1`).

---

## License

MIT — see [LICENSE](LICENSE).
