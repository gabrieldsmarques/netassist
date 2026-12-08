"""Ferramentas de registro e consulta de chamados técnicos (arquivo CSV)."""
import csv
from datetime import datetime
from pathlib import Path
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field

ARQUIVO = Path("data/chamados.csv")
CAMPOS = ["id", "data_hora", "cliente", "problema", "diagnostico", "prioridade", "proximos_passos"]


class Chamado(BaseModel):
    cliente: str = Field(description="Nome do cliente ou identificação do circuito")
    problema: str = Field(description="Problema relatado pelo cliente, em uma frase")
    diagnostico: str = Field(description="Resumo do que foi verificado e da causa provável")
    prioridade: Literal["baixa", "média", "alta", "crítica"] = Field(
        description="Prioridade do atendimento"
    )
    proximos_passos: str = Field(description="Ações recomendadas para resolver o problema")


def _ler_chamados() -> list[dict]:
    if not ARQUIVO.exists():
        return []
    with ARQUIVO.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@tool
def registrar_chamado(chamado: Chamado) -> str:
    """
    Registra um chamado técnico com o diagnóstico realizado.
    Use SOMENTE quando o usuário pedir para abrir, registrar ou salvar um chamado.
    Antes de registrar, garanta que o diagnóstico foi feito com as demais ferramentas.
    """
    print("@tool: registrar_chamado")
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        novo_id = len(_ler_chamados()) + 1
        existe = ARQUIVO.exists()
        with ARQUIVO.open("a", encoding="utf-8", newline="") as f:
            escritor = csv.DictWriter(f, fieldnames=CAMPOS)
            if not existe:
                escritor.writeheader()
            escritor.writerow({
                "id": novo_id,
                "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M"),
                **chamado.model_dump(),
            })
    except OSError as erro:
        return f"Erro ao gravar o chamado: {erro}"
    return f"Chamado #{novo_id} registrado para {chamado.cliente} (prioridade {chamado.prioridade})."


@tool
def listar_chamados(cliente: str = "") -> list[dict] | str:
    """
    Lista os chamados registrados. Opcionalmente filtra pelo nome do cliente.
    Use quando o usuário perguntar sobre chamados abertos ou o histórico de um cliente.
    """
    print("@tool: listar_chamados")
    chamados = _ler_chamados()
    if cliente:
        chamados = [c for c in chamados if cliente.lower() in c["cliente"].lower()]
    return chamados or "Nenhum chamado encontrado."
