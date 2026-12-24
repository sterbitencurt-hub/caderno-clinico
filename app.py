import streamlit as st
import json
import html
import re
import time
from datetime import datetime, date
import pandas as pd
from pypdf import PdfReader
from google import genai
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico", layout="wide")

MODELOS_GEMINI = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]

CATEGORIAS_PRESCRICAO_PADRAO = [
    (
        "presc_itens_cuidados_gerais",
        "1. Cuidados gerais e repouso",
        "Ex.: Repouso no leito com cabeceira elevada a 30°; AVP salinizado; SSVV 6/6h; curativos/sondas/fisioterapia"
    ),
    (
        "presc_itens_dieta",
        "2. Dieta",
        "Ex.: Dieta branda, VO / enteral por SNE ou SNG / dieta zero"
    ),
    (
        "presc_itens_hidratacao",
        "3. Hidratação / expansão (se indicado)",
        "Ex.: SF 0,9% ou Ringer lactato, 500 mL, EV, correr em 2h (ou 250 mL/h)"
    ),
    (
        "presc_itens_continuos",
        "4. Medicações de uso contínuo / conciliação",
        "Ex.: Losartana 50 mg, VO, a cada 12h (ajustar conforme quadro clínico e função renal/hepática)"
    ),
    (
        "presc_itens_ev",
        "5. Medicações endovenosas (EV)",
        "Ex.: Piperacilina + tazobactam 4,5 g, diluído em 100 mL SF 0,9%, EV em 30 min, a cada 6h"
    ),
    (
        "presc_itens_vo_outras",
        "6. Medicações via oral (VO) e outras vias",
        "Ex.: Omeprazol 40 mg, VO, 1x/dia em jejum; Enoxaparina 40 mg, SC, 1x/dia"
    ),
    (
        "presc_itens_sintomaticos",
        "7. Sintomáticos / se necessário (SN)",
        "Ex.: Dipirona 1 g, EV, até de 6/6h se dor ou febre (respeitar dose máxima diária e alergias)"
    ),
    (
        "presc_itens_enfermagem",
        "8. Cuidados da enfermagem",
        "Ex.: Controle rigoroso de balanço hídrico e débito urinário (meta >= 0,5 mL/kg/h); mudança de decúbito 2/2h; inspeção de acessos/sondas/curativos"
    ),
]

TITULOS_PRESCRICAO_POR_CHAVE = {
    chave: titulo for chave, titulo, _ in CATEGORIAS_PRESCRICAO_PADRAO
}
PLACEHOLDERS_PRESCRICAO_POR_CHAVE = {
    chave: ph for chave, _, ph in CATEGORIAS_PRESCRICAO_PADRAO
}

EXAMES_CURVA_OPCOES = [
    "Hb", "Ht", "Leucócitos", "Plaquetas", "PCR", "Creatinina", "Ureia",
    "Na", "K", "BT", "BD", "BI", "TGO", "TGP", "GGT", "FA", "RNI",
    "Lactato", "pH", "HCO3", "pO2", "pCO2", "Outro"
]

