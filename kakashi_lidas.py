# -*- coding: utf-8 -*-
"""REGISTRO DOS KAKASHI JÁ LIDOS — vale pra TODOS os chats (24/10: uma correção já usada num chat não pode ser lida de novo em outro).
Cada correção lida ganha um LIDA.json DENTRO da própria pasta da sessão (quem leu, quando, em que chat, o que virou). Um chat novo NUNCA
lê uma sessão marcada. Também conta como lida (outro chat já trabalhou nela, mesmo sem a marca): LEITURA-CLAUDE.md na pasta ou em
_transcricao\\, ou o nome da pasta no lidas.json da skill /kakashi.

  python kakashi_lidas.py novas                  → as correções AINDA NÃO LIDAS (PC, Premiere e AppExterno), da mais nova pra mais velha
  python kakashi_lidas.py marcar <pasta> --chat <id do chat> [--nota "o que virou"]   → marca como lida (LIDA.json + lidas.json)
  python kakashi_lidas.py quem <pasta>           → quem leu essa sessão
  python kakashi_lidas.py faltando               → sessões de hoje sem a análise que o modo delas pede
  python kakashi_lidas.py modo <pasta> rapido|profundo|resumo [--auto "<motivo>"]   → grava o MODO.json (quando o modo foi dito no chat
                                                 ou decidido pela gravação, com o motivo, e a barra não gravou)
TRAVA 06/11: marcar com nota final só passa com LEITURA-CLAUDE.md + SABOTADOR.md na pasta; «--nota lendo» reserva sem exigir.
TRAVA 11/11: gravações a partir de 11/11 19h também precisam do PROMPT.md (passo 4a: a fala reescrita como prompt antes de executar).
KAKASHI 3.0 (12/11: o sabotador só na correção pesada; quem grava escolhe rápido ou profundo): o MODO.json que a barra grava muda o que é cobrado:
  RÁPIDO   → PROMPT.md + COBERTURA.md «RESULTADO: OK» mais nova que o PROMPT (conferir_prompt.py: nenhuma fala ficou sem dono)
  PROFUNDO → LEITURA-CLAUDE.md + PROMPT.md + SABOTADOR.md (o de sempre)
  RESUMO   → (15/11) o RESUMO.md que o próprio Kakashi montou e colou no chat (modo_resumo.py): ele conta como lida
  sem modo → o de antes (sessões antigas)
"""
import datetime, json, os, sys

AQUI = os.path.dirname(os.path.abspath(__file__))   # pacote da Fly: tudo relativo à pasta do Kakashi

BASES = [("PC", os.path.join(AQUI, "sessoes")), ("Premiere", os.path.join(AQUI, "premiere", "sessoes"))]
LIDAS = os.path.join(AQUI, "lidas.json")


def lidas_skill():
    try:
        return json.dumps(json.load(open(LIDAS, encoding="utf-8")), ensure_ascii=False)
    except Exception:
        return ""


def info(p):
    s = {}
    try:
        s = json.load(open(os.path.join(p, "sessao.json"), encoding="utf-8"))
    except Exception:
        pass
    return s


def ja_lida(p, texto_lidas):
    nome = os.path.basename(p.rstrip("\\/"))
    if os.path.isfile(os.path.join(p, "LIDA.json")):
        try:
            return "LIDA.json: " + json.load(open(os.path.join(p, "LIDA.json"), encoding="utf-8")).get("chat", "?")
        except Exception:
            return "LIDA.json"
    if modo(p) == "resumo" and os.path.isfile(os.path.join(p, "RESUMO.md")):
        return "RESUMO colado no chat pelo Kakashi (RESUMO.md)"     # 15/11: o resumo já foi entregue a um chat
    for arq in ("LEITURA-CLAUDE.md", "PROMPT.md"):          # 3.0: no RÁPIDO não tem LEITURA-CLAUDE; o PROMPT.md também diz «já leu»
        for c in (os.path.join(p, arq), os.path.join(p, "_transcricao", arq)):
            if os.path.isfile(c):
                return "outro chat já leu (%s)" % arq
    # 08/12: o laço acima usava «nome» e apagava o nome da pasta; aí «PROMPT.md» escrito numa nota do lidas.json
    # fazia TODA sessão nova parecer lida (7 sumiram do «novas»). Não reaproveitar «nome» aqui.
    if nome and nome in texto_lidas:
        return "lidas.json da skill"
    return ""


