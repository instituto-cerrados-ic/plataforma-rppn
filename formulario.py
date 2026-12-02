# -*- coding: utf-8 -*-
"""
formulario.py — formulário PÚBLICO para proprietários rurais interessados em criar
uma RPPN (rota ?formulario=1 da plataforma, sem login). Coleta os dados iniciais e
a checagem dos documentos indispensáveis, grava uma "solicitação" no repositório
privado (solicitacoes/<id>.json) e, na aba Administrar, a equipe transforma a
solicitação em ficha de processo e em cadastro pré-preenchido.

Para cada documento indispensável, a pessoa diz "tenho / preciso providenciar /
não sei" e, se já tiver o arquivo (PDF ou foto), pode anexar na hora. Os anexos vão
para solicitacoes/<id>/ no repositório privado, ao lado do JSON da solicitação.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

import streamlit as st

PASTA = "solicitacoes"
UFS = ["AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB",
       "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"]
ESTADO_CIVIL = ["Solteiro(a)", "Casado(a)", "União estável", "Divorciado(a)", "Viúvo(a)"]
OPCOES_DOC = ["Tenho em mãos", "Preciso providenciar", "Não sei o que é"]
TIPOS_ANEXO = ["pdf", "jpg", "jpeg", "png"]
MAX_MB_ANEXO = 10          # por arquivo
MAX_ARQS_POR_DOC = 4
NOME_CURTO = {"matricula": "Certidão de matrícula", "ccir": "CCIR", "nirf": "NIRF / certidão negativa",
              "identidade": "Identidade (RG ou CNH)", "conjuge": "Identidade e CPF do cônjuge"}
# documentos indispensáveis (ordem de exibição); o do cônjuge só aparece se o imóvel for bem comum
DOCUMENTOS = [
    ("matricula", "Certidão de matrícula do imóvel, registrada em cartório, no nome do(a) proprietário(a)",
     "É a “escritura registrada”: o cartório de registro de imóveis emite a certidão atualizada da matrícula."),
    ("ccir", "CCIR — Certificado de Cadastro de Imóvel Rural (INCRA), atualizado",
     "Emitido no site do INCRA (SNCR). Precisa estar com a mesma titularidade e área da matrícula."),
    ("nirf", "NIRF e Certidão Negativa de Débitos do Imóvel Rural (Receita Federal)",
     "O NIRF é o número do imóvel na Receita Federal (CAFIR). A certidão negativa é emitida no site da Receita."),
    ("identidade", "Documento de identidade com foto (RG ou CNH) do(a) proprietário(a)",
     "Pode ser a CNH digital. Se houver mais de um proprietário na matrícula, de cada um."),
    ("conjuge", "Documento de identidade e CPF do(a) cônjuge/companheiro(a)",
     "Necessário quando o imóvel é bem comum do casal (casamento ou união estável)."),
]


def _slug(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (s or "").strip().lower())
    return s.strip("-")[:40] or "solicitacao"


def _so_digitos(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def cpf_valido(cpf: str) -> bool:
    d = _so_digitos(cpf)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * ((n + 1) - i) for i in range(n))
        dig = (soma * 10) % 11 % 10
        if dig != int(d[n]):
            return False
    return True


def validar(s: dict) -> list[str]:
    erros = []
    if not s["proprietario"]["nome"].strip():
        erros.append("Informe o seu nome completo.")
    if not cpf_valido(s["proprietario"]["cpf"]):
        erros.append("O CPF informado não é válido (11 dígitos).")
    if "@" not in s["proprietario"]["email"]:
        erros.append("Informe um e-mail válido.")
    if len(_so_digitos(s["proprietario"]["telefone"])) < 10:
        erros.append("Informe um telefone com DDD.")
    if s["imovel"]["bem_comum"] == "Sim":
        if not s["conjuge"]["nome"].strip():
            erros.append("Informe o nome do(a) cônjuge/companheiro(a).")
        if not cpf_valido(s["conjuge"]["cpf"]):
            erros.append("O CPF do(a) cônjuge não é válido.")
    if not s["imovel"]["nome"].strip():
        erros.append("Informe o nome da propriedade.")
    if not s["imovel"]["municipio"].strip():
        erros.append("Informe o município do imóvel.")
    if not s["imovel"]["matricula"].strip():
        erros.append("Informe o número da matrícula do imóvel.")
    if s["imovel"]["area_ha"] is None:
        erros.append("Informe a área total do imóvel, em hectares.")
    if s["rppn"]["area_ha"] is None:
        erros.append("Informe a área aproximada que pretende destinar à RPPN.")
    elif s["imovel"]["area_ha"] and s["rppn"]["area_ha"] > s["imovel"]["area_ha"]:
        erros.append("A área da RPPN não pode ser maior que a área do imóvel.")
    if not s["consentimento"]:
        erros.append("É preciso autorizar o uso dos dados para seguirmos com o processo.")
    return erros


def _num(txt):
    try:
        return float(str(txt).strip().replace(".", "").replace(",", ".")) if str(txt).strip() else None
    except ValueError:
        return None


def novo_id(nome_imovel: str) -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + _slug(nome_imovel)


def render(gravar, cabecalho_html: str, verde: str, magenta: str, pastel: str = "#FBEAF1"):
    """Desenha o formulário público. `gravar(arquivos, mensagem)` é dados_remotos.gravar."""
    if cabecalho_html:
        st.markdown(cabecalho_html, unsafe_allow_html=True)
    st.markdown(f"""