# --- FONTES DO SISTEMA (BASE RENAME / SUS E BOAS PRÁTICAS) ---
FONTES_DO_SISTEMA = """
[FONTE DO SISTEMA — RENAME / SUS — DIRETRIZES DE APOIO POSOLÓGICO E DISPONIBILIDADE]
- Finalidade: Apoiar conferência de disponibilidade no SUS (Relação Nacional de Medicamentos Essenciais - RENAME), vias de administração, apresentações usuais e alertas posológicos básicos.
- Regra crítica de uso: A RENAME define a relação de medicamentos essenciais do SUS e orientações gerais, mas doses, ajustes para função renal/hepática, diluições institucionais, alergias e protocolos locais devem SEMPRE ser conferidos no PDF da RENAME anexado, em PCDTs vigentes e na prescrição/protocolo do serviço.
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

    [data-testid="stSidebar"] .st-key-btn_card_pacientes button,
    [data-testid="stSidebar"] .st-key-btn_card_erros button {
        min-height: 5.4rem !important;
        padding: 0.9rem 1rem !important;
        border-radius: 12px !important;
        font-size: 1.12rem !important;
        font-weight: 600 !important;
        line-height: 1.25 !important;
        white-space: normal !important;
        text-align: left !important;
        justify-content: flex-start !important;
        background-color: #FBF9F5 !important;
        border: 1px solid #C8C0B0 !important;
        box-shadow: 0 1px 2px rgba(31, 30, 28, 0.04) !important;
        margin-bottom: 0.35rem !important;
    }

    [data-testid="stSidebar"] .st-key-btn_card_pacientes button:hover,
    [data-testid="stSidebar"] .st-key-btn_card_erros button:hover {
        background-color: #EFEAE0 !important;
        border-color: #3B3731 !important;
    }

    [data-testid="stSidebar"] .st-key-secao_registro div[role="radiogroup"] label {
        padding: 0.5rem 0.75rem !important;
        border: 1px solid #D8D2C5 !important;
        border-radius: 10px !important;
        background: #FBF9F5 !important;
        margin-bottom: 0.45rem !important;
    }

    [data-testid="stSidebar"] .st-key-secao_registro div[role="radiogroup"] label p {
        font-size: 1.05rem !important;
    }

    .modelo-prescricao-box {
        background-color: #FCFBF8;
        border: 1px solid var(--border-subtle);
        border-left: 3px solid var(--accent-editorial);
        border-radius: 6px;
        padding: 1rem 1.25rem;
        margin-top: 0.5rem;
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

    .flashcard-mini p + ul {
        border-top: 1px dashed #DCD5C7;
        padding-top: 0.42rem !important;
        margin-top: 0.35rem !important;
    }

    .flashcard-mini ul {
        margin: 0.15rem 0 0 1.1rem !important;
        padding: 0 !important;
    }

    .flashcard-mini ul ul {
        margin: 0.12rem 0 0.2rem 1.15rem !important;
        list-style-type: circle !important;
    }

    .flashcard-mini li {
        margin-bottom: 0.22rem !important;
        font-size: 0.88rem !important;
        line-height: 1.38 !important;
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

ESTRUTURA_PADRAO = {
    "1º Ano": {
        "Clínica Médica": ["Enfermaria 2A", "Enfermaria 2D", "Geriatria", "Dermatologia", "Subespecialidades"],
        "Pediatria": ["Enfermaria Geral", "Pronto Atendimento", "Ambulatório", "Neonatologia"],
        "Cirurgia": ["Abdominal", "Metabólica", "Plástica", "Cardio-torácica", "Enfermaria"],
        "Obstetrícia": ["Centro Obstétrico", "Alojamento Conjunto / Enfermaria", "Pré-natal de Alto Risco"],
        "Urgência e Emergência": ["Sala Vermelha", "Observação", "SAMU"],
        "MFC": ["UBS / ESF", "Visita Domiciliar"]
    },
    "2º Ano": {
        "Clínica Médica": ["Enfermaria", "Subespecialidades", "Ambulatório"],
        "Ginecologia": ["Ginecologia Geral", "Mastologia", "Uroginecologia / Endoscopia"],
        "Pediatria": ["Neonatologia", "Enfermaria", "Urgência Pediátrica"],
        "Cirurgia": ["Cirurgia Geral", "Cirurgia do Trauma", "Especialidades Cirúrgicas"],
        "UTI": ["UTI Geral", "UTI Coronariana"],
        "Psiquiatria": ["Enfermaria", "CAPS / Ambulatório", "Emergência Psiquiátrica"]
    }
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
        "estrutura_subrodizios": mesclar_estrutura(None)
    }

def formatar_rotulo(chave):
    mapa = {
        "nome": "Nome", "saps3": "SAPS 3", "lista_problemas": "Problemas / Diagnósticos",
        "data_admissao_uti": "Data de admissão", "previsao_alta_uti": "Previsão de alta",
        "motivo_permanencia": "Motivo de permanência", "dva": "DVA", "dieta": "Dieta",
        "dialise": "Diálise", "sedacao": "Sedação", "data_cateter": "Data do cateter",
        "sitio_cateter": "Sítio do cateter", "sonda_vesical": "Sonda vesical",
        "profilaxia_tev": "Profilaxia TEV", "cateter_central": "Cateter central",
        "profilaxia_lamg": "Profilaxia LAMG", "nivel_mobilidade": "Mobilidade",
        "limite_terapeutico": "Limite terapêutico", "meta_dieta_alcancada": "Meta de dieta alcançada",
        "suporte_respiratorio": "Suporte respiratório",
    }
    return mapa.get(chave) or chave.replace("_", " ").capitalize()

def formatar_valor_simples(valor):
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, list):
        return ", ".join(formatar_valor_simples(v) for v in valor if formatar_valor_simples(v))
    if isinstance(valor, dict):
        return " | ".join(
            f"{formatar_rotulo(k)}: {formatar_valor_simples(v)}"
            for k, v in valor.items() if formatar_valor_simples(v)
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
            "texto": txt_str
        })
    return lista

def sincronizar_texto_evolucoes(paciente):
    partes = [
        f"[{item.get('data_hora', '').strip()}] {item.get('texto', '').strip()}" if item.get("data_hora") else item.get("texto", "").strip()
        for item in paciente.get("evolucoes_lista", []) if item.get("texto", "").strip()
    ]
    paciente["evolucao_livre"] = "\n\n".join(partes)

def extrair_data_do_texto(texto, data_padrao):
    if not texto:
        return data_padrao
    m_full = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", texto)
    if m_full:
        try:
            return date(int(m_full.group(3)), int(m_full.group(2)), int(m_full.group(1)))
        except ValueError:
            pass
    return data_padrao

def _texto_para_linhas_itens(texto_legado):
    if not (texto_legado or "").strip():
        return []
    return [
        re.sub(r"^\s*(?:•|-|\*|\d+[.)])\s*", "", linha).strip()
        for linha in texto_legado.strip().splitlines()
        if re.sub(r"^\s*(?:•|-|\*|\d+[.)])\s*", "", linha).strip()
    ]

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

def _parse_data_curva(data_str):
    s = (data_str or "").strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None

def _parse_numero_curva(val_str):
    s = str(val_str or "").strip().replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None

def _migrar_gasometrias_e_serie(paciente):
    gaso_legado = (paciente.get("exames_gasometrias") or "").strip()
    if gaso_legado:
        if not (paciente.get("exames_gasometrias_arteriais") or "").strip() and not (paciente.get("exames_gasometrias_venosas") or "").strip():
            linhas_art, linhas_ven = [], []
            for bloco in re.split(r"\n\s*\n+", gaso_legado):
                b = bloco.strip()
                if not b:
                    continue
                if re.search(r"\b(venosa|venoso|svco2|svc)\b", b, flags=re.I) and not re.search(r"\b(arterial|gaso\s*art)\b", b, flags=re.I):
                    linhas_ven.append(b)
                else:
                    linhas_art.append(b)
            paciente["exames_gasometrias_arteriais"] = "\n\n".join(linhas_art)
            paciente["exames_gasometrias_venosas"] = "\n\n".join(linhas_ven)
        paciente["exames_gasometrias"] = ""
    paciente.setdefault("exames_gasometrias_arteriais", "")
    paciente.setdefault("exames_gasometrias_venosas", "")
    paciente.setdefault("exames_imagem", "")
    paciente.setdefault("interpretacao_imagem", "")
    if not isinstance(paciente.get("exames_serie"), list):
        paciente["exames_serie"] = []

def _extrair_curva_regex(texto_fonte):
    """Fallback automático para extrair pontos numéricos seriados mesmo sem depender de JSON da IA."""
    pontos = []
    if not (texto_fonte or "").strip():
        return pontos
    padroes = [
        (r"\b(?:cr|creatinina)\s*[:=]?\s*(\d+[.,]\d+)", "Creatinina"),
        (r"\b(?:hb|hemoglobina)\s*[:=]?\s*(\d+[.,]\d+)", "Hb"),
        (r"\b(?:ht|hemat[oó]crito)\s*[:=]?\s*(\d+[.,]\d+)", "Ht"),
        (r"\b(?:leuc[oó]citos?|leuco)\s*[:=]?\s*(\d+[.,]?\d*)", "Leucócitos"),
        (r"\b(?:plaquetas?|pq)\s*[:=]?\s*(\d+[.,]?\d*)", "Plaquetas"),
        (r"\bpcr\s*[:=]?\s*(\d+[.,]?\d*)", "PCR"),
        (r"\b(?:ureia|ur[eé]ia)\s*[:=]?\s*(\d+[.,]?\d*)", "Ureia"),
        (r"\bna\+?\s*[:=]?\s*(\d+[.,]?\d*)", "Na"),
        (r"\bk\+?\s*[:=]?\s*(\d+[.,]\d+)", "K"),
        (r"\blactato\s*[:=]?\s*(\d+[.,]?\d*)", "Lactato"),
        (r"\bggt\s*[:=]?\s*(\d+[.,]?\d*)", "GGT"),
    ]
    for bloco in re.split(r"\n\s*\n+", texto_fonte):
        dt_m = re.search(r"\b(\d{1,2}/\d{1,2}/\d{4}|\d{1,2}/\d{1,2}/\d{2})\b", bloco)
        dt_str = dt_m.group(1) if dt_m else date.today().strftime("%d/%m/%Y")
        for pat, nome_ex in padroes:
            for m in re.finditer(pat, bloco, flags=re.I):
                val_str = m.group(1).replace(",", ".")
                if _parse_numero_curva(val_str) is not None:
                    pontos.append({"data": dt_str, "exame": nome_ex, "valor": val_str, "origem": "auto"})
    return pontos

def sincronizar_curva_automatica(paciente):
    """Atualiza exames_serie automaticamente a partir dos textos de exames e evoluções."""
    _migrar_gasometrias_e_serie(paciente)
    base_txt = "\n\n".join([
        paciente.get("exames_gasometrias_arteriais", ""),
        paciente.get("exames_gasometrias_venosas", ""),
        paciente.get("exames_laboratoriais", ""),
        paciente.get("exames", ""),
        paciente.get("evolucao_livre", ""),
    ])
    novos = _extrair_curva_regex(base_txt)
    if not novos:
        return
    existentes = {(r.get("data"), r.get("exame"), str(r.get("valor"))) for r in paciente["exames_serie"]}
    for item in novos:
        chave = (item["data"], item["exame"], item["valor"])
        if chave not in existentes:
            paciente["exames_serie"].append(item)
            existentes.add(chave)

def combinar_exames_para_analise(paciente):
    _migrar_gasometrias_e_serie(paciente)
    partes = []
    for rot, ch in [
        ("GASOMETRIAS ARTERIAIS", "exames_gasometrias_arteriais"),
        ("GASOMETRIAS VENOSAS", "exames_gasometrias_venosas"),
        ("EXAMES LABORATORIAIS", "exames_laboratoriais"),
        ("CULTURAS", "exames_culturas"),
        ("LAUDOS DE IMAGEM", "exames_imagem"),
        ("OUTROS EXAMES", "exames"),
    ]:
        if (paciente.get(ch) or "").strip():
            partes.append(f"{rot}:\n{paciente[ch].strip()}")
    if paciente.get("exames_serie"):
        linhas_s = [
            f"- {r.get('data', '')} | {r.get('exame', '')}: {r.get('valor', '')} ({r.get('origem', '')})"
            for r in paciente["exames_serie"]
        ]
        partes.append("SÉRIE / CURVA DE EXAMES:\n" + "\n".join(linhas_s))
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
        p.setdefault("interpretacao_exames", "")
        p.setdefault("interpretacao_imagem", "")
        p.setdefault("resumo_soap", "")
        p.setdefault("resumo_evolucoes", "")
        p.setdefault("justificativa_prescricao", "")
        p.setdefault("interpretacao_farmacos", "")
        p.setdefault("exames_serie", [])
        p.setdefault("exames_gasometrias", "")
        p.setdefault("exames_gasometrias_arteriais", "")
        p.setdefault("exames_gasometrias_venosas", "")
        p.setdefault("exames_laboratoriais", "")
        p.setdefault("exames_culturas", "")
        p.setdefault("exames_imagem", "")
        p.setdefault("prescricao_modelo", "")
        _migrar_gasometrias_e_serie(p)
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
            "atualizado_em": datetime.utcnow().isoformat()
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
            file_options={"content-type": arquivo.type or "image/jpeg"}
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

def extrair_exames_de_texto_clinico(texto_fonte):
    if not (texto_fonte or "").strip():
        return None
    prompt = f"""
    Analise o texto clínico abaixo e extraia APENAS os exames explicitamente mencionados.
    Retorne um JSON válido:
    {{
      "gasometrias_arteriais": "",
      "gasometrias_venosas": "",
      "laboratoriais": "",
      "culturas": "",
      "outros": "",
      "serie": [
        {{"data": "DD/MM/AAAA", "exame": "Hb", "valor": "10.1", "origem": "arterial/venosa/lab"}}
      ]
    }}
    Não invente valores nem adicione comentários fora do JSON.

    TEXTO:
    {texto_fonte}
    """
    res = gerar_resposta_gemini(prompt)
    if not res:
        return None
    try:
        obj = json.loads(res.replace("```json", "").replace("```", "").strip())
        return obj if isinstance(obj, dict) else None
    except Exception:
        return {"outros": res.strip()}

def _aplicar_exames_extraidos(paciente, obj_ex):
    _migrar_gasometrias_e_serie(paciente)
    if obj_ex.get("gasometrias_arteriais"):
        paciente["exames_gasometrias_arteriais"] = _acrescentar_texto_sem_duplicar(
            paciente.get("exames_gasometrias_arteriais", ""), formatar_campo_clinico(obj_ex["gasometrias_arteriais"])
        )
    if obj_ex.get("gasometrias_venosas"):
        paciente["exames_gasometrias_venosas"] = _acrescentar_texto_sem_duplicar(
            paciente.get("exames_gasometrias_venosas", ""), formatar_campo_clinico(obj_ex["gasometrias_venosas"])
        )
    if obj_ex.get("gasometrias"):
        paciente["exames_gasometrias_arteriais"] = _acrescentar_texto_sem_duplicar(
            paciente.get("exames_gasometrias_arteriais", ""), formatar_campo_clinico(obj_ex["gasometrias"])
        )
    if obj_ex.get("laboratoriais"):
        paciente["exames_laboratoriais"] = _acrescentar_texto_sem_duplicar(
            paciente.get("exames_laboratoriais", ""), formatar_campo_clinico(obj_ex["laboratoriais"])
        )
    if obj_ex.get("culturas"):
        paciente["exames_culturas"] = _acrescentar_texto_sem_duplicar(
            paciente.get("exames_culturas", ""), formatar_campo_clinico(obj_ex["culturas"])
        )
    if obj_ex.get("outros"):
        paciente["exames"] = _acrescentar_texto_sem_duplicar(
            paciente.get("exames", ""), formatar_campo_clinico(obj_ex["outros"])
        )
    if isinstance(obj_ex.get("serie"), list):
        existentes = {(r.get("data"), r.get("exame"), str(r.get("valor"))) for r in paciente["exames_serie"]}
        for item in obj_ex["serie"]:
            if not isinstance(item, dict):
                continue
            dt_s = str(item.get("data") or "").strip()
            ex_s = str(item.get("exame") or "").strip()
            val_s = str(item.get("valor") or "").strip()
            ori_s = str(item.get("origem") or "extraído").strip()
            if dt_s and ex_s and _parse_numero_curva(val_s) is not None:
                chave = (dt_s, ex_s, val_s)
                if chave not in existentes:
                    paciente["exames_serie"].append({"data": dt_s, "exame": ex_s, "valor": val_s, "origem": ori_s})
                    existentes.add(chave)
    sincronizar_curva_automatica(paciente)

def interpretar_prescricao_pdf_e_anotacoes(texto_pdf, paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=12000)
    prompt = f"""
    Leia o PDF de prescrição abaixo e retorne APENAS um JSON válido com:
    {{
      "presc_itens_cuidados_gerais": [],
      "presc_itens_dieta": [],
      "presc_itens_hidratacao": [],
      "presc_itens_continuos": [],
      "presc_itens_ev": [],
      "presc_itens_vo_outras": [],
      "presc_itens_sintomaticos": [],
      "presc_itens_enfermagem": [],
      "anotacoes_finais": "Texto curto e objetivo com interpretação clínica da prescrição."
    }}
    Não invente itens que não estejam no PDF.
    Contexto: {paciente.get('identificacao', '')} | Admissão: {(paciente.get('admissao') or '')[:1200]}
    Referências: {fontes_txt}
    PDF: {texto_pdf}
    """
    res = gerar_resposta_gemini(prompt)
    if not res:
        return None
    try:
        obj = json.loads(res.replace("```json", "").replace("```", "").strip())
        return obj if isinstance(obj, dict) else None
    except Exception:
        return {"anotacoes_finais": res.strip()}

def gerar_anotacoes_finais_prescricao(paciente, dados):
    presc_txt = combinar_prescricao_para_analise(paciente)
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=12000)
    prompt = f"""
    Faça anotações finais concisas e críticas sobre a prescrição abaixo, correlacionando com o caso clínico (sem inventar dados):
    - Adequação às hipóteses e metas clínicas
    - Pontos de atenção (ajuste renal/hepático, diluição, infusão, profilaxias, alergias)
    - Sugestões de conferência / revisão

    Paciente: {paciente.get('identificacao', '')}
    Admissão: {(paciente.get('admissao') or '')[:2000]}
    Exames: {combinar_exames_para_analise(paciente)[:2000]}
    Prescrição: {presc_txt}
    Fontes: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt)
    return res.strip() if res else None