def novas():
    t = lidas_skill(); out = []
    for tipo, base in BASES:
        if not os.path.isdir(base):
            continue
        for n in os.listdir(base):
            p = os.path.join(base, n)
            if not os.path.isdir(p) or n.startswith("_"):
                continue
            s = info(p)
            if s.get("descartada"):
                continue
            if ja_lida(p, t):
                continue
            out.append((os.path.getmtime(p), tipo, p, s.get("duracao_s") or s.get("partes", [{}])[0].get("dur") if s.get("partes") else s.get("duracao_s"),
                        s.get("continua_em")))
    out.sort(reverse=True)
    if not out:
        print("nenhuma correção nova (todas já lidas)")
    for m, tipo, p, dur, cont in out:
        md = modo(p)
        # 06/12 (0.1.40): sem modo, a linha cita o comando que GRAVA o modo decidido com o motivo (RÁPIDO é o padrão desde 02/12)
        print("%s · %-8s · %s · %s · %s%s" % (datetime.datetime.fromtimestamp(m).strftime("%d/%m %H:%M"), tipo, os.path.basename(p),
                                             ("%.0f s" % dur) if isinstance(dur, (int, float)) else "?",
                                             ("MODO " + md.upper()) if md else
                                             "SEM MODO (RÁPIDO é o padrão desde 02/12; gravar o modo decidido, com o motivo: "
                                             "kakashi_lidas.py modo \"%s\" rapido|profundo --auto \"<motivo>\")" % p,
                                             (" · CONTINUA NO " + cont.upper()) if cont else ""))


def modo(p):
    """3.0 (12/11): "rapido" | "profundo" | "resumo" (15/11) | None — o MODO.json que a barra do Kakashi grava na escolha ao concluir"""
    try:
        m = json.load(open(os.path.join(p, "MODO.json"), encoding="utf-8")).get("modo")
        return m if m in ("rapido", "profundo", "resumo") else None
    except Exception:
        return None


