import streamlit as st
import json
import re
import time
from datetime import datetime, date
import pandas as pd
from pypdf import PdfReader
from google import genai
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico 3.0", layout="wide")

MODELOS_GEMINI = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]

MODELO_CASO_RENA = """### C — CLÍNICA DO PACIENTE
- **Identificação:** Rena Martins Santos Dourado, 75a, feminina, parda, natural de Ibititá-BA, procedente de Barreiras-BA. Internação: 05/10/2026. CID: obstrução de via biliar.
- **HDA (sintética):** Há ~70 dias com icterícia progressiva (4+/4+), colúria, acolia fecal, prurido intenso, perda ponderal de 10 kg e hiporexia. RNM (02/09) evidenciou lesão estenosante no ducto hepático comum/confluência — Tumor de Klatskin.
- **Comorbidades:** HAS; uso crônico de prednisona 5 mg/dia (desmame recente); ex-tabagista (30 anos sem fumar); nega etilismo, DM, cirrose familiar.
- **Cirurgias prévias:** VLC, hernioplastia umbilical, histerectomia total.
- **Evolução clínica:**
  - **Admissão:** Ictérica 4+/4+, hipocorada, dor à palpação profunda em epigástrio/HCD, sem peritonite.
  - **10/11:** PO de drenagem biliar bilateral (05/11); deambulando com auxílio; náuseas sem vômitos; edema de MMII +++/IV.
  - **12/11:** PO de VLD para biópsia de via biliar (10/11); restrita ao leito; edema de MMII ++++/IV; acidose metabólica leve na gasometria (pH 7,296 / HCO₃ 17,2 / lactato 2,52) — atenção para colangite/sepse.

### A — ACHADOS COMPLEMENTARES
- **Hepatograma e coagulação:**
  - **06/08:** BT 21,45 (BD 10,08 / BI 11,37) | TGO/TGP 175/382 | GGT/FA 1137/— | RNI —
  - **28/08:** BT 12,2 (BD 6,6 / BI 5,6) | TGO/TGP 181/201 | GGT/FA 1097/861 | RNI —
  - **14/09:** BT 17,46 (BD 8,87 / BI 8,59) | TGO/TGP 221/135 | GGT/FA 835/2110 | RNI 1,31
  - **03/10:** BT 22,03 | TGO/TGP 163/87 | GGT/FA 792/2330 | RNI 1,41
  - **05/10:** BT 15,34 (BD 11,36 / BI 3,98) | TGO/TGP 160/76 | GGT/FA 538/3906 | RNI 1,50
  - **06/11:** BT 13,8 (BD 9,60 / BI 3,68) | TGO/TGP 87/45 | GGT/FA 326/2342 | RNI 1,0
  - **08/11:** BT 16,55 (BD 12,23 / BI 4,32) | RNI 1,0
  - **11/11:** BT 13,23 (BD 9,69 / BI 3,53) | RNI 1,1
- **Hemograma, função renal e marcadores inflamatórios:**
  - **14/09:** Hb/Ht 10,1/— | Leucócitos 5.710 | Plaquetas 329.000
  - **03/10:** Hb/Ht 11,1/33,8 | Leucócitos 5.860 | Plaquetas 427.000
  - **05/10:** Hb/Ht 9,7/29,0 | Leucócitos 4.610 | Plaquetas 331.000
  - **05/11:** Hb/Ht 8,9/26,2 | Leucócitos 6.730 | Plaquetas 422.000
  - **06/11:** Hb/Ht 9,2/27,1 | Leucócitos 8.030 | Plaquetas 429.000
  - **08/11:** Hb/Ht 10,3/31,4 | Leucócitos 7.940 | Plaquetas 593.000
  - **11/11:** Hb/Ht 8,6/26,0 | Leucócitos 8.380* | Plaquetas 511.000 | Cr 1,20 ↑ | PCR 142,19 ↑↑
  - **Demais eletrólitos e creatinina informados:** Na/K 130/3,8 (Cr 0,50); 134/3,1 (Cr 0,40); 132/4,1 (Cr 0,60); 132/3,9 (Cr 0,50); 132/3,? (Cr —).
  - **Tendência:** Queda progressiva de Hb, leucocitose com desvio à esquerda, PCR muito elevada em 11/11 com piora de creatinina — sinais de alerta para colangite pós-drenagem, apesar de ausência de febre registrada.
- **Marcadores tumorais:** CA 19-9 131 U/mL e CEA 5,9 ng/mL (28/08); CEA 3,82 (09/11, em queda). Oncologia solicitou complementar com CA 15-3 e LH.
- **Sorologias/autoimunidade:** Anti-HAV IgG reagente (imunidade prévia); HBsAg, anti-HCV, anti-HIV e FAN negativos.
- **Imagem:**
  - **EDA (16/07):** Esofagite erosiva LA grau A, gastrite leve, sem varizes, *H. pylori* negativo.
  - **TC abdome superior/pelve (19/08):** Esteatose hepática difusa, nódulo hipodenso em segmento II (4,2 x 4,8 cm) a esclarecer, colecistectomia prévia, hérnia de hiato, diverticulose sem diverticulite.
  - **RNM abdome total (02/09):** Lesão estenosante completa em ducto hepático comum/confluência (2,0 x 1,3 cm), dilatação a montante, linfonodomegalia hilar (1,1 cm), cisto renal E Bosniak I.
- **Anatomopatológico:** *Core biopsy* mamária (28/10) — carcinoma invasivo da mama sem tipo especial/ductal SOE (OMS 2019).

### S — SUPORTE TERAPÊUTICO
- **Procedimentos realizados:**
  - **26/10:** *Core biopsy* de nódulo mamário D — Indicação: nódulo mamário suspeito em TC; Objetivo: diagnóstico histológico; Achado: carcinoma invasivo de mama, ductal SOE.
  - **05/11:** Drenagem biliar percutânea externa bilateral — Indicação: icterícia obstrutiva por Klatskin; Objetivo: descompressão biliar externa, implante de dreno 8,5F bilateral; Achado: dilatação D e E sem comunicação entre lobos, falha na transposição do segmento ocluído bilateralmente, dreno D (10º EIC) e E (sub-xifoidiano).
  - **10/11:** VLD para biópsia de via biliar — Indicação: estadiamento pré-tratamento definitivo; Objetivo: confirmação histológica do colangiocarcinoma; Achado: aguardando anatomopatológico.
- **Prescrição vigente (09/11):**
  - **Colestiramina:** 4 g VO 3x/dia, 30 min antes das refeições — Resina sequestradora de ácidos biliares; prurido colestático.
  - **Omeprazol:** 40 mg VO em jejum — Inibidor de bomba de prótons; proteção gástrica.
  - **Lactulose:** 30 mL VO 8/8h — Laxante osmótico; constipação.
  - **Simeticona:** 40 gotas VO 8/8h — Antiespumante; distensão/flatulência.
  - **Dipirona:** 2.000 mg EV 6/6h — Analgésico/antipirético; analgesia.
  - **Dexclorfeniramina:** 2 mg VO 8/8h SN — Anti-histamínico H1 (1ª geração); prurido refratário.
  - **Tramadol:** 50 mg VO 6/6h SN — Opioide fraco; dor moderada a intensa.
  - **Metoclopramida:** 10 mg EV 8/8h — Antagonista D2 central/periférico, procinético; náuseas.
  - **Dimenidrinato + B6:** 1 amp EV 8/8h — Anti-histamínico H1 + antiemético; náuseas.
  - **Enoxaparina:** 40 mg SC 1x/dia — HBPM (inibidor de fator Xa); profilaxia TEV (Caprini 6).
  - **Insulina regular:** SC se HGT >180 mg/dL — Insulina de ação rápida; controle glicêmico.
  - **Glicose 50%:** 40 mL EV se hipoglicemia — Reposição de glicose; hipoglicemia sintomática.
  - **Clonazepam gotas:** 5 gotas VO SN — Benzodiazepínico; agitação.
  - **Quetiapina:** 25 mg VO à noite SN — Antipsicótico atípico; insônia.
  - **Ringer Lactato / Glicofisiológico:** 500 mL EV conforme prescrito — Reposição volêmica; hiponatremia leve.
- **Condutas recentes:** Otimização medicamentosa, estímulo à deambulação, fisioterapia motora, aguardando IC mastologia, novos marcadores tumorais (CA 19-9, CEA, CA 15-3, LH), programação de novo dreno biliar pela radiointervenção.
- **Interconsultas:**
  - **Oncologia clínica (08/11):** Marcadores tumorais, cintilografia óssea, considerar biópsia prévia para afastar disseminação mamária (hipótese considerada improvável).
  - **Mastologia (10/11):** TC tórax, cintilografia óssea, aguarda imuno-histoquímica.

### O — ORIGEM DA DOENÇA (resumo teórico)
- **Colangiocarcinoma peri-hilar (Tumor de Klatskin):** Neoplasia maligna do epitélio biliar na confluência dos ductos hepáticos direito e esquerdo — tipo mais comum de colangiocarcinoma extra-hepático. Manifesta-se tipicamente com icterícia obstrutiva indolor, colúria, acolia e prurido. A classificação de Bismuth-Corlette orienta ressecabilidade e abordagem cirúrgica. Drenagem biliar (percutânea ou endoscópica) é frequentemente necessária antes de cirurgia de grande porte ou quimioterapia, pelo risco de colangite e disfunção hepática por colestase prolongada.
- **Achado concomitante — carcinoma invasivo de mama:** Segunda neoplasia primária identificada incidentalmente, exigindo estadiamento próprio (TC tórax, cintilografia óssea, imuno-histoquímica) e decisão compartilhada entre oncologia, mastologia e cirurgia geral sobre sequenciamento terapêutico."""

