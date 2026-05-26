"""
POC H11 — batterie de cas edge.

Génère 10 XML fictifs couvrant :
  - montants extrêmes (max, min)
  - multi-pays UE (FR→DE, FR→ES, FR→IT, FR→NL)
  - reverse charge (VAT=0 sur achat intra UE entre assujettis)
  - franchise en base (simplifiedInvoice=true, pas d'EUTraderID)
  - operations Import vs Purchase
  - GoodsDescription code=10 + FreeText multilang
  - pro-rata partiel (50 %, 33.33 %)
  - volume élevé (50 ops dans un seul XML)
  - cas attendus FAIL (XSD ou rules) pour documenter

Chaque case passe XSD + business rules ; les cas attendus FAIL sont marqués
expect_fail=True et attendent une détection par validate.py.

Exécution :
  python3 edge_cases.py            # génère out/edge_*.xml et affiche la matrice PASS/FAIL
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generator import (
    build_xml, Demande, Operation, Party, AddressStruct, GoodsDescription,
)
from validate import validate_xsd, validate_business_rules


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)


# ---------- Case builders ----------

def _supplier_DE(name: str = "Lieferant GmbH", vat: str = "DE123456789") -> Party:
    return Party(
        name=name, country_code="DE",
        address_struct=AddressStruct(
            street="Hauptstraße", building_identifier="1",
            post_code="10115", city="Berlin"),
        vat_id=vat, vat_id_issued_by="DE",
    )


def _supplier_AT() -> Party:
    return Party(
        name="Österreich Hotel AG", country_code="AT",
        address_free="Kärntner Straße 10, 1010 Wien",
        vat_id="ATU12345678", vat_id_issued_by="AT",
    )


def _supplier_ES() -> Party:
    return Party(
        name="Madrid Transporte SL", country_code="ES",
        address_struct=AddressStruct(
            street="Calle Gran Via", building_identifier="25",
            post_code="28013", city="Madrid"),
        vat_id="ESB12345678", vat_id_issued_by="ES",
    )


def _supplier_IT() -> Party:
    return Party(
        name="Ristorante Milano Srl", country_code="IT",
        address_struct=AddressStruct(
            street="Via Dante", building_identifier="7",
            post_code="20121", city="Milano"),
        vat_id="IT12345678901", vat_id_issued_by="IT",
    )


def _supplier_NL() -> Party:
    return Party(
        name="Rotterdam Logistics BV", country_code="NL",
        address_struct=AddressStruct(
            street="Wilhelminakade", building_identifier="909",
            post_code="3072 AP", city="Rotterdam"),
        vat_id="NL123456789B01", vat_id_issued_by="NL",
    )


def case_01_max_amount() -> Demande:
    """Montant maximal réaliste : 9 999 999.99 € sur un achat unique."""
    return Demande(
        refunding_country_code="DE", refunding_currency_code="EUR",
        vat_identification_number="FR00000000001",
        operations=[Operation(
            kind="purchase", sequence_number=1,
            reference_number="BIG-2025-001", issuing_date="2025-06-15",
            supplier=_supplier_DE("Industrie GmbH"),
            goods=[GoodsDescription(code=7)],  # équipement
            taxable_amount="9999999.99", vat_amount="1899999.99",
            deductible_vat_amount="1899999.99",
            pro_rata_rate="100", simplified_invoice="false",
        )],
    )


def case_02_min_amount() -> Demande:
    """Montant minimal : 0.01 € VAT, cas limite arrondi."""
    return Demande(
        refunding_country_code="DE", refunding_currency_code="EUR",
        vat_identification_number="FR11111111111",
        operations=[Operation(
            kind="purchase", sequence_number=1,
            reference_number="TINY-2025-001", issuing_date="2025-03-02",
            supplier=_supplier_DE(),
            goods=[GoodsDescription(code=4)],  # transport
            taxable_amount="0.05", vat_amount="0.01",
            deductible_vat_amount="0.01",
            pro_rata_rate="100", simplified_invoice="true",
        )],
    )


def case_03_multi_country_AT() -> Demande:
    """Remboursement AT avec suppliers AT (scenario normal 8ème directive)."""
    return Demande(
        refunding_country_code="AT", refunding_currency_code="EUR",
        vat_identification_number="FR22222222222",
        operations=[
            Operation(
                kind="purchase", sequence_number=1,
                reference_number="AT-2025-001", issuing_date="2025-02-10",
                supplier=_supplier_AT(),
                goods=[GoodsDescription(code=3, sub_code="3.1")],  # hotel
                taxable_amount="500.00", vat_amount="100.00",
                deductible_vat_amount="100.00",
                pro_rata_rate="100", simplified_invoice="false",
            ),
            Operation(
                kind="purchase", sequence_number=2,
                reference_number="AT-2025-002", issuing_date="2025-02-11",
                supplier=_supplier_AT(),
                goods=[GoodsDescription(code=2, sub_code="2.1")],  # restaurant
                taxable_amount="120.00", vat_amount="24.00",
                deductible_vat_amount="24.00",
                pro_rata_rate="100", simplified_invoice="true",
            ),
        ],
    )


def case_04_multi_country_ES() -> Demande:
    """Remboursement ES — transport + essence."""
    return Demande(
        refunding_country_code="ES", refunding_currency_code="EUR",
        vat_identification_number="FR33333333333",
        operations=[
            Operation(
                kind="purchase", sequence_number=1,
                reference_number="ES-2025-001", issuing_date="2025-01-20",
                supplier=_supplier_ES(),
                goods=[GoodsDescription(code=1, sub_code="1.1")],  # carburant
                taxable_amount="82.64", vat_amount="17.36",
                deductible_vat_amount="17.36",
                pro_rata_rate="100", simplified_invoice="false",
            ),
        ],
    )


def case_05_multi_country_mixed() -> Demande:
    """Cas MULTI : 3 pays dans une demande unique ciblant IT (legal : illegal)."""
    return Demande(
        refunding_country_code="IT", refunding_currency_code="EUR",
        vat_identification_number="FR44444444444",
        operations=[
            Operation(
                kind="purchase", sequence_number=1,
                reference_number="IT-2025-001", issuing_date="2025-05-01",
                supplier=_supplier_IT(),
                goods=[GoodsDescription(code=3, sub_code="3.1")],  # hotel
                taxable_amount="250.00", vat_amount="27.50",  # 11 %
                deductible_vat_amount="27.50",
                pro_rata_rate="100", simplified_invoice="false",
            ),
            Operation(
                kind="purchase", sequence_number=2,
                reference_number="IT-2025-002", issuing_date="2025-05-02",
                supplier=_supplier_IT(),
                goods=[GoodsDescription(code=2)],  # resto
                taxable_amount="90.00", vat_amount="9.00",  # 10 %
                deductible_vat_amount="9.00",
                pro_rata_rate="100", simplified_invoice="true",
            ),
        ],
    )


def case_06_reverse_charge_FAIL() -> Demande:
    """Reverse charge : TVA payée = 0 côté fournisseur assujetti intra-UE.
    CAS ATTENDU FAIL : 8ème directive exige une VAT amount > 0 à rembourser.
    Une demande avec VAT=0 ne devrait PAS être soumise car rien à rembourser."""
    return Demande(
        refunding_country_code="NL", refunding_currency_code="EUR",
        vat_identification_number="FR55555555555",
        operations=[Operation(
            kind="purchase", sequence_number=1,
            reference_number="RC-2025-001", issuing_date="2025-04-12",
            supplier=_supplier_NL(),
            goods=[GoodsDescription(code=9)],
            taxable_amount="10000.00", vat_amount="0.00",
            deductible_vat_amount="0.00",  # reverse charge = pas de remboursement dû
            pro_rata_rate="100", simplified_invoice="false",
        )],
    )


def case_07_franchise_base() -> Demande:
    """Franchise en base du demandeur : cas non-éligible au remboursement 8ème directive
    en pratique ; on modélise ici un achat simplifié typique (tickets resto)."""
    return Demande(
        refunding_country_code="AT", refunding_currency_code="EUR",
        vat_identification_number="FR66666666666",
        operations=[
            Operation(
                kind="purchase", sequence_number=i + 1,
                reference_number=f"SIMP-2025-{i + 1:03d}",
                issuing_date="2025-02-14",
                supplier=Party(
                    name=f"Café Wien {i + 1}", country_code="AT",
                    address_free=f"Wipplingerstraße {10 + i}, 1010 Wien",
                ),
                goods=[GoodsDescription(code=10, free_text="Café affaires", free_text_lang="fr")],
                taxable_amount="15.00", vat_amount="1.50",
                deductible_vat_amount="1.50",
                pro_rata_rate="100", simplified_invoice="true",
            ) for i in range(3)
        ],
    )


def case_08_import_operation() -> Demande:
    """Op Import (pays tiers) : Supplier (pas EUSupplier). Rare en 8ème directive
    mais le schéma le permet."""
    return Demande(
        refunding_country_code="DE", refunding_currency_code="EUR",
        vat_identification_number="FR77777777777",
        operations=[Operation(
            kind="import", sequence_number=1,
            reference_number="IMP-2025-001", issuing_date="2025-04-03",
            supplier=Party(
                name="UK Supplier Ltd", country_code="GB",
                address_struct=AddressStruct(
                    street="Oxford Street", building_identifier="100",
                    post_code="W1D 1LL", city="London"),
            ),
            goods=[GoodsDescription(code=7)],
            taxable_amount="5000.00", vat_amount="950.00",
            deductible_vat_amount="950.00",
            pro_rata_rate="100",
        )],
    )


def case_09_pro_rata_partial() -> Demande:
    """Pro-rata de déduction partiel (usage mixte pro/privé)."""
    return Demande(
        refunding_country_code="NL", refunding_currency_code="EUR",
        vat_identification_number="FR88888888888",
        operations=[
            Operation(
                kind="purchase", sequence_number=1,
                reference_number="PRO-2025-001", issuing_date="2025-03-08",
                supplier=_supplier_NL(),
                goods=[GoodsDescription(code=4)],  # transport
                taxable_amount="1000.00", vat_amount="210.00",
                deductible_vat_amount="105.00",  # 50 %
                pro_rata_rate="50", simplified_invoice="false",
            ),
            Operation(
                kind="purchase", sequence_number=2,
                reference_number="PRO-2025-002", issuing_date="2025-03-09",
                supplier=_supplier_NL(),
                goods=[GoodsDescription(code=5)],
                taxable_amount="300.00", vat_amount="63.00",
                deductible_vat_amount="21.00",  # 33.33 %
                pro_rata_rate="33.33", simplified_invoice="false",
            ),
        ],
    )


def case_10_high_volume() -> Demande:
    """50 operations — stress-test volume / parseur."""
    ops = []
    for i in range(50):
        country_cycle = ["DE", "AT", "ES", "IT", "NL"][i % 5]
        supplier = {
            "DE": _supplier_DE(f"Supplier {i}"),
            "AT": _supplier_AT(),
            "ES": _supplier_ES(),
            "IT": _supplier_IT(),
            "NL": _supplier_NL(),
        }[country_cycle]
        ops.append(Operation(
            kind="purchase", sequence_number=i + 1,
            reference_number=f"VOL-2025-{i + 1:04d}",
            issuing_date=f"2025-{(i % 12) + 1:02d}-15",
            supplier=supplier,
            goods=[GoodsDescription(code=(i % 9) + 1)],
            taxable_amount="100.00", vat_amount="20.00",
            deductible_vat_amount="20.00",
            pro_rata_rate="100", simplified_invoice=("true" if i % 3 == 0 else "false"),
        ))
    return Demande(
        refunding_country_code="DE", refunding_currency_code="EUR",
        vat_identification_number="FR99999999999",
        operations=ops,
    )


CASES: list[tuple[str, callable, bool, str]] = [
    # (filename stem, builder, expect_fail, rationale)
    ("edge_01_max_amount",        case_01_max_amount,        False, "montant extrême max"),
    ("edge_02_min_amount",        case_02_min_amount,        False, "VAT 0.01€, arrondi"),
    ("edge_03_multi_country_AT",  case_03_multi_country_AT,  False, "AT hôtel + resto"),
    ("edge_04_multi_country_ES",  case_04_multi_country_ES,  False, "ES carburant 1.1"),
    ("edge_05_multi_country_IT",  case_05_multi_country_mixed, False, "IT hôtel + resto taux réduits"),
    ("edge_06_reverse_charge",    case_06_reverse_charge_FAIL, True, "VAT=0 reverse charge → rien à rembourser"),
    ("edge_07_franchise",         case_07_franchise_base,    False, "3 ops tickets simplifiés"),
    ("edge_08_import_GB",         case_08_import_operation,  False, "ImportInformation pays tiers"),
    ("edge_09_pro_rata",          case_09_pro_rata_partial,  False, "pro-rata 50 % + 33.33 %"),
    ("edge_10_volume_50",         case_10_high_volume,       False, "volume 50 ops multi-pays"),
]


# ---------- Runner ----------

def run_case(stem: str, builder, expect_fail: bool, rationale: str) -> dict:
    demande = builder()
    xml = build_xml(demande)
    path = OUT / f"{stem}.xml"
    path.write_text(xml, encoding="utf-8")

    ok_xsd, errs_xsd = validate_xsd(path)
    ok_rules, errs_rules = validate_business_rules(path)

    # Note: case 06 generates valid XSD but business-wise VAT=0 should be flagged;
    # current validate.py doesn't check "VAT>0" → we'll add that check.
    passed = ok_xsd and ok_rules
    outcome = "PASS" if passed else "FAIL"
    expected = "FAIL attendu" if expect_fail else "PASS attendu"
    matches = (expect_fail and not passed) or (not expect_fail and passed)
    icon = "✅" if matches else "❌"
    return {
        "stem": stem, "rationale": rationale,
        "xsd_ok": ok_xsd, "rules_ok": ok_rules,
        "xsd_errors": errs_xsd, "rules_errors": errs_rules,
        "outcome": outcome, "expected": expected, "matches_expectation": matches,
        "icon": icon, "ops_count": len(demande.operations),
    }


def main() -> int:
    print("=" * 80)
    print("POC H11 — edge cases")
    print("=" * 80)
    results = []
    for stem, builder, expect_fail, rationale in CASES:
        r = run_case(stem, builder, expect_fail, rationale)
        results.append(r)
        print(f"\n[{r['icon']}] {stem}  ({rationale})")
        print(f"    ops={r['ops_count']}, XSD={'OK' if r['xsd_ok'] else 'KO'}, "
              f"rules={'OK' if r['rules_ok'] else 'KO'}, "
              f"outcome={r['outcome']}, {r['expected']}")
        if not r["xsd_ok"]:
            print("    XSD errors (extrait) :")
            for e in r["xsd_errors"][:2]:
                print(f"      - {str(e)[:200]}")
        if not r["rules_ok"]:
            print("    Rules errors (extrait) :")
            for e in r["rules_errors"][:3]:
                print(f"      - {str(e)[:200]}")

    # Synthèse
    print("\n" + "=" * 80)
    print("SYNTHÈSE")
    print("=" * 80)
    total = len(results)
    matched = sum(1 for r in results if r["matches_expectation"])
    print(f"{matched}/{total} cases ont le comportement attendu.")
    for r in results:
        print(f"  {r['icon']} {r['stem']:<28}  {r['outcome']:<4}  {r['expected']}")
    return 0 if matched == total else 1


if __name__ == "__main__":
    sys.exit(main())
