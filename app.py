"""Triagem de TC de urgência pela indicação clínica (protocolo P0–P4).

Aplicação Streamlit. Execução local: streamlit run app.py
"""
from __future__ import annotations

import html
import io

import altair as alt
import pandas as pd
import streamlit as st

from triagem import armazenamento as arm
from triagem.motor import ALT, FONTES, NIV, DEC, REGRAS, VERSAO_REGRAS, classificar, fonte_curta, norm

st.set_page_config(page_title="Triagem de TC de urgência", page_icon="🩻", layout="wide")

CORES = {0: "#B42318", 1: "#C2410C", 2: "#A16207", 3: "#2E7D32", 4: "#1D6FB8", 5: "#5B6570"}
ORIGENS = {"": "Não informada", "emerg": "Emergência", "int": "Internado", "amb": "Ambulatório"}
FUNCOES = ["", "Residente", "Médica(o) radiologista", "Física(o) médica(o)", "Outra função"]

st.markdown(
    """
<style>
.block-container{max-width:1100px;padding-top:2rem}
.band{display:flex;border-radius:14px;overflow:hidden;color:#fff;margin:.5rem 0 1rem}
.band .lv{font:700 56px/1 system-ui,sans-serif;padding:20px 26px;background:rgba(0,0,0,.15);display:flex;align-items:center}
.band .tx{padding:14px 20px}
.band h3{margin:0 0 6px;color:#fff;font-size:26px}
.band p{margin:2px 0;font-size:15px;color:#fff}
.dec{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}
.dec>div{border:2px solid #d5dad8;border-radius:12px;padding:12px 16px}
.dec span{font-size:14px;color:#5b6670;display:block}
.dec strong{font-size:32px;display:block;line-height:1.1}
.dec .nao{border-color:#B42318}.dec .nao strong{color:#B42318}
.dec .sim{border-color:#2E7D32}.dec .sim strong{color:#2E7D32}
.pill{display:inline-block;padding:3px 8px;border-radius:6px;color:#fff;font-weight:600;font-size:13px;margin-right:6px}
.crit{border-top:1px solid #e3e6e8;padding:10px 0}
.crit .q{color:#5b6670;font-size:14px}
.crit mark{background:#fff1a8;padding:0 2px;border-radius:3px}
.src{font-size:13px;color:#5b6670}
@media (max-width:640px){.dec{grid-template-columns:1fr}.band .lv{font-size:40px}}
</style>
""",
    unsafe_allow_html=True,
)


def pill(n: int) -> str:
    cor = CORES[n]
    txt = "#1d1600" if n == 2 else "#fff"
    return f'<span class="pill" style="background:{cor};color:{txt}">{html.escape(NIV[n]["cod"])}</span>'


def link_fonte(chave: str, topico: str | None = None) -> str:
    f = FONTES.get(chave)
    if not f:
        return ""
    nome = html.escape(fonte_curta(chave, topico))
    return f'<a href="{f["u"]}" target="_blank">{nome}</a>' if f.get("u") else nome


def trecho(t: str, pos: int, s: str) -> str:
    a, b = max(0, pos - 40), min(len(t), pos + len(s) + 40)
    return ("…" if a > 0 else "") + html.escape(t[a:pos]) + "<mark>" + html.escape(s) + "</mark>" + html.escape(t[pos + len(s):b]) + ("…" if b < len(t) else "")


