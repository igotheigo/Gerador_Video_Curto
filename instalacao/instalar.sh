# shellcheck shell=bash
# Crecrole - instalacao e atualizacao na VM. Roda dentro do bloco colavel (bash <<'INSTALAR').
REV=@REV@
RESUMO=@RESUMO@
REPO=igotheigo/Gerador_Video_Curto
IP=${CR_IP:-100.80.17.50}
BASE=${CR_BASE:-/opt/crecrole}
HOMER=http://$IP:8083
STAMP=$(date +%Y%m%d-%H%M%S)
nada() { echo "ERRO: $1"; echo "Nada foi alterado."; exit 1; }

echo "== Crecrole: gerador de videos curtos (versao ${REV:0:7}) =="
for C in docker curl tar sha256sum; do
  if command -v "$C" > /dev/null 2>&1; then :; else nada "o comando $C nao existe nesta maquina."; fi
done
if docker compose version > /dev/null 2>&1 < /dev/null; then DC="docker compose"
elif command -v docker-compose > /dev/null 2>&1; then DC="docker-compose"
else nada "docker compose nao encontrado."; fi
if docker info > /dev/null 2>&1 < /dev/null; then :; else nada "o Docker nao esta respondendo."; fi
if [ "$(uname -m)" = x86_64 ]; then :; else nada "esta versao so roda em processador x86_64."; fi
if command -v ip > /dev/null 2>&1; then
  if ip -4 -o addr show | grep -q " $IP/"; then :; else nada "o endereco $IP nao esta nesta maquina. O Tailscale esta ligado?"; fi
fi
mkdir -p "$(dirname "$BASE")"
LIVRE=$(df -Pk "$(dirname "$BASE")" | awk 'NR==2 {print int($4 / 1048576)}')
if [ "${LIVRE:-0}" -ge 5 ]; then :; else nada "preciso de 5 GB livres no disco e so ha ${LIVRE:-0}."; fi

RODANDO=$(docker ps -aq -f name=^crecrole$ < /dev/null)
if [ -n "$RODANDO" ] && [ -z "$(ls "$BASE/app/compose.yaml" 2>/dev/null)" ]; then
  nada "ja existe um container chamado crecrole que nao veio deste instalador."; fi
PORTA=$(sed -n "s/.*\"$IP:\([0-9]*\):8000\".*/\1/p" "$BASE/app/compose.yaml" 2>/dev/null | head -1)
if [ -z "$PORTA" ]; then
  USADAS=$( (ss -ltnH 2>/dev/null; docker ps --format '{{.Ports}}' < /dev/null | tr ',' '\n') | grep -oE ':[0-9]+( |->)' | tr -dc '0-9\n')
  for P in 8790 8791 8792 8793 8794 8795; do
    if echo "$USADAS" | grep -qx "$P"; then :; else PORTA=$P; break; fi
  done
  if [ -n "$PORTA" ]; then :; else nada "as portas 8790 a 8795 ja estao em uso."; fi
fi
URL=http://$IP:$PORTA
N=$(nproc); if [ "$N" -gt 4 ]; then N=4; fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
echo "-- 1/5 baixando do GitHub e conferindo"
if curl -fsSL --retry 2 --max-time 180 -o "$TMP/src.tgz" "https://codeload.github.com/$REPO/tar.gz/$REV"; then :; else
  nada "nao consegui baixar do GitHub."; fi
mkdir -p "$TMP/src" "$TMP/app"
if tar -xzf "$TMP/src.tgz" -C "$TMP/src" --strip-components=1; then :; else nada "o pacote baixado esta estragado."; fi
if (cd "$TMP/src" && echo "$RESUMO  MANIFESTO" | sha256sum --status -c && sha256sum --quiet -c MANIFESTO) > "$TMP/chk" 2>&1; then :; else
  head -4 "$TMP/chk"; nada "os arquivos baixados nao conferem com esta versao."; fi
while read -r S F; do
  mkdir -p "$TMP/app/$(dirname "$F")"
  cp "$TMP/src/$F" "$TMP/app/$F" || nada "falha ao preparar $F."
