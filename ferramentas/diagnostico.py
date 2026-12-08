"""Ferramentas de diagnóstico que consultam a internet (DNS, IP, portas, HTTP, MAC)."""
import ipaddress
import socket
import ssl
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import dns.exception
import dns.resolver
import dns.reversename
import requests
from langchain_core.tools import tool

TIMEOUT = 5
TIPOS_DNS = {"A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA", "PTR"}
MAX_PORTAS = 5


def _resolvedor() -> dns.resolver.Resolver:
    resolvedor = dns.resolver.Resolver(configure=False)
    resolvedor.nameservers = ["1.1.1.1", "8.8.8.8"]
    resolvedor.lifetime = TIMEOUT
    return resolvedor


@tool
def consultar_dns(dominio: str, tipo: str = "A") -> dict | str:
    """
    Consulta registros DNS de um domínio usando servidores públicos (1.1.1.1 e 8.8.8.8).
    Tipos aceitos: A, AAAA, MX, NS, TXT, CNAME, SOA e PTR.
    Para PTR (DNS reverso), informe um endereço IP no campo dominio.
    Use para diagnosticar problemas de resolução de nomes, e-mail (MX) ou delegação (NS).
    """
    print("@tool: consultar_dns")
    tipo = tipo.upper().strip()
    if tipo not in TIPOS_DNS:
        return f"Erro: tipo '{tipo}' não suportado. Use um destes: {', '.join(sorted(TIPOS_DNS))}."

    alvo = dominio.strip().rstrip(".")
    try:
        if tipo == "PTR":
            alvo = dns.reversename.from_address(alvo).to_text()
        resposta = _resolvedor().resolve(alvo, tipo)
    except dns.resolver.NXDOMAIN:
        return f"O domínio '{dominio}' não existe (NXDOMAIN)."
    except dns.resolver.NoAnswer:
        return f"O domínio '{dominio}' existe, mas não possui registros {tipo}."
    except dns.exception.Timeout:
        return "Erro: tempo esgotado ao consultar os servidores DNS."
    except (ValueError, dns.exception.DNSException) as erro:
        return f"Erro na consulta DNS: {erro}"

    return {
        "consulta": alvo,
        "tipo": tipo,
        "ttl": resposta.rrset.ttl,
        "registros": [r.to_text() for r in resposta],
    }


@tool
def informacoes_ip(ip: str) -> dict | str:
    """
    Retorna informações públicas de um endereço IP: país, cidade, provedor (ISP),
    organização e número do sistema autônomo (ASN).
    Use para descobrir a quem pertence um IP ou de onde vem um acesso.
    Não funciona para IPs privados (ex.: 192.168.x.x, 10.x.x.x, 100.64.x.x).
    """
    print("@tool: informacoes_ip")
    try:
        endereco = ipaddress.ip_address(ip.strip())
    except ValueError:
        return f"Erro: '{ip}' não é um endereço IP válido."

    if not endereco.is_global:
        return (
            f"O IP {endereco} é privado/reservado (não roteável na internet), "
            "por isso não há dados públicos de localização ou provedor."
        )

    try:
        resposta = requests.get(f"https://ipwho.is/{endereco}", timeout=TIMEOUT)
        dados = resposta.json()
    except (requests.RequestException, ValueError) as erro:
        return f"Erro ao consultar o serviço de geolocalização: {erro}"

    if not dados.get("success", False):
        return f"Erro: o serviço não retornou dados ({dados.get('message', 'motivo desconhecido')})."

    conexao = dados.get("connection", {})
    return {
        "ip": dados.get("ip"),
        "pais": dados.get("country"),
        "estado": dados.get("region"),
        "cidade": dados.get("city"),
        "asn": f"AS{conexao.get('asn')}" if conexao.get("asn") else None,
        "organizacao": conexao.get("org"),
        "provedor": conexao.get("isp"),
    }


