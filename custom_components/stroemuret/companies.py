"""Netselskaberne og deres tarifkoder.

Lavet af tools/generate_companies.py ud fra Strømuret-appens liste (GridCompany.swift). Ret listen dér.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GridCompany:
    """Et netselskab og de tarifkoder, dets husstandskunder afregnes efter."""

    name: str
    region_da: str
    region_en: str
    area: str  # "DK1" (Vestdanmark) eller "DK2" (Østdanmark)
    gln: str  # netselskabets nummer i Energinets DataHub
    tariff_codes: tuple[str, ...]  # nettarif C til husstande; alle skal findes og lægges sammen
    discount_code: str | None  # eventuel rabat (negativ tarif), som kun gælder i perioder

    @property
    def id(self) -> str:
        return self.gln

    def label(self, danish: bool) -> str:
        region = self.region_da if danish else self.region_en
        return f"{self.name} – {region}" if region else self.name


GRID_COMPANIES: tuple[GridCompany, ...] = (
    GridCompany('Aal El-Net', '', '', 'DK1', '5790001095451', ('AAL-NT-05',), None),
    GridCompany('Dinel', 'Omkring Aarhus, Skanderborg og Odder', 'Around Aarhus, Skanderborg and Odder', 'DK1', '5790000610099', ('TCL<100_02',), None),
    GridCompany('Elinord', 'Frederikshavn og Sæby', 'Frederikshavn and Sæby', 'DK1', '5790001095277', ('43300',), None),
    GridCompany('Elnet Midt', 'Viborg', 'Viborg', 'DK1', '5790001100520', ('T3001',), None),
    GridCompany('Elværk', 'Thy og Mors', 'Thy and Mors', 'DK1', '5790000681358', ('5NCFF',), '5RCFF'),
    GridCompany('FLOW Elnet', 'Svendborg og Sydfyn', 'Svendborg and South Funen', 'DK1', '5790000392551', ('FE1 NT-01',), None),
    GridCompany('Forsyning Elnet', 'Struer', 'Struer', 'DK1', '5790001088309', ('STR-NT-03', 'STR-NT-02'), None),
    GridCompany('Grindsted Elnet', '', '', 'DK1', '5790000681105', ('GEV-NT-01',), None),
    GridCompany('Hammel Elforsyning', '', '', 'DK1', '5790001090166', ('C-Tarif', '50001'), None),
    GridCompany('Hjerting Transformatorforening', '', '', 'DK1', '5790001095376', ('C-Tarif',), None),
    GridCompany('Hurup Elværk Net', '', '', 'DK1', '5790000610839', ('HEV-NT-01T',), None),
    GridCompany('Ikast El Net', '', '', 'DK1', '5790000682102', ('IEV-NT-01',), None),
    GridCompany('Kimbrer Elnet', '', '', 'DK1', '5790001095239', ('C-Tarif',), None),
    GridCompany('Konstant', 'Aarhus, Djursland og Horsens', 'Aarhus, Djursland and Horsens', 'DK1', '5790000704842', ('C_FBTNTR_B',), 'C_FBTNTR_R'),
    GridCompany('L-Net', '', '', 'DK1', '5790001090111', ('3000',), None),
    GridCompany('Læsø Elnet', '', '', 'DK1', '5790001103460', ('43100',), None),
    GridCompany('Midtfyns Elforsyning', 'Ringe og Midtfyn', 'Ringe and Central Funen', 'DK1', '5790001089023', ('TNT15000',), None),
    GridCompany('N1', 'Store dele af Jylland', 'Large parts of Jutland', 'DK1', '5790001089030', ('CD',), None),
    GridCompany('NOE Net', 'Nordvestjylland', 'Northwest Jutland', 'DK1', '5790000395620', ('30030',), None),
    GridCompany('Nord Energi Net', 'Vendsyssel', 'Vendsyssel', 'DK1', '5790000610877', ('TAC',), None),
    GridCompany('RAH Net', 'Ringkøbing og Skjern', 'Ringkøbing and Skjern', 'DK1', '5790000681327', ('RAH-C',), None),
    GridCompany('Ravdex', 'Kerteminde og Nordøstfyn', 'Kerteminde and Northeast Funen', 'DK1', '5790000836727', ('NT-C',), None),
    GridCompany('Sunds Net', '', '', 'DK1', '5790001095444', ('SEF-NT-05',), 'SEF-NT-05R'),
    GridCompany('Tarm Elværk Net', '', '', 'DK1', '5790000706419', ('TEV-NT-01T',), 'TEV-NT-01R'),
    GridCompany('TREFOR El-net', 'Trekantområdet', 'The Triangle Region', 'DK1', '5790000392261', ('C',), None),
    GridCompany('Veksel', 'Langeland', 'Langeland', 'DK1', '5790001088217', ('NT-01',), None),
    GridCompany('Vores Elnet', 'Odense og det meste af Fyn', 'Odense and most of Funen', 'DK1', '5790000610976', ('TNT1009',), None),
    GridCompany('Cerius', 'Sjælland uden for hovedstaden og Lolland-Falster', 'Zealand outside the capital, and Lolland-Falster', 'DK2', '5790000705184', ('30TR_C_ET',), '30RE_C_ET'),
    GridCompany('Elektrus', 'Helsingør', 'Helsingør', 'DK2', '5790000836239', ('6000091',), None),
    GridCompany('Radius', 'København og Nordsjælland', 'Copenhagen and North Zealand', 'DK2', '5790000705689', ('DT_C_01',), None),
    GridCompany('TREFOR El-net Øst', 'Bornholm', 'Bornholm', 'DK2', '5790000706686', ('46',), None),
    GridCompany('Zeanet', 'Slagelse og Korsør', 'Slagelse and Korsør', 'DK2', '5790001089375', ('43110',), None),
)


def company_with_id(company_id: str | None) -> GridCompany | None:
    return next((company for company in GRID_COMPANIES if company.id == company_id), None)
