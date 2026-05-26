# dgfip-h11-validator

> **Open-source generator + validator for French DGFiP H11 XML files**
> (8th VAT Directive refund — `Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0`)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

The only open-source toolkit to **build, validate and round-trip** the XML statement format required by the French DGFiP for EU cross-border VAT refund requests under EU Council Directive 2008/9/EC (the **"8th Directive"**, known in France as the **"8ème Directive"** procedure).

If you are a French company (or your accounting firm) that paid VAT in another EU member state and wants to recover it via `cfspro.impots.gouv.fr`, the H11 procedure requires submitting an XML file conforming to the DGFiP schema `Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0.xsd`. This library lets you build that XML programmatically from Python data structures and validate it before submission.

## Why this exists

The DGFiP H11 procedure is unforgiving. Roughly one-third of rejections in 8th-Directive submissions come from **non-conforming XML invoice statements**, not from the underlying business logic. The XSD is technically public via the DGFiP pro portal (`cfspro.impots.gouv.fr`, authenticated area) but is not indexed, has no public reference implementation, and the technical documentation (25 pages, French) contains at least one acknowledged inconsistency in its own official examples.

This library:

- **Builds H11 XML** from a typed Python dataclass `Demande` → `xml.etree.ElementTree` → string.
- **Validates** the produced XML against the reconstructed XSD plus a layer of application-level business rules documented in the official PDF (cohérence ProRata × VAT × Deductible, code/sub-code, reverse charge, etc.).
- **Round-trips** the two official DGFiP examples (`example_AT_official.xml`, `example_DE_official.xml`) plus 10 documented edge cases including multi-country, max/min amounts, reverse charge, franchise en base, pro-rata partiel, GB import (post-Brexit), and 50-operation volume.

## Status

| Test set | XSD validation | Business rules |
|---|---|---|
| `examples/example_AT_official.xml` (DGFiP) | PASS | 1 warning (acknowledged official doc inconsistency on op 1252) |
| `examples/example_DE_official.xml` (DGFiP) | PASS | PASS |
| `out/demo_DE.xml` (generated) | PASS | PASS |
| Round-trip (parse → regen → re-validate) on both officials | PASS | — |
| 10 edge cases (multi-country, reverse charge, franchise, pro-rata, GB import, volume 50) | 10/10 PASS | 10/10 expected behaviour |

10/10 edge cases behave as expected, including the intentional failure on reverse-charge (VAT=0 ⇒ business rule reject).

## Install

From source:

```bash
git clone https://github.com/artcontr/dgfip-h11-validator
cd dgfip-h11-validator
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

From PyPI (once published):

```bash
pip install dgfip-h11-validator
```

## Quick start

```bash
# Generate a demo XML (3 fictitious German invoices)
python generator.py

# Validate an XML (XSD + business rules)
python validate.py out/demo_DE.xml

# Round-trip both official examples
python test_roundtrip.py

# Run the 10 edge cases
python edge_cases.py
python test_edge_roundtrip.py
```

Python API:

```python
from generator import Demande, Operation, render_xml
from validate import validate_xsd, validate_business_rules

d = Demande(
    refund_country="DE",
    currency="EUR",
    vat_number="FR12345678901",
    pro_rata_rate=100.0,
    operations=[
        Operation(
            seq=1,
            code="3",                # transport
            sub_code="3.1",          # carburant
            supplier_name="Total DE GmbH",
            supplier_country="DE",
            supplier_vat="DE123456789",
            invoice_date="2025-03-15",
            invoice_number="FR-2025-0042",
            taxable_amount=1000.00,
            vat_rate=19.0,
            vat_amount=190.00,
            deductible_vat=190.00,
            description="Carburant transport routier UE",
        )
    ],
)

