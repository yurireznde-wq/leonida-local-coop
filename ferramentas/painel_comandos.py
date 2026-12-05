"""Painel no celular: lista numerada dos comandos do P2; o usuario manda um por um e marca o que viu.

Roda NO PC (nao fala com o PS5). Cada toque em "Mandar" cria logs/PEDIDO_COMANDO.json, o mesmo
arquivo que a sessao do instalador (instalar_modulo_p2.py --executar, v6) ja atende e valida de
novo. O resultado do PS5 volta por logs/RESULTADO_COMANDO.json. As marcacoes do usuario
("fez algo" + o que viu, "nada", "mandar de novo") ficam em logs/painel_anotacoes.json; e ali que
o Claude/Codex le o que foi validado (relato do usuario, nao teste automatico).

Seguranca: so escuta na rede de casa, com uma senha aleatoria no endereco; so aceita comandos de
catalogo_comandos.lista_painel() (clone sempre no 1o argumento), um pedido por vez.
Uso:  py ferramentas/painel_comandos.py   (e abrir no celular o endereco mostrado)
"""
import argparse
import datetime
import http.server
import json
import os
import secrets
import socket
import threading

import catalogo_comandos as cc

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(PASTA, "logs")
ARQUIVO_PEDIDO = os.path.join(LOGS, "PEDIDO_COMANDO.json")
ARQUIVO_RESULTADO = os.path.join(LOGS, "RESULTADO_COMANDO.json")
ARQUIVO_ANOTACOES = os.path.join(LOGS, "painel_anotacoes.json")
ARQUIVO_ENVIOS = os.path.join(LOGS, "painel_envios.txt")
PORTA = 8765
ESTADOS = {"fez", "nada", "repetir"}

# o que ja se sabe (relato do usuario em 04/12/2026, ver VALIDADO.md)
CONHECIDOS = {
    "0x6D19D80": "agachou",
    "0x6D1ACF0": "levantou",
    "0x6D1F820": "saiu andando a toa",
    "0x6D1C920": "correu pra um lado",
    "0x6D1D8D0": "andou pro outro lado",
    "0x6D19BA0": "olhou pro P1",
    "0x6D219A0": "correu na direcao do P1",
    "0x6D2EDA0": "virou pro P1",
}

_trava = threading.Lock()


def descrever_args(args):
    nomes = {"clone": "clone", "p1": "P1", "carro_p1": "carro P1", "carro_clone": "carro clone"}
    partes = []
    for a in args[1:]:
        t = a["t"]
        if t in nomes:
            partes.append(nomes[t])
        elif t == "vec_rel":
            partes.append("ponto ao lado")
        elif t == "i":
            partes.append(str(a["v"]))
        elif t == "f":
            partes.append("%.1f" % a["v"])
        elif t == "b":
            partes.append("liga")
    return ", ".join(partes) or "so o clone"


def montar_lista():
    lista = []
    for k, it in enumerate(cc.lista_painel(), 1):
        if "bloqueado" not in it:
            cc.montar(it, (0.0, 0.0, 0.0))      # garante que a sessao vai aceitar
        lista.append(dict(it, num=k, resumo=descrever_args(it["args"]), conhecido=CONHECIDOS.get(it["rva"], "")))
    return lista


def ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def gravar_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=1, ensure_ascii=False)
    os.replace(tmp, caminho)


def mandar(lista, num):
    itens = {it["num"]: it for it in lista}
    if num not in itens:
        return {"ok": False, "erro": "numero fora da lista"}
    if "bloqueado" in itens[num]:
        return {"ok": False, "erro": "bloqueado: " + itens[num]["bloqueado"]}
    with _trava:
        if os.path.exists(ARQUIVO_PEDIDO):
            return {"ok": False, "erro": "o anterior ainda nao foi atendido (a sessao do PS5 esta rodando?)"}
        it = itens[num]
        rotulo = "painel #%d %s %s" % (num, it["rva"], datetime.datetime.now().strftime("%H%M%S"))
        gravar_json(ARQUIVO_PEDIDO, {"rotulo": rotulo, "rva": it["rva"], "args": it["args"]})
        try:                                    # rastro: qual foi o ultimo mandado se o jogo cair
            with open(ARQUIVO_ENVIOS, "a", encoding="utf-8") as f:
                f.write("%s #%d %s\n" % (datetime.datetime.now().isoformat(timespec="seconds"), num, it["rva"]))
        except OSError:
            pass
    return {"ok": True, "rotulo": rotulo}


def anotar(lista, num, estado, texto):
    itens = {it["num"]: it for it in lista}
    if num not in itens or estado not in ESTADOS:
        return {"ok": False, "erro": "marcacao invalida"}
    with _trava:
        notas = ler_json(ARQUIVO_ANOTACOES, [])
        notas.append({"quando": datetime.datetime.now().isoformat(timespec="seconds"), "num": num,
                      "rva": itens[num]["rva"], "args": itens[num]["args"], "estado": estado,
                      "texto": str(texto or "")[:200], "origem": "relato do usuario (painel)"})
        gravar_json(ARQUIVO_ANOTACOES, notas)
    return {"ok": True}


