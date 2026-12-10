# Sistema de venda de ingressos

Aplicação acadêmica de venda de ingressos com Django, PostgreSQL, RabbitMQ e Celery. Pagamentos e notificações são simulados. O foco é demonstrar mensageria, execução assíncrona, concorrência e recuperação de falhas.

## Como executar

Pré-requisitos: Docker Engine com Docker Compose v2 ou Docker Desktop funcionando. No Windows, use containers Linux (WSL 2). Não é necessário instalar Python, PostgreSQL ou RabbitMQ no sistema operacional.

Abra o terminal na pasta que contém `compose.yaml` e `Dockerfile`:

```powershell
docker version
docker compose version
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
```

O serviço `init` aplica as migrations e prepara um evento de demonstração e o usuário administrativo. É normal que termine com `Exited (0)`. Os demais sete serviços devem ficar em execução; banco e broker devem ficar saudáveis.

| Endereço | Acesso |
|---|---|
| http://localhost:8000 | Página de eventos |
| http://localhost:8000/painel/ | `admin` / `admin12345` |
| http://localhost:15672 | RabbitMQ: `ingressos` / `ingressos_local` |

As credenciais são exclusivamente locais, para demonstração. Não publique esta configuração em um servidor aberto. As portas externas estão limitadas a localhost.

Validação após a primeira inicialização:

```powershell
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py makemigrations --check --dry-run
docker compose exec -T web python manage.py test ingressos --noinput
docker compose exec -T web python manage.py verificar_fluxo
```

Os testes Django usam um banco separado e executam as funções de tarefa diretamente. O último comando usa as filas e workers reais: cria três compras (aprovada, recusada e falha temporária), aguarda a conclusão e confere estoque, ingressos e notificações. Deixe as filas livres antes de rodá-lo.

## Arquitetura

![Arquitetura](docs/arquitetura.svg)

O navegador conversa com Django por HTTP. A reserva do estoque, a compra e um registro de mensagem (outbox) são gravados juntos no PostgreSQL. Um serviço publicador lê as mensagens confirmadas no banco e usa Celery para encaminhá-las ao RabbitMQ. Cada fila possui seu próprio worker, que atualiza os dados e registra a próxima mensagem quando a etapa termina com sucesso.

O PostgreSQL é a fonte dos estados exibidos na interface. Não é usado um backend de resultados Celery. JavaScript consulta endpoints JSON a cada segundo na página da compra e a cada dois segundos no painel, sem recarregar a página.

| Fila | Worker | Tarefa | Duração simulada |
|---|---|---|---|
| `pagamentos` | `pagamentos` | `processar_pagamento` | 6 segundos |
| `ingressos` | `ingressos` | `emitir_ingressos` | 4 segundos |
| `notificacoes` | `notificacoes` | `enviar_notificacao` | 1 segundo |

O exchange `vendas`, do tipo direct, encaminha cada mensagem pela routing key com o nome da fila. As filas são duráveis; mensagens são persistentes. O publicador usa confirmação de publicação (publisher confirm). Os workers têm ACK tardio (`task_acks_late`), reentrega quando o processo é perdido (`task_reject_on_worker_lost`) e prefetch 1.

## Fluxo

![Fluxo de mensageria](docs/fluxo.svg)

O status inicial é `AGUARDANDO_PAGAMENTO`. Durante o pagamento passa a `PROCESSANDO_PAGAMENTO`. Se aprovado, segue para `PAGAMENTO_APROVADO`, `EMITINDO_INGRESSOS`, `AGUARDANDO_NOTIFICACAO` e `CONCLUIDO`. Se recusado, termina em `PAGAMENTO_RECUSADO` e libera a reserva. Se esgotadas as novas tentativas, termina em `ERRO` quando o banco está disponível.

### Consistência

