"""Motor de classificação da triagem de TC de urgência (protocolo P0–P4).

As regras ficam em criterios.json; este módulo só aplica a lógica.
A leitura é feita por busca de termos no texto do pedido, com tratamento
de negações, sinais de instabilidade, queda de Hb e evolução crônica.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

_DADOS = json.loads((Path(__file__).parent / "criterios.json").read_text(encoding="utf-8"))

NIV: dict[int, dict] = {int(k): v for k, v in _DADOS["NIV"].items()}
DEC: dict[int, dict] = {int(k): v for k, v in _DADOS["DEC"].items()}
FONTES: dict[str, dict] = _DADOS["FONTES"]
EX: dict[str, str] = _DADOS["EX"]
ALT: dict[str, list] = _DADOS["ALT"]
ALT_GEST: dict = _DADOS["ALT_GEST"]
ALT_PED: dict = _DADOS["ALT_PED"]
VERSAO_REGRAS = "2.4"


def _re(src: str) -> re.Pattern:
    # re.ASCII reproduz o comportamento de \b, \w e \d do JavaScript
    return re.compile(src, re.ASCII)


INSTAB = _re(_DADOS["INSTAB"])
CRON = _re(_DADOS["CRON"])
ANTIC = _re(_DADOS["ANTIC"])
GEST = _re(_DADOS["GEST"])
PED = _re(_DADOS["PED"])
NEGPRE = _re(_DADOS["NEGPRE"])
NEGPOS = _re(_DADOS["NEGPOS"])
TRAUMA_CTX = _re(r"trauma|politrauma|\btce\b|acidente|queda|atropel|fratura")
INSTAB_SRC = _DADOS["INSTAB"]


@dataclass
class Regra:
    id: str
    n: int
    g: str
    nm: str
    r: re.Pattern
    q: re.Pattern | None
    up: tuple | None  # (regex, nível, motivo, fonte_regex)
    ag: bool
    pr: str
    f: list
    t: str | None
    ex: list


REGRAS: list[Regra] = [
    Regra(
        id=d["id"], n=d["n"], g=d["g"], nm=d["nm"], r=_re(d["r"]),
        q=_re(d["q"]) if d["q"] else None,
        up=(_re(d["up"][0]), d["up"][1], d["up"][2], d["up"][0]) if d["up"] else None,
        ag=d["ag"], pr=d["pr"], f=d["f"], t=d["t"], ex=d["ex"],
    )
    for d in _DADOS["R"]
]
REGRA_POR_ID = {r.id: r for r in REGRAS}


def norm(s: str | None) -> str:
    s = (s or "").lower()
    s = unicodedata.normalize("NFD", s)
    s = re.sub(r"[̀-ͯ]", "", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s*-\s*(?=[a-z])", "-", s)
    return s.strip()


def hit(rx: re.Pattern, t: str):
    """Primeira ocorrência não negada: retorna (posição, trecho) ou None."""
    for m in rx.finditer(t):
        if m.group(0) == "":
            continue
        pre = t[max(0, m.start() - 26):m.start()]
        pos = t[m.end():m.end() + 26]
        if NEGPRE.search(pre) or NEGPOS.match(pos):
            continue
        return (m.start(), m.group(0))
    return None


def _num(x: str) -> float:
    return float(x.replace(",", "."))


def _fmt(v: float) -> str:
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


_PAS = _re(r"\b(pas|pa|pressao arterial|pressao)\s*(sistolica\s*)?(de\s*|=\s*|:\s*)?(\d{2,3})\s*(x|/|mmhg|\b)")
_HB = _re(r"\b(hb|hemoglobina)[^0-9]{0,25}(\d{1,2}(?:[,.]\d)?)\s*(?:->|>>|>|→|para|-|a|ate)\s*(\d{1,2}(?:[,.]\d)?)")


def ler_pas(t: str):
    menor = None
    for m in _PAS.finditer(t):
        v = int(m.group(4))
        if 40 <= v <= 260 and (menor is None or v < menor):
            menor = v
    return menor


def ler_hb(t: str):
    melhor = None
    for m in _HB.finditer(t):
        a, b = _num(m.group(2)), _num(m.group(3))
        if a <= 20 and b <= 20 and a > b:
            d = math.floor((a - b) * 10 + 0.5) / 10
            if melhor is None or d > melhor["d"]:
                melhor = {"a": a, "b": b, "d": d}
    return melhor


def regioes(exame: str) -> list[str]:
    e = norm(exame)
    r: list[str] = []

    def add(k):
        if k not in r:
            r.append(k)

    if not e:
        return r
    angio = "angio" in e
    s = lambda p, txt=e: re.search(p, txt, re.ASCII)  # noqa: E731
    if s(r"ossos da face|orbita|seios|mastoid|\bface\b|\batm\b"):
        add("face")
    if s(r"encefal|cranio") and not s(r"cranio\W*(-\s*)?(ossos da face|orbita)", re.sub(r"encefal\w*", "", e, count=1, flags=re.ASCII)):
        add("cranio")
    if s(r"encefal"):
        add("cranio")
    if s(r"coluna|lombo|sacr|vertebr"):
        add("coluna")
    if s(r"pescoc|cervical") and not s(r"coluna cervical"):
        add("pescoco")
    if angio and s(r"pulmon|protocolo (de |para )?tep"):
        add("angiopulm")
    if angio and s(r"aort"):
        add("angioaorta")
    if angio and s(r"venos"):
        add("angiovenosa")
    if angio and s(r"abdom|mesent|pelve|abdomen"):
        add("angioabd")
    if angio and s(r"torax") and not s(r"aort|venos"):
        add("angiopulm")
        add("torax")
    if not angio and s(r"torax"):
        add("torax")
    if not angio and s(r"abdom|pelve|pelvi|abdomen"):
        add("abdome")
    if s(r"joelho|coxa|perna|braco|antebrac|punho|\bmao\b|\bpe\b|tornozelo|ombro|cotovelo|quadril|coxofemoral|articula|membro|femur|umero"):
        add("membro")
    if angio and s(r"cranio|pescoc|carot"):
        add("cranio")
        add("pescoco")
    return r


@dataclass
class Criterio:
    regra: Regra
    n: int
    pos: int
    trecho: str
    motivos: list = field(default_factory=list)


@dataclass
class Resultado:
    texto_norm: str
    nivel: int = 5
    criterios: list = field(default_factory=list)
    alertas: list = field(default_factory=list)
    falta: list = field(default_factory=list)
    alternativas: list = field(default_factory=list)
    notas_decisao: list = field(default_factory=list)
    pas: int | None = None
    hb: dict | None = None
    vazio: bool = False

    @property
    def cod(self) -> str:
        return NIV[self.nivel]["cod"]

    @property
    def decisao(self) -> dict:
        return DEC[self.nivel]


def classificar(indicacao: str, exame: str = "", origem: str = "") -> Resultado:
    """origem: '' | 'emerg' | 'int' | 'amb'"""
    regs = regioes(exame or "")
    ex_txt = (exame or "").strip()
    t = norm(indicacao)
    out = Resultado(texto_norm=t)
    if len(re.sub(r"[^a-z]", "", t)) < 3:
        out.vazio = True
        return out

    pas, hb = ler_pas(t), ler_hb(t)
    trauma = bool(hit(TRAUMA_CTX, t))
    pas_baixa = pas is not None and (pas < 90 or (trauma and pas < 100))
    instab = bool(hit(INSTAB, t)) or pas_baixa
    out.pas, out.hb = pas, hb

    crits: list[Criterio] = []
    for r in REGRAS:
        h = hit(r.r, t)
        if not h:
            continue
        if r.q and not hit(r.q, t):
            continue
        n, mot = r.n, []
        if r.up and hit(r.up[0], t) and r.up[1] < n:
            n = r.up[1]
            mot.append("elevado por " + r.up[2])
        if r.ag and not instab and n < 3 and CRON.search(t[max(0, h[0] - 30):h[0] + len(h[1]) + 110]):
            n += 1
            mot.append("rebaixado um nível: evolução de semanas/meses")
        if r.id == "rot" and origem == "int":
            n = 3
            mot.append("paciente internado")
        crits.append(Criterio(r, n, h[0], h[1], mot))

    for c in crits:
        r = c.regra
        if pas_baixa and r.up and r.up[1] < c.n and (r.up[3] == INSTAB_SRC or re.search(r"instab|choque|hipotens", r.up[3])):
            c.n = r.up[1]
            c.motivos.append(f"elevado por PAS {pas} mmHg ({'< 100 no trauma' if trauma and pas >= 90 else '< 90'})")
        if hb and hb["d"] >= 2 and r.id in ("sang", "hdig", "poG", "po", "tpel", "poli") and c.n > 0:
            c.n = 0
            c.motivos.append(f"elevado por queda de Hb de {_fmt(hb['a'])} para {_fmt(hb['b'])} g/dL (≥ 2 g/dL)")
        elif hb and hb["d"] < 2 and r.id in ("sang", "hdig"):
            c.motivos.append(f"queda de Hb de {_fmt(hb['d'])} g/dL (< 2 g/dL): sem elevação")

    vistos_grupo = set()
    filtrados = []
    for c in crits:
        if c.regra.id.startswith(("tce", "cef")):
            k = re.sub(r"[A-Z].*$", "", c.regra.id)
            if k in vistos_grupo:
                continue
            vistos_grupo.add(k)
        filtrados.append(c)
    filtrados.sort(key=lambda c: c.n)  # sort estável, como no JavaScript

    urg = [c for c in filtrados if c.n <= 3]
    nu = [c for c in filtrados if c.n == 4]
    if urg:
        out.nivel, out.criterios = urg[0].n, urg
    elif nu:
        out.nivel, out.criterios = 4, nu
    else:
        out.nivel, out.criterios = 5, filtrados

    top = out.criterios[0] if out.criterios else None

    vistos = set()
    for c in out.criterios:
        for a in ALT.get(c.regra.id, []):
            if a["o"] in vistos:
                continue
            if a.get("est") and c.n == 0:
                continue
            if a.get("ins") and c.n > 0:
                continue
            if c.n > out.criterios[0].n + 1:
                continue
            vistos.add(a["o"])
            out.alternativas.append({**a, "de": c.regra.nm})
    gest, ped = bool(hit(GEST, t)), bool(hit(PED, t))
    if gest:
        out.alternativas.insert(0, ALT_GEST)
    if ped:
        out.alternativas.insert(0, ALT_PED)
    if gest:
        out.alertas.append({"k": "Gestante", "m": "US e RM são preferenciais; TC apenas se a informação for essencial e não puder ser obtida por outro método, com protocolo de baixa dose.", "f": "ACOG"})
    if ped:
        out.alertas.append({"k": "Pediátrico / neonatal", "m": "Preferir US ou RM quando responderem à pergunta; se TC, usar protocolo pediátrico de dose.", "f": "GENTLY"})

    ex_n = norm(ex_txt)
    if ex_n:
        usa_contraste = bool(re.search(r"angio|com contraste|contrastad|contraste (iv|venoso|endovenoso)", ex_n)) and "sem contraste" not in ex_n
    else:
        usa_contraste = bool(top and re.search(r"contraste|angio", top.regra.pr, re.I))
    if top and out.nivel <= 1 and usa_contraste:
        out.alertas.append({"k": "Contraste", "m": f"Em {NIV[out.nivel]['cod']} não aguardar creatinina para fazer exame contrastado indicado. O risco de lesão renal associada ao contraste é relevante sobretudo com TFGe < 30 mL/min/1,73 m² ou lesão renal aguda; nesses casos, informar ao radiologista sem atrasar o exame.", "f": "CONTR"})
    elif top and 2 <= out.nivel <= 3 and usa_contraste and not hit(_re(r"creatinin|\bcr\b|tfg|clearance|funcao renal|\bdrc\b|dialis|\bhd\b|transplant|\btx renal"), t):
        out.falta.append("Função renal (creatinina/TFGe) e alergia prévia a contraste")
    if "urgente" in t and out.nivel >= 4:
        out.alertas.append({"k": "Marcado como urgente", "m": "O texto não descreve critério de urgência.", "f": "LOCAL"})

    if regs and top and top.n <= 4:
        ok = any(c.n <= 3 and any(e in regs for e in c.regra.ex) for c in out.criterios) or top.n == 4
        tem_tep = any(c.regra.id in ("tep", "dsub") and c.n <= 2 for c in out.criterios)
        if tem_tep and "angiopulm" not in regs:
            out.alertas.append({"k": "Protocolo", "m": f"Para suspeita de TEP o protocolo é angio-TC de artérias pulmonares (pedido: {ex_txt}).", "f": "PE"})
        elif not ok:
            esperado = " ou ".join(EX[e] for e in top.regra.ex)
            out.alertas.append({"k": "Exame incoerente", "m": f'"{ex_txt}" não responde à suspeita principal ({top.regra.nm.lower()}). Esperado: {esperado}.', "f": "LOCAL"})

    if out.nivel <= 2:
        if not hit(_re(r"\bha\s+\d|\bdesde\b|\d{1,2}\s?h\d{0,2}\b|\d{1,2}:\d{2}|\bhoje\b|\bontem\b|\bhoras?\b|subit|agud|\binicio\b|\bdpo\b|\d+\s*dias"), t):
            out.falta.append("Tempo ou horário de início do quadro")
        if not instab and not hit(_re(r"\bpa\b|\bfc\b|\bsat|spo2|glasgow|\bgcs\b|mmhg|bpm|estavel|hemodinam|taquicard|febre|\bhb\b"), t):
            out.falta.append("Sinais vitais ou estabilidade (PA, FC, SpO2, Glasgow, uso de vasopressor)")
        if any(c.regra.id in ("sang", "hdig", "poG") and c.n <= 2 for c in out.criterios) and not hb and not hit(_re(r"\bhb\s*(de\s*)?\d"), t):
            out.falta.append("Valores de Hb (anterior e atual) para medir a queda")
        neuro_sang = any(re.search(r"Neurol|Hemorr|Trauma", c.regra.g) and c.n <= 2 for c in out.criterios)
        if neuro_sang and not hit(ANTIC, t):
            out.falta.append("Uso de anticoagulante ou antiagregante")

    if out.nivel == 2:
        out.notas_decisao.append("O prazo é de horas, não de dias: se o pedido chegar perto do fim do turno, o exame continua sendo de hoje.")
    if out.nivel == 3 and origem == "emerg":
        out.notas_decisao.append("Paciente na emergência: adiar para o dia seguinte prolonga a permanência; confirmar com a equipe se ele aguarda internado.")
    if out.nivel == 3:
        out.notas_decisao.append("Se a alta ou uma decisão terapêutica depender do resultado hoje, tratar como P2.")
    if out.nivel <= 3:
        out.notas_decisao.append("Achado crítico identificado durante o exame ou a leitura é comunicado na hora, qualquer que seja a prioridade.")
    if out.nivel == 5:
        out.falta.extend(["Hipótese clínica principal", "Sintoma ou evento agudo e quando começou", "Sinais de instabilidade ou deterioração", "Se o resultado muda conduta hoje"])
    elif len(t.split(" ")) < 5:
        out.alertas.append({"k": "Indicação mínima", "m": "O texto é curto demais para sustentar a prioridade com segurança; confirme com o solicitante.", "f": "LOCAL"})
    return out


def fonte_curta(chave: str, topico: str | None = None) -> str:
    f = FONTES.get(chave)
    if not f:
        return ""
    return f["s"] + (f" – {topico}" if chave == "ACR" and topico else "")