def ultimas_notas():
    ult = {}
    for n in ler_json(ARQUIVO_ANOTACOES, []):
        ult[n["rva"]] = {"estado": n["estado"], "texto": n.get("texto", "")}
    return ult


def fazer_tratador(lista, senha):
    pagina = PAGINA.replace("__SENHA__", senha).encode("utf-8")

    class Tratador(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _resp(self, corpo, tipo="application/json", cod=200):
            if not isinstance(corpo, bytes):
                corpo = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
            self.send_response(cod)
            self.send_header("Content-Type", tipo + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def _caminho(self):
            partes = self.path.split("?")[0].strip("/").split("/")
            if not partes or not secrets.compare_digest(partes[0], senha):
                return None
            return "/".join(partes[1:])

        def do_GET(self):
            c = self._caminho()
            if c is None:
                return self._resp({"erro": "nao"}, cod=404)
            if c == "":
                return self._resp(pagina, "text/html")
            if c == "estado":
                return self._resp({"lista": lista, "notas": ultimas_notas(),
                                   "resultado": ler_json(ARQUIVO_RESULTADO, None),
                                   "pendente": os.path.exists(ARQUIVO_PEDIDO)})
            return self._resp({"erro": "nao"}, cod=404)

        def do_POST(self):
            c = self._caminho()
            if c is None:
                return self._resp({"erro": "nao"}, cod=404)
            try:
                n = min(int(self.headers.get("Content-Length", 0)), 4096)
                dados = json.loads(self.rfile.read(n) or b"{}")
                num = int(dados.get("num"))
            except (ValueError, TypeError):
                return self._resp({"ok": False, "erro": "pedido ruim"}, cod=400)
            if c == "mandar":
                return self._resp(mandar(lista, num))
            if c == "anotar":
                return self._resp(anotar(lista, num, dados.get("estado"), dados.get("texto")))
            return self._resp({"erro": "nao"}, cod=404)

    return Tratador


def ip_da_rede():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))     # nao envia nada; so escolhe a placa da rede de casa
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def principal(argv=None):
    p = argparse.ArgumentParser(description="Painel no celular para testar os comandos do P2")
    p.add_argument("--porta", type=int, default=PORTA)
    p.add_argument("--senha", help="reusar a senha do endereco anterior (o link salvo no celular continua valendo)")
    a = p.parse_args(argv)
    lista = montar_lista()
    senha = a.senha if a.senha and len(a.senha) >= 6 else secrets.token_urlsafe(6)
    ip = ip_da_rede()
    servidor = http.server.ThreadingHTTPServer((ip, a.porta), fazer_tratador(lista, senha))
    print("%d comandos na lista." % len(lista))
    print("Abra no celular (mesmo Wi-Fi):  http://%s:%d/%s/" % (ip, a.porta, senha))
    print("Marcacoes ficam em", ARQUIVO_ANOTACOES)
    print("Ctrl+C para fechar.")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


