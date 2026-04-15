# TaskReminderBot 🤖

Bot do Telegram para gerenciamento de tarefas e lembretes com suporte a **linguagem natural**. Ideal para organizar compromissos sem sair do mensageiro.

## 🎯 Problema que resolve

- Esquecimento de tarefas e compromissos simples do dia a dia.
- Necessidade de um assistente rápido, acessível e integrado ao Telegram.
- Evitar aplicativos complexos de produtividade para lembretes pontuais.

## 🚀 Funcionalidades

| Comando      | Descrição                                                       |
|--------------|-----------------------------------------------------------------|
| `/start`     | Mensagem de boas-vindas e instruções iniciais.                 |
| `/add`       | Adiciona uma tarefa (com ou sem argumentos).                   |
| `/listar`    | Lista todas as suas tarefas com status e horário (se houver).  |
| `/remover`   | Remove uma tarefa pelo número exibido na listagem.             |
| `/lembrar`   | Cria lembrete com data/hora usando linguagem natural.          |
| `/cancelar`  | Cancela a operação atual (em conversas de múltiplos passos).   |

### Exemplos de uso do `/lembrar`

- `/lembrar Ligar para cliente às 15h`
- `/lembrar Reunião amanhã às 09:30`
- `/lembrar Estudar daqui 2 horas`

Os lembretes são enviados automaticamente no horário agendado via mensagem privada.

## 🛠️ Tecnologias

- **Python 3.10+**
- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) (com JobQueue para agendamento)
- **Supabase** (PostgreSQL) para persistência de dados
- `python-dotenv` para variáveis de ambiente
- `tzdata` para suporte a fusos horários (Brasília por padrão)

## 📦 Como rodar localmente

### 1. Clone o repositório

```bash
git clone https://github.com/omarceloandradee/task-reminder-bot
cd task-reminder-bot