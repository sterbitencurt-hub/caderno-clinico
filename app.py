import streamlit as st
import json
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

# --- FONTES DO SISTEMA (BASE RENAME / SUS E BOAS PRÁTICAS) ---
FONTES_DO_SISTEMA = """
[FONTE DO SISTEMA — RENAME / SUS — DIRETRIZES DE APOIO POSOLÓGICO E DISPONIBILIDADE]
- Finalidade: Apoiar conferência de disponibilidade no SUS (Relação Nacional de Medicamentos Essenciais - RENAME), vias de administração, apresentações usuais e alertas posológicos básicos.
- Regra crítica de uso: A RENAME define a relação de medicamentos essenciais do SUS e orientações gerais, mas doses, ajustes para função renal/hepática, diluições institucionais, alergias e protocolos locais devem SEMPRE ser conferidos no PDF da RENAME anexado, em PCDTs vigentes e na prescrição/protocolo do serviço.
- Exemplos frequentes na atenção hospitalar / SUS (conferir apresentação e dose no PDF anexado):
  * Antimicrobianos comuns: ceftriaxona (EV/IM), ampicilina + sulbactam (EV), piperacilina + tazobactam (EV), metronidazol (EV/VO), ciprofloxacino (VO/EV), claritromicina / azitromicina (VO), vancomicina (EV — monitorar função renal/nível sérico conforme protocolo).
  * Analgésicos / antitérmicos / anti-inflamatórios: dipirona (VO/EV), paracetamol (VO), ibuprofeno (VO), morfina / tramadol (conforme protocolo e analgesia escalonada).
  * Profilaxias e gastroproteção: omeprazol (VO/EV), enoxaparina / heparina não fracionada (SC — avaliar risco de sangramento e clearance de creatinina).
  * Cardiovasculares / metabólicos / respiratórios: losartana, anlodipino, hidroclorotiazida, furosemida (VO/EV), metformina (atenção a IR/sepse/contraste), insulina regular e NPH (SC/EV conforme protocolo), salbutamol / corticoide sistêmico (inalatório/VO/EV conforme diretriz).
  * Hidratação e eletrólitos: soro fisiológico 0,9%, ringer lactato, cloreto de potássio, gluconato de cálcio (corrigir conforme distúrbio eletrolítico e monitorização).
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
    if chave in mapa:
        return mapa[chave]
    return chave.replace("_", " ").capitalize()

def formatar_valor_simples(valor):
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, list):
        itens = [formatar_valor_simples(v) for v in valor if formatar_valor_simples(v)]
        return ", ".join(itens)
    if isinstance(valor, dict):
        partes = []
        for k, v in valor.items():
            v_fmt = formatar_valor_simples(v)
            if v_fmt:
                partes.append(f"{formatar_rotulo(k)}: {v_fmt}")
        return " | ".join(partes)
    return str(valor).strip()

def formatar_campo_clinico(conteudo):
    if not conteudo:
        return ""
    if isinstance(conteudo, str):
        return conteudo.strip()
    if isinstance(conteudo, list):
        linhas = []
        for item in conteudo:
            texto_item = formatar_valor_simples(item)
            if texto_item:
                linhas.append(f"• {texto_item}")
        return "\n".join(linhas)
    if isinstance(conteudo, dict):
        linhas = []
        for chave, valor in conteudo.items():
            rotulo = formatar_rotulo(chave)
            if isinstance(valor, list):
                linhas.append(f"{rotulo}:")
                for sub in valor:
                    sub_txt = formatar_valor_simples(sub)
                    if sub_txt:
                        linhas.append(f"  • {sub_txt}")
            elif isinstance(valor, dict):
                sub_txt = formatar_valor_simples(valor)
                if sub_txt:
                    linhas.append(f"{rotulo}: {sub_txt}")
            else:
                val_txt = formatar_valor_simples(valor)
                if val_txt:
                    linhas.append(f"{rotulo}: {val_txt}")
        return "\n".join(linhas)
    return str(conteudo).strip()

def extrair_identificacao_limpa(identificacao):
    if isinstance(identificacao, dict):
        nome = identificacao.get("nome") or identificacao.get("identificacao") or ""
        saps = identificacao.get("saps3")
        base = str(nome).strip() or "Paciente Importado"
        if saps and str(saps).strip():
            return f"{base} (SAPS 3: {str(saps).strip()})"
        return base
    return formatar_valor_simples(identificacao) or "Paciente Importado"

def migrar_evolucoes(paciente):
    if isinstance(paciente.get("evolucoes_lista"), list) and paciente["evolucoes_lista"]:
        return paciente["evolucoes_lista"]
    raw = (paciente.get("evolucao_livre") or "").strip()
    if not raw:
        return []
    blocos = [b.strip() for b in re.split(r"\n\s*\n+", raw) if b.strip()]
    lista = []
    for idx, b in enumerate(blocos):
        m = re.match(r"^\[([^\]]+)\]\s*(.*)$", b, flags=re.S)
        if m:
            dt_str, txt_str = m.group(1).strip(), m.group(2).strip()
        else:
            dt_str, txt_str = "Registro anterior", b
        lista.append({
            "id": f"evo_{idx}_{datetime.utcnow().timestamp()}_{idx}".replace(".", "_"),
            "data_hora": dt_str,
            "texto": txt_str
        })
    return lista

def sincronizar_texto_evolucoes(paciente):
    partes = []
    for item in paciente.get("evolucoes_lista", []):
        dt_h = (item.get("data_hora") or "").strip()
        txt = (item.get("texto") or "").strip()
        if txt:
            partes.append(f"[{dt_h}] {txt}" if dt_h else txt)
    paciente["evolucao_livre"] = "\n\n".join(partes)

def extrair_data_do_texto(texto, data_padrao):
    if not texto:
        return data_padrao
    m_full = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", texto)
    if m_full:
        d, m, y = int(m_full.group(1)), int(m_full.group(2)), int(m_full.group(3))
        try:
            return date(y, m, d)
        except ValueError:
            pass

    m_short_y = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2})\b", texto)
    if m_short_y:
        d, m, y = int(m_short_y.group(1)), int(m_short_y.group(2)), 2000 + int(m_short_y.group(3))
        try:
            return date(y, m, d)
        except ValueError:
            pass

    m_iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", texto)
    if m_iso:
        y, m, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return date(y, m, d)
        except ValueError:
            pass

    m_dm = re.search(r"\b(\d{1,2})/(\d{1,2})\b", texto)
    if m_dm:
        d, m = int(m_dm.group(1)), int(m_dm.group(2))
        try:
            return date(data_padrao.year, m, d)
        except ValueError:
            pass

    return data_padrao

def _texto_para_linhas_itens(texto_legado):
    if not (texto_legado or "").strip():
        return []
    linhas = []
    for linha in texto_legado.strip().splitlines():
        limpa = re.sub(r"^\s*(?:•|-|\*|\d+[.)])\s*", "", linha).strip()
        if limpa:
            linhas.append(limpa)
    return linhas

def normalizar_texto_prescricao(texto):
    """Converte trechos em CAIXA ALTA para frase/título limpo sem perder unidades ou siglas."""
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
        "mg": "mg",
        "mcg": "mcg",
        "ml": "mL",
        "g": "g",
        "ui": "UI",
        "vo": "VO",
        "ev": "EV",
        "iv": "IV",
        "sc": "SC",
        "im": "IM",
        "sn": "SN",
        "sf": "SF",
        "sg": "SG",
        "rl": "RL",
        "sne": "SNE",
        "sng": "SNG",
        "ssvv": "SSVV",
    }

    def _repl_token(match):
        tok = match.group(0)
        tok_low = tok.lower()
        if tok_low in preservar_lower:
            return preservar_lower[tok_low]
        if len(tok) >= 2 and tok.isupper():
            return tok_low
        return tok

    s = re.sub(r"[A-Za-zÀ-ÖØ-öø-ÿ]+", _repl_token, s)
    s = re.sub(
        r"(\d)(mg/g|mcg|mg|ml|g)\b",
        lambda m: f"{m.group(1)} {'mL' if m.group(2).lower() == 'ml' else m.group(2).lower()}",
        s,
        flags=re.I,
    )
    if s:
        s = s[0].upper() + s[1:]
    return s

def migrar_prescricao_itens(paciente):
    chaves_padrao = [c for c, _, _ in CATEGORIAS_PRESCRICAO_PADRAO]
    for chave in chaves_padrao:
        if not isinstance(paciente.get(chave), list):
            paciente[chave] = []

    if not paciente.get("presc_itens_cuidados_gerais") and (paciente.get("presc_cuidados_gerais") or "").strip():
        paciente["presc_itens_cuidados_gerais"] = _texto_para_linhas_itens(paciente.get("presc_cuidados_gerais", ""))

    if not paciente.get("presc_itens_dieta") and (paciente.get("presc_dieta") or "").strip():
        paciente["presc_itens_dieta"] = _texto_para_linhas_itens(paciente.get("presc_dieta", ""))

    if not paciente.get("presc_itens_hidratacao") and (paciente.get("presc_hidratacao") or "").strip():
        paciente["presc_itens_hidratacao"] = _texto_para_linhas_itens(paciente.get("presc_hidratacao", ""))

    if not paciente.get("presc_itens_continuos"):
        cont_acum = []
        for f in [paciente.get("presc_med_continuos", ""), paciente.get("presc_medicamentos", "")]:
            cont_acum.extend(_texto_para_linhas_itens(f))
        if cont_acum:
            paciente["presc_itens_continuos"] = cont_acum

    if not paciente.get("presc_itens_ev"):
        ev_acum = []
        for f in [paciente.get("presc_antimicrobianos", ""), paciente.get("presc_med_ev", "")]:
            ev_acum.extend(_texto_para_linhas_itens(f))
        if ev_acum:
            paciente["presc_itens_ev"] = ev_acum

    if not paciente.get("presc_itens_vo_outras"):
        vo_acum = []
        for f in [paciente.get("presc_profilaxias", ""), paciente.get("presc_med_vo", "")]:
            vo_acum.extend(_texto_para_linhas_itens(f))
        if vo_acum:
            paciente["presc_itens_vo_outras"] = vo_acum

    if not paciente.get("presc_itens_sintomaticos") and (paciente.get("presc_med_sintomaticos") or "").strip():
        paciente["presc_itens_sintomaticos"] = _texto_para_linhas_itens(paciente.get("presc_med_sintomaticos", ""))

    if not paciente.get("presc_itens_enfermagem"):
        enf_acum = []
        for chave_antiga in [
            "presc_itens_acessos",
            "presc_itens_bh",
            "presc_itens_diurese",
            "presc_itens_dejeccoes",
        ]:
            if isinstance(paciente.get(chave_antiga), list):
                enf_acum.extend([str(x).strip() for x in paciente[chave_antiga] if str(x).strip()])
        for campo_antigo in ["presc_acessos_bh", "presc_hidratacao_acessos", "presc_enfermagem"]:
            if (paciente.get(campo_antigo) or "").strip():
                enf_acum.extend(_texto_para_linhas_itens(paciente.get(campo_antigo, "")))
        if enf_acum:
            paciente["presc_itens_enfermagem"] = enf_acum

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
    s = re.sub(r"^\s*(?:•|-|\*|\d+[.)])\s*", "", str(texto or "")).strip()
    s = normalizar_texto_prescricao(s)
    if s and s[-1] not in ".!?":
        s += "."
    return s

def _inferir_uso_por_categoria(chave_lista):
    mapa_uso = {
        "presc_itens_cuidados_gerais": "Cuidado geral / suporte",
        "presc_itens_dieta": "Nutrição / dieta",
        "presc_itens_hidratacao": "Hidratação / expansão",
        "presc_itens_continuos": "Uso contínuo / conciliação",
        "presc_itens_ev": "Uso agudo / endovenoso",
        "presc_itens_vo_outras": "Uso programado / outras vias",
        "presc_itens_sintomaticos": "Se necessário (SN)",
        "presc_itens_enfermagem": "Cuidado de enfermagem",
    }
    return mapa_uso.get(chave_lista, "Uso clínico")

def _extrair_via_do_texto(texto, chave_lista):
    t = texto.lower()
    if re.search(r"\b(ev|endovenos[ao]|iv|intravenos[ao])\b", t):
        return "EV"
    if re.search(r"\b(vo|via oral|oral)\b", t):
        return "VO"
    if re.search(r"\b(sc|subcutâne[ao]|subcutane[ao])\b", t):
        return "SC"
    if re.search(r"\b(im|intramuscular)\b", t):
        return "IM"
    if re.search(r"\b(sne|sng|enteral|sonda)\b", t):
        return "Enteral (SNE/SNG)"
    if re.search(r"\b(inalatóri[ao]|nebulizaç[ãa]o|inalacao)\b", t):
        return "Inalatória"
    if re.search(r"\b(tópic[ao]|colírio|creme|pomada|ocular)\b", t):
        return "Tópica"
    if chave_lista == "presc_itens_ev":
        return "EV (a conferir)"
    if chave_lista == "presc_itens_vo_outras":
        return "VO / outra via (a conferir)"
    if chave_lista == "presc_itens_continuos":
        return "Conforme item (a conferir)"
    return "—"

def _formatar_item_estruturado_local(item_bruto, chave_lista):
    limpo = _limpar_item_prescricao(item_bruto)
    if not limpo:
        return ""
    uso = _inferir_uso_por_categoria(chave_lista)
    via = _extrair_via_do_texto(limpo, chave_lista)
    if chave_lista in ("presc_itens_cuidados_gerais", "presc_itens_enfermagem"):
        return f"{limpo} — *Uso:* {uso}"
    return f"{limpo} — *Uso:* {uso} | *Via:* {via} | *Posologia:* conforme item"

def _formatar_cabecalho_markdown(cab):
    if not isinstance(cab, dict):
        return ""
    nome = (cab.get("nome_completo") or "").strip()
    pront = (cab.get("prontuario") or "").strip()
    nasc_id = (cab.get("nascimento_idade") or "").strip()
    unid_leito = (cab.get("unidade_leito") or "").strip()
    dt_int = (cab.get("data_internacao") or "").strip()
    peso = (cab.get("peso") or "").strip()
    alergias = (cab.get("alergias") or "").strip()
    dt_hr = (cab.get("data_hora_prescricao") or "").strip()

    if not any([nome, pront, nasc_id, unid_leito, dt_int, peso, alergias, dt_hr]):
        return ""

    return "\n".join([
        "**Identificação do paciente**",
        f"- **Nome completo:** {nome or '—'} | **Registro / Prontuário:** {pront or '—'} | **Data de nascimento / Idade:** {nasc_id or '—'}",
        f"- **Unidade / Enfermaria / Leito:** {unid_leito or '—'} | **Data de internação:** {dt_int or '—'}",
        f"- **Peso:** {peso or '—'} | **Alergias:** {alergias or '—'}",
        f"- **Data e hora da prescrição:** {dt_hr or '—'}",
    ])

def _formatar_cabecalho_texto(cab):
    if not isinstance(cab, dict):
        return ""
    nome = (cab.get("nome_completo") or "").strip()
    pront = (cab.get("prontuario") or "").strip()
    nasc_id = (cab.get("nascimento_idade") or "").strip()
    unid_leito = (cab.get("unidade_leito") or "").strip()
    dt_int = (cab.get("data_internacao") or "").strip()
    peso = (cab.get("peso") or "").strip()
    alergias = (cab.get("alergias") or "").strip()
    dt_hr = (cab.get("data_hora_prescricao") or "").strip()

    if not any([nome, pront, nasc_id, unid_leito, dt_int, peso, alergias, dt_hr]):
        return ""

    return "\n".join([
        "Identificação do paciente",
        f"- Nome completo: {nome or '—'} | Registro / Prontuário: {pront or '—'} | Data de nascimento / Idade: {nasc_id or '—'}",
        f"- Unidade / Enfermaria / Leito: {unid_leito or '—'} | Data de internação: {dt_int or '—'}",
        f"- Peso: {peso or '—'} | Alergias: {alergias or '—'}",
        f"- Data e hora da prescrição: {dt_hr or '—'}",
    ])

def montar_modelo_prescricao(paciente):
    migrar_prescricao_itens(paciente)
    blocos_md = []
    blocos_texto = []

    cab_md = _formatar_cabecalho_markdown(paciente.get("presc_cabecalho"))
    cab_txt = _formatar_cabecalho_texto(paciente.get("presc_cabecalho"))
    if cab_md:
        blocos_md.append(cab_md)
    if cab_txt:
        blocos_texto.append(cab_txt)

    for chave_lista in paciente.get("presc_ordem_topicos", []):
        titulo = TITULOS_PRESCRICAO_POR_CHAVE.get(chave_lista, formatar_rotulo(chave_lista))
        itens_brutos = [str(x).strip() for x in paciente.get(chave_lista, []) if str(x).strip()]
        if itens_brutos:
            itens_md = [_formatar_item_estruturado_local(x, chave_lista) for x in itens_brutos]
            itens_txt = [_limpar_item_prescricao(x) for x in itens_brutos]
            blocos_md.append(f"**{titulo}**\n" + "\n".join(f"- {item}" for item in itens_md if item))
            blocos_texto.append(f"{titulo}:\n" + "\n".join(f"  - {item}" for item in itens_txt if item))

    return "\n\n".join(blocos_md), "\n\n".join(blocos_texto)

def combinar_prescricao_para_analise(paciente):
    _, texto_estruturado = montar_modelo_prescricao(paciente)
    if texto_estruturado.strip():
        return texto_estruturado
    return (paciente.get("prescricao_modelo") or paciente.get("prescricao") or "").strip()

def combinar_exames_para_analise(paciente):
    partes = []
    if (paciente.get("exames_gasometrias") or "").strip():
        partes.append(f"GASOMETRIAS:\n{paciente['exames_gasometrias'].strip()}")
    if (paciente.get("exames_laboratoriais") or "").strip():
        partes.append(f"EXAMES LABORATORIAIS:\n{paciente['exames_laboratoriais'].strip()}")
    if (paciente.get("exames_culturas") or "").strip():
        partes.append(f"CULTURAS & HEMOCULTURAS E RESULTADOS:\n{paciente['exames_culturas'].strip()}")
    if (paciente.get("exames") or "").strip():
        partes.append(f"OUTROS EXAMES / INTERCONSULTAS:\n{paciente['exames'].strip()}")
    return "\n\n".join(partes)

def obter_fontes_combinadas(dados, incluir_sistema=None, limite_chars=18000):
    if incluir_sistema is None:
        incluir_sistema = bool(dados.get("usar_fontes_sistema", True))
    blocos = []
    if incluir_sistema and FONTES_DO_SISTEMA.strip():
        blocos.append(FONTES_DO_SISTEMA.strip())
    refs_usuario = (dados.get("referencias_texto") or "").strip()
    if refs_usuario:
        blocos.append(f"[REFERÊNCIAS E PDFs ANEXADOS PELA USUÁRIA — INCLUINDO RENAME / DIRETRIZES]\n{refs_usuario}")
    if not blocos:
        return "Nenhuma fonte ou referência cadastrada."
    return "\n\n".join(blocos)[:limite_chars]

def extrair_texto_pdf(arquivo_pdf, max_paginas=120, max_chars=80000):
    leitor = PdfReader(arquivo_pdf)
    total_paginas = len(leitor.pages)
    partes = []
    chars_acum = 0
    for idx in range(min(total_paginas, max_paginas)):
        txt_pag = leitor.pages[idx].extract_text() or ""
        if txt_pag.strip():
            bloco = f"[Pág. {idx + 1}]\n{txt_pag.strip()}\n"
            partes.append(bloco)
            chars_acum += len(bloco)
            if chars_acum >= max_chars:
                break
    return "\n".join(partes)[:max_chars], total_paginas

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
        padrao = estrutura_vazia()
        st.session_state["cache_dados_supabase"] = padrao
        return padrao
    except Exception as e:
        st.warning(f"Não foi possível conectar ao Supabase agora (o banco pode estar retomando de pausa): {e}")
        if "cache_dados_supabase" in st.session_state:
            st.info("Exibindo cópia temporária da sessão atual.")
            return st.session_state["cache_dados_supabase"]
        return estrutura_vazia()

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
        st.error(f"Falha ao salvar no Supabase no momento: {e}")
        return False

def upload_foto_supabase(arquivo, pasta_id):
    try:
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
        nome_limpo = arquivo.name.replace(" ", "_")
        caminho = f"{pasta_id}/{timestamp}_{nome_limpo}"
        conteudo = arquivo.getvalue()
        tipo_mime = arquivo.type or "image/jpeg"
        supabase.storage.from_(BUCKET_FOTOS).upload(
            path=caminho,
            file=conteudo,
            file_options={"content-type": tipo_mime}
        )
        return caminho
    except Exception as e:
        st.error(f"Erro ao enviar a foto '{arquivo.name}' para o storage: {e}")
        return None

def obter_url_foto(caminho, forcar_renovacao=False):
    if not caminho:
        return None
    cache_urls = st.session_state.setdefault("cache_urls_fotos", {})
    agora = time.time()
    item_cache = cache_urls.get(caminho)
    if not forcar_renovacao and item_cache and item_cache.get("expira_em", 0) > agora:
        return item_cache.get("url")
    try:
        signed = supabase.storage.from_(BUCKET_FOTOS).create_signed_url(caminho, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        if url:
            cache_urls[caminho] = {"url": url, "expira_em": agora + 3300}
            return url
    except Exception as e:
        st.warning(f"Não foi possível gerar link temporário para a foto: {e}")
    return item_cache.get("url") if item_cache else None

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
    atual_s = (atual or "").strip()
    novo_s = (novo or "").strip()
    if not novo_s:
        return atual_s
    if not atual_s:
        return novo_s
    if novo_s in atual_s:
        return atual_s
    return f"{atual_s}\n\n{novo_s}"

def organizar_prescricao_com_ia(paciente, dados):
    presc_atual = combinar_prescricao_para_analise(paciente)
    if not presc_atual:
        return None
    fontes_apoio = obter_fontes_combinadas(dados, limite_chars=8000)
    prompt_org_presc = f"""
    Organize e padronize a prescrição médica e os cuidados de enfermagem abaixo para ficar limpa, legível e estruturada em Markdown, respeitando rigorosamente a ordem dos tópicos e TODOS os fármacos, doses, diluições, vias, intervalos, volumes e cuidados informados.

    FORMATO POR ITEM:
    - Escreva em frase normal (primeira letra maiúscula e restante em minúsculas — NUNCA em caixa alta/all caps, exceto unidades como mL, UI, VO, EV, SC, IM, SN).
    - Para cada medicamento ou dieta/hidratação, organize contendo:
      **Nome / item** — **Uso:** [contínuo / agudo / profilaxia / sintomático / dieta / hidratação] | **Via:** [VO, EV, SC, IM, enteral, tópica, inalatória ou a conferir] | **Posologia:** [dose, apresentação/diluição, frequência/intervalo, tempo/observação — ou "a conferir" se ausente no texto original].
    - Para cuidados gerais e cuidados de enfermagem, mantenha em tópicos diretos com objetivo/frequência quando informados.

    REGRAS:
    - Não invente medicamentos, doses, diluições, vias ou intervalos que não estejam no texto original.
    - Nunca escreva tags ou colchetes de origem no texto.
    - Mantenha a identificação do paciente no topo (se presente) e cada tópico numerado como seção em negrito.

    PRESCRIÇÃO ORIGINAL:
    {presc_atual}

    REFERÊNCIAS DE APOIO (apenas para conferência de grafia/via quando já sugeridas):
    {fontes_apoio}
    """
    res_org = gerar_resposta_gemini(prompt_org_presc)
    if not res_org:
        return None
    limpo = re.sub(r"\[(?:Fontes? do Sistema|RENAME|SUS|Referências?|PDF)[^\]]*\]", "", res_org.strip())
    return re.sub(r"\n{3,}", "\n\n", limpo).strip()

def atualizar_resumo_soap(paciente, dados):
    fontes_txt = obter_fontes_combinadas(dados, limite_chars=15000)
    prompt_soap = f"""
    Elabore um resumo clínico conciso, claro e organizado no formato **SOAP** (Subjetivo, Objetivo, Avaliação, Plano) para o paciente abaixo, incorporando a admissão e as evoluções mais recentes.
    Utilize as fontes do sistema e referências científicas fornecidas quando relevante para embasar Avaliação e Plano, sem escrever tags ou colchetes de origem no texto.

    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
    ADMISSÃO: {paciente.get('admissao', '')}
    EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
    EXAMES / GASOMETRIAS / CULTURAS: {combinar_exames_para_analise(paciente)}
    PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
    FONTES E REFERÊNCIAS: {fontes_txt}
    """
    res = gerar_resposta_gemini(prompt_soap)
    if res:
        paciente["resumo_soap"] = res.strip()
        return True
    return False

def normalizar_data_iso(valor_data):
    if not valor_data:
        return date.today().isoformat()
    s = str(valor_data).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:10], fmt).date().isoformat()
        except ValueError:
            continue
    return date.today().isoformat()

def parsear_numero(valor_num):
    if isinstance(valor_num, (int, float)):
        return float(valor_num)
    if valor_num is None:
        return None
    s = str(valor_num).strip().replace(",", ".")
    match = re.search(r"-?\d+(?:\.\d+)?", s)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None

def renderizar_prontuario_paciente(paciente, dados):
    normalizar_dados({"pacientes": [paciente]})

    col_tit, col_del = st.columns([4.2, 1])
    with col_tit:
        st.subheader(f"Prontuário: {paciente['identificacao']}")
    with col_del:
        confirm_key = f"confirm_del_{paciente['id']}"
        if not st.session_state.get(confirm_key):
            if st.button("Excluir Paciente", key=f"btn_del_{paciente['id']}"):
                st.session_state[confirm_key] = True
                st.rerun()
        else:
            if st.button("Confirmar Exclusão", key=f"btn_conf_del_{paciente['id']}"):
                dados["pacientes"] = [p for p in dados["pacientes"] if p["id"] != paciente["id"]]
                st.session_state[confirm_key] = False
                salvar_dados(dados)
                st.rerun()
            if st.button("Cancelar", key=f"btn_canc_del_{paciente['id']}"):
                st.session_state[confirm_key] = False
                st.rerun()

    with st.expander("Alterar nome / identificação do paciente"):
        novo_nome_pac = st.text_input(
            "Nova identificação do paciente:",
            value=paciente["identificacao"],
            key=f"edit_nome_pac_{paciente['id']}"
        )
        if st.button("Salvar Novo Nome", key=f"btn_save_nome_{paciente['id']}"):
            if novo_nome_pac.strip():
                paciente["identificacao"] = novo_nome_pac.strip()
                if salvar_dados(dados):
                    st.success("Identificação atualizada.")
                    st.rerun()
            else:
                st.warning("O nome não pode ficar em branco.")

    soap_min_key = f"soap_minimizado_{paciente['id']}"
    st.session_state.setdefault(soap_min_key, False)

    with st.container(border=True):
        c_soap_tit, c_soap_min, c_soap_btn = st.columns([3.5, 1.25, 1.25])
        with c_soap_tit:
            st.markdown("### Resumo Clínico (SOAP)")
        with c_soap_min:
            rotulo_min = "Expandir SOAP" if st.session_state[soap_min_key] else "Minimizar SOAP"
            if st.button(rotulo_min, key=f"btn_min_soap_{paciente['id']}"):
                st.session_state[soap_min_key] = not st.session_state[soap_min_key]
                st.rerun()
        with c_soap_btn:
            if st.button("Atualizar SOAP", key=f"btn_upd_soap_{paciente['id']}"):
                with st.spinner("Atualizando resumo SOAP..."):
                    if atualizar_resumo_soap(paciente, dados):
                        st.session_state[soap_min_key] = False
                        if salvar_dados(dados):
                            st.rerun()

        if st.session_state[soap_min_key]:
            st.markdown('<p class="muted-note">Resumo SOAP minimizado. Clique em "Expandir SOAP" para exibir.</p>', unsafe_allow_html=True)
        elif paciente.get("resumo_soap"):
            st.markdown(paciente["resumo_soap"])
        else:
            st.markdown('<p class="muted-note">O resumo SOAP será gerado automaticamente ao adicionar uma evolução ou clicar em "Atualizar SOAP".</p>', unsafe_allow_html=True)

    aba1, aba2, aba3, aba4, aba5, aba6, aba7 = st.tabs([
        "Admissão",
        "Evoluções",
        "Exames",
        "Prescrições",
        "Procedimentos & Fotos",
        "Síntese para Estudo",
        "Síntese CASO"
    ])

    with aba1:
        st.markdown("### Admissão do Paciente")
        with st.expander("Extrair admissão de um PDF anexado", expanded=False):
            st.caption("Anexe um PDF de admissão, ficha de pronto-socorro ou nota de transferência para estruturar QP, HMA, antecedentes, exame físico e hipóteses.")
            pdf_adm_anexo = st.file_uploader(
                "Anexar PDF da admissão do paciente",
                type=["pdf"],
                accept_multiple_files=False,
                key=f"pdf_adm_{paciente['id']}"
            )
            modo_fusao_adm = st.radio(
                "Como aplicar os dados extraídos do PDF:",
                ["Acrescentar à admissão existente", "Substituir admissão atual"],
                horizontal=True,
                key=f"modo_fusao_adm_{paciente['id']}"
            )
            if st.button("Extrair Admissão do PDF", key=f"btn_ext_pdf_adm_{paciente['id']}"):
                if not pdf_adm_anexo:
                    st.warning("Selecione um arquivo PDF primeiro.")
                else:
                    try:
                        texto_pdf_adm, total_pags_adm = extrair_texto_pdf(pdf_adm_anexo, max_paginas=50, max_chars=45000)
                    except Exception as e:
                        st.error(f"Não foi possível ler o PDF: {e}")
                        texto_pdf_adm, total_pags_adm = "", 0

                    if not texto_pdf_adm.strip():
                        st.warning("Não foi possível extrair texto legível deste PDF (pode ser um PDF escaneado/imagem).")
                    else:
                        with st.spinner(f"Extraindo admissão ({total_pags_adm} pág. no PDF)..."):
                            prompt_ext_adm = f"""
                            Você é um assistente clínico organizando a admissão de um paciente a partir de um PDF anexado.
                            Extraia APENAS os dados presentes no PDF, sem inventar achados, datas ou diagnósticos.
                            Estruture em texto limpo em português (sem JSON bruto e sem tags/colchetes de origem), organizando quando houver:
                            - Queixa principal / duração
                            - HMA / história da internação
                            - Antecedentes / comorbidades / medicações prévias / alergias
                            - Exame físico / sinais vitais de entrada
                            - Hipóteses diagnósticas / lista de problemas

                            TEXTO DO PDF ({pdf_adm_anexo.name}):
                            {texto_pdf_adm}
                            """
                            resp_adm = gerar_resposta_gemini(prompt_ext_adm)
                            if resp_adm:
                                adm_limpa = resp_adm.strip()
                                if modo_fusao_adm.startswith("Substituir"):
                                    paciente["admissao"] = adm_limpa
                                else:
                                    paciente["admissao"] = _acrescentar_texto_sem_duplicar(
                                        paciente.get("admissao", ""), adm_limpa
                                    )
                                if salvar_dados(dados):
                                    st.success("Admissão extraída do PDF e salva.")
                                    st.rerun()

        paciente["admissao"] = st.text_area(
            "Admissão (QP, HMA, Antecedentes, Exame Físico, Hipóteses / Problemas):",
            value=paciente.get("admissao", ""),
            height=220,
            key=f"adm_{paciente['id']}"
        )
        if st.button("Salvar Admissão", key=f"btn_save_adm_{paciente['id']}"):
            if salvar_dados(dados):
                st.success("Admissão salva no Supabase.")

        st.divider()
        st.markdown("### Interpretação do Caso com Fontes do Sistema e Referências")
        interp_min_key = f"interp_minimizada_{paciente['id']}"
        st.session_state.setdefault(interp_min_key, False)

        c_int1, c_int2 = st.columns([2.1, 1.3])
        with c_int1:
            if st.button("Interpretar Caso com Fontes e Referências", key=f"btn_interp_caso_{paciente['id']}"):
                with st.spinner("Correlacionando admissão, evoluções, fontes do sistema e referências..."):
                    fontes_caso = obter_fontes_combinadas(dados, limite_chars=18000)
                    prompt_caso = f"""
                    Atue como preceptor clínico de medicina interna/cirurgia.
                    Analise o caso clínico abaixo correlacionando admissão e evoluções.
                    Utilize as fontes do sistema (incluindo orientações RENAME/SUS quando aplicáveis) e as referências da usuária de forma natural e limpa, sem escrever tags ou colchetes de origem no texto, e sinalizando pontos de atenção ou dados faltantes.

                    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                    ADMISSÃO: {paciente.get('admissao', '')}
                    EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                    EXAMES: {combinar_exames_para_analise(paciente)}
                    PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
                    FONTES DO SISTEMA E REFERÊNCIAS: {fontes_caso}
                    """
                    res_caso = gerar_resposta_gemini(prompt_caso)
                    if res_caso:
                        paciente["interpretacao_caso"] = res_caso
                        st.session_state[interp_min_key] = False
                        salvar_dados(dados)
                        st.rerun()

        with c_int2:
            if paciente.get("interpretacao_caso"):
                rot_int = "Mostrar Interpretação" if st.session_state[interp_min_key] else "Minimizar Interpretação"
                if st.button(rot_int, key=f"btn_min_interp_{paciente['id']}"):
                    st.session_state[interp_min_key] = not st.session_state[interp_min_key]
                    st.rerun()

        if paciente.get("interpretacao_caso"):
            if st.session_state[interp_min_key]:
                st.markdown('<p class="muted-note">Interpretação minimizada. Clique em "Mostrar Interpretação" para exibir.</p>', unsafe_allow_html=True)
            else:
                with st.container(border=True):
                    st.markdown(paciente["interpretacao_caso"])

    with aba2:
        st.markdown("### Adicionar Nova Evolução")
        nova_evolucao = st.text_area(
            "Escreva a nova evolução diária, conduta ou intercorrência:",
            placeholder="Ex.: 14/12/2026 — Paciente estável, aceitando dieta, sem febre...",
            height=110,
            key=f"nova_evo_{paciente['id']}"
        )
        col_dt1, col_dt2, col_dt3 = st.columns([1.4, 1.4, 2])
        with col_dt1:
            data_nova_evo = st.date_input(
                "Data da evolução",
                value=date.today(),
                key=f"data_nova_evo_{paciente['id']}"
            )
        with col_dt2:
            hora_nova_evo = st.time_input(
                "Hora (opcional)",
                value=datetime.now().time().replace(second=0, microsecond=0),
                key=f"hora_nova_evo_{paciente['id']}"
            )
        with col_dt3:
            puxar_data_auto = st.checkbox(
                "Puxar data automaticamente do texto (se houver)",
                value=True,
                key=f"puxar_dt_evo_{paciente['id']}"
            )

        if st.button("Adicionar Evolução e Atualizar SOAP", key=f"btn_add_evo_{paciente['id']}"):
            if nova_evolucao.strip():
                data_final = (
                    extrair_data_do_texto(nova_evolucao, data_nova_evo)
                    if puxar_data_auto
                    else data_nova_evo
                )
                data_hora_str = f"{data_final.strftime('%d/%m/%Y')} {hora_nova_evo.strftime('%H:%M')}"
                paciente["evolucoes_lista"].append({
                    "id": f"evo_{datetime.utcnow().timestamp()}".replace(".", "_"),
                    "data_hora": data_hora_str,
                    "texto": nova_evolucao.strip()
                })
                sincronizar_texto_evolucoes(paciente)
                salvou_evo = salvar_dados(dados)
                soap_ok = False
                with st.spinner("Atualizando resumo SOAP..."):
                    soap_ok = atualizar_resumo_soap(paciente, dados)
                if soap_ok:
                    st.session_state[soap_min_key] = False
                    salvar_dados(dados)
                    if salvou_evo:
                        st.success(f"Evolução salva ({data_hora_str}) e resumo SOAP atualizado.")
                    st.rerun()
                else:
                    if salvou_evo:
                        st.warning(f"Evolução salva ({data_hora_str}), mas o resumo SOAP não pôde ser atualizado agora. Clique em 'Atualizar SOAP' quando desejar.")
                    st.rerun()
            else:
                st.warning("Digite o texto da evolução antes de adicionar.")

        st.divider()
        st.markdown("### Evoluções Registradas")
        if not paciente["evolucoes_lista"]:
            st.info("Nenhuma evolução registrada ainda para este paciente.")
        else:
            conf_all_key = f"conf_del_all_evo_{paciente['id']}"
            if not st.session_state.get(conf_all_key):
                if st.button("Apagar Todas as Evoluções", key=f"btn_del_all_evo_{paciente['id']}"):
                    st.session_state[conf_all_key] = True
                    st.rerun()
            else:
                c_a1, c_a2 = st.columns([1.2, 1])
                with c_a1:
                    if st.button("Confirmar Apagar Todas", key=f"btn_conf_all_evo_{paciente['id']}"):
                        paciente["evolucoes_lista"] = []
                        paciente["resumo_evolucoes"] = ""
                        sincronizar_texto_evolucoes(paciente)
                        st.session_state[conf_all_key] = False
                        if salvar_dados(dados):
                            st.rerun()
                with c_a2:
                    if st.button("Cancelar", key=f"btn_canc_all_evo_{paciente['id']}"):
                        st.session_state[conf_all_key] = False
                        st.rerun()

            for idx, evo in enumerate(paciente["evolucoes_lista"]):
                eid = evo.get("id", f"idx_{idx}")
                with st.expander(f"{evo.get('data_hora', 'Registro')} — Evolução #{idx + 1}", expanded=(idx == len(paciente["evolucoes_lista"]) - 1)):
                    dt_editada = st.text_input(
                        "Data / Hora",
                        value=evo.get("data_hora", ""),
                        key=f"dt_evo_{paciente['id']}_{eid}"
                    )
                    texto_editado = st.text_area(
                        "Texto da evolução",
                        value=evo.get("texto", ""),
                        height=95,
                        key=f"edit_evo_{paciente['id']}_{eid}",
                        label_visibility="collapsed"
                    )
                    c_ed, c_ex = st.columns([1, 1])
                    with c_ed:
                        if st.button("Salvar Alterações", key=f"btn_ed_evo_{paciente['id']}_{eid}"):
                            if texto_editado.strip():
                                paciente["evolucoes_lista"][idx]["data_hora"] = dt_editada.strip()
                                paciente["evolucoes_lista"][idx]["texto"] = texto_editado.strip()
                                sincronizar_texto_evolucoes(paciente)
                                if salvar_dados(dados):
                                    st.success("Evolução atualizada.")
                                    st.rerun()
                    with c_ex:
                        if st.button("Apagar Evolução", key=f"btn_del_evo_{paciente['id']}_{eid}"):
                            paciente["evolucoes_lista"].pop(idx)
                            sincronizar_texto_evolucoes(paciente)
                            if salvar_dados(dados):
                                st.success("Evolução apagada.")
                                st.rerun()

        st.divider()
        st.markdown("### Resumo Organizado das Evoluções")
        if st.button("Gerar Resumo Organizado das Evoluções", key=f"btn_res_evo_{paciente['id']}"):
            if paciente.get("evolucao_livre", "").strip():
                with st.spinner("Organizando resumo das evoluções..."):
                    fontes_evo = obter_fontes_combinadas(dados, limite_chars=14000)
                    prompt_res_evo = f"""
                    Organize e resuma de forma clara, objetiva e cronológica (em tópicos limpos, sem JSON bruto e sem tags/colchetes de origem) as evoluções abaixo deste paciente.
                    Destaque evolução clínica, dispositivos/suporte, intercorrências e condutas/pendências, apoiando-se nas fontes do sistema e referências quando relevante.

                    ADMISSÃO (contexto): {paciente.get('admissao', '')}
                    EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                    FONTES E REFERÊNCIAS: {fontes_evo}
                    """
                    res_evo = gerar_resposta_gemini(prompt_res_evo)
                    if res_evo:
                        paciente["resumo_evolucoes"] = res_evo
                        salvar_dados(dados)
            else:
                st.warning("Adicione ao menos uma evolução para gerar o resumo.")

        if paciente.get("resumo_evolucoes"):
            with st.expander("Visualizar resumo organizado das evoluções", expanded=True):
                st.markdown(paciente["resumo_evolucoes"])

    with aba3:
        st.markdown("### Exames")
        st.markdown('<p class="muted-note">Abra apenas o bloco que desejar preencher ou consultar para manter a visualização limpa.</p>', unsafe_allow_html=True)

        with st.expander("Extrair exames de um PDF anexado", expanded=False):
            st.caption("Anexe um PDF de exames laboratoriais, gasometrias, culturas ou laudos complementares para distribuir nos blocos e alimentar a curva evolutiva.")
            pdf_exames_anexo = st.file_uploader(
                "Anexar PDF de exames do paciente",
                type=["pdf"],
                accept_multiple_files=False,
                key=f"pdf_exames_{paciente['id']}"
            )
            modo_fusao_ex = st.radio(
                "Como aplicar os exames extraídos do PDF:",
                ["Acrescentar aos registros existentes", "Substituir por categoria"],
                horizontal=True,
                key=f"modo_fusao_ex_{paciente['id']}"
            )
            if st.button("Extrair Exames do PDF", key=f"btn_ext_pdf_ex_{paciente['id']}"):
                if not pdf_exames_anexo:
                    st.warning("Selecione um arquivo PDF primeiro.")
                else:
                    try:
                        texto_pdf_ex, total_pags_ex = extrair_texto_pdf(pdf_exames_anexo, max_paginas=50, max_chars=50000)
                    except Exception as e:
                        st.error(f"Não foi possível ler o PDF: {e}")
                        texto_pdf_ex, total_pags_ex = "", 0

                    if not texto_pdf_ex.strip():
                        st.warning("Não foi possível extrair texto legível deste PDF (pode ser um PDF escaneado/imagem).")
                    else:
                        with st.spinner(f"Extraindo exames ({total_pags_ex} pág. no PDF)..."):
                            prompt_ext_ex = f"""
                            Você é um assistente clínico organizando exames de um paciente a partir de um PDF anexado.
                            Extraia APENAS os dados presentes no PDF, sem inventar resultados ou datas.
                            Separe gasometrias (indicando Arterial ou Venosa quando constar), exames laboratoriais, culturas/hemoculturas e outros exames/imagem.
                            Também extraia pontos numéricos para curva evolutiva apenas quando houver valor numérico explícito e data (se não houver data explícita no PDF, use "{date.today().isoformat()}").

                            Retorne APENAS um JSON válido com estas chaves:
                            {{
                              "gasometrias": "",
                              "laboratoriais": "",
                              "culturas": "",
                              "outros_exames": "",
                              "serie_numerica": [
                                {{"exame": "Nome curto", "valor": 1.2, "data": "YYYY-MM-DD", "unidade": "mg/dL"}}
                              ]
                            }}

                            TEXTO DO PDF ({pdf_exames_anexo.name}):
                            {texto_pdf_ex}
                            """
                            resp_ex = gerar_resposta_gemini(prompt_ext_ex)
                            if resp_ex:
                                limpo_ex = resp_ex.replace("```json", "").replace("```", "").strip()
                                try:
                                    dados_ex = json.loads(limpo_ex)
                                    mapa_campos = [
                                        ("gasometrias", "exames_gasometrias"),
                                        ("laboratoriais", "exames_laboratoriais"),
                                        ("culturas", "exames_culturas"),
                                        ("outros_exames", "exames"),
                                    ]
                                    substituir = modo_fusao_ex.startswith("Substituir")
                                    for chave_json, chave_pac in mapa_campos:
                                        novo_val = formatar_campo_clinico(dados_ex.get(chave_json, ""))
                                        if novo_val:
                                            if substituir:
                                                paciente[chave_pac] = novo_val
                                            else:
                                                paciente[chave_pac] = _acrescentar_texto_sem_duplicar(
                                                    paciente.get(chave_pac, ""), novo_val
                                                )

                                    serie_nova = dados_ex.get("serie_numerica")
                                    add_serie = 0
                                    if isinstance(serie_nova, list):
                                        for item in serie_nova:
                                            if not isinstance(item, dict):
                                                continue
                                            num = parsear_numero(item.get("valor"))
                                            nome_it = str(item.get("exame", "")).strip()
                                            if nome_it and num is not None:
                                                paciente.setdefault("exames_serie", []).append({
                                                    "exame": nome_it,
                                                    "valor": num,
                                                    "data": normalizar_data_iso(item.get("data")),
                                                    "unidade": str(item.get("unidade", "")).strip()
                                                })
                                                add_serie += 1

                                    if salvar_dados(dados):
                                        st.success(f"Exames extraídos do PDF e salvos ({add_serie} ponto(s) na curva evolutiva).")
                                        st.rerun()
                                except Exception as e:
                                    st.error(f"Não foi possível interpretar os exames extraídos do PDF: {e}")

        with st.expander("Gasometrias (Arterial / Venosa)", expanded=True):
            tipo_gaso = st.radio(
                "Tipo de gasometria:",
                ["Arterial", "Venosa"],
                horizontal=True,
                key=f"tipo_gaso_{paciente['id']}"
            )
            paciente["exames_gasometrias"] = st.text_area(
                "Registre identificando Arterial ou Venosa, data e valores:",
                value=paciente.get("exames_gasometrias", ""),
                height=140,
                placeholder="Ex.: 14/12 (Arterial): pH 7,38 | pCO2 42 | pO2 88 | HCO3 24,5 | BE -0,5 | Lactato 1,2",
                key=f"gaso_area_{paciente['id']}"
            )
            if st.button("Inserir Cabeçalho da Gasometria", key=f"btn_ins_gaso_{paciente['id']}"):
                hoje_fmt = date.today().strftime("%d/%m/%Y")
                prefixo = f"[{hoje_fmt} - Gasometria {tipo_gaso}]: "
                atual_g = (paciente.get("exames_gasometrias") or "").strip()
                paciente["exames_gasometrias"] = f"{atual_g}\n{prefixo}" if atual_g else prefixo
                if salvar_dados(dados):
                    st.rerun()

        with st.expander("Exames Laboratoriais", expanded=False):
            paciente["exames_laboratoriais"] = st.text_area(
                "Hemograma, bioquímica, eletrólitos, função renal/hepática, PCR etc.:",
                value=paciente.get("exames_laboratoriais", ""),
                height=160,
                placeholder="Ex.: 14/12: Hb 10,2 | Leu 11.400 | Plaq 240.000 | Cr 1,1 | Ur 42 | PCR 68",
                key=f"lab_area_{paciente['id']}"
            )

        with st.expander("Culturas & Hemoculturas e Resultados", expanded=False):
            col_c_top1, col_c_top2 = st.columns([2, 1.3])
            with col_c_top1:
                tipo_cultura = st.selectbox(
                    "Tipo de cultura / amostra:",
                    [
                        "Hemocultura",
                        "Urocultura",
                        "Cultura de Secreção / Ferida",
                        "Cultura de Líquido / Coleção",
                        "Ponta de Cateter / Outra"
                    ],
                    key=f"tipo_cultura_{paciente['id']}"
                )
            with col_c_top2:
                data_cultura = st.date_input(
                    "Data da coleta / resultado",
                    value=date.today(),
                    key=f"data_cultura_{paciente['id']}"
                )

            paciente["exames_culturas"] = st.text_area(
                "Amostra/sítio, data, status/parciais, microrganismo isolado e TSA/sensibilidade:",
                value=paciente.get("exames_culturas", ""),
                height=140,
                placeholder="Ex.: 14/12/2026 - Hemocultura (2 amostras): Em andamento | Urocultura: Negativa...",
                key=f"culturas_area_{paciente['id']}"
            )
            if st.button("Inserir Linha de Cultura / Hemocultura", key=f"btn_ins_cultura_{paciente['id']}"):
                dt_c = data_cultura.strftime("%d/%m/%Y")
                prefixo_c = f"[{dt_c} - {tipo_cultura}]: Coleta em {dt_c} | Resultado: "
                atual_c = (paciente.get("exames_culturas") or "").strip()
                paciente["exames_culturas"] = f"{atual_c}\n{prefixo_c}" if atual_c else prefixo_c
                if salvar_dados(dados):
                    st.rerun()

        with st.expander("Interconsultas, Imagem e Outros Exames", expanded=False):
            paciente["exames"] = st.text_area(
                "Interconsultas, exames de imagem, anatomopatológico e observações:",
                value=paciente.get("exames", ""),
                height=130,
                key=f"exames_outros_{paciente['id']}"
            )

        col_ex_b1, col_ex_b2 = st.columns(2)
        with col_ex_b1:
            if st.button("Salvar Exames", key=f"btn_save_exames_{paciente['id']}"):
                if salvar_dados(dados):
                    st.success("Exames salvos no Supabase.")
        with col_ex_b2:
            if st.button("Interpretar Exames com Fontes e Referências", key=f"btn_interp_exames_{paciente['id']}"):
                with st.spinner("Interpretando gasometrias, exames laboratoriais, culturas e interconsultas..."):
                    fontes_ex = obter_fontes_combinadas(dados, limite_chars=16000)
                    prompt_exame = f"""
                    Atue como preceptor clínico. Interprete separadamente:
                    1. GASOMETRIAS (respeitando se são arteriais ou venosas)
                    2. EXAMES LABORATORIAIS
                    3. CULTURAS & HEMOCULTURAS E RESULTADOS
                    4. INTERCONSULTAS / IMAGEM / OUTROS EXAMES
                    Correlacione com o quadro clínico e utilize as fontes do sistema e referências fornecidas de forma limpa e natural, sem escrever tags ou colchetes de origem no texto.

                    QUADRO CLÍNICO: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
                    REGISTROS: {combinar_exames_para_analise(paciente)}
                    FONTES E REFERÊNCIAS: {fontes_ex}
                    """
                    res_exame = gerar_resposta_gemini(prompt_exame)
                    if res_exame:
                        st.markdown(res_exame)

        with st.expander("Curva Evolutiva por Data", expanded=False):
            st.write("Adicione valores numéricos com data ou puxe direto das gasometrias, exames laboratoriais e evoluções.")

            c1, c2, c3, c4 = st.columns([2, 1.5, 1.5, 1])
            with c1:
                nome_exame = st.text_input("Exame / Parâmetro", placeholder="Ex.: pH (Art), Lactato (Ven), Hb, Cr", key=f"nome_ex_{paciente['id']}")
            with c2:
                valor_exame = st.text_input("Valor numérico", placeholder="Ex.: 7.38 ou 1.8", key=f"val_ex_{paciente['id']}")
            with c3:
                data_exame = st.date_input("Data", value=date.today(), key=f"data_ex_{paciente['id']}")
            with c4:
                unid_exame = st.text_input("Unidade", placeholder="mmol/L, g/dL...", key=f"unid_ex_{paciente['id']}")

            b1, b2 = st.columns([1, 1.5])
            with b1:
                if st.button("Adicionar à Curva", key=f"btn_add_curva_{paciente['id']}"):
                    num = parsear_numero(valor_exame)
                    if nome_exame.strip() and num is not None:
                        paciente["exames_serie"].append({
                            "exame": nome_exame.strip(),
                            "valor": num,
                            "data": data_exame.isoformat(),
                            "unidade": unid_exame.strip()
                        })
                        if salvar_dados(dados):
                            st.success("Ponto adicionado à curva.")
                            st.rerun()
                    else:
                        st.warning("Informe o nome do exame/parâmetro e um valor numérico válido.")
            with b2:
                if st.button("Puxar Gasometrias & Laboratório do Texto", key=f"btn_puxar_ex_{paciente['id']}"):
                    texto_fonte = (
                        f"GASOMETRIAS:\n{paciente.get('exames_gasometrias', '')}\n\n"
                        f"EXAMES LABORATORIAIS:\n{paciente.get('exames_laboratoriais', '')}\n\n"
                        f"EVOLUÇÕES:\n{paciente.get('evolucao_livre', '')}\n\n"
                        f"ADMISSÃO:\n{paciente.get('admissao', '')}"
                    )
                    if texto_fonte.strip():
                        with st.spinner("Extraindo valores numéricos e datas..."):
                            prompt_ext = f"""
                            Extraia do texto abaixo parâmetros gasométricos (indicando Art ou Ven no nome quando especificado, ex.: "pH (Art)", "HCO3 (Ven)", "Lactato") e exames laboratoriais numéricos com data (se não houver data explícita, use "{date.today().isoformat()}").
                            Retorne APENAS um JSON válido no formato:
                            [{{"exame": "Nome curto", "valor": 7.35, "data": "YYYY-MM-DD", "unidade": "mmol/L"}}]
                            Texto: {texto_fonte}
                            """
                            resp_ext = gerar_resposta_gemini(prompt_ext)
                            if resp_ext:
                                limpo_ext = resp_ext.replace("```json", "").replace("```", "").strip()
                                try:
                                    itens_ext = json.loads(limpo_ext)
                                    adicionados = 0
                                    if isinstance(itens_ext, list):
                                        for item in itens_ext:
                                            if not isinstance(item, dict):
                                                continue
                                            num = parsear_numero(item.get("valor"))
                                            nome_it = str(item.get("exame", "")).strip()
                                            if nome_it and num is not None:
                                                paciente["exames_serie"].append({
                                                    "exame": nome_it,
                                                    "valor": num,
                                                    "data": normalizar_data_iso(item.get("data")),
                                                    "unidade": str(item.get("unidade", "")).strip()
                                                })
                                                adicionados += 1
                                    if adicionados:
                                        if salvar_dados(dados):
                                            st.success(f"{adicionados} registro(s) extraído(s) e salvo(s).")
                                            st.rerun()
                                    else:
                                        st.info("Nenhum valor numérico com data foi encontrado.")
                                except Exception as e:
                                    st.error(f"Não foi possível ler os exames extraídos: {e}")

            if paciente["exames_serie"]:
                df_ex = pd.DataFrame(paciente["exames_serie"])
                df_ex["valor_num"] = pd.to_numeric(df_ex["valor"], errors="coerce")
                df_ex = df_ex.dropna(subset=["valor_num"])
                df_ex["data_dt"] = pd.to_datetime(df_ex["data"], errors="coerce")
                df_ex = df_ex.dropna(subset=["data_dt"]).sort_values(["exame", "data_dt"])

                if not df_ex.empty:
                    exames_disp = sorted(df_ex["exame"].unique().tolist())
                    ex_sel = st.selectbox("Selecione o parâmetro para ver a curva:", exames_disp, key=f"sel_curva_{paciente['id']}")
                    sub_df = df_ex[df_ex["exame"] == ex_sel].sort_values("data_dt").copy()

                    primeiro_val = sub_df.iloc[0]["valor_num"]
                    ultimo_val = sub_df.iloc[-1]["valor_num"]
                    diff = ultimo_val - primeiro_val
                    unid_atual = sub_df.iloc[-1].get("unidade", "")
                    sufixo_unid = f" {unid_atual}" if unid_atual else ""

                    if len(sub_df) == 1:
                        tendencia = "Apenas 1 registro"
                    elif diff > 0:
                        pct = f" ({(diff / primeiro_val) * 100:+.1f}%)" if primeiro_val != 0 else ""
                        tendencia = f"Aumentando ({diff:+.2f}{sufixo_unid}{pct} do 1º ao último)"
                    elif diff < 0:
                        pct = f" ({(diff / primeiro_val) * 100:+.1f}%)" if primeiro_val != 0 else ""
                        tendencia = f"Diminuindo ({diff:+.2f}{sufixo_unid}{pct} do 1º ao último)"
                    else:
                        tendencia = "Estável (sem variação entre 1º e último)"

                    m1, m2, m3 = st.columns(3)
                    m1.metric("Último valor", f"{ultimo_val:g}{sufixo_unid}")
                    m2.metric("Variação no período", f"{diff:+g}{sufixo_unid}" if len(sub_df) > 1 else "—")
                    m3.markdown(f"**Tendência:**\n{tendencia}")

                    chart_df = sub_df.set_index("data_dt")[["valor_num"]].rename(columns={"valor_num": ex_sel})
                    st.line_chart(chart_df, height=280)

                    sub_df["var_anterior"] = sub_df["valor_num"].diff()
                    sub_df["direcao"] = sub_df["var_anterior"].apply(
                        lambda x: "— (inicial)" if pd.isna(x) else ("Subiu" if x > 0 else ("Caiu" if x < 0 else "Manteve"))
                    )
                    tabela_ex = pd.DataFrame({
                        "Data": sub_df["data_dt"].dt.strftime("%d/%m/%Y"),
                        "Exame": sub_df["exame"],
                        "Valor": sub_df["valor_num"],
                        "Unidade": sub_df["unidade"],
                        "Vs. anterior": sub_df["direcao"]
                    })
                    st.dataframe(tabela_ex, use_container_width=True, hide_index=True)

                    if st.button("Limpar registros deste exame", key=f"btn_limp_ex_{paciente['id']}"):
                        paciente["exames_serie"] = [
                            item for item in paciente["exames_serie"] if item.get("exame") != ex_sel
                        ]
                        if salvar_dados(dados):
                            st.rerun()

    with aba4:
        migrar_prescricao_itens(paciente)
        st.markdown("### Prescrição Médica e Cuidados da Enfermagem")
        st.markdown(
            '<p class="muted-note">Preencha os itens em cada bloco, extraia de um PDF anexado, mova os tópicos com ↑ / ↓ e clique em Salvar Prescrição.</p>',
            unsafe_allow_html=True
        )

        with st.expander("Extrair prescrição de um PDF anexado", expanded=False):
            st.caption("Anexe um PDF (ex.: prescrição anterior, receita, guia de transferência ou evolução com prescrição) para distribuir os itens nos blocos.")
            pdf_presc_anexo = st.file_uploader(
                "Anexar PDF da prescrição do paciente",
                type=["pdf"],
                accept_multiple_files=False,
                key=f"pdf_presc_{paciente['id']}"
            )
            modo_fusao_pdf = st.radio(
                "Como aplicar os itens extraídos do PDF:",
                ["Acrescentar aos itens existentes", "Substituir os itens atuais por categoria"],
                horizontal=True,
                key=f"modo_fusao_pdf_{paciente['id']}"
            )
            if st.button("Extrair Prescrição do PDF", key=f"btn_ext_pdf_presc_{paciente['id']}"):
                if not pdf_presc_anexo:
                    st.warning("Selecione um arquivo PDF primeiro.")
                else:
                    try:
                        texto_pdf_presc, total_pags_p = extrair_texto_pdf(pdf_presc_anexo, max_paginas=40, max_chars=45000)
                    except Exception as e:
                        st.error(f"Não foi possível ler o PDF: {e}")
                        texto_pdf_presc, total_pags_p = "", 0

                    if not texto_pdf_presc.strip():
                        st.warning("Não foi possível extrair texto legível deste PDF (pode ser um PDF escaneado/imagem).")
                    else:
                        with st.spinner(f"Extraindo prescrição ({total_pags_p} pág. no PDF)..."):
                            fontes_apoio_p = obter_fontes_combinadas(dados, limite_chars=8000)
                            prompt_ext_presc = f"""
                            Você é um assistente clínico organizando a prescrição médica de um paciente a partir de um PDF anexado.
                            Extraia APENAS os itens de prescrição e cuidados presentes no texto do PDF, sem inventar medicamentos ou doses.
                            Escreva cada item em frase normal (primeira letra maiúscula e restante em minúsculas — NUNCA em caixa alta/all caps, exceto unidades como mL, UI, VO, EV, SC, IM, SN).
                            Se houver fontes/posologias de referência (como RENAME), use apenas para conferir grafia/apresentação/via quando já estiver sugerido no PDF, sem adicionar fármacos não prescritos.

                            Retorne APENAS um JSON válido com estas chaves:
                            {{
                              "cabecalho": {{
                                "nome_completo": "",
                                "prontuario": "",
                                "nascimento_idade": "",
                                "unidade_leito": "",
                                "data_internacao": "",
                                "peso": "",
                                "alergias": "",
                                "data_hora_prescricao": ""
                              }},
                              "presc_itens_cuidados_gerais": [],
                              "presc_itens_dieta": [],
                              "presc_itens_hidratacao": [],
                              "presc_itens_continuos": [],
                              "presc_itens_ev": [],
                              "presc_itens_vo_outras": [],
                              "presc_itens_sintomaticos": [],
                              "presc_itens_enfermagem": []
                            }}

                            TEXTO DO PDF ({pdf_presc_anexo.name}):
                            {texto_pdf_presc}

                            FONTES DE APOIO:
                            {fontes_apoio_p}
                            """
                            resp_p = gerar_resposta_gemini(prompt_ext_presc)
                            if resp_p:
                                limpo_p = resp_p.replace("```json", "").replace("```", "").strip()
                                try:
                                    dados_p = json.loads(limpo_p)
                                    cab_p = dados_p.get("cabecalho") if isinstance(dados_p.get("cabecalho"), dict) else {}
                                    cab_alvo = paciente["presc_cabecalho"]
                                    for k_cab, v_cab in cab_p.items():
                                        if k_cab in cab_alvo and str(v_cab or "").strip():
                                            if not str(cab_alvo.get(k_cab) or "").strip() or modo_fusao_pdf.startswith("Substituir"):
                                                cab_alvo[k_cab] = str(v_cab).strip()

                                    total_itens_ext = 0
                                    for chave_cat, _, _ in CATEGORIAS_PRESCRICAO_PADRAO:
                                        novos_it = [
                                            normalizar_texto_prescricao(x)
                                            for x in (dados_p.get(chave_cat) or [])
                                            if str(x).strip()
                                        ]
                                        novos_it = [x for x in novos_it if x]
                                        if novos_it:
                                            total_itens_ext += len(novos_it)
                                            if modo_fusao_pdf.startswith("Substituir"):
                                                paciente[chave_cat] = novos_it
                                            else:
                                                existentes = paciente.get(chave_cat, [])
                                                for item_n in novos_it:
                                                    if item_n not in existentes:
                                                        existentes.append(item_n)
                                                paciente[chave_cat] = existentes

                                    _, txt_mod_p = montar_modelo_prescricao(paciente)
                                    paciente["prescricao_modelo"] = txt_mod_p
                                    if salvar_dados(dados):
                                        st.success(f"{total_itens_ext} item(ns) extraído(s) do PDF e salvo(s) na prescrição.")
                                        st.rerun()
                                except Exception as e:
                                    st.error(f"Não foi possível interpretar a prescrição extraída do PDF: {e}")

        with st.expander("Identificação do Paciente (Cabeçalho da Prescrição)", expanded=False):
            cab = paciente["presc_cabecalho"]
            c_id1, c_id2 = st.columns(2)
            with c_id1:
                cab["nome_completo"] = st.text_input("Nome completo", value=cab.get("nome_completo", ""), key=f"cab_nome_{paciente['id']}")
                cab["prontuario"] = st.text_input("Registro / Prontuário", value=cab.get("prontuario", ""), key=f"cab_pront_{paciente['id']}")
                cab["nascimento_idade"] = st.text_input("Data de nascimento / Idade", value=cab.get("nascimento_idade", ""), placeholder="Ex.: 12/05/1968 · 58 anos", key=f"cab_nasc_{paciente['id']}")
                cab["unidade_leito"] = st.text_input("Unidade / Enfermaria / Leito", value=cab.get("unidade_leito", ""), placeholder="Ex.: Enfermaria 2A · Leito 07", key=f"cab_unid_{paciente['id']}")
            with c_id2:
                cab["data_internacao"] = st.text_input("Data de internação", value=cab.get("data_internacao", ""), placeholder="Ex.: 10/12/2026", key=f"cab_int_{paciente['id']}")
                cab["peso"] = st.text_input("Peso", value=cab.get("peso", ""), placeholder="Ex.: 72 kg", key=f"cab_peso_{paciente['id']}")
                cab["alergias"] = st.text_input("Alergias", value=cab.get("alergias", "Sem alergias conhecidas"), key=f"cab_alerg_{paciente['id']}")
                cab["data_hora_prescricao"] = st.text_input("Data e hora da prescrição", value=cab.get("data_hora_prescricao", ""), placeholder="Ex.: 15/12/2026 – 08:00", key=f"cab_dthr_{paciente['id']}")

        ordem_topicos = paciente["presc_ordem_topicos"]
        for pos_sec, chave_lista in enumerate(ordem_topicos):
            titulo_sec = TITULOS_PRESCRICAO_POR_CHAVE.get(chave_lista, formatar_rotulo(chave_lista))
            placeholder_sec = PLACEHOLDERS_PRESCRICAO_POR_CHAVE.get(chave_lista, "")

            with st.expander(titulo_sec, expanded=True):
                c_ord1, c_ord2, c_ord3 = st.columns([4.8, 1, 1])
                with c_ord1:
                    st.caption(placeholder_sec)
                with c_ord2:
                    if st.button("↑ Subir", key=f"subir_top_{paciente['id']}_{chave_lista}", disabled=(pos_sec == 0), use_container_width=True):
                        ordem_topicos[pos_sec - 1], ordem_topicos[pos_sec] = ordem_topicos[pos_sec], ordem_topicos[pos_sec - 1]
                        _, txt_mod = montar_modelo_prescricao(paciente)
                        paciente["prescricao_modelo"] = txt_mod
                        if salvar_dados(dados):
                            st.rerun()
                with c_ord3:
                    if st.button("↓ Descer", key=f"descer_top_{paciente['id']}_{chave_lista}", disabled=(pos_sec == len(ordem_topicos) - 1), use_container_width=True):
                        ordem_topicos[pos_sec + 1], ordem_topicos[pos_sec] = ordem_topicos[pos_sec], ordem_topicos[pos_sec + 1]
                        _, txt_mod = montar_modelo_prescricao(paciente)
                        paciente["prescricao_modelo"] = txt_mod
                        if salvar_dados(dados):
                            st.rerun()

                itens_atuais = paciente.get(chave_lista, [])
                if not itens_atuais:
                    st.markdown('<p class="muted-note">Nenhum item adicionado neste tópico ainda.</p>', unsafe_allow_html=True)
                else:
                    for idx_item, val_item in enumerate(itens_atuais):
                        col_box, col_rem = st.columns([6.5, 1])
                        with col_box:
                            novo_val_box = st.text_input(
                                f"{titulo_sec} #{idx_item + 1}",
                                value=val_item,
                                placeholder=placeholder_sec,
                                key=f"box_{paciente['id']}_{chave_lista}_{idx_item}",
                                label_visibility="collapsed"
                            )
                            paciente[chave_lista][idx_item] = novo_val_box
                        with col_rem:
                            if st.button("Apagar", key=f"rem_{paciente['id']}_{chave_lista}_{idx_item}"):
                                paciente[chave_lista].pop(idx_item)
                                _, txt_mod = montar_modelo_prescricao(paciente)
                                paciente["prescricao_modelo"] = txt_mod
                                if salvar_dados(dados):
                                    st.rerun()

                if st.button(f"+ Adicionar item ({titulo_sec})", key=f"add_box_{paciente['id']}_{chave_lista}"):
                    paciente[chave_lista].append("")
                    if salvar_dados(dados):
                        st.rerun()

        refinar_ia_ao_salvar = st.checkbox(
            "Refinar automaticamente uso, via e posologia com IA ao salvar",
            value=True,
            key=f"chk_refinar_ia_presc_{paciente['id']}"
        )

        col_pb1, col_pb2, col_pb3, col_pb4 = st.columns([1.2, 1.5, 1.6, 1.1])
        with col_pb1:
            if st.button("Salvar Prescrição", type="primary", key=f"btn_save_presc_{paciente['id']}"):
                for chave_lista, _, _ in CATEGORIAS_PRESCRICAO_PADRAO:
                    paciente[chave_lista] = [
                        normalizar_texto_prescricao(x)
                        for x in paciente.get(chave_lista, [])
                        if str(x).strip()
                    ]
                _, txt_mod = montar_modelo_prescricao(paciente)
                paciente["prescricao_modelo"] = txt_mod
                if refinar_ia_ao_salvar and combinar_prescricao_para_analise(paciente):
                    with st.spinner("Organizando uso, via e posologia..."):
                        res_org_save = organizar_prescricao_com_ia(paciente, dados)
                        if res_org_save:
                            paciente["prescricao_modelo"] = res_org_save
                if salvar_dados(dados):
                    st.success("Prescrição salva e modelo organizado.")
                    st.rerun()
        with col_pb2:
            if st.button("Organizar modelo (IA)", key=f"btn_org_presc_{paciente['id']}"):
                presc_atual = combinar_prescricao_para_analise(paciente)
                if not presc_atual:
                    st.warning("Adicione itens à prescrição antes de organizar o modelo.")
                else:
                    with st.spinner("Organizando uso, via e posologia da prescrição..."):
                        res_org = organizar_prescricao_com_ia(paciente, dados)
                        if res_org:
                            paciente["prescricao_modelo"] = res_org
                            if salvar_dados(dados):
                                st.success("Modelo da prescrição organizado.")
                                st.rerun()
        with col_pb3:
            if st.button("Por que foi prescrito? (Fontes/Refs)", key=f"btn_just_presc_{paciente['id']}"):
                presc_txt = combinar_prescricao_para_analise(paciente)
                if not presc_txt:
                    st.warning("Adicione itens à prescrição antes de gerar a justificativa.")
                else:
                    with st.spinner("Gerando explicação clínica aprofundada da prescrição..."):
                        fontes_just = obter_fontes_combinadas(dados, limite_chars=18000)
                        prompt_just = f"""
                        Atue como um preceptor clínico escrevendo uma revisão aprofundada, clara e didática para estudo e raciocínio à beira do leito sobre CADA item/tópico da prescrição deste paciente.

                        PACIENTE: {paciente.get('identificacao', '')}
                        ADMISSÃO: {paciente.get('admissao', '')}
                        EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                        EXAMES / GASOMETRIAS / CULTURAS: {combinar_exames_para_analise(paciente)}
                        PROCEDIMENTOS: {paciente.get('procedimentos', '')}
                        PRESCRIÇÃO ATUAL:
                        {presc_txt}

                        FONTES DO SISTEMA E REFERÊNCIAS:
                        {fontes_just}
                        """
                        res_just = gerar_resposta_gemini(prompt_just)
                        if res_just:
                            texto_limpo_just = re.sub(r"\[(?:Fontes? do Sistema|RENAME|SUS|Referências?|PDF)[^\]]*\]", "", res_just.strip())
                            paciente["justificativa_prescricao"] = re.sub(r"\n{3,}", "\n\n", texto_limpo_just).strip()
                            salvar_dados(dados)
                            st.rerun()
        with col_pb4:
            conf_presc_key = f"conf_limp_presc_{paciente['id']}"
            if not st.session_state.get(conf_presc_key):
                if st.button("Apagar Prescrição", key=f"btn_limp_presc_{paciente['id']}"):
                    st.session_state[conf_presc_key] = True
                    st.rerun()
            else:
                if st.button("Confirmar Apagar", key=f"btn_conf_limp_presc_{paciente['id']}"):
                    for chave_lista in CATEGORIAS_PRESCRICAO_PADRAO:
                        paciente[chave_lista[0]] = []
                    paciente["presc_ordem_topicos"] = [c for c, _, _ in CATEGORIAS_PRESCRICAO_PADRAO]
                    paciente["prescricao"] = ""
                    paciente["prescricao_modelo"] = ""
                    paciente["justificativa_prescricao"] = ""
                    st.session_state[conf_presc_key] = False
                    if salvar_dados(dados):
                        st.success("Prescrição apagada.")
                        st.rerun()
                if st.button("Cancelar", key=f"btn_canc_limp_presc_{paciente['id']}"):
                    st.session_state[conf_presc_key] = False
                    st.rerun()

        if paciente.get("justificativa_prescricao"):
            st.divider()
            with st.expander("Por que foi prescrito (com base nas fontes e referências)", expanded=True):
                st.markdown(paciente["justificativa_prescricao"])

        md_modelo, _ = montar_modelo_prescricao(paciente)
        modelo_salvo = (paciente.get("prescricao_modelo") or "").strip()
        if md_modelo or modelo_salvo:
            st.divider()
            st.markdown("### Modelo da Prescrição")
            with st.container(border=True):
                st.markdown(modelo_salvo if modelo_salvo else md_modelo)

    with aba5:
        st.markdown("### Procedimentos e Laudos")
        with st.expander("Extrair laudo / procedimento de um PDF anexado", expanded=False):
            st.caption("Anexe um PDF de laudo (TC, RM, USG, endoscopia, anatomopatológico, relatório cirúrgico ou cateterismo) para estruturar e registrar nos procedimentos.")
            pdf_proc_anexo = st.file_uploader("Anexar PDF de laudo / procedimento", type=["pdf"], accept_multiple_files=False, key=f"pdf_proc_{paciente['id']}")
            modo_fusao_proc = st.radio("Como aplicar o laudo extraído:", ["Acrescentar aos procedimentos existentes", "Substituir procedimentos atuais"], horizontal=True, key=f"modo_fusao_proc_{paciente['id']}")
            if st.button("Extrair Laudo do PDF", key=f"btn_ext_pdf_proc_{paciente['id']}"):
                if not pdf_proc_anexo:
                    st.warning("Selecione um arquivo PDF primeiro.")
                else:
                    try:
                        texto_pdf_proc, total_pags_proc = extrair_texto_pdf(pdf_proc_anexo, max_paginas=50, max_chars=45000)
                    except Exception as e:
                        st.error(f"Não foi possível ler o PDF: {e}")
                        texto_pdf_proc, total_pags_proc = "", 0
                    if not texto_pdf_proc.strip():
                        st.warning("Não foi possível extrair texto legível deste PDF.")
                    else:
                        with st.spinner(f"Extraindo laudo/procedimento ({total_pags_proc} pág. no PDF)..."):
                            resp_proc = gerar_resposta_gemini(f"Organize o laudo/procedimento sem inventar dados:\n{texto_pdf_proc}")
                            if resp_proc:
                                laudo_limpo = resp_proc.strip()
                                paciente["procedimentos"] = laudo_limpo if modo_fusao_proc.startswith("Substituir") else _acrescentar_texto_sem_duplicar(paciente.get("procedimentos", ""), laudo_limpo)
                                if salvar_dados(dados):
                                    st.success("Laudo/procedimento extraído do PDF e salvo.")
                                    st.rerun()

        paciente["procedimentos"] = st.text_area("Procedimentos Realizados, Laudos e Observações:", value=paciente.get("procedimentos", ""), height=170, key=f"proc_{paciente['id']}")
        novas_fotos = st.file_uploader("Enviar novas fotos (lesões, lâminas, ECG, imagens)", type=["png", "jpg", "jpeg"], accept_multiple_files=True, key=f"fotos_{paciente['id']}")
        if st.button("Salvar Procedimentos e Fotos", key=f"btn_save_proc_{paciente['id']}"):
            if novas_fotos:
                for foto in novas_fotos:
                    caminho = upload_foto_supabase(foto, paciente["id"])
                    if caminho:
                        paciente["fotos"].append({"caminho": caminho, "nome": foto.name})
            if salvar_dados(dados):
                st.success("Procedimentos e fotos salvos no Supabase.")

        if paciente["fotos"]:
            st.markdown("**Fotos salvas na nuvem:**")
            cols = st.columns(3)
            for idx, item in enumerate(paciente["fotos"]):
                url = obter_url_foto(item.get("caminho"))
                if url:
                    cols[idx % 3].image(url, caption=item.get("nome", "Foto"), use_container_width=True)

    with aba6:
        if st.button("Gerar Síntese Final para Estudo", key=f"btn_sintese_{paciente['id']}"):
            with st.spinner("Gerando síntese para estudo..."):
                fontes_sint = obter_fontes_combinadas(dados, limite_chars=18000)
                res_sintese = gerar_resposta_gemini(
                    f"Elabore uma síntese clínica para estudo deste caso:\nAdmissão: {paciente.get('admissao', '')}\nEvolução: {paciente.get('evolucao_livre', '')}\nExames: {combinar_exames_para_analise(paciente)}\nPrescrição: {combinar_prescricao_para_analise(paciente)}\nFontes: {fontes_sint}"
                )
                if res_sintese:
                    paciente["sintese"] = res_sintese
                    salvar_dados(dados)
        if paciente.get("sintese"):
            st.markdown(paciente["sintese"])

    with aba7:
        if st.button("Gerar Síntese CASO com Fontes e Referências", key=f"btn_gerar_caso_{paciente['id']}"):
            with st.spinner("Estruturando síntese no mnemônico CASO..."):
                fontes_caso_m = obter_fontes_combinadas(dados, limite_chars=18000)
                res_c = gerar_resposta_gemini(
                    f"Estruture no mnemônico CASO (C-Clínica, A-Achados, S-Suporte, O-Origem):\nAdmissão: {paciente.get('admissao', '')}\nEvoluções: {paciente.get('evolucao_livre', '')}\nExames: {combinar_exames_para_analise(paciente)}\nPrescrição: {combinar_prescricao_para_analise(paciente)}\nFontes: {fontes_caso_m}"
                )
                if res_c:
                    paciente["sintese_caso"] = res_c.strip()
                    salvar_dados(dados)
                    st.rerun()
        paciente["sintese_caso"] = st.text_area("Editar / complementar Síntese CASO:", value=paciente.get("sintese_caso", ""), height=240, key=f"txt_sintese_caso_{paciente['id']}")
        if st.button("Salvar Síntese CASO", key=f"btn_save_caso_{paciente['id']}"):
            if salvar_dados(dados):
                st.success("Síntese CASO salva no Supabase.")


dados = carregar_dados()
estrutura = dados["estrutura_subrodizios"]
st.session_state.setdefault("area_principal_ativa", "Registro de Pacientes")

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
        lista_subs = estrutura[ano][rodizio]
        opcoes_sub = list(lista_subs) + ["+ Adicionar sub-rodízio..."]
        sub_escolha = st.selectbox("Sub-rodízio", opcoes_sub)
        if sub_escolha == "+ Adicionar sub-rodízio...":
            novo_sub = st.text_input("Nome do novo sub-rodízio:")
            if st.button("Salvar Sub-rodízio") and novo_sub.strip():
                estrutura[ano][rodizio].append(novo_sub.strip())
                salvar_dados(dados)
                st.session_state["subrodizio_ativo"] = novo_sub.strip()
                st.rerun()
            subrodizio = lista_subs[0] if lista_subs else "Geral"
        else:
            subrodizio = sub_escolha
            st.session_state["subrodizio_ativo"] = subrodizio
        st.divider()
        menu = st.radio("Seções do registro", ["Meus Pacientes", "Minhas Referências (PDF/Links)", "Importar do Google Docs"], label_visibility="collapsed", key="secao_registro")
    else:
        ano = list(estrutura.keys())[0]
        rodizio = list(estrutura[ano].keys())[0]
        subrodizio = estrutura[ano][rodizio][0] if estrutura[ano][rodizio] else "Geral"
        menu = "Caderno de Erros"

if menu == "Caderno de Erros":
    st.header("Caderno de Erros")
    with st.expander("Adicionar questão errada", expanded=not bool(dados.get("caderno_erros"))):
        prova = st.text_input("Prova / instituição / ano (opcional)", key="erro_prova")
        especialidade = st.text_input("Especialidade", key="erro_especialidade")
        assunto = st.text_input("Assunto", key="erro_assunto")
        enunciado = st.text_area("Enunciado da questão", height=150, key="erro_enunciado")
        alternativas = st.text_area("Alternativas", height=150, key="erro_alternativas")
        c1, c2 = st.columns(2)
        resposta_marcada = c1.text_input("Alternativa que você marcou", key="erro_marcada")
        resposta_correta = c2.text_input("Alternativa correta", key="erro_correta")
        if st.button("Salvar questão", type="primary", key="salvar_questao_erro"):
            if enunciado.strip() and alternativas.strip():
                dados.setdefault("caderno_erros", []).insert(0, {
                    "id": str(datetime.utcnow().timestamp()).replace(".", "_"),
                    "prova": prova.strip(),
                    "especialidade": especialidade.strip(),
                    "assunto": assunto.strip(),
                    "enunciado": enunciado.strip(),
                    "alternativas": alternativas.strip(),
                    "resposta_marcada": resposta_marcada.strip(),
                    "resposta_correta": resposta_correta.strip(),
                    "fotos": [],
                    "usar_refs_gerais": True,
                    "revisao": ""
                })
                if salvar_dados(dados):
                    st.success("Questão salva.")
                    st.rerun()
    for q in dados.get("caderno_erros", []):
        with st.expander(f"{q.get('assunto') or 'Questão'} · {q.get('prova') or ''}"):
            st.write(q.get("enunciado", ""))
            st.text(q.get("alternativas", ""))
            if st.button("Gerar revisão", key=f"rev_{q['id']}"):
                rev = gerar_resposta_gemini(f"Explique a questão:\n{q.get('enunciado')}\n{q.get('alternativas')}\nCorreta: {q.get('resposta_correta')}")
                if rev:
                    q["revisao"] = rev
                    salvar_dados(dados)
                    st.rerun()
            if q.get("revisao"):
                st.markdown(q["revisao"])

elif menu == "Minhas Referências (PDF/Links)":
    st.header("Base de Referências e Fontes do Sistema")
    pdfs = st.file_uploader("Upload de PDFs", type=["pdf"], accept_multiple_files=True)
    links = st.text_area("Links científicos de referência")
    if st.button("Salvar Referências na Nuvem", type="primary"):
        txt_acum = dados.get("referencias_texto", "")
        for pdf in pdfs or []:
            txt_ref, total = extrair_texto_pdf(pdf, max_paginas=250, max_chars=120000)
            txt_acum += f"\n--- FONTE PDF: {pdf.name} ({total} pág.) ---\n{txt_ref}\n"
        if links.strip():
            txt_acum += f"\n--- LINKS DE REFERÊNCIA ---\n{links.strip()}\n"
        dados["referencias_texto"] = txt_acum
        if salvar_dados(dados):
            st.success("Referências salvas no Supabase.")

elif menu == "Importar do Google Docs":
    st.header("Importar Caso do Google Docs")
    texto_docs = st.text_area("Cole aqui o texto do Google Docs:", height=250)
    if st.button("Organizar e Salvar Paciente") and texto_docs.strip():
        resp = gerar_resposta_gemini(
            f'Extraia JSON com chaves "identificacao", "admissao", "evolucoes", "exames", "prescricao", "procedimentos":\n{texto_docs}'
        )
        if resp:
            try:
                est = json.loads(resp.replace("```json", "").replace("```", "").strip())
                novo_pac = {
                    "id": str(datetime.utcnow().timestamp()).replace(".", "_"),
                    "ano": ano, "rodizio": rodizio, "subrodizio": subrodizio,
                    "identificacao": extrair_identificacao_limpa(est.get("identificacao", "Paciente Importado")),
                    "admissao": formatar_campo_clinico(est.get("admissao", "")),
                    "evolucao_livre": formatar_campo_clinico(est.get("evolucoes", "")),
                    "exames_laboratoriais": formatar_campo_clinico(est.get("exames", "")),
                    "presc_itens_continuos": [normalizar_texto_prescricao(x) for x in _texto_para_linhas_itens(formatar_campo_clinico(est.get("prescricao", "")))],
                    "procedimentos": formatar_campo_clinico(est.get("procedimentos", "")),
                }
                dados["pacientes"].append(novo_pac)
                if salvar_dados(dados):
                    st.success("Caso importado e salvo.")
            except Exception as e:
                st.error(f"Erro ao estruturar: {e}")

else:
    st.header(f"{ano} › {rodizio} › {subrodizio}")
    pacientes_filtrados = [
        p for p in dados["pacientes"]
        if p["ano"] == ano and p["rodizio"] == rodizio and p["subrodizio"] == subrodizio
    ]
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