# --- AUTENTICAÇÃO ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("🔒 Caderno Clínico — Acesso Restrito")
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

def migrar_prescricao_campos(paciente):
    if not (paciente.get("presc_hidratacao") or "").strip() and not (paciente.get("presc_acessos_bh") or "").strip():
        legado_ha = (paciente.get("presc_hidratacao_acessos") or "").strip()
        if legado_ha:
            paciente["presc_acessos_bh"] = legado_ha
    if not (paciente.get("presc_med_continuos") or "").strip() and not (paciente.get("presc_med_sintomaticos") or "").strip() and not (paciente.get("presc_antimicrobianos") or "").strip():
        legado_med = (paciente.get("presc_medicamentos") or "").strip()
        if legado_med:
            paciente["presc_med_continuos"] = legado_med

def combinar_prescricao_para_analise(paciente):
    migrar_prescricao_campos(paciente)
    secoes = [
        ("DIETA DO PACIENTE", paciente.get("presc_dieta", "")),
        ("HIDRATAÇÃO", paciente.get("presc_hidratacao", "")),
        ("ACESSOS, BALANÇO HÍDRICO, DIURESE E DEJEÇÕES", paciente.get("presc_acessos_bh", "")),
        ("MEDICAMENTOS CONTÍNUOS", paciente.get("presc_med_continuos", "")),
        ("MEDICAMENTOS SINTOMÁTICOS", paciente.get("presc_med_sintomaticos", "")),
        ("ANTIMICROBIANOS", paciente.get("presc_antimicrobianos", "")),
        ("PROFILAXIAS", paciente.get("presc_profilaxias", "")),
    ]
    blocos = [f"{titulo}:\n{val.strip()}" for titulo, val in secoes if (val or "").strip()]
    if not blocos and (paciente.get("prescricao") or "").strip():
        blocos.append(paciente["prescricao"].strip())
    return "\n\n".join(blocos)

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

def carregar_dados():
    resp = supabase.table("caderno_estado").select("dados").eq("id", "principal").execute()
    if resp.data and resp.data[0].get("dados"):
        dados = resp.data[0]["dados"]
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
            p.setdefault("exames_serie", [])
            p.setdefault("exames_gasometrias", "")
            p.setdefault("exames_laboratoriais", "")
            p.setdefault("exames_culturas", "")
            p.setdefault("presc_dieta", "")
            p.setdefault("presc_hidratacao", "")
            p.setdefault("presc_acessos_bh", "")
            p.setdefault("presc_hidratacao_acessos", "")
            p.setdefault("presc_med_continuos", "")
            p.setdefault("presc_med_sintomaticos", "")
            p.setdefault("presc_antimicrobianos", "")
            p.setdefault("presc_medicamentos", "")
            p.setdefault("presc_profilaxias", "")
            migrar_prescricao_campos(p)
            p["evolucoes_lista"] = migrar_evolucoes(p)
            sincronizar_texto_evolucoes(p)
        return dados
    return {
        "pacientes": [],
        "referencias_texto": "",
        "estrutura_subrodizios": mesclar_estrutura(None)
    }

