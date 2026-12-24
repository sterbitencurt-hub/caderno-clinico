import html
import json
import re
import time
from datetime import date, datetime

import pandas as pd
import streamlit as st
from google import genai
from pypdf import PdfReader
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico", layout="wide")

MODELOS_GEMINI = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]

CATEGORIAS_PRESCRICAO_PADRAO = [
    (
        "presc_itens_cuidados_gerais",
        "1. Cuidados gerais e repouso",
        "Ex.: Repouso no leito com cabeceira elevada a 30°; AVP salinizado; SSVV 6/6h; curativos/sondas/fisioterapia",
    ),
    (
        "presc_itens_dieta",
        "2. Dieta",
        "Ex.: Dieta branda, VO / enteral por SNE ou SNG / dieta zero",
    ),
    (
        "presc_itens_hidratacao",
        "3. Hidratação / expansão (se indicado)",
        "Ex.: SF 0,9% ou Ringer lactato, 500 mL, EV, correr em 2h (ou 250 mL/h)",
    ),
    (
        "presc_itens_continuos",
        "4. Medicações de uso contínuo / conciliação",
        "Ex.: Losartana 50 mg, VO, a cada 12h (ajustar conforme quadro clínico e função renal/hepática)",
    ),
    (
        "presc_itens_ev",
        "5. Medicações endovenosas (EV)",
        "Ex.: Piperacilina + tazobactam 4,5 g, diluído em 100 mL SF 0,9%, EV em 30 min, a cada 6h",
    ),
    (
        "presc_itens_vo_outras",
        "6. Medicações via oral (VO) e outras vias",
        "Ex.: Omeprazol 40 mg, VO, 1x/dia em jejum; Enoxaparina 40 mg, SC, 1x/dia",
    ),
    (
        "presc_itens_sintomaticos",
        "7. Sintomáticos / se necessário (SN)",
        "Ex.: Dipirona 1 g, EV, até de 6/6h se dor ou febre (respeitar dose máxima diária e alergias)",
    ),
    (
        "presc_itens_enfermagem",
        "8. Cuidados da enfermagem",
        "Ex.: Controle rigoroso de balanço hídrico e débito urinário (meta >= 0,5 mL/kg/h); mudança de decúbito 2/2h; inspeção de acessos/sondas/curativos",
    ),
]

TITULOS_PRESCRICAO_POR_CHAVE = {
    chave: titulo for chave, titulo, _ in CATEGORIAS_PRESCRICAO_PADRAO
}
PLACEHOLDERS_PRESCRICAO_POR_CHAVE = {
    chave: ph for chave, _, ph in CATEGORIAS_PRESCRICAO_PADRAO
}

# --- FONTES DO SISTEMA (BASE RENAME / SUS E BOAS PRÁTICAS) ---
FONTES_DO_SISTEMA = """
[FONTE DO SISTEMA — RENAME / SUS — DIRETRIZES DE APOIO POSOLÓGICO E DISPONIBILIDADE]
- Finalidade: Apoiar conferência de disponibilidade no SUS (Relação Nacional de Medicamentos Essenciais - RENAME), vias de administração, apresentações usuais e alertas posológicos básicos.
- Regra crítica de uso: A RENAME define a relação de medicamentos essenciais do SUS e orientações gerais, mas doses, ajustes para função renal/hepática, diluições institucionais, alergias e protocolos locais devem SEMPRE ser conferidos no PDF da RENAME anexado, em PCDTs vigentes e na prescrição/protocolo do serviço.
- Exemplos frequentes na atenção hospitalar / SUS (conferir apresentação e dose no PDF anexado):
  - Antimicrobianos comuns: ceftriaxona (EV/IM), ampicilina + sulbactam (EV), piperacilina + tazobactam (EV), metronidazol (EV/VO), ciprofloxacino (VO/EV), claritromicina / azitromicina (VO), vancomicina (EV — monitorar função renal/nível sérico conforme protocolo).
  - Analgésicos / antitérmicos / anti-inflamatórios: dipirona (VO/EV), paracetamol (VO), ibuprofeno (VO), morfina / tramadol (conforme protocolo e analgesia escalonada).
  - Profilaxias e gastroproteção: omeprazol (VO/EV), enoxaparina / heparina não fracionada (SC — avaliar risco de sangramento e clearance de creatinina).
  - Cardiovasculares / metabólicos / respiratórios: losartana, anlodipino, hidroclorotiazida, furosemida (VO/EV), metformina (atenção a IR/sepse/contraste), insulina regular e NPH (SC/EV conforme protocolo), salbutamol / corticoide sistêmico (inalatório/VO/EV conforme diretriz).
  - Hidratação e eletrólitos: soro fisiológico 0,9%, ringer lactato, cloreto de potássio, gluconato de cálcio (corrigir conforme distúrbio eletrolítico e monitorização).
""".strip()

