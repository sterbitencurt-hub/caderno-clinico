import streamlit as st
import json
import os
from datetime import datetime
from pypdf import PdfReader
from google import genai

# Configuração da página
st.set_page_config(page_title="Caderno Clínico 3.0", layout="wide")

# --- SEGURANÇA: SENHA DE ACESSO ÚNICO ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("🔒 Caderno Clínico — Acesso Restrito")
    senha = st.text_input("Digite sua senha pessoal:", type="password")
    if st.button("Entrar"):
        # A senha real ficará guardada nos "Secrets" do Streamlit Cloud
        if senha == st.secrets.get("SENHA_ACESSO", "30150553"):
            st.session_state.autenticado = True
            st.rerun()
        else:
            st.error("Senha incorreta.")
    st.stop()

# Conectar à IA (Gemini) usando a chave salva nos Secrets
client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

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

# --- ARMAZENAMENTO SIMPLES EM ARQUIVO (Pode ser migrado para Supabase depois) ---
DB_FILE = "pacientes_db.json"

def carregar_dados():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"pacientes": [], "referencias_texto": ""}

def salvar_dados(dados):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)

dados = carregar_dados()

# --- BARRA LATERAL: NAVEGAÇÃO E REFERÊNCIAS ---
with st.sidebar:
    st.title("🩺 Caderno Clínico 3.0")
    ano = st.selectbox("Ano do Internato", list(ESTRUTURA_INTERNATO.keys()))
    rodizio = st.selectbox("Rodízio", list(ESTRUTURA_INTERNATO[ano].keys()))
    subrodizio = st.selectbox("Sub-rodízio", ESTRUTURA_INTERNATO[ano][rodizio])
    
    st.divider()
    menu = st.radio("Navegação", ["📋 Meus Pacientes", "📚 Minhas Referências (PDF/Links)", "📥 Importar do Google Docs"])

# --- TELA 1: BIBLIOTECA DE REFERÊNCIAS ---
if menu == "📚 Minhas Referências (PDF/Links)":
    st.header("📚 Base de Referências Científicas")
    st.write("Suba PDFs de diretrizes/artigos ou cole links. A IA usará esse conteúdo para interpretar exames e explicar condutas.")
    
    pdfs = st.file_uploader("Upload de PDFs (Diretrizes, Livros, Artigos)", type=["pdf"], accept_multiple_files=True)
    links = st.text_area("Links científicos de referência (um por linha)")
    
    if st.button("Salvar Referências na Base"):
        texto_extraido = dados.get("referencias_texto", "")
        if pdfs:
            for pdf in pdfs:
                reader = PdfReader(pdf)
                texto_extraido += f"\n--- FONTE PDF: {pdf.name} ---\n"
                for page in reader.pages[:15]: # Lê as primeiras 15 páginas por vez
                    texto_extraido += page.extract_text() or ""
        if links:
            texto_extraido += f"\n--- LINKS DE REFERÊNCIA ---\n{links}\n"
        
        dados["referencias_texto"] = texto_extraido
        salvar_dados(dados)
        st.success("Referências salvas e indexadas com sucesso!")

