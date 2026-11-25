# Colocar o sistema online (PythonAnywhere — gratuito)

Depois destes passos o sistema fica em **https://SEU_USUARIO.pythonanywhere.com**, acessível de
**qualquer celular ou computador com internet**, com HTTPS (a câmera do celular funciona) e login com senha.
Leva cerca de 15 minutos. Onde aparecer `SEU_USUARIO`, use o nome de usuário da sua conta.

## 1. Criar a conta
1. Acesse **https://www.pythonanywhere.com** → *Pricing & signup* → **Create a Beginner account** (grátis).
2. O nome de usuário vira o endereço do site (ex.: `mercadosilva` → `mercadosilva.pythonanywhere.com`).
3. Confirme o e-mail.

## 2. Enviar o pacote
1. No computador, o arquivo está em `publicar\consulta-precos.zip` (para gerar de novo:
   `.venv\Scripts\python.exe empacotar.py`).
2. No PythonAnywhere, abra **Files** → botão **Upload a file** → escolha `consulta-precos.zip`.

## 3. Instalar (aba *Consoles* → **Bash**)
Cole os comandos abaixo, um bloco de cada vez:

```bash
cd ~
unzip -o consulta-precos.zip -d consulta-precos
cd consulta-precos
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 4. Criar o site (aba **Web**)
1. **Add a new web app** → *Next* → **Manual configuration** → escolha o Python mais recente → *Next*.
2. Na página do web app, preencha:
   - **Source code:** `/home/SEU_USUARIO/consulta-precos`
   - **Virtualenv:** `/home/SEU_USUARIO/consulta-precos/.venv`
3. Clique no link do **WSGI configuration file**, apague todo o conteúdo e deixe somente:
   ```python
   import sys
   sys.path.insert(0, "/home/SEU_USUARIO/consulta-precos")
   from wsgi import application
   ```
   Clique em **Save**.
4. Em **Static files**, adicione: URL `/static/` → Directory `/home/SEU_USUARIO/consulta-precos/static`
5. Em **Security**, ative **Force HTTPS**.
6. Clique no botão verde **Reload** no topo.

## 5. Entrar
Abra **https://SEU_USUARIO.pythonanywhere.com** (no celular ou no computador) e entre com:
- **Usuário:** `admin`
- **Senha provisória:** está no arquivo `data\senha_inicial.txt` **do seu computador** (não vai no pacote).

O sistema pede para criar a senha definitiva no primeiro login. Depois, em **Usuários**, cadastre um login para
cada funcionário (eles também definem a própria senha no primeiro acesso).

## 6. Backup diário (aba **Tasks**)
O sistema já faz backup automático enquanto é usado. Para garantir um backup por dia mesmo sem uso,
crie uma tarefa diária com o comando:
```bash
cd ~/consulta-precos && .venv/bin/python gerenciar.py backup-auto
```
Recomendado: uma vez por semana, entre em **Backup** no sistema e **baixe** o backup mais recente para o seu computador.

## Manutenção
- **Conta gratuita:** a cada 3 meses o PythonAnywhere pede para confirmar que o site continua em uso —
  entre na aba **Web** e clique em *"Run until 3 months from today"*. Você recebe um e-mail antes.
- **Esqueceu a senha do administrador:** no Bash, `cd ~/consulta-precos && .venv/bin/python gerenciar.py redefinir-senha NOME`.
- **Atualizar o sistema** com uma versão nova: envie o novo zip e rode
  `cd ~ && unzip -o consulta-precos.zip -x "data/*" -d consulta-precos` (o `-x "data/*"` preserva o banco online),
  depois **Reload** na aba Web.
- A partir de agora o banco **online** é o oficial. Não use mais a versão do computador para alterar preços,
  senão os dois bancos ficam diferentes.
