# -*- coding: utf-8 -*-
"""MODO CAPTURA do Kakashi (12/11/2026) — o lugar do Lightshot.

O que ele substitui: o Lightshot. O Page Down abre o modo; nele dá pra escolher uma parte da tela, desenhar e juntar tudo o que for
copiado enquanto o modo está ligado (texto, link, imagem, o áudio ou o arquivo baixado); o Page Down de novo desliga e cola tudo de
uma vez, já anexado na conversa. Decisões de 12/11: a tecla é o
PAGE DOWN SOZINHO (sabendo que ele deixa de rolar página enquanto o Kakashi está aberto); o print rápido SÓ COPIA a imagem (nada sobe
pra internet: o link do Lightshot é público); no fim COLA OS ARQUIVOS de uma vez (anexo) + os links/textos.

Peças:
- Recorte: a tela congela (print do monitor), escurece, a pessoa arrasta a área; dentro dela desenha (caneta, marca-texto, linha, seta,
  quadrado, 4 cores, desfazer) e Enter / Ctrl+C / o ✓ copia a imagem (desenho liso, por cima do print intacto). Esc / botão direito
  = sai sem print.
- Coleta (enquanto o modo está ligado): o que a pessoa copia (texto, link, imagem, arquivos; senha nunca), o que chega na pasta Downloads
  (o áudio do WhatsApp baixado, o arquivo salvo) e, no fim, as páginas abertas no Chrome nesse intervalo.
- Fim: cola os ARQUIVOS (prints, imagens copiadas, arquivos, downloads) como anexo e depois os LINKS e TEXTOS como texto. Tudo fica
  também na pasta da captura (sessoes\\_capturas\\<data>) com um CAPTURA.md.
"""
import ctypes, ctypes.wintypes as wt, datetime, json, os, re, threading, time

from PIL import Image, ImageDraw, ImageGrab

import olho
import tema
visual = tema.modulo()     # 14/11: o mesmo visual da barra (8 bits por padrão)

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.GlobalAlloc.restype = ctypes.c_void_p; _k32.GlobalAlloc.argtypes = (wt.UINT, ctypes.c_size_t)
_k32.GlobalLock.restype = ctypes.c_void_p; _k32.GlobalLock.argtypes = (ctypes.c_void_p,)
_k32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
_u32.OpenClipboard.argtypes = (wt.HWND,)
_u32.SetClipboardData.restype = ctypes.c_void_p; _u32.SetClipboardData.argtypes = (wt.UINT, ctypes.c_void_p)
_u32.GetClipboardSequenceNumber.restype = wt.DWORD
_u32.RegisterClipboardFormatW.restype = wt.UINT
CF_UNICODETEXT, CF_DIB, CF_HDROP = 13, 8, 15
CF_PNG = _u32.RegisterClipboardFormatW("PNG")
CORES = (("vermelho", "#ff3b5c"), ("amarelo", "#ffd60a"), ("verde", "#30d158"), ("azul", "#0a84ff"))
FERRS = (("caneta", "Caneta"), ("marca", "Marca-texto"), ("linha", "Linha"), ("seta", "Seta"), ("caixa", "Quadrado"))
_proprias = set()                        # números de sequência da área de transferência que EU pus (a coleta ignora)


# ------------------------------------------------------------------ área de transferência
def _por(formatos):
    """põe na área de transferência [(formato, bytes)] de uma vez"""
    for _ in range(40):
        if _u32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        _u32.EmptyClipboard()
        for fmt, dados in formatos:
            h = _k32.GlobalAlloc(0x0002, len(dados))
            p = _k32.GlobalLock(h)
            ctypes.memmove(p, dados, len(dados))
            _k32.GlobalUnlock(h)
            _u32.SetClipboardData(fmt, h)
        return True
    finally:
        _u32.CloseClipboard()
        _proprias.add(int(_u32.GetClipboardSequenceNumber()))


def copiar_imagem(im):
    import io
    rgb = im.convert("RGB")
    b = io.BytesIO(); rgb.save(b, "BMP"); dib = b.getvalue()[14:]
    p = io.BytesIO(); im.save(p, "PNG")
    return _por([(CF_DIB, dib), (CF_PNG, p.getvalue())])