def salvar_dados(dados):
    supabase.table("caderno_estado").upsert({
        "id": "principal",
        "dados": dados,
        "atualizado_em": datetime.utcnow().isoformat()
    }).execute()

def upload_foto_supabase(arquivo, paciente_id):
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

def obter_url_foto(caminho):
    signed = supabase.storage.from_(BUCKET_FOTOS).create_signed_url(caminho, 3600)
    return signed.get("signedURL") or signed.get("signedUrl")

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

dados = carregar_dados()
estrutura = dados["estrutura_subrodizios"]

# --- BARRA LATERAL ---
with st.sidebar:
    st.title("🩺 Caderno Clínico 3.0")
    ano = st.selectbox("Ano do Internato", list(estrutura.keys()))
    rodizio = st.selectbox("Rodízio", list(estrutura[ano].keys()))

    opcoes_sub = list(estrutura[ano][rodizio]) + ["+ Adicionar sub-rodízio..."]
    sub_escolha = st.selectbox("Sub-rodízio", opcoes_sub)

    if sub_escolha == "+ Adicionar sub-rodízio...":
        novo_sub = st.text_input("Nome do novo sub-rodízio:", placeholder="Ex.: Coloproctologia")
        if st.button("Salvar Sub-rodízio"):
            nome_sub = novo_sub.strip()
            if nome_sub:
                if nome_sub not in estrutura[ano][rodizio]:
                    estrutura[ano][rodizio].append(nome_sub)
                    salvar_dados(dados)
                st.session_state["subrodizio_ativo"] = nome_sub
                st.rerun()
            else:
                st.warning("Digite o nome do sub-rodízio.")
        subrodizio = st.session_state.get("subrodizio_ativo")
        if subrodizio not in estrutura[ano][rodizio]:
            subrodizio = estrutura[ano][rodizio][0] if estrutura[ano][rodizio] else "Geral"
    else:
        subrodizio = sub_escolha
        st.session_state["subrodizio_ativo"] = subrodizio

    st.divider()
    menu = st.radio(
        "Navegação",
        ["📋 Meus Pacientes", "📚 Minhas Referências (PDF/Links)", "📥 Importar do Google Docs"]
    )

# --- TELA 1: REFERÊNCIAS ---
if menu == "📚 Minhas Referências (PDF/Links)":
    st.header("📚 Base de Referências Científicas")
    st.write("Suba PDFs de diretrizes, livros ou artigos e cole links científicos. Tudo fica salvo no Supabase.")

    pdfs = st.file_uploader("Upload de PDFs", type=["pdf"], accept_multiple_files=True)
    links = st.text_area("Links científicos de referência (um por linha)")

    if st.button("Salvar Referências na Nuvem"):
        texto_extraido = dados.get("referencias_texto", "")
        if pdfs:
            for pdf in pdfs:
                reader = PdfReader(pdf)
                texto_extraido += f"\n--- FONTE PDF: {pdf.name} ---\n"
                for page in reader.pages[:20]:
                    texto_extraido += page.extract_text() or ""
        if links.strip():
            texto_extraido += f"\n--- LINKS DE REFERÊNCIA ---\n{links.strip()}\n"

        dados["referencias_texto"] = texto_extraido
        salvar_dados(dados)
        st.success("Referências salvas permanentemente no Supabase!")

    if dados.get("referencias_texto"):
        with st.expander("Visualizar texto base acumulado"):
            st.text_area("Conteúdo indexado", value=dados["referencias_texto"], height=200, disabled=True)

# --- TELA 2: IMPORTAR DO GOOGLE DOCS ---
elif menu == "📥 Importar do Google Docs":
    st.header("📥 Importar Caso do Google Docs")
    st.info("Copie o texto do seu caso no Google Docs e cole abaixo para estruturar e salvar na nuvem.")
    texto_docs = st.text_area("Cole aqui o texto do Google Docs:", height=250)

    if st.button("Organizar e Salvar Paciente"):
        if texto_docs.strip():
            with st.spinner("Estruturando caso clínico..."):
                prompt = f"""
                Extraia os dados clínicos deste texto do Google Docs e retorne APENAS um JSON válido com as chaves:
                "identificacao", "admissao", "evolucoes", "exames", "prescricao", "procedimentos".
                Escreva os valores em texto clínico limpo e organizado em português (sem chaves JSON internas).
                Texto: {texto_docs}
                """
                texto_resp = gerar_resposta_gemini(prompt)
                if texto_resp:
                    limpo = texto_resp.replace("```json", "").replace("```", "").strip()
                    try:
                        estruturado = json.loads(limpo)
                        novo_paciente = {
                            "id": str(datetime.utcnow().timestamp()).replace(".", "_"),
                            "ano": ano,
                            "rodizio": rodizio,
                            "subrodizio": subrodizio,
                            "identificacao": extrair_identificacao_limpa(estruturado.get("identificacao", "Paciente Importado")),
                            "admissao": formatar_campo_clinico(estruturado.get("admissao", "")),
                            "evolucao_livre": formatar_campo_clinico(estruturado.get("evolucoes", "")),
                            "exames": "",
                            "exames_gasometrias": "",
                            "exames_laboratoriais": formatar_campo_clinico(estruturado.get("exames", "")),
                            "exames_culturas": "",
                            "prescricao": "",
                            "presc_dieta": "",
                            "presc_hidratacao": "",
                            "presc_acessos_bh": "",
                            "presc_hidratacao_acessos": "",
                            "presc_med_continuos": formatar_campo_clinico(estruturado.get("prescricao", "")),
                            "presc_med_sintomaticos": "",
                            "presc_antimicrobianos": "",
                            "presc_medicamentos": "",
                            "presc_profilaxias": "",
                            "procedimentos": formatar_campo_clinico(estruturado.get("procedimentos", "")),
                            "fotos": [],
                            "sintese": "",
                            "sintese_caso": "",
                            "interpretacao_caso": "",
                            "resumo_soap": "",
                            "resumo_evolucoes": "",
                            "exames_serie": []
                        }
                        novo_paciente["evolucoes_lista"] = migrar_evolucoes(novo_paciente)
                        sincronizar_texto_evolucoes(novo_paciente)
                        dados["pacientes"].append(novo_paciente)
                        salvar_dados(dados)
                        st.success("Caso importado e salvo no Supabase!")
                    except Exception as e:
                        st.error(f"Não foi possível estruturar automaticamente: {e}")

