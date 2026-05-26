"""
Générateur XML ReleveFactures RF — POC H11.

Input : un dict Python Demande(refund_country, currency, vat_number, operations=[...])
Output : XML string conforme au schéma DGFiP Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0.

Utilisation:
    from generator import build_xml, demo_payload
    xml = build_xml(demo_payload())
    Path("out/test.xml").write_text(xml, encoding="utf-8")
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, List
from jinja2 import Environment, BaseLoader, select_autoescape

NS = {
    "fr": "http://www.minefi.gouv.fr/gaia/Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0",
    "cm": "urn:ec.europa.eu:taxud:fiscalis:common:v1",
    "vr": "urn:ec.europa.eu:taxud:fiscalis:vatrefund:v1",
    "iso": "urn:ec.europa.eu:taxud:fiscalis:isotypes:v1",
    "mes": "urn:ec.europa.eu:taxud:fiscalis:message:v1",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}

# ======== Data model ========

@dataclass
class AddressStruct:
    street: str
    post_code: str
    city: str
    building_identifier: Optional[str] = None

@dataclass
class Party:
    name: str
    country_code: str
    address_free: Optional[str] = None
    address_struct: Optional[AddressStruct] = None
    telephone: Optional[str] = None
    # Pour EUSupplier uniquement :
    vat_id: Optional[str] = None          # ex: "AT12345789"
    vat_id_issued_by: Optional[str] = None  # ex: "AT"
    tax_ref_number: Optional[str] = None  # ex: DE "102313"
    tax_ref_issued_by: Optional[str] = None  # ex: "DE"

@dataclass
class GoodsDescription:
    code: int               # 1..10
    sub_code: Optional[str] = None
    free_text: Optional[str] = None      # obligatoire si code == 10
    free_text_lang: Optional[str] = None  # ex: "de"

@dataclass
class Operation:
    """Une opération — Import OU Purchase selon `kind`."""
    kind: str  # "import" | "purchase"
    sequence_number: int
    reference_number: str
    issuing_date: str       # YYYY-MM-DD
    supplier: Party
    goods: List[GoodsDescription]
    taxable_amount: str     # décimal en string pour conserver formatting
    vat_amount: str
    deductible_vat_amount: str
    currency: str = "EUR"
    pro_rata_rate: Optional[str] = None   # défaut 100 % si None
    simplified_invoice: Optional[str] = None  # "true"/"false"/"0"/"1" (Purchase only)

@dataclass
class Demande:
    refunding_country_code: str     # ex: "AT"
    refunding_currency_code: str    # ex: "EUR"
    vat_identification_number: str  # ex: "01234567"
    operations: List[Operation] = field(default_factory=list)


# ======== Jinja2 template ========
# (utilisé pour première génération — le validateur produit ensuite la version canonique via lxml)

TEMPLATE = r"""<?xml version="1.0" encoding="utf-8"?>
<fr:ReleveFactures xmlns:cm="{{ ns.cm }}"
                   xmlns:fr="{{ ns.fr }}"
                   xmlns:mes="{{ ns.mes }}"
                   xmlns:vr="{{ ns.vr }}"
                   xmlns:iso="{{ ns.iso }}"
                   xmlns:xsi="{{ ns.xsi }}">
  <fr:RefundingCountryCode>{{ d.refunding_country_code }}</fr:RefundingCountryCode>
  <fr:RefundingCurrencyCode>{{ d.refunding_currency_code }}</fr:RefundingCurrencyCode>
  <fr:VATIdentificationNumber>{{ d.vat_identification_number }}</fr:VATIdentificationNumber>
{%- for op in d.operations %}
  {%- set tag = "ImportInformation" if op.kind == "import" else "PurchaseInformation" %}
  {%- set suptag = "Supplier" if op.kind == "import" else "EUSupplier" %}
  <fr:{{ tag }}{% if op.kind == "purchase" %} simplifiedInvoice="{{ op.simplified_invoice }}"{% endif %}>
    <fr:SequenceNumber>{{ op.sequence_number }}</fr:SequenceNumber>
    <fr:ReferenceNumber>{{ op.reference_number }}</fr:ReferenceNumber>
    <fr:IssuingDate>{{ op.issuing_date }}</fr:IssuingDate>
    <fr:{{ suptag }}>
      <vr:Name><cm:NameFree>{{ op.supplier.name }}</cm:NameFree></vr:Name>
      {%- if op.supplier.address_struct %}
      <vr:AddressStruct>
        <cm:Street>{{ op.supplier.address_struct.street }}</cm:Street>
        {%- if op.supplier.address_struct.building_identifier %}
        <cm:BuildingIdentifier>{{ op.supplier.address_struct.building_identifier }}</cm:BuildingIdentifier>
        {%- endif %}
        <cm:PostCode>{{ op.supplier.address_struct.post_code }}</cm:PostCode>
        <cm:City>{{ op.supplier.address_struct.city }}</cm:City>
      </vr:AddressStruct>
      {%- else %}
      <vr:AddressFree>{{ op.supplier.address_free }}</vr:AddressFree>
      {%- endif %}
      {%- if op.supplier.telephone %}
      <vr:TelephoneNumber>{{ op.supplier.telephone }}</vr:TelephoneNumber>
      {%- endif %}
      <vr:CountryCode>{{ op.supplier.country_code }}</vr:CountryCode>
      {%- if op.kind == "purchase" and (op.supplier.vat_id or op.supplier.tax_ref_number) %}
      <vr:EUTraderID>
        {%- if op.supplier.vat_id %}
        <vr:VATIdentificationNumber issuedBy="{{ op.supplier.vat_id_issued_by }}">{{ op.supplier.vat_id }}</vr:VATIdentificationNumber>
        {%- else %}
        <vr:TaxReferenceNumber issuedBy="{{ op.supplier.tax_ref_issued_by }}">{{ op.supplier.tax_ref_number }}</vr:TaxReferenceNumber>
        {%- endif %}
      </vr:EUTraderID>
      {%- endif %}
    </fr:{{ suptag }}>
    {%- for g in op.goods %}
    <fr:GoodsDescription>
      <vr:Code>{{ g.code }}</vr:Code>
      {%- if g.sub_code %}
      <vr:SubCode>{{ g.sub_code }}</vr:SubCode>
      {%- endif %}
      {%- if g.free_text %}
      <vr:FreeText language="{{ g.free_text_lang }}">{{ g.free_text }}</vr:FreeText>
      {%- endif %}
    </fr:GoodsDescription>
    {%- endfor %}
    <fr:TransactionDescription>
      <vr:TaxableAmount currency="{{ op.currency }}">{{ op.taxable_amount }}</vr:TaxableAmount>
      <vr:VATAmount currency="{{ op.currency }}">{{ op.vat_amount }}</vr:VATAmount>
    </fr:TransactionDescription>
    <fr:Deduction>
      {%- if op.pro_rata_rate is not none %}
      <vr:ProRataRate>{{ op.pro_rata_rate }}</vr:ProRataRate>
      {%- endif %}
      <vr:DeductibleVATAmount currency="{{ op.currency }}">{{ op.deductible_vat_amount }}</vr:DeductibleVATAmount>
    </fr:Deduction>
  </fr:{{ tag }}>
{%- endfor %}
</fr:ReleveFactures>
"""

def build_xml(demande: Demande) -> str:
    """Rend l'XML depuis la dataclass Demande."""
    env = Environment(loader=BaseLoader(), autoescape=select_autoescape(["xml"]),
                      trim_blocks=False, lstrip_blocks=False, keep_trailing_newline=True)
    tmpl = env.from_string(TEMPLATE)
    return tmpl.render(d=demande, ns=NS)