- `transaction.atomic()` mantém alterações relacionadas na mesma transação. `select_for_update()` bloqueia a linha do evento durante a reserva; duas compras não podem consumir o mesmo saldo.
- O worker bloqueia a linha da compra e verifica seu estado antes de efetivar a etapa. A simulação de pagamento e emissão ocorre sob o bloqueio da compra, sem manter o evento bloqueado durante a espera.
- A restrição única de `(compra, numero)` impede duplicatas de ingressos. A notificação tem relação de um para um com a compra. A flag `reserva_liberada` evita devolução dupla. O estado e os efeitos são gravados juntos.
- `Mensagem` é uma outbox: a próxima etapa é registrada na mesma transação do resultado atual. Se o broker estiver indisponível, o publicador tenta novamente. Se publicar e cair antes de marcar o envio, pode publicar novamente; por isso as tarefas são idempotentes.
- Cada tarefa permite três novas tentativas após a tentativa inicial, com intervalo de cinco segundos. A opção de falha temporária falha uma vez e depois aprova. Os erros são registrados no log e na compra.
- A exclusão de eventos com compras é bloqueada por `PROTECT`. A alteração do total preserva as reservas existentes. Pagamentos aprovados que terminem em erro posterior mantêm a reserva para tratamento administrativo, sem liberar um ingresso já pago.

O projeto é didático: uma instância de PostgreSQL e RabbitMQ, servidor de desenvolvimento Django, polling HTTP, pagamentos e notificações simulados. Não há promessa de entrega exatamente uma vez pelo broker; os efeitos persistidos são protegidos contra duplicação. Indisponibilidade prolongada do próprio banco ou do host exige intervenção operacional. O UUID da compra é um link de acompanhamento que deve ser mantido privado.

## Demonstração em sala

Use o evento Festival Universitário ou crie outro no painel. Abra o RabbitMQ Management na aba **Queues and Streams**. Observe `Ready` (aguardando), `Unacked` (entregues sem ACK) e `Consumers`.

| Cenário | Procedimento e resultado esperado |
|---|---|
| Compra aprovada | Selecione Aprovar; a página responde antes do pagamento e exibe os ingressos após emissão. |
| Compra recusada | Selecione Recusar; após 6 s a reserva retorna ao estoque. |
| Worker desligado | `docker compose stop pagamentos`; gere 10 compras no painel. A fila acumula mensagens Ready. |
| Worker reiniciado | `docker compose start pagamentos`; observe Ready diminuir e compras concluírem. |
| Interrupção abrupta | Com apenas um worker e filas vazias, faça uma compra e assim que aparecer Processando pagamento, execute `docker compose kill -s SIGKILL pagamentos`. A tarefa não confirmada deve voltar à fila. Execute `docker compose start pagamentos` para retomá-la. |
| Múltiplos consumidores | `docker compose up -d --no-deps --scale pagamentos=2 pagamentos`; confirme Consumers = 2. Gere 10 compras. |
| Pico de demanda | Gere 10, 50 ou 100 compras no painel; observe Ready e Unacked. |
| Falha temporária | Selecione Falha temporária no pagamento. O log mostra retry; depois de 5 s a tentativa reinicia e a compra deve concluir. |
| Compras simultâneas | `docker compose exec -T web python manage.py test ingressos.tests.ConcorrenciaTests --noinput`. Duas threads disputam 3 ingressos, pedindo 2 cada: uma compra aceita, outra rejeitada e saldo 1. |
| Reprocessamento | Copie o UUID de uma compra concluída e reenvie cada tarefa conforme abaixo. O número de ingressos e notificações não deve mudar. |
| Resposta assíncrona | Faça uma compra com o worker parado: a página retorna e fica aguardando sem bloquear o HTTP. |

Reenvio intencional (substitua `UUID` pelo identificador real):

```powershell
docker compose exec -T web python manage.py reenviar UUID pagamentos
docker compose exec -T web python manage.py reenviar UUID ingressos
docker compose exec -T web python manage.py reenviar UUID notificacoes
```

Logs e monitoramento:

```powershell
docker compose logs -f publicador pagamentos ingressos notificacoes
docker compose exec -T rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
docker compose ps -a
```

Ctrl+C encerra a visualização dos logs, não os containers que estão rodando em segundo plano.

## Escalabilidade

