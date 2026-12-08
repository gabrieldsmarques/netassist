# 🛜 NetAssist: agente de suporte técnico de redes

Projeto final da disciplina: aplicação baseada em agente inteligente (Python + LangChain).

- **Aplicação publicada:** https://SEU-APP.onrender.com  <!-- trocar após o deploy -->
- **Repositório:** https://github.com/gabrieldsmarques/netassist
- **Integrantes:** Gabriel da Silva Marques e Luís Felipe Andrade Dias

---

## 1. Finalidade

Em um provedor de internet (ISP), boa parte dos chamados do suporte de 1º nível é resolvida com
diagnósticos repetitivos: conferir DNS, ver se um site ou serviço está no ar, testar uma porta,
calcular uma sub-rede, descobrir de quem é um IP ou qual equipamento tem determinado MAC.
Esses passos ficam espalhados em vários sites e comandos.

O **NetAssist** reúne esses diagnósticos em um único chat. O técnico descreve o problema em linguagem
natural ("o cliente diz que o site X não abre") e o agente decide **quais ferramentas usar**, executa
as consultas reais, interpreta os resultados e sugere os próximos passos. Se o técnico pedir, o agente
também **registra o chamado** com o diagnóstico.

## 2. Arquitetura

```text
Usuário ──► Interface Streamlit (app.py)
                │
                ▼
        Agente LangChain (agente.py)
        create_agent + LLM do Groq + memória por sessão
                │  decide quais tools chamar
                ▼
   ┌────────────┼──────────────────────────────┐
   │ ferramentas/rede.py        (cálculo local) │
   │ ferramentas/diagnostico.py (internet)      │
   │ ferramentas/chamados.py    (CSV)           │
   └────────────────────────────────────────────┘
```

| Componente | Tecnologia |
|---|---|
| Agente | LangChain 1.x (`create_agent`) + LangGraph (`InMemorySaver` para memória) |
| LLM | Groq, modelo `openai/gpt-oss-120b` (configurável por `GROQ_MODEL`) |
| Interface | Streamlit |
| Deploy | Render (Web Service, plano gratuito) |

### Estrutura de pastas

```text
netassist/
├── agente.py               # criação do agente, prompt de sistema e tratamento de erros
├── app.py                  # interface gráfica (Streamlit)
├── ferramentas/
│   ├── __init__.py         # lista FERRAMENTAS entregue ao agente
│   ├── rede.py             # calcular_subrede, dividir_rede
│   ├── diagnostico.py      # consultar_dns, informacoes_ip, verificar_porta, verificar_site, fabricante_mac
│   └── chamados.py         # registrar_chamado, listar_chamados (modelo Pydantic Chamado)
├── .streamlit/config.toml  # tema e modo headless
├── requirements.txt
├── render.yaml             # configuração de deploy no Render
├── .python-version
├── .env.example            # modelo do arquivo .env (sem a chave real)
└── .gitignore
```

## 3. Ferramentas do agente

| Ferramenta | Entrada | O que faz |
|---|---|---|
| `calcular_subrede` | rede (`192.168.1.10/26`) | Rede, broadcast, máscara, wildcard, faixa de hosts, quantidade e tipo (privada, pública, CGNAT) |
| `dividir_rede` | rede e novo prefixo | Faz subnetting: divide um bloco em sub-redes iguais (até 64 listadas) |
| `consultar_dns` | domínio e tipo (A, AAAA, MX, NS, TXT, CNAME, SOA, PTR) | Consulta DNS em 1.1.1.1 e 8.8.8.8; trata NXDOMAIN, ausência de registro e timeout |
| `informacoes_ip` | IP | País, cidade, ASN, organização e provedor (API pública ipwho.is); recusa IPs privados |
| `verificar_porta` | host e lista de portas (máx. 5) | Testa conexão TCP: aberta, fechada ou filtrada, com tempo em ms |
| `verificar_site` | URL | Status HTTP, tempo de resposta, servidor, redirecionamento e validade do certificado TLS |
| `fabricante_mac` | MAC | Fabricante pelo OUI (API pública macvendors.com) |
| `registrar_chamado` | objeto `Chamado` (Pydantic) | Grava cliente, problema, diagnóstico, prioridade e próximos passos em `data/chamados.csv` |
| `listar_chamados` | cliente (opcional) | Lista os chamados registrados, com filtro por cliente |

Cada ferramenta tem uma *docstring* explicando **quando** deve ser usada: é ela que o LLM lê para
escolher a ferramenta. Todas validam a entrada e devolvem mensagens de erro claras em vez de
lançar exceções.

