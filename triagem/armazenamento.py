"""Gravação dos registros numa planilha Google, via Apps Script (apps_script/Code.gs).

Variáveis de ambiente:
  SHEETS_WEBHOOK_URL  URL de implantação do App da Web do Apps Script
  SHEETS_TOKEN        token compartilhado, igual à propriedade TOKEN do script
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from .motor import NIV, VERSAO_REGRAS, Resultado

FUSO = ZoneInfo("America/Recife")
TIMEOUT = 25


class ErroArmazenamento(Exception):
    pass


VARIAVEIS = ("SHEETS_WEBHOOK_URL", "SHEETS_TOKEN")


def variaveis_ausentes() -> list[str]:
    return [v for v in VARIAVEIS if not os.environ.get(v, "").strip()]


def configurado() -> bool:
    return not variaveis_ausentes()


def _seguro(v) -> str:
    """Evita que um texto iniciado por = + - @ vire fórmula na planilha."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


def agora() -> str:
    return datetime.now(FUSO).strftime("%d/%m/%Y %H:%M:%S")


def novo_id() -> str:
    return uuid.uuid4().hex[:12]


def linha_registro(res: Resultado, indicacao: str, exame: str, origem: str, modo: str, lote_id: str = "") -> dict:
    return {
        "id": novo_id(),
        "data_hora": agora(),
        "versao_regras": VERSAO_REGRAS,
        "modo": modo,
        "lote_id": lote_id,
        "origem": {"emerg": "Emergência", "int": "Internado", "amb": "Ambulatório"}.get(origem, ""),
        "indicacao": _seguro(indicacao[:4000]),
        "exame": _seguro(exame[:500]),
        "nivel": NIV[res.nivel]["cod"],
        "exame_pode_ficar_amanha": res.decisao["ex"],
        "laudo_pode_esperar": res.decisao["la"],
        "criterios": ", ".join(f"{c.regra.id}:{NIV[c.n]['cod']}" for c in res.criterios),
        "criterio_principal": res.criterios[0].regra.nm if res.criterios else "",
        "alertas": "; ".join(a["k"] for a in res.alertas),
        "falta_no_pedido": "; ".join(res.falta),
        "alternativas": "; ".join(a["o"] for a in res.alternativas),
    }


def _post(payload: dict) -> dict:
    url, token = os.environ.get("SHEETS_WEBHOOK_URL", "").strip(), os.environ.get("SHEETS_TOKEN", "").strip()
    if not (url and token):
        raise ErroArmazenamento("Planilha não configurada.")
    try:
        r = requests.post(url, json={**payload, "token": token}, timeout=TIMEOUT)
        r.raise_for_status()
        dados = r.json()
    except (requests.RequestException, ValueError) as e:
        raise ErroArmazenamento(f"Falha ao gravar na planilha: {e}") from e
    if not dados.get("ok"):
        raise ErroArmazenamento(dados.get("erro", "A planilha recusou o registro."))
    return dados


def registrar(linhas: list[dict]) -> None:
    for i in range(0, len(linhas), 200):
        _post({"acao": "registrar", "linhas": linhas[i:i + 200]})


def avaliar(id_registro: str, concorda: bool, nivel_radiologista: str, funcao: str, comentario: str) -> None:
    _post({
        "acao": "avaliar",
        "id": id_registro,
        "avaliacao": "Concorda" if concorda else "Reclassificado",
        "nivel_radiologista": nivel_radiologista,
        "funcao_avaliador": _seguro(funcao),
        "comentario": _seguro(comentario[:500]),
        "avaliado_em": agora(),
    })


def listar(limite: int = 1000) -> list[dict]:
    url, token = os.environ.get("SHEETS_WEBHOOK_URL", "").strip(), os.environ.get("SHEETS_TOKEN", "").strip()
    if not (url and token):
        raise ErroArmazenamento("Planilha não configurada.")
    try:
        r = requests.get(url, params={"token": token, "acao": "listar", "limite": limite}, timeout=TIMEOUT)
        r.raise_for_status()
        dados = r.json()
    except (requests.RequestException, ValueError) as e:
        raise ErroArmazenamento(f"Falha ao ler a planilha: {e}") from e
    if not dados.get("ok"):
        raise ErroArmazenamento(dados.get("erro", "A planilha recusou a leitura."))
    return dados.get("linhas", [])