def copiar_arquivos(caminhos):
    """CF_HDROP: o Ctrl+V cola os arquivos (anexo), igual copiar no Explorador"""
    lista = ("\0".join(os.path.abspath(c) for c in caminhos) + "\0\0").encode("utf-16-le")
    cab = ctypes.c_uint32(20).value.to_bytes(4, "little") + (0).to_bytes(4, "little") * 2 + (0).to_bytes(4, "little") + (1).to_bytes(4, "little")
    return _por([(CF_HDROP, cab + lista)])


def copiar_texto(txt):
    return _por([(CF_UNICODETEXT, (txt + "\0").encode("utf-16-le"))])


def colar(espera=0.12):
    time.sleep(espera)
    _u32.keybd_event(0x11, 0, 0, 0); _u32.keybd_event(0x56, 0, 0, 0)
    _u32.keybd_event(0x56, 0, 2, 0); _u32.keybd_event(0x11, 0, 2, 0)


# ------------------------------------------------------------------ a coleta
def pasta_downloads():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as k:
            return winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
    except OSError:
        return os.path.join(os.path.expanduser("~"), "Downloads")


class Captura:
    """o modo ligado: junta o que ele copia e o que chega no Downloads; os prints do recorte entram por adicionar_print"""

    def __init__(self, base, log=print):
        self.log = log
        self.t0 = time.time()
        self.pasta = os.path.join(base, datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S") + "_captura")
        os.makedirs(self.pasta, exist_ok=True)
        self.itens = []                   # {"tipo": print|imagem|arquivo|download|link|texto, "valor": caminho ou texto, "t"}
        self.parar = threading.Event()
        self.trava = threading.Lock()
        threading.Thread(target=self._area, daemon=True).start()
        threading.Thread(target=self._downloads, daemon=True).start()
        self.log("captura: ligada (%s)" % os.path.basename(self.pasta))

    def _add(self, tipo, valor):
        with self.trava:
            if any(i["tipo"] == tipo and i["valor"] == valor for i in self.itens):
                return
            self.itens.append({"tipo": tipo, "valor": valor, "t": round(time.time() - self.t0, 1)})
        self.log("captura: + %s %s" % (tipo, str(valor)[:80]))

    def n(self):
        return len(self.itens)

    def _salvar(self, im, nome):
        arq = os.path.join(self.pasta, "%02d_%s.png" % (len(self.itens) + 1, nome))
        im.save(arq)
        return arq

    def adicionar_print(self, im):
        self._add("print", self._salvar(im, "print"))

    def _area(self):
        seq = int(_u32.GetClipboardSequenceNumber())
        while not self.parar.wait(0.3):
            s = int(_u32.GetClipboardSequenceNumber())
            if s == seq:
                continue
            seq = s
            if s in _proprias:
                continue
            time.sleep(0.15)
            try:
                a = olho.ler_area()
                if not a or a.get("protegido"):
                    continue                  # gerenciador de senha marcou: nem lê
                if a["imagem"]:
                    im = ImageGrab.grabclipboard()
                    if isinstance(im, Image.Image):
                        self._add("imagem", self._salvar(im, "imagem"))
                elif a["arquivos"]:
                    lst = ImageGrab.grabclipboard()
                    for c in (lst or []) if isinstance(lst, list) else []:
                        if os.path.exists(str(c)):
                            self._add("arquivo", str(c))
                elif (a.get("texto") or "").strip():
                    t = a["texto"].strip()
                    self._add("link" if re.fullmatch(r"(https?://|www\.)\S+", t) else "texto", t)
            except Exception as e:
                self.log("captura/área: %r" % e)

    def _downloads(self):
        pasta = pasta_downloads()
        try:
            vistos = {n: os.path.getsize(os.path.join(pasta, n)) for n in os.listdir(pasta)}
        except OSError:
            return
        espera = {}
        while not self.parar.wait(1.0):
            try:
                atuais = os.listdir(pasta)
            except OSError:
                continue
            for n in atuais:
                if n in vistos or n.lower().endswith((".crdownload", ".tmp", ".part", ".partial", ".download")) or n.startswith("~"):
                    continue
                p = os.path.join(pasta, n)
                try:
                    tam = os.path.getsize(p)
                except OSError:
                    continue
                if espera.get(n) == tam and tam > 0:          # o tamanho parou: o download terminou
                    vistos[n] = tam; espera.pop(n, None)
                    self._add("download", p)
                else:
                    espera[n] = tam

    def concluir(self):
        """para a coleta, junta as páginas do Chrome do intervalo e escreve o CAPTURA.md; devolve (arquivos, texto)"""
        self.parar.set()
        fim = time.time()
        paginas = []
        try:
            for l in olho.historico_chrome(self.t0, fim):
                if l.get("url") and not any(p["url"] == l["url"] for p in paginas):
                    paginas.append(l)
        except Exception as e:
            self.log("captura/links: %r" % e)
        arquivos = [i["valor"] for i in self.itens if i["tipo"] in ("print", "imagem", "arquivo", "download")]
        links = [i["valor"] for i in self.itens if i["tipo"] == "link"]
        textos = [i["valor"] for i in self.itens if i["tipo"] == "texto"]
        linhas = []
        for u in links:
            linhas.append(u)
        extra = [p for p in paginas if p["url"] not in links][:15]
        if extra:
            linhas += ["", "Páginas que abri:"] + ["- %s — %s" % ((p.get("titulo") or "").strip()[:70], p["url"]) for p in extra]
        if textos:
            linhas += [""] + ["«%s»" % t[:1500] for t in textos]
        texto = "\n".join(linhas).strip()
        md = ["# CAPTURA · %s (%d s)" % (datetime.datetime.fromtimestamp(self.t0).strftime("%d/%m %H:%M"), int(fim - self.t0)), ""]
        md += ["- [%s] %s: %s" % (i["t"], i["tipo"], i["valor"]) for i in self.itens]
        md += ["", "## Páginas abertas no Chrome"] + ["- %s — %s" % ((p.get("titulo") or "")[:70], p["url"]) for p in paginas]
        open(os.path.join(self.pasta, "CAPTURA.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
        json.dump({"inicio_epoch": self.t0, "fim_epoch": fim, "itens": self.itens, "paginas": paginas},
                  open(os.path.join(self.pasta, "captura.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        self.log("captura: desligada · %d arquivos, %d links, %d textos, %d páginas" % (len(arquivos), len(links), len(textos), len(paginas)))
        return arquivos, texto


# ------------------------------------------------------------------ o recorte (Tk)
class Recorte:
    """a tela congelada: arrasta a área, desenha dentro, Enter/Ctrl+C/✓ copia. Esc/botão direito sai sem print.
    pronto(im ou None) é chamado no fim (no thread do Tk)."""

    def __init__(self, tk, root, pronto, escala=1.0):
        self.tk, self.pronto, self.F = tk, pronto, escala
        x, y = _u32_cursor()
        self.mon = olho.monitor_de(x, y)
        l, t, r, b = self.mon
        self.tela = ImageGrab.grab(bbox=(l, t, r, b), all_screens=True).convert("RGBA")
        from PIL import ImageEnhance, ImageTk
        self.ImageTk = ImageTk
        escura = ImageEnhance.Brightness(self.tela.convert("RGB")).enhance(0.45)
        self.win = tk.Toplevel(root); self.win.overrideredirect(True); self.win.attributes("-topmost", True)
        self.win.geometry("%dx%d+%d+%d" % (r - l, b - t, l, t))
        self.cv = tk.Canvas(self.win, width=r - l, height=b - t, highlightthickness=0, bd=0, cursor="crosshair")
        self.cv.pack()
        self._fundo = ImageTk.PhotoImage(escura, master=self.win)
        self.cv.create_image(0, 0, image=self._fundo, anchor="nw")
        self.caixa = None; self.ini = None; self.ferr = "caneta"; self.cor = 0
        self.tracos = []; self.atual = None; self.barra = []; self.hover = None
        self.redim = None; self._cursor = "crosshair"
        self.cv.create_text((r - l) // 2, int(40 * self.F), text="Arraste a área · Esc sai", fill="#FFFFFF",
                            font=("Segoe UI", int(13 * self.F)), tags="dica")
        for ev, f in (("<ButtonPress-1>", self._apertou), ("<B1-Motion>", self._arrastou), ("<ButtonRelease-1>", self._soltou),
                      ("<Button-3>", lambda e: self.fechar(None)), ("<Motion>", self._mexeu)):
            self.cv.bind(ev, f)
        for k in ("<Escape>",):
            self.win.bind(k, lambda e: self.fechar(None))
        for k in ("<Return>", "<Control-c>", "<Control-C>"):
            self.win.bind(k, lambda e: self.copiar())
        self.win.bind("<Control-z>", lambda e: self.desfazer())
        for k in ("<Control-s>", "<Control-S>"):
            self.win.bind(k, lambda e: self.salvar())
        self.win.focus_force()

    # coordenadas: tudo no canvas (0,0 = canto do monitor)
    # 15/11 (redimensionar a área de novo, igual no Lightshot): um clique
    # na borda da área pra ajustar e o recorte apagou a área E os desenhos e começou outra. Agora a borda e as 8 alças (cantos e meio
    # dos lados) pegam o arrasto e mudam o tamanho; os desenhos ficam onde estão (coordenadas da tela). Longe da borda, fora da área,
    # continua começando outra.
    def _borda(self, x, y):
        if self.caixa is None:
            return None
        x0, y0, x1, y1 = self.caixa
        # por FORA da borda pega ~10 px; por dentro só 3 px (ou em cima da alça), pra não roubar o traço que ele começa perto
        # da borda (sabotador 15/11: as caixas dele começam 15–18 px pra dentro)
        T, D, A = max(8, int(10 * self.F)), 3, max(5, int(7 * self.F))
        if not (x0 - T <= x <= x1 + T and y0 - T <= y <= y1 + T):
            return None
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        na_alca = any(abs(x - hx) <= A and abs(y - hy) <= A for hx in (x0, mx, x1) for hy in (y0, my, y1) if (hx, hy) != (mx, my))
        if not na_alca and x0 + D < x < x1 - D and y0 + D < y < y1 - D:
            return None
        lado = ""
        if y0 - T <= y <= y0 + (A if na_alca else D):
            lado += "n"
        elif y1 - (A if na_alca else D) <= y <= y1 + T:
            lado += "s"
        if x0 - T <= x <= x0 + (A if na_alca else D):
            lado += "w"
        elif x1 - (A if na_alca else D) <= x <= x1 + T:
            lado += "e"
        return lado or None

    _CURSOR = {"n": "sb_v_double_arrow", "s": "sb_v_double_arrow", "w": "sb_h_double_arrow", "e": "sb_h_double_arrow",
               "nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw", "sw": "size_ne_sw"}

    def _redimensionar(self, x, y):
        lado, (x0, y0, x1, y1) = self.redim
        W, H = self.win.winfo_width(), self.win.winfo_height()
        x, y = min(max(x, 0), W), min(max(y, 0), H)
        if "w" in lado:
            x0 = x
        if "e" in lado:
            x1 = x
        if "n" in lado:
            y0 = y
        if "s" in lado:
            y1 = y
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        if x1 - x0 >= 6 and y1 - y0 >= 6:
            self._mostrar_area(x0, y0, x1, y1)

    def _apertou(self, e):
        z = self._zona(e.x, e.y)
        if z is not None:
            return self._clique(z)
        lado = self._borda(e.x, e.y)
        if lado:
            self.redim = (lado, self.caixa)
            self.cv.delete("barra"); self.barra = []
            return
        if self.caixa is None:
            self.ini = (e.x, e.y)
            return
        x0, y0, x1, y1 = self.caixa
        if x0 <= e.x <= x1 and y0 <= e.y <= y1:                 # dentro da área: desenha
            self.atual = {"ferr": self.ferr, "cor": self.cor, "pts": [(e.x, e.y)], "itens": []}
        else:                                                    # fora: começa outra área
            self.caixa = None; self.tracos = []; self.cv.delete("area", "traco", "barra"); self.ini = (e.x, e.y)

    def _arrastou(self, e):
        if self.redim is not None:
            return self._redimensionar(e.x, e.y)
        if self.ini is not None:
            x0, y0 = self.ini
            self._mostrar_area(min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y))
        elif self.atual is not None:
            x0, y0, x1, y1 = self.caixa
            p = (min(max(e.x, x0), x1), min(max(e.y, y0), y1))
            pts = self.atual["pts"]
            if self.atual["ferr"] in ("caneta", "marca"):
                pts.append(p)
            elif len(pts) == 1:
                pts.append(p)
            else:
                pts[-1] = p
            self._desenhar_traco(self.atual)

    def _soltou(self, e):
        if self.redim is not None:
            self._redimensionar(e.x, e.y)
            self.redim = None
            return self._barra()
        if self.ini is not None:
            x0, y0 = self.ini; self.ini = None
            if abs(e.x - x0) < 6 or abs(e.y - y0) < 6:
                return
            self._mostrar_area(min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y))
            self._barra()
        elif self.atual is not None:
            tr, self.atual = self.atual, None
            if len(tr["pts"]) >= 2:
                self.tracos.append(tr)
            else:
                for i in tr["itens"]:
                    self.cv.delete(i)

    def _mexeu(self, e):
        z = self._zona(e.x, e.y)
        lado = None if z is not None else self._borda(e.x, e.y)
        cur = self._CURSOR.get(lado, "crosshair")
        if cur != self._cursor:
            self._cursor = cur
            self.cv.configure(cursor=cur)
        if z != self.hover:
            self.hover = z
            if self.caixa:
                self._barra()

    def _mostrar_area(self, x0, y0, x1, y1):
        self.caixa = (x0, y0, x1, y1)
        self.cv.delete("area", "dica")
        crop = self.tela.crop((x0, y0, x1, y1))
        self._img_area = self.ImageTk.PhotoImage(crop, master=self.win)
        self.cv.create_image(x0, y0, image=self._img_area, anchor="nw", tags="area")
        self.cv.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 + 1, outline="#FFFFFF", width=1, tags="area")
        self.cv.create_text(x0, y0 - 8, text="%d × %d" % (x1 - x0, y1 - y0), fill="#FFFFFF", anchor="sw",
                            font=("Segoe UI", int(10 * self.F)), tags="area")
        # as 8 alças do Lightshot (cantos e meio dos lados): mostram que dá pra puxar
        a = max(3, int(4 * self.F))
        for hx in (x0, (x0 + x1) / 2, x1):
            for hy in (y0, (y0 + y1) / 2, y1):
                if hx == (x0 + x1) / 2 and hy == (y0 + y1) / 2:
                    continue
                self.cv.create_rectangle(hx - a, hy - a, hx + a, hy + a, fill="#FFFFFF", outline="#000000", width=1, tags="area")
        self.cv.tag_raise("traco")
        self.cv.tag_raise("barra")

    def _desenhar_traco(self, tr):
        for i in tr["itens"]:
            self.cv.delete(i)
        c = CORES[tr["cor"]][1]; w = max(2, int(3.5 * self.F))
        xy = [v for p in tr["pts"] for v in p]
        if len(xy) < 4:
            return
        f = tr["ferr"]
        if f == "caneta":
            tr["itens"] = [self.cv.create_line(*xy, fill=c, width=w, capstyle="round", joinstyle="round", smooth=True, tags="traco")]
        elif f == "marca":
            tr["itens"] = [self.cv.create_line(*xy, fill=c, width=int(18 * self.F), capstyle="butt", joinstyle="round",
                                               stipple="gray50", tags="traco")]
        elif f == "linha":
            tr["itens"] = [self.cv.create_line(*xy[:2], *xy[-2:], fill=c, width=w, capstyle="round", tags="traco")]
        elif f == "seta":
            tr["itens"] = [self.cv.create_line(*xy[:2], *xy[-2:], fill=c, width=w, capstyle="round", arrow="last",
                                               arrowshape=(int(15 * self.F), int(17 * self.F), int(6 * self.F)), tags="traco")]
        elif f == "caixa":
            x0, y0, x1, y1 = xy[0], xy[1], xy[-2], xy[-1]
            tr["itens"] = [self.cv.create_rectangle(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), outline=c, width=w, tags="traco")]

    def desfazer(self):
        if self.tracos:
            for i in self.tracos.pop()["itens"]:
                self.cv.delete(i)

    # a barrinha de ferramentas embaixo da área (desenhada pelo visual.py: a mesma cara da barra)
    def _barra(self):
        x0, y0, x1, y1 = self.caixa
        e = {"ferr": self.ferr, "cor": self.cor, "hover": self.hover}
        im, zonas = visual.barra_recorte(e, self.F)
        W, H = im.size
        bx = max(4, min(x1 - W, self.win.winfo_width() - W - 4))
        by = y1 + 8 if y1 + 8 + H < self.win.winfo_height() else y0 - H - 8
        if by < 0:
            by = y1 - H - 8
        self._img_barra = self.ImageTk.PhotoImage(im, master=self.win)
        self.cv.delete("barra")
        self.cv.create_image(bx, by, image=self._img_barra, anchor="nw", tags="barra")
        self.barra = [(bx + a, by, bx + b, by + H, z) for a, b, z, _ in zonas]

    def _zona(self, x, y):
        return next((z for x0, y0, x1, y1, z in self.barra if x0 <= x < x1 and y0 <= y < y1), None)

    def _clique(self, z):
        if isinstance(z, tuple) and z[0] == "ferr":
            self.ferr = z[1]
        elif isinstance(z, tuple) and z[0] == "cor":
            self.cor = z[1]
        elif z == "desfazer":
            self.desfazer()
        elif z == "copiar":
            return self.copiar()
        elif z == "salvar":
            return self.salvar()
        elif z == "sair":
            return self.fechar(None)
        self._barra()

    # o print final: a área intacta + o desenho liso por cima
    def imagem(self):
        x0, y0, x1, y1 = self.caixa
        base = self.tela.crop((x0, y0, x1, y1))
        K = 4
        camada = Image.new("RGBA", (base.width * K, base.height * K), (0, 0, 0, 0))
        marca = Image.new("RGBA", camada.size, (0, 0, 0, 0))
        d, dm = ImageDraw.Draw(camada), ImageDraw.Draw(marca)
        w = max(2, int(3.5 * self.F)) * K
        for tr in self.tracos:
            c = visual.rgba(CORES[tr["cor"]][1])
            pts = [((x - x0) * K, (y - y0) * K) for x, y in tr["pts"]]
            f = tr["ferr"]
            if f == "caneta":
                d.line(pts, fill=c, width=w, joint="curve")
                for x, y in (pts[0], pts[-1]):
                    d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=c)
            elif f == "marca":
                dm.line(pts, fill=c[:3] + (255,), width=int(18 * self.F) * K, joint="curve")
            elif f in ("linha", "seta"):
                (ax, ay), (bx, by) = pts[0], pts[-1]
                d.line([(ax, ay), (bx, by)], fill=c, width=w)
                for x, y in ((ax, ay), (bx, by)):
                    d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=c)
                if f == "seta":
                    import math
                    ang = math.atan2(by - ay, bx - ax); L, A = 16 * self.F * K, 0.42
                    d.polygon([(bx, by), (bx - L * math.cos(ang - A), by - L * math.sin(ang - A)),
                               (bx - L * math.cos(ang + A), by - L * math.sin(ang + A))], fill=c)
            elif f == "caixa":
                (ax, ay), (bx, by) = pts[0], pts[-1]
                d.rounded_rectangle((min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)), radius=4 * K, outline=c, width=w)
        camada = camada.resize(base.size, Image.LANCZOS)
        marca = marca.resize(base.size, Image.LANCZOS)
        a = marca.getchannel("A").point(lambda v: int(v * 0.42)); marca.putalpha(a)
        out = base.copy(); out.alpha_composite(marca); out.alpha_composite(camada)
        return out

    def copiar(self):
        if self.caixa is None:
            return
        im = self.imagem()
        copiar_imagem(im)
        self.fechar(im)

    # 01/12/2026 (a opção de salvar o print, igual no Lightshot):
    # igual o Lightshot — Ctrl+S ou o disquete abre o «Salvar como» do Windows na última pasta usada, nome com data e hora, PNG
    # sem perda (o recorte na resolução da tela, sem reduzir). Também copia, pra não perder o costume do Ctrl+V. Cancelou = volta
    # pro recorte com o desenho intacto.
    def salvar(self):
        if self.caixa is None:
            return
        im = self.imagem()
        cfg, arq_cfg = {}, os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
        try:
            with open(arq_cfg, encoding="utf-8") as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            pass
        pasta = cfg.get("print_pasta_salvar") or ""
        if not os.path.isdir(pasta):
            pasta = os.path.join(os.path.expanduser("~"), "Desktop")
        nome = datetime.datetime.now().strftime("print_%Y-%m-%d_%H%M%S.png")
        from tkinter import filedialog
        self.win.attributes("-topmost", False)
        arq = filedialog.asksaveasfilename(parent=self.win, title="Salvar print", initialdir=pasta, initialfile=nome,
                                           defaultextension=".png",
                                           filetypes=(("PNG (sem perda)", "*.png"), ("JPG", "*.jpg"), ("Todos", "*.*")))
        self.win.attributes("-topmost", True)
        if not arq:
            self.win.focus_force()
            return
        if arq.lower().endswith((".jpg", ".jpeg")):
            im.convert("RGB").save(arq, quality=100, subsampling=0)
        else:
            im.save(arq)
        try:                                     # lembra a pasta (só essa chave; o resto do config fica como está)
            with open(arq_cfg, encoding="utf-8") as f:
                cfg = json.load(f)
            cfg["print_pasta_salvar"] = os.path.dirname(arq)
            with open(arq_cfg, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=1)
        except (OSError, ValueError):
            pass
        copiar_imagem(im)
        self.fechar(im)

    def fechar(self, im):
        try:
            self.win.destroy()
        except Exception:
            pass
        self.pronto(im)


def _u32_cursor():
    pt = wt.POINT(); _u32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y