## 4. Como o agente funciona

1. O usuário envia uma mensagem pela interface.
2. O `create_agent` envia ao LLM o **prompt de sistema** (papel de assistente de NOC, regras de uso
   das ferramentas, escopo permitido) junto com a descrição de todas as ferramentas.
3. O LLM responde com uma ou mais **chamadas de ferramenta** (*tool calls*). O LangChain executa
   cada uma e devolve o resultado ao LLM, repetindo o ciclo até o modelo produzir a resposta final.
4. A memória (`InMemorySaver`) guarda o histórico por `thread_id`. Cada aba do navegador recebe um
   identificador próprio, então o agente lembra do contexto da conversa ("e a porta 22 desse mesmo
   host?").
5. A interface mostra a resposta e, em um painel expansível, **quais ferramentas foram chamadas e com
   quais argumentos**, o que deixa o raciocínio do agente transparente.

### Tratamento de erros (em três camadas)

- **Nas ferramentas:** entradas inválidas, domínio inexistente, timeout, porta fechada, API fora do ar
  e limite de requisições viram mensagens descritivas que o LLM explica ao usuário.
- **No agente:** o middleware `tratar_erros_ferramenta` (`@wrap_tool_call`) captura qualquer exceção
  inesperada e a transforma em `ToolMessage`, para o agente não quebrar no meio da conversa.
- **Na interface:** falta de `GROQ_API_KEY`, erro de API ou de rede aparecem como aviso na tela, sem
  derrubar a aplicação.

---

## 5. Tutorial: reproduzindo o projeto

### 5.1 Pré-requisitos

- Python 3.11 ou superior
- Git
- Conta gratuita no [Groq](https://console.groq.com) para gerar a chave de API
- Conta no [GitHub](https://github.com) e no [Render](https://render.com) (para o deploy)

### 5.2 Obter a chave do Groq

1. Acesse https://console.groq.com/keys e faça login.
2. Clique em **Create API Key**, dê um nome (ex.: `netassist`) e copie a chave (começa com `gsk_`).
3. Guarde a chave: ela **não** deve ir para o GitHub.

### 5.3 Execução local

**Windows (PowerShell):**

```powershell
git clone https://github.com/SEU-USUARIO/netassist.git
cd netassist
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
```

**Linux / macOS:**

```bash
git clone https://github.com/SEU-USUARIO/netassist.git
cd netassist
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Abra o arquivo `.env` e cole sua chave:

```env
GROQ_API_KEY=gsk_sua_chave_aqui
GROQ_MODEL=openai/gpt-oss-120b
```

Inicie a interface:

```bash
streamlit run app.py
```

O navegador abre em http://localhost:8501. Para testar o agente só pelo terminal, sem interface:

```bash
python agente.py
```

> Se o PowerShell bloquear o `Activate.ps1`, execute uma vez
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 5.4 Etapas de desenvolvimento (resumo)

1. **Ferramentas:** cada função foi escrita em Python puro, decorada com `@tool` do
   `langchain_core.tools`, com *type hints* (que viram o esquema dos argumentos) e *docstring*
   (que diz ao LLM quando usá-la). Foram testadas isoladamente com `ferramenta.invoke({...})`.
2. **Modelo estruturado:** o chamado usa o modelo Pydantic `Chamado`, com `Literal` na prioridade;
   assim o LLM é obrigado a preencher todos os campos em um formato válido.
3. **Agente:** `create_agent(model, tools, system_prompt, middleware, checkpointer)` em `agente.py`.
   O prompt define o papel, obriga o uso das ferramentas para dados verificáveis e limita o escopo.
4. **Interface:** `app.py` usa `st.chat_message`/`st.chat_input`, guarda o histórico em
   `st.session_state`, cria o agente uma vez com `@st.cache_resource` e mostra as ferramentas usadas.
5. **Deploy:** `render.yaml` + variáveis de ambiente no Render.

### 5.5 Publicar no GitHub

```bash
git init
git add .
git commit -m "NetAssist: agente de suporte de redes"
git branch -M main
git remote add origin https://github.com/SEU-USUARIO/netassist.git
git push -u origin main
```

Confira no GitHub que o arquivo `.env` **não** foi enviado (ele está no `.gitignore`).

### 5.6 Deploy no Render

**Opção A: Blueprint (usa o `render.yaml`)**

1. No painel do Render, clique em **New ➜ Blueprint**.
2. Conecte sua conta do GitHub e selecione o repositório `netassist`.
3. O Render lê o `render.yaml` e pede o valor de `GROQ_API_KEY`: cole sua chave.
4. Clique em **Apply** e aguarde o build (alguns minutos).

**Opção B: Web Service manual**

1. **New ➜ Web Service** ➜ selecione o repositório.
2. Preencha:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`
   - **Instance Type:** Free
3. Em **Environment**, adicione `GROQ_API_KEY` (sua chave), `GROQ_MODEL` (`openai/gpt-oss-120b`) e
   `PYTHON_VERSION` (`3.12.8`).
4. Clique em **Create Web Service**.

Ao terminar, o endereço aparece no topo da página do serviço (ex.: `https://netassist.onrender.com`).

**Observações do plano gratuito:**

- O serviço "dorme" após cerca de 15 minutos sem acesso; o primeiro acesso depois disso demora
  em torno de 1 minuto. **Abra o link alguns minutos antes da apresentação.**
- O disco é temporário: o `data/chamados.csv` é apagado a cada novo deploy ou reinício. Para
  persistência real, o próximo passo seria trocar o CSV por um banco (ex.: PostgreSQL do Render).

### 5.7 Roteiro de testes

| Pedido | Ferramentas esperadas |
|---|---|
| `Calcule a sub-rede 192.168.10.77/26` | `calcular_subrede` |
| `Divida 100.64.0.0/22 em redes /24 para quatro POPs` | `dividir_rede` |
| `O cliente diz que o site ifms.edu.br não abre. Diagnostique.` | `consultar_dns` + `verificar_site` |
| `Quais são os servidores MX de gmail.com?` | `consultar_dns` (MX) |
| `De quem é o IP 8.8.8.8?` | `informacoes_ip` |
| `As portas 443 e 22 estão abertas em github.com?` | `verificar_porta` |
| `De qual fabricante é o MAC 48:8F:5A:11:22:33?` | `fabricante_mac` |
| `Abra um chamado para a Fazenda Boa Vista com esse diagnóstico, prioridade alta` | `registrar_chamado` |
| `Liste os chamados da Fazenda Boa Vista` | `listar_chamados` |
| `Calcule a rede banana/99` | erro tratado em `calcular_subrede` |
| `De quem é o IP 192.168.0.1?` | resposta explicando que é IP privado |
| `Me passe uma receita de bolo` | recusa (fora do escopo) |

### 5.8 Problemas comuns

| Sintoma | Causa / solução |
|---|---|
| "A variável GROQ_API_KEY não foi configurada" | Falta o `.env` local ou a variável no Render |
| `model ... has been decommissioned` ou `does not support tool use` | Troque `GROQ_MODEL` por outro modelo com *tool use* listado em https://console.groq.com/docs/models (ex.: `qwen/qwen3.6-27b` ou `openai/gpt-oss-20b`) |
| `RateLimitError` (429) | Limite do plano gratuito do Groq; aguarde alguns segundos |
| App no Render demora a abrir | Instância gratuita "acordando"; aguarde |
| Chamados sumiram no Render | Disco temporário do plano gratuito (ver 5.6) |

---

## 6. Decisões e dificuldades

- **Escolha do domínio:** suporte técnico de provedor é uma rotina real, repetitiva e com dados
  verificáveis, o que encaixa bem com ferramentas e permite testar o agente com respostas
  objetivamente certas ou erradas.
- **Ferramentas distintas e confiáveis:** cálculo de sub-rede é feito com a biblioteca `ipaddress`,
  e não pelo LLM, porque modelos de linguagem erram aritmética binária. O prompt proíbe calcular "de
  cabeça".
- **CGNAT:** a biblioteca `ipaddress` classifica `100.64.0.0/10` como "não privada"; foi criada uma
  regra própria para identificá-la como espaço compartilhado (RFC 6598), comum em provedores.
- **Segurança:** `verificar_porta` aceita no máximo 5 portas por chamada e o prompt recusa varreduras
  em massa, para a ferramenta não virar um *scanner* de portas.
- **Ping/traceroute ficaram de fora:** exigem ICMP (privilégios de root), indisponível no Render.
  O teste de porta TCP cumpre o papel de "o host responde?".
- **Erros em várias camadas:** ferramentas devolvem texto explicativo, o middleware captura exceções
  inesperadas e a interface trata falhas da API do LLM.
- **Memória por sessão:** `InMemorySaver` com um `thread_id` aleatório por sessão do Streamlit evita
  que dois usuários do app publicado "vejam" a conversa um do outro.