PAGINA = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Comandos do P2</title>
<style>
:root{color-scheme:dark;--fundo:#111418;--cartao:#1b2027;--linha:#2a313b;--texto:#e8ecf1;--fraco:#8b96a5;
--azul:#3d8bfd;--verde:#2fb36b;--cinza:#4b5563;--amarelo:#d9a400}
*{box-sizing:border-box}body{margin:0;font:16px/1.4 system-ui,sans-serif;background:var(--fundo);color:var(--texto)}
header{position:sticky;top:0;background:var(--fundo);padding:12px 14px 8px;border-bottom:1px solid var(--linha);z-index:2}
h1{font-size:18px;margin:0 0 4px}#prog{color:var(--fraco);font-size:14px}
#aviso{margin-top:6px;font-size:14px;min-height:20px}
.filtros{display:flex;gap:8px;margin-top:8px}.filtros button{flex:1}
main{padding:10px 12px 80px}
.c{background:var(--cartao);border:1px solid var(--linha);border-radius:12px;padding:12px;margin-bottom:10px}
.c.atual{border-color:var(--azul)}
.topo{display:flex;align-items:baseline;gap:8px}.num{font-size:22px;font-weight:700;min-width:44px}
.rva{color:var(--fraco);font-size:13px;font-family:ui-monospace,monospace}
.res{font-size:14px;color:var(--fraco);margin:4px 0 8px}
.marca{font-size:14px;margin:6px 0}.marca.fez{color:var(--verde)}.marca.nada{color:var(--fraco)}.marca.repetir{color:var(--amarelo)}
.conhecido{font-size:14px;color:var(--verde)}.perigo{color:#ff6b6b;font-weight:700;margin-top:6px}
.bt{display:flex;gap:8px;flex-wrap:wrap}
button{font:inherit;border:0;border-radius:10px;padding:12px 10px;color:#fff;background:var(--cinza);min-height:46px}
button.mandar{background:var(--azul);flex:1 1 100%}button.fez{background:var(--verde);flex:1}
button.nada,button.repetir{flex:1}button.ativo{outline:2px solid #fff}
input{width:100%;font:inherit;padding:10px;border-radius:10px;border:1px solid var(--linha);background:#0c0f12;color:var(--texto);margin-top:8px}
</style></head><body>
<header><h1>Comandos do P2</h1><div id="prog"></div><div id="aviso">Carregando...</div>
<div class="filtros"><button id="fPend" class="ativo">Faltam</button><button id="fTodos">Todos</button></div></header>
<main id="lista"></main>
<script>
const S="/__SENHA__/";let est=null,filtro="pend",atual=null,ultimoRes="";
const $=s=>document.querySelector(s);
async function pegar(){const r=await fetch(S+"estado",{cache:"no-store"});est=await r.json();desenhar();}
async function postar(c,d){const r=await fetch(S+c,{method:"POST",body:JSON.stringify(d)});return r.json();}
function aviso(t){$("#aviso").textContent=t;}
function desenhar(){
 const notas=est.notas,L=est.lista;const feitos=L.filter(i=>notas[i.rva]&&notas[i.rva].estado!=="repetir").length;
 $("#prog").textContent=feitos+" de "+L.length+" marcados";
 const res=est.resultado;
 if(res&&res.rotulo&&res.rotulo!==ultimoRes){ultimoRes=res.rotulo;
  const m=/#(\d+)/.exec(res.rotulo);aviso("PS5 respondeu #"+(m?m[1]:"?")+": "+(res.resultado==="feito"?"comando entregue, olhe o P2":res.resultado+" ("+(res.detalhe||"")+")"));}
 if(est.pendente)aviso("Enviando... (a sessao do PS5 precisa estar rodando)");
 const box=$("#lista");box.innerHTML="";
 for(const i of L){const n=notas[i.rva];
  if(filtro==="pend"&&n&&n.estado!=="repetir"&&i.num!==atual)continue;
  const c=document.createElement("div");c.className="c"+(i.num===atual?" atual":"");
  c.innerHTML=`<div class="topo"><span class="num">#${i.num}</span><span class="rva">${i.rva}</span></div>
  <div class="res">${i.resumo}</div>
  ${i.conhecido?`<div class="conhecido">Ja visto antes: ${i.conhecido}</div>`:""}
  ${n?`<div class="marca ${n.estado}">Sua marca: ${n.estado==="fez"?"fez algo":n.estado==="nada"?"nada":"mandar de novo"}${n.texto?" - "+esc(n.texto):""}</div>`:""}
  ${i.bloqueado?`<div class="perigo">BLOQUEADO: ${esc(i.bloqueado.split("(")[0])}</div>`:`<div class="bt"><button class="mandar">Mandar #${i.num}</button>
  <button class="fez">Fez algo</button><button class="nada">Nada</button><button class="repetir">De novo</button></div>
  <input placeholder="O que ele fez? (ex.: agachou)" value="${n&&n.texto?esc(n.texto):""}">`}`;
  if(i.bloqueado){if(filtro==="todos")box.appendChild(c);continue;}
  const inp=c.querySelector("input");
  c.querySelector(".mandar").onclick=async()=>{atual=i.num;const r=await postar("mandar",{num:i.num});
   aviso(r.ok?"#"+i.num+" enviado, olhe o P2":"Nao foi: "+r.erro);pegar();};
  c.querySelector(".fez").onclick=()=>marcar(i,"fez",inp);
  c.querySelector(".nada").onclick=()=>marcar(i,"nada",inp);
  c.querySelector(".repetir").onclick=()=>marcar(i,"repetir",inp);
  box.appendChild(c);}
}
function esc(t){return String(t).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));}
async function marcar(i,estado,inp){
 if(estado==="fez"&&!inp.value.trim()){inp.focus();aviso("Escreva o que ele fez e toque de novo em Fez algo");return;}
 const r=await postar("anotar",{num:i.num,estado,texto:inp.value.trim()});
 aviso(r.ok?"#"+i.num+" marcado":"Nao marcou: "+r.erro);if(estado!=="repetir")atual=null;pegar();}
$("#fPend").onclick=()=>{filtro="pend";$("#fPend").classList.add("ativo");$("#fTodos").classList.remove("ativo");desenhar();};
$("#fTodos").onclick=()=>{filtro="todos";$("#fTodos").classList.add("ativo");$("#fPend").classList.remove("ativo");desenhar();};
pegar().then(()=>aviso("Pronto. Toque em Mandar no primeiro da lista."));
setInterval(()=>{if(document.activeElement.tagName!=="INPUT")pegar();},2000);
</script></body></html>
"""

if __name__ == "__main__":
    raise SystemExit(principal())