Compare 1, 2 e 3 workers de pagamento mantendo 1 processo por worker e a mesma quantidade de compras. Emissão e notificação continuam com um worker cada. Antes de medir, aguarde todas as compras existentes terminarem e as filas ficarem vazias.

No Windows (PowerShell, a partir da raiz do projeto):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\escalabilidade.ps1 -Quantidade 10
```

No Linux/macOS:

```sh
sh scripts/escalabilidade.sh 10
```

Os scripts mudam a escala, executam o benchmark e salvam medições reais em `resultados/escalabilidade-10.jsonl` (uma linha JSON por cenário). O benchmark cria um evento exclusivo para cada lote. Também é possível medir 50 ou 100 solicitações, embora leve mais tempo.

Para medir manualmente, faça as etapas abaixo, ajustando `--workers` para o número de consumidores. Espere o RabbitMQ mostrar a quantidade correta antes de iniciar cada cenário.

```powershell
docker compose up -d --no-deps --scale pagamentos=1 pagamentos
docker compose exec -T web python manage.py benchmark --quantidade 10 --workers 1
```

Repita com 2 e 3. Ao finalizar, volte para 1:

```powershell
docker compose up -d --no-deps --scale pagamentos=1 pagamentos
```

O benchmark mede o tempo até todos os pagamentos aprovados, o tempo até todas as compras concluídas e os picos observados de Ready e Unacked por fila. A coleta é periódica, portanto picos entre amostras podem não aparecer. Com 10 tarefas, o tempo ideal de pagamento isolado é aproximadamente 60, 30 e 24 s para 1, 2 e 3 workers, respectivamente (sem overhead). A emissão demora 4 s por compra e é serial; com mais consumidores de pagamento, ela pode se tornar o gargalo. Esses números são estimativas, não resultados medidos.

Nenhuma medição real está pré-preenchida. Execute os scripts no computador que possui Docker e inclua o arquivo de resultados no repositório.

## Comandos úteis

```powershell
docker compose up -d                  # inicia os serviços existentes
docker compose up -d --build          # recompila a imagem após mudanças de código
docker compose logs --tail=80 init    # verifica migrations e dados iniciais
docker compose logs -f pagamentos     # acompanha o worker de pagamento
docker compose stop pagamentos       # para apenas o worker de pagamento
docker compose start pagamentos      # inicia o worker existente
docker compose restart pagamentos    # reinicia esse worker
docker compose down                   # remove containers, preserva volumes
```

`docker compose down -v` remove os volumes de dados, incluindo compras e filas. Use somente quando quiser reiniciar uma demonstração do zero, nunca depois de coletar dados que ainda precisa guardar.

## Arquivos principais

```text
config/settings.py                 Configura Django, banco e Celery
config/celery.py                   Inicialização do Celery
config/urls.py                     Rotas HTTP
ingressos/models.py                Tabelas e restrições
ingressos/services.py              Reserva, estoque e outbox
ingressos/tasks.py                 Pagamento, emissão, notificação e retry
ingressos/views.py                 Páginas, endpoints e simulação de demanda
ingressos/forms.py                 Validação dos formulários
ingressos/migrations/0001_initial.py Estrutura inicial do banco
ingressos/management/commands/      Publicador, seed, testes e benchmark
ingressos/tests.py                 Testes automatizados
templates/                        HTML
static/                           CSS e JavaScript
Dockerfile                        Imagem Python da aplicação
compose.yaml                      Serviços, rede e volumes
scripts/                          Testes de escalabilidade
docs/                             Diagramas
```

## Referências

- [Django: transações](https://docs.djangoproject.com/en/5.2/topics/db/transactions/)
- [Django: select_for_update](https://docs.djangoproject.com/en/5.2/ref/models/querysets/#select-for-update)
- [Celery: configuração](https://docs.celeryq.dev/en/v5.5.3/userguide/configuration.html)
- [RabbitMQ: confirmações de publicação e ACK](https://www.rabbitmq.com/docs/confirms)
- [Docker Compose](https://docs.docker.com/compose/)
