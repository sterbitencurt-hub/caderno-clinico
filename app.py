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

    .flashcard-mini {
        background-color: #FCFBF8;
        border: 1px solid #C8C0B0;
        border-left: 4px solid var(--accent-editorial);
        border-radius: 8px;
        padding: 0.75rem 0.95rem;
        margin: 0.4rem 0 0.6rem 0;
        font-size: 0.94rem !important;
        line-height: 1.42 !important;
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
        "mg": "mg", "mcg": "mcg", "ml": "mL", "g": "g", "ui": "UI",
        "vo": "VO", "ev": "EV", "iv": "IV", "sc": "SC", "im": "IM",
        "sn": "SN", "sf": "SF", "sg": "SG", "rl": "RL", "sne": "SNE",
        "sng": "SNG", "ssvv": "SSVV",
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
            "prontuario": "", "nascimento_idade": "",
            "unidade_leito": f"{paciente.get('rodizio', '')} - {paciente.get('subrodizio', '')}".strip(" -"),
            "data_internacao": "", "peso": "",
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
        q.setdefault("flashcard", "")
    for p in dados["pacientes"]:
        p["identificacao"] = extrair_identificacao_limpa(p.get("identificacao", ""))
        p.setdefault("fotos", [])
        p.setdefault("admissao", "")
        p.setdefault("evolucao_livre", "")
        p.setdefault("exames", "")
        p.setdefault("exames_gasometrias", "")
        p.setdefault("exames_laboratoriais", "")
        p.setdefault("exames_culturas", "")
        p.setdefault("prescricao", "")
        p.setdefault("prescricao_modelo", "")
        p.setdefault("procedimentos", "")
        p.setdefault("resumo_soap", "")
        p.setdefault("interpretacao_caso", "")
        p.setdefault("sintese", "")
        p.setdefault("sintese_caso", "")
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

def renderizar_prontuario_paciente(paciente, dados):
    st.subheader(f"Prontuário: {paciente['identificacao']}")
    aba1, aba2, aba3, aba4, aba5 = st.tabs([
        "Admissão", "Evoluções", "Exames", "Prescrições", "Procedimentos & Fotos"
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
                    res = gerar_resposta_gemini(
                        f"Extraia APENAS QP, HMA, antecedentes, exame físico e hipóteses do PDF, sem inventar dados:\n{txt_pdf}"
                    )
                    if res:
                        paciente["admissao"] = res.strip() if modo_adm.startswith("Substituir") else _acrescentar_texto_sem_duplicar(paciente.get("admissao", ""), res.strip())
                        if salvar_dados(dados):
                            st.success("Admissão extraída e salva.")
                            st.rerun()

        paciente["admissao"] = st.text_area("Admissão", value=paciente.get("admissao", ""), height=220, key=f"adm_{paciente['id']}")
        if st.button("Salvar Admissão", key=f"save_adm_{paciente['id']}"):
            if salvar_dados(dados):
                st.success("Admissão salva.")

    with aba2:
        nova_evo = st.text_area("Nova evolução", height=110, key=f"nova_evo_{paciente['id']}")
        if st.button("Adicionar Evolução", key=f"add_evo_{paciente['id']}") and nova_evo.strip():
            paciente["evolucoes_lista"].append({
                "id": f"evo_{datetime.utcnow().timestamp()}".replace(".", "_"),
                "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M"),
                "texto": nova_evo.strip()
            })
            sincronizar_texto_evolucoes(paciente)
            if salvar_dados(dados):
                st.rerun()
        for evo in paciente.get("evolucoes_lista", []):
            st.markdown(f"**{evo.get('data_hora', '')}** — {evo.get('texto', '')}")

    with aba3:
        paciente["exames_laboratoriais"] = st.text_area("Laboratório", value=paciente.get("exames_laboratoriais", ""), height=160, key=f"lab_{paciente['id']}")
        if st.button("Salvar Exames", key=f"save_lab_{paciente['id']}") and salvar_dados(dados):
            st.success("Exames salvos.")

    with aba4:
        migrar_prescricao_itens(paciente)
        for chave, titulo, ph in CATEGORIAS_PRESCRICAO_PADRAO:
            val_atual = "\n".join(paciente.get(chave, []))
            novo_val = st.text_area(titulo, value=val_atual, placeholder=ph, height=85, key=f"presc_{paciente['id']}_{chave}")
            paciente[chave] = [normalizar_texto_prescricao(x) for x in novo_val.splitlines() if x.strip()]
        if st.button("Salvar Prescrição", type="primary", key=f"save_presc_{paciente['id']}"):
            md_mod, txt_mod = montar_modelo_prescricao(paciente)
            paciente["prescricao_modelo"] = txt_mod
            if salvar_dados(dados):
                st.success("Prescrição salva.")
                st.markdown(md_mod)

    with aba5:
        paciente["procedimentos"] = st.text_area("Procedimentos", value=paciente.get("procedimentos", ""), height=150, key=f"proc_{paciente['id']}")
        fotos = st.file_uploader("Fotos", type=["png", "jpg", "jpeg"], accept_multiple_files=True, key=f"fotos_{paciente['id']}")
        if st.button("Salvar Procedimentos", key=f"save_proc_{paciente['id']}"):
            for f in fotos or []:
                c = upload_foto_supabase(f, paciente["id"])
                if c:
                    paciente["fotos"].append({"caminho": c, "nome": f.name})
            if salvar_dados(dados):
                st.success("Salvo.")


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

# --- TELA: CADERNO DE ERROS ---
if menu == "Caderno de Erros":
    st.header("Caderno de Erros")
    st.caption("Registre questões erradas, gere revisões detalhadas e crie flashcards curtos com fisiopatologia clínica.")

    with st.expander("Adicionar questão errada", expanded=not bool(dados.get("caderno_erros"))):
        prova = st.text_input("Prova / instituição / ano (opcional)", key="erro_prova")
        especialidade = st.text_input("Especialidade", key="erro_especialidade")
        assunto = st.text_input("Assunto", key="erro_assunto")
        enunciado = st.text_area("Enunciado da questão", height=140, key="erro_enunciado")
        alternativas = st.text_area("Alternativas", height=130, key="erro_alternativas")
        c1, c2 = st.columns(2)
        resposta_marcada = c1.text_input("Alternativa que você marcou", key="erro_marcada")
        resposta_correta = c2.text_input("Alternativa correta", key="erro_correta")
        usar_refs_gerais_novo = st.checkbox(
            "Usar também fontes do sistema e referências gerais ao gerar revisão/flashcard",
            value=True,
            key="erro_usar_refs_gerais"
        )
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
                    "usar_refs_gerais": bool(usar_refs_gerais_novo),
                    "fotos": [],
                    "revisao": "",
                    "flashcard": ""
                })
                if salvar_dados(dados):
                    st.success("Questão salva.")
                    st.rerun()

    st.divider()
    for questao in dados.get("caderno_erros", []):
        titulo = " · ".join(p for p in [questao.get("assunto") or "Questão", questao.get("prova") or "", questao.get("especialidade") or ""] if p)
        with st.expander(titulo, expanded=False):
            st.markdown("**Enunciado**")
            st.write(questao.get("enunciado", ""))
            st.markdown("**Alternativas**")
            st.text(questao.get("alternativas", ""))
            c1, c2 = st.columns(2)
            c1.markdown(f"**Você marcou:** {questao.get('resposta_marcada') or 'Não informado'}")
            c2.markdown(f"**Correta:** {questao.get('resposta_correta') or 'Não informado'}")

            b_rev, b_fc, b_del = st.columns([1.4, 1.4, 0.9])
            with b_rev:
                if st.button("Gerar revisão", key=f"rev_{questao['id']}"):
                    refs = obter_fontes_combinadas(dados, limite_chars=12000) if questao.get("usar_refs_gerais", True) else ""
                    prompt_rev = f"""
                    Explique de forma didática e objetiva esta questão médica:
                    Enunciado: {questao.get('enunciado', '')}
                    Alternativas: {questao.get('alternativas', '')}
                    Marcada: {questao.get('resposta_marcada', '')} | Correta: {questao.get('resposta_correta', '')}
                    Referências: {refs}
                    """
                    rev = gerar_resposta_gemini(prompt_rev)
                    if rev:
                        questao["revisao"] = rev.strip()
                        if salvar_dados(dados):
                            st.rerun()

            with b_fc:
                if st.button("Gerar flashcard", key=f"fc_{questao['id']}"):
                    refs = obter_fontes_combinadas(dados, limite_chars=10000) if questao.get("usar_refs_gerais", True) else ""
                    prompt_fc = f"""
                    Crie um FLASHCARD MUITO CURTO (máximo 4 a 5 linhas no total, texto bem pequenininho e super didático) para revisão rápida de prova.
                    Explique a fisiopatologia em nível minucioso (receptor, via, célula, gradiente ou enzima-chave quando aplicável) e conecte diretamente com a clínica do enunciado até fechar o raciocínio da resposta correta.
                    Sem enrolação, sem tabelas e sem tags de origem.

                    Formato exato:
                    **Resposta:** [letra/termo]
                    **Fisiopatologia → Clínica:** [frase curta e densa conectando o mecanismo minucioso ao achado clínico e ao porquê da resposta.]

                    Assunto: {questao.get('assunto', '')}
                    Enunciado: {questao.get('enunciado', '')}
                    Alternativas: {questao.get('alternativas', '')}
                    Correta: {questao.get('resposta_correta', '')}
                    Referências: {refs}
                    """
                    fc = gerar_resposta_gemini(prompt_fc)
                    if fc:
                        questao["flashcard"] = re.sub(r"\n{3,}", "\n\n", fc.strip())
                        if salvar_dados(dados):
                            st.rerun()

            with b_del:
                if st.button("Excluir", key=f"del_err_{questao['id']}"):
                    dados["caderno_erros"] = [q for q in dados["caderno_erros"] if q.get("id") != questao["id"]]
                    if salvar_dados(dados):
                        st.rerun()

            if questao.get("flashcard"):
                st.markdown(
                    f'<div class="flashcard-mini">{questao["flashcard"].replace(chr(10), "<br>")}</div>',
                    unsafe_allow_html=True
                )
                if st.button("Limpar flashcard", key=f"clr_fc_{questao['id']}"):
                    questao["flashcard"] = ""
                    if salvar_dados(dados):
                        st.rerun()

            if questao.get("revisao"):
                st.markdown("**Revisão**")
                st.markdown(questao["revisao"])

