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

FONTES_DO_SISTEMA = """
[FONTE DO SISTEMA — RENAME / SUS E BOAS PRÁTICAS]
- Conferir sempre apresentação, diluição, ajuste renal/hepático, alergias e PCDTs vigentes.
- Priorizar diretrizes de sociedades médicas, bulas oficiais e protocolos institucionais.
- Não afirmar doses, interações ou compatibilidades em Y sem considerar apresentação, via e contexto clínico.
""".strip()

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
    .flashcard-mini {
        background-color: #FCFBF8;
        border: 1px solid #C8C0B0;
        border-left: 4px solid #3B3731;
        border-radius: 8px;
        padding: 0.78rem 1rem;
        margin: 0.45rem 0 0.65rem 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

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

client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
supabase = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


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


def parse_dt(dt_str):
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(dt_str).strip(), fmt)
        except ValueError:
            continue
    return None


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
            "id": f"evo_{idx}_{int(time.time() * 1000)}",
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


def migrar_exames_legados(paciente):
    regs = paciente.setdefault("exames_registros", [])
    if regs:
        return
    for item in paciente.get("exames_serie") or []:
        if not isinstance(item, dict):
            continue
        try:
            val = float(str(item.get("valor", "")).replace(",", "."))
        except ValueError:
            continue
        regs.append({
            "id": f"leg_{int(time.time() * 1000)}_{len(regs)}",
            "categoria": item.get("categoria") or "Outros exames",
            "amostra": item.get("amostra") or "",
            "parametro": item.get("parametro") or "Exame",
            "valor": val,
            "unidade": item.get("unidade") or "",
            "ref_min": item.get("ref_min"),
            "ref_max": item.get("ref_max"),
            "coletado_em": item.get("data") or item.get("coletado_em") or "",
            "revisado": True,
            "alerta": "",
        })


def normalizar_paciente(p):
    p.setdefault("identificacao", "Paciente")
    p.setdefault("fotos", [])
    p.setdefault("exames_registros", [])
    p.setdefault("exames_custom_cat", {})
    p.setdefault("exames_gasometrias", "")
    p.setdefault("exames_laboratoriais", "")
    p.setdefault("exames_culturas", "")
    p.setdefault("exames", "")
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
    p["evolucoes_lista"] = migrar_evolucoes(p)
    sincronizar_texto_evolucoes(p)
    migrar_exames_legados(p)
    return p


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
        normalizar_paciente(p)
    return dados


def carregar_dados():
    try:
        resp = supabase.table("caderno_estado").select("dados").eq("id", "principal").execute()
        if resp.data and resp.data[0].get("dados"):
            dados = normalizar_dados(resp.data[0]["dados"])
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
    normalizar_dados(dados)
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


