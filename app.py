from datetime import date, datetime
import json
from pathlib import Path
import re
import time
from google import genai
from pypdf import PdfReader
import streamlit as st
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico", layout="wide")

MODELOS_GEMINI = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]

CATEGORIAS_PRESCRICAO = [
    ("presc_itens_dieta", "Dieta do paciente", "Ex.: Dieta branda, VO, 1.800 kcal/dia"),
    ("presc_itens_hidratacao", "Hidratação", "Ex.: SF 0,9% 500 mL EV a cada 12h"),
    ("presc_itens_acessos", "Acessos", "Ex.: CVC subclávia D; acesso venoso periférico funcionante"),
    ("presc_itens_bh", "Balanço hídrico", "Ex.: Controle rigoroso de balanço hídrico a cada 6h/24h"),
    ("presc_itens_diurese", "Diurese", "Ex.: Medir débito urinário de hora em hora / 24h (meta >= 0,5 mL/kg/h)"),
    ("presc_itens_dejeccoes", "Dejeções", "Ex.: Registrar frequência, aspecto e consistência das evacuações"),
    ("presc_itens_continuos", "Medicamentos contínuos", "Ex.: Losartana 50 mg VO 12/12h"),
    ("presc_itens_sintomaticos", "Medicamentos sintomáticos", "Ex.: Dipirona 1 g EV até 6/6h se dor ou febre"),
    ("presc_itens_antimicrobianos", "Antimicrobianos", "Ex.: Piperacilina + tazobactam 4,5 g EV 6/6h (D3)"),
    ("presc_itens_profilaxias", "Profilaxias", "Ex.: Enoxaparina 40 mg SC 1x/dia; Omeprazol 40 mg VO em jejum"),
]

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
        for ano_k, rods_d in salva.items():
            estrutura.setdefault(ano_k, {})
            if isinstance(rods_d, dict):
                for rod_k, subs_v in rods_d.items():
                    estrutura[ano_k].setdefault(rod_k, [])
                    if isinstance(subs_v, list):
                        for s in subs_v:
                            if s and s not in estrutura[ano_k][rod_k]:
                                estrutura[ano_k][rod_k].append(s)
    return estrutura


