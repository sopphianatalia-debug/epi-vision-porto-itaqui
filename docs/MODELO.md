# O modelo de visão (a parte que não está no repositório)

O arquivo do modelo (`best.pt` / `best_cores.pt`) **não está no Git**: tem dezenas de MB, é
gerado por treinamento e muda a cada rodada. Aqui está o que ele é e como foi feito.

## Qual arquivo o sistema usa hoje (atualizado em 06/12/2026)
- **`best.pt` (modelo original, em uso):** treinado no Mac da Sophia com o dataset `Construction-Site-Safety-27`, 10 classes. É o arquivo apontado por
  `PPE_DETECTOR_MODEL_PATH` nos testes locais de câmera, incidente e reconhecimento facial. O caminho de treino fica dentro do arquivo.
- **`best_cores.pt` (rodada 1, candidato, ainda não ligado ao sistema):** retreinado no Colab para incluir coletes de outras cores (inclusive azul), também com as
  mesmas 10 classes. Trocar um pelo outro é decisão do grupo, depois de teste com colete azul na câmera real.
- **`best_cores_gb.pt` (rodada 2, experimental, NÃO usar):** 14 classes (acrescenta luvas e botas). Reprovou no teste de luvas (veja abaixo).
- Os arquivos `.pt` seguem o `.gitignore` (`*.pt`), salvo decisão em contrário registrada no fim deste documento.

## O que é
- Modelo **YOLOv8n** (Ultralytics), versão pequena, ajustada (fine-tuning) para detectar EPIs.
- Classes base (10): Hardhat, Mask, NO-Hardhat, NO-Mask, NO-Safety Vest, Person, Safety Cone,
  Safety Vest, machinery, vehicle. O serviço `epi_ppe` converte esses nomes em tipos de EPI
  (capacete, colete etc.) e ignora as classes "NO-*": ausência é decidida pelas Regras, não pelo modelo.

## Como foi treinado
- **Rodada 1 (cores):** treino no Google Colab (GPU T4, `docs/notebooks/retreino_epi_vision_cores.ipynb`) para incluir coletes de outras cores
  (inclusive azul). Resultado na validação: capacete mAP50 0,889; colete 0,918; pessoa 0,883;
  média geral 0,725.
- **Rodada 2 (luvas e botas) — executada em 05/12/2026, resultado experimental, NÃO adotada.**
  Notebook `docs/notebooks/retreino2_luvas_botas.ipynb` (a versão efetivamente executada está no Drive da Sophia e pode ter pequenas diferenças:
  chave do Roboflow em Secret do Colab, conferência das classes e comparação com o modelo antigo).
  - Parte do `best_cores.pt`; acrescenta `Gloves`, `Boots`, `NO-Gloves`, `NO-Boots` (14 classes) com o Ultralytics Construction-PPE (CC BY 4.0, 800 imagens de treino
    repetidas 2 vezes + 200 de validação) sobre o dataset antigo (4.404 treino / 357 validação / 184 teste). Treino final: 6.004 / 557 / 184, 50 épocas, T4, 1,48 h.
  - Um detector auxiliar pré-rotulou luvas e botas nas imagens antigas. **Luvas pré-rotuladas foram descartadas**, porque marcavam mão nua como luva
    (amostra com bebê no colo, braços, peito); ficaram só botas pré-rotuladas (confiança mínima 0,70).
  - **Regressão (mesma validação, 357 imagens antigas):** Hardhat 0,885 → 0,881; Safety Vest 0,914 → 0,921; Person 0,917 → 0,908; mAP50 geral 0,727 → 0,751. Passou (queda máxima 0,03).
    Observação: a comparação com os valores fixos antigos (0,889/0,918/0,883) em validação diferente deu um falso alarme; compare sempre os dois modelos no mesmo conjunto.
  - **Classes novas (validação mista de 557 imagens, mAP50):** Gloves 0,758; Boots 0,719; NO-Boots 0,680; NO-Gloves 0,515 (recall 0,478).
  - **Teste com fotos reais (2 fotos, 06/12/2026):** botas, capacete, colete e pessoa certos. Luvas pretas de verdade saíram com confiança 0,58 e 0,50; já **duas mãos nuas
    de um trabalhador segurando ferramenta foram marcadas como `Gloves` com 0,87 e 0,64**, isto é, a confiança nem separou luva de mão nua. É um erro que esconderia uma infração.
  - **Conclusão:** não usar o modelo para luvas. O teste foi pequeno (2 fotos); falta um teste controlado (mão vazia e mão com objeto, com e sem luva), um teste de calçado comum
    para as botas e mais variedade de dados (datasets do Roboflow com licença conferida) para um retreino 3. Nada disso foi decidido pelo grupo.

## Limitações conhecidas (honestas)
- O modelo é pequeno (yolov8n) e a confiança do capacete/colete oscila; por isso a demo usa
  confiança mínima 0,60 e, abaixo disso, o resultado é "indeterminado", nunca violação.
- Coletes com cores incomuns e pessoas muito próximas da câmera (cabeça cortada pelo quadro)
  geram "sem observação" em vez de decisão.
- Parte do dataset de luvas/botas tem imagens geradas por IA e enquadramento de perto.
- Luvas: o modelo da rodada 2 confunde mão nua que segura objeto com luva (veja acima). Não confiar em luvas/botas do modelo experimental.

## Como obter ou treinar o seu
1. Instale `ultralytics` e treine com seu dataset em formato YOLO, ou use o notebook do Colab.
2. Salve o `best.pt` fora do Git (ex.: `~/modelos/`).
3. Rode a demo apontando para ele: `python scripts/start_demo.py --model ~/modelos/best.pt`.
Sem modelo, use `--mock` para ver o fluxo completo com detecções simuladas.

## Créditos dos dados
- Ultralytics Construction-PPE (CC BY 4.0)
- Dataset de coletes (autor "college", CC BY 4.0)

## Licenças (conferir antes de qualquer uso comercial ou publicação)
- **Ultralytics YOLO** (código e pesos derivados): AGPL-3.0; uso comercial exige licença da Ultralytics.
- **Ultralytics Construction-PPE:** CC BY 4.0 (exige atribuição, já citada acima).
- **Datasets do Roboflow Universe** usados no dataset antigo (`construction-site-safety` v27, `safety-vest-detection` v1): licença de cada um ainda precisa ser conferida.
- **InsightFace** (reconhecimento facial): os modelos pré-treinados são só para pesquisa e uso não comercial.
