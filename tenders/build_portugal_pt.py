"""Portuguese-language version of the Portugal section: /pt/portugal/ (same pages, cards, tags and finder as /es/portugal/ and /portugal/).

Pages: /pt/portugal/ · /pt/portugal/<nivel>/ · /pt/portugal/<distrito>/ · /pt/portugal/informatica/ · script /assets/portugal-pt.js.
With the header, menu and footer of the Portuguese www (shell.json "pt"), hreflang pt / es / en between the three versions.

How (same as build_italy_it.py): build_portugal.py is loaded a second time (its own copy of build_spain.py); in that copy the Spanish
slot ("es") of every text table is replaced with Portuguese, then its build runs and only the /pt/ pages are kept.
"""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("build_portugal_pt_core", Path(__file__).resolve().parent / "build_portugal.py")
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)
M = C.M

HOME = "/pt/portugal/"
MON_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
CPV_PT = {
    "03": "Produtos agrícolas e da pesca", "09": "Petróleo, combustíveis, eletricidade e energia", "14": "Produtos de minas", "15": "Alimentos e bebidas",
    "16": "Máquinas agrícolas", "18": "Vestuário e calçado", "19": "Couro, têxteis e plásticos", "22": "Impressos e publicações", "24": "Produtos químicos",
    "30": "Máquinas de escritório e computadores", "31": "Máquinas e aparelhos elétricos", "32": "Rádio, televisão e telecomunicações", "33": "Equipamento médico e medicamentos",
    "34": "Veículos e transportes", "35": "Segurança, defesa e combate a incêndios", "37": "Instrumentos musicais, desporto e jogos", "38": "Equipamento de laboratório e ótico",
    "39": "Mobiliário", "41": "Água", "42": "Máquinas industriais", "43": "Máquinas para minas e construção", "44": "Materiais de construção",
    "45": "Obras de construção", "48": "Software e sistemas de informação", "50": "Reparação e manutenção", "51": "Instalação",
    "55": "Hotelaria e restauração", "60": "Serviços de transporte", "63": "Serviços logísticos e de viagem", "64": "Correios e telecomunicações",
    "65": "Serviços públicos (água, gás, eletricidade)", "66": "Serviços financeiros e seguros", "70": "Serviços imobiliários", "71": "Arquitetura e engenharia",
    "72": "Serviços informáticos", "73": "Investigação e desenvolvimento", "75": "Serviços da administração pública", "76": "Serviços da indústria petrolífera",
    "77": "Serviços agrícolas e florestais", "79": "Serviços às empresas", "80": "Educação e formação", "85": "Saúde e ação social",
    "90": "Resíduos, limpeza e ambiente", "92": "Serviços recreativos e culturais", "98": "Outros serviços",
}