# --- ESTILO EDITORIAL OFF-WHITE + TIEMPOS FONT (SEM QUEBRAR ÍCONES) ---
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;0,6..72,600;1,6..72,400&display=swap');

    :root {
        --bg-offwhite: #F6F4EF;
        --surface-offwhite: #FBF9F5;
        --sidebar-offwhite: #E4DFD4;
        --border-subtle: #D8D2C5;
        --text-ink: #1F1E1C;
        --text-muted: #57534C;
        --accent-editorial: #3B3731;
        --font-tiempos: "Tiempos Text", "Tiempos", "Newsreader", Georgia, "Times New Roman", serif;
    }

    .stApp {
        background-color: var(--bg-offwhite) !important;
        font-size: 1.08rem !important;
    }

    .stApp .stMarkdown,
    .stApp .stText,
    .stApp p,
    .stApp li,
    .stApp label,
    .stApp input,
    .stApp textarea,
    .stApp button,
    .stApp .stAlert,
    .stApp [data-baseweb="tab"] {
        font-family: var(--font-tiempos) !important;
        color: var(--text-ink);
    }

    .stApp .stMarkdown,
    .stApp .stText,
    .stApp p,
    .stApp li,
    .stApp label,
    .stApp input,
    .stApp textarea,
    .stApp button,
    .stApp [data-baseweb="tab"] {
        font-size: 1.06rem !important;
    }

    .stApp h1 { font-size: 2.15rem !important; }
    .stApp h2 { font-size: 1.7rem !important; }
    .stApp h3 { font-size: 1.35rem !important; }

    [data-testid="stIconMaterial"],
    .material-symbols-outlined,
    .material-icons,
    .stExpander summary svg {
        font-family: "Material Symbols Rounded", "Material Symbols Outlined", sans-serif !important;
        font-size: 1.25rem !important;
    }

    [data-testid="stSidebar"] {
        background-color: var(--sidebar-offwhite) !important;
        border-right: 1px solid #C9C2B4 !important;
    }

    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: var(--surface-offwhite) !important;
        border: 1px solid var(--border-subtle) !important;
        border-radius: 8px !important;
    }

    [data-testid="stExpander"] {
        background-color: var(--surface-offwhite) !important;
        border: 1px solid var(--border-subtle) !important;
        border-radius: 8px !important;
    }

    [data-testid="stExpander"] summary {
        padding: 0.6rem 0.9rem !important;
        gap: 0.5rem !important;
        align-items: center !important;
    }

    .stTextInput input, .stTextArea textarea, .stSelectbox div[data-baseweb="select"] > div {
        background-color: #FCFBF8 !important;
        border-color: var(--border-subtle) !important;
        color: var(--text-ink) !important;
        font-size: 1.05rem !important;
    }

    .stButton > button,
    .stButton > button[kind="primary"],
    .stButton > button[kind="secondary"] {
        background-color: var(--surface-offwhite) !important;
        color: var(--text-ink) !important;
        border: 1px solid #BDB5A6 !important;
        border-radius: 6px !important;
        font-weight: 500 !important;
    }

    .stButton > button:hover,
    .stButton > button[kind="primary"]:hover {
        border-color: var(--accent-editorial) !important;
        background-color: #EAE4D7 !important;
        color: var(--text-ink) !important;
    }

    .flashcard-mini {
        background-color: #FCFBF8;
        border: 1px solid #C8C0B0;
        border-left: 4px solid var(--accent-editorial);
        border-radius: 8px;
        padding: 0.78rem 1rem;
        margin: 0.45rem 0 0.65rem 0;
        font-size: 0.9rem !important;
        line-height: 1.46 !important;
    }

    .flashcard-mini p {
        margin: 0 0 0.45rem 0 !important;
        font-size: 0.9rem !important;
    }

    .flashcard-mini ul {
        margin: 0.15rem 0 0 1.1rem !important;
        padding: 0 !important;
    }

    .flashcard-mini li {
        margin-bottom: 0.22rem !important;
        font-size: 0.88rem !important;
        line-height: 1.38 !important;
    }

    .muted-note {
        color: var(--text-muted);
        font-size: 1rem !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- AUTENTICAÇÃO ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("Caderno Clínico — Acesso Restrito")
    senha = st.text_input("Digite sua senha pessoal:", type="password")
    if st.button("Entrar"):
        if senha == st.secrets.get("SENHA_ACESSO", "30150553"):
            st.session_state.autenticado = True
            st.rerun()
        else:
            st.error("Senha incorreta.")
    st.stop()

# --- CONEXÕES: GEMINI E SUPABASE ---
client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
supabase = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])
BUCKET_FOTOS = "fotos-clinicas"

# --- ESTRUTURA DE RODÍZIOS E SUB-RODÍZIOS ---
ESTRUTURA_PADRAO = {
    "1º Ano": {
        "Clínica Médica": ["Enfermaria 2A", "Enfermaria 2D", "Geriatria", "Dermatologia", "Subespecialidades"],
        "Pediatria": ["Enfermaria Geral", "Pronto Atendimento", "Ambulatório", "Neonatologia"],
        "Cirurgia": ["Abdominal", "Metabólica", "Plástica", "Cardio-torácica", "Enfermaria"],
        "Obstetrícia": ["Centro Obstétrico", "Alojamento Conjunto / Enfermaria", "Pré-natal de Alto Risco"],
        "Urgência e Emergência": ["Sala Vermelha", "Observação", "SAMU"],
        "MFC": ["UBS / ESF", "Visita Domiciliar"],
    },
    "2º Ano": {
        "Clínica Médica": ["Enfermaria", "Subespecialidades", "Ambulatório"],
        "Ginecologia": ["Ginecologia Geral", "Mastologia", "Uroginecologia / Endoscopia"],
        "Pediatria": ["Neonatologia", "Enfermaria", "Urgência Pediátrica"],
        "Cirurgia": ["Cirurgia Geral", "Cirurgia do Trauma", "Especialidades Cirúrgicas"],
        "UTI": ["UTI Geral", "UTI Coronariana"],
        "Psiquiatria": ["Enfermaria", "CAPS / Ambulatório", "Emergência Psiquiátrica"],
    },
}