def mostrar_resultado(res) -> None:
    n = res.nivel
    N, D = NIV[n], DEC[n]
    cor_txt = "#1d1600" if n == 2 else "#fff"
    st.markdown(
        f'<div class="band" style="background:{CORES[n]}"><div class="lv" style="color:{cor_txt}">{html.escape(N["cod"])}</div>'
        f'<div class="tx"><h3 style="color:{cor_txt}">{html.escape(N["nome"])}</h3>'
        f'<p style="color:{cor_txt}"><b>Tempo-alvo:</b> {html.escape(N["meta"])} · {html.escape(N["acao"])}</p>'
        f'<p style="color:{cor_txt}"><b>Laudo:</b> {html.escape(N["laudo"])}</p></div></div>',
        unsafe_allow_html=True,
    )
    cl = lambda v: "sim" if v == "Sim" else "nao" if v == "Não" else ""  # noqa: E731
    st.markdown(
        f'<div class="dec"><div class="{cl(D["ex"])}"><span>O exame pode ficar para o dia seguinte?</span><strong>{D["ex"]}</strong>{html.escape(D["exD"])}</div>'
        f'<div class="{cl(D["la"])}"><span>O laudo pode esperar?</span><strong>{D["la"]}</strong>{html.escape(D["laD"])}</div></div>',
        unsafe_allow_html=True,
    )
    for nota in res.notas_decisao:
        st.caption(nota)

    if res.criterios:
        st.markdown("#### Critérios identificados no texto")
        for c in res.criterios:
            mot = f" · <b>{html.escape('; '.join(c.motivos))}</b>" if c.motivos else ""
            fontes = " · ".join(link_fonte(k, c.regra.t) for k in c.regra.f)
            st.markdown(
                f'<div class="crit">{pill(c.n)}<b>{html.escape(c.regra.nm)}</b>'
                f'<div class="q">{trecho(res.texto_norm, c.pos, c.trecho)}{mot}</div>'
                f'<div><b>Exame/método:</b> {html.escape(c.regra.pr)}</div><div class="src">Fonte: {fontes}</div></div>',
                unsafe_allow_html=True,
            )
    else:
        st.markdown("#### Nenhum critério encontrado")
        st.write("O texto traz só diagnóstico, CID ou termo genérico. Pela regra operacional, o pedido volta ao solicitante.")

    if res.alternativas:
        st.markdown("#### Antes da TC ou em vez dela")
        st.markdown("\n".join(
            f'- **{html.escape(a["o"])}.** {html.escape(a["q"])} <span class="src">({link_fonte(a["f"], a.get("t"))})</span>'
            for a in res.alternativas), unsafe_allow_html=True)
    if res.alertas:
        st.markdown("#### Alertas sobre o pedido")
        st.markdown("\n".join(
            f'- **{html.escape(a["k"])}:** {html.escape(a["m"])} <span class="src">({link_fonte(a["f"])})</span>'
            for a in res.alertas), unsafe_allow_html=True)
    if res.falta:
        st.markdown("#### Falta no pedido")
        st.markdown("\n".join(f"- {html.escape(f)}" for f in res.falta))


@st.cache_data(ttl=60, show_spinner="Lendo a planilha…")
def _ler(limite: int):
    return arm.listar(limite)


