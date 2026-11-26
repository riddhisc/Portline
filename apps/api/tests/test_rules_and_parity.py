import json
import shutil
import subprocess
from pathlib import Path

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
        return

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
    """
    proc = subprocess.run(
        ["node", "-e", node_script, str(legacy_html)],
        capture_output=True,
        text=True,
        check=True,
    )
    js_out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert js_out["impOrdered"] == required_docs("Import", "Ordered")
    assert js_out["impCustoms"] == required_docs("Import", "Customs")
    assert js_out["expCustoms"] == required_docs("Export", "Customs")
    assert js_out["ports"] == [normalize_port(p) for p in ["Nhava Sheva", "Madras", "Haldia", "Dry Port X"]]
    assert compute_delay("Delivered", "2026-11-26", "2026-11-23") == 3