# --- TELA 2: IMPORTAR CASOS ANTIGOS DO GOOGLE DOCS ---
elif menu == "📥 Importar do Google Docs":
    st.header("📥 Importar Caso do Google Docs")
    st.info("No Google Docs, copie o texto do seu caso antigo (Ctrl+A, Ctrl+C) e cole abaixo. A IA vai organizar nos campos do prontuário.")
    texto_docs = st.text_area("Cole aqui o texto do Google Docs:", height=250)
    
    if st.button("Organizar e Salvar Paciente"):
        if texto_docs:
            prompt = f"""
            Extraia os dados clínicos deste texto do Google Docs e retorne APENAS um JSON válido com as chaves:
            "identificacao" (iniciais, idade, leito), "admissao" (QP, HMA, antecedentes, exame físico),
            "evolucoes" (texto das evoluções), "exames" (exames citados), "prescricao" (medicamentos citados), "procedimentos" (procedimentos).
            Texto: {texto_docs}
            """
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            limpo = resp.text.replace("```json", "").replace("```", "").strip()
            try:
                estruturado = json.loads(limpo)
                novo_paciente = {
                    "id": str(len(dados["pacientes"]) + 1),
                    "ano": ano,
                    "rodizio": rodizio,
                    "subrodizio": subrodizio,
                    "identificacao": estruturado.get("identificacao", "Paciente Importado"),
                    "admissao": estruturado.get("admissao", ""),
                    "evolucao_livre": estruturado.get("evolucoes", ""),
                    "exames": estruturado.get("exames", ""),
                    "prescricao": estruturado.get("prescricao", ""),
                    "procedimentos": estruturado.get("procedimentos", ""),
                    "sintese": ""
                }
                dados["pacientes"].append(novo_paciente)
                salvar_dados(dados)
                st.success("Caso importado e organizado! Vá para 'Meus Pacientes' para visualizar.")
            except Exception as e:
                st.error(f"Não foi possível estruturar automaticamente: {e}")

