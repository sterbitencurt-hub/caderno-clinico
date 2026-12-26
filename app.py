import html
import json
import re
import time
from datetime import date, datetime

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico", layout="wide")

MODELOS_GEMINI = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
BUCKET_FOTOS = "fotos-clinicas"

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

FONTES_DO_SISTEMA = (
    "[RENAME / SUS] Conferir apresentação, diluição, ajuste renal/hepático, alergias e PCDTs vigentes. "
    "Priorizar diretrizes, bulas oficiais e contexto clínico."
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;0,6..72,600;1,6..72,400&display=swap');
    :root {
        --bg: #F6F4EF; --surface: #FBF9F5; --sidebar: #E4DFD4;
        --border: #D8D2C5; --ink: #1F1E1C; --font: "Newsreader", Georgia, serif;
    }
    .stApp { background: var(--bg) !important; }
    .stApp .stMarkdown, .stApp p, .stApp li, .stApp label, .stApp button { font-family: var(--font) !important; color: var(--ink); }
    [data-testid="stSidebar"] { background: var(--sidebar) !important; }
    .lab-card { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 0.5rem 0.7rem; margin-bottom: 0.35rem; }
    .presc-box { background: var(--surface); border: 1px solid var(--border); border-left: 4px solid #3B3731; border-radius: 8px; padding: 0.9rem 1.1rem; }
    .fc-box { background: #FCFBF8; border: 1px solid #C8C0B0; border-left: 4px solid #3B3731; border-radius: 8px; padding: 0.75rem 1rem; margin-top: 0.4rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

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


def mesclar_estrutura(salva):
    est = {a: {r: list(s) for r, s in rd.items()} for a, rd in ESTRUTURA_PADRAO.items()}
    if isinstance(salva, dict):
        for a, rd in salva.items():
            if a == "_excluidos" or not isinstance(rd, dict):
                continue
            est.setdefault(a, {})
            for r, s in rd.items():
                if isinstance(s, list) and s:
                    est[a][r] = [x for x in s if x]
    return est


def parse_dt(s):
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(s).strip(), fmt)
        except ValueError:
            continue
    return None


def migrar_evolucoes(p):
    if isinstance(p.get("evolucoes_lista"), list) and p["evolucoes_lista"]:
        return p["evolucoes_lista"]
    raw = (p.get("evolucao_livre") or "").strip()
    if not raw:
        return []
    out = []
    for i, b in enumerate(re.split(r"\n\s*\n+", raw)):
        b = b.strip()
        if not b:
            continue
        m = re.match(r"^\[([^\]]+)\]\s*(.*)$", b, flags=re.S)
        dt_s, tx_s = (m.group(1).strip(), m.group(2).strip()) if m else ("Registro", b)
        out.append({"id": f"evo_{i}", "data_hora": dt_s, "texto": tx_s})
    return out


def sync_evolucoes(p):
    p["evolucao_livre"] = "\n\n".join(
        f"[{x.get('data_hora','').strip()}] {x.get('texto','').strip()}".strip()
        for x in p.get("evolucoes_lista", []) if x.get("texto", "").strip()
    )


def normalizar_paciente(p):
    p.setdefault("identificacao", "Paciente")
    p.setdefault("fotos", [])
    p.setdefault("exames_registros", [])
    p.setdefault("exames_custom_cat", {})
    p.setdefault("admissao", "")
    p.setdefault("evolucao_livre", "")
    p.setdefault("sintese_caso", "")
    p.setdefault("interpretacao_caso", "")
    p.setdefault("resumo_soap", "")
    p.setdefault("prescricao_recolhida", False)
    p.setdefault("analise_prescricao_integrada", "")
    p.setdefault("analise_prescricao_farmaco", "")
    p.setdefault("revisao_critica_prescricao", "")
    for k, _ in CATEGORIAS_PRESCRICAO_PADRAO:
        if not isinstance(p.get(k), list):
            p[k] = []
    p["evolucoes_lista"] = migrar_evolucoes(p)
    sync_evolucoes(p)
    return p


def normalizar_dados(d):
    d.setdefault("pacientes", [])
    d.setdefault("referencias_texto", "")
    d.setdefault("usar_fontes_sistema", True)
    d.setdefault("caderno_erros", [])
    d.setdefault("registro_provas", [])
    d["estrutura_subrodizios"] = mesclar_estrutura(d.get("estrutura_subrodizios"))
    for p in d["pacientes"]:
        normalizar_paciente(p)
    for q in d["caderno_erros"]:
        q.setdefault("usar_refs_gerais", True)
        q.setdefault("flashcard", "")
    return d


def carregar_dados():
    try:
        resp = supabase.table("caderno_estado").select("dados").eq("id", "principal").execute()
        if resp.data and resp.data[0].get("dados"):
            d = normalizar_dados(resp.data[0]["dados"])
            st.session_state["cache_dados"] = d
            return d
    except Exception as e:
        st.warning(f"Supabase: {e}")
        if "cache_dados" in st.session_state:
            return st.session_state["cache_dados"]
    d = normalizar_dados({"estrutura_subrodizios": mesclar_estrutura(None)})
    st.session_state["cache_dados"] = d
    return d


def salvar_dados(d):
    normalizar_dados(d)
    st.session_state["cache_dados"] = d
    try:
        supabase.table("caderno_estado").upsert({
            "id": "principal", "dados": d, "atualizado_em": datetime.utcnow().isoformat()
        }).execute()
        return True
    except Exception as e:
        st.error(f"Erro ao salvar: {e}")
        return False


def upload_foto(arquivo, pasta_id):
    try:
        caminho = f"{pasta_id}/{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}_{arquivo.name.replace(' ', '_')}"
        supabase.storage.from_(BUCKET_FOTOS).upload(
            path=caminho, file=arquivo.getvalue(), file_options={"content-type": arquivo.type or "image/jpeg"}
        )
        return caminho
    except Exception as e:
        st.error(f"Erro no upload: {e}")
        return None


def url_foto(caminho):
    if not caminho:
        return None
    cache = st.session_state.setdefault("cache_urls", {})
    agora = time.time()
    item = cache.get(caminho)
    if item and item["expira"] > agora:
        return item["url"]
    try:
        s = supabase.storage.from_(BUCKET_FOTOS).create_signed_url(caminho, 3600)
        url = s.get("signedURL") or s.get("signedUrl")
        if url:
            cache[caminho] = {"url": url, "expira": agora + 3300}
            return url
    except Exception:
        pass
    return item["url"] if item else None


def chamar_gemini(prompt, extra=None):
    conteudo = [prompt] + (extra or [])
    ultimo = None
    for modelo in MODELOS_GEMINI:
        for t in range(3):
            try:
                r = client.models.generate_content(model=modelo, contents=conteudo)
                if r and r.text:
                    return r.text.strip()
            except Exception as e:
                ultimo = e
                if any(k in str(e) for k in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    time.sleep(1.5 * (t + 1))
                    continue
                break
    st.error(f"Gemini: {ultimo}")
    return None


def extrair_json(txt):
    if not txt:
        return None
    limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip(), flags=re.I | re.S)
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


def catalogo_cat(p, cat):
    base = list(CATEGORIAS_EXAMES_LAB.get(cat, []))
    nomes = {x[0].lower() for x in base}
    for item in p.get("exames_custom_cat", {}).get(cat, []):
        if isinstance(item, (list, tuple)) and len(item) >= 2 and item[0].lower() not in nomes:
            base.append((item[0], item[1], item[2] if len(item) > 2 else None, item[3] if len(item) > 3 else None))
    return base


def adicionar_exames_dedup(p, itens):
    regs = p.setdefault("exames_registros", [])
    vistas = {
        (str(r.get("coletado_em", "")).strip(), str(r.get("categoria", "")).lower(), str(r.get("amostra", "")).lower(), str(r.get("parametro", "")).lower())
        for r in regs
    }
    ins = 0
    for it in itens:
        try:
            val = float(str(it.get("valor", "")).replace(",", "."))
        except ValueError:
            continue
        dt_o = parse_dt(it.get("coletado_em", ""))
        dt_n = dt_o.strftime("%d/%m/%Y %H:%M") if dt_o else str(it.get("coletado_em", "")).strip()
        cat = str(it.get("categoria") or "Outros exames").strip()
        am = str(it.get("amostra") or "").strip()
        param = str(it.get("parametro") or "").strip()
        if not param:
            continue
        k = (dt_n, cat.lower(), am.lower(), param.lower())
        if k in vistas:
            continue
        vistas.add(k)
        regs.append({
            "id": f"lab_{int(time.time()*1000)}_{ins}", "categoria": cat, "amostra": am,
            "parametro": param, "valor": val, "unidade": str(it.get("unidade") or "").strip(),
            "ref_min": it.get("ref_min"), "ref_max": it.get("ref_max"),
            "coletado_em": dt_n, "revisado": bool(it.get("revisado", True)), "alerta": str(it.get("alerta") or "").strip(),
        })
        ins += 1
    regs.sort(key=lambda r: parse_dt(r.get("coletado_em", "")) or datetime.min)
    return ins


def extrair_exames_pdf(arquivo):
    raw = arquivo.getvalue()
    leitor = PdfReader(arquivo)
    txt = "\n\n".join(f"[Pág {i+1}]\n{(pg.extract_text() or '').strip()}" for i, pg in enumerate(leitor.pages) if (pg.extract_text() or "").strip())
    prompt = (
        "Extraia exames com datas/coletas separadas sem inventar dados. Se houver dúvida de OCR, marque revisado: false e preencha alerta.\n"
        'Responda em JSON: {"itens":[{"coletado_em":"","categoria":"","amostra":"","parametro":"","valor":0.0,"unidade":"","ref_min":null,"ref_max":null,"revisado":true,"alerta":""}]}'
    )
    extra = [f"TEXTO:\n{txt[:35000]}"] if len(txt) >= 120 else [types.Part.from_bytes(data=raw, mime_type="application/pdf")]
    parsed = extrair_json(chamar_gemini(prompt, extra))
    return parsed.get("itens", []) if isinstance(parsed, dict) and isinstance(parsed.get("itens"), list) else []


def classificar_tendencia(param, df_p):
    if len(df_p) < 2:
        return "Dados insuficientes", "Sem série suficiente."
    df_s = df_p.sort_values("_dt").reset_index(drop=True)
    vals = df_s["valor"].tolist()
    p0, p1 = vals[0], vals[-1]
    media = sum(vals) / len(vals)
    denom = abs(media) if abs(media) > 1e-9 else 1.0
    var_pct = ((p1 - p0) / denom) * 100.0
    diffs = [vals[i] - vals[i - 1] for i in range(1, len(vals))]
    pos, neg = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    if abs(var_pct) < 8.0 and (pos == 0 or neg == 0):
        rot = "Estável"
    elif pos > 0 and neg > 0 and min(pos, neg) >= max(1, len(diffs) // 2):
        rot = "Oscilante"
    elif p1 > p0 and pos >= neg:
        rot = "Ascendente"
    elif p1 < p0 and neg >= pos:
        rot = "Descendente"
    else:
        rot = "Oscilante"
    low = param.lower()
    if "pcr" in low or "procalcitonina" in low or "lactato" in low:
        nota = "Queda sugere redução inflamatória/perfusional; alta exige reavaliar foco." if rot == "Descendente" else "Elevação/oscilação requer correlação clínica."
    elif "hemoglobina" in low or "plaquetas" in low:
        nota = "Queda NÃO equivale a melhora: investigar sangramento, hemodiluição ou consumo." if rot == "Descendente" else "Correlacionar com transfusão/medula."
    elif "creatinina" in low or "ureia" in low:
        nota = "Elevação sugere piora renal/perfusional; checar débito urinário e volemia." if rot == "Ascendente" else "Correlacionar com balanço hídrico."
    else:
        nota = f"Variação de {var_pct:+.1f}% entre primeira e última coleta."
    return rot, nota


def texto_prescricao(p):
    return "\n\n".join(
        f"{tit}:\n" + "\n".join(f"- {x}" for x in p.get(k, []) if x.strip())
        for k, tit in CATEGORIAS_PRESCRICAO_PADRAO if any(x.strip() for x in p.get(k, []))
    )


def texto_exames_ia(p):
    regs = p.get("exames_registros", [])
    if not regs:
        return "Sem exames cadastrados (informar limitação e quais exames são necessários)."
    return "\n".join(
        f"{r.get('coletado_em','')} | {r.get('categoria','')}{' ['+r['amostra']+']' if r.get('amostra') else ''} | {r.get('parametro')}: {r.get('valor')} {r.get('unidade','')}"
        for r in regs[-80:]
    )


def gerar_analise_prescricao(p, dados):
    fontes = FONTES_DO_SISTEMA + ("\n" + dados["referencias_texto"][:7000] if dados.get("usar_fontes_sistema") and dados.get("referencias_texto") else "")
    prompt = f"""
    Analise a prescrição como preceptor clínico. Se faltar diagnóstico, declare explicitamente como hipótese.
    Responda em JSON com chaves "integrada", "farmacologica", "revisao_critica":
    - integrada: blocos fisiopatológicos, lógica das associações, objetivos, monitorização e lacunas.
    - farmacologica: por fármaco (1. Classe, 2. Mecanismo, 3. Local, 4. Objetivo, 5. Efeitos adversos, 6. Interações, 7. Monitorização, 8. Pontos de atenção).
    - revisao_critica: classifique cada achado em "Problema identificado", "Possível problema" ou "Ponto de atenção".
    Paciente: {p.get('identificacao','')}
    Admissão/Evoluções: {p.get('admissao','')} | {p.get('evolucao_livre','')}
    Prescrição:\n{texto_prescricao(p)}
    Exames:\n{texto_exames_ia(p)}
    Fontes:\n{fontes}
    """
    parsed = extrair_json(chamar_gemini(prompt))
    if not isinstance(parsed, dict):
        return False
    p["analise_prescricao_integrada"] = str(parsed.get("integrada") or "").strip()
    p["analise_prescricao_farmaco"] = str(parsed.get("farmacologica") or "").strip()
    p["revisao_critica_prescricao"] = str(parsed.get("revisao_critica") or "").strip()
    return True


def gerar_resumo_caso(p):
    parsed = extrair_json(chamar_gemini(
        f'Retorne JSON {{"sintese_caso":"","interpretacao_caso":""}} fiel aos dados.\n'
        f'Paciente: {p.get("identificacao","")}\nAdmissão: {p.get("admissao","")}\n'
        f'Evoluções: {p.get("evolucao_livre","")}\nExames:\n{texto_exames_ia(p)}\nPrescrição:\n{texto_prescricao(p)}'
    ))
    if isinstance(parsed, dict):
        p["sintese_caso"] = str(parsed.get("sintese_caso") or "").strip()
        p["interpretacao_caso"] = str(parsed.get("interpretacao_caso") or "").strip()
        return True
    return False


def gerar_soap(p, dados):
    res = chamar_gemini(
        f"Resumo SOAP conciso.\nPaciente: {p.get('identificacao','')}\nAdmissão: {p.get('admissao','')}\n"
        f"Evoluções: {p.get('evolucao_livre','')}\nExames:\n{texto_exames_ia(p)}\nPrescrição:\n{texto_prescricao(p)}"
    )
    if res:
        p["resumo_soap"] = res
        return True
    return False


def flashcard_html(txt):
    linhas = [l.strip() for l in (txt or "").splitlines() if l.strip()]
    out, ul = [], False
    for l in linhas:
        m = re.match(r"^(?:•|-|\*)\s+(.*)$", l)
        if m:
            if not ul:
                out.append("<ul>"); ul = True
            out.append(f"<li>{html.escape(m.group(1))}</li>")
        else:
            if ul:
                out.append("</ul>"); ul = False
            out.append(f"<p>{html.escape(l)}</p>")
    if ul:
        out.append("</ul>")
    return "".join(out)


dados = carregar_dados()

with st.sidebar:
    st.title("Caderno Clínico")
    secao = st.radio("Navegação", ["Pacientes", "Caderno de Erros", "Provas", "Referências & PDFs", "Rodízios"], key="secao_registro")
    est = dados["estrutura_subrodizios"]
    ano_sel = st.selectbox("Ano", list(est.keys()))
    rod_sel = st.selectbox("Rodízio", list(est.get(ano_sel, {}).keys()) or ["Geral"])
    sub_sel = st.selectbox("Sub-rodízio", est.get(ano_sel, {}).get(rod_sel, []) or ["Geral"])
    dados["usar_fontes_sistema"] = st.checkbox("Incluir diretrizes/RENAME", value=bool(dados.get("usar_fontes_sistema", True)))

if secao == "Pacientes":
    st.header("Pacientes")
    with st.expander("+ Novo paciente"):
        nome_n = st.text_input("Identificação")
        adm_n = st.text_area("Admissão / Anamnese", height=90)
        if st.button("Criar paciente") and nome_n.strip():
            dados["pacientes"].append(normalizar_paciente({
                "id": f"p_{int(time.time()*1000)}", "ano": ano_sel, "rodizio": rod_sel,
                "subrodizio": sub_sel, "identificacao": nome_n.strip(), "admissao": adm_n.strip(),
            }))
            salvar_dados(dados); st.rerun()

    filtrados = [p for p in dados["pacientes"] if p.get("ano") == ano_sel and p.get("rodizio") == rod_sel and p.get("subrodizio") == sub_sel]
    if filtrados:
        mapa_p = {f"{p['identificacao']} ({p['id'][-4:]})": p for p in filtrados}
        paciente = mapa_p[st.selectbox("Paciente", list(mapa_p.keys()))]

        t1, t2, t3, t4, t5 = st.tabs([
            "1. Exames laboratoriais", "2. Curvas evolutivas", "3. Prescrição & análise",
            "4. Admissão, evoluções & SOAP", "5. Fotos",
        ])

        with t1:
            c_pdf, c_add = st.columns([2, 1])
            with c_pdf:
                pdf_lab = st.file_uploader("Importar exames de PDF", type=["pdf"], key=f"pdf_{paciente['id']}")
                if pdf_lab and st.button("Processar PDF", key=f"bpdf_{paciente['id']}"):
                    with st.spinner("Extraindo..."):
                        st.session_state[f"draft_{paciente['id']}"] = extrair_exames_pdf(pdf_lab)
                draft = st.session_state.get(f"draft_{paciente['id']}")
                if draft:
                    df_ed = st.data_editor(pd.DataFrame(draft), num_rows="dynamic", use_container_width=True, key=f"ed_{paciente['id']}")
                    if st.button("Salvar exames do PDF", key=f"spdf_{paciente['id']}"):
                        n = adicionar_exames_dedup(paciente, df_ed.to_dict("records"))
                        salvar_dados(dados); st.session_state.pop(f"draft_{paciente['id']}", None)
                        st.success(f"{n} registro(s) salvo(s)."); st.rerun()
            with c_add:
                with st.popover("+ Novo parâmetro"):
                    cat_a = st.selectbox("Categoria", list(CATEGORIAS_EXAMES_LAB.keys()))
                    pn = st.text_input("Parâmetro"); un = st.text_input("Unidade")
                    r0 = st.number_input("Ref mín", value=0.0, format="%.2f"); r1 = st.number_input("Ref máx", value=0.0, format="%.2f")
                    if st.button("Adicionar") and pn.strip():
                        paciente.setdefault("exames_custom_cat", {}).setdefault(cat_a, []).append([pn.strip(), un.strip(), r0 or None, r1 or None])
                        salvar_dados(dados); st.rerun()

            cats = list(CATEGORIAS_EXAMES_LAB.keys())
            regs = paciente.get("exames_registros", [])
            for i in range(0, len(cats), 5):
                cols = st.columns(5)
                for j, cat in enumerate(cats[i:i+5]):
                    qtd = sum(1 for r in regs if r.get("categoria") == cat)
                    pend = sum(1 for r in regs if r.get("categoria") == cat and (not r.get("revisado", True) or r.get("alerta")))
                    with cols[j]:
                        st.markdown(f'<div class="lab-card"><strong>{html.escape(cat)}</strong><br><small>{qtd} reg.{f" · {pend} conferir" if pend else ""}</small></div>', unsafe_allow_html=True)
                        if st.button("Abrir", key=f"o_{paciente['id']}_{cat}", use_container_width=True):
                            st.session_state[f"cat_{paciente['id']}"] = cat

            cat_ab = st.session_state.get(f"cat_{paciente['id']}", "Hemograma")
            with st.expander(f"Lançamento — {cat_ab}", expanded=True):
                cat_list = catalogo_cat(paciente, cat_ab)
                l1, l2, l3, l4 = st.columns([2, 1.4, 1.6, 1.4])
                param_s = l1.selectbox("Parâmetro", [x[0] for x in cat_list] or ["Livre"], key=f"ps_{paciente['id']}_{cat_ab}")
                meta = next((x for x in cat_list if x[0] == param_s), (param_s, "", None, None))
                am_s = l2.selectbox("Amostra", ["", "arterial", "venosa"], key=f"am_{paciente['id']}_{cat_ab}") if cat_ab == "Gasometria" else ""
                dt_s = l3.text_input("Data/hora", value=datetime.now().strftime("%d/%m/%Y %H:%M"), key=f"dt_{paciente['id']}_{cat_ab}")
                val_n = l4.number_input(f"Valor ({meta[1]})", value=0.0, format="%.4f", key=f"vl_{paciente['id']}_{cat_ab}")
                if st.button("Registrar", key=f"rg_{paciente['id']}_{cat_ab}"):
                    ins = adicionar_exames_dedup(paciente, [{
                        "categoria": cat_ab, "amostra": am_s, "parametro": param_s, "valor": val_n,
                        "unidade": meta[1], "ref_min": meta[2], "ref_max": meta[3], "coletado_em": dt_s, "revisado": True,
                    }])
                    salvar_dados(dados); st.success("Salvo." if ins else "Duplicado."); st.rerun()

            if regs:
                st.dataframe(pd.DataFrame(regs)[["coletado_em", "categoria", "amostra", "parametro", "valor", "unidade", "ref_min", "ref_max", "revisado", "alerta"]], use_container_width=True, hide_index=True)

        with t2:
            regs = paciente.get("exames_registros", [])
            if not regs:
                st.info("Sem exames com data.")
            else:
                df = pd.DataFrame(regs)
                df["_dt"] = df["coletado_em"].apply(parse_dt)
                df = df.dropna(subset=["_dt", "valor"]).sort_values("_dt")
                opts = sorted(df["parametro"].unique().tolist())
                sel = st.multiselect("Parâmetros", opts, default=opts[:4])
                for pm in sel:
                    sub = df[df["parametro"] == pm].sort_values("_dt")
                    tend, nota = classificar_tendencia(pm, sub)
                    ult = sub.iloc[-1]
                    r0, r1 = ult.get("ref_min"), ult.get("ref_max")
                    fora = (pd.notna(r0) and ult["valor"] < float(r0)) or (pd.notna(r1) and ult["valor"] > float(r1))
                    st.markdown(f"**{pm}{' ⚠' if fora else ''}** — `{ult['valor']} {ult.get('unidade','')}` | Tendência: `{tend}`")
                    st.caption(nota)
                    st.line_chart(sub.set_index("_dt")[["valor"]], height=180)

        with t3:
            _, bcol = st.columns([3, 1])
            if bcol.button("Expandir" if paciente.get("prescricao_recolhida") else "Minimizar", use_container_width=True):
                paciente["prescricao_recolhida"] = not paciente.get("prescricao_recolhida", False)
                salvar_dados(dados); st.rerun()
            if paciente.get("prescricao_recolhida"):
                tot = sum(len(paciente.get(k, [])) for k, _ in CATEGORIAS_PRESCRICAO_PADRAO)
                st.markdown(f'<div class="presc-box"><strong>Prescrição recolhida</strong> — {tot} item(ns).</div>', unsafe_allow_html=True)
            else:
                with st.container(border=True):
                    for k, tit in CATEGORIAS_PRESCRICAO_PADRAO:
                        txt = st.text_area(tit, value="\n".join(paciente.get(k, [])), height=68, key=f"pr_{paciente['id']}_{k}")
                        paciente[k] = [x.strip() for x in txt.splitlines() if x.strip()]
                    if st.button("Salvar prescrição"):
                        salvar_dados(dados); st.success("Salvo.")
            if st.button("Gerar análise integrada", type="primary"):
                with st.spinner("Analisando..."):
                    if gerar_analise_prescricao(paciente, dados):
                        salvar_dados(dados); st.rerun()
            a1, a2, a3 = st.tabs(["Nível 1 — Integrada", "Nível 2 — Farmacológica", "Revisão crítica"])
            a1.markdown(paciente.get("analise_prescricao_integrada") or "*Ainda não gerada.*")
            a2.markdown(paciente.get("analise_prescricao_farmaco") or "*Ainda não gerada.*")
            a3.markdown(paciente.get("revisao_critica_prescricao") or "*Ainda não gerada.*")

        with t4:
            c1, c2 = st.columns(2)
            if c1.button("Gerar resumo do caso", use_container_width=True):
                if gerar_resumo_caso(paciente): salvar_dados(dados); st.rerun()
            if c2.button("Gerar SOAP", use_container_width=True):
                if gerar_soap(paciente, dados): salvar_dados(dados); st.rerun()
            paciente["admissao"] = st.text_area("Admissão / Anamnese", value=paciente.get("admissao", ""), height=160)
            nova_e = st.text_area("Nova evolução", height=90)
            if st.button("Registrar evolução") and nova_e.strip():
                paciente.setdefault("evolucoes_lista", []).append({"id": f"e_{int(time.time()*1000)}", "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M"), "texto": nova_e.strip()})
                sync_evolucoes(paciente); salvar_dados(dados); st.rerun()
            if st.button("Salvar admissão"):
                salvar_dados(dados); st.success("Salvo.")
            if paciente.get("sintese_caso"):
                st.subheader("Síntese do caso"); st.markdown(paciente["sintese_caso"])
            if paciente.get("interpretacao_caso"):
                st.subheader("Interpretação"); st.markdown(paciente["interpretacao_caso"])
            if paciente.get("resumo_soap"):
                st.subheader("SOAP"); st.markdown(paciente["resumo_soap"])
            if paciente.get("evolucao_livre"):
                st.subheader("Evoluções"); st.text(paciente["evolucao_livre"])

        with t5:
            ups = st.file_uploader("Fotos", type=["png", "jpg", "jpeg"], accept_multiple_files=True, key=f"f_{paciente['id']}")
            if ups and st.button("Enviar fotos", key=f"sf_{paciente['id']}"):
                for f in ups:
                    c = upload_foto(f, paciente["id"])
                    if c: paciente.setdefault("fotos", []).append(c)
                salvar_dados(dados); st.rerun()
            for c in paciente.get("fotos", []):
                u = url_foto(c)
                if u: st.image(u, use_container_width=True)

elif secao == "Caderno de Erros":
    st.header("Caderno de Erros")
    with st.expander("+ Nova questão"):
        en = st.text_area("Enunciado"); gb = st.text_input("Gabarito"); rv = st.text_area("Revisão")
        if st.button("Salvar") and en.strip():
            dados["caderno_erros"].append({"id": f"q_{int(time.time()*1000)}", "enunciado": en.strip(), "gabarito": gb.strip(), "revisao": rv.strip(), "usar_refs_gerais": True, "flashcard": ""})
            salvar_dados(dados); st.rerun()
    for i, q in enumerate(dados["caderno_erros"]):
        with st.expander(f"Questão {i+1}: {q.get('enunciado','')[:70]}"):
            st.write(q.get("enunciado", ""))
            if st.button("Gerar flashcard", key=f"fc_{q['id']}"):
                q["flashcard"] = chamar_gemini(f"Flashcard clínico: {q.get('enunciado','')} | Gabarito: {q.get('gabarito','')} | Revisão: {q.get('revisao','')}") or ""
                salvar_dados(dados); st.rerun()
            if q.get("flashcard"):
                st.markdown(f'<div class="fc-box">{flashcard_html(q["flashcard"])}</div>', unsafe_allow_html=True)

elif secao == "Provas":
    st.header("Provas")
    with st.expander("+ Registrar prova"):
        tp = st.text_input("Título"); dp = st.date_input("Data", value=date.today()); np = st.text_input("Nota")
        if st.button("Salvar prova") and tp.strip():
            dados["registro_provas"].append({"titulo": tp.strip(), "data": dp.strftime("%d/%m/%Y"), "nota": np.strip()})
            salvar_dados(dados); st.rerun()
    if dados["registro_provas"]:
        st.dataframe(pd.DataFrame(dados["registro_provas"]), use_container_width=True, hide_index=True)

elif secao == "Referências & PDFs":
    st.header("Referências & PDFs")
    pdf_r = st.file_uploader("PDF", type=["pdf"])
    if pdf_r and st.button("Extrair"):
        txt = "\n\n".join((p.extract_text() or "").strip() for p in PdfReader(pdf_r).pages[:120])[:80000]
        dados["referencias_texto"] = ((dados.get("referencias_texto") or "") + f"\n\n[{pdf_r.name}]\n{txt}").strip()
        salvar_dados(dados); st.success("Adicionado.")
    dados["referencias_texto"] = st.text_area("Referências", value=dados.get("referencias_texto", ""), height=260)
    if st.button("Salvar referências"):
        salvar_dados(dados); st.success("Salvo.")

elif secao == "Rodízios":
    st.header("Rodízios")
    ns = st.text_input(f"Novo sub-rodízio ({ano_sel} / {rod_sel})")
    if st.button("Adicionar") and ns.strip():
        dados["estrutura_subrodizios"].setdefault(ano_sel, {}).setdefault(rod_sel, []).append(ns.strip())
        salvar_dados(dados); st.rerun()
    st.json(dados["estrutura_subrodizios"])
