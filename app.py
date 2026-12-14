import streamlit as st
import json
import re
from datetime import datetime, date
import pandas as pd
from pypdf import PdfReader
from google import genai
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico 3.0", layout="wide")

MODELO_GEMINI = "gemini-3.5-flash-lite"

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
    """Garante lista estruturada de evoluções [{"id", "data_hora", "texto"}] a partir de evolucao_livre."""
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
            p.setdefault("interpretacao_caso", "")
            p.setdefault("resumo_evolucoes", "")
            p.setdefault("exames_serie", [])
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
    try:
        resp = client.models.generate_content(model=MODELO_GEMINI, contents=prompt)
        return resp.text or ""
    except Exception as e:
        st.error(f"Erro ao consultar o Gemini: {e}")
        return None

def renderizar_bloco_organizado(titulo, texto):
    with st.container(border=True):
        st.markdown(f"**{titulo}**")
        if texto and texto.strip():
            for linha in texto.strip().splitlines():
                linha_limpa = linha.strip()
                if not linha_limpa:
                    continue
                if ":" in linha_limpa and not linha_limpa.startswith(("•", "-", "*")):
                    chave, resto = linha_limpa.split(":", 1)
                    st.markdown(f"- **{chave.strip()}:** {resto.strip()}")
                else:
                    st.markdown(linha_limpa)
        else:
            st.caption("Sem informações registradas ainda.")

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
                            "exames": formatar_campo_clinico(estruturado.get("exames", "")),
                            "prescricao": formatar_campo_clinico(estruturado.get("prescricao", "")),
                            "procedimentos": formatar_campo_clinico(estruturado.get("procedimentos", "")),
                            "fotos": [],
                            "sintese": "",
                            "interpretacao_caso": "",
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
                    "prescricao": "",
                    "procedimentos": "",
                    "fotos": [],
                    "sintese": "",
                    "interpretacao_caso": "",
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
        paciente.setdefault("resumo_evolucoes", "")
        paciente.setdefault("exames_serie", [])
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

        renderizar_bloco_organizado("📌 Resumo da Admissão", paciente.get("admissao", ""))

        aba1, aba2, aba3, aba4, aba5, aba6 = st.tabs([
            "1. Admissão",
            "2. Evoluções",
            "3. Exames, Gasometrias & Curva",
            "4. Prescrições",
            "5. Procedimentos & Fotos",
            "6. Síntese para Estudo"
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
                    EXAMES/GASOMETRIAS: {paciente.get('exames', '')}
                    PRESCRIÇÃO: {paciente.get('prescricao', '')}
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
                placeholder="Ex.: 14/12/2026 — Paciente lúcido, normotenso, sem novas queixas...",
                height=110,
                key=f"nova_evo_{paciente['id']}"
            )
            if st.button("➕ Adicionar Evolução", key=f"btn_add_evo_{paciente['id']}"):
                if nova_evolucao.strip():
                    data_hora = datetime.now().strftime("%d/%m/%Y %H:%M")
                    paciente["evolucoes_lista"].append({
                        "id": f"evo_{datetime.utcnow().timestamp()}".replace(".", "_"),
                        "data_hora": data_hora,
                        "texto": nova_evolucao.strip()
                    })
                    sincronizar_texto_evolucoes(paciente)
                    salvar_dados(dados)
                    st.success("Evolução adicionada!")
                    st.rerun()
                else:
                    st.warning("Digite o texto da evolução antes de adicionar.")

            st.divider()
            st.markdown("### 🕒 Evoluções Registradas (Editar ou Excluir)")
            if not paciente["evolucoes_lista"]:
                st.info("Nenhuma evolução registrada ainda para este paciente.")
            else:
                for idx, evo in enumerate(paciente["evolucoes_lista"]):
                    eid = evo.get("id", f"idx_{idx}")
                    with st.container(border=True):
                        st.markdown(f"**{evo.get('data_hora', 'Registro')}**")
                        texto_editado = st.text_area(
                            "Texto da evolução",
                            value=evo.get("texto", ""),
                            height=95,
                            key=f"edit_evo_{paciente['id']}_{eid}",
                            label_visibility="collapsed"
                        )
                        c_ed, c_ex = st.columns([1, 1])
                        with c_ed:
                            if st.button("💾 Salvar Edição", key=f"btn_ed_evo_{paciente['id']}_{eid}"):
                                if texto_editado.strip():
                                    paciente["evolucoes_lista"][idx]["texto"] = texto_editado.strip()
                                    sincronizar_texto_evolucoes(paciente)
                                    salvar_dados(dados)
                                    st.success("Evolução atualizada!")
                                    st.rerun()
                        with c_ex:
                            if st.button("🗑️ Excluir Evolução", key=f"btn_del_evo_{paciente['id']}_{eid}"):
                                paciente["evolucoes_lista"].pop(idx)
                                sincronizar_texto_evolucoes(paciente)
                                salvar_dados(dados)
                                st.success("Evolução excluída!")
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
            st.markdown("### 🧪 Exames, Gasometrias & Interconsultas")
            paciente["exames"] = st.text_area(
                "Registre exames laboratoriais, gasometrias (arterial/venosa), culturas, imagem e interconsultas:",
                value=paciente.get("exames", ""),
                height=170,
                key=f"exames_{paciente['id']}"
            )
            col_ex_b1, col_ex_b2 = st.columns(2)
            with col_ex_b1:
                if st.button("💾 Salvar Exames e Gasometrias", key=f"btn_save_exames_{paciente['id']}"):
                    salvar_dados(dados)
                    st.success("Exames e gasometrias salvos no Supabase!")
            with col_ex_b2:
                if st.button("🔍 Interpretar Exames & Gasometrias com Referências", key=f"btn_interp_exames_{paciente['id']}"):
                    with st.spinner("Interpretando exames e gasometrias..."):
                        prompt_exame = f"""
                        Atue como preceptor clínico. Interprete os exames laboratoriais, gasometrias e interconsultas correlacionando com o quadro clínico.
                        Priorize as referências fornecidas e cite a fonte quando aplicável.

                        QUADRO CLÍNICO: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
                        EXAMES E GASOMETRIAS: {paciente.get('exames', '')}
                        REFERÊNCIAS: {dados.get('referencias_texto', 'Nenhuma referência cadastrada.')[:15000]}
                        """
                        res_exame = gerar_resposta_gemini(prompt_exame)
                        if res_exame:
                            st.markdown(res_exame)

            st.divider()
            st.markdown("### 📈 Curva Evolutiva por Data (Laboratório e Gasometrias)")
            st.write("Adicione valores numéricos com data (ex.: Hb, Creatinina, PCR, Lactato, pH, pCO2, pO2, HCO3, BE, SatO2) ou puxe direto dos exames e evoluções.")

            c1, c2, c3, c4 = st.columns([2, 1.5, 1.5, 1])
            with c1:
                nome_exame = st.text_input("Exame / Parâmetro", placeholder="Ex.: Lactato, pH, HCO3, Hb", key=f"nome_ex_{paciente['id']}")
            with c2:
                valor_exame = st.text_input("Valor numérico", placeholder="Ex.: 7.38 ou 1.8", key=f"val_ex_{paciente['id']}")
            with c3:
                data_exame = st.date_input("Data", value=date.today(), key=f"data_ex_{paciente['id']}")
            with c4:
                unid_exame = st.text_input("Unidade", placeholder="mmol/L, mEq/L...", key=f"unid_ex_{paciente['id']}")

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
                if st.button("⚡ Puxar Exames & Gasometrias do Texto", key=f"btn_puxar_ex_{paciente['id']}"):
                    texto_fonte = (
                        f"EXAMES E GASOMETRIAS:\n{paciente.get('exames', '')}\n\n"
                        f"EVOLUÇÕES:\n{paciente.get('evolucao_livre', '')}\n\n"
                        f"ADMISSÃO:\n{paciente.get('admissao', '')}"
                    )
                    if texto_fonte.strip():
                        with st.spinner("Extraindo exames laboratoriais, gasometrias e datas..."):
                            prompt_ext = f"""
                            Extraia do texto abaixo exames laboratoriais, parâmetros gasométricos (ex.: pH, pCO2, pO2, HCO3, BE, Lactato, SatO2) e outros valores numéricos com data (se não houver data explícita, use "{date.today().isoformat()}").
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
                                        st.info("Nenhum exame ou gasometria numérico com data foi encontrado.")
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
                    ex_sel = st.selectbox("Selecione o exame/gasometria para ver a curva:", exames_disp, key=f"sel_curva_{paciente['id']}")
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
            paciente["prescricao"] = st.text_area(
                "Prescrição Médica Atual:",
                value=paciente.get("prescricao", ""),
                height=180,
                key=f"presc_{paciente['id']}"
            )
            if st.button("💊 Analisar Prescrição", key=f"btn_analisar_presc_{paciente['id']}"):
                with st.spinner("Analisando medicamentos..."):
                    prompt_presc = f"""
                    Para cada medicamento da prescrição abaixo, apresente de forma clara:
1. Explicação sintética (para que serve)
2. Mecanismo de ação
3. Justificativa no caso clínico
4. Principais cuidados e monitorização

                    CASO: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
                    PRESCRIÇÃO: {paciente.get('prescricao', '')}
                    REFERÊNCIAS: {dados.get('referencias_texto', '')[:10000]}
                    """
                    res_presc = gerar_resposta_gemini(prompt_presc)
                    if res_presc:
                        st.markdown(res_presc)
            if st.button("Salvar Prescrição", key=f"btn_save_presc_{paciente['id']}"):
                salvar_dados(dados)
                st.success("Prescrição salva no Supabase!")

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
- Fisiopatologia e Correlação com Exames
- Racional Terapêutico
- Pontos-Chave para Estudo / Prova

                    ADMISSÃO: {paciente.get('admissao', '')}
                    EVOLUÇÃO: {paciente.get('evolucao_livre', '')}
                    EXAMES: {paciente.get('exames', '')}
                    PRESCRIÇÃO: {paciente.get('prescricao', '')}
                    PROCEDIMENTOS: {paciente.get('procedimentos', '')}
                    REFERÊNCIAS: {dados.get('referencias_texto', '')[:15000]}
                    """
                    res_sintese = gerar_resposta_gemini(prompt_sintese)
                    if res_sintese:
                        paciente["sintese"] = res_sintese
                        salvar_dados(dados)

            if paciente.get("sintese"):
                st.markdown(paciente["sintese"])