# --- TELA 3: LISTA DE PACIENTES E FICHA CLÍNICA ---
else:
    st.header(f"{ano} › {rodizio} › {subrodizio}")
    
    # Filtrar pacientes deste sub-rodízio
    pacientes_filtrados = [
        p for p in dados["pacientes"]
        if p["ano"] == ano and p["rodizio"] == rodizio and p["subrodizio"] == subrodizio
    ]
    
    # Botão para novo paciente
    with st.expander("➕ Cadastrar Novo Paciente neste Sub-rodízio"):
        novo_nome = st.text_input("Iniciais / Identificação e Leito (ex: J.S.M., 64a - Enf 2A, Leito 04)")
        if st.button("Criar Ficha"):
            if novo_nome:
                dados["pacientes"].append({
                    "id": str(datetime.now().timestamp()),
                    "ano": ano,
                    "rodizio": rodizio,
                    "subrodizio": subrodizio,
                    "identificacao": novo_nome,
                    "admissao": "",
                    "evolucao_livre": "",
                    "exames": "",
                    "prescricao": "",
                    "procedimentos": "",
                    "sintese": ""
                })
                salvar_dados(dados)
                st.rerun()

    if not pacientes_filtrados:
        st.info("Nenhum paciente cadastrado neste sub-rodízio ainda.")
    else:
        # Seleção do paciente clicando no nome
        nomes = [p["identificacao"] for p in pacientes_filtrados]
        selecionado_nome = st.selectbox("Selecione o paciente para abrir o prontuário:", nomes)
        paciente = next(p for p in pacientes_filtrados if p["identificacao"] == selecionado_nome)
        
        st.subheader(f"Prontuário: {paciente['identificacao']}")
        
        # 5 Seções organizadas dentro do paciente selecionado
        aba1, aba2, aba3, aba4, aba5 = st.tabs([
            "1. Admissão & Evolução",
            "2. Exames & Interconsultas",
            "3. Prescrições",
            "4. Procedimentos & Fotos",
            "5. Síntese para Estudo"
        ])
        
        with aba1:
            paciente["admissao"] = st.text_area("Dados Estruturados da Admissão (QP, HMA, AP, Exame Físico, HD):", value=paciente["admissao"], height=180)
            paciente["evolucao_livre"] = st.text_area("Evolução Diária (Espaço Livre):", value=paciente["evolucao_livre"], height=220)
            if st.button("Salvar Admissão e Evolução"):
                salvar_dados(dados)
                st.success("Salvo!")

        with aba2:
            paciente["exames"] = st.text_area("Resultados (Laboratório, Gasometria, Culturas, Imagem, Anatomopatológico):", value=paciente["exames"], height=180)
            arquivo_exame = st.file_uploader("Anexar PDF ou Imagem de Exame (opcional)", type=["pdf", "png", "jpg", "jpeg"], key="exame_up")
            
            if st.button("🔍 Interpretar Exames com Minhas Referências"):
                with st.spinner("Analisando exames com base nas suas fontes..."):
                    prompt_exame = f"""
                    Atue como um preceptor de Clínica Médica. Interprete os exames abaixo correlacionando com o quadro clínico do paciente.
                    Use prioritariamente as referências fornecidas pelo usuário (cite qual fonte usou).
                    
                    QUADRO CLÍNICO: {paciente['admissao']} | {paciente['evolucao_livre']}
                    EXAMES: {paciente['exames']}
                    REFERÊNCIAS DO USUÁRIO: {dados.get('referencias_texto', 'Nenhuma referência anexada ainda.')[:15000]}
                    """
                    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt_exame)
                    st.markdown(resp.text)
            if st.button("Salvar Exames"):
                salvar_dados(dados)
                st.success("Exames salvos!")

        with aba3:
            paciente["prescricao"] = st.text_area("Prescrição Médica Atual (cole ou digite os itens):", value=paciente["prescricao"], height=180)
            if st.button("💊 Analisar Prescrição (Mecanismo, Justificativa e Cuidados)"):
                with st.spinner("Analisando cada medicamento para o caso..."):
                    prompt_presc = f"""
                    Para cada medicamento da prescrição abaixo, gere uma ficha de estudo estruturada contendo:
                    1. Explicação sintética (para que serve)
                    2. Mecanismo de ação
                    3. Justificativa no caso clínico específico deste paciente
                    4. Principais cuidados, efeitos adversos e monitorização
                    
                    CASO DO PACIENTE: {paciente['admissao']} | {paciente['evolucao_livre']}
                    PRESCRIÇÃO: {paciente['prescricao']}
                    REFERÊNCIAS: {dados.get('referencias_texto', '')[:10000]}
                    """
                    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt_presc)
                    st.markdown(resp.text)
            if st.button("Salvar Prescrição"):
                salvar_dados(dados)
                st.success("Prescrição salva!")

        with aba4:
            paciente["procedimentos"] = st.text_area("Procedimentos Realizados e Observações:", value=paciente["procedimentos"], height=150)
            fotos = st.file_uploader("Upload de Fotos Clínicas / Lâminas / ECG:", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
            if fotos:
                cols = st.columns(3)
                for idx, foto in enumerate(fotos):
                    cols[idx % 3].image(foto, caption=foto.name, use_container_width=True)
            if st.button("Salvar Procedimentos"):
                salvar_dados(dados)
                st.success("Procedimentos salvos!")

        with aba5:
            st.write("A síntese só é gerada quando você clicar no botão abaixo, cruzando todo o prontuário com suas referências.")
            if st.button("✨ Gerar Síntese Final para Estudo"):
                with st.spinner("Gerando síntese clínica estruturada..."):
                    prompt_sintese = f"""
                    Crie uma Síntese Clínica completa para estudo médico deste caso, estruturada em:
                    - Resumo Executivo do Caso
                    - Raciocínio Diagnóstico e Diagnósticos Diferenciais
                    - Discussão Fisiopatológica e Correlação com Exames
                    - Racional Terapêutico (por que cada conduta foi tomada)
                    - Pontos-Chave de Prova / Aprendizado (baseado nas referências anexadas)
                    
                    ADMISSÃO: {paciente['admissao']}
                    EVOLUÇÃO: {paciente['evolucao_livre']}
                    EXAMES: {paciente['exames']}
                    PRESCRIÇÃO: {paciente['prescricao']}
                    PROCEDIMENTOS: {paciente['procedimentos']}
                    REFERÊNCIAS: {dados.get('referencias_texto', '')[:15000]}
                    """
                    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt_sintese)
                    paciente["sintese"] = resp.text
                    salvar_dados(dados)
            
            if paciente["sintese"]:
                st.markdown(paciente["sintese"])
