import html
import json
import re
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico", layout="wide")

MODELOS_GEMINI = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]
# Para texto, o modelo "lite" vem primeiro por ser o mais rápido
MODELOS_RAPIDOS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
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

# Subdivisões do hemograma na tela (os dados continuam salvos como "Hemograma")
SUBGRUPOS_HEMOGRAMA = {
    "Eritrograma": ["Hemácias", "Hemoglobina", "Hematócrito", "VCM", "HCM", "CHCM", "RDW"],
    "Leucograma": ["Leucócitos totais", "Neutrófilos", "Bastões", "Segmentados", "Linfócitos", "Monócitos", "Eosinófilos", "Basófilos"],
    "Plaquetograma": ["Plaquetas", "VPM"],
    "Coagulograma": ["TP", "INR", "TTPa", "Fibrinogênio"],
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
    .stApp { background: #F6F4EF !important; }
    .stApp .stMarkdown, .stApp p, .stApp li, .stApp label, .stApp button { font-family: "Newsreader", Georgia, serif !important; color: #1F1E1C; }
    [data-testid="stSidebar"] { background: #E4DFD4 !important; }
    .fc-box { background: #FCFBF8; border: 1px solid #C8C0B0; border-left: 4px solid #3B3731; border-radius: 8px; padding: 0.75rem 1rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("Caderno Clínico")
    senha = st.text_input("Senha", type="password")
    if st.button("Entrar"):
        if senha == str(st.secrets.get("SENHA_ACESSO", "30150553")):
            st.session_state.autenticado = True
            st.rerun()
        st.error("Senha incorreta.")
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
    except Exception as e:
        if "cache_dados" in st.session_state:
            st.warning(f"Supabase indisponível, mostrando a última cópia: {e}")
            return st.session_state["cache_dados"]
        # Sem os dados reais, parar: salvar agora apagaria tudo o que está no banco.
        st.error(f"Não foi possível carregar seus dados. Recarregue a página. Detalhe: {e}")
        st.stop()
    salvo = resp.data[0].get("dados") if resp.data else None
    d = normalizar_dados(salvo or {})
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


def config_gemini(modelo, em_json):
    opcoes = {}
    if em_json:
        opcoes["response_mime_type"] = "application/json"
    if modelo.startswith("gemini-3"):  # menos tempo "pensando" antes de responder
        opcoes["thinking_config"] = types.ThinkingConfig(thinking_level="low")
    return types.GenerateContentConfig(**opcoes)


def chamar_gemini(prompt, extra=None, em_json=False, modelos=None):
    conteudo = [prompt] + (extra or [])
    ultimo = None
    for modelo in modelos or MODELOS_RAPIDOS:
        for t in range(2):
            try:
                r = client.models.generate_content(model=modelo, contents=conteudo, config=config_gemini(modelo, em_json))
                if r and r.text:
                    return r.text.strip()
                break
            except Exception as e:
                ultimo = e
                if any(k in str(e) for k in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    time.sleep(1.5 * (t + 1))
                    continue
                break
    st.error(f"Gemini não respondeu: {ultimo}")
    return None


def escrever_gemini(prompt):
    """Mostra o texto na tela à medida que chega. Devolve o texto completo ou None."""
    ultimo = None
    area = st.empty()
    for modelo in MODELOS_RAPIDOS:
        texto = ""
        try:
            for parte in client.models.generate_content_stream(model=modelo, contents=[prompt], config=config_gemini(modelo, False)):
                texto += parte.text or ""
                area.markdown(texto)
            if texto.strip():
                return texto.strip()
        except Exception as e:
            ultimo = e
    area.empty()
    st.error(f"Gemini não respondeu: {ultimo}")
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
    nomes = "; ".join(f"{c}: {', '.join(x[0] for x in l)}" for c, l in CATEGORIAS_EXAMES_LAB.items() if l)
    prompt += (
        f"\nUse exatamente estes nomes de categoria e parâmetro quando o exame corresponder: {nomes}."
        "\nData no formato DD/MM/AAAA HH:MM. Se não houver data, deixe vazio. Gasometria: amostra = arterial ou venosa."
    )
    extra = [f"TEXTO:\n{txt[:35000]}"] if len(txt) >= 120 else [types.Part.from_bytes(data=raw, mime_type="application/pdf")]
    parsed = extrair_json(chamar_gemini(prompt, extra, em_json=True, modelos=MODELOS_GEMINI))
    return parsed.get("itens", []) if isinstance(parsed, dict) and isinstance(parsed.get("itens"), list) else []


def classificar_tendencia(valores, ref_min=None, ref_max=None):
    """Variações menores que 10% da faixa de referência (ou 8% da média) contam como estáveis."""
    if len(valores) < 2:
        return "1 coleta"
    if pd.notna(ref_min) and pd.notna(ref_max) and float(ref_max) > float(ref_min):
        limiar = 0.10 * (float(ref_max) - float(ref_min))
    else:
        limiar = 0.08 * abs(sum(valores) / len(valores))
    difs = [b - a for a, b in zip(valores, valores[1:])]
    subiu = any(d > limiar for d in difs)
    desceu = any(d < -limiar for d in difs)
    if subiu and desceu:
        return "↕ Oscilando"
    total = valores[-1] - valores[0]
    if total > limiar:
        return "↑ Subindo"
    if total < -limiar:
        return "↓ Descendo"
    return "→ Estável"


def serie_exames(p):
    """Registros com data válida, na ordem do catálogo (hemograma, renal, hepática...)."""
    df = pd.DataFrame(p.get("exames_registros", []))
    if df.empty:
        return df
    for col in ("amostra", "categoria", "unidade", "ref_min", "ref_max"):
        if col not in df:
            df[col] = None
    df["_dt"] = df["coletado_em"].apply(parse_dt)
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")
    df = df.dropna(subset=["_dt", "valor"])
    if df.empty:
        return df
    ordem = {}
    for i, cat in enumerate(CATEGORIAS_EXAMES_LAB):
        for j, item in enumerate(catalogo_cat(p, cat)):
            ordem[(cat, item[0])] = i * 1000 + j
    df["exame"] = [f"{r.parametro} ({r.amostra})" if r.amostra else r.parametro for r in df.itertuples()]
    df["_ordem"] = [ordem.get((r.categoria, r.parametro), 10**6) for r in df.itertuples()]
    return df.sort_values(["_ordem", "exame", "_dt"])


def quadro_evolutivo(df):
    """Uma linha por exame, uma coluna por data de coleta, com tendência."""
    datas = sorted(df["_dt"].unique())
    linhas = []
    for nome, s in df.groupby("exame", sort=False):
        ult = s.iloc[-1]
        r0, r1 = pd.to_numeric(ult["ref_min"], errors="coerce"), pd.to_numeric(ult["ref_max"], errors="coerce")
        alterado = (pd.notna(r0) and ult["valor"] < r0) or (pd.notna(r1) and ult["valor"] > r1)
        linha = {
            "Exame": nome, "Unidade": ult["unidade"] or "",
            "Tendência": classificar_tendencia(s["valor"].tolist(), r0, r1),
            "Último": "alterado" if alterado else ("na faixa" if pd.notna(r0) or pd.notna(r1) else ""),
        }
        por_data = dict(zip(s["_dt"], s["valor"]))
        for d in datas:
            d = pd.Timestamp(d)
            v = por_data.get(d)
            linha[d.strftime("%d/%m/%y %H:%M").replace(" 00:00", "")] = "" if v is None else f"{v:g}"
        linhas.append(linha)
    return pd.DataFrame(linhas)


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


def carregar_fontes():
    """Os PDFs ficam numa linha separada do banco e são lidos uma vez por sessão, para não pesar o app."""
    if "fontes" not in st.session_state:
        try:
            resp = supabase.table("caderno_estado").select("dados").eq("id", "fontes").execute()
        except Exception as e:
            st.warning(f"Não foi possível carregar as fontes: {e}")
            return None
        salvo = resp.data[0].get("dados") if resp.data else None
        st.session_state["fontes"] = (salvo or {}).get("lista", [])
    return st.session_state["fontes"]


def salvar_fontes(lista):
    try:
        supabase.table("caderno_estado").upsert({
            "id": "fontes", "dados": {"lista": lista}, "atualizado_em": datetime.utcnow().isoformat()
        }).execute()
    except Exception as e:
        st.error(f"Erro ao salvar a fonte: {e}")
        return False
    st.session_state["fontes"] = lista
    return True


def paginas_pdf(arquivo):
    paginas = []
    for i, pg in enumerate(PdfReader(arquivo).pages):
        t = (pg.extract_text() or "").strip()
        if t:
            paginas.append([i + 1, t])
    return paginas


def trechos_relevantes(fontes, consulta, limite=9000):
    """Escolhe os trechos dos PDFs que mais citam os termos da prescrição e do caso."""
    termos = {t for t in re.findall(r"[a-zà-ú]{6,}", consulta.lower())}
    achados = []
    for f in fontes:
        for pagina, texto in f["paginas"]:
            for i in range(0, len(texto), 1200):
                trecho = texto[i:i + 1500]
                baixo = trecho.lower()
                nota = sum(1 for t in termos if t in baixo)
                if nota:
                    achados.append((nota, f"[{f['nome']}, p. {pagina}] {trecho}"))
    achados.sort(key=lambda x: x[0], reverse=True)
    saida, total = [], 0
    for _, trecho in achados:
        if total + len(trecho) > limite:
            break
        saida.append(trecho)
        total += len(trecho)
    return "\n\n".join(saida)


def painel_fontes():
    fontes = carregar_fontes()
    if fontes is None:
        return
    with st.expander(f"Fontes em PDF usadas nas análises ({len(fontes)})"):
        n = st.session_state.get("n_upload_fontes", 0)
        arqs = st.file_uploader("Adicionar PDFs (diretrizes, protocolos, bulas)", type=["pdf"],
                                accept_multiple_files=True, key=f"up_fontes_{n}")
        if arqs and st.button("Adicionar como fonte"):
            novas, sem_texto = list(fontes), []
            with st.spinner("Lendo PDFs..."):
                for a in arqs:
                    paginas, total = [], 0
                    for num, texto in paginas_pdf(a):
                        if total >= 300000:
                            st.session_state["aviso_fontes"] = f"{a.name} é muito longo: só as páginas até {num - 1} foram guardadas."
                            break
                        paginas.append([num, texto])
                        total += len(texto)
                    if paginas:
                        novas = [f for f in novas if f["nome"] != a.name] + [{"nome": a.name, "paginas": paginas}]
                    else:
                        sem_texto.append(a.name)
            if salvar_fontes(novas):
                if sem_texto:
                    st.session_state["aviso_fontes"] = f"Sem texto legível (PDF escaneado): {', '.join(sem_texto)}"
                st.session_state["n_upload_fontes"] = n + 1
                st.rerun()
        if "aviso_fontes" in st.session_state:
            st.warning(st.session_state.pop("aviso_fontes"))
        for i, f in enumerate(fontes):
            c1, c2 = st.columns([4, 1])
            c1.write(f["nome"])
            if c2.button("Remover", key=f"rmf_{i}"):
                if salvar_fontes([x for x in fontes if x is not f]):
                    st.rerun()


def extrair_prescricao_pdf(arquivo):
    raw = arquivo.getvalue()
    txt = "\n".join(t for _, t in paginas_pdf(arquivo))
    chaves = "; ".join(f'"{k}" = {t}' for k, t in CATEGORIAS_PRESCRICAO_PADRAO)
    prompt = (
        "Transcreva os itens desta prescrição, sem resumir, corrigir nem inventar. Mantenha dose, via, frequência e observações. "
        "Um item por texto da lista. Não inclua nome, registro nem outros dados de identificação do paciente. "
        f"Responda em JSON com estas chaves, cada uma sendo uma lista de textos: {chaves}."
    )
    extra = [f"TEXTO:\n{txt[:35000]}"] if len(txt) >= 120 else [types.Part.from_bytes(data=raw, mime_type="application/pdf")]
    lido = extrair_json(chamar_gemini(prompt, extra, em_json=True, modelos=MODELOS_GEMINI))
    if not isinstance(lido, dict):
        return None
    itens = {k: [str(x).strip() for x in lido.get(k) or [] if str(x).strip()] for k, _ in CATEGORIAS_PRESCRICAO_PADRAO}
    return itens if any(itens.values()) else None


def importar_prescricao(p, dados):
    pid = p["id"]
    chave = f"rx_{pid}"
    with st.expander("Importar prescrição de um PDF", expanded=chave in st.session_state):
        n = st.session_state.get(f"n_{chave}", 0)
        arq = st.file_uploader("PDF da prescrição", type=["pdf"], key=f"up_{chave}_{n}", label_visibility="collapsed")
        if arq and st.button("Ler PDF", key=f"ler_{chave}"):
            with st.spinner("Lendo a prescrição..."):
                lido = extrair_prescricao_pdf(arq)
            if lido:
                st.session_state[chave] = lido
                for k, _ in CATEGORIAS_PRESCRICAO_PADRAO:
                    st.session_state[f"{chave}_{k}"] = "\n".join(lido[k])
            else:
                st.warning("Não consegui reconhecer itens neste PDF.")
        if chave not in st.session_state:
            return
        st.caption("Confira cada item com o original antes de salvar.")
        textos = {k: st.text_area(tit, key=f"{chave}_{k}") for k, tit in CATEGORIAS_PRESCRICAO_PADRAO}
        modo = "Substituir a atual"
        if texto_prescricao(p):
            modo = st.radio("Como salvar", ["Substituir a atual", "Acrescentar à atual"], horizontal=True, key=f"modo_{chave}")
        c1, c2 = st.columns(2)
        salvar = c1.button("Salvar prescrição importada", type="primary", key=f"ok_{chave}")
        descartar = c2.button("Descartar", key=f"no_{chave}")
        if salvar:
            for k, txt in textos.items():
                novos = [x.strip() for x in txt.splitlines() if x.strip()]
                p[k] = p.get(k, []) + novos if modo.startswith("Acrescentar") else novos
            # A análise antiga não vale para a prescrição nova
            for c, _, _ in MODELOS_ANALISE.values():
                p[c] = ""
        if (salvar and salvar_dados(dados)) or descartar:
            st.session_state.pop(chave)
            st.session_state[f"n_{chave}"] = n + 1
            st.rerun()


REGRAS_IA = (
    "Escreva em português do Brasil, em markdown, sem emojis e sem frases de introdução. "
    "Use apenas os dados fornecidos; o que não foi informado deve ser dito como não informado. "
    "Não invente referências. Só cite uma fonte, no formato (nome do PDF, p. X), quando a afirmação estiver "
    "nos trechos fornecidos. Explicite incertezas."
)

MODELOS_ANALISE = {
    "integrada": ("analise_prescricao_integrada", "Interpretação", """
Interprete a prescrição de forma didática, para a estudante ler e explicar a si mesma.
Frases curtas, palavras simples, explicando cada termo difícil. Entre 400 e 600 palavras.
Formato:
### A história em uma frase
### Conferir antes (no máximo 4 tópicos: só contradições, doses e riscos importantes)
### 1. Título do problema em forma de pergunta
**O problema:** uma ou duas frases sobre o mecanismo.
- **Item**: por que está aqui (uma linha; acrescente o cuidado principal só se for relevante).
Use no máximo 5 blocos numerados e junte itens parecidos, sem omitir nenhum.
### Para explicar em 1 minuto (um parágrafo curto ligando os blocos)"""),
    "farmaco": ("analise_prescricao_farmaco", "Farmacologia", """
Farmacologia didática e direta. Agrupe por objetivo com títulos "###". Para cada fármaco, no máximo três linhas:
- **Nome** (classe): como age, em palavras simples. Para que serve aqui. **Cuidado:** o principal.
Não omita fármacos; ignore cuidados não medicamentosos."""),
    "critica": ("revisao_critica_prescricao", "Revisão crítica", """
Revisão crítica curta, com no máximo 8 achados, do mais grave ao menos grave, em três títulos:
"### Problema identificado", "### Possível problema" e "### Ponto de atenção".
Cada achado em até duas linhas: o item, o motivo e o que conferir."""),
}


def gerar_analise(p, dados, tipo):
    chave, _, instrucao = MODELOS_ANALISE[tipo]
    fontes = ""
    if dados.get("usar_fontes_sistema"):
        fontes = FONTES_DO_SISTEMA + "\n" + dados.get("referencias_texto", "")[:4000]
    consulta = texto_prescricao(p) + " " + p.get("admissao", "")[:2000]
    fontes += "\n\nTRECHOS DOS PDFs:\n" + (trechos_relevantes(carregar_fontes() or [], consulta) or "nenhum")
    res = escrever_gemini(
        f"{instrucao}\n\n{REGRAS_IA}\n\nAdmissão: {p.get('admissao','')[:6000]}\n"
        f"Evoluções: {p.get('evolucao_livre','')[-8000:]}\n"
        f"Prescrição:\n{texto_prescricao(p)}\nExames:\n{texto_exames_ia(p)}\nFontes:\n{fontes}"
    )
    if res:
        p[chave] = res
    return bool(res)


def gerar_resumo_caso(p):
    base = f"Admissão: {p.get('admissao','')}\nEvoluções: {p.get('evolucao_livre','')}\nExames:\n{texto_exames_ia(p)}\nPrescrição:\n{texto_prescricao(p)}"
    comum = (
        f"{REGRAS_IA} Não use mnemônicos, diagramas em texto, setas soltas, tabelas nem nome do paciente. "
        "Não repita a admissão. Quando as evoluções divergirem, vale a mais recente pela data escrita no texto. "
        "Não troque dose terapêutica por profilática: aponte a divergência."
    )
    sintese = chamar_gemini(
        f"Faça a síntese do caso em no máximo 150 palavras: quem é, queixa e tempo, achados decisivos, "
        f"hipótese principal, problemas ativos e situação atual. {comum}\n\n{base}"
    )
    if not sintese:
        return False
    interpretacao = chamar_gemini(
        f"Interprete o caso em no máximo 350 palavras, com os títulos '### Raciocínio' (como os problemas se ligam), "
        f"'### Exames que sustentam' (com a tendência) e '### Pendências e riscos'. Não repita a síntese. {comum}\n\n{base}"
    )
    if not interpretacao:
        return False
    p["sintese_caso"], p["interpretacao_caso"] = sintese, interpretacao
    return True


def gerar_soap(p):
    res = chamar_gemini(
        f"Resumo SOAP conciso, com S, O, A e P em títulos separados. {REGRAS_IA}\nAdmissão: {p.get('admissao','')}\n"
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


# ---------------------------------------------------------------- Telas do paciente

def tela_admissao(p, dados):
    pid = p["id"]
    with st.form(f"adm_{pid}"):
        txt = st.text_area("Admissão / Anamnese", value=p.get("admissao", ""), height=380)
        if st.form_submit_button("Salvar admissão"):
            p["admissao"] = txt.strip()
            if salvar_dados(dados):
                st.success("Admissão salva.")

    vazio = not p.get("admissao", "").strip()
    if st.button("Gerar síntese e interpretação do caso", key=f"sint_{pid}", disabled=vazio):
        with st.spinner("Gerando..."):
            if gerar_resumo_caso(p):
                salvar_dados(dados); st.rerun()
    for chave, titulo in (("sintese_caso", "Síntese do caso"), ("interpretacao_caso", "Interpretação do caso")):
        if p.get(chave):
            with st.expander(titulo, expanded=False):
                st.markdown(p[chave])


def data_no_texto(texto):
    """Data escrita no cabeçalho da evolução, ex.: EVOLUÇÃO - 04/12/26."""
    linha = next((l for l in (texto or "").splitlines() if l.strip()), "")
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?!\d)", linha)
    if not m:
        return None
    d, mes, ano = (int(x) for x in m.groups())
    try:
        return datetime(ano + 2000 if ano < 100 else ano, mes, d)
    except ValueError:
        return None


def data_evolucao(e):
    return data_no_texto(e.get("texto")) or parse_dt(e.get("data_hora")) or datetime.min


def tela_evolucoes(p, dados):
    pid = p["id"]
    with st.form(f"nova_evo_{pid}", clear_on_submit=True):
        c1, c2 = st.columns(2)
        dia = c1.date_input("Data", value=datetime.now(ZoneInfo("America/Bahia")).date(), format="DD/MM/YYYY")
        hora = c2.time_input("Hora", value=None)
        txt = st.text_area("Nova evolução (se o título tiver data, ela é usada)", height=140)
        if st.form_submit_button("Registrar evolução") and txt.strip():
            quando = dia.strftime("%d/%m/%Y") + (hora.strftime(" %H:%M") if hora else "")
            escrita = data_no_texto(txt)
            if escrita:
                quando = escrita.strftime("%d/%m/%Y")
            p["evolucoes_lista"].append({"id": f"e_{int(time.time()*1000)}", "data_hora": quando, "texto": txt.strip()})
            sync_evolucoes(p); salvar_dados(dados); st.rerun()

    ordenadas = sorted(p["evolucoes_lista"], key=data_evolucao, reverse=True)
    for i, e in enumerate(ordenadas):
        dt = data_evolucao(e)
        titulo = dt.strftime("%d/%m/%Y") if dt != datetime.min else e.get("data_hora", "Registro")
        with st.expander(f"Evolução de {titulo}", expanded=False):
            novo = st.text_area("Texto", value=e.get("texto", ""), height=160, key=f"ev_{pid}_{e['id']}", label_visibility="collapsed")
            c1, c2 = st.columns(2)
            if c1.button("Salvar alteração", key=f"evs_{pid}_{e['id']}"):
                e["texto"] = novo.strip()
                sync_evolucoes(p); salvar_dados(dados); st.rerun()
            if c2.checkbox("Quero excluir", key=f"evx_{pid}_{e['id']}") and c2.button("Excluir", key=f"evd_{pid}_{e['id']}"):
                p["evolucoes_lista"] = [x for x in p["evolucoes_lista"] if x is not e]
                p["evolucao_livre"] = ""
                sync_evolucoes(p); salvar_dados(dados); st.rerun()


def importar_pdf(p, dados):
    pid = p["id"]
    with st.expander("Extrair exames de um PDF", expanded=bool(st.session_state.get(f"draft_{pid}"))):
        arq = st.file_uploader("PDF", type=["pdf"], key=f"pdf_{pid}", label_visibility="collapsed")
        if arq and st.button("Processar PDF", key=f"bpdf_{pid}"):
            with st.spinner("Extraindo..."):
                itens = extrair_exames_pdf(arq)
            st.session_state[f"draft_{pid}"] = itens
            if not itens:
                st.warning("Nenhum exame foi reconhecido neste PDF.")
        if st.session_state.get(f"draft_{pid}"):
            st.caption("Confira valores e datas antes de salvar. Linhas sem data não são salvas.")
            df_ed = st.data_editor(pd.DataFrame(st.session_state[f"draft_{pid}"]), num_rows="dynamic", key=f"ed_{pid}")
            c1, c2 = st.columns(2)
            if c1.button("Salvar exames do PDF", key=f"spdf_{pid}"):
                itens = df_ed.to_dict("records")
                com_data = [x for x in itens if parse_dt(x.get("coletado_em"))]
                n = adicionar_exames_dedup(p, com_data)
                if salvar_dados(dados):
                    sem = [x for x in itens if not parse_dt(x.get("coletado_em"))]
                    if sem:
                        st.session_state[f"draft_{pid}"] = sem
                    else:
                        st.session_state.pop(f"draft_{pid}")
                    st.session_state["aviso"] = f"{n} exame(s) salvo(s). {len(sem)} sem data válida."
                    st.rerun()
            if c2.button("Descartar", key=f"xpdf_{pid}"):
                st.session_state.pop(f"draft_{pid}")
                st.rerun()


def lancar_exames(p, dados):
    pid = p["id"]
    st.markdown("**Digitar exames** (clique no grupo para abrir; clique de novo para fechar)")
    cat = st.pills("Grupo", list(CATEGORIAS_EXAMES_LAB), key=f"grupo_{pid}", label_visibility="collapsed")
    if not cat:
        return
    itens = catalogo_cat(p, cat)
    sub, amostra = "", ""
    if cat == "Hemograma":
        sub = st.pills("Parte", list(SUBGRUPOS_HEMOGRAMA), default="Eritrograma", key=f"sub_{pid}") or "Eritrograma"
        extras = {x[0] for x in p.get("exames_custom_cat", {}).get(cat, [])}
        itens = [x for x in itens if x[0] in SUBGRUPOS_HEMOGRAMA[sub] or x[0] in extras]
    if cat == "Gasometria":
        amostra = st.radio("Amostra", ["arterial", "venosa"], horizontal=True, key=f"am_{pid}")

    with st.container(border=True):
        if itens:
            with st.form(f"lab_{pid}_{cat}_{sub}_{amostra}", clear_on_submit=True):
                c1, c2 = st.columns(2)
                dia = c1.date_input("Data da coleta", value=datetime.now(ZoneInfo("America/Bahia")).date(), format="DD/MM/YYYY")
                hora = c2.time_input("Hora (opcional)", value=None)
                base = pd.DataFrame({
                    "Exame": [x[0] for x in itens],
                    "Valor": pd.Series([None] * len(itens), dtype="float"),
                    "Unidade": [x[1] for x in itens],
                    "Referência": [f"{x[2]:g} a {x[3]:g}" if x[2] is not None and x[3] is not None else "" for x in itens],
                })
                tab = st.data_editor(
                    base, hide_index=True, disabled=["Exame", "Unidade", "Referência"], height="content",
                    column_config={"Valor": st.column_config.NumberColumn("Valor", format="%g")},
                )
                if st.form_submit_button("Salvar exames preenchidos", type="primary"):
                    quando = dia.strftime("%d/%m/%Y") + (hora.strftime(" %H:%M") if hora else "")
                    novos = [
                        {"categoria": cat, "amostra": amostra, "parametro": it[0], "valor": v, "unidade": it[1],
                         "ref_min": it[2], "ref_max": it[3], "coletado_em": quando, "revisado": True}
                        for it, v in zip(itens, tab["Valor"]) if pd.notna(v)
                    ]
                    if not novos:
                        st.warning("Preencha ao menos um valor.")
                    else:
                        n = adicionar_exames_dedup(p, novos)
                        if salvar_dados(dados):
                            st.session_state["aviso"] = f"{n} exame(s) salvo(s), {len(novos) - n} já existiam."
                            st.rerun()
        with st.popover("Incluir exame que não está na lista"):
            with st.form(f"novo_param_{pid}", clear_on_submit=True):
                nome = st.text_input("Nome do exame")
                un = st.text_input("Unidade")
                r0 = st.number_input("Referência mínima", value=None)
                r1 = st.number_input("Referência máxima", value=None)
                if st.form_submit_button("Adicionar") and nome.strip():
                    p["exames_custom_cat"].setdefault(cat, []).append([nome.strip(), un.strip(), r0, r1])
                    salvar_dados(dados); st.rerun()


def tela_exames(p, dados):
    pid = p["id"]
    if "aviso" in st.session_state:
        st.success(st.session_state.pop("aviso"))
    importar_pdf(p, dados)
    lancar_exames(p, dados)

    st.divider()
    st.subheader("Evolução dos exames")
    df = serie_exames(p)
    if df.empty:
        st.info("Ainda não há exames com data.")
    else:
        quadro = quadro_evolutivo(df)
        st.dataframe(quadro, hide_index=True, height="content")
        st.caption("Os valores de referência são genéricos: confira com os do laboratório.")

        com_serie = [e for e, s in df.groupby("exame", sort=False) if len(s) > 1]
        sel = st.multiselect("Curvas", list(df["exame"].unique()), default=com_serie[:6], key=f"curvas_{pid}")
        cols = st.columns(3)
        for i, nome in enumerate(sel):
            s = df[df["exame"] == nome]
            tend = quadro.loc[quadro["Exame"] == nome, "Tendência"].iloc[0]
            with cols[i % 3], st.container(border=True):
                st.markdown(f"**{nome}**: {tend}")
                grafico = alt.Chart(s[["_dt", "valor"]]).mark_line(point=True).encode(
                    x=alt.X("_dt:T", title=None, axis=alt.Axis(format="%d/%m", tickCount=4)),
                    y=alt.Y("valor:Q", title=None, scale=alt.Scale(zero=False)),
                    tooltip=[alt.Tooltip("_dt:T", title="Coleta", format="%d/%m/%Y %H:%M"), alt.Tooltip("valor:Q", title="Valor")],
                ).properties(height=160)
                st.altair_chart(grafico)

    regs = p.get("exames_registros", [])
    if regs:
        with st.expander("Corrigir ou apagar lançamentos"):
            ed = st.data_editor(
                pd.DataFrame(regs), num_rows="dynamic", hide_index=True, key=f"corr_{pid}_{len(regs)}",
                column_order=["coletado_em", "categoria", "amostra", "parametro", "valor", "unidade", "revisado", "alerta"],
            )
            if st.button("Salvar correções", key=f"bcorr_{pid}"):
                novos = ed.astype(object).where(ed.notna(), None).to_dict("records")
                p["exames_registros"] = [r for r in novos if r.get("parametro") and r.get("valor") is not None]
                salvar_dados(dados); st.rerun()


def tela_prescricao(p, dados):
    pid = p["id"]
    importar_prescricao(p, dados)
    vazia = not texto_prescricao(p)
    editar = st.toggle("Editar prescrição", value=vazia, key=f"editar_{pid}")
    if editar:
        with st.form(f"presc_{pid}"):
            novos = {}
            for k, tit in CATEGORIAS_PRESCRICAO_PADRAO:
                linhas = p.get(k, [])
                novos[k] = st.text_area(tit, value="\n".join(linhas), height=max(80, 28 * len(linhas) + 40))
            if st.form_submit_button("Salvar prescrição", type="primary"):
                for k, txt in novos.items():
                    p[k] = [x.strip() for x in txt.splitlines() if x.strip()]
                if salvar_dados(dados):
                    st.success("Prescrição salva. Desligue 'Editar prescrição' para ver a versão final.")

    aberta = st.toggle("Mostrar prescrição final", value=True, key=f"ver_presc_{pid}")
    if aberta and not editar:
        with st.container(border=True, height=420):
            if vazia:
                st.caption("Prescrição vazia.")
            for k, tit in CATEGORIAS_PRESCRICAO_PADRAO:
                if p.get(k):
                    st.markdown(f"**{tit}**\n" + "\n".join(f"- {x}" for x in p[k]))

    st.divider()
    st.subheader("Análise")
    painel_fontes()
    mostrar = st.toggle("Mostrar análise", value=True, key=f"ver_an_{pid}")
    abas = st.tabs([v[1] for v in MODELOS_ANALISE.values()])
    for aba, (tipo, (chave, titulo, _)) in zip(abas, MODELOS_ANALISE.items()):
        with aba:
            if st.button(f"Gerar {titulo.lower()}", key=f"g_{tipo}_{pid}", disabled=vazia):
                with st.container(border=True, height=520):
                    with st.spinner("Analisando..."):
                        pronto = gerar_analise(p, dados, tipo)
                if pronto:
                    salvar_dados(dados); st.rerun()
            if mostrar and p.get(chave):
                with st.container(border=True, height=520):
                    st.markdown(p[chave])
    st.caption("Texto gerado por IA: confira doses e interações em bula ou protocolo.")


def tela_soap(p, dados):
    pid = p["id"]
    if st.button("Gerar SOAP", key=f"soap_{pid}"):
        with st.spinner("Gerando..."):
            if gerar_soap(p):
                salvar_dados(dados); st.rerun()
    if p.get("resumo_soap"):
        with st.container(border=True):
            st.markdown(p["resumo_soap"])


def tela_fotos(p, dados):
    pid = p["id"]
    with st.form(f"fotos_{pid}", clear_on_submit=True):
        ups = st.file_uploader("Fotos", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
        if st.form_submit_button("Enviar fotos") and ups:
            for f in ups:
                c = upload_foto(f, pid)
                if c:
                    p["fotos"].append(c)
            salvar_dados(dados); st.rerun()
    cols = st.columns(3)
    for i, c in enumerate(p.get("fotos", [])):
        u = url_foto(c)
        if u:
            cols[i % 3].image(u)


# ---------------------------------------------------------------- Navegação

dados = carregar_dados()
ano_sel = rod_sel = sub_sel = None
secao = st.session_state.get("secao")


def ir(destino):
    st.session_state["secao"] = destino


if secao is None:
    st.title("Caderno Clínico")
    st.markdown(
        "<style>.st-key-ir_pac button, .st-key-ir_err button { height: 170px; width: 100%; }"
        ".st-key-ir_pac button p, .st-key-ir_err button p { font-size: 1.7rem; }</style>",
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    c1.button("Registro de Pacientes", key="ir_pac", on_click=ir, args=("Pacientes",))
    c2.button("Caderno de Erros", key="ir_err", on_click=ir, args=("Caderno de Erros",))
    with st.expander("Outros"):
        for nome in ("Provas", "Referências & PDFs", "Rodízios"):
            st.button(nome, on_click=ir, args=(nome,))
    st.stop()

with st.sidebar:
    st.button("← Início", on_click=ir, args=(None,))
    if secao in ("Pacientes", "Rodízios"):
        est = dados["estrutura_subrodizios"]
        ano_sel = st.selectbox("Ano", list(est.keys()))
        rod_sel = st.selectbox("Rodízio", list(est.get(ano_sel, {}).keys()) or ["Geral"])
        sub_sel = st.selectbox("Sub-rodízio", est.get(ano_sel, {}).get(rod_sel, []) or ["Geral"])

if secao == "Pacientes":
    st.header("Pacientes")
    with st.expander("+ Novo paciente"):
        with st.form("novo_paciente", clear_on_submit=True):
            nome_n = st.text_input("Identificação (use iniciais)")
            if st.form_submit_button("Criar paciente") and nome_n.strip():
                dados["pacientes"].append(normalizar_paciente({
                    "id": f"p_{int(time.time()*1000)}", "ano": ano_sel, "rodizio": rod_sel,
                    "subrodizio": sub_sel, "identificacao": nome_n.strip(),
                }))
                salvar_dados(dados); st.rerun()

    mapa = {p["id"]: p for p in dados["pacientes"]
            if (p.get("ano"), p.get("rodizio"), p.get("subrodizio")) == (ano_sel, rod_sel, sub_sel)}
    if not mapa:
        st.info("Nenhum paciente neste sub-rodízio.")
    else:
        pid = st.selectbox("Paciente", list(mapa), format_func=lambda i: f"{mapa[i]['identificacao']} ({i[-4:]})")
        paciente = mapa[pid]
        telas = {
            "Admissão": tela_admissao, "Evoluções": tela_evolucoes, "Exames e curvas": tela_exames,
            "Prescrição": tela_prescricao, "SOAP": tela_soap, "Fotos": tela_fotos,
        }
        # Só a tela escolhida é desenhada, o que deixa o app mais leve.
        aba = st.segmented_control("Tela", list(telas), default="Admissão", key="tela_paciente", label_visibility="collapsed")
        telas[aba or "Admissão"](paciente, dados)

elif secao == "Caderno de Erros":
    st.header("Caderno de Erros")
    with st.expander("+ Nova questão"):
        with st.form("nova_questao", clear_on_submit=True):
            en = st.text_area("Enunciado"); gb = st.text_input("Gabarito"); rv = st.text_area("Revisão")
            if st.form_submit_button("Salvar") and en.strip():
                dados["caderno_erros"].append({"id": f"q_{int(time.time()*1000)}", "enunciado": en.strip(), "gabarito": gb.strip(), "revisao": rv.strip(), "usar_refs_gerais": True, "flashcard": ""})
                salvar_dados(dados); st.rerun()
    for i, q in enumerate(dados["caderno_erros"]):
        with st.expander(f"Questão {i+1}: {q.get('enunciado','')[:70]}"):
            st.write(q.get("enunciado", ""))
            if q.get("gabarito"):
                st.markdown(f"**Gabarito:** {q['gabarito']}")
            if q.get("revisao"):
                st.markdown(f"**Revisão:** {q['revisao']}")
            if st.button("Gerar flashcard", key=f"fc_{q['id']}"):
                res = chamar_gemini(f"Flashcard clínico curto. {REGRAS_IA}\n{q.get('enunciado','')} | Gabarito: {q.get('gabarito','')} | Revisão: {q.get('revisao','')}")
                if res:
                    q["flashcard"] = res
                    salvar_dados(dados); st.rerun()
            if q.get("flashcard"):
                st.markdown(f'<div class="fc-box">{flashcard_html(q["flashcard"])}</div>', unsafe_allow_html=True)

elif secao == "Provas":
    st.header("Provas")
    with st.expander("+ Registrar prova"):
        with st.form("nova_prova", clear_on_submit=True):
            titulo = st.text_input("Título"); dia = st.date_input("Data", value=datetime.now(ZoneInfo("America/Bahia")).date(), format="DD/MM/YYYY"); nota = st.text_input("Nota")
            if st.form_submit_button("Salvar prova") and titulo.strip():
                dados["registro_provas"].append({"titulo": titulo.strip(), "data": dia.strftime("%d/%m/%Y"), "nota": nota.strip()})
                salvar_dados(dados); st.rerun()
    if dados["registro_provas"]:
        st.dataframe(pd.DataFrame(dados["registro_provas"]), hide_index=True)

elif secao == "Referências & PDFs":
    st.header("Referências & PDFs")
    painel_fontes()
    usar = st.checkbox("Incluir diretrizes/RENAME nas análises", value=bool(dados.get("usar_fontes_sistema", True)))
    if usar != dados["usar_fontes_sistema"]:
        dados["usar_fontes_sistema"] = usar
        salvar_dados(dados)
    with st.form("refs"):
        refs = st.text_area("Anotações e referências em texto", value=dados.get("referencias_texto", ""), height=300)
        if st.form_submit_button("Salvar referências"):
            dados["referencias_texto"] = refs
            if salvar_dados(dados):
                st.success("Salvo.")

else:
    st.header("Rodízios")
    with st.form("novo_sub", clear_on_submit=True):
        novo = st.text_input(f"Novo sub-rodízio ({ano_sel} / {rod_sel})")
        if st.form_submit_button("Adicionar") and novo.strip():
            dados["estrutura_subrodizios"].setdefault(ano_sel, {}).setdefault(rod_sel, []).append(novo.strip())
            salvar_dados(dados); st.rerun()
    for ano, rodizios in dados["estrutura_subrodizios"].items():
        with st.expander(ano):
            for r, subs in rodizios.items():
                st.markdown(f"**{r}:** {', '.join(subs)}")