def obter_url_foto(caminho):
    if not caminho:
        return None
    cache = st.session_state.setdefault("cache_urls_fotos", {})
    agora = time.time()
    item = cache.get(caminho)
    if item and item.get("expira_em", 0) > agora:
        return item.get("url")
    try:
        signed = supabase.storage.from_(BUCKET_FOTOS).create_signed_url(caminho, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        if url:
            cache[caminho] = {"url": url, "expira_em": agora + 3300}
            return url
    except Exception:
        pass
    return item.get("url") if item else None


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
    if "pcr" in p_low or "procalcitonina" in p_low or "lactato" in p_low:
        nota = "Queda pode indicar redução inflamatória/perfusional; alta exige reavaliar foco ou choque." if rotulo == "Descendente" else "Elevação/oscilação requer correlação infecciosa ou hemodinâmica."
    elif "hemoglobina" in p_low or "plaquetas" in p_low:
        nota = "Queda numérica NÃO equivale a melhora: investigar sangramento, hemodiluição ou consumo." if rotulo == "Descendente" else "Elevação a correlacionar com transfusão ou recuperação medular."
    elif "creatinina" in p_low or "ureia" in p_low:
        nota = "Elevação sugere piora de função renal/perfusão; queda requer checar débito urinário e volemia." if rotulo == "Ascendente" else "Redução a interpretar junto com balanço hídrico."
    else:
        nota = f"Variação acumulada de {var_pct:+.1f}% entre 1ª e última coleta."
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
    textos = [f"[Pág {i + 1}]\n{(pag.extract_text() or '').strip()}" for i, pag in enumerate(leitor.pages) if (pag.extract_text() or "").strip()]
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
        partes.append(types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"))
        prompt += "\nDocumento possivelmente digitalizado: aplique leitura OCR cuidadosa e sinalize incertezas."

    parsed = extrair_json(chamar_gemini(prompt, partes_extra=partes))
    return parsed.get("itens", []) if isinstance(parsed, dict) and isinstance(parsed.get("itens"), list) else []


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
        ref = f" (ref {r.get('ref_min','?')}–{r.get('ref_max','?')})" if (r.get("ref_min") is not None or r.get("ref_max") is not None) else ""
        linhas.append(f"{r.get('coletado_em','')} | {r.get('categoria','')}{am} | {r.get('parametro')}: {r.get('valor')} {r.get('unidade','')}{ref}")
    return "\n".join(linhas)


def gerar_analise_prescricao_completa(paciente, dados):
    fontes = FONTES_DO_SISTEMA
    if dados.get("usar_fontes_sistema", True) and (dados.get("referencias_texto") or "").strip():
        fontes += "\n\n" + dados["referencias_texto"][:8000]
    prompt = f"""
    Você é um preceptor de clínica médica / UTI. Analise a prescrição abaixo com rigor científico, sem inventar dados ou diagnósticos não informados (se faltar diagnóstico, declare explicitamente como hipótese).
    Responda EXCLUSIVAMENTE em JSON válido com estas 3 chaves:
    {{
      "integrada": "Nível 1 — Interpretação clínica integrada por blocos fisiopatológicos.",
      "farmacologica": "Nível 2 — Interpretação farmacológica individual (1. Classe, 2. Mecanismo, 3. Local, 4. Objetivo, 5. Efeitos adversos, 6. Interações, 7. Monitorização, 8. Pontos de atenção).",
      "revisao_critica": "Revisão crítica classificando cada achado como 'Problema identificado', 'Possível problema' ou 'Ponto de atenção'."
    }}
    PACIENTE: {paciente.get('identificacao', '')}
    ADMISSÃO / EVOLUÇÕES: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
    PRESCRIÇÃO:
    {montar_prescricao_texto(paciente)}
    EXAMES:
    {resumo_laboratorial_para_ia(paciente)}
    FONTES:
    {fontes}
    """
    parsed = extrair_json(chamar_gemini(prompt))
    if not isinstance(parsed, dict):
        return False
    paciente["analise_prescricao_integrada"] = str(parsed.get("integrada") or "").strip()
    paciente["analise_prescricao_farmaco"] = str(parsed.get("farmacologica") or "").strip()
    paciente["revisao_critica_prescricao"] = str(parsed.get("revisao_critica") or "").strip()
    return True


def gerar_resumo_caso(paciente):
    prompt = f"""
    Elabore um resumo clínico fiel aos dados em JSON com chaves "sintese_caso" e "interpretacao_caso".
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


def atualizar_resumo_soap(paciente, dados):
    fontes = FONTES_DO_SISTEMA + ("\n\n" + dados["referencias_texto"][:6000] if dados.get("referencias_texto") else "")
    prompt = f"""
    Elabore um resumo clínico conciso e claro em **SOAP** (Subjetivo, Objetivo, Avaliação, Plano).
    Paciente: {paciente.get('identificacao', '')}
    Admissão: {paciente.get('admissao', '')}
    Evoluções: {paciente.get('evolucao_livre', '')}
    Exames: {resumo_laboratorial_para_ia(paciente)}
    Prescrição: {montar_prescricao_texto(paciente)}
    Fontes: {fontes}
    """
    res = chamar_gemini(prompt)
    if res:
        paciente["resumo_soap"] = res.strip()
        return True
    return False


def formatar_flashcard_html(texto_fc):
    linhas = [l.rstrip() for l in (texto_fc or "").splitlines() if l.strip()]
    if not linhas:
        return ""
    out = []
    em_ul = False
    for linha in linhas:
        m = re.match(r"^\s*(?:•|-|\*)\s+(.*)$", linha)
        if m:
            if not em_ul:
                out.append("<ul>")
                em_ul = True
            out.append(f"<li>{html.escape(m.group(1).strip())}</li>")
        else:
            if em_ul:
                out.append("</ul>")
                em_ul = False
            out.append(f"<p>{html.escape(linha.strip())}</p>")
    if em_ul:
        out.append("</ul>")
    return "".join(out)


def gerar_flashcard_questao(questao, dados_app):
    refs = (dados_app.get("referencias_texto") or "")[:8000] if questao.get("usar_refs_gerais", True) else ""
    prompt = f"""
    Gere um flashcard clínico com:
    1) "Resposta: [letra] ([termo])."
    2) Parágrafo denso correlacionando clínica, 1ª linha, mecanismo/limitação e ressalvas.
    3) Tópicos curtos com "- ".
    Questão: {questao.get('enunciado', '')}
    Gabarito: {questao.get('gabarito', '')}
    Revisão: {questao.get('revisao', '')}
    Fontes: {refs}
    """
    return chamar_gemini(prompt) or ""


# --- CARREGAMENTO ---
dados = carregar_dados()

with st.sidebar:
    st.title("Caderno Clínico")
    secao = st.radio(
        "Navegação",
        ["Pacientes", "Caderno de Erros", "Provas", "Referências & PDFs", "Rodízios"],
        key="secao_registro",
    )
    estrutura = dados["estrutura_subrodizios"]
    anos = list(estrutura.keys()) or ["1º Ano"]
    ano_sel = st.selectbox("Ano", anos)
    rods = list(estrutura.get(ano_sel, {}).keys()) or ["Clínica Médica"]
    rod_sel = st.selectbox("Rodízio", rods)
    subs = estrutura.get(ano_sel, {}).get(rod_sel, ["Geral"]) or ["Geral"]
    sub_sel = st.selectbox("Sub-rodízio", subs)
    dados["usar_fontes_sistema"] = st.checkbox("Incluir diretrizes/RENAME", value=bool(dados.get("usar_fontes_sistema", True)))

# --- PACIENTES ---
if secao == "Pacientes":
    st.header("Pacientes")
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
    else:
        mapa_p = {f"{p['identificacao']} ({p['id'][-4:]})": p for p in filtrados}
        paciente = mapa_p[st.selectbox("Paciente", list(mapa_p.keys()))]

        tab_exames, tab_curvas, tab_presc, tab_resumo, tab_fotos = st.tabs([
            "1. Exames laboratoriais",
            "2. Curvas evolutivas",
            "3. Prescrição & análise",
            "4. Admissão, evoluções & SOAP",
            "5. Fotos",
        ])

        with tab_exames:
            col_pdf, col_nova_cat = st.columns([2, 1])
            with col_pdf:
                pdf_lab = st.file_uploader("Importar exames de PDF", type=["pdf"], key=f"pdf_{paciente['id']}")
                if pdf_lab is not None and st.button("Processar PDF (texto/OCR)", key=f"btn_pdf_{paciente['id']}"):
                    with st.spinner("Extraindo coletas e resultados..."):
                        st.session_state[f"draft_pdf_{paciente['id']}"] = extrair_exames_de_pdf(pdf_lab)
                draft = st.session_state.get(f"draft_pdf_{paciente['id']}")
                if draft:
                    df_edit = st.data_editor(pd.DataFrame(draft), num_rows="dynamic", use_container_width=True, key=f"ed_pdf_{paciente['id']}")
                    if st.button("Confirmar e salvar exames do PDF", key=f"save_pdf_{paciente['id']}"):
                        inseridos = adicionar_exames_dedup(paciente, df_edit.to_dict(orient="records"))
                        salvar_dados(dados)
                        st.session_state.pop(f"draft_pdf_{paciente['id']}", None)
                        st.success(f"{inseridos} novo(s) exame(s) salvo(s).")
                        st.rerun()

            with col_nova_cat:
                with st.popover("+ Novo parâmetro"):
                    cat_alvo = st.selectbox("Categoria", list(CATEGORIAS_EXAMES_LAB.keys()))
                    param_novo = st.text_input("Nome do parâmetro")
                    unid_novo = st.text_input("Unidade", value="")
                    rmin_novo = st.number_input("Ref. mín", value=0.0, format="%.2f")
                    rmax_novo = st.number_input("Ref. máx", value=0.0, format="%.2f")
                    if st.button("Adicionar parâmetro") and param_novo.strip():
                        paciente.setdefault("exames_custom_cat", {}).setdefault(cat_alvo, []).append(
                            [param_novo.strip(), unid_novo.strip(), rmin_novo or None, rmax_novo or None]
                        )
                        salvar_dados(dados)
                        st.rerun()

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
                        "categoria": cat_aberta, "amostra": amostra_sel, "parametro": param_sel,
                        "valor": val_num, "unidade": meta[1], "ref_min": meta[2], "ref_max": meta[3],
                        "coletado_em": dt_str, "revisado": True,
                    }])
                    salvar_dados(dados)
                    st.success("Salvo." if ins else "Duplicado ignorado.")
                    st.rerun()

            if regs:
                df_hist = pd.DataFrame(regs)
                cols_show = [c for c in ["coletado_em", "categoria", "amostra", "parametro", "valor", "unidade", "ref_min", "ref_max", "revisado", "alerta"] if c in df_hist.columns]
                st.dataframe(df_hist[cols_show], use_container_width=True, hide_index=True)

        with tab_curvas:
            regs = paciente.get("exames_registros", [])
            if not regs:
                st.info("Sem exames com data para gerar curvas.")
            else:
                df = pd.DataFrame(regs)
                df["_dt"] = df["coletado_em"].apply(parse_dt)
                df = df.dropna(subset=["_dt", "valor"]).sort_values("_dt")
                opcoes_param = sorted(df["parametro"].unique().tolist())
                selecionados = st.multiselect("Parâmetros na curva", opcoes_param, default=opcoes_param[:4])
                for param in selecionados:
                    sub = df[df["parametro"] == param].sort_values("_dt")
                    tendencia, nota = classificar_tendencia(param, sub)
                    ultimo = sub.iloc[-1]
                    rmin, rmax = ultimo.get("ref_min"), ultimo.get("ref_max")
                    fora_ref = (pd.notna(rmin) and ultimo["valor"] < float(rmin)) or (pd.notna(rmax) and ultimo["valor"] > float(rmax))
                    ref_txt = f" | Ref: {rmin}–{rmax}" if (pd.notna(rmin) or pd.notna(rmax)) else ""
                    st.markdown(f"**{param}{' ⚠ fora da referência' if fora_ref else ''}** — Último: `{ultimo['valor']} {ultimo.get('unidade', '')}`{ref_txt} | Tendência: `{tendencia}`")
                    st.caption(nota)
                    st.line_chart(sub.set_index("_dt")[["valor"]], height=190)

        with tab_presc:
            _, col_t2 = st.columns([3, 1])
            with col_t2:
                if st.button("Expandir prescrição" if paciente.get("prescricao_recolhida") else "Minimizar prescrição", use_container_width=True):
                    paciente["prescricao_recolhida"] = not paciente.get("prescricao_recolhida", False)
                    salvar_dados(dados)
                    st.rerun()

            if paciente.get("prescricao_recolhida"):
                total_itens = sum(len(paciente.get(k, [])) for k, _ in CATEGORIAS_PRESCRICAO_PADRAO)
                st.markdown(f'<div class="presc-box"><strong>Prescrição recolhida</strong> — {total_itens} item(ns).</div>', unsafe_allow_html=True)
            else:
                with st.container(border=True):
                    for chave, titulo in CATEGORIAS_PRESCRICAO_PADRAO:
                        txt = st.text_area(titulo, value="\n".join(paciente.get(chave, [])), height=72, key=f"pr_{paciente['id']}_{chave}")
                        paciente[chave] = [ln.strip() for ln in txt.splitlines() if ln.strip()]
                    if st.button("Salvar prescrição"):
                        salvar_dados(dados)
                        st.success("Prescrição salva.")

            if st.button("Gerar análise clínica e farmacológica integrada", type="primary"):
                with st.spinner("Analisando prescrição..."):
                    if gerar_analise_prescricao_completa(paciente, dados):
                        salvar_dados(dados)
                        st.rerun()

            t_int, t_far, t_rev = st.tabs(["Nível 1 — Integrada", "Nível 2 — Farmacológica", "Revisão crítica"])
            with t_int:
                st.markdown(paciente.get("analise_prescricao_integrada") or "*Ainda não gerada.*")
            with t_far:
                st.markdown(paciente.get("analise_prescricao_farmaco") or "*Ainda não gerada.*")
            with t_rev:
                st.markdown(paciente.get("revisao_critica_prescricao") or "*Ainda não gerada.*")

        with tab_resumo:
            c1, c2 = st.columns(2)
            with c1:
                if st.button("Gerar resumo do caso", use_container_width=True):
                    if gerar_resumo_caso(paciente):
                        salvar_dados(dados)
                        st.rerun()
            with c2:
                if st.button("Gerar SOAP", use_container_width=True):
                    if atualizar_resumo_soap(paciente, dados):
                        salvar_dados(dados)
                        st.rerun()
            paciente["admissao"] = st.text_area("Admissão / Anamnese", value=paciente.get("admissao", ""), height=140)
            nova_evo = st.text_area("Nova evolução", height=90)
            if st.button("Registrar evolução") and nova_evo.strip():
                paciente.setdefault("evolucoes_lista", []).append({
                    "id": f"evo_{int(time.time() * 1000)}",
                    "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M"),
                    "texto": nova_evo.strip(),
                })
                sincronizar_texto_evolucoes(paciente)
                salvar_dados(dados)
                st.rerun()
            if st.button("Salvar admissão"):
                salvar_dados(dados)
                st.success("Salvo.")
            if paciente.get("sintese_caso"):
                st.subheader("Síntese do caso")
                st.markdown(paciente["sintese_caso"])
            if paciente.get("interpretacao_caso"):
                st.subheader("Interpretação & pendências")
                st.markdown(paciente["interpretacao_caso"])
            if paciente.get("resumo_soap"):
                st.subheader("Resumo SOAP")
                st.markdown(paciente["resumo_soap"])
            if paciente.get("evolucao_livre"):
                st.subheader("Evoluções")
                st.text(paciente["evolucao_livre"])

        with tab_fotos:
            fotos_up = st.file_uploader("Enviar fotos clínicas", type=["png", "jpg", "jpeg"], accept_multiple_files=True, key=f"fup_{paciente['id']}")
            if fotos_up and st.button("Salvar fotos", key=f"fsave_{paciente['id']}"):
                for f in fotos_up:
                    caminho = upload_foto_supabase(f, paciente["id"])
                    if caminho:
                        paciente.setdefault("fotos", []).append(caminho)
                salvar_dados(dados)
                st.rerun()
            for caminho in paciente.get("fotos", []):
                url = obter_url_foto(caminho)
                if url:
                    st.image(url, use_container_width=True)

# --- CADERNO DE ERROS ---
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
            if st.button("Gerar flashcard", key=f"fc_{q['id']}"):
                q["flashcard"] = gerar_flashcard_questao(q, dados)
                salvar_dados(dados)
                st.rerun()
            if q.get("flashcard"):
                st.markdown(f'<div class="flashcard-mini">{formatar_flashcard_html(q["flashcard"])}</div>', unsafe_allow_html=True)

# --- PROVAS ---
elif secao == "Provas":
    st.header("Registro de Provas")
    with st.expander("+ Registrar prova"):
        titulo_p = st.text_input("Título / Banca")
        data_p = st.date_input("Data", value=date.today())
        nota_p = st.text_input("Nota / Acertos")
        obs_p = st.text_area("Observações")
        if st.button("Salvar prova") and titulo_p.strip():
            dados["registro_provas"].append({
                "titulo": titulo_p.strip(),
                "data": data_p.strftime("%d/%m/%Y"),
                "nota": nota_p.strip(),
                "obs": obs_p.strip(),
            })
            salvar_dados(dados)
            st.rerun()
    if dados["registro_provas"]:
        st.dataframe(pd.DataFrame(dados["registro_provas"]), use_container_width=True, hide_index=True)

# --- REFERÊNCIAS & PDFs ---
elif secao == "Referências & PDFs":
    st.header("Referências & PDFs")
    pdf_up = st.file_uploader("Importar PDF de referência", type=["pdf"])
    if pdf_up is not None and st.button("Extrair texto do PDF"):
        leitor = PdfReader(pdf_up)
        txt = "\n\n".join((p.extract_text() or "").strip() for p in leitor.pages[:120])[:80000]
        dados["referencias_texto"] = ((dados.get("referencias_texto") or "") + f"\n\n[{pdf_up.name}]\n{txt}").strip()
        salvar_dados(dados)
        st.success("Referência adicionada.")
    dados["referencias_texto"] = st.text_area("Referências", value=dados.get("referencias_texto", ""), height=260)
    if st.button("Salvar referências"):
        salvar_dados(dados)
        st.success("Salvo.")

# --- RODÍZIOS ---
elif secao == "Rodízios":
    st.header("Gestão de Rodízios & Sub-rodízios")
    novo_sub = st.text_input(f"Novo sub-rodízio em {ano_sel} / {rod_sel}")
    if st.button("Adicionar sub-rodízio") and novo_sub.strip():
        lst = dados["estrutura_subrodizios"].setdefault(ano_sel, {}).setdefault(rod_sel, [])
        if novo_sub.strip() not in lst:
            lst.append(novo_sub.strip())
            salvar_dados(dados)
            st.rerun()
    st.json(dados["estrutura_subrodizios"])
