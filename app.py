import hashlib
import html
import unicodedata
import json
import re
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from supabase import create_client

st.set_page_config(page_title="Caderno Clínico", layout="wide")

# Cronograma de videoaulas: área -> [bloco, assunto, aulas]
CRONOGRAMA = {
    'Cardiologia': [
        ['CAR 1', 'Arritmias I (Taquiarritmias)', ['Videoaulas: CONDUTA DA FIBRILAÇÃO E FLUTTER ATRIAL', 'Videoaulas: CONDUTA TAQUI SUPRAVENTRICULAR', 'Videoaulas: CONDUTA TAQUI VENTRICULAR', 'Videoaulas: DIAGNÓSTICO DAS TAQUIARRITMIAS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO AO ECG', 'Bônus: BLOQUEIOS DE RAMO', 'No Papo: Arritmias I (Taquiarritmias)', 'Resumo: Miniaula - Arritmias I (Taquiarritmias)']],
        ['CAR 1', 'Arritmias II (Bradiarritmias) / PCR', ['Videoaulas: BRADIARRITMIAS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PCR', 'Bônus: MARCA-PASSO CONCEITOS BÁSICOS', 'Bônus: MARCA-PASSO FUNCIONAMENTO DO MARCA-PASSO DEFINITIVO', 'Bônus: SÍNCOPE', 'No Papo: Arritmias II (Bradiarritmias) / PCR', 'Resumo: Miniaula - Arritmias II (Bradiarritmias) / PCR']],
        ['CAR 2', 'Insuficiência Cardíaca', ['Videoaulas: AULA ESPECIAL CHOQUE - MONITORIZAÇÃO HEMODINÂMICA E PERFUSIONAL', 'Videoaulas: AULA ESPECIAL CHOQUE - TRATAMENTO', 'Videoaulas: AULA ESPECIAL INSUFICIÊNCIA CARDÍACA AGUDA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INSUFICIÊNCIA CARDÍACA - PARTE 1', 'Videoaulas: INSUFICIÊNCIA CARDÍACA - PARTE 2', 'Bônus: CARDIOMIOPATIA DE ESTRESSE (TAKOTSUBO)', 'Bônus: CARDIOMIOPATIA DILATADA', 'Bônus: CARDIOMIOPATIA HIPERTRÓFICA', 'Bônus: CARDIOMIOPATIA RESTRITIVA', 'Bônus: CHOQUE EM PEDIATRIA', 'Bônus: HIPERTENSÃO PULMONAR', 'No Papo: Insuficiência Cardíaca', 'Resumo: Miniaula - Insuficiência Cardíaca']],
        ['CAR 2', 'Hipertensão Arterial Sistêmica / Crise Hipertensiva', ['Videoaulas: CRISE HIPERTENSIVA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HIPERTENSÃO ARTERIAL SISTÊMICA', 'Videoaulas: HIPERTENSÃO SECUNDÁRIA', 'No Papo: Hipertensão Arterial Sistêmica / Crise Hipertensiva']],
        ['CAR 2', 'Valvopatias', ['Videoaulas: CONCEITOS INICIAIS', 'Videoaulas: ESTENOSE AÓRTICA', 'Videoaulas: ESTENOSE MITRAL', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INSUFICIÊNCIA AÓRTICA', 'Videoaulas: INSUFICIÊNCIA MITRAL', 'No Papo: Valvopatias', 'Resumo: Miniaula - Valvopatias']],
        ['CAR 3', 'Doença Arterial Coronariana IAM e Angina', ['Videoaulas: 5ª DEFINIÇÃO UNIVERSAL DO INFARTO DO MIOCÁRDIO ATUALIZAÇÕES 2026', 'Videoaulas: DOENÇA ARTERIAL CORONARIANA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: SÍNDROMES CORONARIANAS AGUDAS', 'Bônus: COMPLICAÇÕES PÓS-IAM', 'Bônus: PERICARDIOPATIAS', 'No Papo: Doença Arterial Coronariana IAM e Angina', 'Resumo: Miniaula - Doença Arterial Coronariana IAM e Angina']],
    ],
    'Anatomia': [
        ['ANAT 1', 'Anatomia', ['Videoaulas: ANATOMIA DA ADRENAL', 'Videoaulas: ANATOMIA DA HIPÓFISE E HIPOTÁLAMO', 'Videoaulas: ANATOMIA DA TIREOIDE', 'Videoaulas: ANATOMIA DAS VIAS BILIARES', 'Videoaulas: ANATOMIA DO CORAÇÃO', 'Videoaulas: ANATOMIA DO CÓLON', 'Videoaulas: ANATOMIA DO DELGADO E APÊNDICE', 'Videoaulas: ANATOMIA DO ESTÔMAGO', 'Videoaulas: ANATOMIA DO ESÔFAGO', 'Videoaulas: ANATOMIA DO FÍGADO', 'Videoaulas: ANATOMIA DO PÂNCREAS', 'Videoaulas: ANATOMIA DO RETO E CANAL ANAL']],
    ],
    'Cirurgia': [
        ['CIR 1', 'Conteúdo Compartilhado', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: ATUALIZAÇÃO ATLS - 11ª EDIÇÃO', 'Bônus: LESÃO DE EXTREMIDADE', 'Bônus: TRAUMA CERVICAL', 'Bônus: TRAUMA DE ABDOME - LESÕES ESPECÍFICAS', 'No Papo: No Papo - CIR 1']],
        ['CIR 1', 'Trauma I - Avaliação Inicial e Trauma de Tórax', ['Videoaulas: AVALIAÇÃO INICIAL I', 'Videoaulas: AVALIAÇÃO INICIAL II E TRAUMA DE TÓRAX', 'Resumo: Miniaula - Trauma I - Avaliação Inicial e Trauma de Tórax']],
        ['CIR 1', 'Trauma II - Trauma de Abdome / Pelve e TCE', ['Videoaulas: TRAUMA II - PELVE E TCE', 'Videoaulas: TRAUMA II - TRAUMA ABDOMINAL', 'Resumo: Miniaula - Trauma II - Trauma de Abdome / Pelve e TCE']],
        ['CIR 2', 'Urologia', ['Videoaulas: CÂNCER DE PRÓSTATA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HIPERPLASIA PROSTÁTICA', 'Videoaulas: UROLITÍASE', 'Bônus: CÂNCER DE BEXIGA', 'Bônus: CÂNCER DE RIM', 'Bônus: CÂNCER DO TESTÍCULO', 'Bônus: DISFUNÇÃO ERÉTIL', 'Bônus: HIPOGONADISMO MASCULINO E TESTOSTERONA', 'No Papo: Urologia', 'Resumo: Miniaula - Urologia']],
        ['CIR 2', 'Cicatrização de Feridas e Queimaduras', ['Videoaulas: AULA ESPECIAL REMIT', 'Videoaulas: CICATRIZAÇÃO DE FERIDAS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: QUEIMADURAS', 'Bônus: NUTRIÇÃO PERIOPERATÓRIA', 'Bônus: ÚLCERAS DE PRESSÃO', 'No Papo: Queimadura e Cirurgia Plástica', 'Resumo: Miniaula - Cicatrização de Feridas e Queimaduras']],
        ['CIR 2', 'Cirurgia Pediátrica', ['Videoaulas: AFECÇÕES DA REGIÃO CERVICAL / PAREDE ABDOMINAL E GASTROENTEROLÓGICA I', 'Videoaulas: AFECÇÕES DA REGIÃO CERVICAL / PAREDE ABDOMINAL / GASTROENTEROLÓGICA II E GENITURINÁRIA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'No Papo: Cirurgia Pediátrica', 'Resumo: Miniaula - Cirurgia Pediátrica']],
        ['CIR 3', 'Preparo Pré-Operatório / Risco Cirúrgico e Complicações em Cirurgia', ['Videoaulas: AULA ESPECIAL ANESTESIOLOGIA', 'Videoaulas: COMPLICAÇÕES CIRÚRGICAS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PRÉ-OPERATÓRIO', 'Bônus: FIOS DE SUTURA', 'Bônus: PROFILAXIA DE TEP E TVP', 'No Papo: Preparo Pré-operatório / Risco Cirúrgico e Complicações em Cirurgia', 'Resumo: Miniaula - Preparo Pré-operatório / Risco Cirúrgico e Complicações em Cirurgia']],
        ['CIR 3', 'Hérnias da Parede Abdominal', ['Videoaulas: AULA ESPECIAL HÉRNIAS - ABORDAGEM VIDEOLAPAROSCÓPICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HÉRNIAS DA VIRILHA INGUINAL E FEMORAL', 'Videoaulas: HÉRNIAS DE PAREDE ABDOMINAL', 'Videoaulas: OUTRAS HÉRNIAS', 'Bônus: HÉRNIA INCISIONAL', 'Bônus: HÉRNIAS NA INFÂNCIA', 'Bônus: OUTRAS HÉRNIAS', 'Bônus: TIPOS DE TELA', 'No Papo: Hérnias da Parede Abdominal', 'Resumo: Miniaula - Hérnias da Parede Abdominal']],
        ['CIR 4', 'Conteúdo Compartilhado', ['Videoaulas: AULA ESPECIAL CIRURGIA DE CABEÇA E PESCOÇO', 'Bônus: CISTO PILONIDAL', 'Bônus: CÂNCER DE CANAL ANAL', 'Bônus: TRATAMENTO CLÍNICO DA OBESIDADE']],
        ['CIR 4', 'Especialidade Cirúrgica - Parte I', ['Videoaulas: ESPECIALIDADES CIRÚRGICAS - VASCULAR ANEURISMAS', 'Videoaulas: ESPECIALIDADES CIRÚRGICAS - VASCULAR MEMBROS INFERIORES', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'No Papo: Especialidade Cirúrgica', 'Resumo: Miniaula - Especialidade Cirúrgica - Parte I']],
        ['CIR 4', 'Especialidade Cirúrgica - Parte II', ['Videoaulas: CIRURGIA BARIÁTRICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PROCTOLOGIA', 'Resumo: Miniaula - Especialidade Cirúrgica - Parte II']],
    ],
    'Dermatologia': [
        ['DER 1', 'Conteúdo Compartilhado', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: ACNE VULGAR', 'Bônus: ANAFILAXIA', 'Bônus: ANGIOEDEMA HEREDITÁRIO', 'Bônus: HERPES ZÓSTER', 'Bônus: MPOX']],
        ['DER 1', 'Dermatologia I', ['Videoaulas: AULA ESPECIAL PIODERMITES', 'Videoaulas: HANSENÍASE', 'Videoaulas: OUTRAS DOENÇAS INFECTOPARASITÁRIAS', 'No Papo: Dermatologia', 'Resumo: Miniaula - DERMATOLOGIA I']],
        ['DER 1', 'Dermatologia II', ['Videoaulas: FARMACODERMIAS E ECZEMAS', 'Videoaulas: PSORÍASE / BULOSES E NEOPLASIAS', 'Resumo: Miniaula - DERMATOLOGIA II']],
    ],
    'Endocrinologia': [
        ['END 1', 'Tireoide', ['Videoaulas: AULA ESPECIAL HIPERPARATIREOIDISMO PRIMÁRIO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HIPERTIREOIDISMO', 'Videoaulas: HIPOTIREOIDISMO', 'Videoaulas: NÓDULO E CÂNCER DE TIREOIDE', 'Videoaulas: TIREOIDE - FISIOLOGIA', 'Bônus: HIPOTIREOIDISMO CONGÊNITO', 'No Papo: Tireoide', 'Resumo: Miniaula - Tireoide']],
        ['END 1', 'Doenças da Suprarrenal', ['Videoaulas: DOENÇAS DA SUPRARRENAL', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: HIPERALDOSTERONISMO PRIMÁRIO', 'Bônus: HIPOTÁLAMO E HIPÓFISE', 'Bônus: INCIDENTALOMA ADRENAL', 'No Papo: Doenças da Suprarrenal', 'Resumo: Miniaula - Doenças da Suprarrenal']],
        ['END 2', 'Diabetes Mellitus', ['Videoaulas: AULA ESPECIAL DISLIPIDEMIA', 'Videoaulas: DIABETES MELLITUS - PARTE 1', 'Videoaulas: DIABETES MELLITUS - PARTE 2', 'Videoaulas: DIABETES MELLITUS - PARTE 3', 'Videoaulas: DIRETRIZ SBD ATUALIZAÇÕES 2026', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: DOENÇA RENAL DO DIABETES E RETINOPATIA DIABÉTICA', 'Bônus: HIPOGLICEMIA', 'Bônus: NEUROPATIA DIABÉTICA E PÉ DIABÉTICO', 'No Papo: Diabetes Mellitus', 'Resumo: Miniaula - Diabetes Mellitus']],
    ],
    'Gastroenterologia': [
        ['GAS 1', 'Doenças do Esôfago', ['Videoaulas: DOENÇAS DO ESÔFAGO - PARTE 01', 'Videoaulas: DOENÇAS DO ESÔFAGO - PARTE 02', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: ESOFAGITES', 'Bônus: PERFURAÇÃO ESOFÁGICA (SÍNDROME DE BOERHAAVE)', 'No Papo: Doenças do Esôfago', 'Resumo: Miniaula - Doenças do Esôfago']],
        ['GAS 1', 'Doenças do Estômago', ['Videoaulas: AULA ESPECIAL HEMORRAGIA DIGESTIVA ALTA', 'Videoaulas: CÂNCER GÁSTRICO', 'Videoaulas: DOENÇA ULCEROSA PÉPTICA - TRATAMENTO CIRÚRGICO', 'Videoaulas: DOENÇA ULCEROSA PÉPTICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: GIST', 'Bônus: HEMORRAGIA DIGESTIVA OBSCURA', 'Bônus: LINFOMA GÁSTRICO', 'Bônus: SÍNDROME DE ZOLLINGER-ELLISON', 'No Papo: Doenças do Estômago', 'Resumo: Miniaula - Doenças do Estômago']],
        ['GAS 2', 'Doenças Clínicas do Intestino', ['Videoaulas: DOENÇAS INFLAMATÓRIAS INTESTINAIS - CROHN E RCU', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: SÍNDROMES DISABSORTIVAS / WHIPPLE E CELÍACA', 'Bônus: COLITE PSEUDOMEMBRANOSA', 'Bônus: SUPERCRESCIMENTO BACTERIANO NO INTESTINO DELGADO', 'Bônus: SÍNDROME DO INTESTINO IRRITÁVEL', 'No Papo: Doenças Clínicas do Intestino', 'Resumo: Miniaula - Doenças Clínicas do Intestino']],
        ['GAS 2', 'Doenças Cirúrgicas do Intestino I - Vascular e Obstrução', ['Videoaulas: DOENÇA VASCULAR INTESTINAL', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: OBSTRUÇÃO INTESTINAL', 'Bônus: INGESTÃO DE CORPO ESTRANHO', 'No Papo: Doenças Cirúrgicas do Intestino I - Vascular e Obstrução', 'Resumo: Miniaula - Doenças Cirúrgicas do Intestino I - Vascular e Obstrução']],
        ['GAS 2', 'Doenças Cirúrgicas do Intestino II - Diverticulose / Polipose / Câncer e Apendicite Aguda', ['Videoaulas: APENDICITE AGUDA', 'Videoaulas: AULA ESPECIAL HEMORRAGIA DIGESTIVA BAIXA', 'Videoaulas: CÂNCER COLORRETAL', 'Videoaulas: DIVERTICULITE AGUDA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PÓLIPOS E POLIPOSE', 'Bônus: SÍNDROME CARCINOIDE', 'Bônus: TUMORES DO APÊNDICE', 'No Papo: Doenças Cirúrgicas do Intestino II - Diverticulose / Polipose / Câncer e Apendicite Aguda', 'Resumo: Miniaula - Doenças Cirúrgicas do Intestino II - Diverticulose / Polipose / Câncer e Apendicite Aguda']],
        ['GAS 3', 'Conteúdo Compartilhado', ['Bônus: CISTOS DE VIA BILIAR', 'Bônus: COLANGITE ESCLEROSANTE PRIMÁRIA', 'Bônus: LESÃO IATROGÊNICA DA VIA BILIAR', 'Bônus: NEOPLASIAS CÍSTICAS DO PÂNCREAS', 'Bônus: NEOPLASIAS DAS VIAS BILIARES', 'Bônus: TUMORES HEPÁTICOS BENIGNOS', 'Bônus: TUMORES NEUROENDÓCRINOS DO PÂNCREAS']],
        ['GAS 3', 'Pancreatite Aguda e Crônica / Câncer de Pâncreas', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PANCREATITE CRÔNICA E CÂNCER DE PÂNCREAS', 'Videoaulas: PANCREATITIE AGUDA', 'No Papo: Pancreatite Aguda e Crônica / Câncer de Pâncreas', 'Resumo: Miniaula - Pancreatite Aguda e Crônica / Câncer de Pâncreas']],
        ['GAS 3', 'Doença das Vias Biliares', ['Videoaulas: COLANGITE AGUDA', 'Videoaulas: COLECISTITE AGUDA', 'Videoaulas: COLEDOCOLITÍASE', 'Videoaulas: COLELITÍASE', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'No Papo: Doença das Vias Biliares', 'Resumo: Miniaula - Doença das Vias Biliares']],
    ],
    'Ginecologia': [
        ['GIN 1', 'Ciclo Menstrual e Anticoncepção', ['Videoaulas: ANTICONCEPÇÃO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO E CICLO MENSTRUAL', 'Bônus: INCONGRUÊNCIA DE GÊNERO', 'Bônus: SÍNDROME PRÉ-MENSTRUAL (SPM) / SÍNDROME DISFÓRICA PRÉ-MENSTRUAL (SDPM)', 'No Papo: Ciclo Menstrual e Anticoncepção', 'Resumo: Miniaula - Ciclo Menstrual e Anticoncepção']],
        ['GIN 1', 'Amenorreia e Ovário Policístico', ['Videoaulas: AMENORREIA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: SOP', 'No Papo: Amenorreia e Ovário Policístico', 'Resumo: Miniaula - Amenorreia e Ovário Policístico']],
        ['GIN 2', 'Sangramento Uterino Anormal / Endometriose e Infertilidade', ['Videoaulas: ADENOMIOSE', 'Videoaulas: AULA ESPECIAL INFERTILIDADE', 'Videoaulas: ENDOMETRIOSE', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO E INVESTIGAÇÃO INICIAL', 'Videoaulas: MIOMA', 'Videoaulas: PÓLIPO UTERINO', 'Bônus: DISMENORREIA E OS PÓLIPOS ENDOMETRIAIS', 'No Papo: Sangramento uterino anormal / endometriose e infertilidade', 'Resumo: Miniaula - Sangramento uterino anormal / endometriose e infertilidade']],
        ['GIN 3', 'Climatério / Distopia e Incontinência Urinária', ['Videoaulas: AULA ESPECIAL OSTEOPOROSE', 'Videoaulas: CLIMATÉRIO', 'Videoaulas: DISTOPIA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INCONTINÊNCIA URINÁRIA', 'Bônus: ANATOMIA EM GO - ESTRUTURAS PÉLVICAS', 'Bônus: ANATOMIA EM GO - PELVE ÓSSEA / ASSOALHO E PERÍNEO', 'Bônus: FÍSTULAS GENITAIS E SÍNDROME DA BEXIGA DOLOROSA', 'No Papo: Climatério / Distopia e Incontinência Urinária', 'Resumo: Miniaula - Climatério / Distopia e Incontinência Urinária']],
        ['GIN 4', 'Doença das Mamas e Ovários', ['Videoaulas: AULA ESPECIAL TORÇÃO ANEXIAL', 'Videoaulas: DOENÇA DAS MAMAS - PARTE 1', 'Videoaulas: DOENÇA DOS OVÁRIOS - PARTE 2', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'No Papo: Doença das Mamas e Ovários', 'Resumo: Miniaula - Doença das Mamas e Ovários']],
        ['GIN 5', 'Lesões Precursoras / Câncer de Colo Uterino e Endométrio', ['Videoaulas: CÂNCER DE ENDOMÉTRIO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: NEOPLASIAS GINECOLÓGICAS / COLO E ENDOMÉTRIO', 'Bônus: CÂNCER DE VULVA', 'No Papo: Lesões Precursoras / Câncer de Colo Uterino e Endométrio', 'Resumo: Miniaula - Lesões Precursoras / Câncer de Colo Uterino e Endométrio']],
        ['GIN 6', 'IST', ['Videoaulas: CERVICITE E DIP', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO E VULVOVAGINITES', 'Videoaulas: VIOLÊNCIA SEXUAL', 'Videoaulas: ÚLCERAS GENITAIS', 'Bônus: SÍNDROME DAS VERRUGAS GENITAIS', 'No Papo: IST', 'Resumo: Miniaula - IST']],
    ],
    'Hematologia': [
        ['HEM 1', 'Anemias I - Introdução / Ferropriva / Doença Crônica / Megaloblástica', ['Videoaulas: ANEMIA DE DOENÇA CRÔNICA', 'Videoaulas: ANEMIA FERROPRIVA', 'Videoaulas: ANEMIA MEGALOBLÁSTICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO ÀS ANEMIAS', 'Bônus: ANEMIA APLÁSICA', 'Bônus: MIELODISPLASIA', 'No Papo: Anemias I - Introdução / Ferropriva / Doença Crônica / Megaloblástica', 'Resumo: Miniaula - Anemias I - Introdução / Ferropriva / Doença Crônica / Megaloblástica']],
        ['HEM 1', 'Anemia II - Introdução às Anemias Hemolíticas Anemia Falciforme', ['Videoaulas: ANEMIAS HEMOLÍTICAS PARTE I', 'Videoaulas: ANEMIAS HEMOLÍTICAS PARTE II', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: HEMOGLOBINÚRIA PAROXÍSTICA NOTURNA', 'Bônus: PORFIRIA', 'Bônus: TALASSEMIAS', 'No Papo: Anemias II - Introdução às Anemias Hemolíticas Anemia Falciforme e outras Hemoglobinopatias', 'Resumo: Miniaula - Anemia II - Introdução às Anemias Hemolíticas Anemia Falciforme']],
        ['HEM 2', 'Leucemias Agudas e Crônicas', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO ÀS LEUCEMIAS', 'Videoaulas: LEUCEMIA CRÔNICA', 'Videoaulas: LEUCEMIA LINFOIDE AGUDA', 'Videoaulas: LEUCEMIA LINFOIDE CRÔNICA', 'Videoaulas: LEUCEMIA MIELOIDE AGUDA', 'Videoaulas: LEUCEMIA MIELOIDE CRÔNICA', 'Videoaulas: LEUCEMIAS AGUDAS', 'Bônus: DOENÇAS MIELOPROLIFERATIVAS', 'Bônus: ESPLENOMEGALIA', 'No Papo: Leucemias Agudas e Crônicas', 'Resumo: Miniaula - Leucemias Agudas e Crônicas']],
        ['HEM 2', 'Linfomas e Mieloma Múltiplo', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026 (2)', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: LINFOMAS', 'Videoaulas: MIELOMA MÚLTIPLO', 'No Papo: Linfomas e Mieloma Múltiplo', 'Resumo: Miniaula - Linfomas e Mieloma Múltiplo']],
        ['HEM 2', 'Distúrbios da Hemostasia', ['Videoaulas: AULA ESPECIAL HEMOFILIAS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HEMOSTASIA PRIMÁRIA', 'Videoaulas: HEMOSTASIA SECUNDÁRIA', 'Bônus: HEMOTRANSFUSÃO', 'Bônus: TROMBOELASTOGRAMA', 'Bônus: TROMBOFILIAS', 'No Papo: Distúrbios da Hemostasia', 'Resumo: Miniaula - Distúrbios da Hemostasia']],
    ],
    'Hepatologia': [
        ['HEP 1', 'Introdução à Hepatologia / Hepatites Virais', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HEPATITE A e E', 'Videoaulas: HEPATITE B AGUDA', 'Videoaulas: HEPATITE B CRÔNICA', 'Videoaulas: HEPATITE C CRÔNICA', 'Videoaulas: INTRODUÇÃO À HEPATOLOGIA', 'Bônus: INSUFICIÊNCIA HEPÁTICA AGUDA', 'No Papo: Introdução à Hepatologia / Hepatites Virais', 'Resumo: Miniaula - Introdução à Hepatologia / Hepatites Virais']],
        ['HEP 2', 'Cirrose e suas Causas', ['Videoaulas: CIRROSE HEPÁTICA', 'Videoaulas: DOENÇA HEPÁTICA RELACIONADA AO ÁLCOOL', 'Videoaulas: ESTEATOSE HEPÁTICA METABÓLICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HEPATOPATIAS AUTOIMUNES', 'Videoaulas: HEPATOPATIAS HEREDITÁRIAS', 'No Papo: Cirrose e suas Causas', 'Resumo: Miniaula - Cirrose e suas Causas']],
        ['HEP 2', 'Cirrose e suas Complicações / Hipertensão Porta (Tratamento Clínico e Cirúrgico) / Ascite', ['Videoaulas: CIRROSE E SUAS COMPLICAÇÕES - PARTE 1', 'Videoaulas: CIRROSE E SUAS COMPLICAÇÕES - PARTE 2', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: TRANSPLANTE HEPÁTICO', 'Bônus: TUMORES HEPÁTICOS MALIGNOS', 'No Papo: Cirrose e suas Complicações / Hipertensão Porta (Tratamento Clínico e Cirúrgico) / Ascite', 'Resumo: Miniaula - Cirrose e suas Complicações / Hipertensão Porta (Tratamento Clínico e Cirúrgico) / Ascite']],
    ],
    'Antibioticoterapia': [
        ['ATB 1', 'Antibioticoterapia', ['Videoaulas: AMINOGLICOSIDEOS E URINÁRIOS', 'Videoaulas: BETA-LACTÂMICOS - PARTE I PENICILINAS', 'Videoaulas: BETA-LACTÂMICOS - PARTE II CEFALOSPORINAS', 'Videoaulas: BETA-LACTÂMICOS - PARTE III CARBAPENÊMICOS E MONOBACTÂMICOS', 'Videoaulas: GLICOPEPTÍDEOS E LIPOPEPTÍDEOS', 'Videoaulas: INTRODUÇÃO À ANTIBIOTICOTERAPIA', 'Videoaulas: OXAZOLIDINONAS E LINCOSAMIDAS', 'Videoaulas: POLIMIXINAS', 'Videoaulas: QUINOLONAS E MACROLÍDEOS', 'Videoaulas: TETRACICLINAS / SULFAS E FECHAMENTO']],
    ],
    'Infectologia': [
        ['INF 1', 'AIDS', ['Videoaulas: CONCEITOS INICIAIS E HISTÓRIA NATURAL', 'Videoaulas: DIAGNÓSTICO E TRATAMENTO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PNEUMOAIDS E NEUROAIDS', 'Videoaulas: PROFILAXIAS', 'Bônus: CITOMEGALOVÍRUS', 'Bônus: GASTROAIDS', 'Bônus: HIV NA INFÂNCIA', 'Bônus: HTLV', 'No Papo: AIDS', 'Resumo: Miniaula - AIDS']],
        ['INF 2', 'Parasitoses Intestinais', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PARASITOSE INTESTINAL - PARTE 1', 'Videoaulas: PARASITOSE INTESTINAL - PARTE 2', 'Bônus: ACIDENTE POR ANIMAIS PEÇONHENTOS', 'Bônus: TOXOPLASMOSE', 'No Papo: Parasitoses Intestinais', 'Resumo: Miniaula - Parasitoses Intestinais']],
        ['INF 2', 'Endocardite Infecciosa Meningite', ['Videoaulas: AULA ESPECIAL ITU', 'Videoaulas: AULA ESPECIAL SEPSE E CHOQUE SÉPTICO', 'Videoaulas: ENDOCARDITE INFECCIOSA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: MENINGITE', 'Bônus: ABSCESSO CEREBRAL', 'Bônus: INFECÇÃO RELACIONADA A CATETER', 'Bônus: MENINGOENCEFALITE HERPÉTICA', 'No Papo: Endocardite Infecciosa Meningite', 'Resumo: Miniaula - Endocardite Infecciosa Meningite']],
        ['INF 3', 'Síndromes Febris', ['Videoaulas: AULA ESPECIAL LEISHMANIOSE VISCERAL (CALAZAR)', 'Videoaulas: DENGUE / CHIKUNGUNYA E ZIKA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: FEBRE AMARELA E LEPTOSPIROSE', 'Bônus: COVID-19', 'Bônus: DOENÇA DE CHAGAS', 'Bônus: FEBRE DO OROPOUCHE', 'Bônus: FEBRE MACULOSA BRASILEIRA', 'Bônus: FEBRE TIFOIDE', 'Bônus: HANTAVIROSE', 'Bônus: MALÁRIA', 'No Papo: Síndromes Febris', 'Resumo: Miniaula - Síndromes Febris']],
    ],
    'Orientações': [
        ['INTRO 1', 'Orientações Iniciais no APP', ['Videoaulas: ORIENTAÇÕES INICIAIS']],
    ],
    'Preventiva': [
        ['PRE 1', 'Medidas de Saúde Coletiva', ['Videoaulas: BLOCO 1 - COEFICIENTES DE MORBIDADE / MORTALIDADE E LETALIDADE', 'Videoaulas: BLOCO 2 - ÍNDICES DE MORTALIDADE (MORTALIDADE PROPORCIONAL)', 'Videoaulas: BLOCO 3 - TRANSIÇÕES DEMOGRÁFICA E EPIDEMIOLÓGICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: INDICADORES DEMOGRÁFICOS / DALY E NEAR MISS', 'No Papo: Medidas de Saúde Coletiva', 'Resumo: Miniaula - Medidas de Saúde Coletiva']],
        ['PRE 2', 'Estudos Epidemiológicos', ['Videoaulas: ESTUDOS EPIDEMIOLÓGICOS - ANÁLISE', 'Videoaulas: ESTUDOS EPIDEMIOLÓGICOS - CLASSIFICAÇÃO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: ESTUDOS DESCRITIVOS E METANÁLISE', 'Bônus: FASES DO ENSAIO CLÍNICO', 'Bônus: VARIÁVEIS E TESTES ESTATÍSTICOS', 'No Papo: Estudos Epidemiológicos', 'Resumo: Miniaula - Estudos Epidemiológicos']],
        ['PRE 2', 'Epidemiologia Clínica', ['Videoaulas: BLOCO 01 - ACURÁCIA / SENSIBILIDADE E ESPECIFICIDADE', 'Videoaulas: BLOCO 02 - VALORES PREDITIVOS', 'Videoaulas: EPIDEMIOLOGIA CLÍNICA - REVISÃO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: CURVA ROC E VARIAÇÕES NO PONTO DE CORTE', 'Bônus: MEDIDAS DE TENDÊNCIA CENTRAL E DE DISPERSÃO', 'Bônus: VEROSSIMILHANÇA E TESTES MÚLTIPLOS', 'No Papo: Epidemiologia Clínica', 'Resumo: Miniaula - Epidemiologia Clínica']],
        ['PRE 3', 'Vigilância da Saúde', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: NOTIFICAÇÃO COMPULSÓRIA ATUALIZAÇÃO 2026', 'Videoaulas: NOTIFICAÇÃO COMPULSÓRIA', 'Videoaulas: PREVENÇÃO DE DOENÇAS', 'Videoaulas: VIGILÂNCIA DA SAÚDE', 'Bônus: GLOSSÁRIO DE DOENÇAS INFECCIOSAS', 'Bônus: PROCESSO EPIDÊMICO', 'No Papo: Vigilância da Saúde', 'Resumo: Miniaula - Vigilância da Saúde']],
        ['PRE 3', 'Saúde do Trabalhador / Ética Médica', ['Videoaulas: DECLARAÇÃO DE ÓBITO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: SAÚDE DO TRABALHADOR', 'Videoaulas: ÉTICA MÉDICA', 'Bônus: SAÚDE DO TRABALHADOR SATURNISMO / HIDRARGIRISMO / BENZENISMO E CROMO', 'No Papo: Saúde do Trabalhador / Ética Médica', 'Resumo: Miniaula - Saúde do Trabalhador / Ética Médica']],
        ['PRE 4', 'SUS I - Evolução Histórica / Legislação e Financiamento', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: SUS - FINANCIAMENTO', 'Videoaulas: SUS - O QUE VEIO ANTES E SEUS PRINCÍPIOS', 'Videoaulas: SUS - O QUE VEIO DEPOIS', 'Bônus: DECRETO 7. 508', 'No Papo: SUS I - Evolução histórica e Legislação', 'Resumo: Miniaula - SUS I - Evolução histórica / legislação e financiamento']],
        ['PRE 4', 'SUS II - Atenção Básica', ['Videoaulas: ESTRATÉGIA DA SAÚDE DA FAMÍLIA E PRINCÍPIOS DA APS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INSTRUMENTOS E HUMANIZAÇÃO', 'Bônus: COFINANCIAMENTO FEDERAL DA APS', 'Bônus: INSTRUMENTOS DE AB (APGAR FAMILIAR / PRACTICE E FIRO)', 'Bônus: INSTRUMENTOS DE AB (CICLO DE VIDA FAMILIAR)', 'Bônus: INSTRUMENTOS DE AB (ESCALA DE COELHO SAVASSI)', 'Bônus: INSTRUMENTOS DE AB (TIPOS DE FAMÍLIA)', 'Bônus: MÉTODO SOAP', 'No Papo: SUS II - Atenção Básica', 'Resumo: Miniaula - SUS II - Atenção Básica']],
    ],
    'Nefrologia': [
        ['NEF 1', 'Glomerulopatias I (Nefrítica / Alterações Assintomáticas / GNRP)', ['Videoaulas: ALTERAÇÃO URINÁRIA ASSINTOMÁTICA', 'Videoaulas: GNRP E GOODPASTURE', 'Videoaulas: INTRODUÇÃO', 'Videoaulas: SÍNDROME NEFRÍTICA', 'Bônus: ALPORT', 'No Papo: Glomerulopatias I (Nefrítica / Alterações Assintomáticas / GNRP)', 'Resumo: Miniaula - Glomerulopatias I (Nefrítica / Alterações Assintomáticas / GNRP)']],
        ['NEF 1', 'Glomerulopatias II (Síndrome Nefrótica / Glomerulopatias nas Desordens Sistêmicas)', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: GLOMERULOPATIAS SECUNDÁRIAS', 'Videoaulas: SÍNDROME NEFRÓTICA DEFINIÇÃO', 'Videoaulas: SÍNDROME NEFRÓTICA ETIOLOGIA', 'Videoaulas: TROMBOSE GLOMERULAR (SHU)', 'No Papo: Glomerulopatias II (Síndrome Nefrótica / Glomerulopatias nas Desordens Sistêmicas)', 'Resumo: Miniaula - Glomerulopatias II (Síndrome Nefrótica / Glomerulopatias nas Desordens Sistêmicas)']],
        ['NEF 2', 'Distúrbio Hidroeletrolítico', ['Videoaulas: DISTÚRBIOS DO POTÁSSIO', 'Videoaulas: DISTÚRBIOS DO SÓDIO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HIPERCALEMIA', 'Videoaulas: HIPOCALEMIA', 'Videoaulas: HIPONATREMIA (HIPERNATREMIA NA ÁREA BÔNUS)', 'Bônus: HIPERNATREMIA', 'No Papo: Distúrbio Hidroeletrolítico', 'Resumo: Miniaula - Distúrbio Hidroeletrolítico']],
        ['NEF 2', 'Distúrbio Ácido-Básico', ['Videoaulas: ACIDOSE METABÓLICA', 'Videoaulas: ALCALOSE METABÓLICA', 'Videoaulas: DISTÚRBIO ÁCIDO-BÁSICO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: ACIDOSE TUBULAR RENAL', 'Bônus: ATEROEMBOLISMO E INFARTO RENAL', 'Bônus: ESTENOSE DE ARTÉRIA RENAL', 'No Papo: Distúrbio Ácido-Básico', 'Resumo: Miniaula - Distúrbio Ácido-Básico']],
        ['NEF 3', 'Insuficiência Renal', ['Videoaulas: BLOCO 01 CONCEITOS INICIAIS E INJÚRIA RENAL AGUDA (IRA)', 'Videoaulas: BLOCO 02 DIFERENCIANDO IRA DE DOENÇA RENAL CRÔNICA (DRC) E DOENÇA RENAL CRÔNICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: NEFROTOXICIDADE POR CONTRASTE', 'Bônus: RABDOMIÓLISE', 'Bônus: TERAPIA DE SUBSTITUIÇÃO RENAL - HD E DP', 'Bônus: TERAPIA DE SUBSTITUIÇÃO RENAL - TRANSPLANTE', 'No Papo: Insuficiência Renal', 'Resumo: Miniaula - Insuficiência Renal']],
    ],
    'Neurologia': [
        ['NEU 1', 'Conteúdo Compartilhado', ['Bônus: ATAQUE ISQUÊMICO TRANSITÓRIO', 'Bônus: COMA', 'Bônus: HIPERTENSÃO INTRACRANIANA', 'Bônus: MORTE ENCEFÁLICA', 'Bônus: TROMBOSE VENOSA CEREBRAL', 'Bônus: TUMORES DO SNC', 'Bônus: VERTIGEM']],
        ['NEU 1', 'Neurologia I (Cefaleias / Epilepsias)', ['Videoaulas: CEFALEIAS', 'Videoaulas: EPILEPSIAS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'No Papo: Neurologia I (Cefaleias / Epilepsias)', 'Resumo: Miniaula - Neurologia I (Cefaleias / Epilepsias)']],
        ['NEU 1', 'Neurologia II (Síndromes Neurológicas e AVE)', ['Videoaulas: AVE HEMORRÁGICO', 'Videoaulas: AVE ISQUÊMICO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: NEUROANATOMIA', 'Videoaulas: SÍNDROMES NEUROLÓGICAS', 'No Papo: Neurologia II (Síndromes Neurológicas e AVE)', 'Resumo: Miniaula - Neurologia II (Síndromes Neurológicas e AVE)']],
        ['NEU 1', 'Neurologia III (Polineuropatias / Demência / Parkinson)', ['Videoaulas: DEMÊNCIAS', 'Videoaulas: DOENÇA DE PARKINSON', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: FRAQUEZA MUSCULAR', 'Bônus: CUIDADOS PALIATIVOS', 'Bônus: DISTROFIAS MUSCULARES', 'Bônus: DOENÇAS DA PLACA MOTORA', 'Bônus: HIPERTERMIA MALIGNA', 'Bônus: HÉRNIA DE DISCO', 'No Papo: Neurologia III (Polineuropatias / Demência / Parkinson)', 'Resumo: Miniaula - Neurologia III (Polineuropatias / Demência / Parkinson)']],
    ],
    'Obstetrícia': [
        ['OBS 1', 'Diagnóstico de Gravidez / Modificações do Organismo Materno e Pré-Natal', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO E DIAGNÓSTICO DE GRAVIDEZ', 'Videoaulas: MODIFICAÇÕES DO ORGANISMO MATERNO', 'Videoaulas: PRÉ-NATAL', 'Bônus: ACONSELHAMENTO GENÉTICO PRÉ-NATAL', 'No Papo: Diagnóstico de Gravidez / Modificações do Organismo Materno e Pré-natal', 'Resumo: Miniaula - Diagnóstico de Gravidez / Modificações do Organismo Materno e Pré-natal']],
        ['OBS 2', 'Assistência Clínica ao Parto e Parto Prematuro', ['Videoaulas: AMNIORREXE PREMATURA (BOLSA ROTA)', 'Videoaulas: ASSISTÊNCIA E FASES CLÍNICAS DO PARTO', 'Videoaulas: ESTÁTICA FETAL E TRAJETO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INDUÇÃO DE PARTO', 'Videoaulas: INTRODUÇÃO E TRABALHO DE PARTO PREMATURO', 'Videoaulas: PARTOGRAMA', 'Bônus: CESARIANA', 'Bônus: ESTUDO DO MOTOR', 'Bônus: MECANISMO DE PARTO', 'No Papo: Assistência Clínica ao Parto e Parto Prematuro', 'Resumo: Miniaula - Assistência Clínica ao Parto e Parto Prematuro']],
        ['OBS 3', 'Sangramentos na Gravidez Parte I', ['Videoaulas: DOENÇA TROFOBLÁSTICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: GRAVIDEZ ECTÓPICA', 'Videoaulas: INTRODUÇÃO E ABORTAMENTO', 'No Papo: Sangramentos na Gravidez PARTE I', 'Resumo: Miniaula - Sangramentos na Gravidez PARTE I']],
        ['OBS 3', 'Sangramentos na Gravidez Parte II e Doença Hemolítica Perinatal', ['Videoaulas: DOENÇA HEMOLÍTICA PERINATAL', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INTRODUÇÃO E DPP', 'Videoaulas: PLACENTA PRÉVIA E ACRETISMO', 'Videoaulas: ROTURA DE SEIO MARGINAL / ROTURA DE VASA PRÉVIA E UTERINA', 'No Papo: Sangramentos na Gravidez PARTE II e Doença Hemolítica Perinatal', 'Resumo: Miniaula - Sangramentos na Gravidez PARTE II e Doença Hemolítica Perinatal']],
        ['OBS 4', 'Distúrbios Hipertensivos da Gestação / Diabetes e Gemelaridade', ['Videoaulas: DIABETES GESTACIONAL', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: GESTAÇÃO GEMELAR', 'Videoaulas: HIPERTENSÃO ARTERIAL NA GESTAÇÃO', 'Bônus: CARDIOPATIA NA GESTAÇÃO E INFECÇÃO DO TRATO URINÁRIO', 'Bônus: DOENÇAS DA TIREOIDE E DOENÇAS REUMATOLÓGICAS', 'Bônus: DOENÇAS HEPÁTICAS', 'No Papo: Distúrbios Hipertensivos da Gestação / Diabetes e Gemelaridade', 'Resumo: Miniaula - Distúrbios Hipertensivos da Gestação / Diabetes e Gemelaridade']],
        ['OBS 5', 'Sofrimento Fetal / Avaliação da Vitalidade Fetal / Fórcipe e Puerpério', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: FÓRCIPE E VACUOEXTRATOR', 'Videoaulas: INTRODUÇÃO', 'Videoaulas: PUERPÉRIO', 'Videoaulas: SOFRIMENTO FETAL AGUDO', 'Videoaulas: SOFRIMENTO FETAL CRÔNICO', 'Bônus: TROMBOEMBOLISMO VENOSO E TRANSTORNOS DO HUMOR', 'No Papo: Sofrimento fetal / Avaliação da Vitalidade Fetal / Fórcipe e Puerpério', 'Resumo: Miniaula - Sofrimento fetal / Avaliação da Vitalidade Fetal / Fórcipe e Puerpério']],
    ],
    'Oftalmologia': [
        ['OFT 1', 'Oftalmologia', ['Videoaulas: ANATOMIA', 'Videoaulas: CATARATA', 'Videoaulas: CONJUTIVITE E DIAGNÓSTICOS DIFERENCIAIS', 'Videoaulas: GLAUCOMA', 'Videoaulas: RETINOBLASTOMA', 'Videoaulas: RETINOPATIAS']],
    ],
    'Ortopedia': [
        ['ORT 1', 'Conteúdo Compartilhado', ['Bônus: ORTOPEDIA - DOENÇAS PERIARTICULARES']],
        ['ORT 1', 'Ortopedia I', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: ORTOPEDIA CLÍNICA', 'Videoaulas: TRAUMATO-ORTOPEDIA E ORTOPEDIA CLÍNICA', 'No Papo: Ortopedia', 'Resumo: Miniaula - ORTOPEDIA I']],
        ['ORT 1', 'Ortopedia II', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: ORTOPEDIA PEDIÁTRICA DOENÇAS DO QUADRIL', 'Videoaulas: ORTOPEDIA PEDIÁTRICA MEMBROS INFERIORES', 'Videoaulas: ORTOPEDIA PEDIÁTRICA MEMBROS SUPERIORES', 'Resumo: Miniaula - ORTOPEDIA II']],
    ],
    'Pediatria': [
        ['PED 1', 'Neonatologia I', ['Videoaulas: AULA ESPECIAL TRIAGEM NEONATAL', 'Videoaulas: DISTÚRBIOS RESPIRATÓRIOS - PARTE 1', 'Videoaulas: DISTÚRBIOS RESPIRATÓRIOS - PARTE 2', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: REANIMAÇÃO NEONATAL ATUALIZAÇÕES 2026', 'Videoaulas: REANIMAÇÃO NEONATAL', 'Bônus: O EXAME FÍSICO NEONATAL', 'No Papo: Neonatologia I', 'Resumo: Miniaula - Neonatologia I']],
        ['PED 1', 'Neonatologia II', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: ICTERÍCIA NEONATAL', 'Videoaulas: OUTRAS INFECÇÕES CONGÊNITAS', 'Videoaulas: SÍFILIS CONGÊNITA', 'Bônus: ENTEROCOLITE NECROSANTE', 'Bônus: MISCELÂNEA', 'No Papo: Neonatologia II', 'Resumo: Miniaula - Neonatologia II']],
        ['PED 2', 'Aleitamento Materno', ['Videoaulas: ALEITAMENTO MATERNO - PARTE 1', 'Videoaulas: ALEITAMENTO MATERNO - PARTE 2', 'Videoaulas: ALEITAMENTO MATERNO - PARTE 3', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: ALIMENTAÇÃO COMPLEMENTAR', 'No Papo: Aleitamento Materno', 'Resumo: Miniaula - Aleitamento Materno']],
        ['PED 2', 'Crescimento e Desenvolvimento Normais. Puberdade Normal. Dever de Casa Puberdade Precoce', ['Videoaulas: AULA ESPECIAL DISTÚRBIOS PUBERAIS', 'Videoaulas: CRESCIMENTO', 'Videoaulas: DESENVOLVIMENTO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PUBERDADE', 'No Papo: Crescimento e Desenvolvimento Normais. Puberdade normal. Dever de casa puberdade precoce', 'Resumo: Miniaula - Crescimento e Desenvolvimento Normais. Puberdade normal. Dever de casa puberdade precoce']],
        ['PED 3', 'Distúrbios do Crescimento Desnutrição e Baixa Estatura', ['Videoaulas: AVALIAÇÃO NUTRICIONAL', 'Videoaulas: BAIXA ESTATURA', 'Videoaulas: DESNUTRIÇÃO GRAVE', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: OBESIDADE', 'Bônus: CARÊNCIA DE MICRONUTRIENTES', 'Bônus: SÍNDROMES GENÉTICAS', 'No Papo: Distúrbios do Crescimento Desnutrição e Baixa Estatura', 'Resumo: Miniaula - Distúrbios do Crescimento Desnutrição e Baixa Estatura']],
        ['PED 3', 'Imunização', ['Videoaulas: CALENDÁRIOS VACINAIS', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: IMUNIZAÇÕES', 'Videoaulas: VACINAS - PARTE 1', 'Videoaulas: VACINAS - PARTE 2', 'Bônus: PROFILAXIA PARA O TÉTANO ACIDENTAL', 'Bônus: PROFILAXIA PARA RAIVA', 'No Papo: Imunização', 'Resumo: Miniaula - Imunização']],
        ['PED 4', 'Diarreia Aguda e Desidratação na Infância', ['Videoaulas: DIARREIA AGUDA - PARTE 1', 'Videoaulas: DIARREIA AGUDA - PARTE 2', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Bônus: CONSTIPAÇÃO NA INFÂNCIA', 'Bônus: DIARREIA CRÔNICA', 'No Papo: Diarreia Aguda e Desidratação na Infância', 'Resumo: Miniaula - Diarreia Aguda e Desidratação na Infância']],
        ['PED 4', 'Infecções Respiratórias Agudas (Parte I)', ['Videoaulas: EPIGLOTITE AGUDA E LARINGOTRAQUEÍTE VIRAL AGUDA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: RESFRIADO E OTITE MÉDIA AGUDA', 'Videoaulas: SINUSITE BACTERIANA AGUDA E FARINGITES AGUDAS', 'Bônus: EPISTAXE', 'Bônus: OUTRAS SÍNDROMES RESPIRATÓRIAS', 'Bônus: RINITE ALÉRGICA', 'No Papo: Infecções Respiratórias Agudas (Parte I)', 'Resumo: Miniaula - Infecções Respiratórias Agudas (Parte I)']],
        ['PED 4', 'Infecções Respiratórias Agudas (Parte II)', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PNEUMONIA ATÍPICA E BRONQUIOLITE', 'Videoaulas: PNEUMONIA BACTERIANA', 'Bônus: FIBROSE CÍSTICA', 'No Papo: Infecções Respiratórias Agudas (Parte II)', 'Resumo: Miniaula - Infecções Respiratórias Agudas (Parte II)']],
        ['PED 5', 'Nefrologia Pediátrica', ['Videoaulas: AULA ESPECIAL CARDIOPATIAS CONGÊNITAS - PARTE 1', 'Videoaulas: AULA ESPECIAL CARDIOPATIAS CONGÊNITAS - PARTE 2', 'Videoaulas: AULA ESPECIAL CARDIOPATIAS CONGÊNITAS - PARTE 3', 'Videoaulas: AULA ESPECIAL PCR NA INFÂNCIA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: INFECÇÃO DO TRATO URINÁRIO', 'Videoaulas: OUTROS DISTÚRBIOS UROLÓGICOS', 'Bônus: HAS NA INFÂNCIA', 'No Papo: Nefrologia Pediátrica', 'Resumo: Miniaula - Nefrologia Pediátrica']],
        ['PED 5', 'Doenças Exantemáticas na Infância', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: SARAMPO / RUBÉOLA / EXANTEMA SÚBITO e ERITEMA INFECCIOSO', 'Videoaulas: VARICELA / DOENÇA MÃO-PÉ-BOCA / ESCARLATINA E MONONUCLEOSE INFECCIOSA', 'Bônus: ERROS INATOS DA IMUNIDADE', 'Bônus: FEBRE SEM SINAIS DE LOCALIZAÇÃO', 'Bônus: PREVENÇÃO DE ACIDENTES E MAUS-TRATOS NA INFÂNCIA', 'Bônus: TUMORES ABDOMINAIS NA INFÂNCIA', 'No Papo: Doenças Exantemáticas na Infância', 'Resumo: Miniaula - Doenças Exantemáticas na Infância']],
    ],
    'Pneumologia': [
        ['PNE 1', 'Asma e DPOC', ['Videoaulas: DPOC', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: NOÇÕES DE ESPIROMETRIA E ASMA', 'Bônus: CAPNOGRAFIA', 'Bônus: INSUFICIÊNCIA RESPIRATÓRIA', 'Bônus: PROVAS DE FUNÇÃO PULMONAR', 'Bônus: SÍNDROME DO DESCONFORTO RESPIRATÓRIO AGUDO', 'Bônus: USG DE TÓRAX', 'Bônus: VENTILAÇÃO MECÂNICA', 'No Papo: Asma e DPOC', 'Resumo: Miniaula - Asma e DPOC']],
        ['PNE 1', 'Câncer de Pulmão / TEP', ['Videoaulas: AULA ESPECIAL NÓDULO PULMONAR SOLITÁRIO', 'Videoaulas: CÂNCER DE PULMÃO', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: TEP', 'Bônus: EMBOLIA GORDUROSA', 'Bônus: HEMOPTISE', 'Bônus: PNEUMOPATIAS INTERSTICIAIS DIFUSAS', 'Bônus: SARCOIDOSE', 'Bônus: TUMORES DO MEDIASTINO', 'No Papo: Câncer de pulmão', 'No Papo: TEP', 'Resumo: Miniaula - Câncer de Pulmão / TEP']],
        ['PNE 2', 'Conteúdo Compartilhado', ['Bônus: ASPERGILOSE', 'Bônus: DERRAME PLEURAL', 'Bônus: HISTOPLASMOSE', 'Bônus: INFLUENZA']],
        ['PNE 2', 'Tuberculose', ['Videoaulas: AULA ESPECIAL PARACOCCIDIOIDOMICOSE', 'Videoaulas: CONTROLE DA TUBERCULOSE', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: HISTÓRIA NATURAL', 'Videoaulas: TUBERCULOSE EXTRAPULMONAR', 'Videoaulas: TUBERCULOSE PULMONAR - CLÍNICA / DIAGNÓSTICO E TRATAMENTO', 'No Papo: Tuberculose', 'Resumo: Miniaula - Tuberculose']],
        ['PNE 2', 'Pneumonia e Complicações', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: PNEUMONIAS COMUNITÁRIAS', 'Videoaulas: PNEUMONIAS HOSPITALARES', 'No Papo: Pneumonia e Complicações', 'Resumo: Miniaula - Pneumonia e Complicações']],
    ],
    'Psiquiatria': [
        ['PSI 1', 'Conteúdo Compartilhado', ['Bônus: INTOXICAÇÕES EXÓGENAS', 'Bônus: SUICÍDIO', 'Bônus: TRANSTORNOS DE PERSONALIDADE', 'Bônus: TRANSTORNOS DO NEURODESENVOLVIMENTO']],
        ['PSI 1', 'Psiquiatria I', ['Videoaulas: DELIRIUM', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: TRANSTORNOS RELACIONADOS AO USO DE SUBSTÂNCIAS', 'No Papo: Psiquiatria', 'Resumo: Miniaula - PSIQUIATRIA I']],
        ['PSI 1', 'Psiquiatria II', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: TOC / TEPT E TRANSTORNOS ALIMENTARES', 'Videoaulas: TRANSTORNOS DE ANSIEDADE', 'Videoaulas: TRANSTORNOS DO HUMOR', 'Videoaulas: TRANSTORNOS PSICÓTICOS', 'Resumo: Miniaula - PSIQUIATRIA II']],
    ],
    'Reumatologia': [
        ['REU 1', 'Introdução à Reumatologia / Artrites (Artrite Reumatoide / Espondiloartropatias Soronegativas)', ['Videoaulas: ARTRITE IDIOPÁTICA JUVENIL', 'Videoaulas: ARTRITE PSORIÁSICA', 'Videoaulas: ARTRITE REATIVA', 'Videoaulas: ARTRITE REUMATOIDE', 'Videoaulas: ESPONDILITE ANQUILOSANTE', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'No Papo: Introdução à Reumatologia / Artrites (Artrite Reumatoide / Espondiloartropatias Soronegativas)', 'Resumo: Miniaula - Introdução à Reumatologia / Artrites (Artrite Reumatoide / Espondiloartropatias']],
        ['REU 1', 'Gota / Febre Reumática', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: FEBRE REUMÁTICA', 'Videoaulas: GOTA', 'Videoaulas: OSTEOARTRITE', 'Bônus: ARTRITE SÉPTICA', 'Bônus: FIBROMIALGIA', 'No Papo: Gota / Febre Reumática', 'Resumo: Miniaula - Gota / Febre Reumática']],
        ['REU 2', 'Colagenoses', ['Videoaulas: COLAGENOSE', 'Videoaulas: ESCLERODERMIA ESCLEROSE SISTÊMICA', 'Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: SÍNDROME DO AC ANTIFOSFOLIPÍDEO', 'Bônus: AMILOIDOSES', 'Bônus: DOENÇA MISTA DO TECIDO CONJUNTIVO', 'Bônus: MIOPATIAS INFLAMATÓRIAS IDIOPÁTICAS', 'Bônus: SÍNDROME DE SJÖGREN', 'No Papo: Colagenoses - Parte I', 'No Papo: Colagenoses - Parte II', 'Resumo: Miniaula - Colagenoses']],
        ['REU 2', 'Vasculites', ['Videoaulas: EXCLUSIVO PARA MEDMASTER ATUALIZAÇÕES DE 2026', 'Videoaulas: VASCULITES - PARTE 1', 'Videoaulas: VASCULITES - PARTE 2', 'No Papo: Vasculites', 'Resumo: Miniaula - Vasculites']],
    ],
}

MODELOS_GEMINI = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]
MODELOS_RAPIDOS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
BUCKET_FOTOS = "fotos-clinicas"

CATEGORIAS_EXAMES_LAB = {
    "Hemograma": [
        ("Hemácias", "10⁶/µL", 4.1, 5.5), ("Hemoglobina", "g/dL", 12.0, 16.5), ("Hematócrito", "%", 36.0, 50.0),
        ("VCM", "fL", 80.0, 100.0), ("HCM", "pg", 27.0, 33.0), ("CHCM", "g/dL", 31.5, 36.0),
        ("RDW", "%", 11.5, 14.5), ("Leucócitos totais", "/mm³", 4000.0, 11000.0), ("Neutrófilos", "%", 40.0, 70.0),
        ("Bastões", "%", 0.0, 5.0), ("Segmentados", "%", 40.0, 70.0), ("Linfócitos", "%", 20.0, 45.0),
        ("Monócitos", "%", 2.0, 10.0), ("Eosinófilos", "%", 1.0, 6.0), ("Basófilos", "%", 0.0, 2.0),
        ("Plaquetas", "/mm³", 150000.0, 450000.0), ("VPM", "fL", 7.4, 11.4), ("TP", "s", 10.0, 14.0),
        ("INR", "ratio", 0.8, 1.2), ("TTPa", "s", 25.0, 38.0), ("Fibrinogênio", "mg/dL", 200.0, 400.0),
    ],
    "Função renal e eletrólitos": [
        ("Ureia", "mg/dL", 15.0, 45.0), ("Creatinina", "mg/dL", 0.6, 1.2), ("TFGe", "mL/min/1,73m²", 60.0, 120.0),
        ("Sódio", "mEq/L", 135.0, 145.0), ("Potássio", "mEq/L", 3.5, 5.1), ("Cálcio total", "mg/dL", 8.5, 10.5),
        ("Cálcio ionizado", "mmol/L", 1.12, 1.32), ("Magnésio", "mg/dL", 1.7, 2.4), ("Fósforo", "mg/dL", 2.5, 4.5),
        ("Cloro", "mEq/L", 98.0, 107.0),
    ],
    "Função hepática": [
        ("AST/TGO", "U/L", 5.0, 40.0), ("ALT/TGP", "U/L", 7.0, 56.0), ("Fosfatase alcalina", "U/L", 40.0, 130.0),
        ("Gama-GT", "U/L", 8.0, 61.0), ("Bilirrubina total", "mg/dL", 0.2, 1.2), ("Bilirrubina direta", "mg/dL", 0.0, 0.4),
        ("Bilirrubina indireta", "mg/dL", 0.1, 0.8), ("Albumina", "g/dL", 3.5, 5.0), ("Proteínas totais", "g/dL", 6.0, 8.3),
    ],
    "Função tireoidiana": [
        ("TSH", "µUI/mL", 0.4, 4.5), ("T4 livre", "ng/dL", 0.8, 1.8), ("T3", "ng/dL", 80.0, 200.0),
        ("Anti-TPO", "UI/mL", 0.0, 35.0), ("Anti-tireoglobulina", "UI/mL", 0.0, 40.0),
    ],
    "Gasometria": [
        ("pH", "", 7.35, 7.45), ("pCO₂", "mmHg", 35.0, 45.0), ("pO₂", "mmHg", 80.0, 100.0),
        ("HCO₃⁻", "mEq/L", 22.0, 26.0), ("Base excess (BE)", "mEq/L", -3.0, 3.0),
        ("Saturação de O₂", "%", 95.0, 100.0), ("Lactato", "mmol/L", 0.5, 2.0),
    ],
    "Provas inflamatórias e infecciosas": [
        ("PCR", "mg/L", 0.0, 5.0), ("VHS", "mm/h", 0.0, 20.0), ("Procalcitonina", "ng/mL", 0.0, 0.5),
        ("Ferritina", "ng/mL", 30.0, 400.0),
    ],
    "Metabolismo glicídico": [
        ("Glicemia", "mg/dL", 70.0, 99.0), ("HbA1c", "%", 4.0, 5.6), ("Insulina", "µUI/mL", 2.6, 24.9),
        ("Cetonas séricas", "mmol/L", 0.0, 0.6),
    ],
    "Perfil lipídico": [
        ("Colesterol total", "mg/dL", 0.0, 190.0), ("HDL", "mg/dL", 40.0, 100.0), ("LDL", "mg/dL", 0.0, 130.0),
        ("VLDL", "mg/dL", 0.0, 40.0), ("Triglicerídeos", "mg/dL", 0.0, 150.0),
    ],
    "Marcadores cardíacos": [
        ("Troponina", "ng/L", 0.0, 14.0), ("CK-MB", "U/L", 0.0, 25.0), ("CPK", "U/L", 30.0, 200.0),
        ("BNP", "pg/mL", 0.0, 100.0), ("NT-proBNP", "pg/mL", 0.0, 125.0),
    ],
    "Outros exames": [],
}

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
    /* Celular e tablet */
    @media (max-width: 1100px) {
        [data-testid="stMainBlockContainer"] { padding: 3.5rem 1rem 3rem !important; max-width: 100% !important; }
        h1 { font-size: 1.7rem !important; }
        h2 { font-size: 1.4rem !important; }
        h3 { font-size: 1.15rem !important; }
        [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; }
        [data-testid="stColumn"] { min-width: min(220px, 100%) !important; }
        .stButton button, .stDownloadButton button, .stFormSubmitButton button, .stLinkButton a { min-height: 44px; }
        input, textarea { font-size: 16px !important; }  /* evita o zoom automático no iPhone */
        /* botões ocupam a largura toda e o texto quebra de linha em vez de ser cortado */
        .stButton, .stButton button, [data-testid="stElementContainer"]:has(> .stButton) { width: 100% !important; }
        .stButton button div, .stButton button p, .stButton button span {
            white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }
        .st-key-ir_pac button p, .st-key-ir_err button p { font-size: 1.4rem !important; }
        .st-key-voltar_inicio, .st-key-voltar_inicio button { width: auto !important; }
    }
    @media (max-width: 640px) {
        [data-testid="stColumn"] { min-width: 100% !important; }
        .stButton button, .stFormSubmitButton button { width: 100%; }
        .st-key-ir_pac button, .st-key-ir_err button { height: 110px !important; }
        [data-testid="stMetric"] { padding: 0 !important; }
    }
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


# ---------------------------------------------------------------- Anonimização
PARTICULAS = {"de", "da", "do", "das", "dos", "e"}
PALAVRAS_MANTIDAS = {"leito", "box", "enf", "enfermaria", "quarto", "sala", "uti", "rn", "de", "da", "do"}
_PALAVRA = r"(?!(?:idade|data|sexo|leito|registro|prontu|conv|dn|cpf|rg|cns|nasc|m[eé]dico|exame|coleta)\w*\b)[^\W\d_][^\W\d_'’\-]*"
_NOME = rf"{_PALAVRA}(?: {_PALAVRA}(?![ \t]*:))*"
_MAIUSCULA = r"(?!(?:Idade|IDADE|Data|DATA|Sexo|SEXO|Leito|LEITO|Registro|REGISTRO|Exame|EXAME|Coleta|COLETA|Conv[eê]nio|CONV[EÊ]NIO)\b)[A-ZÀ-Ý][^\W\d_'’\-]+"
ROTULO_NOME = re.compile(rf"(?i)(\b(?:nome(?: d[oa] paciente| completo| social)?|pac(?:iente)?)[ \t]*(?::|=:?)[ \t]*)")


def iniciais(nome):
    partes = [x for x in re.split(r"[\s.\-]+", nome) if x and x.lower() not in PARTICULAS]
    return "".join(x[0].upper() + "." for x in partes)


def abreviar_nome(texto):
    """'ana luiza meireles souza' vira 'A.L.M.S.'. Leito, números e iniciais já digitadas são mantidos."""
    texto = (texto or "").strip()
    saida, nome = [], []

    def fechar():
        if nome:
            saida.append(iniciais(" ".join(nome)))
            nome.clear()

    for parte in texto.split():
        limpo = parte.strip(",;()-–/|")
        ja_abreviado = re.fullmatch(r"(?:[^\W\d_]\.)+[^\W\d_]?\.?", limpo) or re.fullmatch(r"[A-ZÀ-Ý]{1,5}", limpo) and len(texto.split()) == 1
        if ja_abreviado:
            fechar()
            saida.append(parte.upper())
        elif not limpo or any(c.isdigit() for c in limpo) or (limpo.lower() in PALAVRAS_MANTIDAS and not nome):
            fechar()
            saida.append(parte)
        else:
            nome.append(limpo)
    fechar()
    return " ".join(saida)


def sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


def impressao(palavras, sal):
    return hashlib.sha256(f"{sal}|{' '.join(sem_acento(x) for x in palavras)}".encode()).hexdigest()[:24]


def chaves_do_nome(nome, sal):
    """Códigos que permitem reconhecer o nome depois, sem guardá-lo por extenso."""
    ps = [x for x in re.findall(r"[^\W\d_]{2,}", nome or "") if x.lower() not in PARTICULAS | PALAVRAS_MANTIDAS]
    seqs = [ps[i:j] for i in range(len(ps)) for j in range(i + 2, len(ps) + 1)]
    if len(ps) > 2:
        seqs.append([ps[0], ps[-1]])
    return [impressao(x, sal) for x in seqs]


def abreviar_conhecidos(texto, chaves, sal):
    """Abrevia, em qualquer ponto do texto, duas ou mais palavras seguidas de um nome já informado."""
    if not texto or not chaves:
        return texto
    ps = [m for m in re.finditer(r"[^\W\d_]+", texto) if m.group().lower() not in PARTICULAS]
    trocas, i = [], 0
    while i < len(ps):
        for j in range(min(len(ps), i + 8), i + 1, -1):
            trecho = texto[ps[i].start():ps[j - 1].end()]
            if re.fullmatch(r"[^\W\d_]+(?:[ \t]+[^\W\d_]+)*", trecho) and impressao([m.group() for m in ps[i:j]], sal) in chaves:
                trocas.append((ps[i].start(), ps[j - 1].end(), iniciais(trecho)))
                i = j
                break
        else:
            i += 1
    for ini, fim, curto in reversed(trocas):
        texto = texto[:ini] + curto + texto[fim:]
    return texto


def nomes_rotulados(texto):
    achados = []
    for m in ROTULO_NOME.finditer(texto):
        resto = texto[m.end():]
        if m.group(1).lower().startswith("nome"):
            n = re.match(_NOME, resto, re.I)
        else:  # depois de "Paciente:" só conta como nome se vier com iniciais maiúsculas
            n = re.match(rf"{_MAIUSCULA}(?:(?: (?:de|da|do|das|dos|e|DE|DA|DO|DAS|DOS|E))? {_MAIUSCULA}(?![ \t]*:))+", resto)
        if n and len(n.group(0).split()) >= 2:
            achados.append(n.group(0))
    return achados


def anonimizar_texto(texto):
    """Abrevia o nome escrito depois de 'Nome:' ou 'Paciente:' e apaga CPF."""
    if not texto:
        return texto
    texto = re.sub(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", "[CPF removido]", texto)
    for nome in nomes_rotulados(texto):
        texto = re.sub(rf"(?<!\w){re.escape(nome)}(?!\w)", lambda _: iniciais(nome), texto, flags=re.I)
    return texto


def anonimizar_valores(v, chaves=(), sal=""):
    if isinstance(v, str):
        return abreviar_conhecidos(anonimizar_texto(v), chaves, sal)
    if isinstance(v, list):
        return [anonimizar_valores(x, chaves, sal) for x in v]
    if isinstance(v, dict):
        return {k: anonimizar_valores(x, chaves, sal) for k, x in v.items()}
    return v


def textos_de(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, (list, dict)):
        for x in (v.values() if isinstance(v, dict) else v):
            yield from textos_de(x)


def normalizar_paciente(p):
    p.setdefault("identificacao", "Paciente")
    p.setdefault("fotos", [])
    p.setdefault("exames_registros", [])
    p.setdefault("imagens", [])
    p.setdefault("evolucao_imagem", "")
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
    fora = ("id", "identificacao", "fotos", "chaves_nome")
    sal = str(p.get("id", ""))
    chaves = set(p.get("chaves_nome") or [])
    for k, v in p.items():
        if k not in fora:
            for texto in textos_de(v):
                for nome in nomes_rotulados(texto):
                    chaves.update(chaves_do_nome(nome, sal))
    p["chaves_nome"] = sorted(chaves)
    for k, v in list(p.items()):
        if k not in fora:
            p[k] = anonimizar_valores(v, chaves, sal)
    return p


def normalizar_dados(d):
    d.setdefault("pacientes", [])
    d.setdefault("referencias_texto", "")
    d.setdefault("usar_fontes_sistema", True)
    d.setdefault("caderno_erros", [])
    d.setdefault("cronograma", {})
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
        caminho = f"{pasta_id}/{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}_{re.sub(r'[^A-Za-z0-9._-]', '_', arquivo.name)}"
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


def config_gemini(modelo, em_json, nivel="low"):
    opcoes = {}
    if em_json:
        opcoes["response_mime_type"] = "application/json"
    if modelo.startswith("gemini-3"):
        opcoes["thinking_config"] = types.ThinkingConfig(thinking_level=nivel)
    return types.GenerateContentConfig(**opcoes)


def chamar_gemini(prompt, extra=None, em_json=False, modelos=None, nivel="low"):
    conteudo = [prompt] + (extra or [])
    ultimo = None
    for modelo in modelos or MODELOS_RAPIDOS:
        for t in range(2):
            try:
                r = client.models.generate_content(model=modelo, contents=conteudo, config=config_gemini(modelo, em_json, nivel))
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


def escrever_gemini(prompt, extra=None, modelos=None, nivel="low"):
    ultimo = None
    area = st.empty()
    for modelo in modelos or MODELOS_RAPIDOS:
        texto = ""
        try:
            for parte in client.models.generate_content_stream(model=modelo, contents=[prompt] + (extra or []), config=config_gemini(modelo, False, nivel)):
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


def linhas_para_exames(resposta):
    """Converte as linhas DATA|AMOSTRA|EXAME|VALOR|UNIDADE|MIN|MAX|DUVIDA devolvidas pela IA."""
    catalogo = {x[0].lower(): (cat, x) for cat, l in CATEGORIAS_EXAMES_LAB.items() for x in l}

    def numero(txt, milhar=False):
        t = re.sub(r"[^0-9.,\-]", "", txt or "")
        if milhar and re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
            t = t.replace(".", "")
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
        try:
            return float(t)
        except ValueError:
            return None

    itens = []
    for linha in (resposta or "").splitlines():
        c = [x.strip() for x in linha.strip().strip("|").split("|")]
        if len(c) < 4:
            continue
        data, amostra, nome, valor, unidade, rmin, rmax, duvida = (c + [""] * 8)[:8]
        cat, ref = catalogo.get(nome.lower(), ("Outros exames", None))
        milhar = bool(ref and ref[3] is not None and ref[3] >= 1000)
        val = numero(valor, milhar)
        if not nome or val is None:
            continue
        m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?:\D+(\d{1,2}):(\d{2}))?", data)
        if m:
            d, mes, ano, h, mi = m.groups()
            data = f"{int(d):02d}/{int(mes):02d}/{ano if len(ano) == 4 else '20' + ano}" + (f" {int(h):02d}:{mi}" if h else "")
        else:
            data = ""
        sinal = valor.strip()[:1] in "<>≤≥" and valor.strip() != ""
        alerta = duvida or (f"No laudo: {valor}" if sinal else "")
        itens.append({
            "coletado_em": data, "categoria": cat, "amostra": amostra.lower(), "parametro": ref[0] if ref else nome,
            "valor": val, "unidade": unidade or (ref[1] if ref else ""),
            "ref_min": numero(rmin, milhar), "ref_max": numero(rmax, milhar),
            "revisado": not alerta, "alerta": alerta,
        })
    return itens


def extrair_exames_pdf(arquivo):
    """Devolve (itens, mensagem de erro)."""
    raw = arquivo.getvalue()
    try:
        leitor = PdfReader(arquivo)
        if leitor.is_encrypted and not leitor.decrypt(""):
            return [], "Este PDF é protegido por senha. Abra o arquivo, use Imprimir > Salvar como PDF e envie a cópia."
        paginas = [(pg.extract_text() or "").strip() for pg in leitor.pages]
    except Exception as e:
        return [], f"Não consegui abrir este PDF: {e}"
    nomes = ", ".join(x[0] for l in CATEGORIAS_EXAMES_LAB.values() for x in l)
    prompt = (
        "Extraia todos os resultados numéricos deste laudo laboratorial, sem inventar. "
        "Responda somente com uma linha por resultado, sem cabeçalho e sem comentários, neste formato:\n"
        "DATA|AMOSTRA|EXAME|VALOR|UNIDADE|MIN|MAX|DUVIDA\n"
        "DATA é a da coleta (nunca a de nascimento), DD/MM/AAAA HH:MM; se houver uma só data de coleta, repita em todas as linhas. "
        "AMOSTRA só para gasometria (arterial ou venosa); nas demais, vazio. Em exames de urina ou líquidos, escreva o material no nome, "
        "como 'Leucócitos (urina)'. Números com vírgula decimal e sem separador de milhar. MIN e MAX são a referência do laudo, se houver. "
        "DUVIDA fica vazio, salvo leitura incerta. No leucograma, use o percentual. Não inclua dados de identificação do paciente. "
        f"Quando o exame corresponder, use exatamente um destes nomes: {nomes}."
    )
    # páginas quase sem texto costumam ser imagem (laudo digitalizado): aí a IA recebe o próprio PDF
    pdf = [types.Part.from_bytes(data=raw, mime_type="application/pdf")]
    texto = anonimizar_texto(limpar_identificacao("\n\n".join(paginas)))
    tem_texto = bool(paginas) and all(len(t) >= 200 for t in paginas) and len(texto) <= 60000
    tentativas = [[f"TEXTO:\n{texto}"], pdf] if tem_texto else [pdf]

    aviso, ultimo = st.empty(), None
    for extra in tentativas:
        for modelo in MODELOS_RAPIDOS:
            resposta = ""
            try:
                for parte in client.models.generate_content_stream(model=modelo, contents=[prompt] + extra, config=config_gemini(modelo, False)):
                    resposta += parte.text or ""
                    aviso.caption(f"Lendo o laudo... {resposta.count(chr(10))} linha(s) até agora")
            except Exception as e:
                ultimo = e
                continue
            itens = linhas_para_exames(resposta)
            if itens:
                aviso.empty()
                return itens, ""
            break  # o modelo respondeu, mas nada foi reconhecido: tenta com o próprio PDF
    aviso.empty()
    if ultimo:
        return [], f"A IA não conseguiu ler o PDF agora: {ultimo}"
    return [], "Nenhum resultado numérico foi reconhecido neste PDF."


def classificar_tendencia(valores, ref_min=None, ref_max=None):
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


def texto_imagens_ia(p):
    ordenadas = sorted(p.get("imagens", []), key=lambda x: parse_dt(x.get("data")) or datetime.min)
    return "\n".join(f"{x.get('data','')} | {x.get('tipo','')} {x.get('regiao','')}: {x.get('laudo','')[:1500]}" for x in ordenadas[-10:])


def texto_exames_ia(p):
    laudos = texto_imagens_ia(p)
    return texto_labs_ia(p) + (f"\n\nExames de imagem (laudos):\n{laudos}" if laudos else "")


def texto_labs_ia(p):
    regs = p.get("exames_registros", [])
    if not regs:
        return "Sem exames cadastrados (informar limitação e quais exames são necessários)."
    return "\n".join(
        f"{r.get('coletado_em','')} | {r.get('categoria','')}{' ['+r['amostra']+']' if r.get('amostra') else ''} | {r.get('parametro')}: {r.get('valor')} {r.get('unidade','')}"
        for r in regs[-80:]
    )


def carregar_fontes():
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
    with st.expander(f"Referências em PDF ({len(fontes)})"):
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
    txt = anonimizar_texto(limpar_identificacao("\n".join(t for _, t in paginas_pdf(arquivo))))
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
            for c, _, _ in MODELOS_ANALISE.values():
                p[c] = ""
        if (salvar and salvar_dados(dados)) or descartar:
            st.session_state.pop(chave)
            st.session_state[f"n_{chave}"] = n + 1
            st.rerun()


def contexto_fontes(dados, consulta):
    base = ""
    if dados.get("usar_fontes_sistema"):
        base = FONTES_DO_SISTEMA + "\n" + dados.get("referencias_texto", "")[:4000]
    trechos = trechos_relevantes(carregar_fontes() or [], consulta)
    return f"\n\nFontes:\n{base}\n\nTRECHOS DOS PDFs:\n{trechos or 'nenhum'}"


REGRAS_IA = (
    "Escreva em português do Brasil, em markdown, sem emojis e sem frases de introdução. "
    "Use apenas os dados fornecidos; o que não foi informado deve ser dito como não informado. "
    "Não invente referências. Só cite uma fonte, no formato (nome do PDF, p. X), quando a afirmação estiver "
    "nos trechos fornecidos; não comente o que falta neles. Explicite incertezas."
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
    fontes = contexto_fontes(dados, texto_prescricao(p) + " " + p.get("admissao", "")[:2000])
    res = escrever_gemini(
        f"{instrucao}\n\n{REGRAS_IA}\n\nAdmissão: {p.get('admissao','')[:6000]}\n"
        f"Evoluções: {p.get('evolucao_livre','')[-8000:]}\n"
        f"Prescrição:\n{texto_prescricao(p)}\nExames:\n{texto_exames_ia(p)}{fontes}"
    )
    if res:
        p[chave] = res
    return bool(res)


def gerar_resumo_caso(p, dados):
    base = f"Admissão: {p.get('admissao','')}\nEvoluções: {p.get('evolucao_livre','')}\nExames:\n{texto_exames_ia(p)}\nPrescrição:\n{texto_prescricao(p)}"
    comum = (
        f"{REGRAS_IA} Não use mnemônicos, diagramas em texto, setas soltas, tabelas nem nome do paciente. "
        "Não repita a admissão. Quando as evoluções divergirem, vale a mais recente pela data escrita no texto. "
        "Não troque dose terapêutica por profilática: aponte a divergência."
    )
    base += contexto_fontes(dados, p.get("admissao", "")[:3000] + " " + texto_prescricao(p))
    st.markdown("**Síntese do caso**")
    sintese = escrever_gemini(
        f"Faça a síntese do caso em no máximo 150 palavras: quem é, queixa e tempo, achados decisivos, "
        f"hipótese principal, problemas ativos e situação atual. {comum}\n\n{base}"
    )
    if not sintese:
        return False
    p["sintese_caso"], p["interpretacao_caso"] = sintese, ""
    salvar_dados(dados)  # a síntese fica guardada mesmo se a interpretação falhar
    st.markdown("**Interpretação do caso**")
    interpretacao = escrever_gemini(
        "Interprete o caso como um preceptor discutindo à beira do leito, com profundidade e de forma didática, "
        "explicando o porquê de cada ligação. Entre 800 e 1200 palavras. Não repita a admissão nem a síntese. Títulos:\n"
        "### O fio condutor (como os problemas se ligam, em um parágrafo)\n"
        "### Problema por problema (para cada um: fisiopatologia passo a passo, dados do paciente a favor e contra, "
        "gravidade e conduta atual com a justificativa)\n"
        "### Diagnósticos diferenciais (o que favorece, o que afasta e qual exame decide)\n"
        "### Exames em conjunto (tendência, o que cada alteração significa aqui e o que não se explica)\n"
        "### Riscos e complicações (o que vigiar e qual sinal muda a conduta)\n"
        "### Lacunas e contradições no registro\n"
        "### Perguntas que o preceptor faria (4 perguntas com respostas curtas)\n"
        f"{comum}\n\n{base}",
        modelos=MODELOS_GEMINI, nivel="low",
    )
    if not interpretacao:
        return False
    p["interpretacao_caso"] = interpretacao
    return True


def gerar_soap(p, dados):
    res = chamar_gemini(
        f"Resumo SOAP conciso, com S, O, A e P em títulos separados. {REGRAS_IA}\nAdmissão: {p.get('admissao','')}\n"
        f"Evoluções: {p.get('evolucao_livre','')}\nExames:\n{texto_exames_ia(p)}\nPrescrição:\n{texto_prescricao(p)}"
        + contexto_fontes(dados, p.get('admissao', '')[:3000] + ' ' + texto_prescricao(p))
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
                st.session_state["aviso_adm"] = "Admissão salva."
                st.rerun()
    if "aviso_adm" in st.session_state:
        st.success(st.session_state.pop("aviso_adm"))
    vazio = not p.get("admissao", "").strip()
    if st.button("Gerar síntese e interpretação do caso", key=f"sint_{pid}", disabled=vazio):
        st.caption("O texto vai aparecendo abaixo enquanto é escrito. Não feche a página até terminar.")
        if gerar_resumo_caso(p, dados):
            salvar_dados(dados)
            st.session_state[f"novo_{pid}"] = True
            st.rerun()
    recem_gerado = st.session_state.pop(f"novo_{pid}", False)
    for chave, titulo in (("sintese_caso", "Síntese do caso"), ("interpretacao_caso", "Interpretação do caso")):
        if p.get(chave):
            with st.expander(titulo, expanded=recem_gerado):
                st.markdown(p[chave])


def data_no_texto(texto):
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
    for e in ordenadas:
        dt = data_evolucao(e)
        titulo = dt.strftime("%d/%m/%Y") if dt != datetime.min else e.get("data_hora", "Registro")
        with st.expander(f"Evolução de {titulo}", expanded=False):
            novo = st.text_area("Texto", value=e.get("texto", ""), height=160, key=f"ev_{pid}_{e['id']}", label_visibility="collapsed")
            c1, c2 = st.columns(2)
            if c1.button("Salvar alteração", key=f"evs_{pid}_{e['id']}"):
                e["texto"] = novo.strip()
                sync_evolucoes(p)
                if salvar_dados(dados):
                    st.session_state.pop(f"ev_{pid}_{e['id']}", None)
                    st.rerun()
            if c2.checkbox("Quero excluir", key=f"evx_{pid}_{e['id']}") and c2.button("Excluir", key=f"evd_{pid}_{e['id']}"):
                p["evolucoes_lista"] = [x for x in p["evolucoes_lista"] if x is not e]
                p["evolucao_livre"] = ""
                sync_evolucoes(p); salvar_dados(dados); st.rerun()


def importar_pdf(p, dados):
    pid = p["id"]
    with st.expander("Extrair exames de um PDF", expanded=bool(st.session_state.get(f"draft_{pid}"))):
        arq = st.file_uploader("PDF", type=["pdf"], key=f"pdf_{pid}", label_visibility="collapsed")
        if arq and st.button("Processar PDF", key=f"bpdf_{pid}"):
            itens, erro = extrair_exames_pdf(arq)
            st.session_state.pop(f"ed_{pid}", None)
            st.session_state[f"draft_{pid}"] = itens
            if erro:
                st.warning(erro)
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


TIPOS_IMAGEM = ["Radiografia", "Ultrassonografia", "Tomografia", "Ressonância", "Ecocardiograma", "Doppler", "Endoscopia", "Colonoscopia", "ECG", "Outro"]


def limpar_identificacao(texto):
    """Tira as linhas de cabeçalho que identificam o paciente (não garante retirar tudo)."""
    padrao = re.compile(r"^\s*(nome|paciente|registro|prontu[aá]rio|same|data de nasc\w*|data nasc\w*|nascimento|d\.?n\.?|cpf|rg|cns|cart[aã]o|nome da m[aã]e|m[aã]e|endere[cç]o|telefone)\b[^:\n]{0,25}:", re.I)
    return "\n".join(l for l in (texto or "").splitlines() if not padrao.match(l)).strip()


def reconhecer_laudo(texto):
    """Sugere tipo, região e data sem usar a IA."""
    tipos = [
        (r"ecocardio", "Ecocardiograma"), (r"doppler", "Doppler"), (r"colonoscop", "Colonoscopia"),
        (r"endoscop|esofagogastro", "Endoscopia"), (r"resson[aâ]ncia", "Ressonância"), (r"tomografi", "Tomografia"),
        (r"ultrass?on|ultra-?som|ecografi|\busg\b", "Ultrassonografia"), (r"eletrocardio|\becg\b", "ECG"),
        (r"radiografi|raios?[- ]?x\b", "Radiografia"),
    ]
    tipo = "Outro"
    for trecho in (texto[:600], texto):
        tipo = next((t for padrao, t in tipos if re.search(padrao, trecho, re.I)), "Outro")
        if tipo != "Outro":
            break
    m = re.search(
        r"(?:tomografia(?: computadorizada)?|ultrass?onografia|resson[aâ]ncia(?: nuclear)? magn[eé]tica|radiografia|ecografia|doppler(?: colorido)?)"
        r"[ \t]+(?:de |do |da |dos |das )([^\n.:;]{3,40})", texto, re.I,
    )
    regiao = m.group(1).strip().lower() if m else ""
    linhas = [l for l in texto.splitlines() if not re.search(r"nasc", l, re.I)]
    preferidas = [l for l in linhas if re.search(r"data do exame|realiza|atendimento|coleta|emiss|data\s*:", l, re.I)]
    data = None
    for l in preferidas + linhas:
        m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", l)
        if m:
            data = parse_dt(m.group(0))
            if data:
                break
    return tipo, regiao, data.date() if data else None


def ler_laudo_pdf(arquivo):
    """Texto do laudo e mensagem de erro. PDF com texto é lido na hora; imagem vai para a IA."""
    try:
        leitor = PdfReader(arquivo)
        if leitor.is_encrypted and not leitor.decrypt(""):
            return "", "Este PDF é protegido por senha. Use Imprimir > Salvar como PDF e envie a cópia."
        texto = "\n".join((pg.extract_text() or "").strip() for pg in leitor.pages).strip()
    except Exception as e:
        return "", f"Não consegui abrir este PDF: {e}"
    if len(texto) >= 200:
        return anonimizar_texto(limpar_identificacao(texto)), ""
    area, ultimo = st.empty(), None
    prompt = ("Transcreva o laudo deste exame, com a data do exame, o nome do exame, os achados e a conclusão, sem resumir nem inventar. "
              "Não transcreva nome, registro, data de nascimento nem outros dados de identificação do paciente.")
    pdf = types.Part.from_bytes(data=arquivo.getvalue(), mime_type="application/pdf")
    for modelo in MODELOS_RAPIDOS:
        lido = ""
        try:
            for parte in client.models.generate_content_stream(model=modelo, contents=[prompt, pdf], config=config_gemini(modelo, False)):
                lido += parte.text or ""
                area.markdown(lido)
            if lido.strip():
                area.empty()
                return anonimizar_texto(limpar_identificacao(lido)), ""
        except Exception as e:
            ultimo = e
    area.empty()
    return "", f"A IA não conseguiu ler o PDF agora: {ultimo}"


def guardar_imagem(p, dados, tipo, regiao, dia, laudo):
    iid = f"img_{int(time.time()*1000)}"
    p["imagens"].append({"id": iid, "tipo": tipo, "regiao": regiao.strip(),
                         "data": dia.strftime("%d/%m/%Y"), "laudo": laudo, "analise": ""})
    p["evolucao_imagem"] = ""
    if salvar_dados(dados):
        st.session_state["gerar_img"] = iid
        return True
    return False


def gerar_evolucao_imagem(p):
    res = escrever_gemini(
        "Escreva a evolução dos exames de imagem em no máximo 150 palavras, em ordem de data. Primeiro, um tópico por exame: "
        "data, exame e achado principal. Depois, um parágrafo 'Comparação:' dizendo o que surgiu, mudou, persistiu ou resolveu. "
        "Só compare exames que avaliem a mesma região; se não forem comparáveis, diga. Não acrescente achados. "
        f"{REGRAS_IA}\n\nLaudos:\n{texto_imagens_ia(p)}"
    )
    if res:
        p["evolucao_imagem"] = res
    return bool(res)


def importar_laudo_pdf(p, dados):
    pid = p["id"]
    n = st.session_state.get(f"n_img_{pid}", 0)
    with st.expander("Adicionar laudo por PDF", expanded=True):
        arq = st.file_uploader("PDF do laudo", type=["pdf"], key=f"up_img_{pid}_{n}", label_visibility="collapsed")
        if not arq:
            return
        chave = f"lido_img_{pid}_{n}_{arq.name}_{arq.size}"
        if chave not in st.session_state:
            st.session_state[chave] = ler_laudo_pdf(arq)
        texto, erro = st.session_state[chave]
        if erro:
            st.warning(erro)
            if st.button("Tentar de novo", key=f"re_{chave}"):
                st.session_state.pop(chave)
                st.rerun()
            return
        tipo, regiao, data = reconhecer_laudo(texto)
        with st.form(f"form_{chave}"):
            st.caption("Confira os campos e o texto antes de salvar. Apague qualquer dado que identifique o paciente.")
            if not data:
                st.caption("Não achei a data no laudo: confira o campo de data.")
            c1, c2, c3 = st.columns(3)
            tipo = c1.selectbox("Exame", TIPOS_IMAGEM, index=TIPOS_IMAGEM.index(tipo))
            regiao = c2.text_input("Região", value=regiao)
            dia = c3.date_input("Data do exame", value=data or hoje(), format="DD/MM/YYYY")
            laudo = st.text_area("Laudo lido do PDF", value=texto, height=220)
            if st.form_submit_button("Salvar laudo", type="primary") and laudo.strip():
                if guardar_imagem(p, dados, tipo, regiao, dia, laudo.strip()):
                    st.session_state[f"n_img_{pid}"] = n + 1
                    st.rerun()


def analisar_imagem(p, dados, item):
    res = escrever_gemini(
        "Analise o laudo abaixo para uma estudante de medicina, de forma didática e curta (até 180 palavras). Formato:\n"
        "### Síntese do laudo\n(os achados que importam, em tópicos)\n"
        "### Descrição clínica\n(um parágrafo pronto para o prontuário, ligando o exame ao quadro do paciente)\n"
        "### Interpretação\n(o que os achados significam, hipóteses, o que o exame não responde e o próximo passo a discutir)\n"
        f"Não acrescente achados que não estejam no laudo nem use o nome do paciente. {REGRAS_IA}\n\n"
        f"Exame: {item['tipo']} {item.get('regiao','')} em {item.get('data','')}\nLaudo:\n{item['laudo']}\n\n"
        f"Admissão: {p.get('admissao','')[:2500]}\nEvoluções: {p.get('evolucao_livre','')[-2000:]}"
        + contexto_fontes(dados, item["laudo"])[:4000]
    )
    if res:
        item["analise"] = res
    return bool(res)


def tela_imagem(p, dados):
    pid = p["id"]
    importar_laudo_pdf(p, dados)
    with st.expander("Digitar ou colar um laudo"):
        with st.form(f"img_{pid}", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            tipo = c1.selectbox("Exame", TIPOS_IMAGEM)
            regiao = c2.text_input("Região (ex.: abdome e pelve)")
            dia = c3.date_input("Data do exame", value=hoje(), format="DD/MM/YYYY")
            laudo = st.text_area("Descrição do laudo", height=200)
            if st.form_submit_button("Salvar e gerar síntese", type="primary"):
                if not laudo.strip():
                    st.warning("Escreva o laudo.")
                elif guardar_imagem(p, dados, tipo, regiao, dia, laudo.strip()):
                    st.rerun()

    novo = st.session_state.pop("gerar_img", None)
    for item in p["imagens"]:
        if item["id"] == novo:
            with st.container(border=True):
                if analisar_imagem(p, dados, item):
                    salvar_dados(dados)
                    if len(p["imagens"]) > 1:
                        st.markdown("**Evolução dos exames de imagem**")
                        if gerar_evolucao_imagem(p):
                            salvar_dados(dados)
                    st.rerun()

    if len(p["imagens"]) > 1:
        with st.container(border=True):
            st.markdown("**Evolução dos exames de imagem**")
            if p.get("evolucao_imagem"):
                st.markdown(p["evolucao_imagem"])
            if st.button("Atualizar evolução" if p.get("evolucao_imagem") else "Gerar evolução", key=f"evimg_{pid}"):
                if gerar_evolucao_imagem(p):
                    salvar_dados(dados); st.rerun()

    ordenadas = sorted(p["imagens"], key=lambda x: parse_dt(x.get("data")) or datetime.min, reverse=True)
    for i, item in enumerate(ordenadas):
        iid = item["id"]
        with st.expander(f"{item['data']} · {item['tipo']} {item.get('regiao','')}", expanded=(i == 0)):
            if item.get("analise"):
                st.markdown(item["analise"])
            if st.button("Gerar de novo" if item.get("analise") else "Gerar síntese", key=f"gi_{iid}"):
                if analisar_imagem(p, dados, item):
                    salvar_dados(dados); st.rerun()
            if st.toggle("Ver ou corrigir o laudo", key=f"vl_{iid}"):
                laudo = st.text_area("Laudo", value=item["laudo"], height=220, key=f"ld_{iid}")
                if st.button("Salvar laudo", key=f"sl_{iid}"):
                    item["laudo"], item["analise"] = laudo.strip(), ""
                    p["evolucao_imagem"] = ""
                    salvar_dados(dados); st.rerun()
                if st.checkbox("Quero excluir este exame", key=f"xi_{iid}") and st.button("Excluir", key=f"di_{iid}"):
                    p["imagens"] = [x for x in p["imagens"] if x is not item]
                    p["evolucao_imagem"] = ""
                    salvar_dados(dados); st.rerun()
    if p["imagens"]:
        st.caption("Texto gerado por IA: confira sempre com o laudo original.")


def tela_exames(p, dados):
    parte = st.segmented_control("Tipo de exame", ["Laboratoriais", "Imagem"], default="Laboratoriais",
                                 key=f"tipo_exame_{p['id']}", label_visibility="collapsed")
    if parte == "Imagem":
        tela_imagem(p, dados)
    else:
        tela_laboratorio(p, dados)


def tela_laboratorio(p, dados):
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
            if gerar_soap(p, dados):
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
    for c in p.get("fotos", []):
        u = url_foto(c)
        if u:
            cols[p["fotos"].index(c) % 3].image(u)


# ---------------------------------------------------------------- Caderno de Erros

def hoje():
    return datetime.now(ZoneInfo("America/Bahia")).date()


def baixar_fotos(caminhos):
    partes = []
    for c in caminhos:
        try:
            raw = supabase.storage.from_(BUCKET_FOTOS).download(c)
            tipo = "image/png" if c.lower().endswith(".png") else "image/jpeg"
            partes.append(types.Part.from_bytes(data=raw, mime_type=tipo))
        except Exception as e:
            st.warning(f"Não consegui abrir uma foto: {e}")
    return partes


def gerar_comentario(q, dados):
    areas = ", ".join(CRONOGRAMA)
    consulta = f"{q.get('enunciado','')} {q.get('gabarito','')}"
    prompt = (
        "Você é preceptor de prova de residência médica. A primeira linha da resposta deve ser exatamente "
        f"'TEMA: área | assunto', com a área escolhida entre: {areas}.\n"
        "Depois, de forma muito didática, com frases curtas:\n"
        "### Gabarito comentado\n(por que a resposta correta está certa; comente as alternativas, se houver)\n"
        "### Onde eu errei\n(por que a resposta que marquei não serve e que raciocínio leva a confundir)\n"
        "### Fisiopatologia passo a passo\n(do mecanismo até o achado da questão)\n"
        "### Para guardar\n(até 3 tópicos e um mnemônico, se ajudar)\n"
        "Use as fotos, se houver. Se o gabarito informado parecer errado ou a questão estiver incompleta, avise logo no início.\n"
        f"{REGRAS_IA}\n\nEnunciado: {q.get('enunciado','')}\nResposta correta: {q.get('gabarito','')}\n"
        f"Resposta que marquei: {q.get('marcada','') or 'não informada'}" + contexto_fontes(dados, consulta)
    )
    res = escrever_gemini(prompt, baixar_fotos(q.get("fotos", [])))
    if not res:
        return False
    m = re.match(r"^\W*TEMA:\s*([^|\n]+)\|([^\n]+)\n?", res)
    if m:
        q["area"] = q.get("area") or m.group(1).strip(" *")
        q["tema"] = q.get("tema") or m.group(2).strip(" *")
        res = res[m.end():].strip()
    q["comentario"] = res
    return True


def tela_questoes(dados):
    questoes = dados["caderno_erros"]
    provas = sorted({x["titulo"] for x in dados["registro_provas"]} | {q["prova"] for q in questoes if q.get("prova")})

    with st.expander("+ Nova questão"):
        with st.form("nova_questao", clear_on_submit=True):
            enunciado = st.text_area("Enunciado (com as alternativas)", height=180)
            c1, c2 = st.columns(2)
            correta = c1.text_input("Resposta correta")
            marcada = c2.text_input("Resposta que marquei")
            fotos = st.file_uploader("Fotos da questão (se houver)", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
            c1, c2 = st.columns(2)
            origem = c1.selectbox("Origem", ["Questões avulsas"] + provas)
            nova_prova = c2.text_input("Ou escreva o nome de uma prova nova")
            if st.form_submit_button("Salvar e gerar revisão", type="primary"):
                if not (enunciado.strip() or fotos) or not correta.strip():
                    st.warning("Preencha o enunciado (ou envie a foto) e a resposta correta.")
                else:
                    qid = f"q_{int(time.time()*1000)}"
                    enviadas = [c for c in (upload_foto(f, f"erros/{qid}") for f in fotos or []) if c]
                    prova = nova_prova.strip() or ("" if origem == "Questões avulsas" else origem)
                    questoes.append({"id": qid, "enunciado": enunciado.strip(), "gabarito": correta.strip(),
                                     "marcada": marcada.strip(), "fotos": enviadas, "prova": prova,
                                     "criada_em": hoje().isoformat()})
                    if salvar_dados(dados):
                        st.session_state["gerar_q"] = qid
                        st.rerun()

    novo_id = st.session_state.pop("gerar_q", None)
    nova = next((q for q in questoes if q["id"] == novo_id), None)
    if nova:
        with st.container(border=True):
            st.markdown("**Revisão da questão que você acabou de salvar**")
            if gerar_comentario(nova, dados):
                salvar_dados(dados)

    if not questoes:
        st.info("Nenhuma questão salva ainda.")
        return
    modo = st.radio("Agrupar por", ["Tema", "Prova"], horizontal=True)
    grupos = {}
    for q in questoes:
        chave = (q.get("area") or "Sem tema (gere a revisão)") if modo == "Tema" else (q.get("prova") or "Questões avulsas")
        grupos.setdefault(chave, []).append(q)
    grupo = st.pills("Grupo", sorted(grupos), format_func=lambda g: f"{g} ({len(grupos[g])})", key=f"grupo_q_{modo}", label_visibility="collapsed")
    if not grupo:
        st.caption("Clique em um grupo para ver as questões.")
        return
    for q in sorted(grupos.get(grupo, []), key=lambda q: q.get("tema", "")):
        qid = q["id"]
        rotulo = q.get("tema") or q.get("enunciado", "")[:70] or "Questão com foto"
        with st.expander(rotulo):
            st.write(q.get("enunciado", ""))
            for c in q.get("fotos", []):
                u = url_foto(c)
                if u:
                    st.image(u, width=500)
            st.markdown(f"**Resposta correta:** {q.get('gabarito','')}")
            st.markdown(f"**Marquei:** {q.get('marcada') or 'não informada'}")
            if q.get("comentario"):
                st.markdown(q["comentario"])
            else:
                if q.get("revisao"):
                    st.markdown(f"**Anotação antiga:** {q['revisao']}")
                if q.get("flashcard"):
                    st.markdown(f'<div class="fc-box">{flashcard_html(q["flashcard"])}</div>', unsafe_allow_html=True)
            if st.button("Gerar revisão de novo" if q.get("comentario") else "Gerar revisão", key=f"gq_{qid}"):
                if gerar_comentario(q, dados):
                    salvar_dados(dados); st.rerun()
            if st.toggle("Editar ou excluir", key=f"edq_{qid}"):
                with st.form(f"form_{qid}"):
                    en = st.text_area("Enunciado", value=q.get("enunciado", ""), height=160)
                    co = st.text_input("Resposta correta", value=q.get("gabarito", ""))
                    ma = st.text_input("Resposta que marquei", value=q.get("marcada", ""))
                    ar = st.text_input("Área", value=q.get("area", ""))
                    te = st.text_input("Tema", value=q.get("tema", ""))
                    pr = st.text_input("Prova (vazio = avulsa)", value=q.get("prova", ""))
                    mais = st.file_uploader("Acrescentar fotos", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
                    if st.form_submit_button("Salvar alterações"):
                        q.update(enunciado=en.strip(), gabarito=co.strip(), marcada=ma.strip(), area=ar.strip(), tema=te.strip(), prova=pr.strip())
                        q.setdefault("fotos", []).extend(c for c in (upload_foto(f, f"erros/{qid}") for f in mais or []) if c)
                        salvar_dados(dados); st.rerun()
                if st.checkbox("Quero excluir esta questão", key=f"xq_{qid}") and st.button("Excluir", key=f"dq_{qid}"):
                    dados["caderno_erros"] = [x for x in questoes if x is not q]
                    salvar_dados(dados); st.rerun()


# ---------------------------------------------------------------- Cronograma

INTERVALOS = {"Fácil": 30, "Médio": 15, "Difícil": 7}
TOTAL_REVISOES = 30


def datas_revisao(reg):
    feitas = [date.fromisoformat(d) for d in reg.get("revisoes", [])]
    saida = [(d, True) for d in feitas]
    passo = INTERVALOS.get(reg.get("dificuldade"))
    base = feitas[-1] if feitas else (date.fromisoformat(reg["vi_em"]) if reg.get("vi_em") else None)
    if passo and base and reg.get("vi_em"):
        faltam = max(TOTAL_REVISOES - len(feitas), 0)
        saida += [(base + timedelta(days=passo * k), False) for k in range(1, faltam + 1)]
    return saida[:TOTAL_REVISOES]


def dias_sem_ver(reg):
    datas = [d for d in [reg.get("vi_em"), reg.get("li_em"), *reg.get("revisoes", [])] if d]
    return (hoje() - date.fromisoformat(max(datas))).days if datas else None


def datas_agenda(reg):
    pendentes = [d for d, feita in datas_revisao(reg) if not feita]
    if pendentes and pendentes[0] < hoje():
        atraso = hoje() - pendentes[0]
        pendentes = [d + atraso for d in pendentes]
    return pendentes


def link_google_agenda(titulo, reg):
    datas = datas_agenda(reg)
    if not datas:
        return None
    passo = INTERVALOS[reg["dificuldade"]]
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE", "text": f"Revisar: {titulo}",
        "dates": f"{datas[0]:%Y%m%d}/{datas[0] + timedelta(days=1):%Y%m%d}",
        "recur": f"RRULE:FREQ=DAILY;INTERVAL={passo};COUNT={len(datas)}",
    })


def arquivo_agenda(itens):
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Caderno Clinico//PT"]
    for chave, titulo, reg in itens:
        for n, d in enumerate(datas_agenda(reg), start=len(reg.get("revisoes", [])) + 1):
            nome = f"Revisão {n}: {titulo}".replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
            linhas += ["BEGIN:VEVENT", f"UID:{uuid5(NAMESPACE_URL, chave + str(n))}@caderno",
                       f"DTSTAMP:{datetime.utcnow():%Y%m%dT%H%M%SZ}", f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
                       f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}", f"SUMMARY:{nome}", "END:VEVENT"]
    return "\r\n".join(linhas + ["END:VCALENDAR"])


ASSUNTOS_INTEIROS = (
    "Trauma II", "Preparo Pré-Operatório", "Doenças Cirúrgicas do Intestino II", "Lesões Precursoras", "Anemias I",
    "Cirrose e suas Complicações", "SUS I", "Sofrimento Fetal", "Introdução à Reumatologia",
)


def separar_assuntos_compostos(nome):
    texto = str(nome).strip()
    if texto.startswith(ASSUNTOS_INTEIROS):
        return [texto]
    partes, atual, profundidade = [], [], 0
    i = 0
    while i < len(texto):
        caractere = texto[i]
        if caractere == "(":
            profundidade += 1
        elif caractere == ")":
            profundidade = max(0, profundidade - 1)
        if caractere == "/" and profundidade == 0 and i > 0 and i + 1 < len(texto) \
                and texto[i - 1].isspace() and texto[i + 1].isspace():
            parte = "".join(atual).strip(" .")
            if parte:
                partes.append(parte)
            atual = []
        else:
            atual.append(caractere)
        i += 1
    parte = "".join(atual).strip(" .")
    if parte:
        partes.append(parte)
    return partes or [texto]


def _parse_iso_date(val):
    if not val:
        return None
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def chave_aulas(bloco, aulas):
    # assuntos que dividem o mesmo módulo de aulas compartilham as marcações
    return f"{bloco}|{uuid5(NAMESPACE_URL, chr(10).join(aulas)).hex[:10]}"


def proxima_revisao_aula(reg):
    passo = INTERVALOS.get(reg.get("dificuldade"))
    feitas = reg.get("revisoes", [])
    base = max(feitas) if feitas else reg.get("vi_em")
    if not passo or not base or not reg.get("vi_em"):
        return None
    return date.fromisoformat(base) + timedelta(days=passo)


def aulas_vencidas(dados, bloco, aulas):
    status = dados.get("aulas_status", {}).get(chave_aulas(bloco, aulas), {})
    datas = [proxima_revisao_aula(status.get(a, {})) for a in aulas]
    return [d for d in datas if d and d <= hoje()]


def limpar_assunto(dados, chave):
    dados["cronograma"].pop(chave, None)
    for prefixo in ("vi_", "li_", "dif_", "dvi_", "conf_"):
        st.session_state.pop(prefixo + chave, None)
    salvar_dados(dados)


def limpar_aulas(dados, chave, ck):
    dados.get("aulas_status", {}).pop(ck, None)
    st.session_state[f"v_{ck}"] = st.session_state.get(f"v_{ck}", 0) + 1
    st.session_state.pop(f"confa_{chave}", None)
    salvar_dados(dados)


def e_bonus(aula):
    return aula.startswith("Bônus:")


def contar_aulas(dados, bloco, aulas, bonus):
    status = dados.get("aulas_status", {}).get(chave_aulas(bloco, aulas), {})
    grupo = [a for a in aulas if e_bonus(a) == bonus]
    return sum(1 for a in grupo if status.get(a, {}).get("vi_em")), len(grupo)


def tabela_aulas(dados, chave, bloco, aulas, so_bonus=False):
    ck = chave_aulas(bloco, aulas)
    status = dados.get("aulas_status", {}).get(ck, {})
    dia = hoje().isoformat()
    mostradas = [a for a in aulas if e_bonus(a)] if so_bonus else aulas
    linhas = []
    for a in mostradas:
        x = status.get(a, {})
        linhas.append({
            "Aula": a.removeprefix("Bônus: ") if so_bonus else a.removeprefix("Videoaulas: "), "Assisti": bool(x.get("vi_em")), "Resumo": bool(x.get("resumo")),
            "Anotei": bool(x.get("anotacoes")), "Dificuldade": x.get("dificuldade") or "—",
            "Revisei": dia in x.get("revisoes", []), "Nº rev.": len(x.get("revisoes", [])),
            "Próxima": f"{proxima_revisao_aula(x):%d/%m/%y}" if proxima_revisao_aula(x) else "—",
        })
    versao = st.session_state.get(f"v_{ck}", 0)
    with st.form(f"form_aulas_{chave}"):
        st.caption("Marque o que fez e clique em Salvar aulas. 'Revisei' vale para hoje. A próxima revisão depende da dificuldade: "
                   "fácil 30 dias, médio 15, difícil 7.")
        ed = st.data_editor(
            pd.DataFrame(linhas), hide_index=True, height="content", width="stretch", key=f"ed_aulas_{chave}_{versao}",
            disabled=["Aula", "Nº rev.", "Próxima"],
            column_config={
                "Aula": st.column_config.TextColumn(width=280),
                "Assisti": st.column_config.CheckboxColumn(width=75),
                "Resumo": st.column_config.CheckboxColumn(width=80),
                "Anotei": st.column_config.CheckboxColumn(width=75, help="Fiz anotações"),
                "Dificuldade": st.column_config.SelectboxColumn(options=["—", *INTERVALOS], width=100),
                "Revisei": st.column_config.CheckboxColumn(width=75, help="Revisei hoje"),
                "Nº rev.": st.column_config.NumberColumn(width=75, help="Quantas revisões já fiz"),
                "Próxima": st.column_config.TextColumn(width=80, help="Data da próxima revisão"),
            },
        )
        if st.form_submit_button("Salvar aulas", type="primary"):
            novo = dict(status)
            for a, linha in zip(mostradas, ed.to_dict("records")):
                x = dict(status.get(a, {}))
                revisou = bool(linha["Revisei"])
                # quem revisou a aula já a assistiu
                x["vi_em"] = (x.get("vi_em") or dia) if linha["Assisti"] or revisou else None
                x["resumo"], x["anotacoes"] = bool(linha["Resumo"]), bool(linha["Anotei"])
                x["dificuldade"] = linha["Dificuldade"] if linha["Dificuldade"] in INTERVALOS else None
                feitas = [d for d in x.get("revisoes", []) if d != dia]
                x["revisoes"] = feitas + [dia] if revisou else feitas
                if any(x.values()):
                    novo[a] = x
                else:
                    novo.pop(a, None)
            dados.setdefault("aulas_status", {})[ck] = novo
            if salvar_dados(dados):
                st.session_state[f"v_{ck}"] = versao + 1
                st.rerun()
    if status and not so_bonus and st.checkbox("Quero apagar as marcações das aulas deste módulo", key=f"confa_{chave}"):
        st.button("Apagar marcações das aulas", key=f"limpara_{chave}", on_click=limpar_aulas, args=(dados, chave, ck))


def cartao_assunto(dados, chave, bloco, nome, aulas):
    reg = dados["cronograma"].get(chave, {})
    with st.container(border=True):
        st.markdown(f"**{nome}** ({bloco})")
        c1, c2, c3 = st.columns(3)
        vi = c1.checkbox("Vi o conteúdo e fiz o resumo", value=bool(reg.get("vi_em")), key=f"vi_{chave}")
        li = c2.checkbox("Li o resumo", value=bool(reg.get("li_em")), key=f"li_{chave}")
        opcoes = list(INTERVALOS)
        dif = c3.radio("Achei o assunto", opcoes, horizontal=True, key=f"dif_{chave}",
                       index=opcoes.index(reg["dificuldade"]) if reg.get("dificuldade") in opcoes else None)
        vi_em = None
        if vi:
            vi_em = st.date_input("Dia em que vi", value=date.fromisoformat(reg["vi_em"]) if reg.get("vi_em") else hoje(),
                                  format="DD/MM/YYYY", key=f"dvi_{chave}")
        novo = {**reg, "vi_em": vi_em.isoformat() if vi_em else None,
                "li_em": (reg.get("li_em") or hoje().isoformat()) if li else None, "dificuldade": dif}
        if novo != reg and (vi or li or dif or reg):
            dados["cronograma"][chave] = novo
            salvar_dados(dados); st.rerun()

        datas = datas_revisao(reg)
        if datas:
            st.markdown("  |  ".join(f"**R{i}** {d:%d/%m/%y}{' ✓' if feita else ''}" for i, (d, feita) in enumerate(datas, 1)))
        else:
            st.caption("Marque que viu o conteúdo e escolha a dificuldade para criar as datas de revisão.")

        feitas = reg.get("revisoes", [])
        st.caption("Para lançar questões feitas, use a parte 'Desempenho nas questões', abaixo da tabela.")

        c1, c2, c3 = st.columns(3)
        if c1.button("Revisei hoje", key=f"rev_{chave}", type="primary",
                     disabled=not datas or len(feitas) >= TOTAL_REVISOES or hoje().isoformat() in feitas):
            reg["revisoes"] = feitas + [hoje().isoformat()]
            salvar_dados(dados); st.rerun()
        if c2.button("Desfazer última revisão", key=f"des_{chave}", disabled=not feitas):
            reg["revisoes"] = feitas[:-1]
            salvar_dados(dados); st.rerun()
        if reg and st.checkbox("Quero apagar as marcações deste assunto", key=f"conf_{chave}"):
            st.button("Apagar marcações (vi, li, dificuldade e revisões)", key=f"limpar_{chave}",
                      on_click=limpar_assunto, args=(dados, chave))
        link = link_google_agenda(nome, reg)
        if link:
            c3.link_button("Pôr no Google Agenda", link)
        status = dados.get("aulas_status", {}).get(chave_aulas(bloco, aulas), {})
        av, at_ = contar_aulas(dados, bloco, aulas, False)
        bv, bt = contar_aulas(dados, bloco, aulas, True)
        extra = f" · bônus {bv}/{bt}" if bt else ""
        if st.toggle(f"Acompanhar as aulas deste módulo (aulas {av}/{at_}{extra})", key=f"aulas_{chave}"):
            tabela_aulas(dados, chave, bloco, aulas)


def migrar_questoes(dados):
    """Passa os lançamentos antigos (um por revisão) para a lista única de questões feitas."""
    lista = dados.setdefault("registro_questoes", [])
    mudou = False
    for chave, reg in dados.get("cronograma", {}).items():
        antigos = reg.pop("desempenho_revisoes", None)
        if antigos is None:
            continue
        mudou = True
        for n, item in (antigos.items() if isinstance(antigos, dict) else []):
            total = int(item.get("questoes", 0) or 0)
            if total:
                lista.append({"id": f"antigo_{chave}_{n}", "chave": chave, "data": item.get("data") or hoje().isoformat(),
                              "questoes": total, "acertos": int(item.get("acertos", 0) or 0)})
    if mudou:
        salvar_dados(dados)


def painel_questoes(dados, area, itens_area):
    lista = dados.setdefault("registro_questoes", [])
    nomes = {f"{bloco}|{nome}": f"{bloco} · {nome}" for bloco, nome, _ in itens_area}
    st.subheader("Desempenho nas questões")
    n = st.session_state.get("n_questoes", 0)

    with st.form(f"novas_questoes_{area}_{st.session_state.get('n_questoes', 0)}"):
        st.markdown("**Lançar questões feitas**")
        assunto = st.selectbox("Assunto", list(nomes), format_func=nomes.get, index=None,
                               placeholder="Escolha o assunto", key=f"q_assunto_{area}_{n}")
        c1, c2, c3 = st.columns(3)
        dia = c1.date_input("Dia que fiz", value=hoje(), format="DD/MM/YYYY", key=f"q_dia_{area}_{n}")
        total = c2.number_input("Questões feitas", min_value=0, step=1, key=f"q_total_{area}_{n}")
        acertos = c3.number_input("Acertos", min_value=0, step=1, key=f"q_acertos_{area}_{n}")
        adicionar = st.form_submit_button("Adicionar", type="primary")
    if adicionar:
        if not assunto or not total:
            st.warning("Escolha o assunto e informe quantas questões fez.")
        elif acertos > total:
            st.warning("Os acertos não podem passar do número de questões.")
        else:
            lista.append({"id": f"qf_{int(time.time()*1000)}", "chave": assunto, "data": dia.isoformat(),
                          "questoes": int(total), "acertos": int(acertos)})
            if salvar_dados(dados):
                st.session_state["n_questoes"] = n + 1
                st.rerun()

    da_area = sorted((x for x in lista if x.get("chave") in nomes), key=lambda x: (x.get("data", ""), nomes[x["chave"]]))
    total_q = sum(x["questoes"] for x in da_area)
    total_a = sum(x["acertos"] for x in da_area)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Questões feitas", total_q)
    m2.metric("Acertos", total_a)
    m3.metric("Erros", total_q - total_a)
    m4.metric("Taxa de acerto", f"{total_a / total_q * 100:.1f}%" if total_q else "—")

    if not da_area:
        st.info(f"Nenhuma questão lançada em {area} ainda.")
        return

    st.markdown("**Por assunto**")
    resumo = []
    for chave, rotulo in nomes.items():
        do_assunto = [x for x in da_area if x["chave"] == chave]
        if do_assunto:
            q, a = sum(x["questoes"] for x in do_assunto), sum(x["acertos"] for x in do_assunto)
            resumo.append({"Assunto": rotulo, "Questões": q, "Acertos": a, "Erros": q - a,
                           "Acertos (%)": f"{a / q * 100:.1f}%"})
    st.dataframe(pd.DataFrame(resumo), hide_index=True, height="content", width="stretch",
                 column_config={"Assunto": st.column_config.TextColumn(width=280)})

    st.markdown("**Lançamentos**")
    st.dataframe(
        pd.DataFrame([{"Data": f"{_parse_iso_date(x.get('data')):%d/%m/%Y}" if _parse_iso_date(x.get("data")) else "—",
                       "Assunto": nomes[x["chave"]], "Questões": x["questoes"], "Acertos": x["acertos"]} for x in da_area]),
        hide_index=True, height="content", width="stretch",
        column_config={"Assunto": st.column_config.TextColumn(width=280)},
    )
    por_id = {x["id"]: x for x in da_area}
    versao = st.session_state.get("v_questoes", 0)

    def rotulo(i):
        x = por_id[i]
        d = _parse_iso_date(x.get("data"))
        return f"{d:%d/%m/%Y} · {nomes[x['chave']]} · {x['acertos']}/{x['questoes']}" if d else nomes[x["chave"]]

    sel = st.selectbox("Corrigir ou apagar um lançamento", list(por_id), index=None, format_func=rotulo,
                       placeholder="Escolha o lançamento", key=f"q_sel_{area}_{versao}")
    if not sel:
        return
    x = por_id[sel]
    atual = _parse_iso_date(x.get("data")) or hoje()
    with st.form(f"corrigir_{sel}_{versao}"):
        assunto = st.selectbox("Assunto", list(nomes), index=list(nomes).index(x["chave"]), format_func=nomes.get)
        c1, c2, c3 = st.columns(3)
        dia = c1.date_input("Dia que fiz", value=atual, format="DD/MM/YYYY")
        total = c2.number_input("Questões feitas", min_value=1, step=1, value=max(x["questoes"], 1))
        acertos = c3.number_input("Acertos", min_value=0, step=1, value=x["acertos"])
        c1, c2 = st.columns(2)
        salvar = c1.form_submit_button("Salvar correção", type="primary")
        apagar = c2.form_submit_button("Apagar este lançamento")
    if salvar and acertos > total:
        st.warning("Os acertos não podem passar do número de questões.")
        return
    if salvar:
        x.update(chave=assunto, data=dia.isoformat(), questoes=int(total), acertos=int(acertos))
    if apagar:
        dados["registro_questoes"] = [y for y in lista if y["id"] != sel]
    if (salvar or apagar) and salvar_dados(dados):
        st.session_state["v_questoes"] = versao + 1
        st.rerun()


def tela_cronograma(dados):
    migrar_questoes(dados)
    registros = dados["cronograma"]
    todos = {}
    for area_nome, itens in CRONOGRAMA.items():
        for bloco_nome, assunto_original, aulas_item in itens:
            for assunto_individual in separar_assuntos_compostos(assunto_original):
                chave_item = f"{bloco_nome}|{assunto_individual}"
                todos[chave_item] = (area_nome, bloco_nome, assunto_individual, aulas_item)
    vistos = sum(1 for k in todos if registros.get(k, {}).get("vi_em"))
    st.progress(vistos / len(todos), text=f"{vistos} de {len(todos)} assuntos vistos")

    vencidas = []
    for k, reg in registros.items():
        pend = [d for d, feita in datas_revisao(reg) if not feita]
        if k in todos and pend and pend[0] <= hoje():
            vencidas.append((pend[0], k))
    modulos, vistos_mod = [], set()
    for k, (area_k, bloco_k, nome_k, aulas_k) in todos.items():
        ck = chave_aulas(bloco_k, aulas_k)
        atrasadas = aulas_vencidas(dados, bloco_k, aulas_k)
        if atrasadas and ck not in vistos_mod:
            vistos_mod.add(ck)
            modulos.append((area_k, nome_k, k, len(atrasadas)))
    total = len(vencidas) + sum(m[3] for m in modulos)
    with st.expander(f"Para revisar hoje ({total})", expanded=bool(total)):
        for d, k in sorted(vencidas):
            area, bloco, nome, _ = todos[k]
            st.button(f"{area}: {nome} (desde {d:%d/%m})", key=f"hoje_{k}",
                      on_click=lambda a=area, c=k: st.session_state.update(area_crono=a, assunto_aberto=c))
        for area_m, nome_m, k, qtd in modulos:
            st.button(f"{area_m}: {nome_m} ({qtd} aula(s) para revisar)", key=f"hojea_{k}",
                      on_click=lambda a=area_m, c=k: st.session_state.update(
                          {"area_crono": a, "assunto_aberto": c, f"aulas_{c}": True}))
    com_datas = [(k, todos[k][2], r) for k, r in registros.items() if k in todos and datas_agenda(r)]
    if com_datas:
        st.download_button("Baixar todas as revisões para o Google Agenda (.ics)", arquivo_agenda(com_datas),
                           file_name="revisoes.ics", mime="text/calendar")

    area = st.pills("Área", list(CRONOGRAMA), key="area_crono")
    if not area:
        st.caption("Escolha uma área.")
        return
    st.markdown("""<style>
    .st-key-seletor_assuntos .stButton > button {
        white-space: pre-line; overflow-wrap: anywhere; text-align: left;
        justify-content: flex-start; align-items: center; min-height: 3.4rem;
        height: auto; line-height: 1.25; padding: 0.55rem 0.7rem;
    }
    </style>""", unsafe_allow_html=True)
    itens_area = [(bloco, nome, aulas) for _, (a, bloco, nome, aulas) in todos.items() if a == area]
    with st.container(key="seletor_assuntos"):
        cols = st.columns(3)
        for i, (bloco, nome, _) in enumerate(itens_area):
            k = f"{bloco}|{nome}"
            marca = "✓ " if registros.get(k, {}).get("vi_em") else ""
            separador = " ·\n" if len(f"{bloco} · {nome}") > 34 else " · "
            cols[i % 3].button(f"{marca}{bloco}{separador}{nome}", key=f"as_{k}",
                               on_click=lambda c=k: st.session_state.update(assunto_aberto=c))
    aberto = st.session_state.get("assunto_aberto")
    if aberto in todos and todos[aberto][0] == area:
        cartao_assunto(dados, aberto, *todos[aberto][1:])

    st.subheader(f"Tabela de {area}")
    st.caption("Acompanhamento do conteúdo e das datas das revisões.")

    linhas_assuntos = []
    for bloco, nome, aulas_i in itens_area:
        status_i = dados.get("aulas_status", {}).get(chave_aulas(bloco, aulas_i), {})
        av, at_ = contar_aulas(dados, bloco, aulas_i, False)
        bv, bt = contar_aulas(dados, bloco, aulas_i, True)
        reg = registros.get(f"{bloco}|{nome}", {})
        datas = datas_revisao(reg)
        linha = {
            "Assunto": f"{bloco} · {nome}",
            "Vi e resumi": bool(reg.get("vi_em")),
            "Li o resumo": bool(reg.get("li_em")),
            "Aulas": f"{av}/{at_}",
            "Bônus": f"{bv}/{bt}" if bt else "—",
            "Dificuldade": reg.get("dificuldade") or "—",
        }
        for n in range(1, TOTAL_REVISOES + 1):
            linha[f"R{n}"] = (
                f"{datas[n-1][0]:%d/%m/%y}{' ✓' if datas[n-1][1] else ''}"
                if n <= len(datas) else ""
            )
        linhas_assuntos.append(linha)

    config_assuntos = {
        "Assunto": st.column_config.TextColumn("Assunto", width="medium"),
        "Vi e resumi": st.column_config.CheckboxColumn("Vi e resumi", width="small"),
        "Li o resumo": st.column_config.CheckboxColumn("Li o resumo", width="small"),
        "Aulas": st.column_config.TextColumn("Aulas", width="small", help="Aulas assistidas no módulo, sem os bônus"),
        "Bônus": st.column_config.TextColumn("Bônus", width="small", help="Aulas bônus assistidas"),
        "Dificuldade": st.column_config.TextColumn("Dificuldade", width="small"),
    }
    for n in range(1, TOTAL_REVISOES + 1):
        config_assuntos[f"R{n}"] = st.column_config.TextColumn(f"R{n}", width="small")
    st.dataframe(
        pd.DataFrame(linhas_assuntos),
        hide_index=True, height="content", width="stretch", column_config=config_assuntos,
    )

    painel_questoes(dados, area, itens_area)


# cronograma anual no modelo de 46 semanas; cada assunto aparece uma única vez
SEMANAS = {
    1: ['CIR 1|Conteúdo Compartilhado', 'INTRO 1|Orientações Iniciais no APP', 'NEF 1|Glomerulopatias I (Nefrítica / Alterações Assintomáticas / GNRP)', 'CIR 1|Trauma I - Avaliação Inicial e Trauma de Tórax'],
    2: ['NEF 1|Glomerulopatias II (Síndrome Nefrótica / Glomerulopatias nas Desordens Sistêmicas)', 'CIR 1|Trauma II - Trauma de Abdome / Pelve e TCE'],
    3: ['ATB 1|Antibioticoterapia', 'GIN 1|Ciclo Menstrual e Anticoncepção'],
    4: ['GIN 1|Amenorreia e Ovário Policístico', 'NEF 2|Distúrbio Hidroeletrolítico'],
    5: ['NEF 2|Distúrbio Ácido-Básico', 'OBS 1|Diagnóstico de Gravidez', 'OBS 1|Modificações do Organismo Materno e Pré-Natal'],
    6: ['PRE 1|Medidas de Saúde Coletiva', 'NEF 3|Insuficiência Renal'],
    7: ['PRE 2|Estudos Epidemiológicos', 'PED 1|Neonatologia I'],
    8: ['PED 1|Neonatologia II', 'CIR 2|Urologia'],
    9: ['REU 1|Introdução à Reumatologia / Artrites (Artrite Reumatoide / Espondiloartropatias Soronegativas)', 'PRE 2|Epidemiologia Clínica'],
    10: ['OBS 2|Assistência Clínica ao Parto e Parto Prematuro', 'REU 2|Colagenoses'],
    11: ['PRE 3|Vigilância da Saúde', 'PRE 3|Saúde do Trabalhador', 'PRE 3|Ética Médica'],
    12: ['PED 2|Aleitamento Materno', 'REU 2|Vasculites'],
    13: ['REU 1|Gota', 'REU 1|Febre Reumática', 'CIR 3|Preparo Pré-Operatório / Risco Cirúrgico e Complicações em Cirurgia'],
    14: ['HEM 1|Anemias I - Introdução / Ferropriva / Doença Crônica / Megaloblástica', 'CIR 3|Hérnias da Parede Abdominal'],
    15: ['HEM 1|Anemia II - Introdução às Anemias Hemolíticas Anemia Falciforme', 'PED 2|Crescimento e Desenvolvimento Normais. Puberdade Normal. Dever de Casa Puberdade Precoce'],
    16: ['HEM 2|Leucemias Agudas e Crônicas', 'HEM 2|Linfomas e Mieloma Múltiplo'],
    17: ['HEM 2|Distúrbios da Hemostasia', 'GIN 2|Sangramento Uterino Anormal', 'GIN 2|Endometriose e Infertilidade'],
    18: ['GAS 1|Doenças do Esôfago', 'GAS 1|Doenças do Estômago'],
    19: ['GAS 2|Doenças Clínicas do Intestino', 'GAS 2|Doenças Cirúrgicas do Intestino I - Vascular e Obstrução'],
    20: ['OBS 3|Sangramentos na Gravidez Parte I', 'GAS 2|Doenças Cirúrgicas do Intestino II - Diverticulose / Polipose / Câncer e Apendicite Aguda'],
    21: ['GAS 3|Conteúdo Compartilhado', 'GAS 3|Pancreatite Aguda e Crônica', 'GAS 3|Câncer de Pâncreas', 'OBS 3|Sangramentos na Gravidez Parte II e Doença Hemolítica Perinatal'],
    22: ['HEP 1|Introdução à Hepatologia', 'HEP 1|Hepatites Virais', 'CIR 2|Cicatrização de Feridas e Queimaduras'],
    23: ['HEP 2|Cirrose e suas Complicações / Hipertensão Porta (Tratamento Clínico e Cirúrgico) / Ascite', 'HEP 2|Cirrose e suas Causas'],
    24: ['GIN 3|Climatério', 'GIN 3|Distopia e Incontinência Urinária', 'GAS 3|Doença das Vias Biliares'],
    25: ['CAR 1|Arritmias I (Taquiarritmias)', 'PED 3|Distúrbios do Crescimento Desnutrição e Baixa Estatura'],
    26: ['PED 3|Imunização', 'CAR 1|Arritmias II (Bradiarritmias)', 'CAR 1|PCR'],
    27: ['GIN 4|Doença das Mamas e Ovários', 'CAR 2|Insuficiência Cardíaca'],
    28: ['CAR 2|Hipertensão Arterial Sistêmica', 'CAR 2|Crise Hipertensiva', 'CAR 2|Valvopatias'],
    29: ['CAR 3|Doença Arterial Coronariana IAM e Angina', 'PED 4|Diarreia Aguda e Desidratação na Infância'],
    30: ['GIN 5|Lesões Precursoras / Câncer de Colo Uterino e Endométrio', 'END 1|Tireoide'],
    31: ['PRE 4|SUS I - Evolução Histórica / Legislação e Financiamento', 'PRE 4|SUS II - Atenção Básica'],
    32: ['PED 4|Infecções Respiratórias Agudas (Parte I)', 'END 1|Doenças da Suprarrenal'],
    33: ['PED 4|Infecções Respiratórias Agudas (Parte II)', 'END 2|Diabetes Mellitus'],
    34: ['PNE 1|Asma e DPOC', 'OBS 4|Distúrbios Hipertensivos da Gestação', 'OBS 4|Diabetes e Gemelaridade'],
    35: ['PNE 1|Câncer de Pulmão', 'PNE 1|TEP', 'PED 5|Nefrologia Pediátrica'],
    36: ['PNE 2|Conteúdo Compartilhado', 'PNE 2|Tuberculose', 'PNE 2|Pneumonia e Complicações'],
    37: ['INF 1|AIDS', 'OBS 5|Sofrimento Fetal / Avaliação da Vitalidade Fetal / Fórcipe e Puerpério'],
    38: ['INF 2|Endocardite Infecciosa Meningite', 'INF 2|Parasitoses Intestinais'],
    39: ['INF 3|Síndromes Febris', 'GIN 6|IST'],
    40: ['NEU 1|Conteúdo Compartilhado', 'NEU 1|Neurologia I (Cefaleias / Epilepsias)', 'NEU 1|Neurologia II (Síndromes Neurológicas e AVE)'],
    41: ['NEU 1|Neurologia III (Polineuropatias / Demência / Parkinson)', 'PED 5|Doenças Exantemáticas na Infância'],
    42: ['OFT 1|Oftalmologia', 'CIR 4|Conteúdo Compartilhado', 'CIR 4|Especialidade Cirúrgica - Parte I'],
    43: ['CIR 4|Especialidade Cirúrgica - Parte II', 'CIR 2|Cirurgia Pediátrica', 'ANAT 1|Anatomia'],
    44: ['PSI 1|Conteúdo Compartilhado', 'PSI 1|Psiquiatria I', 'PSI 1|Psiquiatria II'],
    45: ['DER 1|Conteúdo Compartilhado', 'DER 1|Dermatologia I', 'DER 1|Dermatologia II'],
    46: ['ORT 1|Conteúdo Compartilhado', 'ORT 1|Ortopedia I', 'ORT 1|Ortopedia II'],
}


def painel_bonus(dados, semanas, info):
    modulos, por_semana = set(), {}
    total = vistas = 0
    for semana, chaves in semanas.items():
        for k in chaves:
            if k not in info:
                continue
            bloco, nome, aulas = info[k]
            v, t = contar_aulas(dados, bloco, aulas, True)
            if not t:
                continue
            ck = chave_aulas(bloco, aulas)
            grupo = por_semana.setdefault(semana, {}).setdefault(ck, {"k": k, "bloco": bloco, "aulas": aulas, "nomes": []})
            grupo["nomes"].append(nome)
            if ck not in modulos:
                modulos.add(ck)
                total += t
                vistas += v
    with st.container(border=True):
        st.markdown(f"**Aulas bônus** · {vistas} de {total} assistidas")
        semana = st.selectbox(
            "Marcar bônus da semana", list(por_semana), index=None, placeholder="Escolha a semana", key="semana_bonus",
            format_func=lambda n: f"Semana {n} (" + str(sum(contar_aulas(dados, g['bloco'], g['aulas'], True)[1]
                                                            for g in por_semana[n].values())) + " bônus)",
        )
        for g in por_semana.get(semana, {}).values():
            v, t = contar_aulas(dados, g["bloco"], g["aulas"], True)
            if st.toggle(f"{g['bloco']} · {' + '.join(g['nomes'])}: bônus {v}/{t}", key=f"bonus_{g['k']}"):
                tabela_aulas(dados, f"b_{g['k']}", g["bloco"], g["aulas"], so_bonus=True)


def tela_anual(dados):
    registros = dados["cronograma"]
    info = {}
    for itens in CRONOGRAMA.values():
        for bloco, original, aulas in itens:
            for nome in separar_assuntos_compostos(original):
                info[f"{bloco}|{nome}"] = (bloco, nome, aulas)
    colocados = {k for v in SEMANAS.values() for k in v}
    semanas = {**SEMANAS}
    if set(info) - colocados:  # assunto incluído depois no cronograma não pode sumir
        semanas["Sem semana"] = [k for k in info if k not in colocados]

    linhas, planilha = [], ["Semana;Bloco;Assunto;Aulas;Aulas assistidas;Bônus;Bônus assistidas;Vi e resumi"]
    for semana, chaves in semanas.items():
        chaves = [k for k in chaves if k in info]
        for i, k in enumerate(chaves):
            bloco, nome, aulas = info[k]
            av, at_ = contar_aulas(dados, bloco, aulas, False)
            bv, bt = contar_aulas(dados, bloco, aulas, True)
            visto = bool(registros.get(k, {}).get("vi_em"))
            celula = f'<td class="sem" rowspan="{len(chaves)}">{semana}</td>' if i == 0 else ""
            linhas.append(
                f'<tr class="{"ini" if i == 0 else ""}">{celula}<td><b>{html.escape(bloco)}</b> · {html.escape(nome)}</td>'
                f'<td class="num">{av}/{at_}</td><td class="num{" bon" if bt else ""}">{f"{bv}/{bt}" if bt else "—"}</td>'
                f'<td class="num">{"✓" if visto else ""}</td></tr>'
            )
            planilha.append(";".join([str(semana), bloco, nome.replace(";", ","), str(at_), str(av), str(bt), str(bv),
                                      "sim" if visto else ""]))

    st.caption(f"{len(SEMANAS)} semanas · {len(info)} assuntos. 'Aulas' e 'Bônus' mostram assistidas / total do módulo.")
    painel_bonus(dados, semanas, info)
    st.download_button("Baixar para Excel (.csv)", "\n".join(planilha).encode("utf-8-sig"),
                       file_name="cronograma_anual.csv", mime="text/csv")
    st.markdown(
        "<style>.anual{width:100%;border-collapse:collapse;background:#fff;font-size:0.95rem}"
        ".anual th,.anual td{border:1px solid #ddd8ce;padding:6px 8px;color:#2b2a27;vertical-align:middle}"
        ".anual th{background:#e4dfd5;text-align:left}.anual .sem{text-align:center;font-weight:700;background:#f0ece4;width:4.5rem}"
        ".anual .num{text-align:center;white-space:nowrap;width:4rem}.anual .bon{background:#f6e9e6;font-weight:700}.anual tr.ini td{border-top:2px solid #a8a092}</style>"
        '<table class="anual"><thead><tr><th>Semana</th><th>Assunto</th><th>Aulas</th><th>Bônus</th><th>Visto</th></tr></thead>'
        f"<tbody>{''.join(linhas)}</tbody></table></div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------- Guias de assuntos por prova

# guias por prova: (grande área, incidência, [(assunto, subassuntos, semanas do cronograma)])
GUIAS_PROVA = {
    'USP-SP': [
        ('Cardiologia', '31 questões · 18,25% no Medway', [
            ('Arritmias e fibrilação atrial', ['Anticoagulação', 'Taquiarritmias', 'TSV', 'FA associada à IC'], [25, 26]),
            ('Insuficiência cardíaca', ['Ajustes terapêuticos', 'Recuperação de FE', 'Ressincronização'], [27]),
            ('SCA e dor torácica', ['ECG', 'Reperfusão', 'Diagnósticos diferenciais'], [29]),
            ('Valvopatias', ['Estenose aórtica', 'Estenose mitral', 'Pós-valvoplastia'], [28]),
            ('Miocardite e pericardite', [], [29]),
            ('Aorta', ['Doenças da aorta', 'Síndromes aórticas agudas'], []),
            ('Hipertensão arterial', [], [28]),
            ('Eletrocardiograma', ['Fibrilação atrial', 'Flutter', 'Bradicardias', 'Taquicardias', 'IAM'], [25, 26, 29]),
        ]),
        ('Endocrinologia', '28 questões', [
            ('Tireoide', ['Nódulos e TSH', 'Tireoidite', 'Hipotireoidismo subclínico', 'Agranulocitose'], [30]),
            ('Diabetes mellitus', ['CAD e EHH', 'Sequência volume, K⁺, insulina', 'Transição para insulina SC'], [33]),
            ('Adrenal', ['Incidentaloma', 'Insuficiência adrenal primária'], [32]),
            ('Metabolismo ósseo', ['Osteoporose'], [24]),
        ]),
        ('Pneumologia', '28 questões', [
            ('DPOC', ['Escalonamento', 'Corticoide inalatório pela eosinofilia', 'Prevenção de exacerbações'], [34]),
            ('Derrame pleural', ['Critérios de Light', 'Parapneumônico', 'Tuberculoso', 'Oncológico'], [36]),
            ('TEP', ['Probabilidade pós-teste'], [35]),
            ('Complementares', ['Asma', 'Doenças intersticiais', 'Espirometria', 'Nódulo pulmonar'], [34, 35]),
            ('Distúrbios ventilatórios obstrutivos', [], [34]),
            ('Distúrbios ventilatórios restritivos', [], []),
            ('Hipertensão pulmonar e TEP', [], [35]),
        ]),
        ('Neurologia', '27 questões · 9,49% no Medway', [
            ('Cefaleias e dor facial', ['Red flags', 'Síndromes vestibulares'], [40]),
            ('Movimento e expansão', ['Parkinson', 'Distonia por antieméticos', 'Sono REM', 'Neuromielite óptica'], [41]),
            ('Demências', [], [41]),
            ('Neurointensivismo', [], [40]),
            ('Coma e alterações da consciência', [], []),
            ('Acidentes vasculares cerebrais (AVC)', ['Classificação do AVC isquêmico', 'AVC isquêmico', 'AVC hemorrágico', 'Reperfusão', 'Anticoagulados e antiagregados', 'TVC'], [40]),
            ('Cefaleias', [], [40]),
            ('Epilepsias', [], [40]),
            ('Distúrbios do movimento', [], [41]),
            ('Doenças neuromusculares', [], [41]),
            ('Traumatismo cranioencefálico', [], [2]),
            ('Anatomia, fisiologia e semiologia neurológica', [], []),
            ('Distúrbios do sono', [], []),
            ('Mielopatias', [], []),
            ('Doenças imunológicas do SNC', [], []),
            ('Tumores do SNC', [], []),
            ('Neurologia vestibular', [], []),
        ]),
        ('Nefrologia', '20 questões', [
            ('Sódio e eletrólitos', ['Hiponatremia medicamentosa', 'Hipercalemia'], [4]),
            ('Distúrbios ácido-base', [], [5]),
            ('Doença renal', ['LRA (em queda no recorte)', 'DRC', 'Glomerulopatias', 'Síndrome nefrótica'], [2, 6]),
            ('Síndrome nefrótica', [], [2]),
            ('Síndrome nefrítica', [], [1]),
        ]),
        ('Infectologia', '26 questões · 13,87% no Medway', [
            ('HIV e SIDA', ['TARV', 'PrEP e PEP', 'Neurocriptococose', 'Tuberculose disseminada e latente'], [36, 37]),
            ('IRAS e multirresistência', ['Culturas', 'CIM', 'Infecção de cateter', 'Endocardite', 'Infecções fúngicas', 'Sífilis'], [3, 38]),
            ('Meningoencefalites', [], [38]),
            ('IST', [], [39]),
            ('Arboviroses', [], [39]),
            ('Tuberculose', [], [36]),
            ('Doenças negligenciadas', ['Hanseníase', 'Doença de Chagas'], []),
            ('Acidentes com animais, raiva e tétano', [], []),
            ('Vacinas e precauções', [], []),
        ]),
        ('Hematologia', '26 questões', [
            ('Discrasias plasmocitárias', ['Mieloma', 'Amiloidose AL', 'Gamopatias'], [16]),
            ('Hemograma, anemias e coagulação', ['Esfregaço', 'Von Willebrand', 'Reversão de anticoagulantes', 'Pancitopenia e SMD'], [14, 15, 16, 17]),
        ]),
        ('Reumatologia', '20 questões · 8,03% no Medway', [
            ('Vasculites', ['ANCA', 'Crioglobulinemia', 'Takayasu'], [12]),
            ('Artropatias e doenças sistêmicas', ['Artrite reumatoide', 'LES', 'Gota', 'Doença de Still', 'Miopatias inflamatórias', 'Autoimunes'], [9, 10, 13]),
            ('Artrite', [], [9]),
        ]),
        ('Gastroenterologia', '17 questões', [
            ('Trato digestivo', ['DII', 'Diarreia crônica', 'Doença celíaca', 'DRGE', 'Esofagite eosinofílica', 'Pancreatite aguda'], [18, 19, 21]),
        ]),
        ('Hepatologia', 'Menor incidência / em ascensão', [
            ('Complicações da cirrose', ['Síndrome hepatorrenal', 'Hidrotórax', 'PVE', 'Coagulopatia'], [23]),
        ]),
        ('Dermatologia', '', [
            ('Hanseníase', [], [45]),
            ('Dermatoses infecciosas', [], [45]),
            ('Dermatoses eczematosas', [], []),
            ('Câncer de pele', [], []),
            ('Dermatoses papuloescamosas', [], []),
            ('Dermatoses vesicobolhosas', [], []),
            ('Farmacodermias', [], []),
            ('Miscelânea', [], []),
            ('Anatomia e fisiologia da pele', [], []),
            ('Lesões elementares', [], []),
        ]),
        ('Medicina Intensiva e Emergência', '26 questões', [
            ('Ventilação mecânica', ['SDRA', 'Estratégia protetora', 'PEEP', 'Capnografia', 'Desmame'], [34]),
            ('Sepse, choque e suporte', ['Vasopressores', 'PCR', 'POCUS', 'Via aérea', 'Neurointensivismo'], [26, 27, 38]),
        ]),
        ('Geriatria e Cuidados Paliativos', '17 questões', [
            ('Cuidados paliativos', ['Dor', 'Dispneia', 'Obstrução intestinal maligna'], [41]),
            ('Envelhecimento', ['Demências', 'Iatrogenia e polifarmácia', 'Delirium', 'Quedas', 'Avaliação geriátrica'], [41, 44]),
        ]),
        ('Oncologia', '17 questões', [
            ('Emergências e toxicidade', ['Compressão medular', 'Hipercalcemia', 'Síndrome da veia cava superior', 'Imunoterapia e QT', 'Antiemese'], []),
            ('Diagnóstico', ['Neoplasia de origem indeterminada', 'Imuno-histoquímica'], []),
        ]),
        ('Psiquiatria', '8,03% no Medway', [
            ('Psiquiatria', ['Ansiedade', 'Substâncias', 'Psicofarmacologia'], [44]),
        ]),
        ('Alergia, Imunologia e Toxicologia', 'Menor incidência / em ascensão', [
            ('Alergia e imunologia', ['Anafilaxia', 'Angioedema', 'DRESS'], [45]),
            ('Toxicologia', ['Álcoois tóxicos', 'Metemoglobinemia'], [44]),
        ]),
        ('Medicina Perioperatória', 'Menor incidência / em ascensão', [
            ('Perioperatório', ['Séries pré-operatórias', 'Anticoagulação', 'Profilaxias'], [13]),
        ]),
        ('Nutrologia', '', [
            ('Nutrologia', [], []),
        ]),
        ('Cirurgia Geral', '', [
            ('Complicações pós-operatórias', [], [13]),
            ('Abdome agudo', ['Obstrutivo', 'Pancreatite', 'Colecistite', 'Colangite', 'Coledocolitíase e bridas', 'Coledocolitíase', 'Bridas'], [19, 21, 24]),
            ('Hérnias', [], [14]),
            ('Trauma', ['Abdominal', 'Torácico', 'Damage control', 'Trauma abdominal'], [1, 2]),
            ('Ortopedia', ['Fratura exposta'], [46]),
            ('Tempos operatórios', [], []),
            ('Oncologia cirúrgica', [], []),
        ]),
        ('Cirurgia · Aparelho Digestivo', '', [
            ('Coloproctologia', [], [20]),
            ('Fígado', ['Tumores hepáticos', 'Abscessos hepáticos'], []),
            ('Obesidade', [], []),
        ]),
        ('Cirurgia · Vascular', '', [
            ('Isquemia de membros inferiores', [], []),
            ('Aneurismas', [], []),
            ('Trombose venosa profunda', [], []),
        ]),
        ('Pediatria · Infectologia', '', [
            ('Vacinação', ['Imunizações'], [26]),
            ('Infecções de vias aéreas inferiores', ['Respiratório', 'Asma', 'Pneumonias', 'Bronquiolite'], [32, 33]),
            ('Infecção de trato urinário', [], [35]),
            ('Doenças exantemáticas', [], [41]),
            ('Sífilis neonatal', [], []),
        ]),
        ('Pediatria · Puericultura', '', [
            ('Crescimento', ['Crescimento e desenvolvimento'], [15, 25]),
            ('Desenvolvimento', ['Marcos do desenvolvimento'], [15]),
            ('Obesidade', [], []),
        ]),
        ('Pediatria · Emergências', '', [
            ('Outras emergências', ['Emergências pediátricas'], [35]),
            ('Intoxicações e acidente com animal peçonhento', [], []),
            ('Diarreia aguda', [], [29]),
            ('Ingestão e aspiração de corpo estranho, BRUE', [], []),
        ]),
        ('Pediatria · Neonatologia e outros', '', [
            ('Neonatologia', ['Reanimação e sala de parto', 'Icterícia', 'Infecções', 'Sepse e triagem auditiva', 'Sepse', 'Triagem auditiva', 'Icterícia neonatal'], [7, 8]),
        ]),
        ('Obstetrícia · Gestação de Alto Risco', '', [
            ('Síndromes hipertensivas na gestação', [], [34]),
            ('Doenças endocrinológicas na gestação', [], [34]),
            ('Doença hemolítica perinatal', [], [21]),
        ]),
        ('Obstetrícia · Emergências', '', [
            ('Trabalho de parto prematuro', [], [10]),
            ('Sangramento de primeira metade de gestação', ['Sangramentos de primeiro trimestre'], [20]),
            ('RPMO', [], []),
        ]),
        ('Obstetrícia · Medicina Fetal', '', [
            ('Avaliação da vitalidade fetal', ['Cardiotocografia'], [37]),
            ('Infecções congênitas na gravidez', [], []),
            ('Rastreamento de aneuploidias', [], []),
        ]),
        ('Obstetrícia · Parto e Pré-natal', '', [
            ('Parto', ['Parto e vitalidade fetal', 'Partograma'], [10, 37]),
            ('Sangramentos e pré-natal', ['Sangramentos', 'Pré-natal'], [5, 20, 21]),
        ]),
        ('Ginecologia · Geral', '', [
            ('Anticoncepção', ['Contracepção'], [3]),
            ('Sangramento uterino anormal', ['PALM-COEIN'], [17]),
            ('Infecção ginecológica', ['Corrimentos vaginais', 'Úlceras genitais', 'HPV'], [39]),
        ]),
        ('Ginecologia · Endócrina', '', [
            ('Amenorreias', ['Ginecologia endócrina', 'Amenorreias', 'SOP'], [4]),
            ('Avaliação do casal infértil', [], [17]),
            ('Climatério', [], [24]),
        ]),
        ('Ginecologia · Oncoginecologia', '', [
            ('Rastreamento de colo e mama', ['Colo uterino', 'Mama (BI-RADS)'], [27, 30]),
            ('Lesões pré-invasivas do trato genital inferior', ['HPV'], [30]),
            ('Câncer de vulva', [], []),
            ('Tumores anexiais benignos', [], [27]),
            ('Câncer de mama', [], [27]),
        ]),
        ('Preventiva · Medicina de Família e Comunidade', '', [
            ('APS, ESF e vigilância', ['Atenção primária', 'Estratégia Saúde da Família', 'Vigilância epidemiológica'], [11, 31]),
            ('Rastreamento', ['Colorretal (FIT)', 'Mama no idoso', 'Pulmão'], [20, 27, 35]),
            ('Vacinação do adulto e do idoso', ['Vacinação', 'Adulto', 'Idoso'], [26]),
            ('Prevenção de IST', ['PrEP', 'DoxiPEP'], [37]),
            ('Clínica da APS', ['Atenção básica'], [31]),
            ('Outros temas de Medicina de Família e Comunidade', [], []),
            ('Abordagem familiar e comunitária', [], []),
        ]),
        ('Preventiva · Epidemiologia', '', [
            ('Epidemiologia clínica', ['Estudos epidemiológicos', 'Bioestatística', 'NNT', 'HR, RR e OR', 'IC 95%', 'Curva ROC', 'ITT vs. protocolo', 'Vieses', 'Vulnerabilidade', 'Leitura de artigos'], [7, 9]),
            ('Indicadores de saúde', [], []),
            ('Vigilância em saúde', ['Arboviroses', 'Hanseníase', 'Doença de Chagas'], [11]),
        ]),
        ('Preventiva · Política, Planejamento e Gestão', '', [
            ('SUS', ['48,39% no recorte Medway', 'Conselhos e conferências', 'Atenção básica'], [31]),
            ('Redes de atenção à saúde', [], []),
            ('Sistemas de financiamento', [], [31]),
        ]),
    ],
    'USP-RP': [
        ('Cardiologia', '18%', [
            ('Hipertensão arterial', [], [25, 27, 28]),
            ('Insuficiência cardíaca', [], [25, 27, 28]),
            ('Arritmias e ECG', [], [25, 27, 28]),
            ('Valvopatias', [], [28]),
            ('Eletrocardiograma', ['Fibrilação atrial', 'Flutter', 'Bradicardias', 'Taquicardias', 'IAM'], [25, 26, 29]),
        ]),
        ('Endocrinologia', '', [
            ('Diabetes mellitus', [], [33]),
        ]),
        ('Pneumologia', '9%', [
            ('Distúrbios obstrutivos', [], [34]),
            ('UTI', [], [34]),
            ('Distúrbios ventilatórios obstrutivos', [], [34]),
            ('Distúrbios ventilatórios restritivos', [], []),
            ('Hipertensão pulmonar e TEP', [], [35]),
        ]),
        ('Neurologia', '', [
            ('Coma e alterações da consciência', [], []),
            ('Acidentes vasculares cerebrais (AVC)', ['Classificação do AVC isquêmico'], [40]),
            ('Cefaleias', [], [40]),
            ('Demências', [], [41]),
            ('Epilepsias', [], [40]),
            ('Distúrbios do movimento', [], [41]),
            ('Doenças neuromusculares', [], [41]),
            ('Traumatismo cranioencefálico', [], [2]),
            ('Anatomia, fisiologia e semiologia neurológica', [], []),
            ('Distúrbios do sono', [], []),
            ('Mielopatias', [], []),
            ('Doenças imunológicas do SNC', [], []),
            ('Tumores do SNC', [], []),
            ('Neurologia vestibular', [], []),
        ]),
        ('Nefrologia', '8%', [
            ('Função renal', [], [6]),
            ('Síndrome nefrótica', [], [2]),
            ('Síndrome nefrítica', [], [1]),
        ]),
        ('Infectologia', '10%', [
            ('Síndromes febris', [], [38, 39]),
            ('Infecções sistêmicas', [], [38, 39]),
            ('Doenças negligenciadas', ['Hanseníase', 'Doença de Chagas'], []),
            ('Acidentes com animais, raiva e tétano', [], []),
            ('Vacinas e precauções', [], []),
            ('Arboviroses', [], [39]),
        ]),
        ('Hematologia', '9%', [
            ('Anemias', ['Carenciais'], [14]),
        ]),
        ('Reumatologia', '', [
            ('Artrite', [], [9]),
        ]),
        ('Dermatologia', '6%', [
            ('Lesões elementares', ['Dermatologia', 'Lesões cutâneas', 'Semiologia'], [45]),
            ('Hanseníase', [], [45]),
            ('Dermatoses infecciosas', [], [45]),
            ('Dermatoses eczematosas', [], []),
            ('Câncer de pele', [], []),
            ('Dermatoses papuloescamosas', [], []),
            ('Dermatoses vesicobolhosas', [], []),
            ('Farmacodermias', [], []),
            ('Miscelânea', [], []),
            ('Anatomia e fisiologia da pele', [], []),
        ]),
        ('Cirurgia Geral', '', [
            ('Trauma', ['Trauma abdominal'], [1, 2]),
            ('Urologia e vascular', ['Cirurgia vascular e urologia', 'Cirurgia vascular', 'Urologia'], [8, 42]),
            ('Abdome agudo', [], [19]),
            ('Tempos operatórios', [], []),
            ('Complicações pós-operatórias', [], [13]),
            ('Hérnias', [], [14]),
            ('Ortopedia', [], [46]),
            ('Oncologia cirúrgica', [], []),
        ]),
        ('Cirurgia · Aparelho Digestivo', '', [
            ('Esôfago e estômago', ['Cirurgia do aparelho digestivo'], [18]),
            ('Gastroenterologia e vias biliares', ['Gastroenterologia', 'Vias biliares'], [19, 24]),
            ('Tumores gastrointestinais', [], [18, 20, 21]),
            ('Coloproctologia', [], [20]),
            ('Fígado', ['Tumores hepáticos', 'Abscessos hepáticos'], []),
            ('Obesidade', [], []),
        ]),
        ('Cirurgia · Vascular', '', [
            ('Isquemia de membros inferiores', [], []),
            ('Aneurismas', [], []),
            ('Trombose venosa profunda', [], []),
        ]),
        ('Pediatria · Infectologia', '', [
            ('Vacinação', ['Imunizações'], [26]),
            ('Infecções de vias aéreas inferiores', [], [32, 33]),
            ('Infecção de trato urinário', [], [35]),
            ('Doenças exantemáticas', [], [41]),
            ('Sífilis neonatal', [], []),
        ]),
        ('Pediatria · Puericultura', '', [
            ('Desenvolvimento', ['Marcos do desenvolvimento'], [15]),
            ('Obesidade', [], []),
            ('Crescimento', [], [15, 25]),
        ]),
        ('Pediatria · Emergências', '', [
            ('Intoxicações e acidente com animal peçonhento', [], []),
            ('Diarreia aguda', [], [29]),
            ('Ingestão e aspiração de corpo estranho, BRUE', [], []),
        ]),
        ('Pediatria · Neonatologia e outros', '', [
            ('Cardiologia pediátrica', ['Cardiopatias congênitas'], [35]),
            ('Infectologia e endocrinologia', ['Infectologia', 'Endocrinologia'], [30, 39]),
            ('Neonatologia', ['Sala de parto', 'Infecções', 'Icterícia neonatal'], [7, 8]),
            ('Terapia intensiva e hematologia', ['Terapia intensiva', 'Hematologia'], [15, 27]),
        ]),
        ('Obstetrícia · Gestação de Alto Risco', '', [
            ('Síndromes hipertensivas na gestação', ['Hipertensão na gestação'], [34]),
            ('Doenças endocrinológicas na gestação', [], [34]),
            ('Doença hemolítica perinatal', [], [21]),
        ]),
        ('Obstetrícia · Emergências', '', [
            ('Trabalho de parto prematuro', [], [10]),
            ('Sangramento de primeira metade de gestação', ['Sangramentos de primeiro trimestre'], [20]),
            ('RPMO', [], []),
        ]),
        ('Obstetrícia · Medicina Fetal', '', [
            ('Avaliação da vitalidade fetal', ['Cardiotocografia'], [37]),
            ('Infecções congênitas na gravidez', [], []),
            ('Rastreamento de aneuploidias', [], []),
        ]),
        ('Obstetrícia · Parto e Pré-natal', '', [
            ('Parto', ['Parto', 'Prematuridade', 'Sofrimento fetal', 'Partograma'], [10, 37]),
        ]),
        ('Ginecologia · Geral', '', [
            ('Anticoncepção', ['Ginecologia endócrina e contracepção', 'Ginecologia endócrina', 'Contracepção'], [3, 4]),
            ('Infecção ginecológica', ['Corrimentos vaginais', 'Úlceras genitais', 'HPV'], [39]),
            ('Sangramento uterino anormal', [], [17]),
        ]),
        ('Ginecologia · Endócrina', '', [
            ('Amenorreias', [], [4]),
            ('Avaliação do casal infértil', [], [17]),
            ('Climatério', [], [24]),
        ]),
        ('Ginecologia · Oncoginecologia', '', [
            ('Rastreamento de colo e mama', ['Mama e colo uterino', 'Mama', 'Colo uterino'], [27, 30]),
            ('Lesões pré-invasivas do trato genital inferior', ['HPV'], [30]),
            ('Câncer de vulva', [], []),
            ('Tumores anexiais benignos', [], [27]),
            ('Câncer de mama', [], [27]),
        ]),
        ('Preventiva · Medicina de Família e Comunidade', '', [
            ('Clínica da APS', ['Atenção básica'], [31]),
            ('Outros temas de Medicina de Família e Comunidade', [], []),
            ('Abordagem familiar e comunitária', [], []),
        ]),
        ('Preventiva · Epidemiologia', '', [
            ('Epidemiologia clínica', ['Epidemiologia', 'Vigilância epidemiológica', 'Testes diagnósticos'], [7, 9, 11]),
            ('Indicadores de saúde', ['Saúde coletiva', 'Medidas de saúde coletiva', 'Morbimortalidade'], [6]),
            ('Vigilância em saúde', ['Arboviroses', 'Hanseníase', 'Doença de Chagas'], [11]),
        ]),
        ('Preventiva · Política, Planejamento e Gestão', '', [
            ('SUS', ['Sistema de saúde', 'SUS', 'Atenção básica', 'Conselhos e conferências'], [31]),
            ('Redes de atenção à saúde', [], []),
            ('Sistemas de financiamento', [], [31]),
        ]),
    ],
}

# número de questões informado nos guias enviados
QUESTOES_GUIA = {
    ('Cardiologia', 'Insuficiência cardíaca'): 7,
    ('Cardiologia', 'Hipertensão arterial'): 7,
    ('Cardiologia', 'Valvopatias'): 5,
    ('Infectologia', 'Doenças negligenciadas'): 6,
    ('Infectologia', 'Acidentes com animais, raiva e tétano'): 4,
    ('Infectologia', 'Vacinas e precauções'): 3,
    ('Pneumologia', 'Distúrbios ventilatórios obstrutivos'): 9,
    ('Pneumologia', 'Distúrbios ventilatórios restritivos'): 3,
    ('Pneumologia', 'Hipertensão pulmonar e TEP'): 2,
    ('Neurologia', 'Coma e alterações da consciência'): 6,
    ('Neurologia', 'Acidentes vasculares cerebrais (AVC)'): 5,
    ('Neurologia', 'Cefaleias'): 4,
    ('Neurologia', 'Demências'): 3,
    ('Neurologia', 'Epilepsias'): 3,
    ('Neurologia', 'Distúrbios do movimento'): 2,
    ('Neurologia', 'Doenças neuromusculares'): 2,
    ('Neurologia', 'Traumatismo cranioencefálico'): 2,
    ('Neurologia', 'Anatomia, fisiologia e semiologia neurológica'): 1,
    ('Neurologia', 'Distúrbios do sono'): 1,
    ('Neurologia', 'Mielopatias'): 1,
    ('Neurologia', 'Doenças imunológicas do SNC'): 0,
    ('Neurologia', 'Tumores do SNC'): 0,
    ('Neurologia', 'Neurologia vestibular'): 0,
    ('Dermatologia', 'Hanseníase'): 5,
    ('Dermatologia', 'Dermatoses infecciosas'): 3,
    ('Dermatologia', 'Dermatoses eczematosas'): 3,
    ('Dermatologia', 'Câncer de pele'): 2,
    ('Dermatologia', 'Dermatoses papuloescamosas'): 1,
    ('Dermatologia', 'Dermatoses vesicobolhosas'): 1,
    ('Dermatologia', 'Farmacodermias'): 1,
    ('Dermatologia', 'Miscelânea'): 1,
    ('Dermatologia', 'Anatomia e fisiologia da pele'): 0,
    ('Dermatologia', 'Lesões elementares'): 0,
    ('Cirurgia Geral', 'Trauma'): 25,
    ('Cirurgia Geral', 'Abdome agudo'): 15,
    ('Cirurgia Geral', 'Tempos operatórios'): 15,
    ('Cirurgia · Aparelho Digestivo', 'Coloproctologia'): 5,
    ('Cirurgia · Aparelho Digestivo', 'Fígado'): 5,
    ('Cirurgia · Aparelho Digestivo', 'Obesidade'): 5,
    ('Cirurgia · Vascular', 'Isquemia de membros inferiores'): 5,
    ('Cirurgia · Vascular', 'Aneurismas'): 3,
    ('Cirurgia · Vascular', 'Trombose venosa profunda'): 2,
    ('Pediatria · Infectologia', 'Vacinação'): 10,
    ('Pediatria · Infectologia', 'Infecções de vias aéreas inferiores'): 6,
    ('Pediatria · Infectologia', 'Infecção de trato urinário'): 3,
    ('Pediatria · Puericultura', 'Desenvolvimento'): 4,
    ('Pediatria · Puericultura', 'Obesidade'): 3,
    ('Pediatria · Puericultura', 'Crescimento'): 3,
    ('Pediatria · Emergências', 'Intoxicações e acidente com animal peçonhento'): 9,
    ('Pediatria · Emergências', 'Diarreia aguda'): 1,
    ('Pediatria · Emergências', 'Ingestão e aspiração de corpo estranho, BRUE'): 1,
    ('Preventiva · Medicina de Família e Comunidade', 'Clínica da APS'): 49,
    ('Preventiva · Medicina de Família e Comunidade', 'Outros temas de Medicina de Família e Comunidade'): 3,
    ('Preventiva · Medicina de Família e Comunidade', 'Abordagem familiar e comunitária'): 1,
    ('Preventiva · Epidemiologia', 'Epidemiologia clínica'): 21,
    ('Preventiva · Epidemiologia', 'Indicadores de saúde'): 5,
    ('Preventiva · Epidemiologia', 'Vigilância em saúde'): 2,
    ('Preventiva · Política, Planejamento e Gestão', 'Redes de atenção à saúde'): 9,
    ('Preventiva · Política, Planejamento e Gestão', 'Sistemas de financiamento'): 4,
    ('Preventiva · Política, Planejamento e Gestão', 'SUS'): 2,
    ('Obstetrícia · Gestação de Alto Risco', 'Síndromes hipertensivas na gestação'): 7,
    ('Obstetrícia · Gestação de Alto Risco', 'Doenças endocrinológicas na gestação'): 6,
    ('Obstetrícia · Gestação de Alto Risco', 'Doença hemolítica perinatal'): 5,
    ('Obstetrícia · Emergências', 'Trabalho de parto prematuro'): 7,
    ('Obstetrícia · Emergências', 'Sangramento de primeira metade de gestação'): 5,
    ('Obstetrícia · Emergências', 'RPMO'): 3,
    ('Obstetrícia · Medicina Fetal', 'Avaliação da vitalidade fetal'): 9,
    ('Obstetrícia · Medicina Fetal', 'Infecções congênitas na gravidez'): 2,
    ('Obstetrícia · Medicina Fetal', 'Rastreamento de aneuploidias'): 1,
    ('Ginecologia · Geral', 'Infecção ginecológica'): 6,
    ('Ginecologia · Geral', 'Anticoncepção'): 5,
    ('Ginecologia · Geral', 'Sangramento uterino anormal'): 4,
    ('Ginecologia · Endócrina', 'Amenorreias'): 7,
    ('Ginecologia · Endócrina', 'Avaliação do casal infértil'): 5,
    ('Ginecologia · Endócrina', 'Climatério'): 3,
    ('Ginecologia · Oncoginecologia', 'Lesões pré-invasivas do trato genital inferior'): 5,
    ('Ginecologia · Oncoginecologia', 'Câncer de vulva'): 2,
    ('Ginecologia · Oncoginecologia', 'Tumores anexiais benignos'): 1,
}


def proxima_revisao_tema(reg):
    passo = INTERVALOS.get(reg.get("dificuldade"))
    if not passo or not reg.get("revisoes"):
        return None
    return date.fromisoformat(max(reg["revisoes"])) + timedelta(days=passo)


def tela_guias_prova(dados):
    revisoes = dados.setdefault("guias_prova_revisao", {})
    prova = st.segmented_control("Prova", list(GUIAS_PROVA), default="USP-SP",
                                 key="instituicao_guia_prova", label_visibility="collapsed") or "USP-SP"
    grupos = GUIAS_PROVA[prova]
    temas = {f"{prova}||{area}||{assunto}": f"{area} · {assunto}"
             for area, _, assuntos in grupos for assunto, _, _ in assuntos}
    feitos = sum(bool(revisoes.get(k, {}).get("revisoes")) for k in temas)
    st.markdown(f"**Assuntos da {prova}** · {feitos} de {len(temas)} revisados")

    with st.expander("Marcar revisão"):
        chave = st.selectbox("Assunto", list(temas), index=None, format_func=temas.get,
                             placeholder="Escolha o assunto", key=f"tema_{prova}")
        if chave:
            reg = revisoes.get(chave, {})
            atual = reg.get("dificuldade")
            nivel = st.radio("Dificuldade (fácil 30 dias, médio 15, difícil 7)", list(INTERVALOS), horizontal=True,
                             index=list(INTERVALOS).index(atual) if atual in INTERVALOS else None, key=f"dif_{chave}")
            dia = hoje().isoformat()
            c1, c2 = st.columns(2)
            revisei = c1.button("Revisei hoje", key="tema_revisei", type="primary")
            desfazer = c2.button("Desfazer última revisão", key="tema_desfazer", disabled=not reg.get("revisoes"))
            if revisei or desfazer or nivel != atual:
                reg = revisoes.setdefault(chave, {})
                reg["dificuldade"] = nivel
                if revisei and dia not in reg.get("revisoes", []):
                    reg["revisoes"] = reg.get("revisoes", []) + [dia]
                if desfazer:
                    reg["revisoes"] = reg.get("revisoes", [])[:-1]
                if salvar_dados(dados):
                    st.rerun()

    linhas, planilha = [], ["Grande área;Assunto;Questões;Subassunto;Semana no cronograma;Última revisão;Rever em"]
    for area, incidencia, assuntos in grupos:
        total_area = sum(max(len(subs), 1) for _, subs, _ in assuntos)
        primeira_area = True
        for assunto, subs, semanas in assuntos:
            reg = revisoes.get(f"{prova}||{area}||{assunto}", {})
            ultima = date.fromisoformat(max(reg["revisoes"])) if reg.get("revisoes") else None
            prox = proxima_revisao_tema(reg)
            ultima_txt = f"{ultima:%d/%m/%y}" if ultima else ""
            prox_txt = f"{prox:%d/%m/%y}" if prox else ""
            semana_txt = ", ".join(map(str, semanas)) or "—"
            lista = subs or ["—"]
            for i, sub in enumerate(lista):
                tr = '<tr class="ini">' if primeira_area else "<tr>"
                if primeira_area:
                    tr += (f'<td class="area" rowspan="{total_area}"><b>{html.escape(area)}</b>'
                           + (f'<br><small>{html.escape(incidencia)}</small>' if incidencia else '') + '</td>')
                    primeira_area = False
                if i == 0:
                    n = QUESTOES_GUIA.get((area, assunto))
                    qtd = "" if n is None else f"<br><small>{n} {'questão' if n == 1 else 'questões'}</small>"
                    tr += f'<td rowspan="{len(lista)}"><b>{html.escape(assunto)}</b>{qtd}</td>'
                tr += f"<td>{html.escape(sub)}</td>"
                if i == 0:
                    atrasado = " atraso" if prox and prox <= hoje() else ""
                    revisao = ultima_txt + (f"<br><small>rever {prox_txt}</small>" if prox else "")
                    tr += (f'<td class="num" rowspan="{len(lista)}">{semana_txt}</td>'
                           f'<td class="num{atrasado}" rowspan="{len(lista)}">{revisao}</td>')
                linhas.append(tr + "</tr>")
                planilha.append(";".join(x.replace(";", ",") for x in
                                         (area, assunto, str(QUESTOES_GUIA.get((area, assunto), "")), sub, semana_txt, ultima_txt, prox_txt)))

    st.markdown(
        "<style>.guia{width:100%;border-collapse:collapse;background:#fff;font-size:0.93rem}"
        ".guia th,.guia td{border:1px solid #ddd8ce;padding:5px 7px;color:#2b2a27;vertical-align:middle}"
        ".guia th{background:#e4dfd5;text-align:left}.guia .area{background:#f0ece4;width:18%}"
        ".guia .num{text-align:center;width:5rem}.guia .atraso{background:#f6e9e6}"
        ".guia tr.ini td{border-top:2px solid #a8a092}"
        "@media(max-width:640px){.guia{font-size:0.78rem}.guia th,.guia td{padding:3px}.guia{font-size:0.68rem}.guia .area{width:17%}.guia .num{width:2.6rem}"
        ".guia th,.guia td{overflow-wrap:anywhere;hyphens:auto}.guia th{font-size:0.62rem}}</style>"
        '<div style="overflow-x:auto"><table class="guia" lang="pt-BR"><thead><tr><th>Grande área</th><th>Assunto</th><th>Subassunto</th>'
        f"<th>Semana</th><th>Revisão</th></tr></thead><tbody>{''.join(linhas)}</tbody></table></div>",
        unsafe_allow_html=True,
    )
    st.download_button("Baixar para Excel (.csv)", "\n".join(planilha).encode("utf-8-sig"),
                       file_name=f"assuntos_{prova.lower()}.csv", mime="text/csv")


# ---------------------------------------------------------------- Internato (rodízio de Obstetrícia)
# data, manhã, tarde, noite (da planilha do rodízio)
INTERNATO_AGENDA = [
    ('2027-01-04', 'Ambulatório de Mola (Profa. Adriana Bruno)', '', ''),
    ('2027-01-05', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-01-06', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-01-07', 'Sessão Clínica 07:00–08:30', 'Ambulatório PNAR (Profa. Licemary Lessa)', ''),
    ('2027-01-08', 'Enfermaria; visita 10:30–12:00', '', 'Plantão noturno MCO'),
    ('2027-01-09', 'Pós-plantão (até meio-dia)', '', ''),
    ('2027-01-10', 'Enfermaria', '', ''),
    ('2027-01-11', 'Plantão diurno MCO', 'Plantão diurno MCO', ''),
    ('2027-01-12', 'Enfermaria; visita 10:30–12:00', 'Ambulatório de Habilidades 14:30–18:30', ''),
    ('2027-01-13', 'Enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dra. Monica Bahia)', ''),
    ('2027-01-14', 'Sessão Clínica 07:00–08:30; enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dr. Lucas)', ''),
    ('2027-01-15', '', '', ''),
    ('2027-01-16', '', '', ''),
    ('2027-01-17', '', '', ''),
    ('2027-01-18', 'Ambulatório de Mola (Profa. Adriana Bruno)', '', ''),
    ('2027-01-19', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-01-20', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-01-21', 'Sessão Clínica 07:00–08:30', 'Ambulatório PNAR (Profa. Licemary Lessa)', ''),
    ('2027-01-22', 'Enfermaria; visita 10:30–12:00', '', 'Plantão noturno MCO'),
    ('2027-01-23', 'Pós-plantão (até meio-dia)', '', ''),
    ('2027-01-24', 'Enfermaria', '', ''),
    ('2027-01-25', 'Plantão diurno MCO', 'Plantão diurno MCO', ''),
    ('2027-01-26', 'Enfermaria; visita 10:30–12:00', 'Ambulatório de Habilidades 14:30–18:30', ''),
    ('2027-01-27', 'Enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dra. Monica Bahia)', ''),
    ('2027-01-28', 'Sessão Clínica 07:00–08:30; enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dr. Lucas)', ''),
    ('2027-01-29', '', '', ''),
    ('2027-01-30', '', '', ''),
    ('2027-01-31', '', '', ''),
    ('2027-02-01', 'Ambulatório de Mola (Profa. Adriana Bruno)', '', ''),
    ('2027-02-02', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-02-03', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-02-04', 'Sessão Clínica 07:00–08:30', 'Ambulatório PNAR (Profa. Licemary Lessa)', ''),
    ('2027-02-05', 'Enfermaria; visita 10:30–12:00', '', 'Plantão noturno MCO'),
    ('2027-02-06', 'Pós-plantão (até meio-dia)', '', ''),
    ('2027-02-07', 'Enfermaria', '', ''),
    ('2027-02-08', 'Plantão diurno MCO', 'Plantão diurno MCO', ''),
    ('2027-02-09', 'Enfermaria; visita 10:30–12:00', 'Ambulatório de Habilidades 14:30–18:30', ''),
    ('2027-02-10', 'Enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dra. Monica Bahia)', ''),
    ('2027-02-11', 'Sessão Clínica 07:00–08:30; enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dr. Lucas)', ''),
    ('2027-02-12', '', '', ''),
    ('2027-02-13', '', '', ''),
    ('2027-02-14', '', '', ''),
    ('2027-02-15', 'Ambulatório de Mola (Profa. Adriana Bruno)', '', ''),
    ('2027-02-16', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-02-17', 'Enfermaria; visita 10:30–12:00', '', ''),
    ('2027-02-18', 'Sessão Clínica 07:00–08:30', 'Ambulatório PNAR (Profa. Licemary Lessa)', ''),
    ('2027-02-19', 'Enfermaria; visita 10:30–12:00', '', 'Plantão noturno MCO'),
    ('2027-02-20', 'Pós-plantão (até meio-dia)', '', ''),
    ('2027-02-21', 'Enfermaria', '', ''),
    ('2027-02-22', 'Plantão diurno MCO', 'Plantão diurno MCO', ''),
    ('2027-02-23', 'Enfermaria; visita 10:30–12:00', 'Ambulatório de Habilidades 14:30–18:30', ''),
    ('2027-02-24', 'Enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dra. Monica Bahia)', ''),
    ('2027-02-25', 'Sessão Clínica 07:00–08:30; enfermaria; visita 10:30–12:00', 'Ambulatório PNAR (Dr. Lucas)', ''),
    ('2027-02-26', '', '', ''),
    ('2027-02-27', '', '', ''),
    ('2027-02-28', '', '', ''),
]
# id, data, turno, atividade de estudo
INTERNATO_PLANO = [
    ('t001', '2027-01-04', 'Tarde', 'Videoaula e resumo: Introdução e diagnóstico de gravidez'),
    ('t002', '2027-01-04', 'Tarde', 'Questões: Diagnóstico de gravidez'),
    ('t003', '2027-01-05', 'Tarde', 'Ler resumo: Diagnóstico de gravidez'),
    ('t051', '2027-01-05', 'Tarde', 'Questões depois de ler o resumo: Diagnóstico de gravidez'),
    ('t004', '2027-01-05', 'Tarde', 'Videoaula e resumo: Modificações do organismo materno'),
    ('t005', '2027-01-05', 'Tarde', 'Questões: Modificações do organismo materno'),
    ('t006', '2027-01-06', 'Tarde', 'Ler resumo: Modificações do organismo materno'),
    ('t052', '2027-01-06', 'Tarde', 'Questões depois de ler o resumo: Modificações do organismo materno'),
    ('t007', '2027-01-06', 'Tarde', 'Videoaula e resumo: Pré-natal'),
    ('t008', '2027-01-06', 'Tarde', 'Questões: Pré-natal'),
    ('t009', '2027-01-07', 'Noite', 'Ler resumo: Pré-natal'),
    ('t053', '2027-01-07', 'Noite', 'Questões depois de ler o resumo: Pré-natal'),
    ('t010', '2027-01-07', 'Noite', 'Videoaula e resumo: Distúrbio ácido-básico'),
    ('t054', '2027-01-07', 'Noite', 'Questões: Distúrbio ácido-básico'),
    ('t011', '2027-01-08', 'Tarde', 'Ler resumo: Distúrbio ácido-básico'),
    ('t055', '2027-01-08', 'Tarde', 'Questões depois de ler o resumo: Distúrbio ácido-básico'),
    ('t013', '2027-01-08', 'Tarde', 'Videoaula e resumo: Acidose metabólica'),
    ('t056', '2027-01-08', 'Tarde', 'Questões: Acidose metabólica'),
    ('t014', '2027-01-09', 'Tarde', 'Ler resumo: Acidose metabólica'),
    ('t057', '2027-01-09', 'Tarde', 'Questões depois de ler o resumo: Acidose metabólica'),
    ('t015', '2027-01-09', 'Tarde', 'Videoaula e resumo: Alcalose metabólica'),
    ('t058', '2027-01-09', 'Tarde', 'Questões: Alcalose metabólica'),
    ('t016', '2027-01-09', 'Noite', 'Bônus, videoaula e resumo: Aconselhamento genético pré-natal'),
    ('t059', '2027-01-09', 'Noite', 'Questões: Aconselhamento genético pré-natal'),
    ('t060', '2027-01-10', 'Tarde', 'Ler resumo: Alcalose metabólica'),
    ('t061', '2027-01-10', 'Tarde', 'Questões depois de ler o resumo: Alcalose metabólica'),
    ('t062', '2027-01-10', 'Tarde', 'Ler resumo: Aconselhamento genético pré-natal'),
    ('t063', '2027-01-10', 'Tarde', 'Questões depois de ler o resumo: Aconselhamento genético pré-natal'),
    ('t019', '2027-01-10', 'Noite', 'Simulado: OBS 1 e ácido-básico'),
    ('t020', '2027-01-10', 'Noite', 'Correção do simulado'),
    ('t021', '2027-01-11', 'Noite', 'Revisão leve: erros da semana 1'),
    ('t022', '2027-01-12', 'Noite', 'Videoaula e resumo: Estática fetal e trajeto'),
    ('t023', '2027-01-12', 'Noite', 'Questões: Estática fetal e trajeto'),
    ('t024', '2027-01-13', 'Noite', 'Ler resumo: Estática fetal e trajeto'),
    ('t064', '2027-01-13', 'Noite', 'Questões depois de ler o resumo: Estática fetal e trajeto'),
    ('t025', '2027-01-13', 'Noite', 'Videoaula e resumo: Assistência e fases clínicas do parto'),
    ('t065', '2027-01-13', 'Noite', 'Questões: Assistência e fases clínicas do parto'),
    ('t026', '2027-01-14', 'Noite', 'Ler resumo: Assistência e fases clínicas do parto'),
    ('t066', '2027-01-14', 'Noite', 'Questões depois de ler o resumo: Assistência e fases clínicas do parto'),
    ('t030', '2027-01-15', 'Manhã', 'Videoaula e resumo: Partograma'),
    ('t031', '2027-01-15', 'Manhã', 'Questões: Partograma'),
    ('t032', '2027-01-15', 'Tarde', 'Videoaula e resumo: Indução de parto'),
    ('t033', '2027-01-15', 'Tarde', 'Questões: Indução de parto'),
    ('t067', '2027-01-15', 'Noite', 'Revisão leve: erros das questões de partograma e indução'),
    ('t068', '2027-01-16', 'Manhã', 'Ler resumo: Partograma'),
    ('t069', '2027-01-16', 'Manhã', 'Questões depois de ler o resumo: Partograma'),
    ('t070', '2027-01-16', 'Manhã', 'Ler resumo: Indução de parto'),
    ('t071', '2027-01-16', 'Manhã', 'Questões depois de ler o resumo: Indução de parto'),
    ('t035', '2027-01-16', 'Tarde', 'Videoaula e resumo: Introdução e trabalho de parto prematuro'),
    ('t036', '2027-01-16', 'Tarde', 'Questões: Trabalho de parto prematuro'),
    ('t037', '2027-01-16', 'Tarde', 'Videoaula e resumo: Amniorrexe prematura (bolsa rota)'),
    ('t072', '2027-01-16', 'Tarde', 'Questões: Amniorrexe prematura (bolsa rota)'),
    ('t073', '2027-01-17', 'Manhã', 'Ler resumo: Trabalho de parto prematuro'),
    ('t074', '2027-01-17', 'Manhã', 'Questões depois de ler o resumo: Trabalho de parto prematuro'),
    ('t075', '2027-01-17', 'Manhã', 'Ler resumo: Amniorrexe prematura (bolsa rota)'),
    ('t076', '2027-01-17', 'Manhã', 'Questões depois de ler o resumo: Amniorrexe prematura (bolsa rota)'),
    ('t042', '2027-01-17', 'Tarde', 'Simulado: OBS 1, OBS 2 e ácido-básico'),
    ('t043', '2027-01-17', 'Tarde', 'Correção do simulado'),
    ('t028', '2027-01-18', 'Tarde', 'Bônus, videoaula e resumo: Mecanismo de parto'),
    ('t046', '2027-01-18', 'Tarde', 'Questões: Mecanismo de parto'),
    ('t029', '2027-01-19', 'Tarde', 'Ler resumo: Mecanismo de parto'),
    ('t077', '2027-01-19', 'Tarde', 'Questões depois de ler o resumo: Mecanismo de parto'),
    ('t040', '2027-01-19', 'Tarde', 'Bônus, videoaula e resumo: Estudo do motor'),
    ('t047', '2027-01-19', 'Tarde', 'Questões: Estudo do motor'),
    ('t048', '2027-01-20', 'Tarde', 'Ler resumo: Estudo do motor'),
    ('t078', '2027-01-20', 'Tarde', 'Questões depois de ler o resumo: Estudo do motor'),
    ('t041', '2027-01-20', 'Tarde', 'Bônus, videoaula e resumo: Cesariana'),
    ('t049', '2027-01-20', 'Tarde', 'Questões: Cesariana'),
    ('t050', '2027-01-21', 'Noite', 'Ler resumo: Cesariana'),
    ('t079', '2027-01-21', 'Noite', 'Questões depois de ler o resumo: Cesariana'),
]
INTERNATO_SEM_DATA = [
    ('x1', 'NEF 2, bônus: Acidose tubular renal'),
    ('x2', 'NEF 2, bônus: Ateroembolismo e infarto renal'),
    ('x3', 'NEF 2, bônus: Estenose de artéria renal'),
    ('x4', 'OBS 1, ácido-básico e OBS 2: aulas exclusivas de atualizações 2026'),
]
TURNOS = ["Manhã", "Tarde", "Noite"]
DIAS_SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


def tarefas_internato(estado):
    """Plano do sistema mais o que foi acrescentado, já com as remarcações."""
    base = [{"id": i, "data": d, "turno": t, "texto": x} for i, d, t, x in INTERNATO_PLANO]
    base += [{"id": i, "data": "", "turno": "", "texto": x} for i, x in INTERNATO_SEM_DATA]
    base += [dict(x) for x in estado.get("novas", [])]
    for x in base:
        x.update(estado.get("remarcadas", {}).get(x["id"], {}))
    return sorted(base, key=lambda x: (x["data"] or "9999", TURNOS.index(x["turno"]) if x["turno"] in TURNOS else 3))


def marcar_tarefa(dados, tid):
    feitas = dados["internato"].setdefault("feitas", {})
    if st.session_state[f"int_{tid}"]:
        feitas[tid] = hoje().isoformat()
    else:
        feitas.pop(tid, None)
    salvar_dados(dados)


def nome_tarefa(x):
    quando = f"{date.fromisoformat(x['data']):%d/%m} {x['turno'].lower()}" if x["data"] else "sem data"
    return f"{quando} · {x['texto']}"


def relatorio_internato(estado, tarefas, dias, q):
    """Texto das duas semanas, para copiar ou baixar e enviar para atualizar o plano."""
    ini, fim = dias[14 * q].isoformat(), dias[14 * q + 13].isoformat()
    periodo = [x for x in tarefas if (ini <= x["data"] <= fim if x["data"] else q == 0)]
    feitas = estado.get("feitas", {})
    return "\n".join(
        [f"Internato, semanas {2 * q + 1} e {2 * q + 2} ({dias[14 * q]:%d/%m} a {dias[14 * q + 13]:%d/%m})", "", "FEITO:"]
        + [f"- {nome_tarefa(x)}" for x in periodo if x["id"] in feitas]
        + ["", "FALTOU:"] + [f"- {nome_tarefa(x)}" for x in periodo if x["id"] not in feitas]
        + ["", "OBSERVAÇÕES:", estado.get("obs", {}).get(str(q), "")])


def baixar_relatorio(estado, tarefas, dias, q, chave):
    st.download_button(f"Baixar relatório das semanas {2 * q + 1} e {2 * q + 2}",
                       relatorio_internato(estado, tarefas, dias, q).encode("utf-8-sig"),
                       file_name=f"relatorio_internato_semanas_{2 * q + 1}_{2 * q + 2}.txt", mime="text/plain",
                       type="primary", key=chave, on_click="ignore")


def tela_internato(dados):
    estado = dados.setdefault("internato", {})
    feitas = estado.get("feitas", {})
    tarefas = tarefas_internato(estado)
    agenda = {date.fromisoformat(d): (m, t, n) for d, m, t, n in INTERNATO_AGENDA}
    dias = list(agenda)
    st.caption("Plano versão 3 (02/01/2027): questões no dia da aula e de novo depois de ler o resumo.")
    visao = st.segmented_control("Visão", ["Semana", "Dois meses", "Balanço"], default="Semana",
                                 key="visao_internato", label_visibility="collapsed") or "Semana"

    if visao == "Semana":
        atual = min(max((hoje() - dias[0]).days // 7, 0), 7)
        n = st.selectbox("Semana", range(8), index=atual, key="semana_internato",
                         format_func=lambda i: f"Semana {i + 1} · {dias[i * 7]:%d/%m} a {dias[i * 7 + 6]:%d/%m}")
        da_semana = dias[n * 7:n * 7 + 7]
        planejadas = [x for x in tarefas if x["data"] and date.fromisoformat(x["data"]) in da_semana]
        st.caption(f"{sum(x['id'] in feitas for x in planejadas)} de {len(planejadas)} atividades de estudo feitas nesta semana"
                   if planejadas else "Semana ainda sem plano de estudo: aparecem só os horários do rodízio.")
        for i, dia in enumerate(da_semana):
            with st.container(border=True):
                st.markdown(f"**{DIAS_SEMANA[i]}, {dia:%d/%m}**")
                for turno, rodizio in zip(TURNOS, agenda[dia]):
                    do_turno = [x for x in planejadas if x["data"] == dia.isoformat() and x["turno"] == turno]
                    if not rodizio and not do_turno:
                        continue
                    st.caption(turno + (f" · {rodizio}" if rodizio else ""))
                    for x in do_turno:
                        st.checkbox(x["texto"], value=x["id"] in feitas, key=f"int_{x['id']}",
                                    on_change=marcar_tarefa, args=(dados, x["id"]))
        baixar_relatorio(estado, tarefas, dias, n // 2, "baixar_semana")
        soltas = [x for x in tarefas if not x["data"]]
        if soltas:
            with st.expander(f"Sem dia marcado ({sum(x['id'] not in feitas for x in soltas)} pendentes)"):
                for x in soltas:
                    st.checkbox(x["texto"], value=x["id"] in feitas, key=f"int_{x['id']}",
                                on_change=marcar_tarefa, args=(dados, x["id"]))

    elif visao == "Dois meses":
        linhas = []
        for i, dia in enumerate(dias):
            if i % 7 == 0:
                linhas.append(f'<tr><th colspan="4">Semana {i // 7 + 1}</th></tr>')
            celulas = ""
            for turno, rodizio in zip(TURNOS, agenda[dia]):
                itens = [html.escape(x["texto"]) + (" (feito)" if x["id"] in feitas else "")
                         for x in tarefas if x["data"] == dia.isoformat() and x["turno"] == turno]
                partes = ([f"<b>{html.escape(rodizio)}</b>"] if rodizio else []) + itens
                celulas += f"<td>{'<br>'.join(partes)}</td>"
            linhas.append(f"<tr><td>{dia:%d/%m}<br><small>{DIAS_SEMANA[i % 7][:3]}</small></td>{celulas}</tr>")
        st.markdown(
            "<style>.int{width:100%;border-collapse:collapse;background:#fff;font-size:0.88rem;table-layout:fixed}"
            ".int th,.int td{border:1px solid #ddd8ce;padding:5px;color:#2b2a27;vertical-align:top;overflow-wrap:anywhere}"
            ".int th{background:#e4dfd5;text-align:left}.int th:first-child{width:3.6rem}"
            "@media(max-width:640px){.int{font-size:0.68rem}.int th,.int td{padding:3px}.int th:first-child{width:2.6rem}}</style>"
            '<table class="int"><thead><tr><th>Data</th><th>Manhã</th><th>Tarde</th><th>Noite</th></tr></thead>'
            f"<tbody>{''.join(linhas)}</tbody></table>", unsafe_allow_html=True)

    else:
        q = st.selectbox("Quinzena", range(4), key="quinzena",
                         format_func=lambda i: f"Semanas {2 * i + 1} e {2 * i + 2} · {dias[14 * i]:%d/%m} a {dias[14 * i + 13]:%d/%m}")
        ini, fim = dias[14 * q].isoformat(), dias[14 * q + 13].isoformat()
        periodo = [x for x in tarefas if (ini <= x["data"] <= fim if x["data"] else q == 0)]
        prontas = sum(x["id"] in feitas for x in periodo)
        st.markdown(f"**{prontas} feitas · {len(periodo) - prontas} faltando**")
        obs = st.text_area("O que consegui, o que não consegui e por quê", value=estado.get("obs", {}).get(str(q), ""),
                           key=f"obs_{q}")
        if st.button("Salvar observações", key="salvar_obs"):
            estado.setdefault("obs", {})[str(q)] = obs.strip()
            if salvar_dados(dados):
                st.success("Salvo.")
        baixar_relatorio(estado, tarefas, dias, q, "baixar_balanco")
        with st.expander("Ver e copiar o relatório"):
            st.caption("Use o botão de copiar no canto do quadro.")
            st.code(relatorio_internato(estado, tarefas, dias, q), language=None)

        with st.expander("Remarcar uma atividade"):
            opcoes = {x["id"]: nome_tarefa(x) for x in tarefas if x["id"] not in feitas}
            alvo = st.selectbox("Atividade", list(opcoes), index=None, format_func=opcoes.get,
                                placeholder="Escolha a atividade", key="remarcar_qual")
            c1, c2 = st.columns(2)
            nova_data = c1.date_input("Novo dia", value=min(max(hoje(), dias[0]), dias[-1]), min_value=dias[0],
                                      max_value=dias[-1], format="DD/MM/YYYY", key="remarcar_dia")
            novo_turno = c2.selectbox("Turno", TURNOS, index=2, key="remarcar_turno")
            if st.button("Remarcar", key="remarcar_ok", disabled=not alvo):
                estado.setdefault("remarcadas", {})[alvo] = {"data": nova_data.isoformat(), "turno": novo_turno}
                if salvar_dados(dados):
                    st.rerun()
        with st.expander("Acrescentar uma atividade"):
            with st.form("nova_tarefa", clear_on_submit=True):
                texto = st.text_input("Atividade")
                c1, c2 = st.columns(2)
                dia_n = c1.date_input("Dia", value=min(max(hoje(), dias[0]), dias[-1]), min_value=dias[0],
                                      max_value=dias[-1], format="DD/MM/YYYY")
                turno_n = c2.selectbox("Turno", TURNOS, index=2)
                if st.form_submit_button("Acrescentar") and texto.strip():
                    estado.setdefault("novas", []).append({"id": f"n{int(time.time() * 1000)}", "data": dia_n.isoformat(),
                                                           "turno": turno_n, "texto": texto.strip()})
                    if salvar_dados(dados):
                        st.rerun()


def tela_caderno(dados):
    parte = st.segmented_control("Parte", ["Questões erradas", "Meu cronograma", "Cronograma anual", "Temas de prova", "Internato"], default="Questões erradas",
                                 key="parte_caderno", label_visibility="collapsed")
    if parte == "Meu cronograma":
        tela_cronograma(dados)
    elif parte == "Cronograma anual":
        tela_anual(dados)
    elif parte == "Internato":
        tela_internato(dados)
    elif parte == "Temas de prova":
        tela_guias_prova(dados)
    else:
        tela_questoes(dados)


# ---------------------------------------------------------------- Navegação

dados = carregar_dados()
ano_sel = rod_sel = sub_sel = None
secao = st.session_state.get("secao")


def ir(destino):
    st.session_state["secao"] = destino


if secao is not None:
    st.button("← Início", on_click=ir, args=(None,), key="voltar_inicio")

with st.sidebar:
    painel_fontes()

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
    if secao in ("Pacientes", "Rodízios"):
        est = dados["estrutura_subrodizios"]
        ano_sel = st.selectbox("Ano", list(est.keys()))
        rod_sel = st.selectbox("Rodízio", list(est.get(ano_sel, {}).keys()) or ["Geral"])
        sub_sel = st.selectbox("Sub-rodízio", est.get(ano_sel, {}).get(rod_sel, []) or ["Geral"])

if secao == "Pacientes":
    st.header("Pacientes")
    st.caption(f"{ano_sel} · {rod_sel} · {sub_sel} (para trocar, abra o menu no canto superior esquerdo)")
    with st.expander("+ Novo paciente"):
        with st.form("novo_paciente", clear_on_submit=True):
            nome_n = st.text_input("Nome do paciente (é salvo só com as iniciais)")
            if st.form_submit_button("Criar paciente") and nome_n.strip():
                novo_id = f"p_{int(time.time()*1000)}"
                dados["pacientes"].append(normalizar_paciente({
                    "chaves_nome": chaves_do_nome(nome_n, novo_id),
                    "id": novo_id, "ano": ano_sel, "rodizio": rod_sel,
                    "subrodizio": sub_sel, "identificacao": abreviar_nome(nome_n),
                }))
                salvar_dados(dados); st.rerun()

    antigos = [(p, abreviar_nome(p["identificacao"])) for p in dados["pacientes"] if p["identificacao"] != "Paciente"]
    antigos = [(p, novo) for p, novo in antigos if novo != p["identificacao"]]
    if antigos:
        with st.expander(f"Abreviar nomes já cadastrados ({len(antigos)})"):
            for p, novo in antigos:
                st.text(f"{p['identificacao']}  →  {novo}")
            st.caption("Depois de confirmar, o nome completo não pode ser recuperado.")
            if st.button("Abreviar todos", key="abreviar_antigos"):
                for p, novo in antigos:
                    p["chaves_nome"] = sorted(set(p.get("chaves_nome", [])) | set(chaves_do_nome(p["identificacao"], p["id"])))
                    p["identificacao"] = novo
                if salvar_dados(dados):
                    st.rerun()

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
        aba = st.segmented_control("Tela", list(telas), default="Admissão", key="tela_paciente", label_visibility="collapsed")
        telas[aba or "Admissão"](paciente, dados)

elif secao == "Caderno de Erros":
    st.header("Caderno de Erros")
    tela_caderno(dados)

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
    st.caption("Os PDFs são adicionados na coluna da esquerda.")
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