def grafico_niveis(serie_codigos: pd.Series) -> None:
    ordem = [NIV[k]["cod"] for k in NIV]
    cont = serie_codigos.value_counts().reindex(ordem, fill_value=0)
    df = pd.DataFrame({"Nível": ordem, "Pedidos": cont.values, "cor": [CORES[k] for k in NIV]})
    graf = alt.Chart(df).mark_bar().encode(
        x=alt.X("Nível:N", sort=ordem, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Pedidos:Q"),
        color=alt.Color("cor:N", scale=None),
        tooltip=["Nível", "Pedidos"],
    ).properties(height=240)
    st.altair_chart(graf, use_container_width=True)


def aviso_armazenamento() -> None:
    if not arm.configurado():
        faltam = arm.variaveis_ausentes()
        st.info("A planilha de registros não está configurada: as classificações não serão gravadas. "
                f"Variável(is) ausente(s) ou vazia(s) no Render: {', '.join(faltam)}.")


st.title("Triagem de TC de urgência pela indicação clínica")
st.caption(
    "Enquadra o pedido no protocolo P0 a P4, indica se o exame e o laudo podem ficar para o dia seguinte "
    "e mostra a diretriz que sustenta cada critério. A decisão final é do radiologista."
)

aba_um, aba_lote, aba_reg, aba_crit = st.tabs(["Classificar", "Várias indicações", "Registros", "Critérios e referências"])

# ---------------------------------------------------------------- uma indicação
with aba_um:
    with st.form("form_um", clear_on_submit=False):
        ind = st.text_area("Indicação clínica *", height=120,
                           placeholder="Ex.: dispneia súbita com dor ventilatório-dependente, SpO2 86%, PO de gastrectomia. TEP?")
        c1, c2 = st.columns([2, 1])
        exame = c1.text_input("Exame solicitado *", placeholder="Ex.: TC de abdome superior e inferior com contraste")
        origem = c2.selectbox("Origem", list(ORIGENS), format_func=lambda k: ORIGENS[k])
        enviar = st.form_submit_button("Classificar", type="primary")
    st.caption("\\* Campos obrigatórios. Não informe nome, prontuário nem dados que identifiquem o paciente: o texto fica gravado na planilha de registros.")
    aviso_armazenamento()

    if enviar:
        faltando = [nome for nome, v in (("a indicação clínica", ind), ("o exame solicitado", exame)) if not v.strip()]
        if faltando:
            st.error("Informe " + " e ".join(faltando) + ".")
        else:
            res = classificar(ind, exame, origem)
            st.session_state["ultimo"] = {"res": res, "id": None, "avaliado": False}
            if arm.configurado():
                linha = arm.linha_registro(res, ind.strip(), exame.strip(), origem, "unica")
                try:
                    arm.registrar([linha])
                    st.session_state["ultimo"]["id"] = linha["id"]
                    _ler.clear()
                except arm.ErroArmazenamento as e:
                    st.warning(f"Classificação feita, mas não gravada: {e}")

    ult = st.session_state.get("ultimo")
    if ult:
        mostrar_resultado(ult["res"])
        st.divider()
        st.markdown("#### Avaliação do radiologista")
        if not ult["id"]:
            st.caption("Avaliação indisponível: esta classificação não foi gravada na planilha.")
        elif ult["avaliado"]:
            st.success("Avaliação registrada. Obrigado.")
        else:
            st.caption("Registre se concorda com a classificação. As discordâncias são usadas para corrigir os critérios.")
            with st.form("form_aval"):
                a1, a2, a3 = st.columns([1.2, 1.2, 1])
                escolha = a1.radio("Classificação", ["Concordo", "Reclassificar"], horizontal=True)
                novo = a2.selectbox("Nível correto (se reclassificar)", [None] + list(NIV),
                                    format_func=lambda k: "—" if k is None else NIV[k]["nome"])
                funcao = a3.selectbox("Sua função (opcional)", FUNCOES, format_func=lambda k: k or "—")
                coment = st.text_input("Comentário (opcional)", max_chars=500, placeholder="Ex.: queda de Hb não descrita; TEP estável")
                salvar = st.form_submit_button("Salvar avaliação")
            if salvar:
                concorda = escolha == "Concordo" or (novo is not None and novo == ult["res"].nivel)
                if not concorda and novo is None and not coment.strip():
                    st.error("Escolha o nível correto ou escreva um comentário.")
                else:
                    nivel_rad = NIV[ult["res"].nivel]["cod"] if concorda else (NIV[novo]["cod"] if novo is not None else "")
                    try:
                        arm.avaliar(ult["id"], concorda, nivel_rad, funcao, coment.strip())
                        ult["avaliado"] = True
                        _ler.clear()
                        st.rerun()
                    except arm.ErroArmazenamento as e:
                        st.error(str(e))

# ---------------------------------------------------------------- lote
with aba_lote:
    st.markdown("Envie a planilha com as colunas de indicação e de exame, ou cole as duas colunas copiadas do Excel. "
                "Linhas sem exame são ignoradas.")
    arq = st.file_uploader("Planilha (.xlsx ou .csv)", type=["xlsx", "csv"])
    df_in = None
    if arq is not None:
        try:
            df_in = pd.read_csv(arq, sep=None, engine="python") if arq.name.lower().endswith(".csv") else pd.read_excel(arq)
        except Exception as e:  # noqa: BLE001
            st.error(f"Não foi possível ler o arquivo: {e}")
        if df_in is not None:
            cols = list(df_in.columns)
            sug = lambda termo: next((i for i, c in enumerate(cols) if termo in norm(str(c))), 0)  # noqa: E731
            k1, k2 = st.columns(2)
            col_ind = k1.selectbox("Coluna da indicação", cols, index=sug("indica"))
            col_ex = k2.selectbox("Coluna do exame", cols, index=sug("exame"))
            df_in = pd.DataFrame({"indicacao": df_in[col_ind], "exame": df_in[col_ex]})
    colado = st.text_area("Ou cole aqui (indicação e exame separados por tabulação)", height=160,
                          placeholder="Indicação<TAB>Exame")
    origem_lote = st.selectbox("Origem dos pedidos", list(ORIGENS), format_func=lambda k: ORIGENS[k], key="origem_lote")
    aviso_armazenamento()

    if st.button("Classificar todas", type="primary"):
        pares = []
        if df_in is not None:
            pares = [(str(i) if pd.notna(i) else "", str(e) if pd.notna(e) else "") for i, e in zip(df_in["indicacao"], df_in["exame"])]
        elif colado.strip():
            for linha in colado.splitlines():
                partes = [p.strip() for p in linha.split("\t") if p.strip()]
                if partes:
                    pares.append((partes[0], " + ".join(partes[1:])))
        validos = [(i, e) for i, e in pares if i.strip() and e.strip()]
        ignorados = len(pares) - len(validos)
        if not validos:
            st.error("Nenhuma linha com indicação e exame.")
        else:
            lote_id = arm.novo_id()
            linhas, tabela = [], []
            for i, e in validos:
                r = classificar(i, e, origem_lote)
                linhas.append(arm.linha_registro(r, i.strip(), e.strip(), origem_lote, "lote", lote_id))
                tabela.append({
                    "Indicação": i, "Exame": e, "Nível": r.cod,
                    "Exame pode ficar para amanhã?": r.decisao["ex"], "Laudo pode esperar?": r.decisao["la"],
                    "Critério principal": r.criterios[0].regra.nm if r.criterios else "",
                    "Fonte": "; ".join(fonte_curta(k, r.criterios[0].regra.t) for k in r.criterios[0].regra.f) if r.criterios else "",
                    "Antes ou em vez da TC": "; ".join(a["o"] for a in r.alternativas),
                    "Alertas": "; ".join(a["k"] for a in r.alertas),
                    "Falta no pedido": "; ".join(r.falta),
                })
            st.session_state["lote"] = pd.DataFrame(tabela)
            if ignorados:
                st.warning(f"{ignorados} linha(s) sem indicação ou sem exame foram ignoradas.")
            if arm.configurado():
                try:
                    arm.registrar(linhas)
                    _ler.clear()
                    st.success(f"Lote de {len(linhas)} indicações registrado na planilha.")
                except arm.ErroArmazenamento as e:
                    st.warning(f"Lote classificado, mas não gravado: {e}")

    df_lote = st.session_state.get("lote")
    if df_lote is not None:
        hoje = df_lote["Nível"].isin(["P0", "P1", "P2"]).sum()
        espera = df_lote["Nível"].isin(["P3", "P4"]).sum()
        devolve = (df_lote["Nível"] == "?").sum()
        m1, m2, m3 = st.columns(3)
        m1.metric("Fazer hoje (P0–P2)", int(hoje))
        m2.metric("Podem ficar para o dia seguinte (P3–P4)", int(espera))
        m3.metric("Devolver ao solicitante", int(devolve))
        grafico_niveis(df_lote["Nível"])
        st.dataframe(df_lote, use_container_width=True, hide_index=True)
        buf = io.BytesIO()
        df_lote.to_excel(buf, index=False)
        st.download_button("Baixar resultado (.xlsx)", buf.getvalue(), "triagem_lote.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# ---------------------------------------------------------------- registros
with aba_reg:
    if not arm.configurado():
        st.info("A planilha de registros não está configurada.")
    else:
        if st.button("Atualizar"):
            _ler.clear()
        try:
            regs = pd.DataFrame(_ler(2000))
        except arm.ErroArmazenamento as e:
            st.error(str(e))
            regs = pd.DataFrame()
        if regs.empty:
            st.write("Nenhuma classificação registrada ainda.")
        else:
            aval = regs[regs["avaliacao"].astype(str).str.len() > 0]
            conc = (aval["avaliacao"] == "Concorda").mean() * 100 if len(aval) else None
            r1, r2, r3 = st.columns(3)
            r1.metric("Classificações (mais recentes)", len(regs))
            r2.metric("Avaliadas pelo radiologista", len(aval))
            r3.metric("Concordância", f"{conc:.0f}%" if conc is not None else "—")
            grafico_niveis(regs["nivel"])
            if len(aval):
                st.markdown("**Discordâncias** (nível da ferramenta → nível do radiologista)")
                disc = aval[aval["avaliacao"] != "Concorda"]
                st.dataframe(disc[["data_hora", "indicacao", "exame", "nivel", "nivel_radiologista", "comentario"]],
                             use_container_width=True, hide_index=True)
            st.markdown("**Todos os registros**")
            st.dataframe(regs, use_container_width=True, hide_index=True)
            st.download_button("Baixar registros (.csv)", regs.to_csv(index=False).encode("utf-8-sig"),
                               "registros_triagem.csv", "text/csv")

# ---------------------------------------------------------------- critérios
with aba_crit:
    st.markdown("Protocolo institucional com cinco níveis (P0 a P4) e tempos-alvo sugeridos, a validar pela coordenação do serviço. "
                "Regra resumida: se o atraso pode causar morte, sequela ou perda de janela terapêutica, o exame é P0 e não deve ser postergado.")
    niveis = pd.DataFrame([{
        "Nível": NIV[k]["nome"], "Tempo-alvo": NIV[k]["meta"], "Quando": NIV[k]["acao"],
        "Exame pode ficar para amanhã?": DEC[k]["ex"], "Laudo pode esperar?": DEC[k]["la"], "Laudo": NIV[k]["laudo"],
    } for k in NIV])
    st.dataframe(niveis, use_container_width=True, hide_index=True)

    filtro = st.text_input("Filtrar critérios", placeholder="Ex.: TEP, abdome, cefaleia")
    q = norm(filtro)
    regras = pd.DataFrame([{
        "Nível": NIV[r.n]["cod"] + (f" → {NIV[r.up[1]]['cod']} se {r.up[2]}" if r.up else ""),
        "Grupo": r.g, "Critério": r.nm, "Exame / método": r.pr,
        "Antes ou em vez da TC": "; ".join(f"{a['o']}: {a['q']}" for a in ALT.get(r.id, [])),
        "Fonte": "; ".join(fonte_curta(k, r.t) for k in r.f),
    } for r in REGRAS if not q or q in norm(f"{r.nm} {r.g} {r.pr}")])
    st.dataframe(regras, use_container_width=True, hide_index=True)

    st.markdown("#### Achados críticos: comunicação direta à equipe")
    st.markdown(
        "- Hemorragia intracraniana; herniação, hidrocefalia ou efeito de massa significativo\n"
        "- Oclusão arterial cerebral relevante\n- Embolia pulmonar central ou com repercussão\n"
        "- Dissecção ou ruptura de aorta; lesão vascular traumática\n- Sangramento ativo\n"
        "- Isquemia mesentérica; perfuração gastrointestinal; obstrução com estrangulamento\n"
        "- Pneumotórax hipertensivo\n- Mau posicionamento crítico de dispositivo\n- Outra alteração que exija intervenção imediata"
    )
    st.markdown("#### Referências")
    st.markdown("\n".join(f"{i}. {f['c']} {f['u']}" for i, f in enumerate([f for f in FONTES.values() if f.get("u")], 1)))

st.divider()
st.caption(
    f"Ferramenta de apoio à triagem baseada em busca de termos no texto do pedido (regras v{VERSAO_REGRAS}). "
    "Não substitui a avaliação clínica nem a decisão do radiologista. UDI/HC-UFPE."
)