def gerar_interpretacao_farmacos(paciente, dados):
    presc_txt = combinar_prescricao_para_analise(paciente)
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=10000)
    prompt = f"""
    Explique de forma rápida, clara e objetiva cada fármaco/item relevante da prescrição abaixo no formato:
    - **[Nome do fármaco]**: o que é / classe → para que serve → por que este paciente está usando (sem inventar dados).

    Paciente: {paciente.get('identificacao', '')}
    Prescrição: {presc_txt}
    Fontes: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt)
    return res.strip() if res else None

def gerar_interpretacao_imagem(paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=8000)
    prompt = f"""
    Interprete os laudos de exames de imagem abaixo de forma objetiva, correlacionando com o quadro clínico e apontando lacunas ou próximos passos (sem inventar achados):

    Paciente: {paciente.get('identificacao', '')}
    Admissão: {(paciente.get('admissao') or '')[:1500]}
    Laudos de imagem:
    {(paciente.get('exames_imagem') or '')[:4000]}
    Fontes: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt)
    return res.strip() if res else None

def gerar_interpretacao_exames(paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=10000)
    prompt = f"""
    Faça uma interpretação clínica objetiva e direta dos exames deste paciente (sem inventar valores):
    - **Gasometrias arteriais e venosas**
    - **Tendências laboratoriais e curva** (melhora, piora ou estabilidade)
    - **Culturas / imagem / alertas**

    Paciente: {paciente.get('identificacao', '')}
    Exames: {combinar_exames_para_analise(paciente)[:4000]}
    Fontes: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt)
    return res.strip() if res else None

def gerar_interpretacao_caso(paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=12000)
    prompt = f"""
    Escreva a interpretação do caso exatamente neste estilo narrativo em atos, tabelas e condutas (sem inventar dados que não estejam no prontuário):

    ## O caso contado como uma história
    ### O fio condutor
    (1 frase curta + diagrama em bloco de código ASCII conectando as comorbidades/fatores aos órgãos e desfechos)

    ### Ato 1: os sintomas
    (História, exame, integração em tópicos, farmacologia)

    ### Ato 2: por que o evento aconteceu?
    (Tabela comparativa das hipóteses / mecanismos, como pensar, farmacologia)

    ### Ato 3: o rim / órgãos-alvo
    (Linha do tempo, fisiologia, efeito de fármacos, cascata de complicações)

    ### Ato 4: pistas laboratoriais / hepáticas / complementares
    (Achados e implicações farmacocinéticas)

    ### Desfecho: o que fazer
    1. ...
    2. ...
    3. ...

    ---

    ## Caso clínico: [título curto]
    **Em uma frase:** ...
    **Ajustes de leitura / ressalvas:** ...

    ### 1. Fisiopatologia e hipóteses
    ### 2. Lacunas na investigação
    ### 3. Correlação com exames e curva
    ### 4. Farmacologia aplicada
    (Tabela Markdown: Fármaco | Como age | Problema aqui | Conduta a considerar)
    ### 5. Conduta prática (urgente vs. depois)

    DADOS DO PACIENTE:
    Identificação: {paciente.get('identificacao', '')}
    CASO: {(paciente.get('sintese_caso') or '')[:3000]}
    Admissão: {(paciente.get('admissao') or '')[:2000]}
    Evoluções: {(paciente.get('evolucao_livre') or '')[:2000]}
    Exames: {combinar_exames_para_analise(paciente)[:3000]}
    Prescrição: {combinar_prescricao_para_analise(paciente)[:2000]}
    Fontes: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt)
    return res.strip() if res else None

