# Crecrole

Gerador de vídeos de histórias: curtos em pé (1080×1920), para TikTok, YouTube Shorts, Instagram e Kwai, e longos
deitados (1920×1080), para o YouTube.
Você escreve o roteiro, envia as imagens ou clipes de cada cena, e ele faz a narração, a legenda com a palavra
falada em destaque, os efeitos, a música e a montagem. Roda no seu servidor, sem placa de vídeo.

## Usar

1. **Roteiro:** uma linha por cena.
2. **Cenas:** em cada uma, um clipe, poses em sequência, fundo + personagem recortado ou uma imagem.
   *Enviar vários arquivos* distribui tudo pelo nome: `08.mp4`, `12 fundo.png`, `12 personagem.png`, `9-1.png`, `9-2.png`.
   Se vierem `12.png` e `12.mp4`, a cena usa o vídeo e a imagem fica de reserva.
3. **Voz e som:** um narrador, uma voz por personagem ou a sua gravação. Música, efeitos e estilo da legenda.
4. **Vídeo:** prévia rápida (funciona mesmo sem imagens) e vídeo final para baixar.

```text
A primeira flecha rasgou a lona. [tremor] [som: flecha]
Guarda: Abra o portão, forasteiro! [som: trombeta]
+ Ela nem respirou.
```

| No roteiro | O que faz |
|---|---|
| linha nova | cena nova |
| `+` no começo | outra fala na mesma cena |
| `Nome:` | fala de personagem (o nome precisa estar na lista de personagens) |
| `[tremor]`, `[tremor: leve]`, `[tremor: forte]` | a câmera treme |
| `[som: flecha]` | toca um efeito |
| `[pausa: 1]` | silêncio, em segundos |
| `[pose]` | troca de pose naquela palavra |
| `# texto` | lembrete, não entra no vídeo |

Tremor e som no **fim** da linha valem desde o começo da cena; no **meio**, a partir daquela palavra.

**Se a conexão cair**, o roteiro fica guardado no aparelho e vai sozinho quando ela voltar. Se a mesma história foi
mudada em dois aparelhos, a página mostra os dois textos e pergunta qual fica.

## Vídeo horizontal, para o YouTube

Em **Nova história**, escolha **Horizontal**. Numa história que já existe, use **⋯ > Mudar para horizontal** (dá para voltar).
O roteiro, a voz e os sons são os mesmos; o que muda:

- O vídeo sai em 1920×1080, com a legenda embaixo e mais palavras por vez. As imagens rendem melhor em 16:9: as em pé
  são cortadas em cima e embaixo.
- Cabem até 400 cenas. Arquivo da cena 100 em diante leva três números: `100.png`, `112 fundo.png`.
- A **Conferência** passa a olhar para 8 minutos, o mínimo do YouTube para pôr anúncio no meio do vídeo, e afrouxa o ritmo.
  Esses limites de ritmo são sugestão nossa, não regra do YouTube.
- O Buffer só publica Shorts. Baixe o vídeo e envie pelo **YouTube Studio**; o botão está na aba **Vídeo**.

Demora mais. Um teste de 10 minutos, com 149 cenas e 2 núcleos, levou uns 8 minutos na voz e 8 no vídeo final, com menos de
1 GB de memória, e o arquivo ficou com 300 MB. A voz fica guardada: depois, só as linhas mudadas são refeitas.

## Vozes e equalizador

Além das vozes prontas, há seis feitas aqui: cada uma é a média de duas vozes do Kokoro. A descrição ao lado do nome vem de
medida, não de gosto.

| Voz | Jeito | Feita de |
|---|---|---|
| Alex | masculina, média | original |
| Severino | masculina, grave | Alex e Onyx |
| Bento | masculina, grave, escura | Alex e Nicola |
| Santa | masculina, média, viva | original |
| Cícero | masculina, média, lenta | Alex e George |
| Raimundo | masculina, grave, viva | Santa e Lewis |
| Dora | feminina, média, clara | original |
| Rosa | feminina, média, viva | Dora e Sarah |
| Inês | feminina, aguda | Dora e Sara |

Em **Voz e som**, cada voz tem um **Equalizador**, inclusive as do Edge:

- **Efeito:** Monstro, Assombração, Gruta, Atrás da porta ou Rádio antigo.
- **Grave, Médio e Agudo:** de −6 a +6, com 1,5 dB por passo.
- **S e X:** abaixa só esses sons, em três níveis, sem abafar o resto.

