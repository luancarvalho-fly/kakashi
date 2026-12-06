# -*- coding: utf-8 -*-
"""Resumo de uma correção do KAKASHI do PC → LEITURA.md na pasta (19/10; "olho de Deus" P3 em 21/10).

  python resumo_pc.py [pasta | ultima] [--quadros] [--sem-refs]

Por trecho de 15 s: fala (20/11 noite: a transcrita DURANTE a gravação, _ao_vivo\\fala.json; sem ela, o TANDERA: Whisper
large-v3-turbo na placa pelo porteiro; era no processador até 20/11) + janela da frente + link aberto no Chrome (endereço exato,
do histórico) + elemento debaixo do mouse (UI Automation, na pausa e no clique) + card do AppExterno + o que a pessoa copiou + o print NATIVO
do "aqui / isso / esse / ó / olha" (marcado pelo tempo da fala). No fim: pré-triagem (pedidos, bugs, ideias) e SUGESTÕES de
fechamento das perguntas abertas do quiz (fala literal; quem fecha é o Claude, depois de conferir).
--quadros: onde não houver print nativo perto do "aqui", tira o quadro do tela.mp4 (_quadros\\mmss.jpg, 1920 de largura).
--sem-refs: não baixa imagem de pin (só lista os links).
A transcrição fica em fala_transcricao.json (rodar de novo não retranscreve).
06/12 (0.1.40): a RAIZ de uma sessão do Premiere (a pasta com `_olho\\`) é RECUSADA sem gravar nada — o dossiê de lá é o
`_olho\\LEITURA.md`; refazer = rodar apontando pro `_olho`.
"""
import datetime, glob, json, os, re, subprocess, sys, tempfile, unicodedata, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import comum as olho  # noqa: E402  (porte pro Mac: só as peças sem windll; no Windows dá no mesmo)

# 05/12: o whisper-server (whisper.cpp) já no ar, se houver: KAKASHI_WHISPER_URL (vazio = nenhum). O rótulo fica no cache da
# transcrição (fala_transcricao.json → "fala"): «whisper-server <porta>».
WHISPER_URL = olho.config_local("KAKASHI_WHISPER_URL").rstrip("/")
WHISPER = (WHISPER_URL + "/inference") if WHISPER_URL else ""
WHISPER_ROTULO = "whisper-server " + (WHISPER_URL.rsplit(":", 1)[-1] if WHISPER_URL else "")
RASTRO_APP_EXTERNO = os.path.join(AQUI, "_sem_app_externo.jsonl")   # pacote da Fly: sem AppExterno
# 05/12: as perguntas abertas do quiz de um app externo opcional (KAKASHI_APP_EXTERNO_URL → <base>/pendencias; vazio = sem quiz)
_APP_EXTERNO = olho.config_local("KAKASHI_APP_EXTERNO_URL").rstrip("/")
PENDENCIAS = (_APP_EXTERNO + "/pendencias") if _APP_EXTERNO else ""
TRECHO = 15
APONTA = re.compile(r"\b(aqui|isso|esse|essa|este|esta|ó|olha)\b", re.I)


