import os
import http.server
import socketserver
import subprocess
import urllib.parse
import datetime
import json
import re

API_KEY = os.environ.get("GROQ_API_KEY") or open("chave.txt").read().strip()
HOST_API = "api." + "groq.com"
URL_GROQ = "https://" + HOST_API + "/openai/v1/chat/completions"

MODELOS_TEXTO = list((
    "llama-3.3-70b-versatile",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen/qwen3-32b",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b"
))

MODELOS_VISAO = list((
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "meta-llama/llama-4-maverick-17b-128e-instruct"
))

def limpar_texto(t):
    t = re.sub(r'<think>.*?</think>', '', t, flags=re.DOTALL)
    t = t.replace("<br>", "\n").replace("<br/>", "\n").replace("---", "")
    t = re.sub(r'\|+', ' ', t)
    t = re.sub(r'\*\*(.*?)\*\*', r'\1', t)
    t = re.sub(r' +', ' ', t)
    return t.strip()

def cerebro_offline(pergunta):
    p = pergunta.lower().strip()
    agora = datetime.datetime.now()
    
    # Matemática rápida offline (ex: 25 * 4 ou quanto é 10 + 15)
    calc = re.findall(r'(\d+\s*[\+\-\*\/]\s*\d+)', p)
    if calc:
        try:
            res = eval(calc[0])
            return f"[Modo Offline] O resultado de {calc[0]} é {res}."
        except Exception:
            pass

    if any(x in p for x in ("hora", "horas", "horário")):
        return f"[Modo Offline] Agora são {agora.strftime('%H:%M')}."
    if any(x in p for x in ("dia", "data", "hoje")):
        return f"[Modo Offline] Hoje é dia {agora.strftime('%d/%m/%Y')}."
    if any(x in p for x in ("oi", "olá", "opa", "e aí", "tudo bem")):
        return "[Modo Offline] Olá! Estou operando sem internet no momento, mas posso fazer contas matemáticas, dizer horas/data e ajudar com receitas ou dicas básicas!"
    if "arroz" in p:
        return "[Modo Offline] Como fazer arroz simples:\n- Refogue 1 dente de alho picado com um fio de óleo.\n- Adicione 1 xícara de arroz lavado e mexa por 1 minuto.\n- Coloque 2 xícaras de água quente e sal a gosto.\n- Deixe cozinhar em fogo baixo com a panela semi-tampada até a água secar."
    if "café" in p or "cafe" in p:
        return "[Modo Offline] Como fazer café coado:\n- Ferva 500 ml de água.\n- Coloque 3 colheres de sopa de pó de café no filtro.\n- Despeje a água quente devagar em movimentos circulares e sirva."
    
    return "[Modo Offline] Você está sem conexão com a internet no momento. Enquanto o Wi-Fi ou 5G não volta, consigo responder horas, data, contas matemáticas (ex: 45 * 8) e receitas básicas!"

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path == '/chat':
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            body = json.loads(post_data.decode('utf-8'))
            
            historico = body.get("historico", list())
            img_base64 = body.get("imagem")
            persona = body.get("persona", "Você é a Lumina.")
            ultima_msg = historico[-1].get("content", "") if historico else ""
            
            # Gerador de Imagens Online
            if ultima_msg.lower().startswith("/imagem "):
                pedido_img = ultima_msg[8:].strip()
                prompt_en = urllib.parse.quote(pedido_img)
                url_img = "https://pollinations.ai" + prompt_en + "?width=768&height=768&nologo=true"
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"resposta": "Aqui está a imagem gerada:", "imagem_gerada": url_img}).encode('utf-8'))
                return

            regra = persona + " Responda sempre em português do Brasil claro, direto e coerente. Não use tabelas, barras | ou tags HTML."
            mensagens_api = list(({"role": "system", "content": regra},))
            for h in historico:
                mensagens_api.append({"role": h.get("role"), "content": h.get("content")})
            
            if img_base64:
                ultima = mensagens_api.pop()
                txt_user = ultima.get("content") or "O que há nesta imagem?"
                conteudo_img = list((
                    {"type": "text", "text": txt_user},
                    {"type": "image_url", "image_url": {"url": img_base64}}
                ))
                mensagens_api.append({"role": "user", "content": conteudo_img})
                lista_tentar = MODELOS_VISAO
            else:
                lista_tentar = MODELOS_TEXTO

            texto = None
            for modelo in lista_tentar:
                payload = {
                    "model": modelo,
                    "messages": mensagens_api,
                    "temperature": 0.6,
                    "frequency_penalty": 0.4
                }
                with open("req.json", "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
                
                cmd = (
                    "curl", "-k", "-L", "-s", "--connect-timeout", "4", "-X", "POST",
                    URL_GROQ,
                    "-H", "Content-Type: application/json",
                    "-H", "Authorization: Bearer " + API_KEY,
                    "--data-binary", "@req.json"
                )
                try:
                    resultado = subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode('utf-8')
                    resposta_groq = json.loads(resultado)
                    if "choices" in resposta_groq:
                        escolhas = resposta_groq.get("choices")
                        primeira = escolhas.pop(0)
                        texto = limpar_texto(primeira.get("message").get("content"))
                        break
                except Exception:
                    continue
            
            # Se não conseguiu conectar online, aciona o cérebro Offline automaticamente!
            if not texto:
                texto = cerebro_offline(ultima_msg)
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"resposta": texto}).encode('utf-8'))

socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), Handler) as httpd:
    print("Lumina On-Off rodando na porta 8080...")
    httpd.serve_forever()