@tool
def verificar_porta(host: str, portas: list[int]) -> dict | str:
    """
    Testa se portas TCP estão abertas em um host (máximo de 5 portas por chamada).
    Exemplos: portas=[443] para HTTPS, [22] para SSH, [8291] para Winbox (MikroTik).
    Use para verificar se um serviço está acessível a partir da internet.
    Mede também o tempo de conexão em milissegundos.
    """
    print("@tool: verificar_porta")
    if not portas:
        return "Erro: informe ao menos uma porta."
    if len(portas) > MAX_PORTAS:
        return f"Erro: teste no máximo {MAX_PORTAS} portas por vez."

    try:
        ip = socket.gethostbyname(host.strip())
    except socket.gaierror:
        return f"Erro: não foi possível resolver o nome '{host}'."

    resultados = []
    for porta in portas:
        if not 1 <= int(porta) <= 65535:
            resultados.append({"porta": porta, "status": "porta inválida"})
            continue
        inicio = time.perf_counter()
        try:
            with socket.create_connection((ip, int(porta)), timeout=3):
                ms = round((time.perf_counter() - inicio) * 1000, 1)
                resultados.append({"porta": porta, "status": "aberta", "tempo_ms": ms})
        except socket.timeout:
            resultados.append({"porta": porta, "status": "sem resposta (filtrada ou host fora)"})
        except ConnectionRefusedError:
            resultados.append({"porta": porta, "status": "fechada (conexão recusada)"})
        except OSError as erro:
            resultados.append({"porta": porta, "status": f"erro: {erro}"})

    return {"host": host, "ip": ip, "resultados": resultados}


def _validade_certificado(hostname: str, porta: int) -> dict:
    contexto = ssl.create_default_context()
    with socket.create_connection((hostname, porta), timeout=TIMEOUT) as sock:
        with contexto.wrap_socket(sock, server_hostname=hostname) as tls:
            cert = tls.getpeercert()
    expira = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), tz=timezone.utc)
    emissor = dict(item[0] for item in cert.get("issuer", []))
    return {
        "emissor": emissor.get("organizationName") or emissor.get("commonName"),
        "expira_em": expira.strftime("%d/%m/%Y"),
        "dias_restantes": (expira - datetime.now(timezone.utc)).days,
    }


@tool
def verificar_site(url: str) -> dict | str:
    """
    Verifica se um site ou serviço HTTP/HTTPS está no ar.
    Retorna código de status, tempo de resposta, servidor web, URL final
    (após redirecionamentos) e, para HTTPS, o emissor e a validade do certificado.
    Use quando o usuário relatar que um site está fora do ar ou lento.
    """
    print("@tool: verificar_site")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url.strip()

    try:
        inicio = time.perf_counter()
        resposta = requests.get(
            url, timeout=TIMEOUT, allow_redirects=True,
            headers={"User-Agent": "NetAssist/1.0"},
        )
        ms = round((time.perf_counter() - inicio) * 1000)
    except requests.exceptions.SSLError as erro:
        return f"Erro de certificado SSL/TLS em {url}: {erro}"
    except requests.exceptions.ConnectionError:
        return f"O site {url} não respondeu (falha de conexão ou DNS)."
    except requests.exceptions.Timeout:
        return f"O site {url} não respondeu em {TIMEOUT} segundos."
    except requests.RequestException as erro:
        return f"Erro ao acessar {url}: {erro}"

    resultado = {
        "url_final": resposta.url,
        "status": resposta.status_code,
        "situacao": "no ar" if resposta.ok else "respondeu com erro",
        "tempo_resposta_ms": ms,
        "servidor": resposta.headers.get("Server", "não informado"),
    }

    final = urlparse(resposta.url)
    if final.scheme == "https":
        try:
            resultado["certificado"] = _validade_certificado(final.hostname, final.port or 443)
        except (OSError, ssl.SSLError, KeyError, ValueError) as erro:
            resultado["certificado"] = f"não foi possível ler o certificado: {erro}"
    return resultado


@tool
def fabricante_mac(mac: str) -> dict | str:
    """
    Identifica o fabricante de um equipamento a partir do endereço MAC (OUI).
    Aceita formatos como AA:BB:CC:DD:EE:FF, AA-BB-CC-DD-EE-FF ou AABB.CCDD.EEFF.
    Use para identificar dispositivos desconhecidos na rede (ex.: ONU, roteador, câmera).
    """
    print("@tool: fabricante_mac")
    limpo = "".join(c for c in mac if c.isalnum()).upper()
    if len(limpo) < 6 or any(c not in "0123456789ABCDEF" for c in limpo):
        return f"Erro: '{mac}' não parece um endereço MAC válido."

    oui = ":".join(limpo[i:i + 2] for i in range(0, 6, 2))
    try:
        resposta = requests.get(f"https://api.macvendors.com/{oui}", timeout=TIMEOUT)
    except requests.RequestException as erro:
        return f"Erro ao consultar a base de fabricantes: {erro}"

    if resposta.status_code == 404:
        return {"oui": oui, "fabricante": "não encontrado (pode ser um MAC aleatório/privado)"}
    if resposta.status_code == 429:
        return "Erro: limite de consultas do serviço atingido. Tente novamente em alguns segundos."
    if not resposta.ok:
        return f"Erro: o serviço respondeu com status {resposta.status_code}."
    return {"oui": oui, "fabricante": resposta.text.strip()}
