"""Canonical acts and provision references.

The enrichment step stores each law reference as a free-text
``{"provision": ..., "act": ...}`` pair. The same act appears under many
spellings, and the scraper sometimes split a name across both fields or left
only the year in ``act``. This module maps any such pair to a canonical act
and to statute-unit IDs such as ``CONST-1973:art-10A`` or ``CSA-1973:s-13``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Words naming a province or territory. A federal act is never matched when
# one of these is next to its name: "Punjab Civil Servants Act, 1974" is a
# different statute from the federal Civil Servants Act, 1973.
_PROVINCE = (r"(punjab|\bsindh?\b|balu?ochistan|baluchistan|\bn\W{0,3}w\W{0,3}f\W{0,3}p\b|"
             r"north[- ]west frontier|frontier province|khyber|azad|\ba\.?\s*j\.?\s*(?:&\s*)?k\b|"
             r"west pakistan|east pakistan|gilgit|northern areas)")


@dataclass(frozen=True)
class Act:
    id: str
    title: str
    unit_kind: str  # "art", "s", "r" or "fr": what a numbered unit is called in this act
    patterns: tuple[str, ...]  # regexes, all must match the lower-cased reference text
    core: bool = False  # full text is ingested into the corpus
    excludes: tuple[str, ...] = ()  # regexes that rule this act out when found by its name

    @property
    def years(self) -> frozenset[str]:
        """Years in the title. A reference that names a different year, such as
        "Constitution of Pakistan, 1962", is another instrument."""
        return frozenset(re.findall(r"\b(?:1[6-9]|20)\d\d\b", self.title))


def _federal(*patterns: str) -> dict:
    return {"patterns": patterns, "excludes": (_PROVINCE,)}


# Order matters: more specific acts come first.
ACTS: tuple[Act, ...] = (
    # Constitutions other than 1973, before CONST-1973
    Act("AJK-CONST-1974", "Azad Jammu and Kashmir Interim Constitution Act, 1974", "art",
        (r"(azad|\ba\.?\s*j\.?\s*(?:&\s*)?k\b)", r"constitution")),
    Act("CONST-INTERIM-1972", "Interim Constitution of the Islamic Republic of Pakistan, 1972",
        "art", (r"interim constitution",)),
    Act("CONST-1962", "Constitution of the Islamic Republic of Pakistan, 1962", "art",
        (r"constitution", r"\b1962\b")),
    Act("CONST-1956", "Constitution of the Islamic Republic of Pakistan, 1956", "art",
        (r"constitution", r"\b1956\b")),
    # provincial service law, before the federal acts of the same name
    Act("PB-ST-1974", "Punjab Service Tribunals Act, 1974", "s",
        (r"punjab", r"tribunals?\s*act")),
    Act("SD-ST-1973", "Sindh Service Tribunals Act, 1973", "s",
        (r"\bsindh?\b", r"tribunals?\s*act")),
    Act("BL-ST-1974", "Balochistan Service Tribunals Act, 1974", "s",
        (r"balu?ochistan|baluchistan", r"tribunals?\s*act")),
    Act("KPST-1974", "North-West Frontier Province Service Tribunals Act, 1974", "s",
        (r"(frontier province|\bn\W{0,3}w\W{0,3}f\W{0,3}p\b|khyber)", r"tribunal")),
    Act("PB-CSA-1974", "Punjab Civil Servants Act, 1974", "s",
        (r"punjab", r"civil servants\s*act")),
    Act("SD-CSA-1973", "Sindh Civil Servants Act, 1973", "s",
        (r"\bsindh?\b", r"civil servants\s*act")),
    Act("KP-CSA-1973", "North-West Frontier Province Civil Servants Act, 1973", "s",
        (r"(frontier province|\bn\W{0,3}w\W{0,3}f\W{0,3}p\b|khyber)", r"civil servants\s*act")),
    Act("BL-CSA-1974", "Balochistan Civil Servants Act, 1974", "s",
        (r"balu?ochistan|baluchistan", r"civil servants\s*act")),
    Act("AJK-CSA-1976", "Azad Jammu and Kashmir Civil Servants Act, 1976", "s",
        (r"(azad|\ba\.?\s*j\.?\s*(?:&\s*)?k\b)", r"civil servants\s*act")),
    Act("PEEDA-2006", "Punjab Employees Efficiency, Discipline and Accountability Act, 2006", "s",
        (r"efficiency,?\s*discipline\s*(and|&)\s*accountability",)),
    Act("PB-POLICE-ED-1975", "Punjab Police (Efficiency and Discipline) Rules, 1975", "r",
        (r"punjab", r"police", r"(efficiency\s*(and|&)\s*discipline|e\s*&\s*d)")),
    Act("PB-ED-1975", "Punjab Civil Servants (Efficiency and Discipline) Rules, 1975", "r",
        (r"punjab", r"(efficiency\s*(and|&)?\s*discipline|e\s*&\s*d)")),
    Act("SD-ED-1973", "Sindh Civil Servants (Efficiency and Discipline) Rules, 1973", "r",
        (r"\bsindh?\b", r"(efficiency\s*(and|&)?\s*discipline|e\s*&\s*d)")),
    Act("KP-ED-1973",
        "North-West Frontier Province Government Servants (Efficiency and Discipline) Rules, 1973",
        "r", (r"(frontier province|\bn\W{0,3}w\W{0,3}f\W{0,3}p\b|khyber)",
              r"(efficiency\s*(and|&)?\s*discipline|e\s*&\s*d)")),
    Act("WP-ED-1960", "West Pakistan Government Servants (Efficiency and Discipline) Rules, 1960",
        "r", (r"west pakistan", r"(efficiency\s*(and|&)?\s*discipline|e\s*&\s*d)")),
    Act("PB-APT-1974", "Punjab Civil Servants (Appointment and Conditions of Service) Rules, 1974",
        "r", (r"punjab", r"appointments?\s*(and|&)\s*conditions of service")),
    Act("PB-RSO-2000", "Punjab Removal from Service (Special Powers) Ordinance, 2000", "s",
        (r"punjab", r"removal from service")),
    Act("RSO-2000", "Removal from Service (Special Powers) Ordinance, 2000", "s",
        **_federal(r"removal from service",)),
    # federal service law
    Act("STPR-1974", "Service Tribunals (Procedure) Rules, 1974", "r",
        core=True, **_federal(r"tribunals?\s*\(?procedure\)?\s*rules",)),
    Act("STA-1973", "Service Tribunals Act, 1973", "s",
        core=True, **_federal(r"services?\s+tribunals?\s+act",)),
    Act("CS-APPEAL-1977", "Civil Servants (Appeal) Rules, 1977", "r",
        core=True, **_federal(r"civil servants\s*\(appeal\)",)),
    Act("CS-APT-1973", "Civil Servants (Appointment, Promotion and Transfer) Rules, 1973", "r",
        core=True, **_federal(r"(appointment,?\s*(promotion|&)|promotion\s*(and|&)\s*transfer)",)),
    Act("CS-SEN-1993", "Civil Servants (Seniority) Rules, 1993", "r",
        core=True, **_federal(r"civil servants\s*\(seniority\)",)),
    Act("WAPDA-ED-1978", "Pakistan WAPDA Employees (Efficiency and Discipline) Rules, 1978", "r",
        (r"wapda", r"(efficiency|discipline|e\s*&\s*d\b)")),
    Act("WAPDA-1958", "Pakistan Water and Power Development Authority Act, 1958", "s",
        (r"(wapda|water and power development authority)", r"\bact\b")),
    Act("ED-2020", "Civil Servants (Efficiency and Discipline) Rules, 2020", "r",
        core=True, **_federal(r"(efficiency\s*(and|&)\s*discipline|e\s*&\s*d)", r"2020")),
    Act("ED-1973", "Government Servants (Efficiency and Discipline) Rules, 1973", "r",
        core=True, **_federal(r"(efficiency\s*(and|&)\s*discipline|e\s*&\s*d)",)),
    Act("PSP-CCS-1985", "Police Service of Pakistan (Composition, Cadre and Seniority) Rules, 1985",
        "r", (r"police service of pakistan",)),
    Act("CONST-1973", "Constitution of the Islamic Republic of Pakistan, 1973", "art",
        core=True, patterns=(r"constitution",),
        excludes=(_PROVINCE, r"provisional constitution")),
    Act("CSA-1973", "Civil Servants Act, 1973", "s", core=True, **_federal(r"civil servants act",)),
    # general law
    Act("CRPC-1898", "Code of Criminal Procedure, 1898", "s",
        (r"(criminal procedure|\bcr\.?\s*p\.?\s*c\b)",)),
    Act("CPC-1908", "Code of Civil Procedure, 1908", "s",
        (r"(civil procedure|\bc\.?\s*p\.?\s*c\b)",)),
    Act("PPC-1860", "Pakistan Penal Code, 1860", "s", (r"(penal code|\bp\.?\s*p\.?\s*c\b)",)),
    Act("QSO-1984", "Qanun-e-Shahadat Order, 1984", "art", (r"qanun[- ]?e[- ]?shahadat",)),
    Act("EVIDENCE-1872", "Evidence Act, 1872", "s", (r"evidence act",)),
    Act("GCA-1897", "General Clauses Act, 1897", "s", **_federal(r"general clauses",)),
    Act("LIM-1908", "Limitation Act, 1908", "s", **_federal(r"limitation act",)),
    Act("PAA-1952", "Pakistan Army Act, 1952", "s", (r"army act",)),
    Act("FCO-1959", "Frontier Corps Ordinance, 1959", "s", (r"frontier corps",)),
    Act("WPRO-1959", "West Pakistan Rangers Ordinance, 1959", "s", (r"rangers",)),
    Act("CUSTOMS-1969", "Customs Act, 1969", "s", (r"customs act",),
        excludes=(r"(sea|land)\s+customs",)),
    Act("FPSC-1977", "Federal Public Service Commission Ordinance, 1977", "s",
        **_federal(r"public service commission",)),
    Act("ROB-1973", "Rules of Business, 1973", "r", **_federal(r"rules of business",)),
    Act("FR", "Fundamental Rules", "fr", (r"fundamental rules?",)),
    Act("CSR", "Civil Service Regulations", "art", (r"civil service regulations",)),
    Act("PN-WORKMEN-1965",
        "Rules Relating to Workmen of PN Dockyard and other PN Establishments, 1965", "r",
        (r"pn dockyard",)),
    Act("ITO-2001", "Income Tax Ordinance, 2001", "s", (r"income[- ]?tax ordinance", r"2001")),
    Act("ITO-1979", "Income Tax Ordinance, 1979", "s", (r"income[- ]?tax ordinance", r"1979")),
    Act("ITA-1922", "Income Tax Act, 1922", "s", (r"income[- ]?tax act",)),
    Act("SALES-TAX-1990", "Sales Tax Act, 1990", "s", (r"sales tax act",)),
    Act("IRO-1969", "Industrial Relations Ordinance, 1969", "s",
        (r"industrial relations ordinance",)),
    Act("SO-1968",
        "West Pakistan Industrial and Commercial Employment (Standing Orders) Ordinance, 1968", "s",
        (r"standing orders",)),
    Act("LAA-1894", "Land Acquisition Act, 1894", "s", (r"land acquisition act",)),
    Act("URRO-1959", "West Pakistan Urban Rent Restriction Ordinance, 1959", "s",
        (r"urban rent restriction",)),
    Act("SRPO-1979", "Sindh Rented Premises Ordinance, 1979", "s", (r"rented premises",)),
    Act("DP-CR-1958", "Displaced Persons (Compensation and Rehabilitation) Act, 1958", "s",
        (r"displaced persons", r"compensation")),
    Act("DP-LS-1958", "Displaced Persons (Land Settlement) Act, 1958", "s",
        (r"displaced persons", r"land settlement")),
    Act("EVACUEE-1957", "Pakistan (Administration of Evacuee Property) Act, 1957", "s",
        (r"evacuee property",)),
    Act("ARB-1940", "Arbitration Act, 1940", "s", (r"arbitration act",)),
    Act("TPA-1882", "Transfer of Property Act, 1882", "s", (r"transfer of property",)),
    Act("SRA-1877", "Specific Relief Act, 1877", "s", (r"specific relief",)),
    Act("CONTRACT-1872", "Contract Act, 1872", "s", (r"contract act",)),
    Act("REGISTRATION-1908", "Registration Act, 1908", "s", (r"registration act",)),
    Act("ZINA-1979", "Offence of Zina (Enforcement of Hudood) Ordinance, 1979", "s", (r"zina",)),
    Act("HADD-1979", "Prohibition (Enforcement of Hadd) Order, 1979", "art",
        (r"prohibition", r"hadd")),
    Act("PCA-1947", "Prevention of Corruption Act, 1947", "s", (r"prevention of corruption",)),
    Act("NAO-1999", "National Accountability Ordinance, 1999", "s", (r"national accountability",)),
    Act("ATA-1997", "Anti-Terrorism Act, 1997", "s", (r"anti[- ]?terrorism",)),
    Act("ARMS-1965", "Pakistan Arms Ordinance, 1965", "s", (r"arms ordinance",)),
    Act("CNSA-1997", "Control of Narcotic Substances Act, 1997", "s", (r"narcotic substances",)),
    Act("COMPANIES-1984", "Companies Ordinance, 1984", "s", (r"companies ordinance",)),
    Act("COMPANIES-2017", "Companies Act, 2017", "s", (r"companies act",)),
    Act("SC-RULES-1980", "Supreme Court Rules, 1980", "r", (r"supreme court rules",)),
    Act("PB-PREEMPT-1991", "Punjab Pre-emption Act, 1991", "s",
        (r"punjab", r"pre-?\s*emption", r"1991")),
)

ACTS_BY_ID = {a.id: a for a in ACTS}


@dataclass(frozen=True)
class Replacement:
    """One set of rules repealed and replaced by another."""
    old: str
    new: str
    on: str  # ISO date the new rules took effect
    instrument: str


REPLACEMENTS: tuple[Replacement, ...] = (
    Replacement("ED-1973", "ED-2020", "2020-12-11", "S.R.O. 1331(I)/2020"),
)

_UNIT_WORDS = r"(?:fundamental\s+rules?|articles?|sections?|rules?|regulations?|arts?\.|ss?\.)"
# Up to three digits, so the year in "Rules, 1973" is not read as rule 1973.
_NUMBER = r"\d{1,3}(?!\d)(?:-?[A-Z]{1,2})?"
_SUBPARTS = r"(?:\s*\([0-9a-zA-Z]{1,5}\))*"
_UNIT_RE = re.compile(
    rf"(?:{_UNIT_WORDS})\s*(?P<num>{_NUMBER})(?P<sub>{_SUBPARTS})", re.IGNORECASE)
_LIST_RE = re.compile(rf"(?:,|\band\b|&)\s*(?P<num>{_NUMBER})(?P<sub>{_SUBPARTS})", re.IGNORECASE)
_RANGE_RE = re.compile(rf"(?P<a>{_NUMBER})\s+to\s+(?P<b>{_NUMBER})", re.IGNORECASE)
_ORDER_RE = re.compile(r"order\s+(?P<order>[IVXLC]+)\s+rule\s+(?P<rule>\d+)", re.IGNORECASE)


@dataclass
class LawRef:
    """One resolved law reference from a judgment."""

    raw: str
    act_id: str | None
    unit_ids: list[str] = field(default_factory=list)
    subrefs: list[str] = field(default_factory=list)  # e.g. "(3)" for Article 212(3)
    range_end: str | None = None  # set for "Sections 20 to 24A"

    @property
    def resolved(self) -> bool:
        return self.act_id is not None and bool(self.unit_ids)


# A year standing on its own, not part of a date such as 01.03.1999
_YEAR = re.compile(r"(?<![\d./-])((?:1[6-9]|20)\d\d)(?![\d]|[./-]\d)")
# Where the words about an act end in running text
_NAME_END = re.compile(r"[;:]|\.\s|\b(dated|against|vide|read with|whereby|wherein|in appeal|"
                       r"and the|and section|and article|and rule)\b")
_NAME_START = re.compile(r".*(?:[;:]|\.\s)", re.DOTALL)


def _name_region(t: str, start: int, end: int) -> str:
    """The words around an act's name: back to the start of its clause and
    forward to the end of it, so a year or province written elsewhere in the
    sentence does not count."""
    before = t[max(0, start - 60):start]
    if m := _NAME_START.match(before):
        before = before[m.end():]
    after = t[end:end + 70]
    if m := _NAME_END.search(after):
        after = after[:m.start()]
    return before + t[start:end] + after


def resolve_act(text: str) -> Act | None:
    """The act a reference names, or None. An act whose name matches is still
    ruled out when the words around the name give a different year or, for a
    federal act, a province."""
    t = text.lower()
    for act in ACTS:
        found = [re.search(p, t) for p in act.patterns]
        if not all(found):
            continue
        region = _name_region(t, min(m.start() for m in found), max(m.end() for m in found))
        if any(re.search(x, region) for x in act.excludes):
            continue
        years = set(_YEAR.findall(region))
        if act.years and years and not years & act.years:
            continue
        return act
    return None


def normalize_number(num: str) -> str:
    """'10-A' -> '10A', '6-a' -> '6A'."""
    return num.replace("-", "").upper()


def unit_id(act: Act, num: str) -> str:
    return f"{act.id}:{act.unit_kind}-{normalize_number(num)}"


def mentions(text: str, window: int = 100) -> list[str]:
    """Statute-unit ids named in running text such as "under Rule 4(1)(b) of the
    E&D Rules, 1973", in order of first mention. The act is read from the words
    just after each unit number."""
    found: list[str] = []
    for m in _UNIT_RE.finditer(text):
        for unit in resolve(m.group(0), text[m.end():m.end() + window]).unit_ids:
            if unit not in found:
                found.append(unit)
    return found


def resolve(provision: str, act_text: str) -> LawRef:
    """Resolve one ``laws_json`` entry. Both fields are read together because
    the scraper sometimes put the act name in ``provision``."""
    raw = f"{provision or ''} | {act_text or ''}".strip(" |")
    combined = f"{provision or ''} {act_text or ''}"
    act = resolve_act(combined)
    ref = LawRef(raw=raw, act_id=act.id if act else None)
    if act is None:
        return ref

    order = _ORDER_RE.search(combined)
    if order:
        ref.unit_ids.append(f"{act.id}:o-{order['order'].upper()}-r-{order['rule']}")
        return ref

    m = _UNIT_RE.search(provision or "")
    if not m:
        return ref
    ref.unit_ids.append(unit_id(act, m["num"]))
    ref.subrefs.append(m["sub"].replace(" ", ""))

    rest = (provision or "")[m.end():]
    rng = _RANGE_RE.match(f"{m['num']}{rest}".replace("  ", " "))
    if rng:
        ref.range_end = unit_id(act, rng["b"])
        return ref
    for extra in _LIST_RE.finditer(rest):
        ref.unit_ids.append(unit_id(act, extra["num"]))
        ref.subrefs.append(extra["sub"].replace(" ", ""))
    return ref
