import html
import json
import re
import time
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico", layout="wide")

MODELOS_GEMINI = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]

# --- ESTRUTURA LABORATORIAL CLÍNICA E VALORES DE REFERÊNCIA ORIENTATIVOS ---
CATEGORIAS_EXAMES_LAB = {
    "Hemograma": [
        ("Hemácias", "10⁶/µL", 4.1, 5.5),
        ("Hemoglobina", "g/dL", 12.0, 16.5),
        ("Hematócrito", "%", 36.0, 50.0),
        ("VCM", "fL", 80.0, 100.0),
        ("HCM", "pg", 27.0, 33.0),
        ("CHCM", "g/dL", 31.5, 36.0),
        ("RDW", "%", 11.5, 14.5),
        ("Leucócitos totais", "/mm³", 4000.0, 11000.0),
        ("Neutrófilos", "%", 40.0, 70.0),
        ("Bastões", "%", 0.0, 5.0),
        ("Segmentados", "%", 40.0, 70.0),
        ("Linfócitos", "%", 20.0, 45.0),
        ("Monócitos", "%", 2.0, 10.0),
        ("Eosinófilos", "%", 1.0, 6.0),
        ("Basófilos", "%", 0.0, 2.0),
        ("Plaquetas", "/mm³", 150000.0, 450000.0),
        ("VPM", "fL", 7.4, 11.4),
        ("TP", "s", 10.0, 14.0),
        ("INR", "ratio", 0.8, 1.2),
        ("TTPa", "s", 25.0, 38.0),
        ("Fibrinogênio", "mg/dL", 200.0, 400.0),
    ],
    "Função renal e eletrólitos": [
        ("Ureia", "mg/dL", 15.0, 45.0),
        ("Creatinina", "mg/dL", 0.6, 1.2),
        ("TFGe", "mL/min/1,73m²", 60.0, 120.0),
        ("Sódio", "mEq/L", 135.0, 145.0),
        ("Potássio", "mEq/L", 3.5, 5.1),
        ("Cálcio total", "mg/dL", 8.5, 10.5),
        ("Cálcio ionizado", "mmol/L", 1.12, 1.32),
        ("Magnésio", "mg/dL", 1.7, 2.4),
        ("Fósforo", "mg/dL", 2.5, 4.5),
        ("Cloro", "mEq/L", 98.0, 107.0),
    ],
    "Função hepática": [
        ("AST/TGO", "U/L", 5.0, 40.0),
        ("ALT/TGP", "U/L", 7.0, 56.0),
        ("Fosfatase alcalina", "U/L", 40.0, 130.0),
        ("Gama-GT", "U/L", 8.0, 61.0),
        ("Bilirrubina total", "mg/dL", 0.2, 1.2),
        ("Bilirrubina direta", "mg/dL", 0.0, 0.4),
        ("Bilirrubina indireta", "mg/dL", 0.1, 0.8),
        ("Albumina", "g/dL", 3.5, 5.0),
        ("Proteínas totais", "g/dL", 6.0, 8.3),
    ],
    "Função tireoidiana": [
        ("TSH", "µUI/mL", 0.4, 4.5),
        ("T4 livre", "ng/dL", 0.8, 1.8),
        ("T3", "ng/dL", 80.0, 200.0),
        ("Anti-TPO", "UI/mL", 0.0, 35.0),
        ("Anti-tireoglobulina", "UI/mL", 0.0, 40.0),
    ],
    "Gasometria": [
        ("pH", "", 7.35, 7.45),
        ("pCO₂", "mmHg", 35.0, 45.0),
        ("pO₂", "mmHg", 80.0, 100.0),
        ("HCO₃⁻", "mEq/L", 22.0, 26.0),
        ("Base excess (BE)", "mEq/L", -3.0, 3.0),
        ("Saturação de O₂", "%", 95.0, 100.0),
        ("Lactato", "mmol/L", 0.5, 2.0),
    ],
    "Provas inflamatórias e infecciosas": [
        ("PCR", "mg/L", 0.0, 5.0),
        ("VHS", "mm/h", 0.0, 20.0),
        ("Procalcitonina", "ng/mL", 0.0, 0.5),
        ("Ferritina", "ng/mL", 30.0, 400.0),
    ],
    "Metabolismo glicídico": [
        ("Glicemia", "mg/dL", 70.0, 99.0),
        ("HbA1c", "%", 4.0, 5.6),
        ("Insulina", "µUI/mL", 2.6, 24.9),
        ("Cetonas séricas", "mmol/L", 0.0, 0.6),
    ],
    "Perfil lipídico": [
        ("Colesterol total", "mg/dL", 0.0, 190.0),
        ("HDL", "mg/dL", 40.0, 100.0),
        ("LDL", "mg/dL", 0.0, 130.0),
        ("VLDL", "mg/dL", 0.0, 40.0),
        ("Triglicerídeos", "mg/dL", 0.0, 150.0),
    ],
    "Marcadores cardíacos": [
        ("Troponina", "ng/L", 0.0, 14.0),
        ("CK-MB", "U/L", 0.0, 25.0),
        ("CPK", "U/L", 30.0, 200.0),
        ("BNP", "pg/mL", 0.0, 100.0),
        ("NT-proBNP", "pg/mL", 0.0, 125.0),
    ],
    "Outros exames": [],
}