# ======== Demo payload (destination DE, 3 factures fictives) ========

def demo_payload() -> Demande:
    return Demande(
        refunding_country_code="DE",
        refunding_currency_code="EUR",
        vat_identification_number="FR12345678901",
        operations=[
            Operation(
                kind="purchase",
                sequence_number=1,
                reference_number="INV-2025-001",
                issuing_date="2025-03-14",
                supplier=Party(
                    name="Berliner Hotel GmbH",
                    country_code="DE",
                    address_struct=AddressStruct(
                        street="Friedrichstraße", building_identifier="100",
                        post_code="10117", city="Berlin",
                    ),
                    vat_id="DE123456789", vat_id_issued_by="DE",
                ),
                goods=[GoodsDescription(code=3, sub_code="3.1")],  # hôtel
                taxable_amount="420.00",
                vat_amount="79.80",
                deductible_vat_amount="79.80",
                pro_rata_rate="100",
                simplified_invoice="false",
            ),
            Operation(
                kind="purchase",
                sequence_number=2,
                reference_number="TK-2025-778",
                issuing_date="2025-03-15",
                supplier=Party(
                    name="DB Fernverkehr AG",
                    country_code="DE",
                    address_free="Potsdamer Platz 7, 10785 Berlin",
                    vat_id="DE811569869", vat_id_issued_by="DE",
                ),
                goods=[GoodsDescription(code=4)],  # transport
                taxable_amount="158.40",
                vat_amount="11.09",
                deductible_vat_amount="11.09",
                simplified_invoice="true",
            ),
            Operation(
                kind="purchase",
                sequence_number=3,
                reference_number="R-2025-099",
                issuing_date="2025-03-14",
                supplier=Party(
                    name="Restaurant Am Gendarmenmarkt",
                    country_code="DE",
                    address_free="Charlottenstraße 49, 10117 Berlin",
                    # Pas de VAT ID car simplified invoice
                ),
                goods=[GoodsDescription(code=10, free_text="Repas d'affaires", free_text_lang="fr")],
                taxable_amount="84.90",
                vat_amount="16.13",
                deductible_vat_amount="16.13",
                simplified_invoice="true",
            ),
        ],
    )


if __name__ == "__main__":
    from pathlib import Path
    out = Path(__file__).parent / "out" / "demo_DE.xml"
    out.parent.mkdir(exist_ok=True)
    xml = build_xml(demo_payload())
    out.write_text(xml, encoding="utf-8")
    print(f"Generated {out} ({len(xml)} chars)")
    print("First 40 lines:")
    for line in xml.splitlines()[:40]:
        print(" ", line)
