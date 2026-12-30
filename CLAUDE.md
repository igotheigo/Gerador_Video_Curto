# Crecrole: notas para quem for mexer

Projeto do Igor. Responder em português do Brasil, curto e direto. Na VM, ele quer **um bloco só** para colar no terminal.

## Mapa

| Arquivo | O que faz |
|---|---|
| `crecrole/roteiro.py` | lê o roteiro e casa as cenas antigas com as novas quando o texto muda |
| `crecrole/banco.py` | histórias em `dados/historias/<id>/historia.json`; limites e valores padrão |
| `crecrole/copia.py` | cópia diária em `dados/copias` (por atalhos), baixar tudo, recuperar e abrir uma cópia baixada |
| `crecrole/contas.py` | usuários, senhas (scrypt), sessões, código do primeiro acesso e comando do terminal |
| `crecrole/postagem.py` | postagens com data: o que foi agendado, estado em cada rede, cancelar, tentar de novo |
| `crecrole/buffer.py` | único arquivo que conhece a API do Buffer |
| `crecrole/midia.py` | recebe arquivos, confere pelo conteúdo, faz miniatura |
| `crecrole/voz.py` | Kokoro (padrão), Edge TTS e gravação; apara e iguala o volume; guarda por conteúdo |
| `crecrole/equalizador.py` | faixas, suavizador de S e efeitos de voz (monstro, gruta…); entra depois do alinhamento |
| `crecrole/alinhar.py` | tempo de cada palavra, com o texto já conhecido (alinhamento forçado) |
| `crecrole/plano.py` | linha do tempo e pedido de montagem de cada cena |
| `crecrole/conferencia.py` | conferência antes de gerar: uma função por regra, em `REGRAS` |
| `crecrole/movimento.py`, `legenda.py`, `cena.py` | câmera, tremor, personagem, legenda e os quadros da cena |
| `crecrole/sons/`, `sons.json` | os 165 efeitos e o catálogo: nome, grupo, o que toca, duração, volume na mistura e apelidos |
| `extras/sons/` | refaz os efeitos: `receitas.txt`, fontes em `acervo.json`, créditos em `extras/CREDITOS-SONS.md` |
| `crecrole/som.py` | mistura, música e efeitos que abaixam na fala, volume em -14 LUFS |
| `crecrole/trabalho.py` | faz um trabalho inteiro num processo à parte |
| `crecrole/fila.py`, `servidor.py` | fila (um por vez) e rotas |
| `crecrole/static/` | página, em módulos JS sem etapa de build; `mola.js` tem as molas e os gestos; `rascunho.js`, o texto que ainda não chegou ao servidor; `copia.js`, a cópia de segurança |
| `instalacao/` | instalador, cartão do Homer e gerador do bloco |

## Regras

