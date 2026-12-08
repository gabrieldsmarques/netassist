"""Interface gráfica do NetAssist em Streamlit."""
import uuid

import pandas as pd
import streamlit as st

from agente import criar_agente, perguntar
from ferramentas.chamados import ARQUIVO

st.set_page_config(page_title="NetAssist", page_icon="🛜", layout="wide")

EXEMPLOS = [
    "Calcule a sub-rede 192.168.10.77/26",
    "Divida o bloco 100.64.0.0/22 em redes /24 para quatro POPs",
    "O cliente diz que o site ifms.edu.br não abre. Diagnostique.",
    "Quais são os servidores de e-mail (MX) de gmail.com?",
    "De quem é o IP 177.67.80.1?",
    "As portas 443 e 8291 estão abertas em github.com?",
    "De qual fabricante é o MAC 48:8F:5A:11:22:33?",
]


@st.cache_resource
def obter_agente():
    """Cria o agente uma única vez por processo (a memória é separada por sessão)."""
    return criar_agente()


def iniciar_sessao():
    if "sessao" not in st.session_state:
        st.session_state.sessao = str(uuid.uuid4())
        st.session_state.historico = []


def mostrar_ferramentas(ferramentas):
    if ferramentas:
        nomes = ", ".join(f"`{f['ferramenta']}`" for f in ferramentas)
        with st.expander(f"🔧 Ferramentas usadas: {nomes}"):
            st.json(ferramentas)


iniciar_sessao()

# ----- Barra lateral -----
with st.sidebar:
    st.title("🛜 NetAssist")
    st.caption("Assistente de suporte técnico de redes para provedores de internet.")

    st.subheader("Experimente")
    for exemplo in EXEMPLOS:
        if st.button(exemplo, width="stretch"):
            st.session_state.pergunta_exemplo = exemplo

    st.divider()
    if st.button("🗑️ Nova conversa", width="stretch"):
        st.session_state.clear()
        st.rerun()

    st.caption(
        "Ferramentas: cálculo e divisão de sub-redes, DNS, informações de IP, "
        "teste de portas, verificação de sites, fabricante por MAC e registro de chamados."
    )

aba_chat, aba_chamados = st.tabs(["💬 Atendimento", "📋 Chamados registrados"])

# ----- Aba de chat -----
with aba_chat:
    try:
        agente = obter_agente()
    except RuntimeError as erro:
        st.error(f"{erro} Configure a chave no arquivo .env ou nas variáveis do Render.")
        st.stop()

    for item in st.session_state.historico:
        with st.chat_message(item["papel"]):
            st.markdown(item["texto"])
            mostrar_ferramentas(item.get("ferramentas"))

    pergunta = st.chat_input("Descreva o problema ou faça uma pergunta sobre redes...")
    pergunta = pergunta or st.session_state.pop("pergunta_exemplo", None)

    if pergunta:
        st.session_state.historico.append({"papel": "user", "texto": pergunta})
        with st.chat_message("user"):
            st.markdown(pergunta)

        with st.chat_message("assistant"):
            with st.spinner("Analisando..."):
                try:
                    saida = perguntar(agente, pergunta, st.session_state.sessao)
                    texto, ferramentas = saida["resposta"], saida["ferramentas"]
                except Exception as erro:  # noqa: BLE001 - erro de API, rede, limite etc.
                    texto = (
                        "⚠️ Não consegui concluir o atendimento agora. "
                        f"Detalhe técnico: `{type(erro).__name__}: {erro}`"
                    )
                    ferramentas = []
            st.markdown(texto)
            mostrar_ferramentas(ferramentas)

        st.session_state.historico.append(
            {"papel": "assistant", "texto": texto, "ferramentas": ferramentas}
        )

# ----- Aba de chamados -----
with aba_chamados:
    if ARQUIVO.exists():
        tabela = pd.read_csv(ARQUIVO)
        st.dataframe(tabela, width="stretch", hide_index=True)
        st.download_button(
            "⬇️ Baixar CSV", ARQUIVO.read_bytes(), "chamados.csv", "text/csv"
        )
    else:
        st.info("Nenhum chamado registrado ainda. Peça ao agente: \"Abra um chamado para o cliente X\".")
