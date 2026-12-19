# Processos Linux e simulação de Monte Carlo

**Tiberius Dourado · Instituto Infnet**

O projeto reúne um ambiente Linux para análise de processos e um programa em Python que estima π pelo método de Monte Carlo. O mesmo código é executado diretamente no sistema operacional e em um contêiner Docker.

## Cálculo e paralelismo

O programa sorteia pontos no quadrado de lado 2 centrado na origem. A fração de pontos que satisfazem `x² + y² ≤ 1` aproxima a razão entre a área do círculo de raio 1 e a área do quadrado. A estimativa de π é quatro vezes essa fração.

Na execução serial, um processo calcula todos os blocos. Na paralela, um grupo de processos criado com `multiprocessing.Pool` divide o trabalho. Cada bloco recebe uma semente baseada em seu índice. Assim, as duas versões usam os mesmos pontos, independentemente da ordem de conclusão dos blocos.

## Parâmetros da simulação

O programa usa apenas a biblioteca padrão do Python 3.10 ou superior em Linux ou macOS. Os dois exemplos usam a semente 42 e distribuem 80 milhões de pontos em 80 blocos de um milhão. Na etapa paralela, quatro processos dividem o trabalho.

| Parâmetro | Função |
| --- | --- |
| `--mode` | Seleciona a execução serial (`serial`), paralela (`parallel`) ou ambas (`both`). |
| `--samples` | Define o total de pontos da simulação. |
| `--workers` | Limita o número de processos de cálculo simultâneos. |
| `--n-tasks` | Define a quantidade de blocos. |
| `--chunk-size` | Define o tamanho de cada bloco. O último pode ser menor. |
| `--seed` | Define a semente inicial do gerador de números aleatórios. |
| `--log-file` | Define o caminho do log da execução paralela. O padrão local é `logs/progress.log`. |

A saída mostra o total de acertos (`hits`), a estimativa de π (`pi`) e o tempo decorrido em segundos (`wall_s`). No modo `both`, o fator de aceleração (`speedup`) corresponde ao tempo serial dividido pelo tempo paralelo.

## Preparação do Mac

Na primeira execução, o programa roda diretamente no Ubuntu do Multipass com Python 3.10 ou superior. Na segunda, roda em um contêiner iniciado pelo Docker Desktop no Mac. **O Docker só precisa estar instalado no Mac.**

Com a instância `infnet` já em execução e o Docker Desktop aberto, a sequência começa em [Execução da simulação](#execução-da-simulação).

### Instalação do Multipass e criação da máquina virtual

No macOS, o [Homebrew](https://formulae.brew.sh/cask/multipass) permite instalar o [Multipass](https://canonical.com/multipass/docs/latest/how-to-guides/install-multipass/) pelo terminal.

```bash
brew install --cask multipass
```

Se a instância `infnet` ainda não existir, o comando a seguir cria e inicia uma VM com Ubuntu 24.04 LTS e quatro CPUs virtuais para a simulação paralela.

```bash
multipass launch 24.04 --name infnet --cpus 4 --memory 2G --disk 8G
```

Se a instância já existir e estiver parada (`Stopped`), basta iniciá-la com `multipass start infnet`.

## Execução da simulação

### 1. macOS — Abrir o terminal do Ubuntu

No Terminal do Mac, a partir da pasta do projeto que contém `Dockerfile` e `monte_carlo.py`, o primeiro comando copia o programa para a VM. O segundo abre uma sessão no Ubuntu.

```bash
multipass transfer monte_carlo.py infnet:/home/ubuntu/monte_carlo.py
multipass shell infnet
```

### 2. Ubuntu — Executar a simulação serial e paralela

No terminal com o prompt `ubuntu@infnet:~$`, o modo `both` executa primeiro a versão serial e depois a paralela. O comando `tee` mostra os resultados na tela e salva uma cópia em `$run/result.txt`. O programa registra o progresso da etapa paralela em `$run/progress.log`.

```bash
cd /home/ubuntu
run=$(mktemp -d "$HOME/ex11-XXXXXX")

python3 monte_carlo.py \
    --mode both \
    --samples 80000000 \
    --workers 4 \
    --n-tasks 80 \
    --chunk-size 1000000 \
    --seed 42 \
    --log-file "$run/progress.log" | tee "$run/result.txt"
```

#### Log da etapa paralela

Após a linha `speedup=`, os dois comandos abaixo usam a variável `$run` da mesma sessão do Ubuntu.

```bash
head -n 5 "$run/progress.log"
```

As cinco primeiras linhas mostram a configuração inicial e os primeiros registros de progresso. A linha `start` indica quatro processos de cálculo (`workers=4`), 20 tarefas de monitoramento (`monitors=20`) e a semente usada para gerar os pontos (`seed=42`).

```bash
tail -n 5 "$run/progress.log"
```

As cinco últimas linhas mostram o fim da simulação. Na linha `done`, `points=80000000/80000000` e `blocks=80/80` confirmam que todos os pontos e blocos foram processados. O campo `hits` informa quantos pontos ficaram dentro do círculo ou sobre sua borda.

| Campo | Significado |
| --- | --- |
| Data e hora | Momento do registro em UTC. |
| `pid` e `worker` | Identificadores do processo principal que grava o log e do processo que concluiu o bloco, respectivamente. |
| `checks` | Total de verificações realizadas pelas tarefas de monitoramento até aquele momento. |
| `start_s` e `end_s` | Instantes de início e fim do cálculo do bloco. A diferença entre eles indica a duração em segundos. |
| `cpu_s` | Tempo de CPU usado no cálculo do bloco, em segundos. |
| `peak_rss_kib` | Pico de memória residente do processo de cálculo até aquele momento, em KiB. |

### 3. macOS — Executar a simulação paralela no Docker

Com o Docker Desktop aberto, use outra aba do Terminal do Mac na pasta do projeto. O comando abaixo constrói a imagem a partir do [Dockerfile](Dockerfile). A imagem inclui [monte_carlo.py](monte_carlo.py) em `/app` e usa Python 3.12.

```bash
docker build --target monte-carlo -t infnet-pi:local .
```

No mesmo terminal do Mac, o contêiner roda em primeiro plano. O `ENTRYPOINT` da imagem já define `--mode parallel` e `--log-file /logs/progress.log`.

```bash
mkdir -p evidence
run=$(mktemp -d "$PWD/evidence/docker-XXXXXX")

docker run --rm \
    --mount "type=bind,source=$run,target=/logs" \
    infnet-pi:local \
    --samples 80000000 \
    --workers 4 \
    --n-tasks 80 \
    --chunk-size 1000000 \
    --seed 42
```

A linha `parallel` mostra a estimativa de π e o tempo de execução. A opção `--rm` remove o contêiner ao final. A montagem preserva o log em `$run/progress.log` no Mac.

## Monitoramento

Tanto no Ubuntu quanto no Docker, 20 tarefas do `asyncio` simulam verificações periódicas durante a etapa paralela. O processo principal registra cada bloco concluído e grava uma linha `running` a cada meio segundo.

## Laboratório Linux interativo

O estágio padrão, `lab`, abre uma sessão do Bash com ferramentas de inspeção de processos, arquivos e dispositivos. Essa sessão é independente da simulação.

```bash
docker build -t infnet-linux:local .
docker run -it --name infnet-lab --hostname infnet-linux infnet-linux:local
```

O comando `docker start -ai infnet-lab` reabre o contêiner após o encerramento da sessão.
