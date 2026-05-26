"""
Validation POC H11 :
  1) Validation XSD (contre la XSD reconstruite) — xmlschema.validate()
  2) Contrôles de cohérence applicatifs (doc DGFiP p.4) :
     - au moins une opération
     - currency cohérente avec RefundingCountryCode
     - IssuingDate entre 2009-01-01 et today
     - DeductibleVATAmount == ProRataRate * VATAmount (avec tolérance)
     - FreeText obligatoire si Code == 10
     - VAT ID obligatoire pour Purchase simplifiedInvoice=false

Usage:
    python validate.py examples/example_AT_official.xml
    python validate.py out/demo_DE.xml
"""
from __future__ import annotations
import sys
import datetime
from decimal import Decimal
from pathlib import Path
from lxml import etree
import xmlschema

XSD_MAIN = Path(__file__).parent / "xsd" / "Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0.xsd"

NS = {
    "fr": "http://www.minefi.gouv.fr/gaia/Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0",
    "cm": "urn:ec.europa.eu:taxud:fiscalis:common:v1",
    "vr": "urn:ec.europa.eu:taxud:fiscalis:vatrefund:v1",
}

# Mapping pays → devise officielle (EU member states)
MS_CURRENCY = {
    "AT":"EUR","BE":"EUR","BG":"BGN","HR":"EUR","CY":"EUR","CZ":"CZK","DK":"DKK",
    "EE":"EUR","FI":"EUR","DE":"EUR","EL":"EUR","HU":"HUF","IE":"EUR","IT":"EUR",
    "LV":"EUR","LT":"EUR","LU":"EUR","MT":"EUR","NL":"EUR","PL":"PLN","PT":"EUR",
    "RO":"RON","SK":"EUR","SI":"EUR","ES":"EUR","SE":"SEK",
}

def validate_xsd(xml_path: Path) -> tuple[bool, list[str]]:
    schema = xmlschema.XMLSchema(str(XSD_MAIN))
    errors = []
    try:
        schema.validate(str(xml_path))
        return True, []
    except xmlschema.XMLSchemaException as e:
        errors.append(str(e))
    # Collect all errors
    for e in schema.iter_errors(str(xml_path)):
        errors.append(f"{e.path}: {e.reason}")
    return False, errors

def validate_business_rules(xml_path: Path) -> tuple[bool, list[str]]:
    errors = []
    tree = etree.parse(str(xml_path))
    root = tree.getroot()
    def f(tag): return f"{{{NS['fr']}}}{tag}"
    def v(tag): return f"{{{NS['vr']}}}{tag}"

    country = root.findtext(f("RefundingCountryCode"))
    currency = root.findtext(f("RefundingCurrencyCode"))
    if country in MS_CURRENCY and MS_CURRENCY[country] != currency:
        errors.append(f"Currency {currency} ne correspond pas au pays destinataire {country} (attendu {MS_CURRENCY[country]})")

    ops = root.findall(f("ImportInformation")) + root.findall(f("PurchaseInformation"))
    if not ops:
        errors.append("Aucune opération (ni Import ni Purchase)")

    today = datetime.date.today()
    min_date = datetime.date(2009, 1, 1)
    seq_seen = set()
    for op in ops:
        seq = op.findtext(f("SequenceNumber"))
        if seq in seq_seen:
            errors.append(f"SequenceNumber dupliqué : {seq}")
        seq_seen.add(seq)
        date_txt = op.findtext(f("IssuingDate"))
        try:
            d = datetime.date.fromisoformat(date_txt)
            if not (min_date <= d < today):
                errors.append(f"IssuingDate hors plage [2009-01-01, today) : {date_txt}")
        except Exception:
            errors.append(f"IssuingDate invalide : {date_txt}")

        # GoodsDescription : FreeText obligatoire si Code == 10
        for g in op.findall(f("GoodsDescription")):
            code = g.findtext(v("Code"))
            free = g.find(v("FreeText"))
            if code == "10" and (free is None or not (free.text or "").strip()):
                errors.append(f"GoodsDescription Code=10 sans FreeText (op {seq})")

        # DeductibleVATAmount ≈ ProRataRate × VATAmount
        td = op.find(f("TransactionDescription"))
        ded = op.find(f("Deduction"))
        if td is not None and ded is not None:
            try:
                vat = Decimal(td.findtext(v("VATAmount")) or "0")
                dv  = Decimal(ded.findtext(v("DeductibleVATAmount")) or "0")
                pr_raw = ded.findtext(v("ProRataRate"))
                pr = Decimal(pr_raw) if pr_raw else Decimal("100")
                expected = (vat * pr / Decimal("100")).quantize(Decimal("0.01"))
                if abs(expected - dv.quantize(Decimal("0.01"))) > Decimal("0.05"):
                    errors.append(f"op {seq}: DeductibleVATAmount {dv} ≠ {vat} × {pr}% = {expected} (tolérance 0.05)")
                if vat <= 0:
                    errors.append(f"op {seq}: VATAmount={vat} — rien à rembourser "
                                  "(reverse charge ou op hors scope 8ème directive)")
                elif dv <= 0:
                    errors.append(f"op {seq}: DeductibleVATAmount={dv} — op ne "
                                  "contribue pas au remboursement")
            except Exception as e:
                errors.append(f"op {seq}: erreur calcul pro-rata : {e}")

        # Purchase simplifiedInvoice=false/0 → EUTraderID obligatoire
        if op.tag == f("PurchaseInformation"):
            si = op.get("simplifiedInvoice")
            if si in ("false","0"):
                eus = op.find(f("EUSupplier"))
                if eus is None or eus.find(v("EUTraderID")) is None:
                    errors.append(f"op {seq}: PurchaseInformation simplifiedInvoice={si} sans EUTraderID")

    return (len(errors) == 0), errors


def run(xml_path: str):
    p = Path(xml_path)
    print(f"\n=== Validating {p.name} ===")
    ok1, errs1 = validate_xsd(p)
    if ok1:
        print("  [OK] XSD validation PASS")
    else:
        print(f"  [FAIL] XSD validation ({len(errs1)} erreur(s)) :")
        for e in errs1[:10]:
            print(f"    - {str(e)[:250]}")
    ok2, errs2 = validate_business_rules(p)
    if ok2:
        print("  [OK] Business rules PASS")
    else:
        print(f"  [WARN] Business rules ({len(errs2)} erreur(s)) :")
        for e in errs2[:10]:
            print(f"    - {e}")
    return ok1, errs1, ok2, errs2

if __name__ == "__main__":
    targets = sys.argv[1:] or ["examples/example_AT_official.xml",
                               "examples/example_DE_official.xml"]
    all_ok = True
    for t in targets:
        ok1, _, ok2, _ = run(t)
        if not (ok1 and ok2):
            all_ok = False
    sys.exit(0 if all_ok else 1)