CATEGORIAS_PRESCRICAO_PADRAO = [
    ("presc_itens_cuidados_gerais", "1. Cuidados gerais e repouso"),
    ("presc_itens_dieta", "2. Dieta"),
    ("presc_itens_hidratacao", "3. Hidratação / soluções venosas"),
    ("presc_itens_continuos", "4. Uso contínuo / conciliação"),
    ("presc_itens_ev", "5. Medicações endovenosas (EV)"),
    ("presc_itens_vo_outras", "6. Medicações VO e outras vias"),
    ("presc_itens_sintomaticos", "7. Sintomáticos / SN"),
    ("presc_itens_enfermagem", "8. Cuidados e orientações de enfermagem"),
]

TITULOS_PRESCRICAO = dict(CATEGORIAS_PRESCRICAO_PADRAO)

FONTES_DO_SISTEMA = """
[FONTE DO SISTEMA — RENAME / SUS E BOAS PRÁTICAS]
- Conferir sempre apresentação, diluição, ajuste renal/hepático, alergias e PCDTs vigentes.
- Priorizar diretrizes de sociedades médicas, bulas oficiais e protocolos institucionais.
- Não afirmar doses, interações ou compatibilidades em Y sem considerar apresentação, via e contexto clínico.
""".strip()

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
        --accent: #3B3731;
        --font-editorial: "Newsreader", Georgia, serif;
    }
    .stApp { background-color: var(--bg-offwhite) !important; }
    .stApp .stMarkdown, .stApp p, .stApp li, .stApp label, .stApp button {
        font-family: var(--font-editorial) !important;
        color: var(--text-ink);
    }
    [data-testid="stSidebar"] { background-color: var(--sidebar-offwhite) !important; }
    .lab-card-badge {
        background: #FBF9F5;
        border: 1px solid #D8D2C5;
        border-radius: 8px;
        padding: 0.55rem 0.75rem;
        margin-bottom: 0.45rem;
    }
    .presc-box {
        background: #FBF9F5;
        border: 1px solid #D8D2C5;
        border-left: 4px solid #3B3731;
        border-radius: 8px;
        padding: 1rem 1.2rem;
    }
    .flag-warn {
        background: #FFF6E5;
        border-left: 3px solid #B26A00;
        padding: 0.45rem 0.7rem;
        border-radius: 4px;
        margin-bottom: 0.35rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- AUTENTICAÇÃO E CONEXÕES ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("Caderno Clínico")
    senha = st.text_input("Senha", type="password")
    if st.button("Entrar") and senha == st.secrets.get("SENHA_ACESSO", "30150553"):
        st.session_state.autenticado = True
        st.rerun()
    st.stop()

client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
supabase = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


def estrutura_vazia():
    return {
        "pacientes": [],
        "referencias_texto": "",
        "usar_fontes_sistema": True,
        "estrutura_subrodizios": {
            "1º Ano": {"Clínica Médica": ["Enfermaria 2A", "Enfermaria 2D", "Geriatria"]},
            "2º Ano": {"UTI": ["UTI Geral", "UTI Coronariana"], "Clínica Médica": ["Enfermaria"]},
        },
    }


def normalizar_paciente(p):
    p.setdefault("exames_registros", [])  # lista de dicts: id, categoria, amostra, parametro, valor, unidade, ref_min, ref_max, coletado_em, revisado, alerta
    p.setdefault("exames_custom_cat", {})  # {categoria: [(param, unidade, ref_min, ref_max)]}
    p.setdefault("admissao", "")
    p.setdefault("evolucao_livre", "")
    p.setdefault("procedimentos", "")
    p.setdefault("sintese_caso", "")
    p.setdefault("interpretacao_caso", "")
    p.setdefault("resumo_soap", "")
    p.setdefault("prescricao_recolhida", False)
    p.setdefault("analise_prescricao_integrada", "")
    p.setdefault("analise_prescricao_farmaco", "")
    p.setdefault("revisao_critica_prescricao", "")
    for chave, _ in CATEGORIAS_PRESCRICAO_PADRAO:
        if not isinstance(p.get(chave), list):
            p[chave] = []
    return p


def carregar_dados():
    try:
        resp = supabase.table("caderno_estado").select("dados").eq("id", "principal").execute()
        if resp.data and resp.data[0].get("dados"):
            dados = resp.data[0]["dados"]
            dados.setdefault("pacientes", [])
            dados.setdefault("referencias_texto", "")
            dados.setdefault("usar_fontes_sistema", True)
            for p in dados["pacientes"]:
                normalizar_paciente(p)
            st.session_state["cache_dados"] = dados
            return dados
    except Exception as e:
        st.warning(f"Falha ao ler Supabase: {e}")
        if "cache_dados" in st.session_state:
            return st.session_state["cache_dados"]
    dados = estrutura_vazia()
    st.session_state["cache_dados"] = dados
    return dados


def salvar_dados(dados):
    st.session_state["cache_dados"] = dados
    try:
        supabase.table("caderno_estado").upsert({
            "id": "principal",
            "dados": dados,
            "atualizado_em": datetime.utcnow().isoformat(),
        }).execute()
        return True
    except Exception as e:
        st.error(f"Erro ao salvar no Supabase: {e}")
        return False


def chamar_gemini(prompt, partes_extra=None):
    conteudo = [prompt]
    if partes_extra:
        conteudo.extend(partes_extra)
    ultimo_erro = None
    for modelo in MODELOS_GEMINI:
        for tentativa in range(3):
            try:
                resp = client.models.generate_content(model=modelo, contents=conteudo)
                if resp and resp.text:
                    return resp.text.strip()
            except Exception as e:
                ultimo_erro = e
                msg = str(e)
                if any(tok in msg for tok in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    time.sleep(1.5 * (tentativa + 1))
                    continue
                break
    st.error(f"Falha no Gemini: {ultimo_erro}")
    return None


def extrair_json(texto):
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


def catalogo_categoria(paciente, categoria):
    base = list(CATEGORIAS_EXAMES_LAB.get(categoria, []))
    extras = paciente.get("exames_custom_cat", {}).get(categoria, [])
    nomes = {x[0].lower() for x in base}
    for item in extras:
        if isinstance(item, (list, tuple)) and len(item) >= 2 and item[0].lower() not in nomes:
            base.append((item[0], item[1], item[2] if len(item) > 2 else None, item[3] if len(item) > 3 else None))
    return base


def parse_dt(dt_str):
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(dt_str).strip(), fmt)
        except ValueError:
            continue
    return None


def classificar_tendencia(parametro, df_param):
    if len(df_param) < 2:
        return "Dados insuficientes", "Coletas insuficientes para avaliar tendência longitudinal."
    df_s = df_param.sort_values("_dt").reset_index(drop=True)
    vals = df_s["valor"].tolist()
    primeiro, ultimo = vals[0], vals[-1]
    media = sum(vals) / len(vals)
    denom = abs(media) if abs(media) > 1e-9 else 1.0
    var_pct = ((ultimo - primeiro) / denom) * 100.0

    diffs = [vals[i] - vals[i - 1] for i in range(1, len(vals))]
    pos = sum(1 for d in diffs if d > 0)
    neg = sum(1 for d in diffs if d < 0)

    if abs(var_pct) < 8.0 and (pos == 0 or neg == 0 or max(vals) - min(vals) <= 0.1 * denom):
        rotulo = "Estável"
    elif pos > 0 and neg > 0 and min(pos, neg) >= max(1, len(diffs) // 2):
        rotulo = "Oscilante"
    elif ultimo > primeiro and pos >= neg:
        rotulo = "Ascendente"
    elif ultimo < primeiro and neg >= pos:
        rotulo = "Descendente"
    else:
        rotulo = "Oscilante"

    p_low = parametro.lower()
    if rotulo == "Dados insuficientes":
        nota = "Sem tendência definida."
    elif "pcr" in p_low or "procalcitonina" in p_low or "lactato" in p_low:
        nota = "Queda pode indicar resposta/redução de atividade; alta exige reavaliação de foco ou perfusão." if rotulo == "Descendente" else "Elevação ou oscilação requer correlação infecciosa/hemodinâmica."
    elif "hemoglobina" in p_low or "plaquetas" in p_low:
        nota = "Queda numérica NÃO equivale a melhora: investigar sangramento, hemodiluição ou consumo." if rotulo == "Descendente" else "Recuperação/elevação a correlacionar com transfusão ou medula."
    elif "creatinina" in p_low or "ureia" in p_low:
        nota = "Elevação sugere piora de função renal/perfusão; queda pode refletir recuperação ou perda de massa muscular." if rotulo == "Ascendente" else "Redução a interpretar junto com débito urinário e volemia."
    else:
        nota = f"Variação acumulada de {var_pct:+.1f}% entre a 1ª e a última coleta; interpretar conforme alvo clínico."
    return rotulo, nota


def adicionar_exames_dedup(paciente, novos_itens):
    existentes = paciente.setdefault("exames_registros", [])
    chaves = {
        (
            str(r.get("coletado_em", "")).strip(),
            str(r.get("categoria", "")).strip().lower(),
            str(r.get("amostra", "")).strip().lower(),
            str(r.get("parametro", "")).strip().lower(),
        )
        for r in existentes
    }
    inseridos = 0
    for item in novos_itens:
        try:
            val = float(str(item.get("valor", "")).replace(",", "."))
        except ValueError:
            continue
        dt_obj = parse_dt(item.get("coletado_em", ""))
        dt_norm = dt_obj.strftime("%d/%m/%Y %H:%M") if dt_obj else str(item.get("coletado_em", "")).strip()
        cat = str(item.get("categoria") or "Outros exames").strip()
        amostra = str(item.get("amostra") or "").strip()
        param = str(item.get("parametro") or "").strip()
        if not param:
            continue
        chave = (dt_norm, cat.lower(), amostra.lower(), param.lower())
        if chave in chaves:
            continue
        chaves.add(chave)
        existentes.append({
            "id": f"lab_{int(time.time() * 1000)}_{inseridos}",
            "categoria": cat,
            "amostra": amostra,
            "parametro": param,
            "valor": val,
            "unidade": str(item.get("unidade") or "").strip(),
            "ref_min": item.get("ref_min"),
            "ref_max": item.get("ref_max"),
            "coletado_em": dt_norm,
            "revisado": bool(item.get("revisado", True)),
            "alerta": str(item.get("alerta") or "").strip(),
        })
        inseridos += 1
    existentes.sort(key=lambda r: parse_dt(r.get("coletado_em", "")) or datetime.min)
    return inseridos


def extrair_exames_de_pdf(arquivo_pdf):
    raw_bytes = arquivo_pdf.getvalue()
    leitor = PdfReader(arquivo_pdf)
    textos = []
    for i, pag in enumerate(leitor.pages):
        t = (pag.extract_text() or "").strip()
        if t:
            textos.append(f"[Pág {i + 1}]\n{t}")
    texto_pdf = "\n\n".join(textos)

    prompt = """
    Extraia resultados laboratoriais deste documento (várias datas/coletas separadas).
    Não invente valores, datas ou unidades. Se houver dúvida de leitura/OCR, preencha "alerta" e marque "revisado": false.
    Responda EXCLUSIVAMENTE em JSON:
    {
      "itens": [
        {
          "coletado_em": "DD/MM/AAAA HH:MM ou DD/MM/AAAA",
          "categoria": "Hemograma|Função renal e eletrólitos|Função hepática|Função tireoidiana|Gasometria|Provas inflamatórias e infecciosas|Metabolismo glicídico|Perfil lipídico|Marcadores cardíacos|Outros exames",
          "amostra": "arterial|venosa|",
          "parametro": "nome do exame",
          "valor": 0.0,
          "unidade": "unidade",
          "ref_min": null,
          "ref_max": null,
          "revisado": true,
          "alerta": ""
        }
      ]
    }
    """
    partes = []
    if len(texto_pdf) >= 120:
        partes.append(f"TEXTO EXTRAÍDO DO PDF:\n{texto_pdf[:35000]}")
    else:
        # Fallback OCR / leitura multimodal direta do PDF digitalizado
        partes.append(
            types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf")
        )
        prompt += "\nDocumento possivelmente digitalizado: aplique leitura OCR cuidadosa e sinalize incertezas."

    resp = chamar_gemini(prompt, partes_extra=partes)
    dados_json = extrair_json(resp)
    if not isinstance(dados_json, dict) or not isinstance(dados_json.get("itens"), list):
        return []
    return dados_json["itens"]


def montar_prescricao_texto(paciente):
    blocos = []
    for chave, titulo in CATEGORIAS_PRESCRICAO_PADRAO:
        itens = [x.strip() for x in paciente.get(chave, []) if x.strip()]
        if itens:
            blocos.append(f"{titulo}:\n" + "\n".join(f"- {it}" for it in itens))
    return "\n\n".join(blocos)


def resumo_laboratorial_para_ia(paciente):
    regs = paciente.get("exames_registros", [])
    if not regs:
        return "Sem exames laboratoriais cadastrados (limitação: validar função renal, eletrólitos, hemograma, culturas e glicemia)."
    linhas = []
    for r in regs[-80:]:
        am = f" [{r['amostra']}]" if r.get("amostra") else ""
        ref = ""
        if r.get("ref_min") is not None or r.get("ref_max") is not None:
            ref = f" (ref {r.get('ref_min','?')}–{r.get('ref_max','?')})"
        linhas.append(f"{r.get('coletado_em','')} | {r.get('categoria','')}{am} | {r.get('parametro')}: {r.get('valor')} {r.get('unidade','')}{ref}")
    return "\n".join(linhas)


def gerar_analise_prescricao_completa(paciente, dados):
    presc_txt = montar_prescricao_texto(paciente)
    labs_txt = resumo_laboratorial_para_ia(paciente)
    fontes = FONTES_DO_SISTEMA
    if dados.get("usar_fontes_sistema", True) and (dados.get("referencias_texto") or "").strip():
        fontes += "\n\n" + dados["referencias_texto"][:8000]

    prompt = f"""
    Você é um preceptor de clínica médica / UTI. Analise a prescrição abaixo com rigor científico, sem inventar dados ou diagnósticos não informados (se o diagnóstico faltar, declare explicitamente como hipótese).
    Responda EXCLUSIVAMENTE em JSON válido com exatamente estas 3 chaves:
    {{
      "integrada": "Nível 1 — Interpretação clínica integrada por blocos fisiopatológicos (história clínica sugerida, lógica das associações, objetivos, monitorização, lacunas).",
      "farmacologica": "Nível 2 — Interpretação farmacológica individual por medicamento, usando os 8 itens (1. Classe, 2. Mecanismo, 3. Local, 4. Objetivo, 5. Efeitos adversos, 6. Interações, 7. Monitorização, 8. Pontos de atenção) com profundidade proporcional à relevância.",
      "revisao_critica": "Revisão crítica classificando explicitamente cada achado como 'Problema identificado', 'Possível problema' ou 'Ponto de atenção' (doses, frequências, duplicidades, interações, contraindicações, incompatibilidades/vias, ajuste renal/hepático, exames ausentes)."
    }}

    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
    ADMISSÃO / EVOLUÇÕES: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
    PRESCRIÇÃO:
    {presc_txt}

    EXAMES E SÉRIES TEMPORAIS:
    {labs_txt}

    FONTES:
    {fontes}
    """
    resp = chamar_gemini(prompt)
    parsed = extrair_json(resp)
    if not isinstance(parsed, dict):
        return False
    paciente["analise_prescricao_integrada"] = str(parsed.get("integrada") or "").strip()
    paciente["analise_prescricao_farmaco"] = str(parsed.get("farmacologica") or "").strip()
    paciente["revisao_critica_prescricao"] = str(parsed.get("revisao_critica") or "").strip()
    return True


def gerar_resumo_caso(paciente, dados):
    prompt = f"""
    Elabore um resumo clínico fiel aos dados fornecidos em JSON com chaves "sintese_caso" e "interpretacao_caso".
    Paciente: {paciente.get('identificacao', '')}
    Admissão: {paciente.get('admissao', '')}
    Evoluções: {paciente.get('evolucao_livre', '')}
    Exames: {resumo_laboratorial_para_ia(paciente)}
    Prescrição: {montar_prescricao_texto(paciente)}
    """
    parsed = extrair_json(chamar_gemini(prompt))
    if isinstance(parsed, dict):
        paciente["sintese_caso"] = str(parsed.get("sintese_caso") or "").strip()
        paciente["interpretacao_caso"] = str(parsed.get("interpretacao_caso") or "").strip()
        return True
    return False


# --- UI PRINCIPAL ---
dados = carregar_dados()

with st.sidebar:
    st.title("Caderno Clínico")
    estrutura = dados.get("estrutura_subrodizios", {})
    anos = list(estrutura.keys()) or ["1º Ano"]
    ano_sel = st.selectbox("Ano", anos)
    rods = list(estrutura.get(ano_sel, {}).keys()) or ["Clínica Médica"]
    rod_sel = st.selectbox("Rodízio", rods)
    subs = estrutura.get(ano_sel, {}).get(rod_sel, ["Geral"]) or ["Geral"]
    sub_sel = st.selectbox("Sub-rodízio", subs)
    dados["usar_fontes_sistema"] = st.checkbox("Incluir diretrizes/RENAME", value=bool(dados.get("usar_fontes_sistema", True)))

with st.expander("+ Novo paciente"):
    nome_novo = st.text_input("Identificação")
    adm_novo = st.text_area("Admissão / Anamnese", height=90)
    if st.button("Criar paciente") and nome_novo.strip():
        p = normalizar_paciente({
            "id": f"p_{int(time.time() * 1000)}",
            "ano": ano_sel,
            "rodizio": rod_sel,
            "subrodizio": sub_sel,
            "identificacao": nome_novo.strip(),
            "admissao": adm_novo.strip(),
        })
        dados["pacientes"].append(p)
        salvar_dados(dados)
        st.rerun()

filtrados = [
    p for p in dados["pacientes"]
    if p.get("ano") == ano_sel and p.get("rodizio") == rod_sel and p.get("subrodizio") == sub_sel
]
if not filtrados:
    st.info("Nenhum paciente neste sub-rodízio.")
    st.stop()

mapa_p = {f"{p['identificacao']} ({p['id'][-4:]})": p for p in filtrados}
paciente = mapa_p[st.selectbox("Paciente", list(mapa_p.keys()))]

tab_exames, tab_curvas, tab_presc, tab_resumo = st.tabs([
    "1. Exames laboratoriais",
    "2. Curvas evolutivas",
    "3. Prescrição & análise",
    "4. Resumo do caso",
])

# --- 1. EXAMES LABORATORIAIS ---
with tab_exames:
    col_pdf, col_nova_cat = st.columns([2, 1])
    with col_pdf:
        pdf_lab = st.file_uploader("Importar exames de PDF", type=["pdf"], key=f"pdf_{paciente['id']}")
        if pdf_lab is not None and st.button("Processar PDF (texto/OCR)", key=f"btn_pdf_{paciente['id']}"):
            with st.spinner("Extraindo coletas e resultados..."):
                st.session_state[f"draft_pdf_{paciente['id']}"] = extrair_exames_de_pdf(pdf_lab)

        draft = st.session_state.get(f"draft_pdf_{paciente['id']}")
        if draft:
            st.markdown("**Conferência antes de salvar (edite se necessário):**")
            df_draft = pd.DataFrame(draft)
            df_edit = st.data_editor(df_draft, num_rows="dynamic", use_container_width=True, key=f"ed_pdf_{paciente['id']}")
            if st.button("Confirmar e salvar exames do PDF", key=f"save_pdf_{paciente['id']}"):
                inseridos = adicionar_exames_dedup(paciente, df_edit.to_dict(orient="records"))
                salvar_dados(dados)
                st.session_state.pop(f"draft_pdf_{paciente['id']}", None)
                st.success(f"{inseridos} novo(s) exame(s) salvo(s) sem duplicatas.")
                st.rerun()

    with col_nova_cat:
        with st.popover("+ Novo parâmetro / categoria"):
            cat_alvo = st.selectbox("Categoria", list(CATEGORIAS_EXAMES_LAB.keys()))
            param_novo = st.text_input("Nome do parâmetro")
            unid_novo = st.text_input("Unidade", value="")
            rmin_novo = st.number_input("Ref. mín (opcional)", value=0.0, format="%.2f")
            rmax_novo = st.number_input("Ref. máx (opcional)", value=0.0, format="%.2f")
            if st.button("Adicionar parâmetro") and param_novo.strip():
                custom = paciente.setdefault("exames_custom_cat", {}).setdefault(cat_alvo, [])
                custom.append([param_novo.strip(), unid_novo.strip(), rmin_novo or None, rmax_novo or None])
                salvar_dados(dados)
                st.rerun()

    st.markdown("### Grupos de exames (grade panorâmica)")
    categorias_lista = list(CATEGORIAS_EXAMES_LAB.keys())
    regs = paciente.get("exames_registros", [])

    for i in range(0, len(categorias_lista), 5):
        cols = st.columns(5)
        for j, cat in enumerate(categorias_lista[i:i + 5]):
            qtd = sum(1 for r in regs if r.get("categoria") == cat)
            alertas = sum(1 for r in regs if r.get("categoria") == cat and (not r.get("revisado", True) or r.get("alerta")))
            with cols[j]:
                badge = f"{qtd} reg." + (f" · {alertas} conferência" if alertas else "")
                st.markdown(f'<div class="lab-card-badge"><strong>{html.escape(cat)}</strong><br><small>{badge}</small></div>', unsafe_allow_html=True)
                if st.button("Abrir", key=f"open_{paciente['id']}_{cat}", use_container_width=True):
                    st.session_state[f"cat_aberta_{paciente['id']}"] = cat

    cat_aberta = st.session_state.get(f"cat_aberta_{paciente['id']}", "Hemograma")
    with st.expander(f"Lançamento — {cat_aberta}", expanded=True):
        catalogo = catalogo_categoria(paciente, cat_aberta)
        c1, c2, c3, c4 = st.columns([2, 1.5, 1.5, 1.5])
        with c1:
            nomes_cat = [x[0] for x in catalogo] or ["Parâmetro livre"]
            param_sel = st.selectbox("Parâmetro", nomes_cat, key=f"param_{paciente['id']}_{cat_aberta}")
        meta = next((x for x in catalogo if x[0] == param_sel), (param_sel, "", None, None))
        with c2:
            amostra_sel = st.selectbox("Amostra", ["", "arterial", "venosa"], key=f"am_{paciente['id']}_{cat_aberta}") if cat_aberta == "Gasometria" else ""
        with c3:
            dt_str = st.text_input("Data/hora coleta", value=datetime.now().strftime("%d/%m/%Y %H:%M"), key=f"dt_{paciente['id']}_{cat_aberta}")
        with c4:
            val_num = st.number_input(f"Valor ({meta[1]})", value=0.0, format="%.4f", key=f"val_{paciente['id']}_{cat_aberta}")

        if st.button("Registrar coleta", key=f"add_lab_{paciente['id']}_{cat_aberta}"):
            ins = adicionar_exames_dedup(paciente, [{
                "categoria": cat_aberta,
                "amostra": amostra_sel,
                "parametro": param_sel,
                "valor": val_num,
                "unidade": meta[1],
                "ref_min": meta[2],
                "ref_max": meta[3],
                "coletado_em": dt_str,
                "revisado": True,
            }])
            salvar_dados(dados)
            st.success("Salvo." if ins else "Registro duplicado ignorado.")
            st.rerun()

    if regs:
        st.markdown("### Histórico cronológico")
        df_hist = pd.DataFrame(regs)
        cols_show = [c for c in ["coletado_em", "categoria", "amostra", "parametro", "valor", "unidade", "ref_min", "ref_max", "revisado", "alerta"] if c in df_hist.columns]
        st.dataframe(df_hist[cols_show], use_container_width=True, hide_index=True)

# --- 2. CURVAS EVOLUTIVAS ---
with tab_curvas:
    regs = paciente.get("exames_registros", [])
    if not regs:
        st.info("Cadastre ou importe exames com data de coleta para gerar curvas evolutivas.")
    else:
        df = pd.DataFrame(regs)
        df["_dt"] = df["coletado_em"].apply(parse_dt)
        df = df.dropna(subset=["_dt", "valor"]).sort_values("_dt")

        opcoes_param = sorted(df["parametro"].unique().tolist())
        selecionados = st.multiselect("Parâmetros na curva", opcoes_param, default=opcoes_param[:4])
        modo_escala = st.radio("Escala do gráfico", ["Subplots independentes (recomendado)", "Normalizado (% da média)"], horizontal=True)

        if selecionados:
            fig = make_subplots(
                rows=len(selecionados),
                cols=1,
                shared_xaxes=True,
                subplot_titles=selecionados,
                vertical_spacing=0.07,
            ) if modo_escala.startswith("Subplots") else go.Figure()

            kpi_cols = st.columns(min(4, len(selecionados)))
            for idx, param in enumerate(selecionados):
                sub = df[df["parametro"] == param].sort_values("_dt")
                tendencia, nota = classificar_tendencia(param, sub)
                ultimo = sub.iloc[-1]
                rmin, rmax = ultimo.get("ref_min"), ultimo.get("ref_max")
                fora_ref = (pd.notna(rmin) and ultimo["valor"] < float(rmin)) or (pd.notna(rmax) and ultimo["valor"] > float(rmax))

                with kpi_cols[idx % len(kpi_cols)]:
                    st.metric(
                        label=f"{param}{' ⚠' if fora_ref else ''}",
                        value=f"{ultimo['valor']} {ultimo.get('unidade', '')}".strip(),
                        delta=tendencia,
                    )
                    st.caption(nota)

                y_vals = sub["valor"]
                if not modo_escala.startswith("Subplots"):
                    media_p = y_vals.mean() or 1.0
                    y_vals = (y_vals / media_p) * 100.0

                trace = go.Scatter(
                    x=sub["_dt"],
                    y=y_vals,
                    mode="lines+markers",
                    name=param,
                    hovertemplate="%{x|%d/%m %H:%M}<br>Valor: %{customdata}<extra>" + html.escape(param) + "</extra>",
                    customdata=[f"{v} {u}" for v, u in zip(sub["valor"], sub.get("unidade", ""))],
                )
                if modo_escala.startswith("Subplots"):
                    fig.add_trace(trace, row=idx + 1, col=1)
                    if pd.notna(rmin) and pd.notna(rmax):
                        fig.add_hrect(y0=float(rmin), y1=float(rmax), fillcolor="rgba(87,130,90,0.12)", line_width=0, row=idx + 1, col=1)
                else:
                    fig.add_trace(trace)

            fig.update_layout(height=max(320, 220 * len(selecionados)) if modo_escala.startswith("Subplots") else 420, template="plotly_white")
            st.plotly_chart(fig, use_container_width=True)

# --- 3. PRESCRIÇÃO & ANÁLISE ---
with tab_presc:
    col_t1, col_t2 = st.columns([3, 1])
    with col_t2:
        label_btn = "Expandir prescrição" if paciente.get("prescricao_recolhida") else "Minimizar prescrição"
        if st.button(label_btn, use_container_width=True):
            paciente["prescricao_recolhida"] = not paciente.get("prescricao_recolhida", False)
            salvar_dados(dados)
            st.rerun()

    if paciente.get("prescricao_recolhida"):
        total_itens = sum(len(paciente.get(k, [])) for k, _ in CATEGORIAS_PRESCRICAO_PADRAO)
        st.markdown(f'<div class="presc-box"><strong>Prescrição consolidada recolhida</strong> — {total_itens} item(ns) em {len(CATEGORIAS_PRESCRICAO_PADRAO)} categorias.</div>', unsafe_allow_html=True)
    else:
        with st.container(border=True):
            for chave, titulo in CATEGORIAS_PRESCRICAO_PADRAO:
                txt = st.text_area(titulo, value="\n".join(paciente.get(chave, [])), height=72, key=f"pr_{paciente['id']}_{chave}")
                paciente[chave] = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            if st.button("Salvar prescrição"):
                salvar_dados(dados)
                st.success("Prescrição salva.")

    if st.button("Gerar análise clínica e farmacológica integrada", type="primary"):
        with st.spinner("Analisando prescrição e cruzando com exames..."):
            if gerar_analise_prescricao_completa(paciente, dados):
                salvar_dados(dados)
                st.rerun()

    t_int, t_far, t_rev = st.tabs(["Nível 1 — Integrada (blocos)", "Nível 2 — Farmacológica individual", "Revisão crítica"])
    with t_int:
        st.markdown(paciente.get("analise_prescricao_integrada") or "*Nenhuma análise gerada ainda.*")
    with t_far:
        st.markdown(paciente.get("analise_prescricao_farmaco") or "*Nenhuma análise gerada ainda.*")
    with t_rev:
        st.markdown(paciente.get("revisao_critica_prescricao") or "*Nenhuma revisão gerada ainda.*")

# --- 4. RESUMO DO CASO ---
with tab_resumo:
    paciente["admissao"] = st.text_area("Admissão / Anamnese", value=paciente.get("admissao", ""), height=140)
    paciente["evolucao_livre"] = st.text_area("Evoluções", value=paciente.get("evolucao_livre", ""), height=120)
    if st.button("Atualizar resumo do caso"):
        if gerar_resumo_caso(paciente, dados):
            salvar_dados(dados)
            st.rerun()
    if paciente.get("sintese_caso"):
        st.subheader("Síntese")
        st.markdown(paciente["sintese_caso"])
    if paciente.get("interpretacao_caso"):
        st.subheader("Interpretação & pendências")
        st.markdown(paciente["interpretacao_caso"])