elif menu == "Minhas Referências (PDF/Links)":
    st.header("Base de Referências")
    pdfs = st.file_uploader("Upload de PDFs", type=["pdf"], accept_multiple_files=True)
    if st.button("Salvar Referências", type="primary"):
        acum = dados.get("referencias_texto", "")
        for pdf in pdfs or []:
            txt, total = extrair_texto_pdf(pdf)
            acum += f"\n--- {pdf.name} ({total} pág.) ---\n{txt}\n"
        dados["referencias_texto"] = acum
        if salvar_dados(dados):
            st.success("Referências salvas.")

elif menu == "Importar do Google Docs":
    st.header("Importar Caso do Google Docs")
    texto_docs = st.text_area("Cole o texto:", height=220)
    if st.button("Importar") and texto_docs.strip():
        resp = gerar_resposta_gemini(f'Retorne JSON com "identificacao", "admissao", "prescricao":\n{texto_docs}')
        if resp:
            try:
                est = json.loads(resp.replace("```json", "").replace("```", "").strip())
                dados["pacientes"].append({
                    "id": str(datetime.utcnow().timestamp()).replace(".", "_"),
                    "ano": ano, "rodizio": rodizio, "subrodizio": subrodizio,
                    "identificacao": extrair_identificacao_limpa(est.get("identificacao", "Paciente Importado")),
                    "admissao": formatar_campo_clinico(est.get("admissao", "")),
                    "presc_itens_continuos": [normalizar_texto_prescricao(x) for x in _texto_para_linhas_itens(formatar_campo_clinico(est.get("prescricao", "")))],
                })
                if salvar_dados(dados):
                    st.success("Importado.")
            except Exception as e:
                st.error(f"Erro: {e}")

else:
    st.header(f"{ano} › {rodizio} › {subrodizio}")
    pacientes_filtrados = [
        p for p in dados["pacientes"]
        if p["ano"] == ano and p["rodizio"] == rodizio and p["subrodizio"] == subrodizio
    ]
    with st.expander("Cadastrar novo paciente"):
        novo_nome = st.text_input("Identificação")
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
        if st.button("← Voltar"):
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
