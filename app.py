import streamlit as st
import json
from datetime import datetime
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
ESTRUTURA_INTERNATO = {
    "1º Ano": {
        "Clínica Médica": ["Enfermaria 2A", "Enfermaria 2D", "Ambulatório", "Geral"],
        "Pediatria": ["Enfermaria", "Pronto Atendimento", "Ambulatório"],
        "Cirurgia": ["Enfermaria", "Centro Cirúrgico", "Ambulatório"],
        "Obstetrícia": ["Centro Obstétrico", "Enfermaria", "Pré-natal"],
        "Urgência e Emergência": ["Sala Vermelha", "Observação", "SAMU"],
        "MFC": ["UBS / ESF", "Visita Domiciliar"]
    },
    "2º Ano": {
        "Clínica Médica": ["Enfermaria", "Subespecialidades", "Ambulatório"],
        "Ginecologia": ["Enfermaria", "Ambulatório", "Centro Cirúrgico"],
        "Pediatria": ["Neonatologia", "Enfermaria", "Urgência"],
        "Cirurgia": ["Cirurgia Geral", "Especialidades"],
        "UTI": ["UTI Geral", "UTI Coronariana"],
        "Psiquiatria": ["Enfermaria", "CAPS / Ambulatório", "Emergência"]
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

def carregar_dados():
    resp = supabase.table("caderno_estado").select("dados").eq("id", "principal").execute()
    if resp.data and resp.data[0].get("dados"):
        dados = resp.data[0]["dados"]
        dados.setdefault("pacientes", [])
        dados.setdefault("referencias_texto", "")
        for p in dados["pacientes"]:
            p["identificacao"] = extrair_identificacao_limpa(p.get("identificacao", ""))
            for campo in ["admissao", "evolucao_livre", "exames", "prescricao", "procedimentos"]:
                if isinstance(p.get(campo), (dict, list)):
                    p[campo] = formatar_campo_clinico(p[campo])
            p.setdefault("fotos", [])
            p.setdefault("sintese", "")
            p.setdefault("interpretacao_caso", "")
        return dados
    return {"pacientes": [], "referencias_texto": ""}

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

dados = carregar_dados()

# --- BARRA LATERAL ---
with st.sidebar:
    st.title("🩺 Caderno Clínico 3.0")
    ano = st.selectbox("Ano do Internato", list(ESTRUTURA_INTERNATO.keys()))
    rodizio = st.selectbox("Rodízio", list(ESTRUTURA_INTERNATO[ano].keys()))
    subrodizio = st.selectbox("Sub-rodízio", ESTRUTURA_INTERNATO[ano][rodizio])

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
                            "interpretacao_caso": ""
                        }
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
                    "exames": "",
                    "prescricao": "",
                    "procedimentos": "",
                    "fotos": [],
                    "sintese": "",
                    "interpretacao_caso": ""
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

        st.subheader(f"Prontuário: {paciente['identificacao']}")

        col_res1, col_res2 = st.columns(2)
        with col_res1:
            renderizar_bloco_organizado("📌 Resumo da Admissão", paciente.get("admissao", ""))
        with col_res2:
            renderizar_bloco_organizado("🕒 Evoluções & Informações Registradas", paciente.get("evolucao_livre", ""))

        aba1, aba2, aba3, aba4, aba5 = st.tabs([
            "1. Admissão & Evolução",
            "2. Exames & Interconsultas",
            "3. Prescrições",
            "4. Procedimentos & Fotos",
            "5. Síntese para Estudo"
        ])

        with aba1:
            st.markdown("### Adicionar Nova Evolução ou Informação")
            nova_evolucao = st.text_area(
                "Escreva aqui uma nova evolução diária, conduta, intercorrência ou informação complementar:",
                placeholder="Ex.: 14/12/2026 — Paciente segue estável, sem novas intercorrências...",
                height=120,
                key=f"nova_evo_{paciente['id']}"
            )
            if st.button("➕ Adicionar Evolução ao Histórico", key=f"btn_add_evo_{paciente['id']}"):
                if nova_evolucao.strip():
                    data_hora = datetime.now().strftime("%d/%m/%Y %H:%M")
                    entrada = f"[{data_hora}] {nova_evolucao.strip()}"
                    atual = paciente.get("evolucao_livre", "").strip()
                    paciente["evolucao_livre"] = f"{atual}\n\n{entrada}" if atual else entrada
                    salvar_dados(dados)
                    st.success("Nova evolução adicionada e salva no Supabase!")
                    st.rerun()
                else:
                    st.warning("Digite alguma informação antes de adicionar.")

            st.divider()
            st.markdown("### Editar Admissão e Histórico Completo")
            paciente["admissao"] = st.text_area(
                "Admissão (QP, HMA, Antecedentes, Exame Físico, Hipóteses / Problemas):",
                value=paciente.get("admissao", ""),
                height=180,
                key=f"adm_{paciente['id']}"
            )
            paciente["evolucao_livre"] = st.text_area(
                "Histórico de Evoluções / Informações (editável):",
                value=paciente.get("evolucao_livre", ""),
                height=200,
                key=f"evo_hist_{paciente['id']}"
            )
            if st.button("💾 Salvar Admissão e Evoluções", key=f"btn_save_adm_{paciente['id']}"):
                salvar_dados(dados)
                st.success("Salvo no Supabase!")

            st.divider()
            st.markdown("### 🧠 Interpretação Clínica com as Referências Salvas")
            if st.button("🔍 Interpretar Caso com Minhas Referências", key=f"btn_interp_caso_{paciente['id']}"):
                with st.spinner("Correlacionando admissão, evoluções e suas referências..."):
                    prompt_caso = f"""
                    Atue como preceptor clínico de medicina interna/cirurgia.
                    Analise o caso clínico abaixo correlacionando admissão e evoluções/informações adicionadas.
                    Priorize e utilize ativamente as REFERÊNCIAS científicas fornecidas pela usuária, citando a fonte quando aplicável e sinalizando pontos que merecem atenção ou dados que ainda faltam para fechar condutas.

                    IDENTIFICAÇÃO: {paciente.get('identificacao', '')}
                    ADMISSÃO: {paciente.get('admissao', '')}
                    EVOLUÇÕES / INFORMAÇÕES: {paciente.get('evolucao_livre', '')}
                    EXAMES: {paciente.get('exames', '')}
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
            paciente["exames"] = st.text_area(
                "Exames e Interconsultas (Laboratório, Gasometria, Culturas, Imagem, Anatomopatológico):",
                value=paciente.get("exames", ""),
                height=180,
                key=f"exames_{paciente['id']}"
            )
            if st.button("🔍 Interpretar Exames com Minhas Referências", key=f"btn_interp_exames_{paciente['id']}"):
                with st.spinner("Interpretando exames com base nas suas referências..."):
                    prompt_exame = f"""
                    Atue como preceptor clínico. Interprete os exames correlacionando com o quadro clínico.
                    Priorize as referências fornecidas e cite a fonte quando aplicável.

                    QUADRO CLÍNICO: {paciente.get('admissao', '')} | {paciente.get('evolucao_livre', '')}
                    EXAMES: {paciente.get('exames', '')}
                    REFERÊNCIAS: {dados.get('referencias_texto', 'Nenhuma referência cadastrada.')[:15000]}
                    """
                    res_exame = gerar_resposta_gemini(prompt_exame)
                    if res_exame:
                        st.markdown(res_exame)
            if st.button("Salvar Exames", key=f"btn_save_exames_{paciente['id']}"):
                salvar_dados(dados)
                st.success("Exames salvos no Supabase!")

        with aba3:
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

        with aba4:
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

        with aba5:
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
