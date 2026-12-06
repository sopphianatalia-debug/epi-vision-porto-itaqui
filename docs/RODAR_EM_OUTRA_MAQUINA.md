# Rodar o EPI Vision em outro computador (passo a passo para quem vai testar)

Guia para uma segunda pessoa (colega do grupo, professor, avaliador) rodar a **demonstração local** do zero.
É uma demonstração no seu computador, **não uma implantação no porto**: nenhum serviço fica no ar depois que você fecha os terminais.

> **Estado deste guia (06/12/2026).** Foi montado a partir de `docs/TESTE_LOCAL.md`, cujos passos foram executados e validados no Mac da Sophia
> (webcam, YOLO, reconhecimento facial com voluntários, login por papel). **A instalação do zero em uma máquina limpa ainda não foi
> testada por outra pessoa.** Se algo falhar, anote a mensagem de erro exata e envie à Sophia; assim o guia melhora.

## O que você precisa
- **macOS ou Linux** (testado só em macOS). Windows não foi testado.
- **Git**, **Python 3** (o README pede 3.12; no Mac da Sophia rodou com 3.14) e **Node.js** recente (para o front).
- **Webcam** (opcional: dá para usar um vídeo `.mp4` ou o modo simulado).
- **O arquivo do modelo (`.pt`)**: o que o sistema usa é o **`best.pt`** (modelo original, 10 classes, testado de ponta a ponta). Peça à Sophia (veja `docs/MODELO.md` para saber onde ele está).
  Sem ele, use o modo simulado (`--mock`, passo 4A).
  O `best_cores.pt` (coletes de outras cores) é um candidato ainda não adotado; o `best_cores_gb.pt` (luvas e botas) é experimental e reprovou o teste de luvas: **não use**.
- Espaço e tempo: a instalação baixa bibliotecas pesadas (YOLO/PyTorch). Na primeira vez pode levar vários minutos.

## 1. Baixar os dois repositórios (da Sophia)
```
git clone https://github.com/sopphianatalia-debug/epi-vision-porto-itaqui.git
git clone https://github.com/sopphianatalia-debug/visao-do-porto-evolucao.git
```
Use só estes dois. O repositório original do Diego (`diegovitor90/visao-do-porto`) **não é alterado** e não é necessário aqui.

## 2. Instalar o back-end (uma vez)
Um comando por vez, no terminal:
```
cd epi-vision-porto-itaqui
python3 -m venv .venv && source .venv/bin/activate
pip install -e epi_ppe -e epi_identity -e epi_fusion -e epi_rules -e epi_incident -e epi_auth -e epi_integration
pip install ultralytics opencv-python pyjwt httpx greenlet aiosqlite
```
- **Todo terminal novo** precisa de: `cd epi-vision-porto-itaqui && source .venv/bin/activate` (o prompt deve mostrar `(.venv)`).
  Se aparecer `python: command not found`, o `.venv` não está ativo.
- Se algum `pip install -e` reclamar de uma pasta, instale as dependências listadas no `pyproject.toml` dela.

## 3. Segredos locais (automático)
Na primeira vez que você rodar `./scripts/subir_local.sh start`, ele cria o arquivo `.local/segredos.env` com chaves geradas na **sua** máquina.
A pasta `.local/` está fora do Git de propósito. **Nunca copie nem envie esse arquivo**, e nunca coloque chaves ou senhas em arquivo versionado.
Cada pessoa gera os próprios segredos; **não copie o `.local/` da Sophia** (ele contém segredos e dados biométricos dela).

## 4. Subir os serviços
Escolha **um** caminho.

**4A. Demonstração simulada (sem modelo e sem webcam).** Mais simples para conferir que tudo instala:
```
set -a; . .local/segredos.env; set +a
cd epi_integration && python scripts/start_demo.py --mock
```
(Se o arquivo `.local/segredos.env` ainda não existir, rode antes `./scripts/subir_local.sh start`, depois `./scripts/subir_local.sh stop`.)

**4B. Com modelo YOLO e webcam.** Troque o caminho pelo do `best.pt` que você recebeu:
```
set -a; . .local/segredos.env; set +a
cd epi_integration && python scripts/start_demo.py --evidence --model /caminho/do/best.pt
```
O `start_demo.py` cria o funcionário de demonstração e as regras com **3 s** de persistência. Ctrl+C encerra tudo.

