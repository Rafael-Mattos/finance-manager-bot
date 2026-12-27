# finance-manager-bot

Controle financeiro doméstico pelo Telegram. Os moradores da casa enviam um valor ao bot, escolhem a descrição e o lançamento é gravado em uma API própria.

## Funcionalidades

- Lançamento de receitas e despesas, com data e observação opcionais.
- Lançamentos recorrentes mensais, com número de parcelas definido ou não (nesse caso, são criadas 1200).
- Consulta de lançamentos por mês, para editar ou excluir.
- Exclusão de uma parcela e de todas as seguintes.
- Cadastro de categorias (receita ou despesa) e de descrições.
- Acesso restrito aos usuários do Telegram autorizados.

## Arquitetura

```
Telegram  <-->  bot/ (pyTelegramBotAPI)  <-->  api/ (Django REST Framework)  <-->  SQLite
```

| Pasta | Conteúdo |
|---|---|
| `api/core` | Configurações, rotas e limite de tentativas de login |
| `api/transactions` | Categorias, descrições e lançamentos |
| `bot/finance_manager_bot.py` | Inicialização do bot e encaminhamento das mensagens |
| `bot/flows` | Operações do bot: cadastros, novo lançamento, edição e exclusão |
| `bot/api_requests.py` | Comunicação com a API |

O bot busca as mensagens no Telegram (*polling*), então só precisa de acesso de saída à internet: não é necessário abrir portas no roteador. Todos os usuários autorizados compartilham os mesmos lançamentos, pois o bot usa uma única conta da API.

## Instalação

Requer Python 3.12 ou superior. Os comandos abaixo são para Linux.

### 1. API

```bash
cd api
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Gere uma chave e preencha o `.env`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

| Variável | Descrição |
|---|---|
| `SECRET_KEY` | Chave secreta do Django. A API não inicia sem ela |
| `DEBUG` | `True` somente em desenvolvimento. O padrão é `False` |
| `ALLOWED_HOSTS` | IPs ou nomes pelos quais a API é acessada, separados por vírgula |

Crie o banco e o usuário e inicie a API:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### 2. Refresh token do bot

Com a API rodando, troque o usuário e a senha pelos que você criou:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "SEU_USUARIO", "password": "SUA_SENHA"}'
```

Guarde o valor de `refresh`. Ele vale por 1 ano; depois disso, gere outro. Para revogá-lo antes, adicione-o a *Blacklisted tokens* no admin (`/admin/`). Trocar a `SECRET_KEY` invalida todos os tokens.

### 3. Bot

Crie um bot com o [@BotFather](https://t.me/BotFather) e, em outro terminal:

```bash
cd bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

| Variável | Descrição |
|---|---|
| `REFRESH` | Refresh token obtido no passo anterior |
| `DOMAIN` | Endereço da API, como `http://127.0.0.1:8000` |
| `TELEGRAMTOKEN` | Token fornecido pelo BotFather |
| `ALLOWED_USERS` | IDs numéricos dos usuários do Telegram autorizados, separados por vírgula |

```bash
python finance_manager_bot.py
```

O ID de quem tentar usar o bot sem autorização aparece no log, o que ajuda a preencher `ALLOWED_USERS`.

## Uso

1. Envie `/menu` (ou qualquer texto) para abrir as opções e crie uma categoria e uma descrição.
2. Envie um valor, como `50` ou `1.234,56`, para iniciar um lançamento.
3. Escolha a descrição, adicione data, observação ou repetições, se quiser, e toque em **Gravar**.

Enviar um comando, como `/menu`, abandona a pergunta que estiver pendente.

## Endpoints

Todos ficam em `/api/v1/` e, exceto os de token, exigem o cabeçalho `Authorization: Bearer <access token>`.

| Método | Rota | Descrição |
|---|---|---|
| POST | `token/`, `token/refresh/`, `token/verify/` | Obter, renovar e verificar tokens |
| GET, POST | `categories/`, `descriptions/`, `transactions/` | Listar e criar |
| GET, PUT, PATCH, DELETE | `categories/{id}/`, `descriptions/{id}/`, `transactions/{id}/` | Consultar, alterar e excluir |
| GET | `transactions/top-descriptions/` | As 10 descrições mais usadas |
| POST | `transactions/recurring/` | Criar parcelas mensais (`description`, `amount`, `date`, `repeat`, `obs`) |
| DELETE | `transactions/delete-from-date/` | Excluir parcelas a partir de uma data (`original_id`, `from_date`) |

As listagens aceitam filtros [RQL](https://django-rql.readthedocs.io/), como `transactions/?category=Moradia&ordering(-date)&limit=20&offset=0`. A de lançamentos é paginada: 50 por página, com máximo de 200.

Excluir uma categoria ou descrição em uso retorna `409 Conflict`.

## Testes

Com o ambiente virtual de cada parte ativado:

```bash
cd api && python manage.py test
cd bot && python -m unittest
```

## Segurança

O projeto foi pensado para uma rede doméstica, com acesso por HTTP. Antes de expor a API à internet, coloque-a atrás de um proxy com HTTPS e de um servidor de aplicação, pois o `runserver` é destinado ao desenvolvimento. Se usar proxy, ajuste `NUM_PROXIES` em `api/core/settings.py` para que o limite de login identifique o IP correto.

Com `DEBUG=False`, o Django não serve os arquivos estáticos: o admin funciona, mas sem estilo, a menos que o servidor web os forneça.

## Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE).