def gravar_modo(p, md, motivo=None):
    """motivo = 14/11: o modo AUTOMÁTICO (sem marca na barra, o Claude decide pela gravação e diz por quê)"""
    md = {"rápido": "rapido", "rapido": "rapido", "profundo": "profundo", "resumo": "resumo"}.get(md.strip().lower())
    if not md or not os.path.isdir(p):
        sys.exit("uso: kakashi_lidas.py modo <pasta> rapido|profundo|resumo [--auto \"<motivo>\"]")
    d = {"modo": md, "escolhido_em": datetime.datetime.now().replace(microsecond=0).isoformat(), "quem": "chat", "pastas": [p]}
    if motivo:
        d.update(escolhido="automático", motivo=motivo)
    json.dump(d, open(os.path.join(p, "MODO.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("modo gravado:", md, "em", p)


def cobertura_ok(p):
    """RÁPIDO: a COBERTURA.md do conferir_prompt.py diz OK e é mais nova que o PROMPT.md (conferiu o PROMPT final)"""
    for base in (p, os.path.join(p, "_transcricao")):
        c, pr = os.path.join(base, "COBERTURA.md"), os.path.join(base, "PROMPT.md")
        if os.path.isfile(c) and os.path.isfile(pr):
            try:
                ok = "RESULTADO: OK" in open(c, encoding="utf-8").read(400)
            except OSError:
                ok = False
            return ok and os.path.getmtime(c) >= os.path.getmtime(pr)
    return False


# 11/11 (a fala reescrita como um prompt mais eficiente antes de executar): o PROMPT.md (passo 4a da skill)
# é cobrado só das gravações a partir daqui — as anteriores já foram lidas sem ele (a de 18:24 estava sendo lida por outro chat).
PROMPT_DESDE = "2026-11-11_19"


def exigidos(p):
    md = modo(p)
    if md == "rapido":
        return ("PROMPT.md", "COBERTURA.md")
    if md == "profundo":
        return ("LEITURA-CLAUDE.md", "PROMPT.md", "SABOTADOR.md")
    if md == "resumo":
        return ("RESUMO.md",)
    nome = os.path.basename(p.rstrip("\\/"))
    return ("LEITURA-CLAUDE.md", "PROMPT.md", "SABOTADOR.md") if nome[:13] >= PROMPT_DESDE else ("LEITURA-CLAUDE.md", "SABOTADOR.md")


def tem(p, nome):
    return any(os.path.isfile(c) for c in (os.path.join(p, nome), os.path.join(p, "_transcricao", nome)))


def marcar(p, chat, nota):
    # TRAVA (06/11: ler sem analisar antes deixa passar pedido): nas 11 correções de 06/11 a leitura foi da transcrição direto pro código. Agora só dá pra marcar como LIDA
    # (nota final) com a LEITURA-CLAUDE.md (passo 4 da skill) e a SABOTADOR.md (passo 4c: o que o sabotador achou e o que eu corrigi)
    # na pasta. «lendo» (reservar a sessão pra outro chat não pegar) continua livre.
    if nota.strip().lower() != "lendo":
        falta = [n for n in exigidos(p) if not tem(p, n)]
        if modo(p) == "rapido" and "COBERTURA.md" not in falta and not cobertura_ok(p):
            falta.append("COBERTURA.md com «RESULTADO: OK» depois do PROMPT final")
        if falta:
            print("NÃO MARCADA (modo %s): falta %s em %s" % ((modo(p) or "antigo").upper(), " e ".join(falta), p))
            if "LEITURA-CLAUDE.md" in falta:
                print("  Passo 4: escrever a LEITURA-CLAUDE.md (pedidos com fala literal [mm:ss], erros meus, o que fica, dúvidas).")
            if "PROMPT.md" in falta:
                print("  Passo 4a: reescrever a correção em PROMPT.md pelo PROMPT-MOLDE.md da skill (transcrição consertada, pronto quando).")
            if any(f.startswith("COBERTURA") for f in falta):
                print("  RÁPIDO: rodar o conferir_prompt.py na pasta; fala sem dono = pôr no PROMPT (tarefa ou «Fora») e rodar de novo.")
            if "SABOTADOR.md" in falta:
                print("  Passo 4c: rodar o sabotador (agente separado) e gravar SABOTADOR.md com os achados e o que mudou na leitura.")
            sys.exit(1)
    d = {"lida_em": datetime.datetime.now().replace(microsecond=0).isoformat(), "chat": chat, "nota": nota}
    json.dump(d, open(os.path.join(p, "LIDA.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    try:
        L = json.load(open(LIDAS, encoding="utf-8"))
        item = "%s (%s; chat %s): %s" % (os.path.basename(p), d["lida_em"], chat[:8], nota)
        if isinstance(L, list):
            L.append(item)
        elif isinstance(L, dict):
            alvo = next((k for k in ("lidas", "sessoes") if isinstance(L.get(k), list)), None)
            if alvo:
                L[alvo].append(item)
            else:
                L[os.path.basename(p)] = item
        json.dump(L, open(LIDAS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception as e:
        print("lidas.json não atualizado:", e)
    print("marcada:", p)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a or a[0] == "novas":
        novas()
    elif a[0] == "marcar":
        chat = a[a.index("--chat") + 1] if "--chat" in a else "?"
        nota = a[a.index("--nota") + 1] if "--nota" in a else ""
        marcar(a[1], chat, nota)
    elif a[0] == "faltando":
        hoje = datetime.date.today().isoformat()
        for tipo, base in BASES:
            if not os.path.isdir(base):
                continue
            for n in sorted(os.listdir(base)):
                p = os.path.join(base, n)
                if os.path.isdir(p) and n.startswith(hoje) and not n.startswith("_"):
                    f = [x for x in exigidos(p) if not tem(p, x)]
                    if f:
                        print("%-8s %s · falta %s" % (tipo, n, ", ".join(f)))
    elif a[0] == "quem":
        print(ja_lida(a[1], lidas_skill()) or "ninguém leu ainda")
    elif a[0] == "modo" and len(a) >= 3:
        gravar_modo(a[1], a[2], a[a.index("--auto") + 1] if "--auto" in a and a.index("--auto") + 1 < len(a) else None)


if __name__ == "__main__":
    main()
