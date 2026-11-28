import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.rules import (
    apply_status_transition,
    clean_filename,
    compute_delay,
    missing_docs,
    needs_attention,
    normalize_port,
    required_docs,
    sniff_magic_bytes,
    validate_driver_input,
    validate_maintenance_input,
    validate_shipment_edit,
)


def test_port_normalization() -> None:
    assert normalize_port("Nhava Sheva") == "JNPT"
    assert normalize_port("Jawaharlal Nehru Port") == "JNPT"
    assert normalize_port("Mundra Port") == "Mundra"
    assert normalize_port("Madras") == "Chennai"
    assert normalize_port("Haldia") == "Kolkata"
    assert normalize_port("Tughlakabad ICD") == "Delhi ICD"
    assert normalize_port("Dry Port X") is None


def test_delay_and_status_flow() -> None:
    sh = {
        "status": "Ordered",
        "actual": "",
        "eta": "2026-11-20",
        "port": "JNPT",
        "hs": "870830",
        "heldFrom": None,
        "flags": [],
        "history": [],
    }
    ok, _ = apply_status_transition(sh, "Customs", "Cleared docs", today="2026-11-26")
    assert ok and sh["status"] == "Customs"
    ok, _ = apply_status_transition(sh, "Held", "Query", today="2026-11-26")
    assert ok and sh["heldFrom"] == "Customs"
    ok, _ = apply_status_transition(sh, "Delivered", "", today="2026-11-26")
    assert ok and sh["heldFrom"] is None and sh["actual"] == "2026-11-26" and sh["delay"] == 6
    ok, _ = apply_status_transition(sh, "In transit", "Reopened", today="2026-11-26")
    assert ok and sh["actual"] == "" and sh["delay"] == 0


def test_validation_rules() -> None:
    assert validate_shipment_edit("", "bad", "-1", "-2", "2099-01-01", "Delivered", today="2026-11-26")
    assert not validate_shipment_edit("Vega", "a@b.com", "100", "5", "2026-11-25", "Delivered", today="2026-11-26")
    assert validate_driver_input("x" * 61, "bad", "y" * 31)
    assert not validate_driver_input("Ramesh", "+91 98200 11001", "MH-0120230001")
    assert validate_maintenance_input("bad", "Other", "Bad", "n", "-5", True, "Haul-X", "IMP-1")
    assert not validate_maintenance_input("2026-12-01", "Repair", "Scheduled", "ok", "500", False, "Haul-X")


def test_document_rules_and_sniff() -> None:
    assert required_docs("Import", "Ordered") == ["Commercial invoice", "Packing list", "Bill of lading"]
    assert required_docs("Export", "Customs") == [
        "Commercial invoice",
        "Packing list",
        "Certificate of origin",
        "Customs document",
    ]
    assert missing_docs("Import", "Ordered", set()) == []
    assert len(missing_docs("Import", "Documentation", set())) == 3
    assert needs_attention("Held", "2099-01-01", [], "Import", set(), today="2026-11-26") is True
    assert needs_attention("Delivered", "2020-01-01", ["Missing HS code"], "Import", set(), today="2026-11-26") is False
    assert clean_filename("../../etc/pass wd.csv") == "pass wd.csv"
    assert sniff_magic_bytes(b"%PDF-1.4 hello", "pdf") is True
    assert sniff_magic_bytes(b"not a pdf", "pdf") is False
    assert sniff_magic_bytes(b"a,b\n1,2", "csv") is True
    assert sniff_magic_bytes(b"a\x00b", "csv") is False