<style>
  .block-container {{ max-width: 860px; }}
  .fm-intro {{ background:{pastel}; border-left:4px solid {magenta}; padding:12px 18px; border-radius:14px; }}
  .stMarkdown h3 {{ color:{verde}; font-weight:700; font-size:1.1rem; margin-top:.2rem; }}
</style>""", unsafe_allow_html=True)
    if st.session_state.get("fm_enviado"):
        sol = st.session_state["fm_enviado"]
        st.success(f"**Recebemos a sua solicitação!** Protocolo: `{sol['id']}`.", icon=":material/check_circle:")
        st.markdown(
            "A equipe do Programa Jurema vai analisar os dados e entrar em contato pelo e-mail ou "
            "telefone informados, em geral em poucos dias, para combinar os próximos passos: a "
            "conferência dos documentos e a definição do limite da reserva.\n\n"
            "**Enquanto isso**, se você marcou algum documento como “preciso providenciar”, já pode "
            "começar a providenciá-lo — a lista está logo abaixo.")
        if sol.get("anexos"):
            st.markdown("**Arquivos recebidos:**\n\n- " + "\n- ".join(
                f"{a['nome_original']} ({a['tamanho'] / 1024:.0f} KB)" for a in sol["anexos"]))
        pend = [t for k, t, _ in DOCUMENTOS if sol["documentos"].get(k) == "Preciso providenciar"]
        if pend:
            st.markdown("**Para providenciar:**\n\n- " + "\n- ".join(pend))
        st.caption("Instituto Cerrados · Programa Jurema — Proteção do Cerrado · cerrados.org")
        return

    st.markdown("## Quero criar uma RPPN na minha propriedade")
    st.markdown(
        '<div class="fm-intro">Este formulário leva <b>uns 10 minutos</b>. Ele serve para a equipe '
        'do Programa Jurema conhecer você, a sua propriedade e a reserva que você quer criar, e para '
        'ver quais documentos já estão em mãos. Se já tiver os documentos digitalizados (PDF ou foto), '
        'pode <b>anexar aqui mesmo</b>; se não, tudo bem — a equipe combina com você depois. Os campos com '
        '* são obrigatórios.</div>', unsafe_allow_html=True)

    with st.form("fm_rppn", border=False):
        bloco = st.container(border=True)
        bloco.markdown("### 1. Sobre você")
        c1, c2 = bloco.columns(2)
        p_nome = c1.text_input("Nome completo *")
        p_cpf = c2.text_input("CPF *", placeholder="000.000.000-00")
        c1, c2 = bloco.columns(2)
        p_email = c1.text_input("E-mail *")
        p_tel = c2.text_input("Telefone / WhatsApp (com DDD) *", placeholder="(61) 99999-9999")
        c1, c2 = bloco.columns(2)
        p_civil = c1.selectbox("Estado civil", ESTADO_CIVIL)
        bem_comum = c2.radio("O imóvel é um bem comum do casal (casamento ou união estável)?",
                             ["Não", "Sim", "Não sei"], horizontal=True)
        bloco.caption("Se for bem comum, precisamos também dos dados do(a) cônjuge/companheiro(a) — preencha abaixo.")
        c1, c2 = bloco.columns(2)
        cj_nome = c1.text_input("Nome completo do(a) cônjuge/companheiro(a)")
        cj_cpf = c2.text_input("CPF do(a) cônjuge/companheiro(a)")
        c1, c2 = bloco.columns(2)
        cj_email = c1.text_input("E-mail do(a) cônjuge (se tiver)")
        cj_tel = c2.text_input("Telefone do(a) cônjuge (se tiver)")

        bloco = st.container(border=True)
        bloco.markdown("### 2. Sobre a propriedade")
        c1, c2, c3 = bloco.columns([2, 1.4, .8])
        i_nome = c1.text_input("Nome da propriedade (fazenda, chácara, sítio) *")
        i_mun = c2.text_input("Município *")
        i_uf = c3.selectbox("UF *", UFS, index=UFS.index("GO"))
        c1, c2, c3 = bloco.columns(3)
        i_area = c1.text_input("Área total do imóvel (ha) *", placeholder="ex.: 48,5")
        i_matr = c2.text_input("Número da matrícula *", placeholder="ex.: 12.345")
        i_cart = c3.text_input("Cartório / comarca da matrícula", placeholder="ex.: 1º RI de Pirenópolis")
        c1, c2, c3 = bloco.columns(3)
        i_ccir = c1.text_input("Código do imóvel no INCRA (CCIR)", placeholder="se souber")
        i_nirf = c2.text_input("NIRF (Receita Federal)", placeholder="se souber")
        i_car = c3.text_input("Número do CAR", placeholder="se souber")
        i_outros = bloco.text_input("Há outros proprietários na matrícula? Quem?",
                                 placeholder="ex.: meu irmão João (50%)")

        bloco = st.container(border=True)
        bloco.markdown("### 3. Sobre a reserva que você quer criar")
        c1, c2 = bloco.columns([2, 1])
        r_nome = c1.text_input("Nome que gostaria de dar à RPPN", placeholder="opcional — ex.: RPPN Nascente do Buriti")
        r_area = c2.text_input("Área aproximada da RPPN (ha) *", placeholder="ex.: 12")
        r_limite = bloco.radio("Você já sabe onde fica o limite da reserva?",
                            ["Sim, tenho um mapa ou arquivo (shapefile/KML)", "Sei mais ou menos, saberia mostrar no mapa",
                             "Ainda não; gostaria de ajuda para definir"])
        r_motivo = bloco.text_area("O que você quer proteger e por quê? (nascentes, mata, animais, história da família…)",
                                height=100)

        bloco = st.container(border=True)
        bloco.markdown("### 4. Documentos indispensáveis para começar")
        bloco.caption("Marque a situação de cada um. Se marcar “preciso providenciar”, a equipe orienta como obter. "
                      "Quem já tiver o documento digitalizado pode anexar (PDF ou foto, até "
                      f"{MAX_MB_ANEXO} MB por arquivo).")
        docs, anexos = {}, {}
        for k, titulo, ajuda in DOCUMENTOS:
            docs[k] = bloco.radio(titulo, OPCOES_DOC, horizontal=True, help=ajuda, key=f"fm_doc_{k}")
            anexos[k] = bloco.file_uploader(f"Anexar: {NOME_CURTO[k]} (opcional — PDF ou foto)",
                                            type=TIPOS_ANEXO, accept_multiple_files=True, key=f"fm_anx_{k}")
        obs = bloco.text_area("Alguma observação? (divergência de área ou nome entre documentos, inventário, usufruto…)",
                           height=80)

        bloco = st.container(border=True)
        bloco.markdown("### 5. Autorização")
        consent = bloco.checkbox(
            "Autorizo o Instituto Cerrados a guardar e usar estes dados exclusivamente para a análise e "
            "a criação da RPPN, conforme a Lei Geral de Proteção de Dados (LGPD). *")
        enviado = st.form_submit_button("Enviar solicitação", type="primary", icon=":material/send:",
                                        use_container_width=True)
    st.caption("Instituto Cerrados · Programa Jurema — Proteção do Cerrado · cerrados.org")

    if enviado:
        sol = {
            "id": novo_id(i_nome), "versao": "1.0", "enviado_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "status": "nova",
            "proprietario": {"nome": p_nome.strip(), "cpf": _so_digitos(p_cpf), "email": p_email.strip().lower(),
                             "telefone": p_tel.strip(), "estado_civil": p_civil},
            "conjuge": {"nome": cj_nome.strip(), "cpf": _so_digitos(cj_cpf), "email": cj_email.strip().lower(),
                        "telefone": cj_tel.strip()},
            "imovel": {"nome": i_nome.strip(), "municipio": i_mun.strip(), "uf": i_uf, "area_ha": _num(i_area),
                       "matricula": i_matr.strip(), "cartorio": i_cart.strip(), "ccir": i_ccir.strip(),
                       "nirf": i_nirf.strip(), "car": i_car.strip(), "outros_proprietarios": i_outros.strip(),
                       "bem_comum": bem_comum},
            "rppn": {"nome": r_nome.strip(), "area_ha": _num(r_area), "limite": r_limite, "motivacao": r_motivo.strip()},
            "documentos": docs, "observacoes": obs.strip(), "consentimento": bool(consent),
        }
        arquivos, erros_anx = montar_anexos(sol, anexos)
        erros = validar(sol) + erros_anx
        if erros:
            st.error("**Confira os pontos abaixo e envie de novo:**\n\n- " + "\n- ".join(erros))
            return
        arquivos[f"{PASTA}/{sol['id']}.json"] = json.dumps(sol, ensure_ascii=False, indent=1)
        try:
            with st.spinner("Enviando…" + (f" ({len(sol['anexos'])} arquivo(s) anexado(s))" if sol["anexos"] else "")):
                gravar(arquivos,
                       f"Solicitação de RPPN: {sol['imovel']['nome']} ({sol['imovel']['municipio']}/{sol['imovel']['uf']})"
                       + (f" + {len(sol['anexos'])} anexo(s)" if sol["anexos"] else ""))
        except Exception as e:
            st.error(f"Não foi possível enviar agora ({e}). Tente de novo em alguns minutos ou escreva para "
                     "a equipe do Programa Jurema.")
            return
        st.session_state["fm_enviado"] = sol
        st.rerun()


# ---------------------------------------------------------------- uso interno
def montar_anexos(sol: dict, anexos: dict) -> tuple[dict, list[str]]:
    """{documento: [arquivos enviados]} -> ({caminho: bytes}, erros). Preenche sol["anexos"] e marca
    "Tenho em mãos" em quem anexou. Cada arquivo precisa ter .name e .getvalue()."""
    arquivos, lista, erros = {}, [], []
    for k, ups in (anexos or {}).items():
        ups = ups or []
        if len(ups) > MAX_ARQS_POR_DOC:
            erros.append(f"No máximo {MAX_ARQS_POR_DOC} arquivos para “{NOME_CURTO.get(k, k)}”.")
            continue
        for n, up in enumerate(ups, start=1):
            dados_arq = up.getvalue()
            if len(dados_arq) > MAX_MB_ANEXO * 1024 * 1024:
                erros.append(f"O arquivo “{up.name}” passa de {MAX_MB_ANEXO} MB.")
                continue
            ext = (up.name.rsplit(".", 1)[-1] if "." in up.name else "bin").lower()[:5]
            if ext not in TIPOS_ANEXO:
                erros.append(f"O arquivo “{up.name}” não é PDF, JPG ou PNG.")
                continue
            caminho = f"{PASTA}/{sol['id']}/{k}_{n}.{ext}"
            arquivos[caminho] = dados_arq
            lista.append({"documento": k, "nome_original": up.name, "caminho": caminho, "tamanho": len(dados_arq)})
        if ups and sol["documentos"].get(k) != "Tenho em mãos":
            sol["documentos"][k] = "Tenho em mãos"     # anexou = tem em mãos
    sol["anexos"] = lista
    return arquivos, erros


def resumo_documentos(sol: dict) -> str:
    linhas = []
    n_anx = {}
    for a in sol.get("anexos", []):
        n_anx[a["documento"]] = n_anx.get(a["documento"], 0) + 1
    for k, titulo, _ in DOCUMENTOS:
        if k == "conjuge" and sol["imovel"].get("bem_comum") != "Sim":
            continue
        linhas.append(f"- {titulo.split(' — ')[0].split(',')[0]}: **{sol['documentos'].get(k, '—')}**"
                      + (f" · {n_anx[k]} arquivo(s) anexado(s)" if n_anx.get(k) else ""))
    return "\n".join(linhas)


def nome_rppn(sol: dict) -> str:
    return sol["rppn"].get("nome") or f"RPPN {sol['imovel']['nome']}"


def para_prefill(sol: dict) -> dict:
    """Valores para o session_state das abas RPPN / Imóvel / Proprietários."""
    p, c, im, r = sol["proprietario"], sol["conjuge"], sol["imovel"], sol["rppn"]
    fmt = lambda v: ("" if v is None else str(v).replace(".", ","))
    d = {"rppn_nome": nome_rppn(sol), "rppn_uf": im["uf"], "rppn_municipio": im["municipio"],
         "rppn_area": fmt(r["area_ha"]),
         "n_imoveis": 1, "im_0_nome_imovel": im["nome"], "im_0_area_imovel_ha": fmt(im["area_ha"]),
         "im_0_registro_matricula": im["matricula"] + (f" ({im['cartorio']})" if im.get("cartorio") else ""),
         "im_0_area_rppn_neste_imovel_ha": fmt(r["area_ha"]), "im_0_uf": im["uf"], "im_0_municipio": im["municipio"],
         "im_0_telefone": p["telefone"], "im_0_email": p["email"], "im_0_tipo_imovel": "Rural",
         "im_0_ccir": im.get("ccir", ""), "im_0_codigo_car": im.get("car", ""),
         "n_prop": 1, "pr_0_nome": p["nome"], "pr_0_cpf_cnpj": p["cpf"], "pr_0_email": p["email"],
         "pr_0_celular": p["telefone"]}
    if im.get("bem_comum") == "Sim" and c.get("nome"):
        d.update({"n_prop": 2, "pr_1_nome": c["nome"], "pr_1_cpf_cnpj": c["cpf"], "pr_1_email": c.get("email", ""),
                  "pr_1_celular": c.get("telefone", "")})
    return d


def para_processo(sol: dict, PR, responsavel: str) -> dict:
    """Ficha de processo (aba Processos) a partir da solicitação."""
    im, p, r = sol["imovel"], sol["proprietario"], sol["rppn"]
    orgao = "IBRAM" if im["uf"] == "DF" else "ICMBio"
    proc = PR.novo_processo(nome_rppn(sol), im["uf"], im["municipio"], None, p["nome"], responsavel,
                            sol.get("enviado_em", "")[:10], orgao=orgao)
    proc["solicitacao_id"] = sol["id"]
    proc["notas"] = (
        f"Origem: formulário do proprietário ({sol.get('enviado_em','')}), protocolo {sol['id']}.\n"
        f"Contato: {p['email']} · {p['telefone']} · estado civil: {p.get('estado_civil','')}"
        + (f" · bem comum do casal — cônjuge: {sol['conjuge'].get('nome','')}" if im.get("bem_comum") == "Sim" else "")
        + f"\nImóvel: {im['nome']}, {im['municipio']}/{im['uf']}, {im.get('area_ha')} ha, matrícula {im['matricula']}"
        + (f" ({im['cartorio']})" if im.get("cartorio") else "")
        + (f"; CCIR {im['ccir']}" if im.get("ccir") else "") + (f"; NIRF {im['nirf']}" if im.get("nirf") else "")
        + (f"; CAR {im['car']}" if im.get("car") else "")
        + (f"\nOutros proprietários: {im['outros_proprietarios']}" if im.get("outros_proprietarios") else "")
        + f"\nRPPN pretendida: {r.get('area_ha')} ha · limite: {r.get('limite','')}"
        + (f"\nMotivação: {r['motivacao']}" if r.get("motivacao") else "")
        + "\nDocumentos (resposta do proprietário):\n" + resumo_documentos(sol).replace("**", "")
        + (f"\nObservações do proprietário: {sol['observacoes']}" if sol.get("observacoes") else ""))
    # o que o proprietário diz ter em mãos vira observação nas tarefas do passo 1 (a equipe confere)
    mapa = {"matricula": "1.1", "ccir": "1.2", "nirf": "1.3"}
    for k, tid in mapa.items():
        resp = sol["documentos"].get(k)
        if resp:
            proc["tarefas"][tid] = {"feito": False, "data": "", "por": "", "obs": f"proprietário: {resp.lower()}"}
    return proc