# --- TELA 3: PACIENTES ---
else:
    st.header(f"{ano} › {rodizio} › {subrodizio}")

    pacientes_filtrados = [
        p for p in dados["pacientes"]
        if p["ano"] == ano and p["rodizio"] == rodizio and p["subrodizio"] == subrodizio
    ]

    with st.expander("➕ Cadastrar Novo Paciente neste Sub-rodízio"):
        novo_nome = st.text_input("Identificação / Iniciais e Leito (ex: M.A.S., 58a - Enf 2A, Leito 07)")
        if st.button("Criar Ficha"):
            if novo_nome.strip():
                dados["pacientes"].append({
                    "id": str(datetime.utcnow().timestamp()).replace(".", "_"),
                    "ano": ano,
                    "rodizio": rodizio,
                    "subrodizio": subrodizio,
                    "identificacao": novo_nome.strip(),
                    "admissao": "",
                    "evolucao_livre": "",
                    "evolucoes_lista": [],
                    "exames": "",
                    "exames_gasometrias": "",
                    "exames_laboratoriais": "",
                    "exames_culturas": "",
                    "prescricao": "",
                    "presc_dieta": "",
                    "presc_hidratacao": "",
                    "presc_acessos_bh": "",
                    "presc_hidratacao_acessos": "",
                    "presc_med_continuos": "",
                    "presc_med_sintomaticos": "",
                    "presc_antimicrobianos": "",
                    "presc_medicamentos": "",
                    "presc_profilaxias": "",
                    "procedimentos": "",
                    "fotos": [],
                    "sintese": "",
                    "sintese_caso": "",
                    "interpretacao_caso": "",
                    "resumo_soap": "",
                    "resumo_evolucoes": "",
                    "exames_serie": []
                })
                salvar_dados(dados)
                st.rerun()

    if not pacientes_filtrados:
        st.info("Nenhum paciente cadastrado neste sub-rodízio ainda.")
    else:
        nomes = [p["identificacao"] for p in pacientes_filtrados]
        selecionado_nome = st.selectbox("Selecione o paciente para abrir o prontuário:", nomes)
        paciente = next(p for p in pacientes_filtrados if p["identificacao"] == selecionado_nome)
        paciente.setdefault("fotos", [])
        paciente.setdefault("interpretacao_caso", "")
        paciente.setdefault("resumo_soap", "")
        paciente.setdefault("resumo_evolucoes", "")
        paciente.setdefault("sintese_caso", "")
        paciente.setdefault("exames_serie", [])
        paciente.setdefault("exames_gasometrias", "")
        paciente.setdefault("exames_laboratoriais", "")
        paciente.setdefault("exames_culturas", "")
        paciente.setdefault("presc_dieta", "")
        paciente.setdefault("presc_hidratacao", "")
        paciente.setdefault("presc_acessos_bh", "")
        paciente.setdefault("presc_hidratacao_acessos", "")
        paciente.setdefault("presc_med_continuos", "")
        paciente.setdefault("presc_med_sintomaticos", "")
        paciente.setdefault("presc_antimicrobianos", "")
        paciente.setdefault("presc_medicamentos", "")
        paciente.setdefault("presc_profilaxias", "")
        migrar_prescricao_campos(paciente)
        paciente["evolucoes_lista"] = migrar_evolucoes(paciente)
        sincronizar_texto_evolucoes(paciente)

        col_tit, col_del = st.columns([4, 1])
        with col_tit:
            st.subheader(f"Prontuário: {paciente['identificacao']}")
        with col_del:
            confirm_key = f"confirm_del_{paciente['id']}"
            if not st.session_state.get(confirm_key):
                if st.button("🗑️ Excluir Paciente", key=f"btn_del_{paciente['id']}"):
                    st.session_state[confirm_key] = True
                    st.rerun()
            else:
                if st.button("⚠️ Confirmar Exclusão", key=f"btn_conf_del_{paciente['id']}", type="primary"):
                    dados["pacientes"] = [p for p in dados["pacientes"] if p["id"] != paciente["id"]]
                    st.session_state[confirm_key] = False
                    salvar_dados(dados)
                    st.rerun()
                if st.button("Cancelar", key=f"btn_canc_del_{paciente['id']}"):
                    st.session_state[confirm_key] = False
                    st.rerun()

        with st.expander("✏️ Alterar Nome / Identificação do Paciente"):
            novo_nome_pac = st.text_input(
                "Nova identificação do paciente:",
                value=paciente["identificacao"],
                key=f"edit_nome_pac_{paciente['id']}"
            )
            if st.button("Salvar Novo Nome", key=f"btn_save_nome_{paciente['id']}"):
                if novo_nome_pac.strip():
                    paciente["identificacao"] = novo_nome_pac.strip()
                    salvar_dados(dados)
                    st.success("Identificação atualizada!")
                    st.rerun()
                else:
                    st.warning("O nome não pode ficar em branco.")

        # Resumo SOAP no topo da página do paciente com opção de minimizar
        soap_min_key = f"soap_minimizado_{paciente['id']}"
        st.session_state.setdefault(soap_min_key, False)

        with st.container(border=True):
            c_soap_tit, c_soap_min, c_soap_btn = st.columns([3.4, 1.3, 1.3])
            with c_soap_tit:
                st.markdown("### 📋 Resumo Clínico (SOAP)")
            with c_soap_min:
                rotulo_min = "🔼 Expandir SOAP" if st.session_state[soap_min_key] else "🔽 Minimizar SOAP"
                if st.button(rotulo_min, key=f"btn_min_soap_{paciente['id']}"):
                    st.session_state[soap_min_key] = not st.session_state[soap_min_key]
                    st.rerun()
            with c_soap_btn:
                if st.button("🔄 Atualizar SOAP", key=f"btn_upd_soap_{paciente['id']}"):
                    with st.spinner("Atualizando resumo SOAP..."):
                        if atualizar_resumo_soap(paciente, dados.get("referencias_texto", "")):
                            st.session_state[soap_min_key] = False
                            salvar_dados(dados)
                            st.rerun()

            if st.session_state[soap_min_key]:
                st.caption("Resumo SOAP minimizado. Clique em 'Expandir SOAP' para visualizar.")
            elif paciente.get("resumo_soap"):
                st.markdown(paciente["resumo_soap"])
            else:
                st.caption("O resumo SOAP será gerado automaticamente assim que você adicionar uma evolução ou clicar em 'Atualizar SOAP'.")

        aba1, aba2, aba3, aba4, aba5, aba6, aba7 = st.tabs([
            "1. Admissão",
            "2. Evoluções",
            "3. Gasometrias, Exames, Culturas & Curva",
            "4. Prescrições",
            "5. Procedimentos & Fotos",
            "6. Síntese para Estudo",
            "7. Síntese CASO"
        ])

        with aba1:
            st.markdown("### Admissão do Paciente")
            paciente["admissao"] = st.text_area(
                "Admissão (QP, HMA, Antecedentes, Exame Físico, Hipóteses / Problemas):",
                value=paciente.get("admissao", ""),
                height=220,
                key=f"adm_{paciente['id']}"
            )
            if st.button("💾 Salvar Admissão", key=f"btn_save_adm_{paciente['id']}"):
                salvar_dados(dados)
                st.success("Admissão salva no Supabase!")

            st.divider()
            st.markdown("### 🧠 Interpretação do Caso com as Referências Salvas")
            if st.button("🔍 Interpretar Caso com Minhas Referências", key=f"btn_interp_caso_{paciente['id']}"):
                with st.spinner("Correlacionando admissão, evoluções e suas referências..."):
                    prompt_caso = f"""
                    Atue como preceptor clínico de medicina interna/cirurgia.
                    Analise o caso clínico abaixo correlacionando admissão e evoluções.
                    Priorize e utilize ativamente as REFERÊNCIAS científicas fornecidas pela usuária, citando a fonte quando aplicável e sinalizando pontos de atenção ou dados faltantes.

                    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                    ADMISSÃO: {paciente.get('admissao', '')}
                    EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                    EXAMES/GASOMETRIAS/CULTURAS: {combinar_exames_para_analise(paciente)}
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
            st.markdown("### ➕ Adicionar Nova Evolução")
            nova_evolucao = st.text_area(
                "Escreva a nova evolução diária, conduta ou intercorrência:",
                placeholder="Ex.: 12/12/2026 — Paciente estável, aceitando dieta, sem febre...",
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

            if st.button("➕ Adicionar Evolução e Atualizar SOAP", key=f"btn_add_evo_{paciente['id']}"):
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
                    with st.spinner("Salvando evolução e atualizando resumo SOAP..."):
                        atualizar_resumo_soap(paciente, dados.get("referencias_texto", ""))
                        st.session_state[soap_min_key] = False
                        salvar_dados(dados)
                    st.success(f"Evolução salva ({data_hora_str}) e resumo SOAP atualizado!")
                    st.rerun()
                else:
                    st.warning("Digite o texto da evolução antes de adicionar.")

            st.divider()
            st.markdown("### 🕒 Evoluções Registradas (Editar Data/Texto ou Apagar)")
            if not paciente["evolucoes_lista"]:
                st.info("Nenhuma evolução registrada ainda para este paciente.")
            else:
                conf_all_key = f"conf_del_all_evo_{paciente['id']}"
                if not st.session_state.get(conf_all_key):
                    if st.button("🗑️ Apagar Todas as Evoluções", key=f"btn_del_all_evo_{paciente['id']}"):
                        st.session_state[conf_all_key] = True
                        st.rerun()
                else:
                    c_a1, c_a2 = st.columns([1.2, 1])
                    with c_a1:
                        if st.button("⚠️ Confirmar Apagar Todas", key=f"btn_conf_all_evo_{paciente['id']}", type="primary"):
                            paciente["evolucoes_lista"] = []
                            paciente["resumo_evolucoes"] = ""
                            sincronizar_texto_evolucoes(paciente)
                            st.session_state[conf_all_key] = False
                            salvar_dados(dados)
                            st.rerun()
                    with c_a2:
                        if st.button("Cancelar", key=f"btn_canc_all_evo_{paciente['id']}"):
                            st.session_state[conf_all_key] = False
                            st.rerun()

                for idx, evo in enumerate(paciente["evolucoes_lista"]):
                    eid = evo.get("id", f"idx_{idx}")
                    with st.container(border=True):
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
                            if st.button("💾 Salvar Alterações", key=f"btn_ed_evo_{paciente['id']}_{eid}"):
                                if texto_editado.strip():
                                    paciente["evolucoes_lista"][idx]["data_hora"] = dt_editada.strip()
                                    paciente["evolucoes_lista"][idx]["texto"] = texto_editado.strip()
                                    sincronizar_texto_evolucoes(paciente)
                                    salvar_dados(dados)
                                    st.success("Evolução atualizada!")
                                    st.rerun()
                        with c_ex:
                            if st.button("🗑️ Apagar Evolução", key=f"btn_del_evo_{paciente['id']}_{eid}"):
                                paciente["evolucoes_lista"].pop(idx)
                                sincronizar_texto_evolucoes(paciente)
                                salvar_dados(dados)
                                st.success("Evolução apagada!")
                                st.rerun()

            st.divider()
            st.markdown("### ✨ Resumo Organizado das Evoluções")
            if st.button("✨ Gerar Resumo Organizado das Evoluções", key=f"btn_res_evo_{paciente['id']}"):
                if paciente.get("evolucao_livre", "").strip():
                    with st.spinner("Organizando resumo das evoluções..."):
                        prompt_res_evo = f"""
                        Organize e resuma de forma clara, objetiva e cronológica (em tópicos limpos, sem JSON bruto) as evoluções abaixo deste paciente.
                        Destaque evolução clínica, dispositivos/suporte, intercorrências e condutas/pendências, apoiando-se nas referências da usuária quando relevante.

                        ADMISSÃO (contexto): {paciente.get('admissao', '')}
                        EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                        REFERÊNCIAS: {dados.get('referencias_texto', 'Nenhuma referência cadastrada.')[:12000]}
                        """
                        res_evo = gerar_resposta_gemini(prompt_res_evo)
                        if res_evo:
                            paciente["resumo_evolucoes"] = res_evo
                            salvar_dados(dados)
                else:
                    st.warning("Adicione ao menos uma evolução para gerar o resumo.")

            if paciente.get("resumo_evolucoes"):
                with st.container(border=True):
                    st.markdown(paciente["resumo_evolucoes"])

        with aba3:
            st.markdown("### 🧪 Gasometrias e Exames Laboratoriais")
            col_g1, col_g2 = st.columns(2)
            with col_g1:
                tipo_gaso = st.radio(
                    "Tipo de gasometria:",
                    ["Arterial", "Venosa"],
                    horizontal=True,
                    key=f"tipo_gaso_{paciente['id']}"
                )
                paciente["exames_gasometrias"] = st.text_area(
                    "Gasometrias (registre identificando Arterial ou Venosa, data e valores):",
                    value=paciente.get("exames_gasometrias", ""),
                    height=155,
                    placeholder="Ex.: 14/12 (Arterial): pH 7,38 | pCO2 42 | pO2 88 | HCO3 24,5 | BE -0,5 | Lactato 1,2",
                    key=f"gaso_area_{paciente['id']}"
                )
                if st.button("➕ Inserir Cabeçalho da Gasometria Escolhida", key=f"btn_ins_gaso_{paciente['id']}"):
                    hoje_fmt = date.today().strftime("%d/%m/%Y")
                    prefixo = f"[{hoje_fmt} - Gasometria {tipo_gaso}]: "
                    atual_g = (paciente.get("exames_gasometrias") or "").strip()
                    paciente["exames_gasometrias"] = f"{atual_g}\n{prefixo}" if atual_g else prefixo
                    salvar_dados(dados)
                    st.rerun()

            with col_g2:
                st.markdown("**Exames Laboratoriais**")
                paciente["exames_laboratoriais"] = st.text_area(
                    "Hemograma, bioquímica, eletrólitos, função renal/hepática, PCR etc.:",
                    value=paciente.get("exames_laboratoriais", ""),
                    height=193,
                    placeholder="Ex.: 14/12: Hb 10,2 | Leu 11.400 | Plaq 240.000 | Cr 1,1 | Ur 42 | PCR 68",
                    key=f"lab_area_{paciente['id']}"
                )

            with st.container(border=True):
                st.markdown("### 🧫 Culturas & Hemoculturas e Resultados")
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
                        "Data da coleta/resultado",
                        value=date.today(),
                        key=f"data_cultura_{paciente['id']}"
                    )

                paciente["exames_culturas"] = st.text_area(
                    "Registre culturas e hemoculturas (amostra/sítio, data, status/parciais, agente isolado e TSA/sensibilidade):",
                    value=paciente.get("exames_culturas", ""),
                    height=145,
                    placeholder="Ex.: 14/12/2026 - Hemocultura (2 amostras - periférica e CVC): Em andamento (48h) | Urocultura: Negativa | Secreção abdominal: Klebsiella pneumoniae ESBL (sensível a meropenem)...",
                    key=f"culturas_area_{paciente['id']}"
                )
                if st.button("➕ Inserir Linha de Cultura / Hemocultura", key=f"btn_ins_cultura_{paciente['id']}"):
                    dt_c = data_cultura.strftime("%d/%m/%Y")
                    prefixo_c = f"[{dt_c} - {tipo_cultura}]: Coleta em {dt_c} | Resultado: "
                    atual_c = (paciente.get("exames_culturas") or "").strip()
                    paciente["exames_culturas"] = f"{atual_c}\n{prefixo_c}" if atual_c else prefixo_c
                    salvar_dados(dados)
                    st.rerun()

            paciente["exames"] = st.text_area(
                "Interconsultas, Imagem, Anatomopatológico e Observações Complementares:",
                value=paciente.get("exames", ""),
                height=110,
                key=f"exames_outros_{paciente['id']}"
            )

            col_ex_b1, col_ex_b2 = st.columns(2)
            with col_ex_b1:
                if st.button("💾 Salvar Gasometrias, Laboratório, Culturas e Interconsultas", key=f"btn_save_exames_{paciente['id']}"):
                    salvar_dados(dados)
                    st.success("Registros salvos no Supabase!")
            with col_ex_b2:
                if st.button("🔍 Interpretar Gasometrias, Exames & Culturas com Referências", key=f"btn_interp_exames_{paciente['id']}"):
                    with st.spinner("Interpretando gasometrias, exames e culturas..."):
                        prompt_exame = f"""
                        Atue como preceptor clínico. Interprete separadamente:
                        1. GASOMETRIAS (respeitando se são arteriais ou venosas)
                        2. EXAMES LABORATORIAIS
                        3. CULTURAS & HEMOCULTURAS E RESULTADOS (avaliando relevância clínica, cobertura antimicrobiana e desfecho/pendências)
                        4. INTERCONSULTAS / OUTROS EXAMES
                        Correlacione com o quadro clínico, priorize as referências fornecidas e cite a fonte quando aplicável.

                        QUADRO CLÍNICO: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
                        REGISTROS: {combinar_exames_para_analise(paciente)}
                        REFERÊNCIAS: {dados.get('referencias_texto', 'Nenhuma referência cadastrada.')[:15000]}
                        """
                        res_exame = gerar_resposta_gemini(prompt_exame)
                        if res_exame:
                            st.markdown(res_exame)

            st.divider()
            st.markdown("### 📈 Curva Evolutiva por Data")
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
                if st.button("➕ Adicionar à Curva", key=f"btn_add_curva_{paciente['id']}"):
                    num = parsear_numero(valor_exame)
                    if nome_exame.strip() and num is not None:
                        paciente["exames_serie"].append({
                            "exame": nome_exame.strip(),
                            "valor": num,
                            "data": data_exame.isoformat(),
                            "unidade": unid_exame.strip()
                        })
                        salvar_dados(dados)
                        st.success("Ponto adicionado à curva!")
                        st.rerun()
                    else:
                        st.warning("Informe o nome do exame/parâmetro e um valor numérico válido.")
            with b2:
                if st.button("⚡ Puxar Gasometrias & Laboratório do Texto", key=f"btn_puxar_ex_{paciente['id']}"):
                    texto_fonte = (
                        f"GASOMETRIAS:\n{paciente.get('exames_gasometrias', '')}\n\n"
                        f"EXAMES LABORATORIAIS:\n{paciente.get('exames_laboratoriais', '')}\n\n"
                        f"EVOLUÇÕES:\n{paciente.get('evolucao_livre', '')}\n\n"
                        f"ADMISSÃO:\n{paciente.get('admissao', '')}"
                    )
                    if texto_fonte.strip():
                        with st.spinner("Extraindo gasometrias, exames laboratoriais e datas..."):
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
                                        salvar_dados(dados)
                                        st.success(f"{adicionados} registro(s) extraído(s) e salvo(s)!")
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
                        tendencia = f"⬆️ Aumentando ({diff:+.2f}{sufixo_unid}{pct} do 1º ao último)"
                    elif diff < 0:
                        pct = f" ({(diff / primeiro_val) * 100:+.1f}%)" if primeiro_val != 0 else ""
                        tendencia = f"⬇️ Diminuindo ({diff:+.2f}{sufixo_unid}{pct} do 1º ao último)"
                    else:
                        tendencia = "➡️ Estável (sem variação entre 1º e último)"

                    m1, m2, m3 = st.columns(3)
                    m1.metric("Último valor", f"{ultimo_val:g}{sufixo_unid}")
                    m2.metric("Variação no período", f"{diff:+g}{sufixo_unid}" if len(sub_df) > 1 else "—")
                    m3.markdown(f"**Tendência:**\n{tendencia}")

                    chart_df = sub_df.set_index("data_dt")[["valor_num"]].rename(columns={"valor_num": ex_sel})
                    st.line_chart(chart_df, height=280)

                    sub_df["var_anterior"] = sub_df["valor_num"].diff()
                    sub_df["direcao"] = sub_df["var_anterior"].apply(
                        lambda x: "— (inicial)" if pd.isna(x) else ("⬆️ Subiu" if x > 0 else ("⬇️ Caiu" if x < 0 else "➡️ Manteve"))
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
                        salvar_dados(dados)
                        st.rerun()

        with aba4:
            st.markdown("### 📝 Prescrição Separada por Item")

            with st.container(border=True):
                st.markdown("**🥗 Dieta do Paciente**")
                paciente["presc_dieta"] = st.text_area(
                    "Tipo de dieta, consistência, via e aceitação:",
                    value=paciente.get("presc_dieta", ""),
                    height=95,
                    key=f"p_dieta_{paciente['id']}"
                )

            col_h1, col_h2 = st.columns(2)
            with col_h1:
                with st.container(border=True):
                    st.markdown("**💧 Hidratação**")
                    paciente["presc_hidratacao"] = st.text_area(
                        "Hidratação venosa / manutenção / reposição:",
                        value=paciente.get("presc_hidratacao", ""),
                        height=105,
                        key=f"p_hidra_{paciente['id']}"
                    )
            with col_h2:
                with st.container(border=True):
                    st.markdown("**🔌 Acessos, Balanço Hídrico, Diurese e Dejeções**")
                    paciente["presc_acessos_bh"] = st.text_area(
                        "Acessos (CVC, periférico, SNE, SVD), balanço hídrico, diurese e dejeções:",
                        value=paciente.get("presc_acessos_bh", ""),
                        height=105,
                        key=f"p_acessos_bh_{paciente['id']}"
                    )

            col_m1, col_m2, col_m3 = st.columns(3)
            with col_m1:
                with st.container(border=True):
                    st.markdown("**💊 Medicamentos Contínuos**")
                    paciente["presc_med_continuos"] = st.text_area(
                        "Uso contínuo / vasoativos / manutenção:",
                        value=paciente.get("presc_med_continuos", ""),
                        height=130,
                        key=f"p_med_cont_{paciente['id']}"
                    )
            with col_m2:
                with st.container(border=True):
                    st.markdown("**🩺 Medicamentos Sintomáticos**")
                    paciente["presc_med_sintomaticos"] = st.text_area(
                        "Analgésicos, antitérmicos, antieméticos, etc.:",
                        value=paciente.get("presc_med_sintomaticos", ""),
                        height=130,
                        key=f"p_med_sint_{paciente['id']}"
                    )
            with col_m3:
                with st.container(border=True):
                    st.markdown("**🦠 Antimicrobianos**")
                    paciente["presc_antimicrobianos"] = st.text_area(
                        "Antibióticos, antifúngicos, antivirais (dose e dia):",
                        value=paciente.get("presc_antimicrobianos", ""),
                        height=130,
                        key=f"p_med_atb_{paciente['id']}"
                    )

            with st.container(border=True):
                st.markdown("**🛡️ Profilaxias**")
                paciente["presc_profilaxias"] = st.text_area(
                    "Profilaxia TEV, úlcera de estresse/LAMG, profilaxias infecciosas:",
                    value=paciente.get("presc_profilaxias", ""),
                    height=95,
                    key=f"p_prof_{paciente['id']}"
                )

            col_pb1, col_pb2, col_pb3 = st.columns([1.2, 1.5, 1.2])
            with col_pb1:
                if st.button("💾 Salvar Prescrição", key=f"btn_save_presc_{paciente['id']}"):
                    salvar_dados(dados)
                    st.success("Prescrição salva no Supabase!")
            with col_pb2:
                if st.button("💊 Analisar Prescrição com Referências", key=f"btn_analisar_presc_{paciente['id']}"):
                    with st.spinner("Analisando prescrição por item..."):
                        prompt_presc = f"""
                        Analise a prescrição estruturada abaixo de forma separada para cada item preenchido:
                        - Dieta
                        - Hidratação
                        - Acessos, balanço hídrico, diurese e dejeções
                        - Medicamentos contínuos
                        - Medicamentos sintomáticos
                        - Antimicrobianos
                        - Profilaxias
                        Para os medicamentos, inclua explicação sintética, mecanismo de ação, justificativa no caso e monitorização, citando as referências fornecidas quando aplicável.

                        CASO: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
                        PRESCRIÇÃO:
                        {combinar_prescricao_para_analise(paciente)}
                        REFERÊNCIAS: {dados.get('referencias_texto', '')[:12000]}
                        """
                        res_presc = gerar_resposta_gemini(prompt_presc)
                        if res_presc:
                            st.markdown(res_presc)
            with col_pb3:
                conf_presc_key = f"conf_limp_presc_{paciente['id']}"
                if not st.session_state.get(conf_presc_key):
                    if st.button("🗑️ Limpar Prescrição", key=f"btn_limp_presc_{paciente['id']}"):
                        st.session_state[conf_presc_key] = True
                        st.rerun()
                else:
                    if st.button("⚠️ Confirmar Limpeza", key=f"btn_conf_limp_presc_{paciente['id']}", type="primary"):
                        for k in [
                            "prescricao", "presc_dieta", "presc_hidratacao", "presc_acessos_bh",
                            "presc_hidratacao_acessos", "presc_med_continuos", "presc_med_sintomaticos",
                            "presc_antimicrobianos", "presc_medicamentos", "presc_profilaxias"
                        ]:
                            paciente[k] = ""
                        st.session_state[conf_presc_key] = False
                        salvar_dados(dados)
                        st.success("Prescrição limpa!")
                        st.rerun()
                    if st.button("Cancelar", key=f"btn_canc_limp_presc_{paciente['id']}"):
                        st.session_state[conf_presc_key] = False
                        st.rerun()

        with aba5:
            paciente["procedimentos"] = st.text_area(
                "Procedimentos Realizados e Observações:",
                value=paciente.get("procedimentos", ""),
                height=150,
                key=f"proc_{paciente['id']}"
            )
            novas_fotos = st.file_uploader(
                "Enviar novas fotos (lesões, lâminas, ECG, imagens)",
                type=["png", "jpg", "jpeg"],
                accept_multiple_files=True,
                key=f"fotos_{paciente['id']}"
            )
            if st.button("Salvar Procedimentos e Fotos", key=f"btn_save_proc_{paciente['id']}"):
                if novas_fotos:
                    for foto in novas_fotos:
                        caminho = upload_foto_supabase(foto, paciente["id"])
                        paciente["fotos"].append({"caminho": caminho, "nome": foto.name})
                salvar_dados(dados)
                st.success("Procedimentos e fotos salvos no Supabase!")

            if paciente["fotos"]:
                st.markdown("**Fotos salvas na nuvem:**")
                cols = st.columns(3)
                for idx, item in enumerate(paciente["fotos"]):
                    url = obter_url_foto(item["caminho"])
                    if url:
                        cols[idx % 3].image(url, caption=item.get("nome", "Foto"), use_container_width=True)

        with aba6:
            st.write("A síntese só é gerada quando você clicar no botão abaixo.")
            if st.button("✨ Gerar Síntese Final para Estudo", key=f"btn_sintese_{paciente['id']}"):
                with st.spinner("Gerando síntese para estudo..."):
                    prompt_sintese = f"""
                    Elabore uma Síntese Clínica para estudo médico deste caso, contendo:
- Resumo Executivo
- Raciocínio Diagnóstico e Diagnósticos Diferenciais
- Fisiopatologia e Correlação com Exames, Gasometrias e Culturas
- Racional Terapêutico (Dieta, Hidratação, Acessos/BH/Diurese/Dejeções, Medicamentos Contínuos/Sintomáticos/Antimicrobianos, Profilaxias)
- Pontos-Chave para Estudo / Prova

                    ADMISSÃO: {paciente.get('admissao', '')}
                    EVOLUÇÃO: {paciente.get('evolucao_livre', '')}
                    EXAMES, GASOMETRIAS E CULTURAS: {combinar_exames_para_analise(paciente)}
                    PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
                    PROCEDIMENTOS: {paciente.get('procedimentos', '')}
                    REFERÊNCIAS: {dados.get('referencias_texto', '')[:15000]}
                    """
                    res_sintese = gerar_resposta_gemini(prompt_sintese)
                    if res_sintese:
                        paciente["sintese"] = res_sintese
                        salvar_dados(dados)

            if paciente.get("sintese"):
                st.markdown(paciente["sintese"])

        with aba7:
            st.markdown("### 🧠 Síntese Clínica — Mnemônico **CASO**")
            st.caption("**C** — Clínica do paciente | **A** — Achados complementares | **S** — Suporte terapêutico | **O** — Origem da doença")

            col_cs1, col_cs2, col_cs3 = st.columns([1.6, 1.5, 1.4])
            with col_cs1:
                if st.button("✨ Gerar Síntese CASO com IA e Referências", key=f"btn_gerar_caso_{paciente['id']}"):
                    with st.spinner("Estruturando síntese no mnemônico CASO..."):
                        prompt_caso_mnemonico = f"""
                        Elabore uma síntese clínica estruturada rigorosamente no mnemônico **CASO**:
                        - **C — CLÍNICA DO PACIENTE** (Identificação, HDA sintética, comorbidades, cirurgias prévias e evolução clínica)
                        - **A — ACHADOS COMPLEMENTARES** (laboratório, hepatograma/coagulação, marcadores tumorais, sorologias, imagem, anatomopatológico e tendências)
                        - **S — SUPORTE TERAPÊUTICO** (procedimentos realizados, prescrição vigente, condutas recentes e interconsultas)
                        - **O — ORIGEM DA DOENÇA** (fisiopatologia, classificação/estadiamento, achados concomitantes e raciocínio teórico embasado nas referências fornecidas)

                        IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                        ADMISSÃO: {paciente.get('admissao', '')}
                        EVOLUÇÕES: {paciente.get('evolucao_livre', '')}
                        EXAMES, GASOMETRIAS E CULTURAS: {combinar_exames_para_analise(paciente)}
                        PRESCRIÇÃO: {combinar_prescricao_para_analise(paciente)}
                        PROCEDIMENTOS: {paciente.get('procedimentos', '')}
                        REFERÊNCIAS: {dados.get('referencias_texto', 'Nenhuma referência cadastrada.')[:15000]}
                        """
                        res_c = gerar_resposta_gemini(prompt_caso_mnemonico)
                        if res_c:
                            paciente["sintese_caso"] = res_c.strip()
                            salvar_dados(dados)
                            st.rerun()

            with col_cs2:
                if st.button("📋 Carregar Modelo Rena (CASO)", key=f"btn_mod_rena_{paciente['id']}"):
                    paciente["sintese_caso"] = MODELO_CASO_RENA
                    salvar_dados(dados)
                    st.rerun()

            with col_cs3:
                caso_vis_key = f"caso_ocultar_prev_{paciente['id']}"
                st.session_state.setdefault(caso_vis_key, False)
                rot_caso = "🔼 Mostrar Prévia" if st.session_state[caso_vis_key] else "🔽 Minimizar Prévia"
                if st.button(rot_caso, key=f"btn_min_caso_{paciente['id']}"):
                    st.session_state[caso_vis_key] = not st.session_state[caso_vis_key]
                    st.rerun()

            if paciente.get("sintese_caso") and not st.session_state[caso_vis_key]:
                with st.container(border=True):
                    st.markdown(paciente["sintese_caso"])

            paciente["sintese_caso"] = st.text_area(
                "Editar / complementar Síntese CASO:",
                value=paciente.get("sintese_caso", ""),
                height=260,
                key=f"txt_sintese_caso_{paciente['id']}"
            )
            if st.button("💾 Salvar Síntese CASO", key=f"btn_save_caso_{paciente['id']}"):
                salvar_dados(dados)
                st.success("Síntese CASO salva no Supabase!")