def estrutura_vazia():
    return {
        "pacientes": [],
        "referencias_texto": "",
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
    return mapa.get(chave, chave.replace("_", " ").capitalize())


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
        linhas = [f"• {formatar_valor_simples(item)}" for item in conteudo if formatar_valor_simples(item)]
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


def migrar_prescricao_itens(paciente):
    legado_combinado = []
    for f in [paciente.get("presc_acessos_bh", ""), paciente.get("presc_hidratacao_acessos", "")]:
        legado_combinado.extend(_texto_para_linhas_itens(f))

    if (
        legado_combinado
        and not paciente.get("presc_itens_acessos")
        and not paciente.get("presc_itens_bh")
        and not paciente.get("presc_itens_diurese")
        and not paciente.get("presc_itens_dejeccoes")
    ):
        paciente["presc_itens_acessos"] = legado_combinado

    mapeamento_legado = {
        "presc_itens_dieta": [paciente.get("presc_dieta", "")],
        "presc_itens_hidratacao": [paciente.get("presc_hidratacao", "")],
        "presc_itens_acessos": [],
        "presc_itens_bh": [],
        "presc_itens_diurese": [],
        "presc_itens_dejeccoes": [],
        "presc_itens_continuos": [paciente.get("presc_med_continuos", ""), paciente.get("presc_medicamentos", "")],
        "presc_itens_sintomaticos": [paciente.get("presc_med_sintomaticos", "")],
        "presc_itens_antimicrobianos": [paciente.get("presc_antimicrobianos", "")],
        "presc_itens_profilaxias": [paciente.get("presc_profilaxias", "")],
    }
    for chave_lista, fontes in mapeamento_legado.items():
        if not isinstance(paciente.get(chave_lista), list):
            paciente[chave_lista] = []
        if not paciente[chave_lista] and fontes:
            acumulado = []
            for f in fontes:
                acumulado.extend(_texto_para_linhas_itens(f))
            paciente[chave_lista] = acumulado


def montar_modelo_prescricao(paciente):
    migrar_prescricao_itens(paciente)
    blocos_md = []
    blocos_texto = []
    for chave_lista, titulo, _ in CATEGORIAS_PRESCRICAO:
        itens = [str(x).strip() for x in paciente.get(chave_lista, []) if str(x).strip()]
        if itens:
            linhas_md = "\n".join(f"- {item}" for item in itens)
            blocos_md.append(f"**{titulo}**\n{linhas_md}")
            linhas_txt = "\n".join(f"  - {item}" for item in itens)
            blocos_texto.append(f"{titulo.upper()}:\n{linhas_txt}")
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


def normalizar_dados(dados):
    dados.setdefault("pacientes", [])
    dados.setdefault("referencias_texto", "")
    dados["estrutura_subrodizios"] = mesclar_estrutura(dados.get("estrutura_subrodizios"))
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


def upload_foto_supabase(arquivo, paciente_id):
    try:
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
        nome_limpo = arquivo.name.replace(" ", "_")
        caminho = f"{paciente_id}/{timestamp}_{nome_limpo}"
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


# --- INTEGRAÇÃO COM PDFs DA PASTA "Livros" ---
def listar_pdfs_livros(pasta="Livros"):
    base = Path(pasta)
    if not base.exists() or not base.is_dir():
        return []
    return sorted([str(p) for p in base.rglob("*.pdf")])


@st.cache_data(show_spinner=False)
def extrair_trechos_pdfs(caminhos_pdf, termos, max_paginas_por_pdf=6, max_chars_total=35000):
    termos_limpos = [t.strip().lower() for t in termos if t and t.strip()]
    if not caminhos_pdf or not termos_limpos:
        return "", []

    trechos = []
    fontes = []
    total_chars = 0

    for caminho_str in caminhos_pdf:
        caminho = Path(caminho_str)
        if not caminho.exists():
            continue
        try:
            reader = PdfReader(str(caminho))
        except Exception:
            continue

        pags_usadas = []
        for idx, page in enumerate(reader.pages, start=1):
            texto = page.extract_text() or ""
            texto_low = texto.lower()
            if any(t in texto_low for t in termos_limpos):
                bloco = f"[{caminho.name} | Pág. {idx}]\n{texto.strip()}"
                if total_chars + len(bloco) > max_chars_total:
                    break
                trechos.append(bloco)
                pags_usadas.append(idx)
                total_chars += len(bloco)
                if len(pags_usadas) >= max_paginas_por_pdf:
                    break

        if pags_usadas:
            fontes.append(f"{caminho.name} (págs. {', '.join(map(str, pags_usadas))})")
        if total_chars >= max_chars_total:
            break

    return "\n\n---\n\n".join(trechos), fontes


def atualizar_resumo_soap(paciente, referencias_texto):
    prompt_soap = f"""
    Elabore um resumo clínico conciso, claro e organizado no formato **SOAP** (Subjetivo, Objetivo, Avaliação, Plano) para o paciente abaixo, incorporando a admissão e as evoluções mais recentes.
    Utilize as referências científicas fornecidas quando relevante para embasar Avaliação e Plano.

    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
    ADMISSÃO: {paciente.get('admissao', '')}
    EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
    EXAMES / GASOMETRIAS / CULTURAS: {combinar_exames_para_analise(paciente)}
    PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
    REFERÊNCIAS: {referencias_texto[:12000]}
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

    col_voltar, col_tit, col_del = st.columns([1.4, 3.2, 1])
    with col_voltar:
        if st.button("← Pacientes", key=f"btn_voltar_lista_{paciente['id']}"):
            st.session_state["paciente_aberto_id"] = None
            st.rerun()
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
                st.session_state["paciente_aberto_id"] = None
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
                    if atualizar_resumo_soap(paciente, dados.get("referencias_texto", "")):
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
        st.markdown("### Interpretação do Caso com as Referências Salvas")
        if st.button("Interpretar Caso com Referências", key=f"btn_interp_caso_{paciente['id']}"):
            with st.spinner("Correlacionando admissão, evoluções e referências..."):
                prompt_caso = f"""
                Atue como preceptor clínico de medicina interna/cirurgia.
                Analise o caso clínico abaixo correlacionando admissão e evoluções.
                Priorize e utilize ativamente as REFERÊNCIAS científicas fornecidas pela usuária, citando a fonte quando aplicável e sinalizando pontos de atenção ou dados faltantes.

                IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                ADMISSÃO: {paciente.get('admissao', '')}
                EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                EXAMES: {combinar_exames_para_analise(paciente)}
                PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
                REFERÊNCIAS DA USUÁRIA: {dados.get('referencias_texto', 'Nenhuma referência cadastrada.')[:15000]}
                """
                res_caso = gerar_resposta_gemini(prompt_caso)
                if res_caso:
                    paciente["interpretacao_caso"] = res_caso
                    salvar_dados(dados)

        if paciente.get("interpretacao_caso"):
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
                with st.spinner("Atualizando resumo SOAP..."):
                    soap_ok = atualizar_resumo_soap(paciente, dados.get("referencias_texto", ""))
                if soap_ok:
                    st.session_state[soap_min_key] = False
                    salvar_dados(dados)
                    if salvou_evo:
                        st.success(f"Evolução salva ({data_hora_str}) e resumo SOAP atualizado.")
                    st.rerun()
                else:
                    if salvou_evo:
                        st.warning(f"Evolução salva ({data_hora_str}), mas o resumo SOAP não pôde ser atualizado agora.")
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

            for item in reversed(paciente["evolucoes_lista"]):
                evo_id = item["id"]
                with st.container(border=True):
                    c_topo1, c_topo2 = st.columns([4, 1])
                    with c_topo1:
                        st.markdown(f"**{item.get('data_hora', '')}**")
                    with c_topo2:
                        if st.button("Excluir", key=f"del_evo_{evo_id}"):
                            paciente["evolucoes_lista"] = [
                                x for x in paciente["evolucoes_lista"] if x["id"] != evo_id
                            ]
                            sincronizar_texto_evolucoes(paciente)
                            if salvar_dados(dados):
                                st.rerun()

                    edit_key = f"edit_evo_mode_{evo_id}"
                    if not st.session_state.get(edit_key):
                        st.markdown(item.get("texto", ""))
                        if st.button("Editar", key=f"btn_edit_evo_{evo_id}"):
                            st.session_state[edit_key] = True
                            st.rerun()
                    else:
                        novo_dt = st.text_input(
                            "Data/Hora",
                            value=item.get("data_hora", ""),
                            key=f"inp_dt_evo_{evo_id}"
                        )
                        novo_txt = st.text_area(
                            "Texto da evolução",
                            value=item.get("texto", ""),
                            height=110,
                            key=f"inp_txt_evo_{evo_id}"
                        )
                        c_e1, c_e2 = st.columns([1, 1])
                        with c_e1:
                            if st.button("Salvar alteração", key=f"save_evo_{evo_id}"):
                                item["data_hora"] = novo_dt.strip()
                                item["texto"] = novo_txt.strip()
                                sincronizar_texto_evolucoes(paciente)
                                st.session_state[edit_key] = False
                                if salvar_dados(dados):
                                    st.rerun()
                        with c_e2:
                            if st.button("Cancelar", key=f"canc_evo_{evo_id}"):
                                st.session_state[edit_key] = False
                                st.rerun()

        st.divider()
        st.markdown("### Síntese Cronológica das Evoluções")
        if st.button("Gerar / Atualizar Síntese das Evoluções", key=f"btn_sint_evo_{paciente['id']}"):
            if not paciente["evolucoes_lista"]:
                st.warning("Adicione ao menos uma evolução antes de gerar a síntese.")
            else:
                with st.spinner("Sintetizando evolução longitudinal..."):
                    prompt_evo = f"""
                    Resuma de forma cronológica e objetiva a evolução clínica do paciente com base nos registros abaixo, destacando tendências, respostas terapêuticas e pendências.

                    PACIENTE: {paciente.get('identificacao', '')}
                    EVOLUÇÕES:
                    {paciente.get('evolucao_livre', '')}
                    """
                    res_evo = gerar_resposta_gemini(prompt_evo)
                    if res_evo:
                        paciente["resumo_evolucoes"] = res_evo
                        salvar_dados(dados)
        if paciente.get("resumo_evolucoes"):
            st.markdown(paciente["resumo_evolucoes"])

    with aba3:
        st.markdown("### Gasometrias")
        paciente["exames_gasometrias"] = st.text_area(
            "Registre gasometrias arteriais/venosas (pH, pCO2, pO2, HCO3, BE, Lactato, SatO2):",
            value=paciente.get("exames_gasometrias", ""),
            height=130,
            key=f"gaso_{paciente['id']}"
        )

        st.markdown("### Exames Laboratoriais")
        paciente["exames_laboratoriais"] = st.text_area(
            "Hemograma, bioquímica, eletrólitos, função renal/hepática, marcadores inflamatórios, coagulograma:",
            value=paciente.get("exames_laboratoriais", ""),
            height=150,
            key=f"lab_{paciente['id']}"
        )

        st.markdown("### Culturas & Hemoculturas e Resultados")
        paciente["exames_culturas"] = st.text_area(
            "Hemoculturas, uroculturas, culturas de secreção/líquidos, antibiogramas, exames de imagem e laudos:",
            value=paciente.get("exames_culturas", ""),
            height=140,
            key=f"cult_{paciente['id']}"
        )

        paciente["exames"] = st.text_area(
            "Observações adicionais / exames complementares:",
            value=paciente.get("exames", ""),
            height=100,
            key=f"exa_extra_{paciente['id']}"
        )

        if st.button("Salvar Exames", key=f"btn_save_exa_{paciente['id']}"):
            if salvar_dados(dados):
                st.success("Exames salvos no Supabase.")

        st.divider()
        st.markdown("### Interpretação Integrada dos Exames")
        if st.button("Interpretar Exames com Referências", key=f"btn_interp_exa_{paciente['id']}"):
            with st.spinner("Interpretando exames laboratoriais, gasometrias e culturas..."):
                prompt_exa = f"""
                Interprete de forma estruturada os exames abaixo no contexto clínico do paciente, correlacionando alterações acidobásicas, metabólicas, infecciosas ou orgânicas e utilizando as referências salvas quando aplicável.

                IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                SOAP / ADMISSÃO: {paciente.get('resumo_soap') or paciente.get('admissao', '')}
                EXAMES:
                {combinar_exames_para_analise(paciente)}
                REFERÊNCIAS: {dados.get('referencias_texto', '')[:12000]}
                """
                res_exa = gerar_resposta_gemini(prompt_exa)
                if res_exa:
                    st.markdown(res_exa)

    with aba4:
        st.markdown("### Prescrição Estruturada por Categorias")
        migrar_prescricao_itens(paciente)

        for chave_lista, titulo_cat, placeholder_cat in CATEGORIAS_PRESCRICAO:
            with st.expander(f"{titulo_cat} ({len(paciente[chave_lista])})", expanded=False):
                for idx_item, item_txt in enumerate(list(paciente[chave_lista])):
                    c_it1, c_it2 = st.columns([5, 1])
                    with c_it1:
                        novo_val = st.text_input(
                            f"Item {idx_item + 1}",
                            value=item_txt,
                            label_visibility="collapsed",
                            key=f"{chave_lista}_{paciente['id']}_{idx_item}"
                        )
                        paciente[chave_lista][idx_item] = novo_val
                    with c_it2:
                        if st.button("Remover", key=f"rem_{chave_lista}_{paciente['id']}_{idx_item}"):
                            paciente[chave_lista].pop(idx_item)
                            salvar_dados(dados)
                            st.rerun()

                novo_item_key = f"novo_{chave_lista}_{paciente['id']}"
                novo_item_val = st.text_input(
                    f"Adicionar em {titulo_cat}",
                    placeholder=placeholder_cat,
                    key=novo_item_key
                )
                if st.button(f"Adicionar a {titulo_cat}", key=f"btn_add_{chave_lista}_{paciente['id']}"):
                    if novo_item_val and novo_item_val.strip():
                        paciente[chave_lista].append(novo_item_val.strip())
                        salvar_dados(dados)
                        st.rerun()

        if st.button("Salvar Prescrição", key=f"btn_save_presc_{paciente['id']}"):
            _, texto_mod = montar_modelo_prescricao(paciente)
            paciente["prescricao_modelo"] = texto_mod
            if salvar_dados(dados):
                st.success("Prescrição salva no Supabase.")

        md_presc, _ = montar_modelo_prescricao(paciente)
        if md_presc:
            st.markdown('<div class="modelo-prescricao-box">', unsafe_allow_html=True)
            st.markdown("#### Resumo da Prescrição Atual")
            st.markdown(md_presc)
            st.markdown("</div>", unsafe_allow_html=True)

        st.divider()
        st.markdown("### Revisão Farmacológica e Consulta aos PDFs de Livros")
        pdfs_disp = listar_pdfs_livros("Livros")
        pdfs_sel_presc = st.multiselect(
            "Livros em PDF para consulta:",
            options=pdfs_disp,
            default=pdfs_disp[:1],
            format_func=lambda p: Path(p).name,
            key=f"pdfs_presc_{paciente['id']}"
        )
        termos_presc_raw = st.text_input(
            "Fármacos / termos para localizar nos PDFs (separados por vírgula):",
            placeholder="Ex.: piperacilina, enoxaparina, losartana, dipirona",
            key=f"termos_presc_{paciente['id']}"
        )
        if st.button("Revisar Prescrição com Referências e PDFs", key=f"btn_rev_presc_{paciente['id']}"):
            termos_lista = [t.strip() for t in termos_presc_raw.split(",") if t.strip()]
            trechos_pdf, fontes_pdf = extrair_trechos_pdfs(pdfs_sel_presc, termos_lista)
            with st.spinner("Analisando prescrição com referências e PDFs..."):
                prompt_presc = f"""
                Avalie criticamente a prescrição médica abaixo para o paciente, considerando indicação, posologia/ajustes, interações medicamentosas, efeitos adversos e profilaxias.
                Utilize as referências salvas e os trechos extraídos dos livros em PDF quando disponíveis, citando a fonte e página.

                IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                SOAP / QUADRO: {paciente.get('resumo_soap') or paciente.get('admissao', '')}
                EXAMES: {combinar_exames_para_analise(paciente)}
                PRESCRIÇÃO:
                {combinar_prescricao_para_analise(paciente)}

                REFERÊNCIAS SALVAS:
                {dados.get('referencias_texto', '')[:10000]}

                TRECHOS DOS PDFs:
                {trechos_pdf or 'Nenhum trecho específico extraído nesta consulta.'}
                """
                res_presc = gerar_resposta_gemini(prompt_presc)
                if res_presc:
                    paciente["justificativa_prescricao"] = res_presc
                    salvar_dados(dados)
                    if fontes_pdf:
                        st.caption("Trechos consultados nos PDFs: " + " | ".join(fontes_pdf))

        if paciente.get("justificativa_prescricao"):
            st.markdown(paciente["justificativa_prescricao"])

    with aba5:
        st.markdown("### Procedimentos e Registro Fotográfico")
        paciente["procedimentos"] = st.text_area(
            "Descrição de procedimentos, cirurgias, acessos e observações das fotos:",
            value=paciente.get("procedimentos", ""),
            height=160,
            key=f"proc_{paciente['id']}"
        )
        if st.button("Salvar Procedimentos", key=f"btn_save_proc_{paciente['id']}"):
            if salvar_dados(dados):
                st.success("Procedimentos salvos.")

        arquivos_fotos = st.file_uploader(
            "Enviar fotos para o Supabase Storage",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key=f"up_fotos_{paciente['id']}"
        )
        if arquivos_fotos and st.button("Anexar Fotos ao Prontuário", key=f"btn_up_fotos_{paciente['id']}"):
            adicionou = False
            for arq in arquivos_fotos:
                caminho_st = upload_foto_supabase(arq, paciente["id"])
                if caminho_st:
                    paciente["fotos"].append({
                        "caminho": caminho_st,
                        "nome": arq.name,
                        "data": datetime.now().strftime("%d/%m/%Y %H:%M")
                    })
                    adicionou = True
            if adicionou and salvar_dados(dados):
                st.success("Fotos anexadas com sucesso.")
                st.rerun()

        if paciente.get("fotos"):
            st.markdown("#### Fotos Anexadas")
            cols_f = st.columns(3)
            for idx_f, foto_info in enumerate(paciente["fotos"]):
                caminho_f = foto_info.get("caminho") if isinstance(foto_info, dict) else foto_info
                nome_f = foto_info.get("nome", "Foto") if isinstance(foto_info, dict) else "Foto"
                url_f = obter_url_foto(caminho_f)
                with cols_f[idx_f % 3]:
                    if url_f:
                        st.image(url_f, caption=nome_f, use_container_width=True)
                    if st.button("Remover foto", key=f"rem_foto_{paciente['id']}_{idx_f}"):
                        paciente["fotos"].pop(idx_f)
                        salvar_dados(dados)
                        st.rerun()

    with aba6:
        st.markdown("### Síntese para Estudo (com PDFs de Livros)")
        pdfs_estudo_disp = listar_pdfs_livros("Livros")
        pdfs_estudo_sel = st.multiselect(
            "Selecione livros/PDFs da pasta Livros:",
            options=pdfs_estudo_disp,
            default=pdfs_estudo_disp[:1],
            format_func=lambda p: Path(p).name,
            key=f"pdfs_estudo_{paciente['id']}"
        )
        termos_estudo_raw = st.text_input(
            "Palavras-chave / fármacos / temas nos PDFs (separados por vírgula):",
            placeholder="Ex.: sepse, choque, anticoagulação, antibiótico",
            key=f"termos_estudo_{paciente['id']}"
        )
        if st.button("Gerar Síntese para Estudo", key=f"btn_gerar_estudo_{paciente['id']}"):
            termos_est = [t.strip() for t in termos_estudo_raw.split(",") if t.strip()]
            trechos_est, fontes_est = extrair_trechos_pdfs(pdfs_estudo_sel, termos_est)
            with st.spinner("Elaborando síntese de estudo..."):
                prompt_est = f"""
                Elabore um guia de estudo clínico e farmacológico estruturado baseado neste caso e nos PDFs/referências disponíveis.
                Inclua fisiopatologia resumida, conduta/farmacologia baseada nos trechos consultados (citando fonte e página), pontos de atenção e armadilhas clínicas.

                PACIENTE: {paciente.get('identificacao', '')}
                SOAP / ADMISSÃO: {paciente.get('resumo_soap') or paciente.get('admissao', '')}
                PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
                REFERÊNCIAS: {dados.get('referencias_texto', '')[:10000]}
                TRECHOS DOS PDFs:
                {trechos_est or 'Nenhum trecho extraído.'}
                """
                res_est = gerar_resposta_gemini(prompt_est)
                if res_est:
                    paciente["sintese"] = res_est
                    salvar_dados(dados)
                    if fontes_est:
                        st.caption("Fontes PDF utilizadas: " + " | ".join(fontes_est))

        paciente["sintese"] = st.text_area(
            "Síntese para Estudo:",
            value=paciente.get("sintese", ""),
            height=260,
            key=f"txt_sintese_{paciente['id']}"
        )
        if st.button("Salvar Síntese para Estudo", key=f"btn_save_sintese_{paciente['id']}"):
            if salvar_dados(dados):
                st.success("Síntese salva.")

    with aba7:
        st.markdown("### Síntese do Caso")
        if st.button("Gerar Síntese Consolidada do Caso", key=f"btn_gerar_sint_caso_{paciente['id']}"):
            with st.spinner("Consolidando síntese do caso..."):
                prompt_sc = f"""
                Gere uma síntese executiva e clínica completa do caso abaixo, integrando admissão, evoluções, exames, prescrição e referências.

                IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                SOAP: {paciente.get('resumo_soap', '')}
                ADMISSÃO: {paciente.get('admissao', '')}
                EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                EXAMES: {combinar_exames_para_analise(paciente)}
                PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
                REFERÊNCIAS: {dados.get('referencias_texto', '')[:10000]}
                """
                res_sc = gerar_resposta_gemini(prompt_sc)
                if res_sc:
                    paciente["sintese_caso"] = res_sc
                    salvar_dados(dados)

        paciente["sintese_caso"] = st.text_area(
            "Síntese CASO:",
            value=paciente.get("sintese_caso", ""),
            height=260,
            key=f"txt_sint_caso_{paciente['id']}"
        )
        if st.button("Salvar Síntese CASO", key=f"btn_save_sint_caso_{paciente['id']}"):
            if salvar_dados(dados):
                st.success("Síntese do caso salva.")


# --- CARREGAMENTO INICIAL ---
if "dados_caderno" not in st.session_state:
    st.session_state.dados_caderno = carregar_dados()

dados = st.session_state.dados_caderno
normalizar_dados(dados)
estrutura = dados["estrutura_subrodizios"]

st.session_state.setdefault("paciente_aberto_id", None)

# --- SIDEBAR: ANO, RODÍZIO, SUB-RODÍZIO E REFERÊNCIAS ---
with st.sidebar:
    st.title("Caderno Clínico")

    anos = list(estrutura.keys())
    st.session_state.setdefault("ano_sel", anos[0])
    if st.session_state["ano_sel"] not in anos:
        st.session_state["ano_sel"] = anos[0]

    ano_sel = st.selectbox("Ano do Internato / Residência", options=anos, key="ano_sel")
    rodizios = list(estrutura[ano_sel].keys()) or ["Geral"]
    st.session_state.setdefault("rodizio_sel", rodizios[0])
    if st.session_state["rodizio_sel"] not in rodizios:
        st.session_state["rodizio_sel"] = rodizios[0]

    rodizio_sel = st.selectbox("Rodízio", options=rodizios, key="rodizio_sel")
    subs = estrutura[ano_sel].get(rodizio_sel, []) or ["Geral"]
    st.session_state.setdefault("subrodizio_sel", subs[0])
    if st.session_state["subrodizio_sel"] not in subs:
        st.session_state["subrodizio_sel"] = subs[0]

    subrodizio_sel = st.selectbox("Sub-rodízio", options=subs, key="subrodizio_sel")

    with st.expander("Adicionar sub-rodízio"):
        novo_sub = st.text_input("Nome do novo sub-rodízio:", key="inp_novo_sub")
        if st.button("Adicionar", key="btn_add_sub"):
            if novo_sub.strip() and novo_sub.strip() not in estrutura[ano_sel][rodizio_sel]:
                estrutura[ano_sel][rodizio_sel].append(novo_sub.strip())
                salvar_dados(dados)
                st.rerun()

    st.divider()
    st.markdown("### Referências & PDFs")
    pdfs_sidebar = listar_pdfs_livros("Livros")
    st.caption(f"PDFs encontrados em 'Livros': {len(pdfs_sidebar)}")

    if pdfs_sidebar:
        sel_ref_pdfs = st.multiselect(
            "Extrair trechos de PDFs para Referências:",
            options=pdfs_sidebar,
            default=pdfs_sidebar[:1],
            format_func=lambda p: Path(p).name,
            key="sel_ref_pdfs_sidebar"
        )
        termos_ref = st.text_input(
            "Termos para extrair dos PDFs:",
            placeholder="Ex.: sepse, antibiótico, analgesia",
            key="termos_ref_sidebar"
        )
        if st.button("Anexar Trechos de PDF às Referências", key="btn_anexar_pdf_ref"):
            termos_l = [t.strip() for t in termos_ref.split(",") if t.strip()]
            trechos_r, fontes_r = extrair_trechos_pdfs(sel_ref_pdfs, termos_l, max_paginas_por_pdf=5, max_chars_total=25000)
            if trechos_r:
                atual_ref = dados.get("referencias_texto", "").strip()
                cabecalho_r = f"\n\n--- PDFs ({', '.join(fontes_r)}) ---\n{trechos_r}"
                dados["referencias_texto"] = f"{atual_ref}{cabecalho_r}".strip()
                salvar_dados(dados)
                st.success("Trechos dos PDFs adicionados às referências.")
                st.rerun()
            else:
                st.warning("Informe termos e selecione PDFs com correspondência.")

    dados["referencias_texto"] = st.text_area(
        "Texto de Referências (diretrizes, artigos, trechos):",
        value=dados.get("referencias_texto", ""),
        height=160,
        key="txt_referencias_globais"
    )
    if st.button("Salvar Referências", key="btn_save_refs"):
        if salvar_dados(dados):
            st.success("Referências salvas.")

# --- ÁREA PRINCIPAL ---
st.markdown(f"**{ano_sel} › {rodizio_sel} › {subrodizio_sel}**")

pacientes_sub = [
    p for p in dados["pacientes"]
    if p.get("ano") == ano_sel and p.get("rodizio") == rodizio_sel and p.get("subrodizio") == subrodizio_sel
]

paciente_aberto = next(
    (p for p in pacientes_sub if p["id"] == st.session_state["paciente_aberto_id"]),
    None
)

if paciente_aberto is not None:
    renderizar_prontuario_paciente(paciente_aberto, dados)
else:
    st.session_state["paciente_aberto_id"] = None

    with st.expander("Cadastrar novo paciente neste sub-rodízio", expanded=False):
        with st.form(key=f"form_cad_{ano_sel}_{rodizio_sel}_{subrodizio_sel}", clear_on_submit=True):
            nome_pac = st.text_input("Nome / Identificação do paciente (ex.: FULANO DE TAL (LEITO 03))")
            divisao_pac = st.text_input("Divisão / Status / Tag (opcional, ex.: Enfermaria, Pré-op, SAPS 3: AGUARDA)")
            resumo_curto_pac = st.text_input("Resumo curto (opcional)")
            submit_pac = st.form_submit_button("Cadastrar Paciente")

            if submit_pac:
                if nome_pac.strip():
                    novo_id = f"pac_{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}"
                    novo_pac = {
                        "id": novo_id,
                        "ano": ano_sel,
                        "rodizio": rodizio_sel,
                        "subrodizio": subrodizio_sel,
                        "identificacao": nome_pac.strip(),
                        "divisao": divisao_pac.strip(),
                        "resumo_curto": resumo_curto_pac.strip(),
                        "admissao": "",
                        "evolucao_livre": "",
                        "evolucoes_lista": [],
                        "exames": "",
                        "exames_gasometrias": "",
                        "exames_laboratoriais": "",
                        "exames_culturas": "",
                        "prescricao": "",
                        "prescricao_modelo": "",
                        "procedimentos": "",
                        "fotos": [],
                        "sintese": "",
                        "sintese_caso": "",
                        "interpretacao_caso": "",
                        "resumo_soap": "",
                        "resumo_evolucoes": "",
                        "justificativa_prescricao": "",
                    }
                    migrar_prescricao_itens(novo_pac)
                    dados["pacientes"].append(novo_pac)
                    if salvar_dados(dados):
                        st.success("Paciente cadastrado!")
                        st.rerun()
                else:
                    st.warning("Informe o nome/identificação do paciente.")

    st.markdown("### Pacientes deste sub-rodízio")

    if not pacientes_sub:
        st.info("Nenhum paciente cadastrado neste sub-rodízio ainda.")
    else:
        c_filt1, c_filt2 = st.columns([1.4, 1.6])
        with c_filt1:
            divisoes_disp = ["Todas"] + sorted({p.get("divisao", "").strip() for p in pacientes_sub if p.get("divisao", "").strip()})
            div_escolhida = st.selectbox("Filtrar por divisão / status", options=divisoes_disp, key="filtro_div_pac")
        with c_filt2:
            busca_pac = st.text_input("Buscar paciente", placeholder="Nome, divisão ou problema...", key="busca_pac").strip().lower()

        filtrados = [
            p for p in pacientes_sub
            if (div_escolhida == "Todas" or (p.get("divisao") or "").strip() == div_escolhida)
            and (
                not busca_pac
                or busca_pac in (p.get("identificacao") or "").lower()
                or busca_pac in (p.get("divisao") or "").lower()
                or busca_pac in (p.get("resumo_curto") or "").lower()
                or busca_pac in (p.get("resumo_soap") or "").lower()
            )
        ]

        if not filtrados:
            st.warning("Nenhum paciente encontrado com o filtro atual.")
        else:
            cols_grid = st.columns(2)
            for idx_p, pac in enumerate(filtrados):
                with cols_grid[idx_p % 2]:
                    with st.container(border=True):
                        titulo_retangulo = pac["identificacao"]
                        if pac.get("divisao"):
                            titulo_retangulo += f" — {pac['divisao']}"
                        st.markdown(f"**{titulo_retangulo}**")
                        if pac.get("resumo_curto"):
                            st.caption(pac["resumo_curto"])
                        if st.button("Abrir prontuário", key=f"abrir_pac_{pac['id']}", use_container_width=True):
                            st.session_state["paciente_aberto_id"] = pac["id"]
                            st.rerun()