- Nada pesado roda dentro do servidor: vai para a fila, em processo que pode ser cancelado e devolve a memória.
- Todo arquivo final passa por `gravando()`: nunca fica nada pela metade.
- Mudou como a cena ou a voz é feita? Troque `MUDANCA` em `plano.py` ou `voz.py`, senão o que está guardado continua igual.
- Marcação no fim da linha vale para a cena toda; no meio, a partir da palavra. Foi combinado com o Igor.
- Na página, todo texto de fora passa pelo `html` de `nucleo.js`, que escapa sozinho. Não montar HTML na mão.
- Toda rota exige sessão, menos as de `ABERTAS` em `servidor.py`. Rota com `{hid}` já confere o dono sozinha (`so_a_minha`). `tests/test_contas.py` percorre todas: rota nova entra no teste sem mexer nele.
- Combinado com o Igor: cada um vê só as suas histórias, nem o administrador abre as dos outros. Músicas e efeitos são de todos.
- `postar` é a permissão de postar nas contas de redes do Igor. Toda rota de postagem usa `pode_postar`; ligar o Buffer é só do administrador.
- **Nada pode sair duas vezes.** Criar postagem nunca é repetido sozinho: sem resposta clara, o estado vira `incerto` e o programa procura no Buffer antes de tentar de novo.
- O vídeo agendado é uma cópia em `envios/`: mudar a história depois não muda o que vai ao ar.
- Postar de novo o que já saiu na mesma rede só com `repetir`, depois que a pessoa viu a pergunta (`Conflito`, 409). Por isso a postagem que foi ao ar nunca sai de `envios.json`: some da lista com `fora`.
- **Dois aparelhos:** `texto_rev` conta as mudanças do roteiro. A página manda a versão de onde partiu; se não é a atual, o servidor devolve 409 com o texto de lá e a pessoa escolhe. Nunca juntar nem escolher sozinho.
- **Cópias:** história que volta é sempre nova e sem postagens. Chave do Buffer, senhas e sessões ficam de fora. A cópia diária usa atalhos (hard links), e isso só é seguro porque tudo é gravado por `gravando()`: arquivo mudado no lugar mudaria a cópia junto.
- O que vem num `.zip` é de fora: `copia.abrir` monta a história campo por campo. Campo novo na história? Acrescente lá e em `tests/test_copia.py`.
- Disco cheio não pode matar a fila, a limpeza nem a partida do servidor: `tests/test_disco_cheio.py`.
- `12.png` com `12.mp4`: a cena usa o vídeo e a imagem fica de reserva (`distribuir_nomes` manda o clipe por último).
- A chave do Buffer fica em `dados/contas/redes.json` (0600), nunca volta para a tela e só vai para `api.buffer.com` e `uploads.buffer.com`.
- `tests/buffer_falso.py` valida os pedidos contra um esquema escrito a partir da documentação de 23/12/2026 (YouTube e `needsApproval`: 28/12/2026). Nunca foi testado com uma conta de verdade: se o Buffer mudar, acerte o esquema junto.
- Som novo: linha em `extras/sons/receitas.txt`, fonte em `acervo.json` e `python extras/sons/montar.py <nome>` (sem nome, refaz tudo e os créditos). **Só gravação CC0** ou síntese nossa: o Igor ganha dinheiro com os vídeos. Confira a licença na ficha de cada gravação, não na do acervo.
- Não tire nem troque o nome de um som que já existe: roteiros antigos usam. Som enviado ganha do básico de mesmo nome e de qualquer apelido.
- Mudou a lista de sons? Atualize também `retencao/08-sons-do-crecrole.md` no projeto do Claude: é por ela que os agentes escritores sabem o que existe.
- Conferência: "arrume" é só para o que tira dinheiro, não funciona ou estraga a cena; o resto é "olhe". Ela aconselha e **nunca impede de gerar**. As regras vêm do checklist de retenção do Igor (documento `retencao/01` do projeto do Claude): se ele mudar, mude aqui. Regra nova pede teste em `tests/test_conferencia.py`, e a história boa de lá tem de continuar sem nenhum aviso.
- A conferência imita o comportamento do programa (pose ignorada em `movimento.quando_trocar`, clipe que congela em `cena.Clipe`). Mudou lá? Mude aqui.
- `roteiro.tempo_de_fala` foi calibrado com a voz do servidor. Trocou a voz padrão? Meça de novo.
- **Formato:** `h["tela"]` é `vertical` ou `horizontal`; leia sempre por `banco.tela_de(h)`, porque história antiga não tem o campo, e o tamanho por `config.formato(qual, tela)`. Trocar é com `banco.mudar_tela`, que também muda o lugar da legenda. Regra nova na conferência olha os `LIMITES` da tela; os da horizontal são sugestão nossa, sem fonte.
- Medida que não pode mudar com o formato (tremor, cartão de cena vazia) usa o lado menor, `min(w, h)`.
- Vídeo longo não pode encher a memória: `som.py` mistura em blocos de 30 s, `voz.py` grava a cada 60 falas e `roteiro.py` só compara cenas próximas quando o texto é grande. Mexeu? Meça com 10 minutos ou mais.
- Horizontal não passa pelo Buffer, que só publica Shorts: `postagem.py` recusa e a tela leva ao YouTube Studio.
- Kwai é na mão, sem hashtag. No Facebook, o Buffer não tem o rótulo de IA.
- O Igor usa TikTok, Instagram e YouTube, que ocupam as três vagas do Buffer grátis, e deixou o Facebook de lado (28/12/2026). O Facebook continua no código e só aparece na tela com uma Página ligada.
- YouTube: título e categoria são obrigatórios no Buffer, só vai como Short de até 3 minutos, sem `<` nem `>`, marcado como "não é para crianças" e sem o rótulo de IA, porque as imagens são desenho. O título nasce vazio de propósito: o nome da história pode entregar o final.
- Voz clonada, quando existir, é de quem enviou: não pode aparecer na lista dos outros.
- Só existe um administrador. O código do primeiro acesso prova que a pessoa tem o terminal: não criar o administrador sem ele.
- Pedidos que mudam algo exigem o cabeçalho `X-Crecrole`, e o endereço tem de ser IP, nome curto ou `*.ts.net`.
- A VM não tem faixas livres para redes novas do Docker: manter `network_mode: bridge`.
- **O repositório é público: nada de roteiros, imagens, vídeos ou voz do Igor aqui**, nem um trecho em teste ou exemplo. Invente as frases.
- **Modelo de voz: sempre o completo (`model.onnx`), nunca o int8.** O int8 apita em 4.800 e 9.600 Hz e chia; foi por isso que o Igor largou as vozes do servidor até a 1.7.0. `test_sem_apito_nas_vozes_do_servidor` mede.
- Voz misturada: receita em `voz.LOCAIS` (`de`) e um lugar em `VAGAS`, sempre o de uma voz chinesa, porque o modelo aceita exatas 54. O `diz` vem de medida. Não mude a receita nem o nome de uma voz que já existe: histórias prontas usam.
- Trocou o arquivo de um modelo? Pasta nova no `CATALOGO` (`pasta` e `antiga`), senão quem volta para a versão anterior fica sem as vozes do servidor.
- Mudou modelo, mistura, tom ou `ACABAMENTO`? Troque `MUDANCA_LOCAL`, que refaz só as vozes do servidor e poupa as do Edge.
- **Nada pode encolher a "boca":** baixar o tom sem `formant=preserved` fecha as vogais e o brasileiro vira português de Portugal (o Igor ouviu isso no primeiro monstro, 29/12/2026).
- Equalizador parado não entra no pedido (`limpar` devolve `{}`): assim a voz guardada continua valendo. Efeito novo não pode atrasar o começo da fala, senão a legenda sai do tempo.
- Voz padrão é a do servidor (Kokoro, Apache-2.0): o Igor quer monetizar e nenhum documento público da Microsoft diz se as do Edge podem ser usadas assim. Manter o aviso na tela.
- O `onnxruntime` vem com telemetria ligada; `ORT_DISABLE_TELEMETRY=1` (config.py e Dockerfile) desliga. Não tirar.
- `sherpa-onnx` fica em 1.13.8: a série 2 tirou o fonetizador e o Kokoro deixa de falar português.
- **Visual: seguir à risca o `APPLE.md`** ([Pico_Cluster](https://github.com/igotheigo/Pico_Cluster/blob/main/APPLE.md)), pedido do Igor em 23/12/2026. Releia antes de mexer em qualquer tela e confira depois, capítulo por capítulo.
  - Vidro só no que flutua: barra do alto, abas, janelas, menu e avisos. Nunca vidro sobre vidro. Conteúdo em `.folha`, sólida.
  - Nada de movimento com tempo fixo no que o dedo toca: use `Mola` e `gesto` (`mola.js`). Sem quique; quique leve só depois de um gesto com embalo.
  - O que entra por um lado sai pelo mesmo lado. Janela e menu nascem de onde a pessoa tocou.
  - Dá para desfazer? Faça e ofereça **Desfazer** no aviso. Perguntar antes é só para o que não tem volta.
  - Toda peça nova precisa funcionar com menos movimento, menos transparência, mais contraste e tema escuro.
  - Letra do aparelho. Letra grande mais junta, pequena mais solta. Nada de `letter-spacing` igual para tudo.

## Publicar uma versão

1. `python -m pytest` e `python tests/e2e.py`.
2. Aumente `VERSAO` em `crecrole/config.py` (renova o cache da página).
3. `python instalacao/gerar_bloco.py manifesto`, commit e push.
4. `python instalacao/gerar_bloco.py bloco HEAD`, commit e push do bloco. Entregue `instalacao/crecrole-bloco.txt`.
