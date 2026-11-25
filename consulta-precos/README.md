# Consulta de Preços

Sistema local de **consulta e gerenciamento de preços** para mercados e lojas.
Roda no computador da loja e é usado pelo navegador (computador ou celular).

- Consulta instantânea por **código de barras** (leitor USB/Bluetooth, câmera ou digitação) ou por **nome**
- Cadastro, edição e **alteração de preço com confirmação**
- **Histórico permanente** de preços com gráficos
- **Importação de planilhas** (.xlsx / .csv) com prévia, detecção de duplicados e relatório de erros
- **Backups** automáticos e manuais, download e restauração segura
- Painel inicial com indicadores reais do banco de dados

- **Login com senha** e dois tipos de usuário (administrador e funcionário)
- Pode rodar no computador da loja **ou online** (qualquer celular) — veja **[PUBLICAR.md](PUBLICAR.md)**

---

## 0. Login e usuários
Já existe o administrador **`admin`**. A senha provisória está em `data/senha_inicial.txt`; no primeiro login o
sistema obriga a criar a senha definitiva e apaga esse arquivo. Usuários criados pelo administrador também definem
a própria senha no primeiro acesso. (Num banco sem usuários, o sistema pede o código de configuração que fica em
`data/codigo_configuracao.txt` — assim ninguém de fora consegue "tomar posse" do sistema publicado.)

| Tipo | Pode |
|---|---|
| Funcionário | **somente consultar preços** (bipando, pela câmera ou digitando código/nome) |
| Administrador | tudo: cadastrar, editar, alterar preços, lista de produtos, histórico, importar planilhas, excluir, backup/restauração e usuários |

O histórico registra automaticamente o usuário que fez cada alteração. Após 5 senhas erradas, o login fica
bloqueado por 5 minutos. Esqueceu a senha do administrador? `python gerenciar.py redefinir-senha NOME`.

## 1. Como executar

### Jeito mais fácil (Windows)
Dê dois cliques em **`iniciar.bat`**. Na primeira vez ele prepara o ambiente (pode demorar 1–2 minutos);
depois o navegador abre em **http://localhost:5000**.

Para usar no **celular** (câmera pela rede Wi-Fi da loja), use **`iniciar_celular.bat`** e abra no celular o
endereço *"Na rede (celular)"* que aparece na janela (ex.: `https://192.168.0.10:5000`).
O navegador vai avisar que o certificado não é confiável — toque em **Avançado → Continuar**.
Isso é necessário porque os navegadores só liberam a câmera em **HTTPS** ou em **localhost**.

> Mantenha a janela preta aberta enquanto usa o sistema. Para encerrar, feche a janela.

### Pela linha de comando / VS Code
Requer Python 3.10 ou mais recente.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Opções do `app.py`:

| Opção | Efeito |
|---|---|
| *(nenhuma)* | Somente neste computador: `http://localhost:5000` |
| `--rede` | Libera o acesso por outros aparelhos da rede local |
| `--https` | HTTPS com certificado local (gerado em `data/certificado.*`) |
| `--porta 8080` | Muda a porta |
| `--dados PASTA` | Usa outra pasta para banco/backups (útil para testes/treinamento) |

### Testes automatizados
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
Os testes usam pastas temporárias — o banco real nunca é alterado.

---

## 2. Como usar