S = M.S
S["es"] = dict(S["es"],
    home=HOME, tenders_home="https://www.ullswaterinvestments.com/pt/", crumbs="Ullswater Investments", h_short="Portugal",
    kicker="Concursos públicos em Portugal", new="Novo",
    h1="Todos os concursos públicos abertos em Portugal, dos ministérios à mais pequena freguesia",
    lead=("Todos os dias lemos o Portal BASE, onde todas as entidades adjudicantes portuguesas têm de publicar os seus anúncios de procedimento (publicados "
          "também no Diário da República), e mostramos todos os que continuam em prazo: Estado e SNS, Açores e Madeira, entidades intermunicipais, "
          "municípios e freguesias, com prazo, entidade adjudicante, preço base, código CPV e ligações ao anúncio oficial e às peças do procedimento. Grátis."),
    s_open="concursos abertos hoje", s_nat="concursos do Estado", s_aut="Açores e Madeira", s_loc="locais (intermunicipais, municípios, freguesias)",
    s_soon="terminam nos próximos 7 dias", cta="Ver os {n} concursos abertos →", cta2="Por nível de administração",
    src="Fonte: Portal BASE (IMPIC) – anúncios de procedimento publicados no Diário da República · atualizado a {d}",
    levels_h="Concursos por nível de administração", regions_h="Concursos locais por distrito", open_n="abertos",
    f_lvl="Nível", f_all_lvl="Todos os níveis", f_reg="Distrito", f_all_reg="Todo o país", f_q="Pesquisar",
    f_qph="Palavra-chave, entidade, concelho ou código CPV, p. ex. limpeza, software, Porto…", f_nat="Contrato", f_all_nat="Todos os contratos",
    f_cpv="Setor (CPV)", f_all_cpv="Todos os setores", f_dl="Prazo", f_any="Qualquer prazo", f_d=["Em 7 dias", "Em 15 dias", "Em 30 dias"],
    f_val="Preço base", f_any_val="Qualquer valor", count="concursos com estes filtros", reset="Limpar filtros", more="Ver mais", loading="A carregar os concursos…",
    empty="Nenhum concurso com estes filtros. Experimente outra palavra ou outro distrito.", deadline="Prazo", value="Preço base (sem IVA)",
    portal="Anúncio oficial (BASE) ↗", help="Concorra com o nosso apoio", lvl_h1="Concursos {l}",
    lvl_lead="{n} concursos abertos. {x} Em baixo, os que terminam primeiro; use o motor de pesquisa para filtrar.",
    reg_h1="{r}: concursos públicos abertos",
    reg_lead="{n} concursos abertos dos municípios, freguesias e outras entidades regionais e locais deste distrito ou região autónoma. Os concursos do Estado estão noutra lista.",
    open_finder="Abrir no motor de pesquisa →", in_region="em", band_more="Todos os níveis da administração", about_h="Sobre esta lista",
    about=("Dados do Portal BASE (IMPIC – Instituto dos Mercados Públicos, do Imobiliário e da Construção), que publica os anúncios de procedimento de todas as "
           "entidades adjudicantes portuguesas com o Diário da República (2.ª série). Mostramos concursos públicos, concursos limitados por prévia "
           "qualificação e outros procedimentos com anúncio cujo prazo ainda não terminou; a lista é atualizada todos os dias. Os ajustes diretos e as "
           "consultas prévias sem anúncio não são concursos e não estão incluídos. O nível de administração e o distrito são deduzidos do nome da entidade. "
           "As peças do procedimento estão na plataforma eletrónica de cada entidade (ligação «Peças»). Leia sempre o anúncio oficial e as peças antes de concorrer."),
    why_h="Como a Ullswater o ajuda a ganhar contratos públicos em Portugal",
    why=["<b>Decisão de concorrer em 48 horas.</b> Lemos o programa do procedimento e o caderno de encargos e dizemos-lhe se vale a pena, o que precisa e quais os riscos.",
         "<b>Preparação da proposta.</b> Proposta técnica, estratégia face aos critérios de adjudicação, proposta de preço e documentos para a plataforma eletrónica (DEUCP, declarações).",
         "<b>Parceiros.</b> Encontramos parceiros para agrupamentos de empresas ou subcontratação, também em Espanha, para cumprir os requisitos."],
    title="Concursos públicos em Portugal: {n} abertos por nível de administração | Ullswater Investments",
    ask_ph="Pergunte à IA sobre concursos em Portugal, p. ex. informática dos hospitais do Porto…",
    ask_q=["Concursos de informática em Portugal que terminam este mês", "Limpeza em municípios do distrito do Porto", "Empreitadas acima de 1 milhão no Algarve", "Como concorrer a um concurso público em Portugal?"],
)
LV_PT = {  # key: (h1 after «Concursos», slug, short label, full label)
    "nacional": ("do Estado (administração central, SNS e empresas públicas)", "estado", "Estado", "Estado (administração central, SNS e empresas públicas)"),
    "autonomico": ("das regiões autónomas (Açores e Madeira)", "regioes-autonomas", "Açores e Madeira", "Regiões autónomas (Açores e Madeira)"),
    "diputacion": ("de áreas metropolitanas e entidades intermunicipais", "intermunicipais", "Intermunicipais", "Áreas metropolitanas e entidades intermunicipais"),
    "comarca": ("das freguesias", "freguesias", "Freguesias", "Freguesias"),
    "ayuntamiento": ("dos municípios (câmaras municipais)", "municipios", "Municípios", "Municípios (câmaras municipais)"),
    "otros": ("de outras entidades (universidades, escolas, fundações, empresas públicas)", "outras-entidades", "Outras entidades",
              "Outras entidades (universidades, escolas, fundações, empresas públicas)")}
