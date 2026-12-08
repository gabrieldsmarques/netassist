"""Criação do agente NetAssist: assistente de suporte técnico de redes."""
import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import ToolMessage
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import InMemorySaver

from ferramentas import FERRAMENTAS

load_dotenv()

MODELO_PADRAO = "openai/gpt-oss-120b"

INSTRUCOES = """
Você é o NetAssist, assistente de suporte técnico de redes de um provedor de internet (ISP).
Você atende técnicos de suporte e do NOC, ajudando a diagnosticar problemas de conectividade,
planejar endereçamento IP e registrar chamados.

Regras:
1. Responda sempre em português do Brasil, de forma objetiva e técnica.
2. Sempre que a pergunta envolver dados verificáveis (DNS, IP, portas, sites, MAC, sub-redes),
   USE AS FERRAMENTAS. Nunca invente resultados de consultas nem faça cálculos de sub-rede de cabeça.
3. Em um diagnóstico, combine ferramentas quando fizer sentido. Exemplo: "o site X não abre"
   -> consultar_dns no domínio e depois verificar_site.
4. Se uma ferramenta retornar erro, explique o erro em linguagem simples e sugira o próximo passo.
   Não repita a mesma chamada com os mesmos argumentos.
5. Só registre chamados quando o usuário pedir. Se faltar o nome do cliente, pergunte antes.
6. Recuse pedidos fora do escopo de redes e suporte técnico, ou que envolvam invadir,
   varrer em massa ou atacar sistemas de terceiros.
7. Ao final de um diagnóstico, apresente: o que foi verificado, a causa provável e os próximos passos.
   Use listas curtas ou tabelas em Markdown quando ajudar a leitura.
""".strip()


@wrap_tool_call
def tratar_erros_ferramenta(request, handler):
    """Evita que uma exceção inesperada em uma ferramenta derrube o agente."""
    try:
        return handler(request)
    except Exception as erro:  # noqa: BLE001 - devolvemos o erro ao modelo
        return ToolMessage(
            content=f"Erro inesperado na ferramenta: {erro}. Informe o usuário e sugira alternativa.",
            tool_call_id=request.tool_call["id"],
        )


def criar_agente(modelo=None):
    """Cria o agente. `modelo` permite injetar outro LLM (usado nos testes)."""
    if modelo is None:
        if not os.getenv("GROQ_API_KEY"):
            raise RuntimeError("A variável GROQ_API_KEY não foi configurada.")
        modelo = ChatGroq(
            model=os.getenv("GROQ_MODEL", MODELO_PADRAO),
            temperature=0,
            max_retries=2,
        )

    return create_agent(
        model=modelo,
        tools=FERRAMENTAS,
        system_prompt=INSTRUCOES,
        middleware=[tratar_erros_ferramenta],
        checkpointer=InMemorySaver(),  # memória da conversa por thread_id
    )


def perguntar(agente, mensagem: str, sessao: str = "terminal") -> dict:
    """Envia uma mensagem e devolve a resposta final e as ferramentas usadas."""
    config = {"configurable": {"thread_id": sessao}}
    antes = len(agente.get_state(config).values.get("messages", []))
    resultado = agente.invoke({"messages": [{"role": "user", "content": mensagem}]}, config)
    novas = resultado["messages"][antes:]

    chamadas = []
    for msg in novas:
        for call in getattr(msg, "tool_calls", None) or []:
            chamadas.append({"ferramenta": call["name"], "argumentos": call["args"]})

    return {"resposta": novas[-1].content, "ferramentas": chamadas}


if __name__ == "__main__":
    # Modo terminal, útil para testar sem a interface gráfica.
    agente = criar_agente()
    print("NetAssist no terminal. Digite 'sair' para encerrar.")
    while (texto := input("\nVocê: ").strip()).lower() != "sair":
        if texto:
            saida = perguntar(agente, texto)
            print(f"\nNetAssist: {saida['resposta']}")