def gerar_mnemonico_caso(paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=12000)
    prompt = f"""
    Monte o mnemônico **CASO** (Clínica | Achados | Suporte terapêutico | Origem da doença) em Markdown, sem inventar dados:
    - C — CLÍNICA DO PACIENTE
    - A — ACHADOS COMPLEMENTARES
    - S — SUPORTE TERAPÊUTICO
    - O — ORIGEM DA DOENÇA

    Paciente: {paciente.get('identificacao', '')}
    Admissão: {(paciente.get('admissao') or '')[:3000]}
    Evoluções: {(paciente.get('evolucao_livre') or '')[:3000]}
    Exames: {combinar_exames_para_analise(paciente)[:3500]}
    Prescrição: {combinar_prescricao_para_analise(paciente)[:2500]}
    Procedimentos: {(paciente.get('procedimentos') or '')[:1800]}
    Fontes: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt)
    return res.strip() if res else None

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
    for linha in linhas[idx_inicio:]:
        m_top = re.match(r"^\s*(?:•|-|\*)\s+(.*)$", linha)
        if m_top:
            if not em_ul:
                html_parts.append("<ul>")
                em_ul = True
            html_parts.append(f"<li>{html.escape(m_top.group(1).strip())}</li>")
        else:
            if em_ul:
                html_parts.append("</ul>")
                em_ul = False
            html_parts.append(f"<p>{html.escape(linha.strip())}</p>")
    if em_ul:
        html_parts.append("</ul>")
    return "".join(html_parts)

def gerar_flashcard_questao(questao, dados_app):
    refs = obter_fontes_combinadas(dados_app, limite_chars=10000) if questao.get("usar_refs_gerais", True) else ""
    prompt_fc = f"""
    Gere um flashcard clínico curto com Resposta, parágrafo síntese e tópicos em bullet.
    Assunto: {questao.get('assunto', '')}
    Enunciado: {questao.get('enunciado', '')}
    Alternativas: {questao.get('alternativas', '')}
    Correta: {questao.get('resposta_correta', '')}
    Referências: {refs}
    """
    res = gerar_resposta_gemini(prompt_fc)
    return res.strip() if res else None

def extrair_questoes_prova_pdf(texto_pdf, nome_prova):
    prompt = f"""
    Extraia as questões objetivas da prova "{nome_prova}" abaixo como JSON:
    [{{"numero": "1", "especialidade": "", "assunto": "", "enunciado": "", "alternativas": ""}}]
    TEXTO: {texto_pdf}
    """
    res = gerar_resposta_gemini(prompt)
    if not res:
        return []
    try:
        dados_q = json.loads(res.replace("```json", "").replace("```", "").strip())
        return dados_q if isinstance(dados_q, list) else []
    except Exception:
        return []

def parsear_gabarito_texto(texto_gab):
    mapa = {}
    for linha in (texto_gab or "").splitlines():
        m = re.match(r"^\s*(\d+)\s*[-:.)]?\s*([A-Ea-e])\b", linha)
        if m:
            mapa[str(int(m.group(1)))] = m.group(2).upper()
    return mapa

def renderizar_prontuario_paciente(paciente, dados):
    normalizar_dados({"pacientes": [paciente]})
    st.subheader(f"Prontuário: {paciente['identificacao']}")

    soap_min_key = f"soap_minimizado_{paciente['id']}"
    st.session_state.setdefault(soap_min_key, False)
    with st.container(border=True):
        c1, c2, c3 = st.columns([3.5, 1.25, 1.25])
        c1.markdown("### Resumo Clínico (SOAP)")
        if c2.button("Expandir SOAP" if st.session_state[soap_min_key] else "Minimizar SOAP", key=f"btn_min_soap_{paciente['id']}"):
            st.session_state[soap_min_key] = not st.session_state[soap_min_key]
            st.rerun()
        if c3.button("Atualizar SOAP", key=f"btn_upd_soap_{paciente['id']}"):
            with st.spinner("Atualizando SOAP..."):
                if atualizar_resumo_soap(paciente, dados) and salvar_dados(dados):
                    st.rerun()
        if not st.session_state[soap_min_key] and paciente.get("resumo_soap"):
            st.markdown(paciente["resumo_soap"])

    aba1, aba2, aba3, aba4, aba5, aba6 = st.tabs([
        "Admissão", "Evoluções", "Exames", "Prescrições", "Procedimentos & Fotos", "CASO"
    ])

    with aba1:
        with st.expander("Extrair admissão de um PDF anexado", expanded=False):
            pdf_adm = st.file_uploader("Anexar PDF da admissão", type=["pdf"], key=f"pdf_adm_{paciente['id']}")
            modo_adm = st.radio(
                "Como aplicar:",
                ["Acrescentar à admissão existente", "Substituir admissão atual"],
                horizontal=True,
                key=f"modo_adm_{paciente['id']}"
            )
            if st.button("Extrair Admissão do PDF", key=f"btn_adm_{paciente['id']}") and pdf_adm:
                txt_pdf, _ = extrair_texto_pdf(pdf_adm, max_paginas=50, max_chars=45000)
                if txt_pdf.strip():
                    res = gerar_resposta_gemini(f"Extraia QP, HMA, antecedentes, exame físico e hipóteses:\n{txt_pdf}")
                    if res:
                        paciente["admissao"] = res.strip() if modo_adm.startswith("Substituir") else _acrescentar_texto_sem_duplicar(paciente.get("admissao", ""), res.strip())
                        if salvar_dados(dados):
                            st.rerun()
        paciente["admissao"] = st.text_area("Admissão (Anamnese e Exame Físico)", value=paciente.get("admissao", ""), height=220, key=f"adm_{paciente['id']}")
        col_a1, col_a2 = st.columns([1.2, 1.8])
        if col_a1.button("Salvar Admissão", key=f"save_adm_{paciente['id']}") and salvar_dados(dados):
            st.success("Admissão salva.")
        if col_a2.button("Extrair exames da anamnese / exame físico", key=f"ext_ex_adm_{paciente['id']}"):
            with st.spinner("Extraindo exames..."):
                obj_ex = extrair_exames_de_texto_clinico(paciente.get("admissao", ""))
                if obj_ex:
                    _aplicar_exames_extraidos(paciente, obj_ex)
                    if salvar_dados(dados):
                        st.rerun()

    with aba2:
        evo_exp_key = f"evo_expandir_todas_{paciente['id']}"
        st.session_state.setdefault(evo_exp_key, False)
        ce1, ce2 = st.columns([3.5, 1.5])
        ce1.markdown("### Evoluções")
        if ce2.button("Minimizar todas" if st.session_state[evo_exp_key] else "Expandir todas", key=f"btn_toggle_evo_{paciente['id']}"):
            st.session_state[evo_exp_key] = not st.session_state[evo_exp_key]
            st.rerun()

        nova_evo = st.text_area("Adicionar evolução(ões)", height=130, key=f"nova_evo_{paciente['id']}")
        modo_lote_evo = st.radio("Como dividir ao adicionar:", ["Por bloco (linha em branco)", "Cada linha como uma evolução"], horizontal=True, key=f"modo_lote_evo_{paciente['id']}")
        if st.button("Adicionar Evolução(ões) e Atualizar SOAP", key=f"add_evo_{paciente['id']}") and nova_evo.strip():
            blocos_evo = [b.strip() for b in re.split(r"\n\s*\n+", nova_evo.strip()) if b.strip()] if modo_lote_evo.startswith("Por bloco") else [l.strip() for l in nova_evo.strip().splitlines() if l.strip()]
            for bloco in blocos_evo:
                dt_evo = extrair_data_do_texto(bloco, date.today())
                paciente["evolucoes_lista"].append({
                    "id": f"evo_{datetime.utcnow().timestamp()}_{len(paciente['evolucoes_lista'])}".replace(".", "_"),
                    "data_hora": f"{dt_evo.strftime('%d/%m/%Y')} {datetime.now().strftime('%H:%M')}",
                    "texto": bloco
                })
            sincronizar_texto_evolucoes(paciente)
            sincronizar_curva_automatica(paciente)
            salvar_dados(dados)
            atualizar_resumo_soap(paciente, dados)
            salvar_dados(dados)
            st.rerun()

        busca_evo = st.text_input("Filtrar evoluções (data ou termo)", key=f"busca_evo_{paciente['id']}")
        lista_evo = list(reversed(paciente.get("evolucoes_lista", [])))
        if busca_evo.strip():
            termo = busca_evo.strip().lower()
            lista_evo = [e for e in lista_evo if termo in (e.get("texto", "") + " " + e.get("data_hora", "")).lower()]

        for idx_e, evo in enumerate(lista_evo):
            previa = (evo.get("texto") or "").replace("\n", " ").strip()
            titulo_evo = f"{evo.get('data_hora', 'Sem data')} — {previa[:75] + ('...' if len(previa) > 75 else '')}"
            with st.expander(titulo_evo, expanded=bool(st.session_state[evo_exp_key])):
                st.markdown(evo.get("texto", ""))
                if st.button("Excluir esta evolução", key=f"del_evo_{paciente['id']}_{evo.get('id', idx_e)}"):
                    paciente["evolucoes_lista"] = [x for x in paciente["evolucoes_lista"] if x.get("id") != evo.get("id")]
                    sincronizar_texto_evolucoes(paciente)
                    if salvar_dados(dados):
                        st.rerun()

    with aba3:
        _migrar_gasometrias_e_serie(paciente)
        sincronizar_curva_automatica(paciente)

        with st.expander("Extrair exames de um PDF anexado", expanded=False):
            pdf_ex = st.file_uploader("Anexar PDF de exames", type=["pdf"], key=f"pdf_ex_{paciente['id']}")
            if st.button("Extrair Exames do PDF", key=f"btn_ex_{paciente['id']}") and pdf_ex:
                txt_ex, _ = extrair_texto_pdf(pdf_ex, max_paginas=50, max_chars=50000)
                if txt_ex.strip():
                    obj_ex = extrair_exames_de_texto_clinico(txt_ex)
                    if obj_ex:
                        _aplicar_exames_extraidos(paciente, obj_ex)
                        if salvar_dados(dados):
                            st.rerun()

        with st.expander("Laudos de exames de imagem", expanded=False):
            paciente["exames_imagem"] = st.text_area(
                "Adicionar / editar laudos de imagem (RNM, TC, ECO, USG, RX)",
                value=paciente.get("exames_imagem", ""),
                height=140,
                key=f"img_laudos_{paciente['id']}"
            )
            li1, li2 = st.columns([1.2, 1.3])
            if li1.button("Salvar laudos de imagem", key=f"save_img_laudos_{paciente['id']}") and salvar_dados(dados):
                st.success("Laudos de imagem salvos.")
            if li2.button("Interpretar imagem", key=f"btn_interp_img_{paciente['id']}"):
                with st.spinner("Interpretando laudos de imagem..."):
                    interp_img = gerar_interpretacao_imagem(paciente, dados)
                    if interp_img:
                        paciente["interpretacao_imagem"] = interp_img
                        if salvar_dados(dados):
                            st.rerun()
            if paciente.get("interpretacao_imagem"):
                st.markdown(
                    f'<div class="modelo-prescricao-box">{paciente["interpretacao_imagem"]}</div>',
                    unsafe_allow_html=True
                )

        col_ex_btn1, col_ex_btn2 = st.columns([1.6, 1.2])
        if col_ex_btn1.button("Puxar exames da admissão", key=f"pull_ex_adm_{paciente['id']}"):
            obj_ex = extrair_exames_de_texto_clinico(paciente.get("admissao", ""))
            if obj_ex:
                _aplicar_exames_extraidos(paciente, obj_ex)
                if salvar_dados(dados):
                    st.rerun()
        if col_ex_btn2.button("Interpretar exames", key=f"btn_interp_ex_{paciente['id']}"):
            with st.spinner("Interpretando exames..."):
                interp_ex = gerar_interpretacao_exames(paciente, dados)
                if interp_ex:
                    paciente["interpretacao_exames"] = interp_ex
                    if salvar_dados(dados):
                        st.rerun()

        cg1, cg2 = st.columns(2)
        paciente["exames_gasometrias_arteriais"] = cg1.text_area("Gasometrias arteriais", value=paciente.get("exames_gasometrias_arteriais", ""), height=120, key=f"gaso_art_{paciente['id']}")
        paciente["exames_gasometrias_venosas"] = cg2.text_area("Gasometrias venosas", value=paciente.get("exames_gasometrias_venosas", ""), height=120, key=f"gaso_ven_{paciente['id']}")
        paciente["exames_laboratoriais"] = st.text_area("Laboratório", value=paciente.get("exames_laboratoriais", ""), height=130, key=f"lab_{paciente['id']}")
        paciente["exames_culturas"] = st.text_area("Culturas", value=paciente.get("exames_culturas", ""), height=105, key=f"cult_{paciente['id']}")
        paciente["exames"] = st.text_area("Outros exames", value=paciente.get("exames", ""), height=105, key=f"out_ex_{paciente['id']}")
        if st.button("Salvar Exames", key=f"save_ex_{paciente['id']}"):
            sincronizar_curva_automatica(paciente)
            if salvar_dados(dados):
                st.success("Exames salvos e curva atualizada.")
                st.rerun()

        if paciente.get("interpretacao_exames"):
            st.markdown("### Interpretação dos exames")
            st.markdown(f'<div class="modelo-prescricao-box">{paciente["interpretacao_exames"]}</div>', unsafe_allow_html=True)

        st.divider()
        st.markdown("### Curva evolutiva de exames (automática)")

        q1, q2, q3, q4, q5 = st.columns([1.2, 1.3, 1.1, 1.2, 1.0])
        q_data = q1.text_input("Data (DD/MM/AAAA)", value=date.today().strftime("%d/%m/%Y"), key=f"curva_dt_{paciente['id']}")
        q_tipo = q2.selectbox("Exame", EXAMES_CURVA_OPCOES, key=f"curva_tipo_{paciente['id']}")
        q_custom = q3.text_input("Se 'Outro', qual?", key=f"curva_custom_{paciente['id']}")
        q_valor = q4.text_input("Valor", placeholder="Ex.: 1.9 ou 10.1", key=f"curva_val_{paciente['id']}")
        q_origem = q5.selectbox("Origem", ["lab", "arterial", "venosa"], key=f"curva_ori_{paciente['id']}")

        if st.button("Adicionar à curva", key=f"add_curva_{paciente['id']}"):
            nome_ex = (q_custom.strip() if q_tipo == "Outro" else q_tipo).strip()
            if q_data.strip() and nome_ex and _parse_numero_curva(q_valor) is not None:
                paciente["exames_serie"].append({"data": q_data.strip(), "exame": nome_ex, "valor": q_valor.strip(), "origem": q_origem})
                if salvar_dados(dados):
                    st.rerun()

        serie = paciente.get("exames_serie", [])
        if serie:
            exames_disp = sorted({r.get("exame", "") for r in serie if r.get("exame")})
            sel_curvas = st.multiselect("Exames na curva", options=exames_disp, default=exames_disp[:4], key=f"ms_curvas_{paciente['id']}")
            registros_plot = []
            for r in serie:
                if r.get("exame") not in sel_curvas:
                    continue
                dt_obj = _parse_data_curva(r.get("data"))
                num_val = _parse_numero_curva(r.get("valor"))
                if dt_obj and num_val is not None:
                    registros_plot.append({"data": dt_obj, "exame": r.get("exame"), "serie": f"{r.get('exame')} ({r.get('origem', 'lab')})", "valor": num_val})
            if registros_plot:
                df_plot = pd.DataFrame(registros_plot).sort_values("data")
                cols_m = st.columns(min(4, len(sel_curvas) or 1))
                for i_ex, nome_ex in enumerate(sel_curvas):
                    sub = df_plot[df_plot["exame"] == nome_ex]
                    if len(sub) >= 1:
                        primeiro = float(sub.iloc[0]["valor"])
                        ultimo = float(sub.iloc[-1]["valor"])
                        diff = ultimo - primeiro
                        pct = (diff / primeiro * 100.0) if primeiro != 0 else 0.0
                        cols_m[i_ex % len(cols_m)].metric(
                            label=nome_ex,
                            value=f"{ultimo:g}",
                            delta=f"{diff:+g} ({pct:+.0f}%)" if len(sub) > 1 else "1 ponto"
                        )
                pivot = df_plot.pivot_table(index="data", columns="serie", values="valor", aggfunc="last")
                st.line_chart(pivot)

    with aba4:
        migrar_prescricao_itens(paciente)
        with st.expander("Anexar PDF da prescrição", expanded=False):
            pdf_presc = st.file_uploader("Anexar PDF da prescrição", type=["pdf"], key=f"pdf_presc_{paciente['id']}")
            if st.button("Extrair Prescrição e Interpretar PDF", key=f"btn_presc_pdf_{paciente['id']}") and pdf_presc:
                txt_p, _ = extrair_texto_pdf(pdf_presc, max_paginas=50, max_chars=45000)
                if txt_p.strip():
                    obj_p = interpretar_prescricao_pdf_e_anotacoes(txt_p, paciente, dados)
                    if obj_p:
                        for chave, _, _ in CATEGORIAS_PRESCRICAO_PADRAO:
                            itens_novos = [normalizar_texto_prescricao(x) for x in (obj_p.get(chave) or []) if str(x).strip()]
                            if itens_novos:
                                paciente[chave] = itens_novos
                        if obj_p.get("anotacoes_finais"):
                            paciente["justificativa_prescricao"] = str(obj_p["anotacoes_finais"]).strip()
                        _, txt_mod = montar_modelo_prescricao(paciente)
                        paciente["prescricao_modelo"] = txt_mod
                        if salvar_dados(dados):
                            st.rerun()

        for chave, titulo, ph in CATEGORIAS_PRESCRICAO_PADRAO:
            val_atual = "\n".join(paciente.get(chave, []))
            novo_val = st.text_area(titulo, value=val_atual, placeholder=ph, height=85, key=f"presc_{paciente['id']}_{chave}")
            paciente[chave] = [normalizar_texto_prescricao(x) for x in novo_val.splitlines() if x.strip()]

        md_mod, txt_mod = montar_modelo_prescricao(paciente)
        paciente["prescricao_modelo"] = txt_mod

        cp1, cp2, cp3 = st.columns([1.1, 1.3, 1.3])
        if cp1.button("Salvar Prescrição", type="primary", key=f"save_presc_{paciente['id']}") and salvar_dados(dados):
            st.success("Prescrição salva.")
        if cp2.button("Interpretar prescrição", key=f"gen_anot_presc_{paciente['id']}"):
            with st.spinner("Interpretando prescrição..."):
                anot = gerar_anotacoes_finais_prescricao(paciente, dados)
                if anot:
                    paciente["justificativa_prescricao"] = anot
                    if salvar_dados(dados):
                        st.rerun()
        if cp3.button("Interpretar fármacos", key=f"gen_interp_farm_{paciente['id']}"):
            with st.spinner("Interpretando fármacos..."):
                interp = gerar_interpretacao_farmacos(paciente, dados)
                if interp:
                    paciente["interpretacao_farmacos"] = interp
                    if salvar_dados(dados):
                        st.rerun()

        st.divider()
        st.markdown("### Prescrição completa (atualizada ao preencher)")
        if md_mod:
            st.markdown(f'<div class="modelo-prescricao-box">{md_mod}</div>', unsafe_allow_html=True)
            with st.expander("Copiar prescrição completa (texto puro)", expanded=False):
                st.code(txt_mod, language="text")

        if paciente.get("justificativa_prescricao"):
            st.markdown("### Interpretação da prescrição")
            st.markdown(f'<div class="modelo-prescricao-box">{paciente["justificativa_prescricao"]}</div>', unsafe_allow_html=True)
        if paciente.get("interpretacao_farmacos"):
            st.markdown("### Interpretação dos fármacos")
            st.markdown(f'<div class="modelo-prescricao-box">{paciente["interpretacao_farmacos"]}</div>', unsafe_allow_html=True)

    with aba5:
        paciente["procedimentos"] = st.text_area("Procedimentos e Laudos", value=paciente.get("procedimentos", ""), height=160, key=f"proc_{paciente['id']}")
        fotos = st.file_uploader("Fotos", type=["png", "jpg", "jpeg"], accept_multiple_files=True, key=f"fotos_{paciente['id']}")
        if st.button("Salvar Procedimentos e Fotos", key=f"save_proc_{paciente['id']}"):
            for f in fotos or []:
                c = upload_foto_supabase(f, paciente["id"])
                if c:
                    paciente["fotos"].append({"caminho": c, "nome": f.name})
            if salvar_dados(dados):
                st.success("Salvo.")
        if paciente.get("fotos"):
            cols = st.columns(3)
            for idx, item in enumerate(paciente["fotos"]):
                url = obter_url_foto(item.get("caminho"))
                if url:
                    cols[idx % 3].image(url, caption=item.get("nome", "Foto"), use_container_width=True)

    with aba6:
        st.markdown("### Mnemônico CASO")
        cc1, cc2 = st.columns([1.3, 1.3])
        if cc1.button("Gerar / Atualizar CASO", type="primary", key=f"gen_caso_{paciente['id']}"):
            with st.spinner("Gerando mnemônico CASO..."):
                caso_txt = gerar_mnemonico_caso(paciente, dados)
                if caso_txt:
                    paciente["sintese_caso"] = caso_txt
                    if salvar_dados(dados):
                        st.rerun()
        if cc2.button("Interpretar CASO", key=f"gen_interp_caso_{paciente['id']}"):
            with st.spinner("Escrevendo interpretação em atos..."):
                interp_caso = gerar_interpretacao_caso(paciente, dados)
                if interp_caso:
                    paciente["interpretacao_caso"] = interp_caso
                    if salvar_dados(dados):
                        st.rerun()

        if paciente.get("sintese_caso"):
            st.markdown(paciente["sintese_caso"])
        with st.expander("Editar texto do CASO", expanded=not bool(paciente.get("sintese_caso"))):
            paciente["sintese_caso"] = st.text_area("CASO (Markdown)", value=paciente.get("sintese_caso", ""), height=240, key=f"txt_caso_{paciente['id']}")
            if st.button("Salvar CASO", key=f"save_caso_{paciente['id']}") and salvar_dados(dados):
                st.success("CASO salvo.")

        if paciente.get("interpretacao_caso"):
            st.divider()
            st.markdown("### Interpretação do CASO")
            st.markdown(f'<div class="modelo-prescricao-box">{paciente["interpretacao_caso"]}</div>', unsafe_allow_html=True)
            with st.expander("Editar interpretação do CASO", expanded=False):
                paciente["interpretacao_caso"] = st.text_area("Interpretação do CASO", value=paciente.get("interpretacao_caso", ""), height=220, key=f"txt_interp_caso_{paciente['id']}")
                if st.button("Salvar interpretação do CASO", key=f"save_interp_caso_{paciente['id']}") and salvar_dados(dados):
                    st.success("Interpretação do CASO salva.")


dados = carregar_dados()
estrutura = dados["estrutura_subrodizios"]
st.session_state.setdefault("area_principal_ativa", "Registro de Pacientes")
st.session_state.setdefault("prova_pdf_questoes", [])
st.session_state.setdefault("prova_pdf_nome", "")

with st.sidebar:
    st.title("Caderno Clínico")
    area_ativa = st.session_state["area_principal_ativa"]
    if st.button("● Registro de Pacientes" if area_ativa == "Registro de Pacientes" else "Registro de Pacientes", key="btn_card_pacientes", use_container_width=True):
        st.session_state["area_principal_ativa"] = "Registro de Pacientes"
        st.rerun()
    if st.button("● Caderno de Erros" if area_ativa == "Caderno de Erros" else "Caderno de Erros", key="btn_card_erros", use_container_width=True):
        st.session_state["area_principal_ativa"] = "Caderno de Erros"
        st.rerun()

    if area_ativa == "Registro de Pacientes":
        st.divider()
        ano = st.selectbox("Ano do Internato", list(estrutura.keys()))
        rodizio = st.selectbox("Rodízio", list(estrutura[ano].keys()))
        lista_subs = estrutura[ano][rodizio] or ["Geral"]
        subrodizio = st.selectbox("Sub-rodízio", lista_subs)
        st.divider()
        menu = st.radio(
            "Seções do registro",
            ["Meus Pacientes", "Minhas Referências (PDF/Links)", "Importar do Google Docs"],
            label_visibility="collapsed",
            key="secao_registro"
        )
    else:
        ano = list(estrutura.keys())[0]
        rodizio = list(estrutura[ano].keys())[0]
        subrodizio = estrutura[ano][rodizio][0] if estrutura[ano][rodizio] else "Geral"
        menu = "Caderno de Erros"

if menu == "Caderno de Erros":
    st.header("Caderno de Erros")
    for questao in dados.get("caderno_erros", []):
        titulo = " · ".join(p for p in [questao.get("assunto") or "Questão", questao.get("prova") or "", questao.get("especialidade") or ""] if p)
        with st.expander(titulo, expanded=False):
            st.write(questao.get("enunciado", ""))
            st.text(questao.get("alternativas", ""))
            if questao.get("flashcard"):
                st.markdown(f'<div class="flashcard-mini">{formatar_flashcard_html(questao["flashcard"])}</div>', unsafe_allow_html=True)
            if questao.get("revisao"):
                st.markdown(questao["revisao"])

elif menu == "Minhas Referências (PDF/Links)":
    st.header("Base de Referências")
    pdfs = st.file_uploader("Upload de PDFs", type=["pdf"], accept_multiple_files=True)
    links = st.text_area("Links científicos de referência")
    if st.button("Salvar Referências na Nuvem", type="primary"):
        acum = dados.get("referencias_texto", "")
        for pdf in pdfs or []:
            txt, total = extrair_texto_pdf(pdf, max_paginas=250, max_chars=120000)
            acum += f"\n--- FONTE PDF: {pdf.name} ({total} pág.) ---\n{txt}\n"
        if links.strip():
            acum += f"\n--- LINKS DE REFERÊNCIA ---\n{links.strip()}\n"
        dados["referencias_texto"] = acum
        if salvar_dados(dados):
            st.success("Referências salvas no Supabase.")

elif menu == "Importar do Google Docs":
    st.header("Importar Caso do Google Docs")
    texto_docs = st.text_area("Cole o texto:", height=220)
    if st.button("Organizar e Salvar Paciente") and texto_docs.strip():
        resp = gerar_resposta_gemini(f'Retorne JSON com "identificacao", "admissao", "evolucoes", "exames", "prescricao", "procedimentos":\n{texto_docs}')
        if resp:
            try:
                est = json.loads(resp.replace("```json", "").replace("```", "").strip())
                dados["pacientes"].append({
                    "id": str(datetime.utcnow().timestamp()).replace(".", "_"),
                    "ano": ano, "rodizio": rodizio, "subrodizio": subrodizio,
                    "identificacao": extrair_identificacao_limpa(est.get("identificacao", "Paciente Importado")),
                    "admissao": formatar_campo_clinico(est.get("admissao", "")),
                    "evolucao_livre": formatar_campo_clinico(est.get("evolucoes", "")),
                    "exames_laboratoriais": formatar_campo_clinico(est.get("exames", "")),
                    "presc_itens_continuos": [normalizar_texto_prescricao(x) for x in _texto_para_linhas_itens(formatar_campo_clinico(est.get("prescricao", "")))],
                    "procedimentos": formatar_campo_clinico(est.get("procedimentos", "")),
                })
                if salvar_dados(dados):
                    st.success("Caso importado e salvo.")
            except Exception as e:
                st.error(f"Erro: {e}")

else:
    st.header(f"{ano} › {rodizio} › {subrodizio}")
    pacientes_filtrados = [p for p in dados["pacientes"] if p["ano"] == ano and p["rodizio"] == rodizio and p["subrodizio"] == subrodizio]
    with st.expander("Cadastrar novo paciente neste sub-rodízio"):
        novo_nome = st.text_input("Identificação / Iniciais e Leito")
        if st.button("Criar Ficha") and novo_nome.strip():
            dados["pacientes"].append({
                "id": str(datetime.utcnow().timestamp()).replace(".", "_"),
                "ano": ano, "rodizio": rodizio, "subrodizio": subrodizio,
                "identificacao": novo_nome.strip()
            })
            if salvar_dados(dados):
                st.rerun()
    st.session_state.setdefault("paciente_selecionado_id", None)
    paciente_sel = next((p for p in pacientes_filtrados if p["id"] == st.session_state["paciente_selecionado_id"]), None)
    if paciente_sel:
        if st.button("← Voltar para Meus Pacientes"):
            st.session_state["paciente_selecionado_id"] = None
            st.rerun()
        st.divider()
        renderizar_prontuario_paciente(paciente_sel, dados)
    else:
        for pac in pacientes_filtrados:
            with st.container(border=True):
                c1, c2 = st.columns([4, 1.3])
                c1.markdown(f"### {pac['identificacao']}")
                if c2.button("Abrir prontuário →", key=f"abrir_{pac['id']}", use_container_width=True):
                    st.session_state["paciente_selecionado_id"] = pac["id"]
                    st.rerun()
