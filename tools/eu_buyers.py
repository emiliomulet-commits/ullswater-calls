"""Guide 1-2: census of European buyers. Every TED buyer name gets a category and a canonical organisation.

Categories: institucion_ue, agencia_ue, banco_ue, ayuda_exterior_ue (delegations, EEAS, CSDP missions), europeo_no_ue,
otan, gestion_indirecta_ue (third-country authorities that spend EU external aid: CFCU, NAO of the EDF, departments of EU
investments; in scope since 11-12-2026); and, excluded: internacional (Interpol, UN bodies…), nacional.
TED's buyer-legal-type marks some national bodies (Slovenian ministries, Croatian central purchasing…) as EU bodies since
2023, so the category comes from the name, never from that field.
"""
import re

I = re.I
OTAN = re.compile(r"\bnato\b|\bnspa\b|\bncia\b|support and procurement agency|\botan\b|allied command|\bshape\b", I)
NO_UE = re.compile(
    r"council of europe|conseil de l.europe|europarat|consiglio d.europa|european patent (organi[sz]ation|office)|"
    r"\becmwf\b|medium-range weather|eumetsat|european space agency|\besa\b|\bcern\b|nuclear research|\bicmpd\b|"
    r"migration policy development|\bembl\b|molecular biology laboratory|southern observatory|eurocontrol|"
    r"european stability mechanism|\besm\b|\befta\b|free trade association|\bosce\b|security and co-operation in europe|"
    r"\besrf\b|synchrotron radiation facility|european xfel|institut laue|development bank of the council of europe|"
    r"\bceb\b|european bank for reconstruction|\bebrd\b|\biter organization\b|banque de d.veloppement (du )?conseil|"
    r"unified patent court|european school|[ée]cole europ.enne|union for the mediterranean|\bcefta\b|ospar|eiscat|central european free trade|"
    r"european organi[sz]ation for", I)
INTERNAC = re.compile(r"interpol|united nations|\bunops\b|\bundp\b|\bunicef\b|world bank|\boecd\b|international post corporation|"
                      r"railneteurope|red cross|croce rossa|\bwho\b", I)
INDIRECTA = re.compile(r"central finance and contracts unit|\bcfcu\b|\bcfcd\b|central financing and contracting|"
                       r"national authori[sz]ing officer|\bnao\b|department of eu investments|directorate of eu financ|"
                       r"department (for|of) contracting and financing of eu|contracting and financing of eu-funded|department for eu investments|eu integration office|financing and contracting|finance and contracting|"
                       r"eu assistance fund|european union investments|european union and financial assistance|\bdeufa\b|\bdoeui\b|"
                       r"european union and foreign relations|europos socialinio fondo", I)
BANCO = re.compile(r"european investment (bank|fund)|banque europ.enne d.investissement|\beib\b|\beif\b", I)
EXTERIOR = re.compile(r"delegation of the european union|eu delegation|mission of the european union|"
                      r"\b(eucap|euam|eufor|eutm|eulex|eubam|eumm|eunavfor|euleo|eupol|eumpm)\b|european union .{0,40}mission|d.l.gation de l.union|on behalf of|au nom (de|du)|"
                      r"im namen|in nome (di|del)|en nombre de|\beuropeaid\b|\bdg (near|intpa|enest|echo)\b|"
                      r"neighbourhood and enlargement|international partnerships|enlargement and eastern|"
                      r"foreign policy instruments|\bfpi\b|\beuneighbours\b", I)
INSTIT = re.compile(
    r"european commission|commission europ.enne|europ.ische kommission|commissione europea|comisi.n europea|"
    r"european parliament|parlement europ.en|europ.isches parlament|parlamento europeo|"
    r"council of the european union|general secretariat of the council|conseil de l.union|"
    r"court of justice|court of auditors|cour des comptes|economic and social committee|committee of the regions|"
    r"european committee of the regions|european ombudsman|data protection supervisor|external action service|\beeas\b|"
    r"european central bank|banque centrale europ.enne|publications office|joint research centre|\bjrc\b|"
    r"gemeinsame forschungsstelle|centro comune di ricerca|centre commun de recherche|^(the )?european union$|^union europ.enne$|"
    r"comisia europea|europese commissie|komisja europejska|evropsk. komise|euroopan komissio|europeiska kommissionen|"
    r"directorate-general for|cour de justice", I)
AGENCY_WORD = re.compile(r"agency|authority|centre|center|foundation|institute|office|joint undertaking|observatory|"
                         r"college|academy|agence|agentur|agenzia|autorit|fondation|institut|ufficio|bureau|"
                         r"prosecutor|satellite|unit", I)
EU_WORD = re.compile(r"\beurop|\beu\b|\bunion\b|\bunii\b|\beuro", I)
AGENCY_ACR = re.compile(
    r"\b(europol|eurojust|frontex|eppo|satcen|eurofound|cedefop|cepol|euipo|easa|emsa|echa|efsa|ema|enisa|eiopa|esma|"
    r"eba|acer|berec|eu-lisa|euaa|easo|eige|fra|ecdc|eea|gsa|euspa|eda|erca|rea|hadea|cinea|eacea|eismea|easme|inea|"
    r"chafea|f4e|fusion for energy|clean sky|clean aviation|sesar|eurohpc|ela|emcdda|euda|etf|eit|cdt|translation centre|"
    r"srb|single resolution board|amla|eusc|cpvo|community plant variety|cooperation of energy regulators|"
    r"executive agency)\b", I)


def category(name):
    n = (name or "").strip()
    if not n:
        return "nacional"
    if OTAN.search(n):
        return "otan"
    if INDIRECTA.search(n):
        return "gestion_indirecta_ue"
    if INTERNAC.search(n):
        return "internacional"
    if BANCO.search(n):
        return "banco_ue"
    if NO_UE.search(n):
        return "europeo_no_ue"
    if EXTERIOR.search(n):
        return "ayuda_exterior_ue"
    if INSTIT.search(n):
        return "institucion_ue"
    if re.search(r"joint undertaking", n, I) or AGENCY_ACR.search(n) or (AGENCY_WORD.search(n) and EU_WORD.search(n)):
        return "agencia_ue"
    return "nacional"


ACR = re.compile(r"\(([A-Z][A-Za-z0-9\-]{1,12})\)")


def canonical(name):
    """Organisation without its DG or unit: 'European Commission, DG DIGIT - …' → 'European Commission'."""
    n = re.sub(r"\s+", " ", (name or "").strip())
    n = re.sub(r"^(the )", "", n, flags=I)
    n = re.split(r",| - | — | – |/", n)[0].strip()
    return n


def organ(name):
    """The DG, directorate or service when the name gives it."""
    m = re.search(r"\b(DG [A-Z]{2,6}|Directorate[- ]General [^,(]+|JRC|Joint Research Centre|Publications Office|OIB|OIL|PMO|EPSO|OLAF)", name or "")
    return m.group(1).strip() if m else None