LV_ES_SLUG = {k: v[3] for k, v in M.LV.items()}
LV_EN_SLUG = {k: v[2] for k, v in M.LV.items()}
for k, (_h, sl, short, lab) in LV_PT.items():
    v = list(M.LV[k])
    v[1], v[3], v[5] = lab, sl, short
    M.LV[k] = tuple(v)
M.LV_LEAD = {k: (v[0], pt) for (k, v), pt in zip(M.LV_LEAD.items(), [
    "Ministérios, direções-gerais, institutos públicos, Forças Armadas e de segurança, o SNS (ULS, hospitais, SPMS), Infraestruturas de Portugal, CP, Águas de Portugal e outras entidades e empresas do Estado.",
    "Os governos regionais dos Açores e da Madeira, as suas secretarias e direções regionais e os serviços regionais de saúde.",
    "As áreas metropolitanas de Lisboa e do Porto, as 21 comunidades intermunicipais (CIM) e os serviços e empresas intermunicipais (água, resíduos, transportes).",
    "As cerca de 3.000 freguesias (juntas de freguesia e uniões de freguesias), o nível mais próximo da administração local.",
    "Os 308 municípios (câmaras municipais), os serviços municipalizados (SMAS) e as empresas municipais.",
    "Universidades, politécnicos, escolas, fundações, misericórdias, associações e outras entidades do setor público."])}
M.LVL_H1_ES = {k: v[0] for k, v in LV_PT.items()}
M.rname = lambda r, lang: M.REGION_EN.get(r, r) if lang == "en" else r
PT_TAG = {"size": {"s": "Pequeno (< 100.000 €)", "m": "Médio (100.000 € – 1 M€)", "l": "Grande (1–5 M€)", "xl": "Muito grande (> 5 M€)"},
          "dl": {"7": "Termina em 7 dias", "15": "Termina em 15 dias", "30": "Termina em 30 dias", "later": "Termina daqui a mais de 30 dias"},
          "funds": {"ngeu": "PRR / Next Generation EU", "eu": "Fundos europeus", "none": "Sem fundos europeus"},
          "lots": {"y": "Dividido em lotes", "n": "Lote único"}, "award": {"price": "Só preço", "quality": "Qualidade e preço"}}
for g, d in PT_TAG.items():
    for k, v in d.items():
        M.TAG[g][k] = (M.TAG[g][k][0], v)
M.TAG["conc"] = (M.TAG["conc"][0], "Concessão")
M.NAT = {k: (v[0], {"works": "Empreitadas", "supplies": "Bens", "services": "Serviços", "other": "Outros"}[k]) for k, v in M.NAT.items()}
M.FLAB["es"] = dict(f_size="Dimensão", f_all_size="Qualquer dimensão", f_proc="Procedimento", f_all_proc="Qualquer procedimento", f_funds="Fundos UE",
                    f_all_funds="Com ou sem", f_lots="Lotes", f_all_lots="Com ou sem", f_award="Adjudicação", f_all_award="Qualquer critério", lots_n="{n} lotes")
C.DOCS["es"] = "Peças do procedimento ↗"
C.REGION_ES.clear()  # district names as they are in Portuguese
TI_SLUG_ES = C.TI["es"]["slug"]
C.TI["es"] = dict(tag="Informática e digital", h1="Concursos de informática, software e serviços digitais em Portugal", slug="informatica",
                  lead="{n} concursos abertos em Portugal de equipamento informático, software, cloud, redes, telecomunicações, dados, cibersegurança e serviços digitais (selecionados pelo código CPV e pelo título).",
                  chip="concursos de informática e digital")
M.JS = M.JS.replace("'Licitación: '", "'Concurso: '")


def _twins(path):
    """/pt/portugal/<slug>/ → (es path, en path)."""
    rest = path[len(HOME):].strip("/")
    es, en = rest, rest
    for k, (_h, sl, _s, _l) in LV_PT.items():
        if rest == sl:
            es, en = LV_ES_SLUG[k], LV_EN_SLUG[k]
    if rest == "informatica":
        es, en = TI_SLUG_ES, "it"
    for r in M.REGION_EN:
        if rest == M.slug(r):
            en = M.slug(M.REGION_EN[r])
    tail = lambda s: s + "/" if s else ""  # noqa: E731
    return "/es/portugal/" + tail(es), "/portugal/" + tail(en)