def mesclar_estrutura(salva):
    estrutura = {
        ano_k: {rod_k: list(subs_v) for rod_k, subs_v in rods_d.items()}
        for ano_k, rods_d in ESTRUTURA_PADRAO.items()
    }
    if isinstance(salva, dict):
        excluidos = salva.get("_excluidos", {})
        for ano_k, rods_d in salva.items():
            if ano_k == "_excluidos":
                continue
            estrutura.setdefault(ano_k, {})
            if isinstance(rods_d, dict):
                for rod_k, subs_v in rods_d.items():
                    if isinstance(subs_v, list):
                        lista_limpa = [s for s in subs_v if s]
                        if not lista_limpa and rod_k in ESTRUTURA_PADRAO.get(ano_k, {}):
                            lista_limpa = list(ESTRUTURA_PADRAO[ano_k][rod_k])
                        estrutura[ano_k][rod_k] = lista_limpa
                    else:
                        estrutura[ano_k].setdefault(rod_k, [])
        if isinstance(excluidos, dict):
            for ano_k, rods_d in excluidos.items():
                if isinstance(rods_d, dict):
                    for rod_k, lista_ex in rods_d.items():
                        if ano_k in estrutura and rod_k in estrutura[ano_k] and isinstance(lista_ex, list):
                            estrutura[ano_k][rod_k] = [
                                s for s in estrutura[ano_k][rod_k] if s not in lista_ex
                            ]
    return estrutura


def estrutura_vazia():
    return {
        "pacientes": [],
        "referencias_texto": "",
        "usar_fontes_sistema": True,
        "caderno_erros": [],
        "registro_provas": [],
        "estrutura_subrodizios": mesclar_estrutura(None),
    }


def formatar_rotulo(chave):
    mapa = {
        "nome": "Nome",
        "saps3": "SAPS 3",
        "lista_problemas": "Problemas / Diagnósticos",
        "data_admissao_uti": "Data de admissão",
        "previsao_alta_uti": "Previsão de alta",
        "motivo_permanencia": "Motivo de permanência",
        "dva": "DVA",
        "dieta": "Dieta",
        "dialise": "Diálise",
        "sedacao": "Sedação",
        "data_cateter": "Data do cateter",
        "sitio_cateter": "Sítio do cateter",
        "sonda_vesical": "Sonda vesical",
        "profilaxia_tev": "Profilaxia TEV",
        "cateter_central": "Cateter central",
        "profilaxia_lamg": "Profilaxia LAMG",
        "nivel_mobilidade": "Mobilidade",
        "limite_terapeutico": "Limite terapêutico",
        "meta_dieta_alcancada": "Meta de dieta alcançada",
        "suporte_respiratorio": "Suporte respiratório",
        "indicacao_troca_cateter": "Indicação de troca de cateter",
        "motivo_manutencao_cateter": "Motivo de manutenção do cateter",
    }
    return mapa.get(chave) or chave.replace("_", " ").capitalize()


def formatar_valor_simples(valor):
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, list):
        itens = [formatar_valor_simples(v) for v in valor if formatar_valor_simples(v)]
        return ", ".join(itens)
    if isinstance(valor, dict):
        return " | ".join(
            f"{formatar_rotulo(k)}: {formatar_valor_simples(v)}"
            for k, v in valor.items()
            if formatar_valor_simples(v)
        )
    return str(valor).strip()


def formatar_campo_clinico(conteudo):
    if not conteudo:
        return ""
    if isinstance(conteudo, str):
        return conteudo.strip()
    if isinstance(conteudo, list):
        return "\n".join(f"• {formatar_valor_simples(item)}" for item in conteudo if formatar_valor_simples(item))
    if isinstance(conteudo, dict):
        linhas = []
        for chave, valor in conteudo.items():
            rotulo = formatar_rotulo(chave)
            if isinstance(valor, list):
                linhas.append(f"{rotulo}:")
                linhas.extend(f"  • {formatar_valor_simples(sub)}" for sub in valor if formatar_valor_simples(sub))
            else:
                val_txt = formatar_valor_simples(valor)
                if val_txt:
                    linhas.append(f"{rotulo}: {val_txt}")
        return "\n".join(linhas)
    return str(conteudo).strip()


def extrair_identificacao_limpa(identificacao):
    if isinstance(identificacao, dict):
        nome = str(identificacao.get("nome") or identificacao.get("identificacao") or "").strip() or "Paciente Importado"
        saps = str(identificacao.get("saps3") or "").strip()
        return f"{nome} (SAPS 3: {saps})" if saps else nome
    return formatar_valor_simples(identificacao) or "Paciente Importado"


def migrar_evolucoes(paciente):
    if isinstance(paciente.get("evolucoes_lista"), list) and paciente["evolucoes_lista"]:
        return paciente["evolucoes_lista"]
    raw = (paciente.get("evolucao_livre") or "").strip()
    if not raw:
        return []
    lista = []
    for idx, b in enumerate(re.split(r"\n\s*\n+", raw)):
        b = b.strip()
        if not b:
            continue
        m = re.match(r"^\[([^\]]+)\]\s*(.*)$", b, flags=re.S)
        dt_str, txt_str = (m.group(1).strip(), m.group(2).strip()) if m else ("Registro anterior", b)
        lista.append({
            "id": f"evo_{idx}_{datetime.utcnow().timestamp()}".replace(".", "_"),
            "data_hora": dt_str,
            "texto": txt_str,
        })
    return lista


def sincronizar_texto_evolucoes(paciente):
    partes = [
        f"[{item.get('data_hora', '').strip()}] {item.get('texto', '').strip()}"
        if item.get("data_hora")
        else item.get("texto", "").strip()
        for item in paciente.get("evolucoes_lista", [])
        if item.get("texto", "").strip()
    ]
    paciente["evolucao_livre"] = "\n\n".join(partes)