## 5. Criar o seu usuário (uma vez, com o `.local/segredos.env` carregado)
```
cd epi_auth && AUTH_DB_PATH=../.local/auth.db python -m app.cli create-user --username seunome --name "Seu Nome" --role SUPERVISOR --sectors PIER_BORDO
```
Papéis: `SUPERVISOR` (decide a revisão e vê só os setores dele), `OPERADOR` (somente leitura) e `FUNCIONARIO` (vê só os próprios incidentes, somente leitura;
precisa de `--employee-code FUNC-000002`). Detalhes em `docs/TESTE_LOCAL.md`, seção 4c.

## 6. Câmera (outro terminal, venv ativo)
```
./scripts/camera_local.sh
```
Aceita `./scripts/camera_local.sh video.mp4` ou uma URL `rtsp://...`. No Mac, autorize a câmera para o Terminal em
*Ajustes do Sistema → Privacidade e Segurança → Câmera*. A tecla `q` fecha a janela.
**Fique sem capacete por mais de 3 segundos:** o incidente abre e o recorte da imagem é enviado.

## 7. Ver na tela (front)
```
cd visao-do-porto-evolucao/frontend && npm install && npm run dev
```
Abra http://localhost:5173, entre com o usuário do passo 5 e abra o incidente na fila.
Mensagens `ws proxy ... EPIPE` no terminal do Vite são ruído inofensivo.

## 8. Reconhecimento facial (opcional; só voluntários com consentimento)
Desligado por padrão. Quem testar cadastra **o próprio rosto na própria máquina**, lendo e aceitando o termo; a foto **não é guardada**
(só um modelo numérico criptografado, que pode ser apagado). Siga `docs/TESTE_LOCAL.md`, seção 4b (cadastrar, `--testar` e `--apagar`).
- Os modelos pré-treinados do InsightFace são **só para pesquisa e uso não comercial**.
- Os limiares de confiança (0,40 nos exemplos) valem **só para teste local**; os valores finais dependem de decisão do grupo.
- **Ao terminar, apague o seu rosto:** `python epi_integration/scripts/cadastrar_voluntario.py --apagar`.
- Não tire foto de outras pessoas nem cadastre ninguém sem consentimento explícito.

## 9. Problemas comuns
| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `python: command not found` | venv não ativo | `source .venv/bin/activate` |
| `VISION: ERROR` na câmera | detector está em `mock` ou falta o `.pt` | subir com `PPE_DETECTOR_PROVIDER=yolo` e `PPE_DETECTOR_MODEL_PATH` (veja a seção 4b do TESTE_LOCAL) |
| 401 no log do Identity | terminal da câmera sem os segredos | carregar `.local/segredos.env` (o `camera_local.sh` já faz isso) |
| Erro `InvalidToken` no Identity | chave de criptografia dos rostos mudou | o `subir_local.sh` fixa a chave em `.local/segredos.env`; não apague esse arquivo |
| Janela da câmera não abre / `--testar` falha | webcam em uso por outro programa | fechar a janela da câmera antes de `--testar` |
| Ninguém é identificado e nenhum incidente abre | faltou o funcionário/regras de demonstração | usar `start_demo.py` (4A/4B) ou `criar_funcionario_demo.py` |
| Funcionário volta para o login em ciclo | front antigo | `git pull` no `visao-do-porto-evolucao` (a partir do commit `74fc4c3`) |

## 10. Parar e limpar
- Ctrl+C no terminal do `start_demo.py` (ou `./scripts/subir_local.sh stop`).
- As imagens de teste ficam em `.local/evidencias/`; apague quando quiser.
- Apague cadastros de rosto que você tenha feito (passo 8).

## O que este guia não cobre
Implantação em servidor, câmeras reais do porto, Spring Boot do Diego, decisões pendentes do grupo (limiares finais, distância e posição da câmera,
texto de consentimento revisado, retenção das imagens) e licenças para uso comercial (Ultralytics YOLO é AGPL-3.0; os pesos do InsightFace são só
para pesquisa). Veja `docs/TESTE_LOCAL.md` e `docs/MODELO.md`.