O volume da fala e o tempo da legenda não mudam. A gravação feita por você não passa pelo equalizador.

## Efeitos sonoros

São 165, todos livres para vídeo que dá dinheiro. No Roteiro, o botão **Som** procura, toca e escreve a marcação; em
**Voz e som** dá para enviar os seus. Acento e maiúscula não importam, e apelidos comuns também valem (`[som: lobo]` toca o uivo).
Se o nome não existir, o vídeo sai sem ele e o aviso sugere o mais parecido.

| Grupo | Sons |
|---|---|
| Aves | asas, asas grandes, bicadas, coruja, filhotes, galinha, galo, gavião, gralha, passarinhos, pato, pomba, revoada |
| Bichos | abelhas, bode, boi, burro, cachorro, cascavel, cobra, galope, gato, grilos, monstro, morcegos, mosca, ovelha, rato, rosnado, rugido, sapo, uivo |
| Gente | assobio, bebê, choro, espanto, espirro, grito, mastigando, multidão, ofegante, palmas, risada, risada malvada, risadas, ronco, sopro, suspiro, sussurros, torcida, tosse, vaia |
| Passos | arrastando, passos, passos correndo, passos de gigante, passos na água, passos na lama, passos na madeira, passos na pedra, passos nas folhas |
| Batalha | arco, armadura, berrante, chicote, escudo, espada, espada saindo, espadas, faca, flecha, flecha passando, flechada, golpe no ar, grito de guerra, impacto, marcha, queda, rufar de tambor, soco, tambor de guerra, trombeta |
| Casa e objetos | batida na porta, baú, bigorna, brinde, carimbo, carroça, cavando, chave, chave caindo, chaves, corrente, esfregando, machado, madeira quebrando, martelo, moedas, panela, pano, pano rasgando, papel, papel amassando, papel rasgando, porta abrindo, porta batendo, portão, pote quebrando, rangido, serrote, sineta, sino, sinos, uma batida, vidro quebrando |
| Natureza | árvore caindo, desmoronamento, folhas, galho quebrando, pedra arrastando, pedras, tempestade, terremoto, trovão, trovão longe, vento, vento forte |
| Água | água caindo, bebendo, bolhas, chuva, fervendo, goteira, mergulho, rio |
| Fogo | acendendo, explosão, fogueira, labareda, pavio |
| Narrativa | brilho, coração, derrota, descoberta, engraçado, escorregão, lembrança, magia, mistério, passagem, sorrateiro, subida, suspense, susto, tensão, tique-taque, triste, virada, vitória, zumbido |
| Música curta | flauta, sanfona, triângulo, viola, zabumba |

O que cada um toca está em [`crecrole/sons.json`](crecrole/sons.json); de onde veio, em [`extras/CREDITOS-SONS.md`](extras/CREDITOS-SONS.md).

## Conferência antes de gerar

Na aba **Vídeo**, a linha **Conferência** mostra quantos pontos há para arrumar, sempre atualizada. Ela não impede de gerar.
Ao tocar, o programa gera só a voz, para saber os tempos de verdade, e separa três listas: **arrume**, **vale olhar** e
**só você pode responder**. Tocar num ponto leva à linha do roteiro ou à cena.

Ele confere a duração do vídeo e da abertura, imagem parada por mais de 4 segundos, `[pose]` que não funciona, vídeo mais curto que
a cena, som que não existe ou invade a cena seguinte, quantidade de sons, pausas, tremores, vozes, falas, legenda, tamanho das imagens e música.

## Instalar ou atualizar na VM

Cole no terminal o conteúdo de [`instalacao/crecrole-bloco.txt`](instalacao/crecrole-bloco.txt). Ele baixa a versão
certa daqui, confere os arquivos, monta o container (até 4 vCPUs e 4 GB), testa e mostra como desfazer. O programa fica
em `/opt/crecrole/app` e as histórias em `/opt/crecrole/dados`; atualizar não mexe nas histórias.

Em outra máquina: `mkdir dados && sudo chown 1000 dados && docker compose up -d --build` e abra `http://127.0.0.1:8790`.

## Postar nas redes