def test_parity_with_legacy_js() -> None:
    parents = Path(__file__).resolve().parents
    legacy_html = (parents[3] / "legacy" / "index.html") if len(parents) > 3 else Path("/nonexistent")
    if not legacy_html.exists() or not shutil.which("node"):
        pytest.skip("legacy/index.html or node not available (parity check not run)")

    node_script = """
    const fs = require('fs');
    const html = fs.readFileSync(process.argv[1], 'utf8');
    const scripts = [...html.matchAll(/<script(?![^>]*src=)>([\\s\\S]*?)<\\/script>/g)].map(x => x[1]);
    const mk = id => ({id,value:'',innerHTML:'',textContent:'',hidden:true,className:'',style:{},dataset:{},classList:{contains:()=>false},contains:()=>true,querySelector:()=>mk('q'),querySelectorAll:()=>[],setAttribute(){},removeAttribute(){},appendChild(){},insertBefore(){},remove(){},focus(){},addEventListener(){},getContext:()=>new Proxy({},{get:()=>()=>({addColorStop(){}})}),getBoundingClientRect:()=>({width:1200,height:700}),offsetTop:20,offsetHeight:60});
    const els = {}; const el = id => els[id] || (els[id] = mk(id));
    Object.assign(global, {
      window: global, localStorage: {getItem:()=>null,setItem(){}}, location:{hash:''},
      matchMedia:()=>({matches:false}), devicePixelRatio:1, addEventListener(){}, requestAnimationFrame(){},
      performance:{now:()=>0}, MutationObserver:class{observe(){}}, ResizeObserver:class{observe(){}}, scrollTo(){},
      document:{getElementById:el,createElement:()=>mk('c'),addEventListener(){},querySelector:()=>mk('q'),querySelectorAll:()=>[],body:{appendChild(){}},documentElement:{getAttribute:()=>'dark',setAttribute(){}},activeElement:null,contains:()=>true}
    });
    scripts.forEach(s => new Function(s)());
    const out = {
      impOrdered: PLdocs.req({type:'Import', status:'Ordered'}),
      impCustoms: PLdocs.req({type:'Import', status:'Customs'}),
      expCustoms: PLdocs.req({type:'Export', status:'Customs'}),
      ports: ['Nhava Sheva', 'Madras', 'Haldia', 'Dry Port X'].map(PLs.np),
    };
    console.log(JSON.stringify(out));
    process.exit(0);  // the legacy scripts start timers that would keep node alive forever
    """
    proc = subprocess.run(
        ["node", "-e", node_script, str(legacy_html)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    js_out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert js_out["impOrdered"] == required_docs("Import", "Ordered")
    assert js_out["impCustoms"] == required_docs("Import", "Customs")
    assert js_out["expCustoms"] == required_docs("Export", "Customs")
    assert js_out["ports"] == [normalize_port(p) for p in ["Nhava Sheva", "Madras", "Haldia", "Dry Port X"]]
    assert compute_delay("Delivered", "2026-11-26", "2026-11-23") == 3


def test_india_domain_logistics_validators() -> None:
    from datetime import UTC, datetime

    from app.services.rules import (
        DOC_KINDS,
        calculate_eway_validity,
        validate_container_no,
        validate_eway_bill_no,
        validate_gstin,
        validate_vehicle_reg,
    )

    # ISO 6346 container check digit
    assert validate_container_no("MSKU9012345") is False  # check digit mismatch
    # Calculate known valid container: CSQU3054383 -> check digit 3
    # C=13, S=30, Q=28, U=32 -> 13*1 + 30*2 + 28*4 + 32*8 = 13 + 60 + 112 + 256 = 441
    # 3*16 + 0*32 + 5*64 + 4*128 + 3*256 + 8*512 = 48 + 0 + 320 + 512 + 768 + 4096 = 5744
    # Total = 6185 % 11 = 3 -> 3 matches!
    assert validate_container_no("CSQU3054383") is True
    assert validate_container_no("INVALID123") is False

    # Vehicle registration (Standard State & Bharat series)
    assert validate_vehicle_reg("MH12AB1234") is True
    assert validate_vehicle_reg("MH-04-E-4567") is True
    assert validate_vehicle_reg("DL 01 A 9999") is True
    assert validate_vehicle_reg("22 BH 1234 AA") is True
    assert validate_vehicle_reg("21BH9999ZZ") is True
    assert validate_vehicle_reg("21BH9999Z") is False  # BH series needs two series letters
    assert validate_vehicle_reg("INVALID_REG") is False

    # GSTIN check digit (Modulo 36)
    # Valid sample GSTIN: 27AABCU9603R1ZN
    assert validate_gstin("27AABCU9603R1ZN") is True
    assert validate_gstin("27AABCU9603R1ZZ") is False
    assert validate_gstin("BAD_GSTIN") is False

    # E-way bill number & distance validity calculation
    assert validate_eway_bill_no("121000123456") is True
    assert validate_eway_bill_no("12345") is False
    now = datetime(2026, 3, 30, 10, 0, tzinfo=UTC)
    # 150 km @ 200km/day -> 1 day
    v1 = calculate_eway_validity(150, now, 200)
    assert (v1 - now).days == 1
    # 450 km @ 200km/day -> 3 days
    v3 = calculate_eway_validity(450, now, 200)
    assert (v3 - now).days == 3

    # Document kinds
    for expected_doc in [
        "Lorry receipt",
        "E-way bill",
        "Shipping bill",
        "Bill of entry",
        "Proof of delivery",
    ]:
        assert expected_doc in DOC_KINDS

