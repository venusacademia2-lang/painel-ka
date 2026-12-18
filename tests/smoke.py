"""Teste de arranque do painel (sem rede, sem Firebase).
Uso:  pip install playwright && playwright install chromium
      python tests/smoke.py
Sai com código 1 se algo falhar. Corre antes de publicar no GitHub."""
import sys, pathlib
from playwright.sync_api import sync_playwright

RAIZ = pathlib.Path(__file__).resolve().parent.parent
OFFLINE = lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort()
falhas = []

def check(nome, cond, extra=""):
    print(("OK   " if cond else "FALHA"), nome, extra)
    if not cond: falhas.append(nome)

def pagina(b, ficheiro, query=""):
    pg = b.new_page(viewport={"width": 390, "height": 900}); erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.route("**/*", OFFLINE)
    pg.goto(f"file://{RAIZ/ficheiro}{query}"); pg.wait_for_timeout(1200)
    return pg, erros

with sync_playwright() as p:
    b = p.chromium.launch()

    # 1) painel arranca sem erros de JavaScript
    pg, erros = pagina(b, "index.html")
    check("index.html arranca sem erros JS", not erros, str(erros[:2]))

    # 2) comprovativo: renderiza e imprime numa página só
    pg.evaluate('''()=>{data.formandos=[{cod:"KA-1",nome:"Maria Teste Silva",tel:"923000000",curso:"Excel",turma:"T1"}];
      data.turmas=[{cod:"T1",curso:"Excel"}];document.getElementById("views").innerHTML=vComprovativo();}''')
    check("comprovativo renderiza", pg.evaluate('!!document.getElementById("compdoc")'))
    pg.evaluate('_printClone("compdoc")'); pg.pdf(path="/tmp/smoke_comp.pdf", prefer_css_page_size=True)
    try:
        import pypdf; n = len(pypdf.PdfReader("/tmp/smoke_comp.pdf").pages); check("comprovativo PDF com 1 página", n == 1, f"({n})")
    except ImportError: print("AVISO pypdf em falta: salta a contagem de páginas")

    # 3) fotos dos comprovativos saem do estado
    r = pg.evaluate('''async()=>{var st={};_imgNode=function(k){return {set:function(v){st[k]=v;return Promise.resolve();}}};
      data.pagamentos=[{cod:"KA-1",prestacoes:[{valor:1,comprovativoImg:"data:image/jpeg;base64,"+"A".repeat(500)}]}];
      await _moverImagens();var x=data.pagamentos[0].prestacoes[0];
      return {ref:!!x.comprovativoRef,semImg:!x.comprovativoImg,guardadas:Object.keys(st).length}}''')
    check("fotos movidas para nó próprio", r["ref"] and r["semImg"] and r["guardadas"] == 1)

    # 4) gravação: recusa >10 MB, grava normal, distingue erro de permissão
    r = pg.evaluate('''async()=>{var sets=0;_fbRef={set:function(){sets++;return Promise.resolve();}};
      data.x="a".repeat(10500000);persistFB();await new Promise(r=>setTimeout(r,900));var a=sets;
      data.x="a";persistFB();await new Promise(r=>setTimeout(r,900));var b=sets;
      _fbRef={set:function(){return Promise.reject({code:"PERMISSION_DENIED"});}};persistFB();await new Promise(r=>setTimeout(r,900));
      return {grande:a,normal:b,msg:document.getElementById("gravIndic").textContent}}''')
    check("não tenta gravar acima de 10 MB", r["grande"] == 0)
    check("grava dados normais", r["normal"] == 1)
    check("erro de permissão tem mensagem própria", "permissão" in r["msg"], r["msg"])

    # 5) contabilistas: normal tem as duas opções; ?tipo=empresas só corporativa, sem a conta pessoal
    pg, erros = pagina(b, "contabilistas.html")
    check("contabilistas.html normal: tipo Individual + 2 opções", pg.evaluate('tipoSel()') == "Individual" and pg.evaluate('document.querySelectorAll(".tipo input").length') == 2)
    pg, erros = pagina(b, "contabilistas.html", "?tipo=empresas")
    check("?tipo=empresas: só corporativa", pg.evaluate('tipoSel()') == "Corporativa")
    check("?tipo=empresas: sem a conta pessoal", not pg.evaluate('document.documentElement.innerText.includes("Ventura Camilo Augusto")'))
    b.close()

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
sys.exit(1 if falhas else 0)