xml_str = render_xml(d)
validate_xsd(xml_str)         # raises if invalid
validate_business_rules(d)    # raises if rule violated
```

## Architecture

```
dgfip-h11-validator/
├── xsd/                          # Reconstructed schemas from public DGFiP docs
│   ├── Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0.xsd   (main)
│   ├── commontypes_v1.xsd        (v1.8BIS — ms / NameFree / Street / etc.)
│   ├── vatrefund_v1.xsd          (v1.11BIS — Supplier / EUSupplier / Deduction)
│   └── isotypes_v1.xsd           (v1.3BIS — CountryCode / CurrCode / Language)
├── examples/                     # Official DGFiP XML examples (retranscribed from PDF)
│   ├── example_AT_official.xml
│   └── example_DE_official.xml
├── generator.py                  # dataclasses + Jinja2 template → XML
├── validate.py                   # xmlschema + business-rule validators
├── test_roundtrip.py             # parse → regen → re-validate
├── edge_cases.py                 # 10 edge cases generation
├── test_edge_roundtrip.py        # edge cases round-trip
└── documentation_technique.pdf   # official DGFiP technical doc v1.20bis (25 pages, public)
```

## Documented edge cases & failure modes

The following business-rule subtleties are handled by `validate.py`:

- **Reverse charge** — XSD tolerates `VATAmount=0.00`, but business rules reject (a refund request with no VAT paid has nothing to claim — intra-EU B2B reverse charge means no VAT collected by the supplier).
- **Pro-rata partial deduction** — `DeductibleVATAmount` must equal `ProRataRate × VATAmount` within ±0.05 € tolerance. Out-of-tolerance manual overrides are rejected.
- **Franchise en base** — schema-valid but business-ineligible. Eligibility check is out of XSD scope (must be enforced upstream).
- **GB import post-Brexit** — passes both XSD and rules, although 8th Directive properly covers intra-EU only. The schema supports it.
- **Volume** — 50 operations in one XML: generation + validation under 2 seconds.

## Limits & honest caveats

1. **XSD reconstructed, not official.** The DGFiP does not publish the schema files on its public website — they are only retrievable from the authenticated pro portal. The 4 XSD files included here are reconstructed from the **public 25-page technical documentation PDF** + the two retranscribed official XML examples + EU `taxud:fiscalis` namespace conventions. The reconstruction passes both official examples, which is a strong signal it is correct, but it may diverge from the strict official XSD in minor restrictions (cardinality, enum values for some country-specific sub-codes).
2. **Country-specific sub-code lists** documented as published in a separate distribution — not bundled here. No code/sub-code/country coherence enforcement at validation time.
3. **No upload automation.** This library produces and validates the XML. Uploading to `cfspro.impots.gouv.fr` requires an authenticated session in the user's pro portal and is out of scope.
4. **One acknowledged inconsistency in the official PDF** — the AT example op 1252 has `VATAmount=-120.40` and `DeductibleVATAmount=30.10`, but the doc states `DeductibleVATAmount = ProRataRate × VATAmount` → expected `-30.10`. Our validator surfaces this as a warning. Non-blocking.

## Background — what is the 8ème Directive / 8th Directive?

Under [EU Council Directive 2008/9/EC](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32008L0009), a business established in one EU member state (e.g. France) that has paid VAT on business expenses in another EU member state (e.g. Germany on a trade-show booth, Belgium on hotel nights, Italy on a transport invoice) can claim a refund of that foreign VAT from its **own** tax administration. France's portal for that procedure is `cfspro.impots.gouv.fr`, the dedicated process is named "**H11 — Demande de remboursement de TVA UE**", and the invoice statement must be submitted as a structured XML file in the format documented by the DGFiP under the schema `Releve-de-Factures_RF_Demande-remboursement-TVA8_1.0`.

Filing deadlines: 30 September of year N+1 for VAT paid in year N. No extensions are granted.

## Roadmap

- [ ] Publish to PyPI as `dgfip-h11-validator`
- [ ] CLI distribution via `pipx install dgfip-h11-validator` with `dgfip-h11-validate <file.xml>` and `dgfip-h11-generate <input.json>`
- [ ] Add JSON Schema for the input data structure (so non-Python clients can feed JSON, get XML)
- [ ] Wrap as a Cloudflare Worker / HTTP API for serverless validation
- [ ] Multilingual error messages (French / English)
- [ ] Country sub-code reference data once the official sub-code lists are programmatically accessible

Contributions welcome via PR.

## Contributing

```bash
# Setup dev env
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Run tests
.venv/bin/python test_roundtrip.py
.venv/bin/python test_edge_roundtrip.py

# Lint
.venv/bin/ruff check .
```

Bug reports and PRs welcome. For schema-related issues, please include a minimal failing XML example and the validator output.

## Acknowledgements & sponsor

Initial development funded by [**Eurefund**](https://eurefund.fr) — a self-service SaaS in development for French SMEs to recover foreign EU VAT under the 8th Directive without engaging a tax-recovery firm. If you need a managed service that builds, validates and submits the H11 XML for you, sign up at https://eurefund.fr.

## License

MIT — see [LICENSE](./LICENSE).