| Tela | Para que serve |
|---|---|
| **Início** | Campo de consulta em destaque, atalhos e indicadores (produtos, categorias, consultas, alterações, recentes e códigos não encontrados). |
| **Consultar produto** | Tela de balcão: bipe, escaneie ou digite. O preço aparece em destaque com os botões *Alterar preço* e *Ver histórico*. Se não existir, oferece *Cadastrar agora* com o código já preenchido. |
| **Cadastrar produto** | Nome, código de barras e preço (obrigatórios); categoria, marca e descrição (opcionais). Avisa na hora se o código já existe. |
| **Atualizar preço** (atalho no Início / botão no resultado) | Procure o produto, digite o novo preço, veja a variação (R$ e %) e confirme. Tudo fica no histórico. |
| **Produtos cadastrados** | Tabela com busca por nome/código, filtro por categoria, ordenação por nome/preço, paginação, detalhes com gráfico, edição e exclusão com confirmação. |
| **Histórico de preços** | Todas as alterações: preço anterior, novo, diferença, %, data/hora, origem e operador. Filtros por período, aumento/redução e produto. Gráficos de aumentos × reduções, maiores alterações e evolução de um produto. Exportação CSV. |
| **Importar planilha** | Envie .xlsx ou .csv → veja a prévia (novos, já existentes com preço diferente, sem alteração, erros) → marque quais preços atualizar → confirme. Relatório final e download dos erros. Botões para baixar o modelo. |
| **Backup** | *Criar backup agora*, configurar o backup automático (frequência e quantidade de cópias), baixar, restaurar (digitando RESTAURAR) e enviar um arquivo de backup salvo em outro lugar. |

**Leitor de código de barras físico:** funciona como teclado. Com a tela de consulta aberta, basta bipar — mesmo que o
cursor não esteja no campo. O código fica selecionado para o próximo bipe.

**Usuário:** o nome de quem está logado aparece no canto inferior do menu, com os botões *Trocar senha* e *Sair*.

### Planilha de importação
Colunas reconhecidas (maiúsculas/acentos não importam):

| Campo | Nomes aceitos | Obrigatório |
|---|---|---|
| Nome | Nome do produto, Nome, Produto | sim |
| Código | Código de barras, Código, EAN, GTIN | sim |
| Preço | Preço, Preço (R$), Preço de venda, Valor | sim |
| Categoria | Categoria, Seção, Departamento | não |
| Marca | Marca, Fabricante | não |
| Descrição | Descrição, Observação, Obs | não |

Preços aceitos: `6,99`, `R$ 6,99`, `1.234,56`, `6.99` ou célula numérica do Excel.
CSV com `;` ou `,`, em UTF-8 ou Windows-1252 (padrão do Excel brasileiro).
A planilha `produtos_precos(0)(Produtos).csv` da loja já está nesse formato.

**Regras:** nada é gravado antes da confirmação; produtos existentes **só têm o preço alterado se você marcar**
(nome e demais dados não são substituídos); códigos repetidos na planilha e linhas inválidas são ignorados e listados
no relatório; a gravação é **transacional** — se qualquer erro acontecer, nada é gravado.

### Códigos de barras aceitos
EAN-13, EAN-8, UPC-A (12) e GTIN-14 — com **verificação do dígito verificador** — e códigos internos da loja de 3 a 7
dígitos (ex.: hortifrúti). UPC-A e o EAN-13 equivalente (com 0 na frente) são tratados como o mesmo produto.

---

## 3. Arquitetura

```
app.py                 Ponto de entrada: cria o app Flask, registra rotas, inicia o agendador de backup
config.py              Caminhos e parâmetros (sobrescrevíveis por variáveis de ambiente)
database.py            Conexão SQLite, esquema, transações, configurações
services/              Regras de negócio (sem dependência de HTTP — testáveis isoladamente)
  validacao.py         Código de barras (GTIN), preços em centavos, textos
  produtos.py          Cadastro, edição, alteração de preço, consulta, listagem, exclusão
  historico.py         Consultas e estatísticas do histórico
  importacao.py        Leitura de planilhas, prévia, confirmação transacional, modelos
  backup.py            Backup/restauração via API de backup do SQLite, retenção, agendador
  dashboard.py         Indicadores da página inicial
routes/                Camada HTTP (Flask Blueprints)
  paginas.py           Páginas HTML
  api_produtos.py      /api/consulta, /api/produtos, /api/categorias, /api/dashboard
  api_historico.py     /api/historico (+ estatísticas, evolução, exportação CSV)
  api_importacao.py    /api/importacao (prévia, confirmar, cancelar, relatórios, modelos)
  api_backup.py        /api/backup (criar, listar, configurar, baixar, verificar, restaurar, enviar)
templates/             HTML (Jinja2) — layout base, componentes de consulta e scanner
static/css/style.css   Estilo único, responsivo
static/js/             comum.js (API, mensagens, validação), scanner.js (câmera), uma página por arquivo
static/vendor/         Bibliotecas JS locais (funcionam sem internet)
tests/                 Testes automatizados de ponta a ponta
data/                  Banco de dados (precos.db) — criado na primeira execução
backups/               Cópias de segurança
uploads/               Prévias temporárias de importação
```