def mmss(t):
    t = max(0, t)
    return "%d:%02d" % (int(t) // 60, int(t) % 60)


# 06/12 (fecho da 0.1.40; achado do chat do EP 4 com a 0.1.37): a RAIZ de uma sessão do Premiere (CORRETOR\sessoes\<sessão>, a pasta
# que tem `_olho\`) não é uma sessão do PC — o sessao.json e o eventos.jsonl de lá são do painel do CORRETOR. Rodado ali, o resumo
# gravava na raiz um LEITURA.md de PC VAZIO e um fala_transcricao.json que o conferir_prompt.py lê ANTES das falas do `_olho` (passava
# na frente do dossiê de verdade). Agora recusa ANTES de gravar qualquer coisa (o LEITURA e o cache da fala); o dossiê da sessão do
# Premiere é o `_olho\LEITURA.md`, que o olho escreve no concluir.
class SessaoDoPremiere(Exception):
    """a pasta é a RAIZ de uma sessão do Premiere: nada é gravado nela"""


def recusa_premiere(pasta):
    """o texto da recusa se `pasta` é a raiz de uma sessão do Premiere (tem a subpasta `_olho`); senão None"""
    o = os.path.join(os.path.abspath(pasta), "_olho")
    if not os.path.isdir(o):
        return None
    return ("sessão do Premiere: o dossiê é `_olho\\LEITURA.md` (%s). Nada foi gravado na raiz. Se o dossiê ficou PARCIAL (o ao vivo "
            "caiu), refazer apontando pro _olho: resumo_pc.py \"%s\" --quadros" % (os.path.join(o, "LEITURA.md"), o))


def sessao_premiere_da_troca(meta):
    """a sessão do Premiere (CORRETOR) que começou na troca: a de "inicio" mais perto do pedido da troca (até 30 s depois)"""
    t = meta.get("troca_pedida_epoch") or meta.get("troca_epoch")
    base = os.path.join(AQUI, "premiere", "sessoes")   # pacote da Fly: o servidor do painel mora em premiere\
    melhor = None
    for sj in glob.glob(os.path.join(glob.escape(base), "20*", "sessao.json")):
        try:
            ini = json.load(open(sj, encoding="utf-8")).get("inicio")
        except (OSError, ValueError):
            continue
        if t and ini and -5 <= ini - t <= 30 and (melhor is None or abs(ini - t) < melhor[0]):
            melhor = (abs(ini - t), os.path.basename(os.path.dirname(sj)))
    return "`%s`" % melhor[1] if melhor else "(não achei a pasta em premiere\\sessoes: procurar a que começou na mesma hora)"


def modo_da_sessao(pasta):
    """3.0 (12/11): o MODO.json que a barra grava quando ele escolhe RÁPIDO ou PROFUNDO (no olho do Premiere, fica na pasta de cima)"""
    for p in (pasta, os.path.dirname(pasta.rstrip("\\/"))):
        try:
            return json.load(open(os.path.join(p, "MODO.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()


# ------------------------------------------------------------------ fala
# 01/11/2026 (Tandera único): a fala vem do TANDERA (a peça «fala»: Whisper large-v3-turbo, só os trechos com som, filtro de laço). 20/11 noite:
# NA PLACA pelo motor quente/porteiro (era no processador: 27 min gravados = ~11 min só transcrevendo); e quando a gravação teve o AO VIVO,
# nem transcreve: lê o _ao_vivo\fala.json (fala_ao_vivo). O whisper-server (KAKASHI_WHISPER_URL) fica de reserva se o Tandera falhar OU voltar vazio com som. A transcrição guardada vale só se foi
# feita com a versão atual da peça (reaproveitar = só o que já foi feito com o mais novo).
# pacote da Fly (02/11): o motor da transcrição sai do config.json → "transcricao": "ardi" (padrão: quem transcreve é o Claude, pela ARDI,
# e grava com o importar_transcricao.py) | "tandera" (a peça «fala» do Tandera no processador; "local" = o nome antigo, vale o mesmo) |
# "whisper-server" (um whisper-server já no ar: o endereço vem do .env → KAKASHI_WHISPER_URL; um número no lugar do nome = o jeito
# antigo, a porta em 127.0.0.1). Aqui não há reserva: o Tandera falhou = PARA e diz por quê (nunca um motor velho ou paralelo).
TANDERA = None      # a pasta do Tandera: config.json → "tandera", a variável KAKASHI_TANDERA, ou a pasta tandera\ ao lado do Kakashi


def _whisper_na_porta(porta):
    global WHISPER, WHISPER_ROTULO
    if not WHISPER_URL:
        WHISPER, WHISPER_ROTULO = "http://127.0.0.1:%s/inference" % porta, "whisper-server " + porta


def motor_transcricao():
    try:
        c = json.load(open(os.path.join(AQUI, "config.json"), encoding="utf-8"))
    except (OSError, ValueError):
        c = {}
    m = str(c.get("transcricao") or "ardi")
    if m.isdigit():
        _whisper_na_porta(m); m = "whisper-server"
    return ("tandera" if m == "local" else m), c


def pasta_tandera():
    global TANDERA
    if TANDERA is None:
        c = motor_transcricao()[1]
        for p in (c.get("tandera"), os.environ.get("KAKASHI_TANDERA"), os.path.join(os.path.dirname(AQUI), "tandera")):
            if p and os.path.isfile(os.path.join(p, "tandera", "manifesto.py")):
                TANDERA = os.path.abspath(p)
                break
        else:
            raise RuntimeError("não achei o Tandera: escreva a pasta dele no config.json → \"tandera\" (ou ponha a pasta tandera\\ ao lado do Kakashi)")
    return TANDERA


def versao_fala():
    sys.path.insert(0, pasta_tandera())
    import tandera
    return "tandera fala " + tandera.PECAS["fala"]["versao"]


def quem_transcreve():
    """o que fica escrito no cache (fala_transcricao.json → "fala"): a transcrição guardada só vale se foi feita pelo mesmo motor e, no
    Tandera, pela versão ATUAL da peça «fala» (reaproveitar só o que foi feito com o mais novo)"""
    m = motor_transcricao()[0]
    return versao_fala() if m == "tandera" else (WHISPER_ROTULO if m == "whisper-server" else "ARDI view_file")


INVENTADAS = r"((Tchau|tchau)[,.!]?\s*)+|Obrigad[oa][.!]?|.*Amara\.org.*|.*Legenda.*Zanotto.*"   # o que o Whisper inventa em silêncio


def transcrever(wav, dur):
    """pacote da Fly: pelo motor do config.json (ver motor_transcricao). O Tandera falhou = PARA e diz por quê (sem reserva)"""
    motor = motor_transcricao()[0]
    if motor == "whisper-server":
        if not WHISPER:
            raise SystemExit('"transcricao": "whisper-server" precisa do endereço: no .env da pasta do Kakashi, KAKASHI_WHISPER_URL=http://127.0.0.1:<porta>')
        return transcrever_whisper_server(wav, dur), WHISPER_ROTULO
    if motor != "tandera":
        # "ardi": quem transcreve é o Claude, pela ARDI (upload_file + view_file), e grava com importar_transcricao.py
        raise SystemExit("PRECISA TRANSCREVER PELA ARDI: suba o fala.wav (upload_file), leia com view_file e rode\n"
                         "  python importar_transcricao.py <pasta da sessao> <texto do view_file.txt>\n"
                         "depois rode este resumo de novo. (Sem ARDI: config.json → \"transcricao\": \"tandera\".)")
    quem = versao_fala()
    import tandera
    try:
        r = tandera.transcrever(wav, idioma="pt", dispositivo="cpu")
    except FileNotFoundError:
        # o Tandera sem o ambiente próprio (TANDERA_PY): a MESMA peça «fala» roda neste Python (precisa do faster-whisper aqui)
        try:
            from tandera.pecas import fala
            r = fala.transcrever(wav, "pt", "cpu")
        except ImportError as e:
            raise SystemExit("o Tandera não tem o ambiente próprio e este Python não tem o que a peça «fala» precisa (%s): "
                             "pip install faster-whisper neste Python, ou aponte TANDERA_PY pro Python do Tandera" % e)
    segs = [[s["ini"], s["fim"], s["txt"]] for s in r["segmentos"] if not re.fullmatch(INVENTADAS, s["txt"].strip())]
    if not segs and not r.get("sem_som"):
        # 01/11: o Tandera voltou VAZIO num arquivo COM fala; a causa foi consertada na peça (fala 2026-11-01c)
        raise SystemExit("o Tandera voltou VAZIO num arquivo com som (%s): mande esta sessão pra quem mantém o Tandera (é defeito do motor)" % wav)
    return segs, quem


def transcrever_whisper_server(wav, dur):
    segs = []
    tmp = os.path.join(tempfile.gettempdir(), "kakashi_pedaco_%d.wav" % os.getpid())
    t = 0.0
    while t < dur:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-t", "25", "-i", wav, "-ac", "1", "-ar", "16000", tmp], check=False)
        bnd = "----k"
        corpo = (("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.wav\"\r\nContent-Type: audio/wav\r\n\r\n" % bnd).encode()
                 + open(tmp, "rb").read()
                 + ("\r\n--%s\r\nContent-Disposition: form-data; name=\"response_format\"\r\n\r\nverbose_json\r\n--%s\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\npt\r\n--%s--\r\n" % (bnd, bnd, bnd)).encode())
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(WHISPER, data=corpo, headers={"Content-Type": "multipart/form-data; boundary=" + bnd}), timeout=120))
            for s in r.get("segments", []):
                tx = s["text"].strip()
                if tx and not re.fullmatch(r"(Tchau\.?|Obrigad[oa]\.?|.*Amara\.org.*)", tx):
                    segs.append([round(t + s["start"], 2), round(t + s.get("end", s["start"] + 2), 2), tx])
        except Exception as e:
            segs.append([t, t, "[whisper falhou: %s]" % e])
        t += 25
    try:
        os.remove(tmp)
    except OSError:
        pass
    return segs


def fala_ao_vivo(pasta):
    """20/11 noite: a fala transcrita DURANTE a gravação (modo_resumo.py --ao-vivo → _ao_vivo\\fala.json): vale se cobre a gravação
    inteira e é do fala.wav de agora (mesmo tamanho e hora). → [(ini, fim, txt)] no relógio do fala.wav, ou None (= transcreve aqui)"""
    wav = os.path.join(pasta, "fala.wav")
    try:
        c = json.load(open(os.path.join(pasta, "_ao_vivo", "fala.json"), encoding="utf-8"))
        if c.get("completa") and c.get("marca") == [os.path.getsize(wav), int(os.path.getmtime(wav))]:
            return [(float(a), float(b), tx) for a, b, tx in c["segmentos"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def fala_da_sessao(pasta, desloc):
    """[(inicio, fim, texto)] no relógio da sessão. Cache em fala_transcricao.json (refaz se o fala.wav mudou)."""
    recusa = recusa_premiere(pasta)     # 06/12: o cache da fala nunca nasce na raiz de uma sessão do Premiere
    if recusa:
        raise SessaoDoPremiere(recusa)
    wav = os.path.join(pasta, "fala.wav")
    if not os.path.isfile(wav):
        return []
    cache = os.path.join(pasta, "fala_transcricao.json")
    marca = [os.path.getsize(wav), int(os.path.getmtime(wav))]
    viva = fala_ao_vivo(pasta)          # 20/11 noite: já transcrita durante a gravação = não transcreve de novo
    if viva is not None:
        return [(a + desloc, b + desloc, tx, False) for a, b, tx in viva]
    try:
        quem = quem_transcreve()
    except Exception:
        quem = "?"
    try:
        c = json.load(open(cache, encoding="utf-8"))
        # pacote da Fly: a transcrição trazida da ARDI (importar_transcricao.py) vale sempre; a do Tandera, só se feita com a versão atual
        if c.get("marca") == marca and (c.get("fala") == quem or c.get("fonte") == "ARDI view_file"):
            segs = c["segmentos"]
        else:
            raise ValueError
    except (OSError, ValueError, KeyError):
        segs, quem = transcrever(wav, olho.duracao(wav))
        json.dump({"marca": marca, "fala": quem, "segmentos": segs}, open(cache, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    # 4º campo: o pedaço começa num corte de 25 s (só ali o whisper-server parte palavra no meio: 'pequ' / 'ena'); o Tandera ouve o
    # arquivo inteiro de uma vez, sem esse corte
    pedacos = quem == WHISPER_ROTULO
    return [(a + desloc, b + desloc, tx, pedacos and (a % 25) < 0.6) for a, b, tx in segs]


def frases(fala):
    """junta os pedaços do Whisper em frases; cada frase com o tempo do 1º pedaço"""
    out, atual, t_ini = [], "", None
    for a, b, tx, corte in fala:
        if tx.startswith("[whisper"):
            continue
        if t_ini is None:
            t_ini = a
        cola = corte and re.match(r"^[a-zà-ú]", tx) and re.search(r"[a-zà-ú]$", atual)
        atual = (atual + ("" if cola else " ") + tx).strip()
        partes = re.split(r"(?<=[.?!])\s+", atual)
        for p in partes[:-1]:
            out.append((t_ini, p.strip())); t_ini = a
        atual = partes[-1]
        if re.search(r"[.?!]$", atual):
            out.append((t_ini, atual.strip())); atual, t_ini = "", None
    if atual.strip():
        out.append((t_ini or 0, atual.strip()))
    return [(t, f) for t, f in out if len(f) > 1]


def momentos_aqui(fala):
    """[(t estimado da palavra, palavra, frase)] — o tempo da palavra é proporcional à posição dela dentro do pedaço"""
    out = []
    for a, b, tx, _ in fala:
        for m in APONTA.finditer(tx):
            t = a + (max(b, a + 0.5) - a) * (m.start() / max(1, len(tx)))
            if out and t - out[-1][0] < 1.5:
                continue
            out.append((round(t, 2), m.group(0), tx))
    return out


FORTE = re.compile(r"^(aqui|ó|olha)$", re.I)


# ------------------------------------------------------------------ outras fontes
def rastro_app_externo(ini_epoch, fim_epoch, meta=None):
    """cliques no AppExterno que o próprio AppExterno já grava (app_externo-rastro.jsonl, hora UTC) — serve também pras sessões antigas.
    meta: o relógio da sessão (olho do Premiere = relógio do painel, sem pausas; olho.t_da_sessao)"""
    out = []
    try:
        with open(RASTRO_APP_EXTERNO, encoding="utf-8") as f:
            for l in f:
                try:
                    e = json.loads(l)
                    q = datetime.datetime.fromisoformat(e["em"].replace("Z", "+00:00")).timestamp()
                except Exception:
                    continue
                if ini_epoch <= q <= fim_epoch and e.get("id") and e.get("tipo") in ("clique", "passou", "selecionou"):
                    out.append({"tipo": "app_externo", "acao": e["tipo"], "id": e["id"], "k": e.get("k"), "titulo": e.get("titulo"),
                                "aba": e.get("aba"), "t": round(olho.t_da_sessao(q, meta) if meta else q - ini_epoch, 2),
                                "fonte": "rastro do AppExterno"})
    except OSError:
        pass
    return out


def pendencias_abertas():
    """só PERGUNTAS abertas do quiz (tarefa aberta não se 'responde' falando; e muitas nasceram da própria correção)"""
    if _PARCIAL[0]:                     # 20/11 noite: o LEITURA parcial (gravando) não pergunta nada
        return None
    try:
        return [i for i in json.load(urllib.request.urlopen(PENDENCIAS, timeout=5)).get("itens", [])
                if i.get("estado") == "aberta" and i.get("tipo") != "tarefa"]
    except Exception:
        return None


PARADAS = set(sem_acento("""a o e é de da do das dos que pra para por com sem um uma uns umas no na nos nas em ao aos à às se
seu sua seus suas meu minha eu você voce ele ela isso esse essa aqui ali lá la tá ta né ne tipo mano cara porque mais menos muito
muita como quando onde qual quais quem ser ter tem foi vai vou fazer faz fica ficar está esta estão estou já ja só so também tambem
mas ou então entao assim coisa coisas sei não nao sim pode pô po aí ai ó olha ver vê ve dar dá da aquele aquela isso tudo nada
cada porque gente ainda sobre entre depois antes outro outra algum alguma bem bom""").split())


def palavras(s):
    return {w for w in re.findall(r"[a-z0-9]{4,}", sem_acento(s)) if w not in PARADAS}


def sugerir_fechamentos(frs, abertas):
    """resposta falada que bate com pergunta aberta do quiz: palavras raras em comum numa janela de ~30 s de fala"""
    import math
    if not abertas:
        return []
    docs = {p["id"]: palavras(p.get("titulo", "") + " " + p.get("pergunta", "")) for p in abertas}
    df = {}
    for ws in docs.values():
        for w in ws:
            df[w] = df.get(w, 0) + 1
    n = len(docs)
    out = []
    for i, (t, f) in enumerate(frs):
        janela = [x for x in frs[i:i + 6] if x[0] - t <= 30]
        texto = " ".join(x[1] for x in janela)
        ws = palavras(texto)
        for p in abertas:
            comum = ws & docs[p["id"]]
            if len(comum) < 3:
                continue
            peso = sum(math.log(1 + n / df[w]) for w in comum)
            cobre = len(comum) / max(1, len(docs[p["id"]]))
            if peso >= 6 and cobre >= 0.2:
                out.append((peso, p, t, texto, sorted(comum)))
    melhores = {}
    for peso, p, t, texto, comum in sorted(out, key=lambda x: -x[0]):
        if p["id"] not in melhores:
            melhores[p["id"]] = (peso, p, t, texto, comum)
    return sorted(melhores.values(), key=lambda x: -x[0])[:10]


BUG = re.compile(r"\b(bug\w*|quebrad\w*|quebrou|zoad\w*|errad\w*|erro|n[aã]o (funciona|t[aá] funcionando|aparece|abre|carrega)|"
                 r"travou|travando|sumiu|cortad\w*|comid\w*|desalinhad\w*|feio|bizarro|estranho)\b", re.I)
PEDIDO = re.compile(r"\b(quero|queria|gostaria|tem que|tinha que|precisa|preciso|faça|coloca|colocar|bota|botar|tira|tirar|"
                    r"muda|mudar|troca|trocar|dá uma|repagina\w*|arruma|corrige|ajusta|cria|criar|adiciona|baixar|transcrever|"
                    r"analisar|separa)\b", re.I)
IDEIA = re.compile(r"\b(ideia|e se|talvez|poderia|seria (legal|bom|irado)|acho que|vale a pena|imagina|pensei|pensando|n[aã]o sei se)\b", re.I)


def triagem(frs):
    cats = {"Pedidos": [], "Bugs": [], "Ideias": []}
    for t, f in frs:
        if len(f) < 12:
            continue
        if BUG.search(f):
            cats["Bugs"].append((t, f))
        elif PEDIDO.search(f):
            cats["Pedidos"].append((t, f))
        elif IDEIA.search(f):
            cats["Ideias"].append((t, f))
    return cats


# ------------------------------------------------------------------ montar
def descrever_elemento(e):
    nome = e.get("nome") or ""
    txt = "«%s»" % nome[:80] if nome else "(sem nome)"
    txt += " (%s · %s)" % (e.get("controle") or "?", e.get("app") or "?")
    if e.get("dentro_de"):
        txt += " dentro de «%s»" % e["dentro_de"]["nome"][:60]
    if e.get("ret"):
        txt += " [%d,%d %dx%d]" % (e["ret"][0], e["ret"][1], e["ret"][2] - e["ret"][0], e["ret"][3] - e["ret"][1])
    return txt


def descrever_chrome(e):
    """04/11: o elemento da página que a extensão do Chrome leu no código (tag de abertura, texto, seletor, link, imagem e, em app
    local, componente + arquivo:linha). Ex.: `<h1 class="hero">` «FLY HUB» · `section.hero > h1` · código: React Hero ← App · src/Hero.tsx:42"""
    partes = ["`%s`" % e.get("html", "<%s>" % e.get("tag", "?"))]
    txt = e.get("texto") or e.get("rotulo")
    if txt:
        partes.append("«%s»" % txt[:120])
    elif e.get("texto_pai"):
        partes.append("(dentro de «%s»)" % e["texto_pai"][:80])
    if e.get("seletor"):
        partes.append("`%s`" % e["seletor"])
    if e.get("link"):
        partes.append("link %s" % e["link"])
    if e.get("imagem"):
        partes.append("imagem %s" % e["imagem"][:200])
    f = e.get("fonte") or {}
    if f.get("componentes") or f.get("arquivo"):
        partes.append("código: %s%s%s" % (f.get("framework", ""), (" " + " ← ".join(f["componentes"])) if f.get("componentes") else "",
                                           (" · %s" % f["arquivo"]) if f.get("arquivo") else ""))
    if f.get("marcas"):
        partes.append("marcas: " + ", ".join("%s=%s" % kv for kv in f["marcas"].items()))
    if e.get("iframe"):
        partes.append("(num iframe)")
    if e.get("senha"):
        partes.append("(campo de senha)")
    return " · ".join(partes)


def linha_evento(x, uia_por_clique):
    tp = x.get("tipo"); tt = mmss(x.get("t", 0))
    if tp == "janela":
        return "- %s janela: %s — %s" % (tt, x.get("app"), (x.get("titulo") or "")[:90])
    if tp in ("clique", "clique_direito"):
        u = next((ue for (ut, ux, uy), ue in uia_por_clique.items()
                  if abs(ut - x["t"]) <= 0.3 and ux == x.get("x") and uy == x.get("y")), None)
        alvo = descrever_elemento(u) if u else "%s — %s" % (x.get("app"), (x.get("titulo") or "")[:60])
        return "- %s %s em (%s, %s) · %s" % (tt, tp.replace("_", " "), x.get("x"), x.get("y"), alvo)
    if tp == "sob_mouse" and x.get("motivo") == "parou":
        return "- %s mouse parou em (%s, %s) · %s" % (tt, x.get("x"), x.get("y"), descrever_elemento(x))
    if tp == "app_externo":
        return "- %s card do AppExterno (%s): %s · %s%s" % (tt, x.get("acao"), x.get("id"), (x.get("titulo") or "")[:70],
                                                       " [%s]" % x["fonte"] if x.get("fonte") else "")
    if tp == "chrome":      # 04/11: o elemento da página pelo código (extensão chrome\)
        return "- %s Chrome (%s): %s" % (tt, (x.get("motivo") or "").replace("_", " "), descrever_chrome(x))
    if tp == "copiou":
        o = x.get("o_que")
        if o in ("texto", "link"):
            det = "«%s»" % x.get("texto", "")[:300].replace("\n", " ⏎ ")
        elif o == "arquivos":
            det = ", ".join(x.get("arquivos", [])[:5])
        else:
            det = x.get("arquivo", "") + (" (de %s)" % x["url_imagem"] if x.get("url_imagem") else "")
        return "- %s copiou %s: %s · %s%s" % (tt, o, det, x.get("app", ""), (" · de %s" % x["de"]) if x.get("de") else "")
    if tp == "print" and x.get("motivo") == "pagina":
        return "- %s print da página: %s" % (tt, x.get("perto"))
    # 3.0 (12/11): o DESENHO dele na tela (caneta, seta, caixa, laser) — é anotação dele, não parte do app: diz ONDE olhar
    if tp == "traco":
        f = x.get("ferramenta"); cor = "" if f == "laser" else " %s" % x.get("cor", "")
        alvo = descrever_elemento(x["alvo"]) if x.get("alvo") else "(sem elemento: ver o print)"
        oq = {"caneta": "riscou", "seta": "apontou com a seta", "caixa": "marcou com a caixa", "laser": "passou o laser",
              "linha": "traçou uma linha", "marca": "grifou com o marca-texto"}.get(f, f)
        cx = x.get("caixa") or [0, 0, 0, 0]
        return "- %s ✏️ DESENHO %d: %s%s → %s · ponta (%s, %s) · área [%d,%d %dx%d]%s" % (
            tt, x.get("n", 0), oq, cor, alvo, *(x.get("ponta") or ["?", "?"]), cx[0], cx[1], cx[2] - cx[0], cx[3] - cx[1],
            " · o Chrome descreve o elemento pelo código na linha «Chrome (traco)»" if x.get("pedido_chrome") else "")
    if tp == "traco_desfeito":
        return "- %s ✏️ desfez o desenho %s (ele ainda aparece no vídeo e no print de antes: ignorar)" % (tt, x.get("n"))
    if tp == "tracos_limpos":
        return "- %s ✏️ limpou os desenhos (%s)" % (tt, x.get("quantos"))
    if tp == "print" and x.get("motivo") == "traco":
        return "- %s print do desenho: %s (inteiro: %s)" % (tt, x.get("perto"), x.get("arquivo"))
    return None


def _quadro_um(args):
    ts, video, saida = args
    if os.path.isfile(saida):           # 20/11 noite: o dossiê é reescrito quando chegam os links — o quadro do mesmo segundo já está lá
        return
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(ts), "-i", video, "-frames:v", "1",
                    "-vf", "scale='min(1920,iw)':-2",       # a tela do painel do Premiere é 4K: quadro em 1920 igual ao do PC
                    saida], check=False, creationflags=0x08000000 if sys.platform == "win32" else 0)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a or a[0] == "ultima":
        ps = sorted(glob.glob(os.path.join(AQUI, "sessoes", "*_pc")))
        if not ps:
            sys.exit("nenhuma sessão")
        pasta = ps[-1]
    else:
        pasta = a[0]
    try:
        print(gerar(pasta, com_quadros="--quadros" in sys.argv, sem_refs="--sem-refs" in sys.argv))
    except SessaoDoPremiere as e:       # 06/12: raiz de sessão do Premiere = recusa, sai 1, nada gravado
        sys.exit(str(e))


_PARCIAL = [False]


def gerar(pasta, com_quadros=False, sem_refs=False, parcial=False, fala_viva=None, apagados=()):
    """o LEITURA.md da sessão (o DOSSIÊ). 20/11 noite: o modo_resumo.py --ao-vivo chama isto DURANTE a gravação (parcial=True: a fala
    até agora em fala_viva, sem histórico do Chrome, sem quadros, sem o quiz — barato) e no fim (completo, com a fala ao vivo já no
    _ao_vivo\\fala.json). Pela linha de comando (o /kakashi) é o mesmo de sempre."""
    recusa = recusa_premiere(pasta)     # 06/12: raiz de sessão do Premiere = nada gravado (o dossiê é o _olho\LEITURA.md)
    if recusa:
        raise SessaoDoPremiere(recusa)
    _PARCIAL[0] = bool(parcial)
    meta = json.load(open(os.path.join(pasta, "sessao.json"), encoding="utf-8"))
    ini = meta.get("inicio_epoch") or 0
    dur = meta.get("duracao_s") or 0
    rep = meta.get("replay_s") or 0
    juntos = meta.get("replay_juntado") or []
    desloc_fala = rep if (rep and "fala" not in juntos) else 0        # replay que não juntou: o fala.wav começa no atalho
    desloc_tela = rep if (rep and "tela" not in juntos) else 0
    # 04/11 (queda de luz no meio de uma correção): o disco deixou uma linha de zeros no eventos.jsonl e a leitura inteira parava
    # aí. Linha quebrada agora é pulada e contada, nunca derruba a leitura.
    evs, quebradas = [], 0
    for l in open(os.path.join(pasta, "eventos.jsonl"), encoding="utf-8", errors="replace"):
        if not l.strip("\x00 \r\n\t"):
            continue
        try:
            evs.append(json.loads(l))
        except ValueError:
            quebradas += 1
    if quebradas and sys.stderr is not None:
        print("aviso: %d linha(s) quebrada(s) no eventos.jsonl (queda de energia?) foram puladas" % quebradas, file=sys.stderr)
    if apagados:                        # parcial (gravando): o que caiu num pedaço apagado já sai (no fim o Kakashi tira de vez)
        evs = [e for e in evs if e.get("pedaco") not in apagados]
    if not parcial and not any(e.get("tipo") == "app_externo" for e in evs):
        evs += rastro_app_externo(ini, olho.fim_da_sessao(meta), meta)
    evs.sort(key=lambda e: e.get("t", 0))
    # links do Chrome
    try:
        links = json.load(open(os.path.join(pasta, "links.json"), encoding="utf-8"))["links"]
    except (OSError, ValueError, KeyError):
        if parcial:                     # gravando: o histórico ainda não fechou — os links entram no fim
            links = []
        else:
            try:
                links = olho.links_da_sessao(pasta, meta, baixar=not sem_refs)
            except Exception as e:
                links = []; print("links do Chrome: %s" % e)
    fala = [(a, b, tx, False) for a, b, tx in fala_viva] if fala_viva is not None else fala_da_sessao(pasta, desloc_fala)
    viva = fala_viva is not None or fala_ao_vivo(pasta) is not None
    if rep:     # 02/11 (nada antes nem depois da sessão): o replay de sessão antiga fica de fora da leitura
        fala = [x for x in fala if x[0] >= rep]
        evs = [x for x in evs if x.get("t", 0) >= rep]
        links = [x for x in links if x.get("t", 0) >= rep]
    frs = frases(fala)
    prints = [e for e in evs if e.get("tipo") == "print"]
    aqui = momentos_aqui(fala)

    # print do "aqui": o nativo mais perto (de 1 s antes a 2 s depois; senão ±3 s). Sem nativo → quadro do vídeo (--quadros),
    # no máximo 3 por trecho, 1 a cada 3 s, "aqui/ó/olha" antes de "isso/esse"
    aponta = []
    for ta, palavra, tx in aqui:
        cand = [p for p in prints if -1.0 <= p["t"] - ta <= 2.0] or [p for p in prints if abs(p["t"] - ta) <= 3.0]
        aponta.append((ta, palavra, min(cand, key=lambda p: abs(p["t"] - ta)) if cand else None))
    quadros = []
    for t_tr in range(0, int(max(dur, 1)) + TRECHO, TRECHO):
        cands = sorted([x for x in aponta if x[2] is None and t_tr <= x[0] < t_tr + TRECHO], key=lambda x: (not FORTE.match(x[1]), x[0]))
        pegos = []
        for c in cands:
            if len(pegos) < 3 and all(abs(c[0] - p[0]) >= 3 for p in pegos):
                pegos.append(c)
        quadros += [int(c[0]) for c in pegos]
    quadros = sorted(set(quadros))
    if com_quadros and os.path.isfile(os.path.join(pasta, "tela.mp4")):
        os.makedirs(os.path.join(pasta, "_quadros"), exist_ok=True)
        # 20/11 noite: 4 ffmpeg de cada vez (era um por um: 60 quadros de uma gravação longa levavam ~15 s no fim)
        from concurrent.futures import ThreadPoolExecutor
        pedidos = [(tt - desloc_tela, os.path.join(pasta, "tela.mp4"), os.path.join(pasta, "_quadros", "%02d%02d.jpg" % (tt // 60, tt % 60)))
                   for tt in quadros[:60] if tt - desloc_tela >= 0]
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(_quadro_um, pedidos))

    j0 = meta.get("janela_inicial") or {}
    n_cop = sum(1 for e in evs if e.get("tipo") == "copiou")
    n_des = sum(1 for e in evs if e.get("tipo") == "traco")
    modo = modo_da_sessao(pasta)
    # 06/12 (0.1.40): sem modo, o topo cita o comando que GRAVA o modo decidido com o motivo (o «modo automático» de 14/11, que a kk0
    # do plugin usa; RÁPIDO é o padrão desde 02/12). No olho do Premiere o MODO.json mora na pasta de cima (é ela que o
    # kakashi_lidas.py lê e lista no «novas»): o comando já sai com a pasta certa.
    pasta_modo = os.path.dirname(os.path.abspath(pasta)) if meta.get("olho_premiere") else os.path.abspath(pasta)
    linhas = ["# Correção KAKASHI (PC) · %s" % meta.get("inicio_local", ""), "",
              ("**MODO: %s** (ele escolheu na barra ao concluir, %s)" % (modo["modo"].upper().replace("RAPIDO", "RÁPIDO"), modo.get("escolhido_em", "")[11:16])
               if modo else "**MODO: não escolhido** (a barra não gravou; RÁPIDO é o padrão desde 02/12 — gravar o modo decidido, com o "
                            "motivo: `kakashi_lidas.py modo \"%s\" rapido|profundo --auto \"<motivo>\"`)" % pasta_modo),
              "duração %s · microfone: %s · janela no atalho: %s — %s" % (mmss(dur), meta.get("microfone"), j0.get("app"), j0.get("titulo")),
              "arquivos: fala.wav (voz) · pc.wav (som do PC) · tela.mp4 (5 q/s, 1920) · eventos.jsonl (inclui o caminho do mouse) · "
              "_prints\\ (nativos, *_perto = recorte 800x500) · _copias\\ · _refs\\ · links.json",
              "contagem: %d prints nativos · %d elementos sob o mouse · %d elementos do Chrome (código) · %d links · %d cópias · %d cards do AppExterno · %d desenhos" % (
                  len(prints), sum(1 for e in evs if e.get("tipo") == "sob_mouse"), sum(1 for e in evs if e.get("tipo") == "chrome"),
                  len(links), n_cop,
                  sum(1 for e in evs if e.get("tipo") == "app_externo"), n_des)]
    if n_des:
        linhas.append("DESENHOS (✏️): são anotações DELE por cima da tela, não parte do app — dizem ONDE olhar; o que está errado vem da fala "
                      "e do que aparece embaixo. Desenho desfeito ainda aparece no vídeo/print: ignorar.")
    if rep:
        linhas.append("REPLAY IGNORADO: 0:00–%s eram os %d s ANTES do atalho (buffer, desligado em 02/11) e ficam fora desta leitura; "
                      "a correção começa em %s." % (mmss(rep), rep, mmss(rep)))
    if meta.get("olho_premiere"):                    # 23/10: o olho do PC dentro da sessão do Premiere (kakashi.pyw OlhoPremiere)
        linhas.append("**OLHO DO PREMIERE** da sessão `%s`: mesmo relógio do painel (pausas e pedaços apagados tirados). O que ele fez na "
                      "timeline está no resumo.md da sessão (a pasta de cima); aqui é o resto da tela: janela, mouse, elemento sob o mouse, "
                      "prints, cópias, links. Ler os dois juntos pelo minuto." % meta.get("sessao_premiere", "?"))
    if meta.get("continua_em") == "premiere":        # 23/10: troca sozinha PC → Premiere (kakashi.pyw _vigiar_troca)
        linhas.append("**CONTINUA NO PREMIERE em %s** (ele entrou no Premiere e o Kakashi trocou sozinho): esta é só a 1ª parte; a correção "
                      "segue na sessão do Premiere %s — LER AS DUAS, nessa ordem." % (mmss(meta.get("troca_s") or dur), sessao_premiere_da_troca(meta)))
    if meta.get("erros"):
        linhas.append("erros: " + " · ".join(meta["erros"]))
    linhas.append("")

    uia_por_clique = {}
    for e in evs:
        if e.get("tipo") == "sob_mouse" and e.get("motivo") == "clique":
            uia_por_clique[(round(e["t"], 1), e.get("x"), e.get("y"))] = e

    t = 0.0
    fim_tl = max([dur, 1] + [e.get("t", 0) for e in evs[-1:]])
    while t < fim_tl:
        f = [x for x in fala if t <= x[0] < t + TRECHO]
        e = [x for x in evs if t <= x.get("t", 0) < t + TRECHO and x.get("tipo") not in ("mouse", "parou")]
        ln = [x for x in links if t <= x.get("t", 0) < t + TRECHO]
        ap = [x for x in aponta if t <= x[0] < t + TRECHO]
        if f or e or ln:
            marca = " (replay, antes do atalho)" if rep and t + TRECHO <= rep else (" (atalho em %s)" % mmss(rep) if rep and t < rep else "")
            linhas.append("## [%s–%s]%s" % (mmss(t), mmss(t + TRECHO), marca))
            for x in f:
                linhas.append("> %s" % x[2])
            itens = []          # (t, linha) — links e eventos em ordem de tempo
            for x in ln:
                ref = (" · imagem: %s" % x["ref"]) if x.get("ref") else (" · (%s: vale o print da página)" % x["ref_erro"] if x.get("ref_erro") else "")
                itens.append((x["t"], "- %s link: %s — %s%s" % (mmss(x["t"]), (x.get("titulo") or "")[:70], x["url"], ref)))
            for x in e:
                s = linha_evento(x, uia_por_clique)
                if s:
                    itens.append((x.get("t", 0), s))
            linhas += [s for _, s in sorted(itens, key=lambda i: i[0])]
            # o "aqui": um print nativo por linha (com as palavras que caem nele); sem nativo, uma linha só pro trecho
            nat = {}
            for ta, palavra, p in ap:
                if p:
                    nat.setdefault(p["perto"], (p, []))[1].append("«%s» %s" % (palavra, mmss(ta)))
            for perto, (p, ditos) in nat.items():
                linhas.append("- %s → print nativo %s (inteiro: %s)" % (", ".join(ditos), perto, p["arquivo"]))
            sem = [x for x in ap if not x[2]]
            if sem:
                qs = [q for q in quadros if t <= q < t + TRECHO]
                linhas.append("- %s → sem print nativo perto; %s" % (
                    ", ".join("«%s» %s" % (x[1], mmss(x[0])) for x in sem),
                    ("quadros do vídeo (1920): " + ", ".join("_quadros\\%02d%02d.jpg" % (q // 60, q % 60) for q in qs))
                    if com_quadros else "rodar com --quadros pro quadro do vídeo"))
            linhas.append("")
        t += TRECHO

    # triagem
    linhas += ["---", "", "# Triagem (pré-triagem por palavra — o Claude confere com a fala acima)", ""]
    for cat, itens in triagem(frs).items():
        linhas.append("## %s" % cat)
        linhas += ["- [%s] «%s»" % (mmss(t), f) for t, f in itens] or ["- (nada)"]
        linhas.append("")
    abertas = pendencias_abertas() if PENDENCIAS else None   # pacote da Fly: o quiz do app externo opcional; desligado = a seção não sai
    if abertas is None:
        pass
    else:
        linhas.append("## Respostas → perguntas abertas do quiz (SUGESTÃO; não fechar sozinho, o Claude confere e fecha)")
        sug = sugerir_fechamentos(frs, abertas)
        for peso, p, tt, texto, comum in sug:
            linhas.append("- `%s` «%s» ← [%s] «%s» (em comum: %s)" % (p["id"], p.get("titulo", ""), mmss(tt), texto[:400], ", ".join(comum[:8])))
        if not sug:
            linhas.append("- (nenhuma fala bateu com as %d perguntas abertas)" % len(abertas))
    linhas.append("")
    if parcial:                         # gravando: o quiz entra só no completo (não pergunta nada a ninguém a cada trecho)
        linhas = linhas[:next((i for i, l in enumerate(linhas) if l.startswith("## Respostas → perguntas abertas")), len(linhas))]
    # 20/11 noite: o DOSSIÊ — diz no topo se é o parcial (gravando) ou o completo feito com a fala de durante a gravação
    if parcial:
        linhas.insert(1, "**⏺ DOSSIÊ PARCIAL — GRAVANDO (fala até %s).** O LEITURA completo sai sozinho uns segundos depois do concluir; "
                         "se este aviso ainda estiver aqui com a gravação concluída, rodar `resumo_pc.py <pasta> --quadros`." %
                      mmss(max([x[1] for x in fala] or [0])))
    elif viva:
        linhas.insert(1, "**DOSSIÊ PRONTO (ao vivo):** a fala foi transcrita DURANTE a gravação (trechos de 30–40 s cortados no silêncio, "
                         "pelo motor quente do Tandera na placa) e este LEITURA saiu sozinho no concluir. Faltou algo = abrir o bruto "
                         "(fala.wav, tela.mp4) daquele minuto.")
    elif fala:
        # 06/12 (chat do EP 4): o ao vivo caiu e o dossiê foi refeito AQUI, transcrevendo o arquivo inteiro depois do concluir. É o
        # dossiê completo (o que a skill kk-abrir manda fazer quando fica PARCIAL); sem esta linha o portão da kk0 do plugin, que só
        # aceita «DOSSIÊ PRONTO» no topo, recusava o dossiê completo e só aceitava o parcial que o ao vivo deixou.
        linhas.insert(1, "**DOSSIÊ PRONTO (transcrito no fim):** o ao vivo não fechou; a fala foi transcrita do arquivo inteiro depois do "
                         "concluir. Faltou algo = abrir o bruto (fala.wav, tela.mp4) daquele minuto.")
    destino = os.path.join(pasta, "LEITURA.md")
    with open(destino + ".tmp", "w", encoding="utf-8") as f:       # inteiro ou nada: quem lê no meio nunca pega meio arquivo
        f.write("\n".join(linhas))
    os.replace(destino + ".tmp", destino)
    return destino


if __name__ == "__main__":
    main()
