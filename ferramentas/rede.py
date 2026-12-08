"""Ferramentas de cálculo de endereçamento IP (não dependem de internet)."""
import ipaddress

from langchain_core.tools import tool

LIMITE_SUBREDES = 64
CGNAT = ipaddress.ip_network("100.64.0.0/10")


def _classificar(net) -> str:
    if net.version == 4 and net.subnet_of(CGNAT):
        return "CGNAT / espaço compartilhado (RFC 6598)"
    if net.is_loopback:
        return "loopback"
    if net.is_link_local:
        return "link-local"
    if net.is_private:
        return "privada"
    return "pública"


@tool
def calcular_subrede(rede: str) -> dict | str:
    """
    Calcula os dados de uma rede IPv4 ou IPv6 em notação CIDR ou IP/máscara.
    Exemplos de entrada: "192.168.10.0/24", "10.0.0.50/255.255.255.192", "2804:abcd::/48".
    Retorna endereço de rede, broadcast, máscara, wildcard, faixa de hosts
    utilizáveis, quantidade de hosts e se a rede é privada ou pública.
    Use quando o usuário pedir para calcular, conferir ou explicar uma sub-rede.
    """
    print("@tool: calcular_subrede")
    try:
        net = ipaddress.ip_network(rede.strip(), strict=False)
    except ValueError as erro:
        return f"Erro: rede inválida ({erro}). Use o formato 192.168.0.0/24."

    hosts_total = net.num_addresses
    if net.version == 4 and net.prefixlen < 31:
        primeiro, ultimo = net.network_address + 1, net.broadcast_address - 1
        utilizaveis = hosts_total - 2
    else:  # /31, /32 e IPv6 não reservam rede/broadcast
        primeiro, ultimo = net.network_address, net.broadcast_address
        utilizaveis = hosts_total

    resultado = {
        "versao": f"IPv{net.version}",
        "rede": str(net.network_address),
        "prefixo": f"/{net.prefixlen}",
        "mascara": str(net.netmask),
        "primeiro_host": str(primeiro),
        "ultimo_host": str(ultimo),
        "hosts_utilizaveis": utilizaveis,
        "tipo": _classificar(net),
    }
    if net.version == 4:
        resultado["broadcast"] = str(net.broadcast_address)
        resultado["wildcard"] = str(net.hostmask)
    return resultado


@tool
def dividir_rede(rede: str, novo_prefixo: int) -> dict | str:
    """
    Divide uma rede em sub-redes menores de mesmo tamanho (subnetting).
    Exemplo: rede="10.0.0.0/24", novo_prefixo=26 gera quatro sub-redes /26.
    Use quando o usuário quiser fatiar um bloco em várias redes, por exemplo
    para separar VLANs, clientes ou POPs. Lista no máximo 64 sub-redes.
    """
    print("@tool: dividir_rede")
    try:
        net = ipaddress.ip_network(rede.strip(), strict=False)
        novo_prefixo = int(novo_prefixo)
    except (ValueError, TypeError) as erro:
        return f"Erro: não foi possível dividir a rede ({erro})."

    if not net.prefixlen < novo_prefixo <= net.max_prefixlen:
        return (
            f"Erro: o novo prefixo deve ser maior que /{net.prefixlen} "
            f"e no máximo /{net.max_prefixlen}."
        )

    subredes = net.subnets(new_prefix=novo_prefixo)
    total = 2 ** (novo_prefixo - net.prefixlen)
    lista = []
    for i, sub in enumerate(subredes):
        if i >= LIMITE_SUBREDES:
            break
        lista.append(str(sub))

    return {
        "rede_original": str(net),
        "novo_prefixo": f"/{novo_prefixo}",
        "total_subredes": total,
        "enderecos_por_subrede": 2 ** (net.max_prefixlen - int(novo_prefixo)),
        "subredes": lista,
        "observacao": (
            f"Mostrando apenas as primeiras {LIMITE_SUBREDES}."
            if total > LIMITE_SUBREDES else ""
        ),
    }
