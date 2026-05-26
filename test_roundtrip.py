"""
Round-trip test : parse les 2 exemples officiels DGFiP (AT + DE),
extraire la structure dans la dataclass Demande, regénérer l'XML via le template,
et valider que le résultat passe la XSD.

Prouve que le générateur est capable de REPRODUIRE la structure des exemples officiels.
"""
from pathlib import Path
from lxml import etree
import xmlschema

from generator import (build_xml, Demande, Operation, Party, AddressStruct, GoodsDescription, NS)

ROOT = Path(__file__).parent
XSD = ROOT / "xsd" / "Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0.xsd"

def parse_official(xml_path: Path) -> Demande:
    tree = etree.parse(str(xml_path))
    root = tree.getroot()
    def f(tag): return f"{{{NS['fr']}}}{tag}"
    def v(tag): return f"{{{NS['vr']}}}{tag}"
    def c(tag): return f"{{{NS['cm']}}}{tag}"

    dem = Demande(
        refunding_country_code=root.findtext(f("RefundingCountryCode")),
        refunding_currency_code=root.findtext(f("RefundingCurrencyCode")),
        vat_identification_number=root.findtext(f("VATIdentificationNumber")),
        operations=[],
    )
    for op_el in root:
        tag = etree.QName(op_el).localname
        if tag not in ("ImportInformation", "PurchaseInformation"):
            continue
        kind = "import" if tag == "ImportInformation" else "purchase"
        supplier_tag = "Supplier" if kind == "import" else "EUSupplier"
        sup = op_el.find(f(supplier_tag))
        name = sup.find(v("Name") + "/" + c("NameFree")).text
        address_free = None
        address_struct = None
        if sup.find(v("AddressFree")) is not None:
            address_free = sup.find(v("AddressFree")).text
        elif sup.find(v("AddressStruct")) is not None:
            a = sup.find(v("AddressStruct"))
            address_struct = AddressStruct(
                street=a.findtext(c("Street")),
                building_identifier=a.findtext(c("BuildingIdentifier")),
                post_code=a.findtext(c("PostCode")),
                city=a.findtext(c("City")),
            )
        tel_el = sup.find(v("TelephoneNumber"))
        tel = tel_el.text if tel_el is not None else None
        country = sup.findtext(v("CountryCode"))

        vat_id = vat_id_by = tax_ref = tax_ref_by = None
        eut = sup.find(v("EUTraderID"))
        if eut is not None:
            vid = eut.find(v("VATIdentificationNumber"))
            if vid is not None:
                vat_id = vid.text
                vat_id_by = vid.get("issuedBy")
            trn = eut.find(v("TaxReferenceNumber"))
            if trn is not None:
                tax_ref = trn.text
                tax_ref_by = trn.get("issuedBy")

        party = Party(
            name=name, country_code=country,
            address_free=address_free, address_struct=address_struct, telephone=tel,
            vat_id=vat_id, vat_id_issued_by=vat_id_by,
            tax_ref_number=tax_ref, tax_ref_issued_by=tax_ref_by,
        )

        goods = []
        for g in op_el.findall(f("GoodsDescription")):
            code = int(g.findtext(v("Code")))
            sub = g.findtext(v("SubCode"))
            ft = g.find(v("FreeText"))
            goods.append(GoodsDescription(
                code=code, sub_code=sub,
                free_text=(ft.text if ft is not None else None),
                free_text_lang=(ft.get("language") if ft is not None else None),
            ))

        td = op_el.find(f("TransactionDescription"))
        ded = op_el.find(f("Deduction"))
        curr = td.find(v("TaxableAmount")).get("currency")
        pr = ded.findtext(v("ProRataRate"))
        op = Operation(
            kind=kind,
            sequence_number=int(op_el.findtext(f("SequenceNumber"))),
            reference_number=op_el.findtext(f("ReferenceNumber")),
            issuing_date=op_el.findtext(f("IssuingDate")),
            supplier=party, goods=goods,
            taxable_amount=td.findtext(v("TaxableAmount")),
            vat_amount=td.findtext(v("VATAmount")),
            deductible_vat_amount=ded.findtext(v("DeductibleVATAmount")),
            currency=curr,
            pro_rata_rate=pr,
            simplified_invoice=op_el.get("simplifiedInvoice") if kind == "purchase" else None,
        )
        dem.operations.append(op)
    return dem


def test_one(xml_path: Path):
    print(f"\n=== Round-trip {xml_path.name} ===")
    dem = parse_official(xml_path)
    print(f"  Parsed : {dem.refunding_country_code}/{dem.refunding_currency_code}, "
          f"{len(dem.operations)} ops, VAT#={dem.vat_identification_number}")
    regen = build_xml(dem)
    out_path = ROOT / "out" / f"roundtrip_{xml_path.stem}.xml"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(regen, encoding="utf-8")
    # validate regen
    schema = xmlschema.XMLSchema(str(XSD))
    ok = schema.is_valid(str(out_path))
    print(f"  Regenerated -> {out_path.name}  |  XSD valid: {'PASS' if ok else 'FAIL'}")
    if not ok:
        for e in schema.iter_errors(str(out_path)):
            print(f"    ! {e.path}: {e.reason}")
    return ok

if __name__ == "__main__":
    all_ok = True
    for f in ["example_AT_official.xml", "example_DE_official.xml"]:
        ok = test_one(ROOT / "examples" / f)
        all_ok = all_ok and ok
    print("\n" + ("[ALL PASS]" if all_ok else "[SOME FAILED]"))
