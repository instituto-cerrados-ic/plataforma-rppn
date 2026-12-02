# -*- coding: utf-8 -*-
"""
dados_remotos.py — os dados da plataforma (RPPNs, polígonos, processos) moram
num repositório PRIVADO do GitHub (instituto-cerrados-ic/plataforma-rppn-dados),
lidos e gravados em tempo de execução pela API de conteúdo, com o token de
escopo mínimo dos Secrets. O código fica público; os dados, não.

Sem token (desenvolvimento local) tudo cai na pasta dados/ ao lado do app.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import requests
import streamlit as st

REPO_PADRAO = "instituto-cerrados-ic/plataforma-rppn-dados"
API = "https://api.github.com/repos/{repo}/contents/{caminho}"
# pasta local (desenvolvimento/testes); PLATAFORMA_DADOS_DIR permite apontar para uma cópia
DADOS_LOCAL = Path(os.environ.get("PLATAFORMA_DADOS_DIR") or (Path(__file__).resolve().parent / "dados"))


def _cfg() -> dict | None:
    """Bloco [github] dos secrets, ou None quando não há token (modo local)."""
    try:
        gh = st.secrets["github"] if "github" in st.secrets else None
    except Exception:
        gh = None
    if not gh or not gh.get("token"):
        return None
    return {"token": gh["token"], "repo": gh.get("repo_dados", REPO_PADRAO),
            "branch": gh.get("branch", "main")}


def remoto() -> bool:
    return _cfg() is not None


def origem() -> str:
    c = _cfg()
    return f"GitHub privado ({c['repo']})" if c else "pasta local dados/"


def _headers(token):
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


@st.cache_data(ttl=120, show_spinner=False)
def _ler_remoto(repo: str, branch: str, nome: str, token: str):
    r = requests.get(API.format(repo=repo, caminho=nome), headers=_headers(token),
                     params={"ref": branch}, timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    j = r.json()
    if j.get("encoding") == "base64" and j.get("content"):
        return json.loads(base64.b64decode(j["content"]).decode("utf-8"))
    # arquivos > 1 MB vêm sem conteúdo inline: baixa pelo download_url
    r2 = requests.get(j["download_url"], headers=_headers(token), timeout=60)
    r2.raise_for_status()
    return r2.json()


def carregar(nome: str):
    """Lê `nome` (ex.: 'rppns.json') -> objeto JSON, ou None se não existe."""
    c = _cfg()
    if c:
        try:
            return _ler_remoto(c["repo"], c["branch"], nome, c["token"])
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else "?"
            dica = {401: "o token foi recusado (confira se foi colado inteiro, com aspas retas)",
                    403: "o token não tem permissão neste repositório (Contents: leitura e escrita) "
                         "ou aguarda aprovação da organização",
                    404: "o repositório de dados não foi encontrado com este token"}.get(code, "")
            if not st.session_state.get("_dr_avisado"):
                st.session_state["_dr_avisado"] = True
                st.error(f"Não consegui ler os dados do GitHub ({c['repo']}): HTTP {code}. "
                         + (dica + ". " if dica else "") + "A plataforma segue sem dados até corrigir o "
                         "bloco [github] nos Secrets.", icon=":material/cloud_off:")
            return None
        except Exception as e:
            if not st.session_state.get("_dr_avisado"):
                st.session_state["_dr_avisado"] = True
                st.error(f"Falha ao ler os dados do GitHub: {e}", icon=":material/cloud_off:")
            return None
    arq = DADOS_LOCAL / nome
    return json.load(open(arq, encoding="utf-8")) if arq.exists() else None


def baixar(nome: str) -> bytes | None:
    """Conteúdo binário de um arquivo (ex.: anexo de solicitação), ou None se não existe."""
    c = _cfg()
    if not c:
        p = DADOS_LOCAL / nome
        return p.read_bytes() if p.exists() else None
    h = _headers(c["token"])
    r = requests.get(API.format(repo=c["repo"], caminho=nome), headers=h,
                     params={"ref": c["branch"]}, timeout=60)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    j = r.json()
    if j.get("encoding") == "base64" and j.get("content"):
        return base64.b64decode(j["content"])
    r2 = requests.get(j["download_url"], headers=h, timeout=120)
    r2.raise_for_status()
    return r2.content


def listar(pasta: str) -> list[str]:
    """Nomes dos arquivos .json dentro de `pasta` (ex.: 'solicitacoes'), ordenados."""
    c = _cfg()
    if not c:
        d = DADOS_LOCAL / pasta
        return sorted(p.name for p in d.glob("*.json")) if d.exists() else []
    r = requests.get(API.format(repo=c["repo"], caminho=pasta), headers=_headers(c["token"]),
                     params={"ref": c["branch"]}, timeout=30)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    return sorted(x["name"] for x in r.json() if isinstance(x, dict) and x.get("name", "").endswith(".json"))


def gravar(arquivos: dict, mensagem: str) -> str:
    """Grava {nome: conteúdo} — texto (str) ou binário (bytes, ex.: PDF/JPG anexados).
    -> descrição de onde foi gravado. Levanta RuntimeError se a API do GitHub recusar."""
    c = _cfg()
    if not c:
        DADOS_LOCAL.mkdir(exist_ok=True)
        for nome, conteudo in arquivos.items():
            (DADOS_LOCAL / nome).parent.mkdir(parents=True, exist_ok=True)
            if isinstance(conteudo, bytes):
                (DADOS_LOCAL / nome).write_bytes(conteudo)
            else:
                (DADOS_LOCAL / nome).write_text(conteudo, encoding="utf-8")
        return "gravado na pasta local dados/ (sem token do GitHub)"
    h = _headers(c["token"])
    for nome, conteudo in arquivos.items():
        url = API.format(repo=c["repo"], caminho=nome)
        r = requests.get(url, headers=h, params={"ref": c["branch"]}, timeout=30)
        sha = r.json().get("sha") if r.status_code == 200 else None
        if r.status_code not in (200, 404):
            raise RuntimeError(f"GitHub GET {nome}: HTTP {r.status_code} — {r.text[:200]}")
        _bytes = conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8")
        body = {"message": mensagem, "branch": c["branch"],
                "content": base64.b64encode(_bytes).decode()}
        if sha:
            body["sha"] = sha
        r = requests.put(url, headers=h, json=body, timeout=60)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"GitHub PUT {nome}: HTTP {r.status_code} — {r.text[:300]}")
    _ler_remoto.clear()          # próxima leitura já vê o que acabou de gravar
    return f"gravado em {c['repo']} (a tela já mostra os dados novos)"
