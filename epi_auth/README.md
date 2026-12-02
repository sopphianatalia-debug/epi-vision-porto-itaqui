# epi_auth — login e perfis (porta 8006)

Usuários com perfil **OPERADOR**, **SUPERVISOR** ou **FUNCIONARIO**. Quem entra recebe um token (JWT HS256, 8 h) que os outros serviços verificam com o **mesmo segredo** (`EPI_JWT_SECRET`, mínimo 16 caracteres, nunca no Git).

| Perfil | Pode |
|---|---|
| OPERADOR | entrar e acompanhar incidentes pendentes com a evidência (somente leitura); **não** decide a revisão |
| SUPERVISOR | **decidir a revisão** (confirmar, descartar, evidência insuficiente) + ver evidências + apagar evidência + gerenciar usuários, **só dos funcionários dos setores dele** (campo `sectors`; sem setor cadastrado não vê nada) |
| FUNCIONARIO | ver **só os próprios incidentes** e a **própria** evidência (somente leitura, com registro de cada acesso, enquanto durar a retenção); não revisa, não vê outras pessoas. Precisa do `employee_code` (código do cadastro, ex.: `FUNC-000002`) |

## Rodar
```
export EPI_JWT_SECRET='um-segredo-longo-e-aleatorio'      # o MESMO nos outros serviços
export AUTH_DB_PATH=./auth.db                             # sem isso, usuários somem ao reiniciar
python -m app.cli create-user --username ana --name "Ana Lima" --role SUPERVISOR --sectors PIER_BORDO,PATIO_CARGA   # pede a senha sem mostrar
python -m app.cli create-user --username joao --name "João" --role FUNCIONARIO --employee-code FUNC-000002
python -m app.cli set-scope --username ana --sectors PIER_BORDO       # supervisor já existente (bancos antigos ganham as colunas sozinhos)
uvicorn app.main:app --port 8006
```
Para demonstração: `AUTH_DEMO_USERS=1` cria `operador` e `supervisor` com **senha aleatória mostrada uma vez no console** (só se o banco estiver vazio). Não há senha padrão no código.

## API (`/api/v1`)
`POST /auth/login` · `GET /auth/me` · `GET/POST /users` · `PATCH /users/{u}/active` · `PUT /users/{u}/password` (usuários: só supervisor).

## Segurança (o que está e o que não está)
- Senha com `scrypt` + sal; nunca em texto. Mensagem única para usuário inexistente ou senha errada (e mesmo tempo de resposta).
- 5 erros seguidos bloqueiam o usuário por 60 s (`AUTH_MAX_FAILED_LOGINS`, `AUTH_LOCK_SECONDS`).
- Token expirado, de outro emissor, de outro segredo ou com algoritmo `none` é recusado. Usuário desativado perde o acesso na hora (o token é conferido no banco).
- Não há desativar o próprio usuário nem o último supervisor ativo.
- **Pendente:** HTTPS (obrigatório fora do laboratório: sem ele a senha trafega aberta), recuperação de senha por e-mail, 2º fator, revogação de token antes do vencimento além de desativar o usuário.