TEXT_FIX = [("<h1>Licitaciones ", "<h1>Concursos "), ("<title>Licitaciones ", "<title>Concursos "), ('"name": "Licitaciones ', '"name": "Concursos ')]


def build(write, page, ctx):
    """Writes the /pt/portugal/ pages and /assets/portugal-pt.js. ctx = the ctx of build_tenders plus shell (www_shell)."""
    sh = ctx["shell"]() if ctx.get("shell") else None
    if not sh or "pt" not in sh:
        print("Portugal (pt): no Portuguese header in www shell.json, section skipped")
        return
    base = ctx["base"]
    fdate0, cpv0, ask0 = ctx["fdate"], ctx["cpv_label"], ctx["ask"]
    c2 = dict(ctx)
    c2["MON"] = dict(ctx["MON"], es=MON_PT)
    c2["fdate"] = lambda iso, lang: (lambda d: f"{d.day} de {MESES[d.month - 1]} de {d.year}")(__import__("datetime").date.fromisoformat(iso)) if lang == "es" else fdate0(iso, lang)
    c2["cpv_label"] = lambda code, lang: CPV_PT.get(str(code or "")[:2], "") if lang == "es" else cpv0(code, lang)
    c2["CPV"] = {k: (v[0], CPV_PT.get(k, v[1])) for k, v in ctx["CPV"].items()}
    c2["ask"] = lambda lang, qs=None, ph=None, sid="": ask0(lang, qs, ph, sid).replace('/es/"', '/pt/"').replace("Preguntar a la IA", "Perguntar à IA")
    pre, post = sh["es"]["header"].split("<!--LANG-->", 1) if "<!--LANG-->" in sh["es"]["header"] else (sh["es"]["header"], "")
    n = [0]

    def page_pt(lang, title, desc, path, body, alt=None, jsonld=None, robots=None):
        if lang != "es" or not path.startswith(HOME):
            return ""
        html = page("es", title, desc, path, body, None, jsonld, robots)
        es_p, en_p = _twins(path)
        nav = (f'<nav class="lang" aria-label="Idioma"><a href="{path}" hreflang="pt" lang="pt" aria-current="true">PT</a>'
               f'<a href="{es_p}" hreflang="es" lang="es">ES</a><a href="{en_p}" hreflang="en" lang="en">EN</a></nav>')
        i = html.find(pre)
        j = html.find(post, i + len(pre)) if post else i + len(pre)
        if i >= 0 and j >= 0:
            html = html[:i] + sh["pt"]["header"].replace("<!--LANG-->", nav) + html[j + len(post):]
        html = html.replace(sh["es"]["footer"], sh["pt"]["footer"], 1)
        hre = (f'<link rel="alternate" hreflang="pt" href="{base}{path}"><link rel="alternate" hreflang="es" href="{base}{es_p}">'
               f'<link rel="alternate" hreflang="en" href="{base}{en_p}"><link rel="alternate" hreflang="x-default" href="{base}{en_p}">')
        html = html.replace(f'<link rel="canonical" href="{base}{path}">', f'<link rel="canonical" href="{base}{path}">{hre}', 1)
        html = (html.replace('<html lang="es">', '<html lang="pt">', 1).replace('content="es_ES"', 'content="pt_PT"', 1)
                .replace('"inLanguage": "es"', '"inLanguage": "pt"').replace('src="/assets/portugal.js"', 'src="/assets/portugal-pt.js"'))
        for a, b in TEXT_FIX:
            html = html.replace(a, b)
        return html

    def write_pt(path, html, *a):
        if html and path.startswith(HOME):
            n[0] += 1
            write(path, html, *a)

    C.build(write_pt, page_pt, None, c2)
    js = (ctx["site_dir"] / "assets" / "portugal.js").read_text(encoding="utf-8")
    (ctx["site_dir"] / "assets" / "portugal-pt.js").write_text(js, encoding="utf-8")
    print(f"Portugal (pt): {n[0]} Portuguese pages")
