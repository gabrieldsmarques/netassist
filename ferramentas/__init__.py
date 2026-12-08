from ferramentas.chamados import listar_chamados, registrar_chamado
from ferramentas.diagnostico import (
    consultar_dns,
    fabricante_mac,
    informacoes_ip,
    verificar_porta,
    verificar_site,
)
from ferramentas.rede import calcular_subrede, dividir_rede

FERRAMENTAS = [
    calcular_subrede,
    dividir_rede,
    consultar_dns,
    informacoes_ip,
    verificar_porta,
    verificar_site,
    fabricante_mac,
    registrar_chamado,
    listar_chamados,
]