done < "$TMP/src/MANIFESTO"
echo "   $(grep -c . "$TMP/src/MANIFESTO") arquivos conferidos (sha256)"
cat > "$TMP/app/compose.yaml" <<COMPOSE
# Crecrole - gerado pelo instalador. So no IP do Tailscale. Dados em $BASE/dados.
services:
  crecrole:
    build: .
    image: crecrole:local
    container_name: crecrole
    restart: unless-stopped
    init: true
    network_mode: bridge
    ports:
      - "$IP:$PORTA:8000"
    user: "1000:1000"
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    cpus: $N
    mem_limit: 4g
    environment:
      CRECROLE_CPUS: "$N"
      TZ: America/Fortaleza
    volumes:
      - $BASE/dados:/data
    labels:
      com.centurylinklabs.watchtower.enable: "false"
COMPOSE

vivo() { curl -fsS --max-time 4 "$URL/health" 2>/dev/null | grep -q '"ok":true'; }
FAZER=1; FRESCO=1; COPIA=""
if [ -d "$BASE" ]; then FRESCO=0; fi
if [ -d "$BASE/app" ] && diff -rq "$TMP/app" "$BASE/app" > /dev/null 2>&1 && vivo; then FAZER=0; fi

desfazer() {
  echo "Desfazendo..."
  (cd "$BASE/app" 2>/dev/null && $DC -p crecrole down < /dev/null > /dev/null 2>&1)
  rm -rf "$BASE/app"
  if [ -n "$COPIA" ]; then
    mv "$COPIA" "$BASE/app"
    (cd "$BASE/app" && $DC -p crecrole up -d --build < /dev/null > /dev/null 2>&1)
    echo "Deixei o Crecrole como estava, na versao anterior."
  else
    if [ "$FRESCO" = 1 ]; then rm -rf "$BASE"; fi
    docker image rm crecrole:local < /dev/null > /dev/null 2>&1
    echo "Deixei a VM como estava."
  fi
  exit 1
}

if [ "$FAZER" = 1 ]; then
  echo "-- 2/5 gravando em $BASE"
  ANTIGA=$(docker images -q crecrole:local < /dev/null 2>/dev/null)
  mkdir -p "$BASE/dados" || nada "nao consegui criar $BASE."
  if [ -z "$(ls -A "$BASE/dados")" ]; then chown 1000:1000 "$BASE/dados"; fi
  if [ -d "$BASE/app" ]; then COPIA="$BASE/app.bak-$STAMP"; mv "$BASE/app" "$COPIA"; fi
  if cp -r "$TMP/app" "$BASE/app" && diff -rq "$TMP/app" "$BASE/app" > /dev/null 2>&1; then :; else
    echo "ERRO: falha ao gravar os arquivos."; desfazer; fi
  echo "-- 3/5 montando a imagem (na primeira vez baixa uns 250 MB e leva alguns minutos)"
  if (cd "$BASE/app" && $DC -p crecrole up -d --build < /dev/null > "$TMP/up.log" 2>&1); then :; else
    echo "ERRO: o docker compose falhou:"; tail -8 "$TMP/up.log"; desfazer; fi
  OK=0
  for _ in $(seq 1 45); do if vivo; then OK=1; break; fi; sleep 2; done
  if [ "$OK" = 1 ]; then :; else
    echo "ERRO: o servico nao respondeu em $URL"; docker logs --tail 10 crecrole < /dev/null 2>&1; desfazer; fi
  NOVA=$(docker images -q crecrole:local < /dev/null)
  if [ -n "$ANTIGA" ] && [ "$ANTIGA" = "$NOVA" ]; then :; elif [ -n "$ANTIGA" ]; then docker rmi "$ANTIGA" < /dev/null > /dev/null 2>&1; fi
  ls -d "$BASE"/app.bak-* 2>/dev/null | sort -r | tail -n +3 | while read -r D; do rm -rf "$D"; done
else
  echo "-- 2/5 e 3/5: esta versao ja esta instalada e respondendo"
fi

echo "-- 4/5 testando video, vozes e recorte (na primeira vez baixa uns 600 MB de modelos do GitHub)"
docker exec crecrole python -m crecrole.teste < /dev/null > "$TMP/teste.log" 2>&1
if grep -q '^VIDEO_OK' "$TMP/teste.log"; then :; else
  echo "ERRO: o teste de video falhou:"; tail -5 "$TMP/teste.log"
  if [ "$FAZER" = 1 ]; then desfazer; else exit 1; fi