Com o vídeo final pronto, a aba **Vídeo** ganha **Agendar postagem**. O Crecrole envia o arquivo ao
[Buffer](https://buffer.com), que publica no TikTok, no Instagram (conta profissional), no YouTube (Shorts de até 3 minutos) e no Facebook (Página)
na hora marcada, mesmo com o servidor desligado. O plano grátis do Buffer aceita três contas. No Kwai é na mão: o Crecrole
deixa o vídeo e o texto sem hashtag prontos.

Para ligar: **Conta, Redes sociais**. É preciso uma chave de API do Buffer com `account:read`, `posts:read`,
`posts:write`, `assets:read` e `assets:write`. Ela fica só em `dados/contas`.

O que já foi ao ar começa desmarcado, e o programa pergunta antes de postar o mesmo vídeo outra vez na mesma rede.

## Cópia de segurança

Em **Conta, Cópia de segurança**:

- **No servidor:** uma cópia por dia das histórias, das músicas e dos efeitos enviados, por 7 dias, em `dados/copias`. Os
  arquivos iguais não ocupam espaço de novo. Com menos de 3 GB livres no disco, ficam só as 2 mais novas.
- **Baixar tudo:** um `.zip` com roteiros, imagens, gravações, vídeos finais, músicas e efeitos da pessoa. É a única cópia
  que sobrevive se o disco do servidor falhar.
- **Recuperar história:** traz de volta uma apagada ou a versão de antes, sempre como história nova.
- **Abrir cópia baixada:** traz de volta as histórias de um `.zip`, neste ou em outro Crecrole.

Senhas, sessões e a chave do Buffer nunca entram nas cópias. Postagens também não: o que voltou de uma cópia não é postado de novo.

## Usuários

- **Primeiro acesso:** a instalação mostra um código no terminal. Com ele você cria a conta de administrador. Para ver o
  código de novo: `docker exec crecrole python -m crecrole.contas codigo`.
- **Outras pessoas:** o administrador cria o acesso na tela da conta e manda a senha provisória, que vale 7 dias e é
  trocada na primeira entrada. Ele também pode suspender, criar outra senha ou apagar.
- **Quem vê o quê:** cada pessoa só alcança as próprias histórias; nem o administrador abre as dos outros pela página.
  Quem tem acesso ao servidor continua podendo ler os arquivos. Músicas e efeitos são de todos, e só quem enviou ou o
  administrador apaga.
- **Esqueceu a senha de administrador:** `docker exec crecrole python -m crecrole.contas senha igor`.

As senhas ficam embaralhadas com scrypt em `dados/contas`. Mesmo com login, publique só numa rede sua, como o Tailscale:
a página não usa https.

## O que ele usa

| Peça | Para quê | Licença |
|---|---|---|
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) com [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 1.13.8 | vozes do servidor, três originais e seis misturadas por nós | Apache-2.0 |
| [edge-tts](https://github.com/rany2/edge-tts) | vozes do Microsoft Edge, opcionais (ver aviso abaixo) | LGPL-3.0 |
| [Omnilingual ASR](https://github.com/facebookresearch/omnilingual-asr) 300M CTC | achar o tempo de cada palavra na sua gravação | Apache-2.0 |
| [IS-Net](https://github.com/xuebinqin/DIS), modelo do [rembg](https://github.com/danielgatis/rembg) | recortar personagens | Apache-2.0 |
| FFmpeg (do pacote imageio-ffmpeg) e OpenCV | imagem e som | GPL-3.0 e Apache-2.0 |
| Montserrat | letra da legenda do vídeo (a página usa a letra do aparelho) | OFL-1.1 |

**Vozes do Edge e monetização:** o acesso é não oficial, e
[nenhum documento público da Microsoft diz](https://learn.microsoft.com/answers/a/12839267) se o áudio pode ser usado
para ganhar dinheiro (resposta de um moderador do fórum dela, junho de 2026). Por isso o padrão são as vozes do servidor.

Os três modelos (350, 279 e 170 MB) são baixados na instalação ou no primeiro uso e ficam em `dados/modelos`.
Os efeitos sonoros vêm de gravações CC0 (domínio público) e de síntese nossa: [`extras/sons`](extras/sons) monta todos de novo.

## Mexer no código

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest httpx playwright graphql-core
.venv/bin/python -m pytest                 # ~3 min; na primeira vez baixa os modelos
.venv/bin/python tests/e2e.py /tmp/fotos   # percorre a página num Chromium do tamanho de um celular
```

Regras, mapa dos arquivos e como publicar uma versão: [`CLAUDE.md`](CLAUDE.md).
