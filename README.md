# finance-manager-bot

Controle financeiro doméstico pelo Telegram. Os moradores da casa enviam um valor ao bot, escolhem a descrição e o lançamento é gravado em uma API própria. Um resumo no navegador mostra quanto entrou, quanto saiu e quanto sobrou.

![Resumo do mês, com saldo, receitas e despesas por dia, totais por categoria e comparação com o mês anterior](docs/images/resumo.png)

*Imagens com dados fictícios.*

## Funcionalidades

- Lançamento de receitas e despesas, com data e observação opcionais.
- Lançamentos recorrentes mensais, com número de parcelas definido ou não (nesse caso, são criadas 1200).
- Consulta de lançamentos por mês, para editar ou excluir.
- Exclusão de uma parcela e de todas as seguintes.
- Cadastro de categorias (receita ou despesa) e de descrições.
- Resumo de receitas, despesas e saldo no navegador, com gráficos e filtros.
- Acesso restrito: usuários autorizados no Telegram e login no navegador.

## Arquitetura

```
Telegram   <-->  bot/ (pyTelegramBotAPI)  <-->  api/ (Django REST Framework)  <-->  PostgreSQL
Navegador  <-->  api/dashboard (Django templates)  <--------------------------------^
```

| Pasta | Conteúdo |
|---|---|
| `api/core` | Configurações, rotas e limite de tentativas de login |
| `api/transactions` | Categorias, descrições e lançamentos |
| `api/dashboard` | Resumo das finanças: filtros, cálculos, templates e gráficos |
| `bot/finance_manager_bot.py` | Inicialização do bot e encaminhamento das mensagens |
| `bot/flows` | Operações do bot: cadastros, novo lançamento, edição e exclusão |
| `bot/api_requests.py` | Comunicação com a API |
| `docker-compose.yml` | Ambiente completo: PostgreSQL, API e bot |

O bot busca as mensagens no Telegram (*polling*), então só precisa de acesso de saída à internet: não é necessário abrir portas no roteador. Todos os usuários autorizados compartilham os mesmos lançamentos, pois o bot usa uma única conta da API.

## Instalação com Docker

Requer [Docker](https://docs.docker.com/engine/install/) com o plugin Compose. O `docker-compose.yml` cria o PostgreSQL, a API e o bot, já conectados entre si.

### 1. Configure o ambiente

Na raiz do projeto:

```bash
cp .env.example .env
```

Preencha `SECRET_KEY` e `POSTGRES_PASSWORD` com valores diferentes, gerados por este comando:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
```

| Variável | Descrição |
|---|---|
| `SECRET_KEY` | Chave secreta do Django (obrigatória) |
| `ALLOWED_HOSTS` | IP ou nome do servidor na rede, como `192.168.0.10`. Aceita vários, separados por vírgula |
| `API_PORT` | Porta da API e do resumo no servidor. O padrão é `8000` |
| `POSTGRES_DB`, `POSTGRES_USER` | Nome e usuário do banco |
| `POSTGRES_PASSWORD` | Senha do banco (obrigatória). Só é aplicada na criação do banco |
| `REFRESH` | Refresh token do bot, obtido no passo 3 |
| `TELEGRAMTOKEN` | Token fornecido pelo [@BotFather](https://t.me/BotFather) |
| `ALLOWED_USERS` | IDs numéricos dos usuários do Telegram autorizados, separados por vírgula |

### 2. Inicie o banco e a API

```bash
docker compose up -d --build db api
docker compose exec api python manage.py createsuperuser
```

As tabelas são criadas automaticamente.

### 3. Crie a conta do bot e gere o refresh token

Use uma conta exclusiva para o bot, com o mínimo de permissões. Assim, se o token vazar, ele não dá acesso de administrador.

1. Entre em `http://IP_DO_SERVIDOR:8000/admin/` com o superusuário e, em **Usuários**, adicione um usuário, como `bot`, com uma senha forte.
2. Na tela seguinte, deixe **Membro da equipe** e **Status de superusuário** desmarcados.
3. Em **Permissões do usuário**, digite `transactions` no filtro, escolha as 12 permissões listadas (de categoria, descrição e lançamento) e salve.

Depois, gere o token com o usuário e a senha **do bot**:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "USUARIO_DO_BOT", "password": "SENHA_DO_BOT"}'
```

Copie o valor de `refresh` para `REFRESH` no `.env`. Ele vale por 1 ano; depois disso, gere outro. Para revogá-lo antes, adicione-o à lista negra de tokens no admin (`/admin/`). Trocar a `SECRET_KEY` invalida todos os tokens.

### 4. Inicie o bot

Com `REFRESH`, `TELEGRAMTOKEN` e `ALLOWED_USERS` preenchidos:

```bash
docker compose up -d --build
```

O ID de quem tentar usar o bot sem autorização aparece em `docker compose logs bot`, o que ajuda a preencher `ALLOWED_USERS`.

### Comandos úteis

| Comando | O que faz |
|---|---|
| `docker compose logs -f` | Acompanha os registros |
| `docker compose down` | Para tudo e mantém os dados |
| `docker compose exec db sh -c 'pg_dump -U $POSTGRES_USER $POSTGRES_DB' > backup.sql` | Faz um backup do banco |

Os dados ficam no volume `postgres_data`. O comando `docker compose down -v` apaga esse volume e **todos os lançamentos**.

## Instalação sem Docker

Requer Python 3.12 ou superior e um servidor PostgreSQL com o banco e o usuário já criados. Os comandos abaixo são para Linux.

### API

```bash
cd api
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Preencha o `api/.env`. Além das variáveis descritas acima, ele tem:

| Variável | Descrição |
|---|---|
| `DEBUG` | `True` somente em desenvolvimento. O padrão é `False` |
| `DATABASE_ENGINE` | `postgresql` (padrão) ou `sqlite`, para desenvolver sem instalar um banco |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Endereço do PostgreSQL. O padrão é `localhost` e `5432` |

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### Bot

Crie a conta do bot e gere o refresh token como no passo 3 da instalação com Docker e, em outro terminal:

```bash
cd bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python finance_manager_bot.py
```

No `bot/.env`, `DOMAIN` é o endereço da API, como `http://127.0.0.1:8000`.

## Uso

### Bot

1. Envie `/menu` (ou qualquer texto) para abrir as opções e crie uma categoria e uma descrição.
2. Envie um valor, como `50` ou `1.234,56`, para iniciar um lançamento.
3. Escolha a descrição, adicione data, observação ou repetições, se quiser, e toque em **Gravar**.

Enviar um comando, como `/menu`, abandona a pergunta que estiver pendente.

### Resumo das finanças

Acesse `http://IP_DO_SERVIDOR:8000/` e entre com o usuário do admin. Outros usuários precisam ter acesso ao admin (membro da equipe) e a permissão de visualizar lançamentos.

A página mostra:

- **Saldo:** quanto sobrou ou faltou no período e quanto das receitas as despesas consumiram.
- **Receitas e despesas:** colunas por dia, semana, mês ou ano, conforme o período, com opção de ver em tabela.
- **Por categoria:** toque em uma categoria para ver os valores por descrição.
- **O que mudou:** diferença em relação ao período anterior equivalente. Azul melhora o saldo e vermelho piora.
- **Lançamentos:** do mais recente ao mais antigo.

E pode ser filtrada por:

- **Período:** este mês, mês passado, 3 meses, 12 meses ou datas à escolha.
- **Tipo:** tudo, só despesas ou só receitas.
- **Pesquisa:** palavras na categoria, na descrição ou na observação. Nas observações, os acentos precisam ser iguais.
- **Categorias e descrições:** uma ou várias, com busca dentro de cada lista.
- **Valor:** mínimo e máximo de cada lançamento.

**Redefinir filtros** volta ao padrão. O tema escuro é o inicial, e a escolha do tema fica salva no navegador.

O resumo considera os lançamentos de todos os usuários da casa. Nos períodos prontos, as parcelas futuras não entram; para vê-las, use **Outro** e escolha as datas.

![Gastos com alimentação nos últimos 12 meses, no tema claro](docs/images/resumo-categoria.png)

<img src="docs/images/resumo-celular.png" alt="Resumo dos últimos 3 meses na tela do celular" width="320">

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

Com o ambiente virtual de cada parte ativado e, na API, a `SECRET_KEY` definida no `.env`:

```bash
cd api && DATABASE_ENGINE=sqlite python manage.py test
cd bot && python -m unittest
```

Sem `DATABASE_ENGINE=sqlite`, os testes da API usam o PostgreSQL configurado, em um banco temporário. Nesse caso, o usuário precisa de permissão para criar bancos.

## Segurança

O projeto foi pensado para uma rede doméstica, com acesso por HTTP. Antes de expor a API à internet, coloque-a atrás de um proxy com HTTPS e ajuste `NUM_PROXIES` em `api/core/settings.py`, para que o limite de tentativas de login identifique o IP correto.

No Docker, o PostgreSQL não fica acessível pela rede: só a API se conecta a ele.

## Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE).