fi
FALHAS=$(grep -E '^(LOCAL|RECORTE)_FALHOU' "$TMP/teste.log" | sed 's/^LOCAL_FALHOU/   vozes do servidor:/; s/^RECORTE_FALHOU/   recorte:/' | cut -c1-190)
grep -E '^(VIDEO|LOCAL|RECORTE)_OK' "$TMP/teste.log" | sed 's/^VIDEO_OK/   video:/; s/^LOCAL_OK/   vozes do servidor:/; s/^RECORTE_OK/   recorte:/'
if grep -q '^EDGE_OK' "$TMP/teste.log"; then echo "   vozes da Microsoft: respondendo"
else echo "   vozes da Microsoft: nao responderam a esta VM agora (sao opcionais)"; fi

echo "-- 5/5 cartao no Homer"
HC=$(docker ps --format '{{.Names}} {{.Image}}' < /dev/null | awk '$2 ~ /(^|\/)homer(:|@|$)/ {print $1; exit}')
HD=""; DIZH="nao achei o Homer rodando; nao mexi nele."; CARTAO=0; NOVO=0
if [ -n "$HC" ]; then
  HD=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/www/assets"}}{{.Source}}{{end}}{{end}}' "$HC" < /dev/null)
  DIZH="nao achei o config.yml do Homer; nao mexi nele."
fi
if [ -n "$HD" ] && [ -f "$HD/config.yml" ]; then
  cp -p "$HD/config.yml" "$HD/config.yml.bak-$STAMP"
  R=$(docker run --rm --network none -v "$HD":/a -v "$BASE/app/instalacao":/p:ro crecrole:local \
    python -I /p/homer.py por /a/config.yml "$URL" < /dev/null 2>/dev/null | tail -1)
  case "$R" in
    HOMER_OK*) CARTAO=1; NOVO=1; DIZH="cartao criado no grupo ${R#HOMER_OK }. Copia: $HD/config.yml.bak-$STAMP"
      if curl -fsS --max-time 8 "$HOMER/assets/config.yml" 2>/dev/null | grep -q "$URL"; then :; else
        DIZH="$DIZH (mas o Homer em $HOMER ainda nao mostra o arquivo novo)"; fi ;;
    HOMER_NADA*) rm -f "$HD/config.yml.bak-$STAMP"; CARTAO=1; DIZH="o cartao ja estava la." ;;
    *) rm -f "$HD/config.yml.bak-$STAMP"; DIZH="nao mexi no Homer: ${R#HOMER_RECUSEI }" ;;
  esac
fi
echo "   $DIZH"

echo
if [ -z "$FALHAS" ]; then echo "PRONTO: Crecrole no ar em $URL"; else
  echo "ATENCAO: Crecrole no ar em $URL, mas uma parte falhou no teste:"; echo "$FALHAS"
  echo "   Ele tenta de novo no primeiro uso. Se repetir, me mande este texto."; fi
echo "Conferido: arquivos (sha256), pagina respondendo e os testes acima."
COD=$(docker exec crecrole python -m crecrole.contas codigo < /dev/null 2>/dev/null | sed -n 's/^CODIGO //p')
if [ -n "$COD" ]; then
  echo
  echo "PRIMEIRO ACESSO: abra $URL e crie a sua conta de administrador com este codigo:"
  echo
  echo "    $COD"
  echo
  echo "As historias que ja existirem ficam na sua conta."
fi
echo
echo "Para desfazer:"
if [ "$NOVO" = 1 ] || { [ "$CARTAO" = 1 ] && [ -z "$COPIA" ]; }; then
  echo "  docker run --rm -v $HD:/a -v $BASE/app/instalacao:/p:ro crecrole:local python -I /p/homer.py tirar /a/config.yml $URL"; fi
if [ -n "$COPIA" ]; then
  echo "  cd $BASE/app && $DC -p crecrole down; cd $BASE && rm -rf app && mv $COPIA app && cd app && $DC -p crecrole up -d --build"
else
  echo "  cd $BASE/app && $DC -p crecrole down --rmi local; cd / && rm -rf $BASE"
  echo "  (isso apaga tambem as historias e os videos feitos nele)"
fi
