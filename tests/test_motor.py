"""Casos de referência do motor de triagem. Rodar com: python -m pytest -q"""
import pytest

from triagem.motor import classificar, regioes


@pytest.mark.parametrize("ind,exame,origem,cod", [
    ("Dispneia súbita com dor ventilatório-dependente, SpO2 86%. TEP?", "Angio-TC de artérias pulmonares", "", "P0"),
    ("Suspeita de TEP, dispneia súbita", "Angio-TC de artérias pulmonares", "", "P1"),
    ("Hemiparesia esquerda às 15h20 durante diálise", "TC de crânio", "", "P0"),
    ("Dor abdominal intensa persistente sem choque", "TC abdome", "", "P2"),
    ("Dor abdominal intensa, PA 85x50", "TC abdome", "", "P0"),
    ("Hematoma pós biópsia renal, Hb 10,2 para 7,9", "TC abdome", "", "P0"),
    ("Pós-biópsia renal com queda de Hb (11,5-10)", "TC abdome", "", "P1"),
    ("Ca de mama, excluir metástase", "TC crânio", "int", "P3"),
    ("Ca de mama, excluir metástase", "TC crânio", "amb", "P4"),
    ("Pós-op GDP", "TC abdome", "", "?"),
    ("TCE leve, queda da própria altura", "TC crânio", "", "P3"),
])
def test_nivel(ind, exame, origem, cod):
    assert classificar(ind, exame, origem).cod == cod


def test_negacao():
    r = classificar("Cefaleia há 2 dias, sem déficit focal", "TC crânio")
    assert all(c.regra.id != "avc" for c in r.criterios)


def test_protocolo_tep():
    r = classificar("Suspeita de TEP, dispneia súbita", "ANGIOTC VENOSA DE TORAX")
    assert any(a["k"] == "Protocolo" for a in r.alertas)


def test_exame_incoerente():
    r = classificar("AVC? fala embolada", "TC CRÂNIO - OSSOS DA FACE")
    assert any(a["k"] == "Exame incoerente" for a in r.alertas)


def test_decisao_amanha():
    assert classificar("Ca de mama, excluir metástase", "TC crânio", "int").decisao["ex"] == "Sim"
    assert classificar("Dor abdominal intensa persistente", "TC abdome").decisao["ex"] == "Não"


def test_regioes():
    assert regioes("ANGIOTC TÓRAX") == ["angiopulm", "torax"]
    assert "face" in regioes("TC CRÂNIO - OSSOS DA FACE") and "cranio" not in regioes("TC CRÂNIO - OSSOS DA FACE")