### Banco de dados (SQLite — `data/precos.db`)
| Tabela | Conteúdo |
|---|---|
| `produtos` | nome, `codigo_barras` (UNIQUE), `preco_centavos` (inteiro, > 0), categoria, marca, descrição, datas |
| `categorias`, `marcas` | nomes únicos (sem diferenciar maiúsculas) |
| `historico_precos` | preço anterior/novo em centavos, origem (cadastro/alteração/importação), operador, data/hora; guarda nome e código do momento |
| `consultas` | cada consulta feita (para indicadores e "não encontrados") |
| `importacoes` | resumo de cada importação e detalhes dos erros |
| `configuracoes` | parâmetros do backup automático |

Decisões importantes:
- **Preços em centavos inteiros** — sem erros de arredondamento.
- **Histórico imutável:** gatilhos (triggers) no banco impedem alterar ou apagar registros do histórico. Ao excluir um
  produto, o histórico dele permanece (com nome e código gravados).
- **Integridade referencial** com chaves estrangeiras; consultas sempre **parametrizadas**.
- **Modo WAL** para leituras rápidas durante gravações.
- **Proteção contra conflito:** a alteração de preço confere se o preço não foi mudado por outra pessoa durante a edição.

### Backup
- Feito com a **API oficial de backup do SQLite**, que gera cópia consistente mesmo com o sistema em uso
  (copiar o arquivo `.db` diretamente pode corromper a cópia).
- Cada backup é verificado (`PRAGMA integrity_check`) antes de ser disponibilizado; nomes com data/hora nunca se sobrescrevem.
- A retenção apaga apenas **backups automáticos** antigos; manuais e cópias pré-restauração são preservados.
- **Restauração:** confirmação digitando RESTAURAR → validação do arquivo (formato, integridade, tabelas) →
  cópia de segurança do banco atual → restauração → conferência da integridade e das contagens. Se a conferência
  falhar, o banco volta automaticamente ao estado anterior.
- O agendador verifica a cada minuto (enquanto o sistema estiver aberto) se chegou a hora do próximo backup automático.

> Recomendação: copie periodicamente a pasta `backups/` para um pendrive ou nuvem — um backup no mesmo computador
> não protege contra defeito no disco.

---

## 4. Bibliotecas utilizadas

| Biblioteca | Função |
|---|---|
| **Flask** | Servidor web e rotas da API (back-end Python) |
| **Waitress** | Servidor de produção para Windows (estável para uso diário) |
| **openpyxl** | Leitura das planilhas .xlsx e geração do modelo — mais leve que o Pandas, que não é necessário aqui |
| **cryptography** | Geração do certificado local para o modo HTTPS (câmera no celular) |
| **SQLite** (embutido no Python) | Banco de dados em arquivo, sem instalação |
| **ZXing** (`@zxing/library` 0.21.3) | Leitura de códigos de barras pela câmera (EAN-13, EAN-8, UPC-A/E, Code 128, Code 39, ITF) |
| **Chart.js** 4.4.7 | Gráficos do histórico |

As bibliotecas JavaScript ficam em `static/vendor/` — o sistema funciona **sem internet**.

---

## 5. Segurança e observações
- Todas as páginas e a API exigem login; senhas guardadas com hash (nunca em texto); cookie de sessão
  `HttpOnly`/`SameSite` (e `Secure` online); proteção contra CSRF e contra redirecionamento malicioso.
- Por padrão o sistema só aceita conexões **deste computador**. Com `--rede`, aparelhos da rede local podem acessar.
- Exclusões e restaurações exigem confirmação explícita, validada também no servidor.
- Validações são feitas no navegador (resposta imediata) **e** no servidor (regra definitiva).
- Uma falha em uma operação (importação, backup, consulta) não afeta os demais dados: as gravações são transacionais.