def normalizar_texto_prescricao(texto):
    s = re.sub(r"\s{2,}", " ", str(texto or "")).strip()
    if not s:
        return ""
    s = re.sub(r"\bCPR\b", "comprimido", s, flags=re.I)
    s = re.sub(r"\bCAP\b", "cápsula", s, flags=re.I)
    s = re.sub(r"\bAMP\b", "ampola", s, flags=re.I)
    s = re.sub(r"\bFR\b", "frasco", s, flags=re.I)
    s = re.sub(r"\bBSN\b", "", s, flags=re.I)
    s = re.sub(r",\s+", " ", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    preservar_lower = {
        "mg": "mg", "mcg": "mcg", "ml": "mL", "g": "g", "ui": "UI",
        "vo": "VO", "ev": "EV", "iv": "IV", "sc": "SC", "im": "IM",
        "sn": "SN", "sf": "SF", "sg": "SG", "rl": "RL", "sne": "SNE",
        "sng": "SNG", "ssvv": "SSVV",
    }

    def _repl_token(match):
        tok = match.group(0)
        low = tok.lower()
        if low in preservar_lower:
            return preservar_lower[low]
        if len(tok) >= 2 and tok.isupper():
            return low
        return tok

    s = re.sub(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", _repl_token, s)
    s = re.sub(
        r"(\d)(mg/g|mcg|mg|ml|g)\b",
        lambda m: f"{m.group(1)} {'mL' if m.group(2).lower() == 'ml' else m.group(2).lower()}",
        s,
        flags=re.I,
    )
    return s[0].upper() + s[1:] if s else ""


def migrar_prescricao_itens(paciente):
    chaves_padrao = [c for c, _, _ in CATEGORIAS_PRESCRICAO_PADRAO]
    for chave in chaves_padrao:
        if not isinstance(paciente.get(chave), list):
            paciente[chave] = []
    ordem_atual = paciente.get("presc_ordem_topicos")
    if not isinstance(ordem_atual, list) or not ordem_atual:
        paciente["presc_ordem_topicos"] = list(chaves_padrao)
    else:
        limpa_ordem = [k for k in ordem_atual if k in TITULOS_PRESCRICAO_POR_CHAVE]
        for k in chaves_padrao:
            if k not in limpa_ordem:
                limpa_ordem.append(k)
        paciente["presc_ordem_topicos"] = limpa_ordem
    if not isinstance(paciente.get("presc_cabecalho"), dict):
        paciente["presc_cabecalho"] = {
            "nome_completo": paciente.get("identificacao", ""),
            "prontuario": "",
            "nascimento_idade": "",
            "unidade_leito": f"{paciente.get('rodizio', '')} - {paciente.get('subrodizio', '')}".strip(" -"),
            "data_internacao": "",
            "peso": "",
            "alergias": "Sem alergias conhecidas",
            "data_hora_prescricao": datetime.now().strftime("%d/%m/%Y – %H:%M"),
        }


def _limpar_item_prescricao(texto):
    s = normalizar_texto_prescricao(re.sub(r"^\s*(?:•|-|\*|\d+[.)])\s*", "", str(texto or "")).strip())
    if s and s[-1] not in ".!?":
        s += "."
    return s


def montar_modelo_prescricao(paciente):
    migrar_prescricao_itens(paciente)
    blocos_md, blocos_texto = [], []
    for chave_lista in paciente.get("presc_ordem_topicos", []):
        titulo = TITULOS_PRESCRICAO_POR_CHAVE.get(chave_lista, formatar_rotulo(chave_lista))
        itens_brutos = [str(x).strip() for x in paciente.get(chave_lista, []) if str(x).strip()]
        if itens_brutos:
            itens_limpos = [_limpar_item_prescricao(x) for x in itens_brutos]
            blocos_md.append(f"**{titulo}**\n" + "\n".join(f"- {item}" for item in itens_limpos))
            blocos_texto.append(f"{titulo}:\n" + "\n".join(f"  - {item}" for item in itens_limpos))
    return "\n\n".join(blocos_md), "\n\n".join(blocos_texto)


def combinar_prescricao_para_analise(paciente):
    _, texto_estruturado = montar_modelo_prescricao(paciente)
    return texto_estruturado.strip() or (paciente.get("prescricao_modelo") or paciente.get("prescricao") or "").strip()


def combinar_exames_para_analise(paciente):
    partes = []
    for rot, ch in [
        ("GASOMETRIAS", "exames_gasometrias"),
        ("EXAMES LABORATORIAIS", "exames_laboratoriais"),
        ("CULTURAS", "exames_culturas"),
        ("OUTROS EXAMES", "exames"),
    ]:
        if (paciente.get(ch) or "").strip():
            partes.append(f"{rot}:\n{paciente[ch].strip()}")
    return "\n\n".join(partes)


def obter_fontes_combinadas(dados, incluir_sistema=None, limite_chars=18000):
    if incluir_sistema is None:
        incluir_sistema = bool(dados.get("usar_fontes_sistema", True))
    blocos = []
    if incluir_sistema and FONTES_DO_SISTEMA.strip():
        blocos.append(FONTES_DO_SISTEMA.strip())
    refs_usuario = (dados.get("referencias_texto") or "").strip()
    if refs_usuario:
        blocos.append(f"[REFERÊNCIAS E PDFs ANEXADOS]\n{refs_usuario}")
    return ("\n\n".join(blocos) or "Nenhuma fonte cadastrada.")[:limite_chars]


def extrair_texto_pdf(arquivo_pdf, max_paginas=120, max_chars=80000):
    leitor = PdfReader(arquivo_pdf)
    total = len(leitor.pages)
    partes, chars = [], 0
    for idx in range(min(total, max_paginas)):
        txt_pag = leitor.pages[idx].extract_text() or ""
        if txt_pag.strip():
            bloco = f"[Pág. {idx + 1}]\n{txt_pag.strip()}\n"
            partes.append(bloco)
            chars += len(bloco)
            if chars >= max_chars:
                break
    return "\n".join(partes)[:max_chars], total


def normalizar_dados(dados):
    dados.setdefault("pacientes", [])
    dados.setdefault("referencias_texto", "")
    dados.setdefault("usar_fontes_sistema", True)
    dados.setdefault("caderno_erros", [])
    dados.setdefault("registro_provas", [])
    dados["estrutura_subrodizios"] = mesclar_estrutura(dados.get("estrutura_subrodizios"))
    for q in dados["caderno_erros"]:
        q.setdefault("fotos", [])
        q.setdefault("usar_refs_gerais", True)
        q.setdefault("revisao", "")
        q.setdefault("flashcard", "")
    for p in dados["pacientes"]:
        p["identificacao"] = extrair_identificacao_limpa(p.get("identificacao", ""))
        for campo in ["admissao", "evolucao_livre", "exames", "prescricao", "procedimentos"]:
            if isinstance(p.get(campo), (dict, list)):
                p[campo] = formatar_campo_clinico(p[campo])
        p.setdefault("fotos", [])
        p.setdefault("sintese", "")
        p.setdefault("sintese_caso", "")
        p.setdefault("interpretacao_caso", "")
        p.setdefault("resumo_soap", "")
        p.setdefault("resumo_evolucoes", "")
        p.setdefault("justificativa_prescricao", "")
        p.setdefault("exames_serie", [])
        p.setdefault("exames_gasometrias", "")
        p.setdefault("exames_laboratoriais", "")
        p.setdefault("exames_culturas", "")
        p.setdefault("prescricao_modelo", "")
        migrar_prescricao_itens(p)
        p["evolucoes_lista"] = migrar_evolucoes(p)
        sincronizar_texto_evolucoes(p)
    return dados


def carregar_dados():
    try:
        resp = supabase.table("caderno_estado").select("dados").eq("id", "principal").execute()
        if resp.data and resp.data[0].get("dados"):
            dados_normalizados = normalizar_dados(resp.data[0]["dados"])
            st.session_state["cache_dados_supabase"] = dados_normalizados
            return dados_normalizados
    except Exception as e:
        st.warning(f"Não foi possível conectar ao Supabase agora: {e}")
        if "cache_dados_supabase" in st.session_state:
            return st.session_state["cache_dados_supabase"]
    padrao = estrutura_vazia()
    st.session_state["cache_dados_supabase"] = padrao
    return padrao


def salvar_dados(dados):
    normalizar_dados(dados)
    st.session_state["cache_dados_supabase"] = dados
    try:
        supabase.table("caderno_estado").upsert({
            "id": "principal",
            "dados": dados,
            "atualizado_em": datetime.utcnow().isoformat(),
        }).execute()
        return True
    except Exception as e:
        st.error(f"Falha ao salvar no Supabase: {e}")
        return False


def upload_foto_supabase(arquivo, pasta_id):
    try:
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
        nome_limpo = arquivo.name.replace(" ", "_")
        caminho = f"{pasta_id}/{timestamp}_{nome_limpo}"
        supabase.storage.from_(BUCKET_FOTOS).upload(
            path=caminho,
            file=arquivo.getvalue(),
            file_options={"content-type": arquivo.type or "image/jpeg"},
        )
        return caminho
    except Exception as e:
        st.error(f"Erro ao enviar foto: {e}")
        return None


def obter_url_foto(caminho, forcar_renovacao=False):
    if not caminho:
        return None
    cache_urls = st.session_state.setdefault("cache_urls_fotos", {})
    agora = time.time()
    item = cache_urls.get(caminho)
    if not forcar_renovacao and item and item.get("expira_em", 0) > agora:
        return item.get("url")
    try:
        signed = supabase.storage.from_(BUCKET_FOTOS).create_signed_url(caminho, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        if url:
            cache_urls[caminho] = {"url": url, "expira_em": agora + 3300}
            return url
    except Exception:
        pass
    return item.get("url") if item else None


def gerar_resposta_gemini(prompt):
    ultimo_erro = None
    for modelo in MODELOS_GEMINI:
        for tentativa in range(3):
            try:
                resp = client.models.generate_content(model=modelo, contents=prompt)
                if resp and resp.text:
                    return resp.text
            except Exception as e:
                ultimo_erro = e
                msg = str(e)
                if "503" in msg or "UNAVAILABLE" in msg or "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    time.sleep(1.5 * (tentativa + 1))
                    continue
                break
    st.error(f"Erro ao consultar o Gemini: {ultimo_erro}")
    return None


def _acrescentar_texto_sem_duplicar(atual, novo):
    a, n = (atual or "").strip(), (novo or "").strip()
    if not n:
        return a
    if not a or n in a:
        return n if not a else a
    return f"{a}\n\n{n}"


def _extrair_json_gemini(texto):
    if not texto:
        return None
    limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip(), flags=re.I | re.S)
    try:
        return json.loads(limpo)
    except Exception:
        m = re.search(r"\{.*\}", limpo, flags=re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def extrair_exames_admissao_anamnese(paciente, texto_extra=""):
    blocos_origem = []
    if (paciente.get("admissao") or "").strip():
        blocos_origem.append(f"ADMISSÃO / ANAMNESE:\n{paciente['admissao'].strip()}")
    if (paciente.get("evolucao_livre") or "").strip():
        blocos_origem.append(f"EVOLUÇÕES:\n{paciente['evolucao_livre'].strip()}")
    if (texto_extra or "").strip():
        blocos_origem.append(f"TEXTO ADICIONAL:\n{texto_extra.strip()}")

    if not blocos_origem:
        return False, "Não há texto de admissão ou anamnese para extrair exames."

    prompt = f"""
    Extraia TODOS os exames mencionados nos textos clínicos abaixo (laboratoriais, gasometrias, culturas e imagem/outros).
    Organize por data quando houver data no texto. Não invente valores ausentes.

    Responda EXCLUSIVAMENTE em JSON válido com exatamente estas chaves (strings):
    {{
      "gasometrias": "texto com gasometrias arteriais/venosas ou string vazia",
      "laboratoriais": "texto com hemograma, função renal, eletrólitos, hepatograma, marcadores inflamatórios etc. ou string vazia",
      "culturas": "texto com hemoculturas, uroculturas, antibiogramas etc. ou string vazia",
      "outros": "texto com raio-X, TC, USG, ECG e demais exames ou string vazia"
    }}

    TEXTOS:
    {chr(10).join(blocos_origem)}
    """

    resposta = gerar_resposta_gemini(prompt)
    dados_json = _extrair_json_gemini(resposta)
    if not isinstance(dados_json, dict):
        return False, "Não foi possível interpretar os exames retornados pela IA."

    mapa_campos = {
        "gasometrias": "exames_gasometrias",
        "laboratoriais": "exames_laboratoriais",
        "culturas": "exames_culturas",
        "outros": "exames",
    }

    alterou = False
    for chave_json, chave_paciente in mapa_campos.items():
        novo_valor = str(dados_json.get(chave_json) or "").strip()
        if novo_valor:
            antes = (paciente.get(chave_paciente) or "").strip()
            depois = _acrescentar_texto_sem_duplicar(antes, novo_valor)
            if depois != antes:
                paciente[chave_paciente] = depois
                alterou = True

    if alterou:
        return True, "Exames extraídos e adicionados ao prontuário."
    return False, "Nenhum exame novo encontrado nos textos."


def gerar_resumo_caso(paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=15000)

    prompt = f"""
    Você é um assistente médico. Elabore um resumo claro, objetivo e fiel aos dados fornecidos.
    Não invente exames, medicações ou diagnósticos não sustentados pelo texto.

    Responda EXCLUSIVAMENTE em JSON válido com exatamente estas duas chaves:
    {{
      "sintese_caso": "Resumo corrido e organizado do caso (identificação, motivo da internação, comorbidades, história resumida, exame/status atual, exames relevantes e evolução).",
      "interpretacao_caso": "Raciocínio clínico em tópicos curtos: principais hipóteses/problemas ativos, gravidade/alertas e condutas/pendências prioritárias."
    }}

    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
    ADMISSÃO / ANAMNESE: {paciente.get('admissao', '')}
    EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
    EXAMES: {combinar_exames_para_analise(paciente)}
    PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
    PROCEDIMENTOS: {paciente.get('procedimentos', '')}
    FONTES: {fontes_txt}
    """

    resposta = gerar_resposta_gemini(prompt)
    dados_json = _extrair_json_gemini(resposta)
    if not isinstance(dados_json, dict):
        if resposta and resposta.strip():
            paciente["sintese_caso"] = resposta.strip()
            return True
        return False

    sintese = str(dados_json.get("sintese_caso") or "").strip()
    interpretacao = str(dados_json.get("interpretacao_caso") or "").strip()

    if sintese:
        paciente["sintese_caso"] = sintese
    if interpretacao:
        paciente["interpretacao_caso"] = interpretacao

    return bool(sintese or interpretacao)


def atualizar_resumo_soap(paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=15000)
    prompt_soap = f"""
    Elabore um resumo clínico conciso e claro no formato **SOAP** (Subjetivo, Objetivo, Avaliação, Plano).
    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
    ADMISSÃO: {paciente.get('admissao', '')}
    EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
    EXAMES: {combinar_exames_para_analise(paciente)}
    PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
    FONTES: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt_soap)
    if res:
        paciente["resumo_soap"] = res.strip()
        return True
    return False


def formatar_flashcard_html(texto_fc):
    linhas = [l.rstrip() for l in (texto_fc or "").splitlines() if l.strip()]
    if not linhas:
        return ""

    idx_inicio = 0
    html_parts = []
    if linhas[0].strip().lower().startswith("resposta:"):
        html_parts.append(f"<p><strong>{html.escape(linhas[0].strip())}</strong></p>")
        idx_inicio = 1

    em_ul = False
    em_sub_ul = False

    def fechar_sub_ul():
        nonlocal em_sub_ul
        if em_sub_ul:
            html_parts.append("</ul></li>")
            em_sub_ul = False

    def fechar_ul():
        nonlocal em_ul
        fechar_sub_ul()
        if em_ul:
            html_parts.append("</ul>")
            em_ul = False

    for linha in linhas[idx_inicio:]:
        m_sub = re.match(r"^(?: {2,}|\t+)(?:•|-|\*)\s+(.*)$", linha)
        m_top = re.match(r"^\s*(?:•|-|\*)\s+(.*)$", linha)

        if m_sub:
            texto_sub = html.escape(m_sub.group(1).strip())
            if not em_ul:
                html_parts.append("<ul>")
                em_ul = True
            if not em_sub_ul:
                if html_parts and html_parts[-1].endswith("</li>"):
                    html_parts[-1] = html_parts[-1][:-5]
                html_parts.append("<ul>")
                em_sub_ul = True
            html_parts.append(f"<li>{texto_sub}</li>")
        elif m_top:
            fechar_sub_ul()
            if not em_ul:
                html_parts.append("<ul>")
                em_ul = True
            html_parts.append(f"<li>{html.escape(m_top.group(1).strip())}</li>")
        else:
            fechar_ul()
            html_parts.append(f"<p>{html.escape(linha.strip())}</p>")

    fechar_ul()
    return "".join(html_parts)


def gerar_flashcard_questao(questao, dados_app):
    refs = obter_fontes_combinadas(dados_app, limite_chars=10000) if questao.get("usar_refs_gerais", True) else ""
    enunciado = questao.get("enunciado", "")
    gabarito = questao.get("gabarito", "")
    revisao = questao.get("revisao", "")

    prompt_fc = f"""
    Gere um flashcard clínico contendo OBRIGATORIAMENTE:
    1) A linha "Resposta: [letra] ([termo])."
    2) Um parágrafo curto e denso (textinho) correlacionando clínica, 1ª linha, bloqueio/limitação, via fisiopatológica alternativa e ressalvas/efeitos adversos.
    3) Logo abaixo, os tópicos hierárquicos (com sub-tópicos indentados por 2 espaços), exatamente neste formato:

    Resposta: A (glucagon).

    O quadro de estridor e hipotensão indica anafilaxia grave, cujo tratamento de primeira escolha é a adrenalina IM, que age nos receptores α1 (vasoconstrição e redução do edema de laringe), β1 (aumento da frequência e da força cardíaca) e β2 (broncodilatação). Porém, o paciente usa propranolol, um betabloqueador não seletivo que bloqueia β1 e β2 e reduz a resposta à adrenalina, o que pode tornar a hipotensão refratária. É preciso, então, estimular o coração por outra via: o glucagon se liga a um receptor próprio acoplado à proteína Gs, ativa a adenilato ciclase e aumenta o AMPc sem depender dos receptores β, elevando a contratilidade e a frequência cardíaca. Ele complementa, e não substitui, a adrenalina, o volume e o cuidado com a via aérea, e pode causar vômitos, com risco de aspiração.

    - Quadro: estridor + hipotensão = anafilaxia grave
    - 1ª escolha: adrenalina IM
      - α1: vasoconstrição e menos edema de laringe
      - β1: mais frequência e força cardíaca

    QUESTÃO: {enunciado}
    GABARITO: {gabarito}
    REVISÃO: {revisao}
    FONTES: {refs}
    """
    return (gerar_resposta_gemini(prompt_fc) or "").strip()


# --- CARREGAMENTO INICIAL ---
dados = carregar_dados()

# --- BARRA LATERAL ---
with st.sidebar:
    st.title("Caderno Clínico")
    secao = st.radio(
        "Navegação",
        ["Pacientes", "Caderno de Erros", "Referências & PDFs"],
        key="secao_registro",
    )

    estrutura = dados["estrutura_subrodizios"]
    anos = list(estrutura.keys())
    ano_sel = st.selectbox("Ano", anos)
    rodizios = list(estrutura.get(ano_sel, {}).keys())
    rod_sel = st.selectbox("Rodízio", rodizios or ["Geral"])
    subrodizios = estrutura.get(ano_sel, {}).get(rod_sel, [])
    sub_sel = st.selectbox("Sub-rodízio", subrodizios or ["Geral"])

# --- SEÇÃO: PACIENTES ---
if secao == "Pacientes":
    st.header("Pacientes")

    pacientes_filtrados = [
        p for p in dados["pacientes"]
        if p.get("ano") == ano_sel and p.get("rodizio") == rod_sel and p.get("subrodizio") == sub_sel
    ]

    with st.expander("+ Novo paciente"):
        novo_nome = st.text_input("Identificação / Nome")
        nova_admissao = st.text_area("Admissão / Anamnese", height=120)
        if st.button("Adicionar paciente"):
            if novo_nome.strip():
                novo_p = {
                    "id": f"pac_{int(time.time() * 1000)}",
                    "ano": ano_sel,
                    "rodizio": rod_sel,
                    "subrodizio": sub_sel,
                    "identificacao": novo_nome.strip(),
                    "admissao": nova_admissao.strip(),
                    "evolucoes_lista": [],
                    "evolucao_livre": "",
                    "exames": "",
                    "exames_gasometrias": "",
                    "exames_laboratoriais": "",
                    "exames_culturas": "",
                    "prescricao": "",
                    "procedimentos": "",
                    "sintese_caso": "",
                    "interpretacao_caso": "",
                    "resumo_soap": "",
                }
                migrar_prescricao_itens(novo_p)
                dados["pacientes"].append(novo_p)
                salvar_dados(dados)
                st.success("Paciente adicionado.")
                st.rerun()
            else:
                st.warning("Informe a identificação do paciente.")

    if not pacientes_filtrados:
        st.info("Nenhum paciente cadastrado neste sub-rodízio.")
    else:
        nomes_opcoes = {
            f"{p.get('identificacao', 'Sem nome')} ({p['id'][-4:]})": p
            for p in pacientes_filtrados
        }
        escolha = st.selectbox("Selecione o paciente", list(nomes_opcoes.keys()))
        paciente = nomes_opcoes[escolha]

        col_btn1, col_btn2, col_btn3 = st.columns(3)
        with col_btn1:
            if st.button("Extrair exames da admissão/anamnese", use_container_width=True):
                with st.spinner("Extraindo exames..."):
                    ok, msg = extrair_exames_admissao_anamnese(paciente)
                    if ok:
                        salvar_dados(dados)
                        st.success(msg)
                        st.rerun()
                    else:
                        st.info(msg)
        with col_btn2:
            if st.button("Gerar resumo do caso", use_container_width=True):
                with st.spinner("Gerando resumo do caso..."):
                    if gerar_resumo_caso(paciente, dados):
                        salvar_dados(dados)
                        st.success("Resumo do caso atualizado.")
                        st.rerun()
                    else:
                        st.warning("Não foi possível gerar o resumo agora.")
        with col_btn3:
            if st.button("Gerar SOAP", use_container_width=True):
                with st.spinner("Gerando SOAP..."):
                    if atualizar_resumo_soap(paciente, dados):
                        salvar_dados(dados)
                        st.success("SOAP atualizado.")
                        st.rerun()

        tab_resumo, tab_admissao, tab_exames, tab_prescricao = st.tabs(
            ["Resumo & SOAP", "Admissão & Evoluções", "Exames", "Prescrição"]
        )

        with tab_resumo:
            if paciente.get("sintese_caso"):
                st.subheader("Síntese do caso")
                st.markdown(paciente["sintese_caso"])
            if paciente.get("interpretacao_caso"):
                st.subheader("Interpretação & pendências")
                st.markdown(paciente["interpretacao_caso"])
            if paciente.get("resumo_soap"):
                st.subheader("Resumo SOAP")
                st.markdown(paciente["resumo_soap"])

        with tab_admissao:
            paciente["admissao"] = st.text_area(
                "Admissão / Anamnese", value=paciente.get("admissao", ""), height=180
            )
            texto_extra_exames = st.text_area(
                "Texto extra de anamnese/admissão para extrair exames (opcional)",
                height=90,
            )
            if st.button("Extrair exames deste texto extra"):
                with st.spinner("Extraindo exames..."):
                    ok, msg = extrair_exames_admissao_anamnese(paciente, texto_extra=texto_extra_exames)
                    if ok:
                        salvar_dados(dados)
                        st.success(msg)
                        st.rerun()
                    else:
                        st.info(msg)

            nova_evo = st.text_area("Nova evolução", height=110)
            if st.button("Registrar evolução") and nova_evo.strip():
                paciente.setdefault("evolucoes_lista", []).append({
                    "id": f"evo_{int(time.time() * 1000)}",
                    "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M"),
                    "texto": nova_evo.strip(),
                })
                sincronizar_texto_evolucoes(paciente)
                salvar_dados(dados)
                st.rerun()

            if paciente.get("evolucao_livre"):
                st.markdown("**Histórico de evoluções**")
                st.text(paciente["evolucao_livre"])

            if st.button("Salvar admissão"):
                salvar_dados(dados)
                st.success("Salvo.")

        with tab_exames:
            paciente["exames_gasometrias"] = st.text_area(
                "Gasometrias", value=paciente.get("exames_gasometrias", ""), height=120
            )
            paciente["exames_laboratoriais"] = st.text_area(
                "Exames laboratoriais", value=paciente.get("exames_laboratoriais", ""), height=140
            )
            paciente["exames_culturas"] = st.text_area(
                "Culturas", value=paciente.get("exames_culturas", ""), height=110
            )
            paciente["exames"] = st.text_area(
                "Outros exames / Imagem", value=paciente.get("exames", ""), height=120
            )
            if st.button("Salvar exames"):
                salvar_dados(dados)
                st.success("Exames salvos.")

        with tab_prescricao:
            migrar_prescricao_itens(paciente)
            for chave, titulo, ph in CATEGORIAS_PRESCRICAO_PADRAO:
                txt_atual = "\n".join(paciente.get(chave, []))
                novo_txt = st.text_area(titulo, value=txt_atual, placeholder=ph, height=85, key=f"p_{paciente['id']}_{chave}")
                paciente[chave] = [ln.strip() for ln in novo_txt.splitlines() if ln.strip()]
            if st.button("Salvar prescrição"):
                salvar_dados(dados)
                st.success("Prescrição salva.")

# --- SEÇÃO: CADERNO DE ERROS ---
elif secao == "Caderno de Erros":
    st.header("Caderno de Erros & Flashcards")
    with st.expander("+ Nova questão"):
        enunciado = st.text_area("Enunciado")
        gabarito = st.text_input("Gabarito")
        revisao = st.text_area("Comentário / Revisão")
        if st.button("Salvar questão") and enunciado.strip():
            dados["caderno_erros"].append({
                "id": f"q_{int(time.time() * 1000)}",
                "enunciado": enunciado.strip(),
                "gabarito": gabarito.strip(),
                "revisao": revisao.strip(),
                "usar_refs_gerais": True,
                "flashcard": "",
                "fotos": [],
            })
            salvar_dados(dados)
            st.rerun()

    for idx, q in enumerate(dados["caderno_erros"]):
        with st.expander(f"Questão {idx + 1}: {q.get('enunciado', '')[:70]}..."):
            st.write(q.get("enunciado", ""))
            if st.button("Gerar flashcard", key=f"fc_btn_{q['id']}"):
                with st.spinner("Gerando flashcard..."):
                    q["flashcard"] = gerar_flashcard_questao(q, dados)
                    salvar_dados(dados)
                    st.rerun()
            if q.get("flashcard"):
                st.markdown(
                    f'<div class="flashcard-mini">{formatar_flashcard_html(q["flashcard"])}</div>',
                    unsafe_allow_html=True,
                )

# --- SEÇÃO: REFERÊNCIAS & PDFs ---
elif secao == "Referências & PDFs":
    st.header("Referências & PDFs")
    dados["usar_fontes_sistema"] = st.checkbox(
        "Incluir base RENAME / SUS nas análises",
        value=bool(dados.get("usar_fontes_sistema", True)),
    )
    pdf_up = st.file_uploader("Importar PDF", type=["pdf"])
    if pdf_up is not None and st.button("Extrair texto do PDF"):
        texto_pdf, total_pags = extrair_texto_pdf(pdf_up)
        dados["referencias_texto"] = _acrescentar_texto_sem_duplicar(
            dados.get("referencias_texto", ""),
            f"[{pdf_up.name} — {total_pags} pág.]\n{texto_pdf}",
        )
        salvar_dados(dados)
        st.success("PDF adicionado às referências.")
    dados["referencias_texto"] = st.text_area(
        "Referências em texto", value=dados.get("referencias_texto", ""), height=260
    )
    if st.button("Salvar referências"):
        salvar_dados(dados)
        st.success("Referências salvas.")
