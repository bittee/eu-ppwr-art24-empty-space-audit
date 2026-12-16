#!/usr/bin/env python3
"""EU PPWR Art. 24(1)/(3) <=50% Empty-Space Ratio Audit CLI.

Zero-dependency Python 3.9+ CLI that:
1. Audits merchant order CSV batches (or the built-in EU demo dataset) against
   Regulation (EU) 2025/40 Article 24(3) via the live zero-auth PackOpt MCP
   server (`https://packopt.xyz/mcp`, tool `audit_ppwr_compliance`), outputting
   baseline vs. right-sized void %, non-compliant order counts, and a K=2..7
   EU FEFCO box-fleet Pareto curve with annualized EUR savings.
2. Audits a single order comparing an oversized carton vs. PackOpt's optimal
   right-sized carton (`--demo-single` or `--order-json`).
3. Performs an exact offline integer-millimeter Art. 24(3) compliance gate
   (`--check-box LxWxH --item LxWxH[:qty]`), enforcing `2 * sum(raw_mm3) >= box_inner_mm3`
   with zero floating-point rounding drift and CI exit code 1 on non-compliance.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_MCP_URL = "https://packopt.xyz/mcp"


def parse_dims_mm(spec: str) -> tuple[int, int, int, int]:
    """Parse 'LxWxH' or 'LxWxH:qty' in integer millimeters."""
    qty = 1
    dims_part = spec.strip()
    if ":" in dims_part:
        dims_part, qty_str = dims_part.rsplit(":", 1)
        qty = int(qty_str)
        if qty < 1:
            raise ValueError(f"Quantity must be >= 1 in '{spec}'")
    parts = [p.strip() for p in dims_part.lower().replace("×", "x").split("x")]
    if len(parts) != 3:
        raise ValueError(f"Expected LxWxH (mm), got '{spec}'")
    l_mm, w_mm, h_mm = (int(p) for p in parts)
    if min(l_mm, w_mm, h_mm) <= 0:
        raise ValueError(f"Dimensions must be positive integers in '{spec}'")
    return l_mm, w_mm, h_mm, qty


def offline_ppwr_check(box_spec: str, item_specs: list[str], as_json: bool) -> int:
    """Exact integer Regulation (EU) 2025/40 Art. 24(3) <=50% empty-space gate.

    Under PPWR Art. 24(3), void fill (bubble wrap, kraft paper, air pillows,
    foam peanuts) counts strictly as empty space. Using integer cubic millimeters
    avoids float rounding errors right at the 50.0% boundary:
        compliant  <=>  2 * sum(item_l * item_w * item_h * qty) >= box_l * box_w * box_h
    """
    bl, bw, bh, _ = parse_dims_mm(box_spec)
    box_inner_mm3 = bl * bw * bh
    raw_items_mm3 = 0
    parsed_items = []
    for spec in item_specs:
        il, iw, ih, qty = parse_dims_mm(spec)
        vol = il * iw * ih * qty
        raw_items_mm3 += vol
        parsed_items.append({"dims_mm": [il, iw, ih], "qty": qty, "vol_mm3": vol})

    # Note: strictly geometric raw-product fill check (does not substitute for 3D fit check).
    fill_ratio = raw_items_mm3 / box_inner_mm3
    empty_ratio = max(0.0, 1.0 - fill_ratio)
    compliant = (2 * raw_items_mm3) >= box_inner_mm3 and raw_items_mm3 <= box_inner_mm3
    overflow = raw_items_mm3 > box_inner_mm3

    payload = {
        "mode": "offline_exact_integer_check",
        "regulation": "Regulation (EU) 2025/40 Art. 24(1)/(3) (<=50% empty-space ratio; void fill = empty space)",
        "box_inner_mm": [bl, bw, bh],
        "box_inner_liters": round(box_inner_mm3 / 1_000_000, 3),
        "raw_product_liters": round(raw_items_mm3 / 1_000_000, 3),
        "empty_space_pct": round(empty_ratio * 100.0, 2),
        "exact_integer_rule": "2 * raw_items_mm3 >= box_inner_mm3",
        "overflow_impossible_fit": overflow,
        "ppwr_compliant": compliant,
        "items": parsed_items,
    }
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        status = "PASS (COMPLIANT)" if compliant else ("FAIL (EXCEEDS BOX VOLUME)" if overflow else "FAIL (>50% EMPTY SPACE)")
        print("EU PPWR Art. 24(3) Exact Integer Empty-Space Gate")
        print("-" * 56)
        print(f"Box inner dims   : {bl} x {bw} x {bh} mm ({box_inner_mm3 / 1_000_000:.3f} L)")
        print(f"Raw product vol  : {raw_items_mm3 / 1_000_000:.3f} L (void fill excluded per Art. 24)")
        print(f"Empty-space ratio: {empty_ratio * 100.0:.2f}% (legal ceiling: <=50.00%)")
        print(f"Verdict          : {status}")
    return 0 if compliant else 1


def call_mcp_ppwr(
    arguments: dict[str, Any],
    mcp_url: str = DEFAULT_MCP_URL,
    api_key: str | None = None,
) -> dict[str, Any]:
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "audit_ppwr_compliance",
                "arguments": arguments,
            },
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "eu-ppwr-art24-empty-space-audit/1.0",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(mcp_url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"MCP HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Network error calling {mcp_url}: {exc}") from exc

    if "error" in raw:
        raise SystemExit(f"MCP JSON-RPC error: {raw['error']}")
    result = raw.get("result", {})
    if result.get("isError"):
        raise SystemExit(f"MCP tool error: {result}")
    content = result.get("content", [])
    if not content:
        raise SystemExit(f"Unexpected empty MCP response: {raw}")
    return json.loads(content[0]["text"])


def format_eur(cents: int) -> str:
    sign = "-" if cents < 0 else "+"
    return f"{sign}EUR {abs(cents) / 100:,.2f}"


def print_batch_report(data: dict[str, Any], monthly_orders: int, csv_label: str) -> None:
    orders = data["orders_analyzed"]
    base_nc = data["ppwr_baseline_noncompliant_orders"]
    opt_nc = data["ppwr_optimal_noncompliant_orders"]
    base_comp_pct = ((orders - base_nc) / orders * 100.0) if orders else 0.0
    opt_comp_pct = ((orders - opt_nc) / orders * 100.0) if orders else 0.0

    print("EU PPWR Art. 24(3) Fleet Empty-Space Audit (via PackOpt Pure-Rust Engine)")
    print("=" * 78)
    print(f"Dataset          : {csv_label} ({orders} orders, scaled to {monthly_orders:,} orders/mo)")
    print(f"Regulation       : {data['regulation']}")
    print(f"Baseline fleet   : {data['baseline_avg_void_pct']:.1f}% avg void | {base_nc}/{orders} non-compliant ({base_comp_pct:.1f}% pass)")
    print(f"Right-sized fleet: {data['optimal_avg_void_pct']:.1f}% avg void | {opt_nc}/{orders} non-compliant ({opt_comp_pct:.1f}% pass)")
    print(f"Violations cut   : {data['noncompliant_orders_eliminated']} orders eliminated | Recommended K = {data['recommended_fleet_k']} boxes")
    print()
    print(f"{'K':>2} | {'Avg Void':>8} | {'PPWR Pass':>9} | {'Violations':>10} | {'Annualized Net':>16} | EU FEFCO Stock Fleet")
    print("-" * 106)
    for row in data.get("fleet_ppwr_curve", []):
        codes = ", ".join(row["carton_codes"])
        print(
            f"{row['k_boxes']:>2} | "
            f"{row['avg_void_pct']:>7.1f}% | "
            f"{row['ppwr_compliance_pct']:>8.1f}% | "
            f"{row['ppwr_noncompliant_orders']:>4}/{orders:<5} | "
            f"{format_eur(row['annualized_net_savings_cents']):>16} | "
            f"{codes}"
        )
    print()
    print("Interactive EU PPWR Art. 24 Calculator : https://packopt.xyz/calculators/eu-ppwr")
    print("Full 100-Order CSV Box-Fleet Audit     : https://packopt.xyz/carton-audit")
    print("Self-Hosted Rust OEM / API Spec        : https://packopt.xyz/acquire")


def print_single_report(data: dict[str, Any]) -> None:
    print("EU PPWR Art. 24(3) Single-Order 3D Cartonization Audit")
    print("=" * 68)
    print(f"Order ID         : {data['order_id']} ({data['region'].upper()})")
    print(f"Baseline status  : {'PASS' if data['baseline_compliant'] else 'FAIL (>50% empty space)'}")
    for idx, b in enumerate(data.get("baseline_parcels", []), 1):
        print(f"  Baseline box #{idx}: {b['carton_code']} -> {b['empty_space_pct']:.1f}% empty ({'PASS' if b['ppwr_compliant'] else 'FAIL'})")
    print(f"Optimal status   : {'PASS' if data['optimal_compliant'] else 'FAIL (>50% empty space)'}")
    for idx, b in enumerate(data.get("optimal_parcels", []), 1):
        print(f"  Optimal box  #{idx}: {b['carton_code']} -> {b['empty_space_pct']:.1f}% empty ({'PASS' if b['ppwr_compliant'] else 'FAIL'})")
    print(f"Void air removed : {data['void_air_eliminated_liters']:.2f} L")
    print(f"Parcel savings   : {format_eur(data['net_savings_cents'])}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit EU PPWR Art. 24(1)/(3) <=50% empty-space compliance (live PackOpt MCP + exact offline integer gate)."
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        help="Path to merchant order CSV (order_id,sku,qty,length_mm,width_mm,height_mm,weight_g). Omit to run built-in EU demo batch.",
    )
    parser.add_argument("--region", default="eu", choices=["eu", "us", "ca", "au", "global"], help="Carrier & carton catalog region (default: eu)")
    parser.add_argument("--monthly-orders", type=int, default=5000, help="Monthly parcel volume for annualized EUR savings projection (default: 5000)")
    parser.add_argument("--mcp-url", default=os.environ.get("PACKOPT_MCP_URL", DEFAULT_MCP_URL), help="PackOpt MCP endpoint URL")
    parser.add_argument("--api-key", default=os.environ.get("PACKOPT_API_KEY"), help="Optional PackOpt API key for larger batches")
    parser.add_argument("--demo-single", action="store_true", help="Run a live single-order PPWR audit comparing an oversized EU carton vs optimal 3D carton")
    parser.add_argument("--order-json", help="Path to a single-order JSON file matching PackOpt OrderInput schema")
    parser.add_argument("--check-box", help="Offline exact integer gate: box inner dimensions LxWxH in mm (e.g. 400x300x200)")
    parser.add_argument("--item", action="append", default=[], help="Offline exact integer gate: item dimensions LxWxH[:qty] in mm (repeatable)")
    parser.add_argument("--fail-below-compliance", type=float, default=None, help="CI gate: exit with code 1 if optimal PPWR compliance %% is below threshold")
    parser.add_argument("--json", action="store_true", help="Emit raw JSON output")
    args = parser.parse_args()

    if args.check_box:
        if not args.item:
            parser.error("--check-box requires at least one --item LxWxH[:qty]")
        return offline_ppwr_check(args.check_box, args.item, as_json=args.json)

    if args.demo_single or args.order_json:
        if args.order_json:
            order_obj = json.loads(Path(args.order_json).read_text(encoding="utf-8"))
        else:
            order_obj = {
                "order_id": "EU-DEMO-PPWR-01",
                "current_carton_code": "EU-500400250",
                "items": [
                    {"sku": "COFFEE-1KG", "name": "Specialty Coffee 1kg", "length_mm": 235, "width_mm": 140, "height_mm": 90, "weight_g": 1040, "quantity": 2},
                    {"sku": "CERAMIC-MUG", "name": "Ceramic Mug", "length_mm": 115, "width_mm": 115, "height_mm": 110, "weight_g": 430, "quantity": 2},
                ],
            }
        data = call_mcp_ppwr({"region": args.region, "order": order_obj}, mcp_url=args.mcp_url, api_key=args.api_key)
        if args.json:
            print(json.dumps(data, indent=2))
        else:
            print_single_report(data)
        return 0 if data.get("optimal_compliant") else 1

    mcp_args: dict[str, Any] = {
        "region": args.region,
        "monthly_order_volume": args.monthly_orders,
    }
    csv_label = "Built-in PackOpt 40-Order EU Demo Batch"
    if args.csv_path:
        p = Path(args.csv_path)
        mcp_args["csv"] = p.read_text(encoding="utf-8")
        csv_label = str(p.name)

    data = call_mcp_ppwr(mcp_args, mcp_url=args.mcp_url, api_key=args.api_key)
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        print_batch_report(data, args.monthly_orders, csv_label)

    if args.fail_below_compliance is not None:
        orders = data.get("orders_analyzed", 0)
        opt_nc = data.get("ppwr_optimal_noncompliant_orders", 0)
        opt_pct = ((orders - opt_nc) / orders * 100.0) if orders else 0.0
        if opt_pct < args.fail_below_compliance:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
