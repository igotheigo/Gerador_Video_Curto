"""Um Buffer de mentira. O esquema foi escrito a partir de https://developers.buffer.com (lido em 23/12/2026; YouTube e needsApproval em 28/12/2026):
os pedidos do Crecrole passam por um validador GraphQL de verdade, entao campo com nome errado ou faltando da erro aqui tambem."""
import base64
import json
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from graphql import build_schema, graphql_sync

ESQUEMA = build_schema("""
scalar DateTime scalar OrganizationId scalar ChannelId scalar PostId scalar AssetId scalar IdeaId scalar DraftId scalar TagId
enum Service { bluesky facebook googlebusiness instagram linkedin mastodon pinterest startPage substack threads tiktok twitter whatsapp youtube }
enum ChannelType { account business channel group page profile }
enum PostStatus { draft error needs_approval scheduled sending sent }
enum SchedulingType { notification automatic }
enum ShareMode { addToQueue shareNext shareNow customScheduled }
enum PostType { carousel event ghost_post offer post reel regularVideo short story thread whats_new }
enum PostTypeFacebook { post story reel }
enum AssetStatus { ready processing failed }
enum PostSortableKey { dueAt createdAt } enum SortDirection { asc desc }
type Organization { id: OrganizationId! name: String! ownerEmail: String }
type Account { organizations: [Organization!]! }
type Channel { id: ChannelId! name: String! displayName: String service: Service! type: ChannelType! isDisconnected: Boolean! isLocked: Boolean! isQueuePaused: Boolean! avatar: String! }
type PostPublishingError { message: String! rawError: String supportUrl: String }
type Post { id: PostId! status: PostStatus! text: String! dueAt: DateTime sentAt: DateTime createdAt: DateTime! externalLink: String error: PostPublishingError channelId: ChannelId! }
type PostsEdge { node: Post! } type PageInfo { hasNextPage: Boolean! endCursor: String } type PostsResults { edges: [PostsEdge!]! pageInfo: PageInfo! }
type Asset { id: AssetId status: AssetStatus! type: String! } type AssetEdge { node: Asset! } type AssetsResult { edges: [AssetEdge!]! }
input ChannelsInput { organizationId: OrganizationId! } input PostInput { id: PostId! } input DeletePostInput { id: PostId! } input AssetsInput { ids: [AssetId!]! organizationId: OrganizationId! }
input PostSortInput { field: PostSortableKey! direction: SortDirection! }
input PostsFiltersInput { channelIds: [ChannelId!] status: [PostStatus!] startDate: DateTime endDate: DateTime }
input PostsInput { organizationId: OrganizationId! filter: PostsFiltersInput sort: [PostSortInput!] }
input VideoMetadataInput { thumbnailOffset: Int title: String }
input VideoAssetInput { id: AssetId metadata: VideoMetadataInput thumbnailUrl: String url: String }
input AssetInput { video: VideoAssetInput }
input TikTokPostMetadataInput { isAiGenerated: Boolean isBrandedContent: Boolean isBrandOrganic: Boolean title: String }
input InstagramPostMetadataInput { type: PostType! shouldShareToFeed: Boolean! isAiGenerated: Boolean firstComment: String }
input FacebookPostMetadataInput { type: PostTypeFacebook! firstComment: String }
enum YoutubePrivacy { public private unlisted } enum YoutubeLicense { youtube creativeCommon }
input YoutubePostMetadataInput { categoryId: String embeddable: Boolean isAiGenerated: Boolean license: YoutubeLicense madeForKids: Boolean notifySubscribers: Boolean privacy: YoutubePrivacy title: String type: PostType }
input PostInputMetaData { tiktok: TikTokPostMetadataInput instagram: InstagramPostMetadataInput facebook: FacebookPostMetadataInput youtube: YoutubePostMetadataInput }
input CreatePostInput { aiAssisted: Boolean assets: [AssetInput!]! channelId: ChannelId! draftId: DraftId dueAt: DateTime ideaId: IdeaId metadata: PostInputMetaData mode: ShareMode!
  needsApproval: Boolean! saveToDraft: Boolean schedulingType: SchedulingType! source: String tagIds: [TagId!] text: String }
interface MutationError { message: String! }
type InvalidInputError implements MutationError { message: String! } type LimitReachedError implements MutationError { message: String! } type VoidMutationError implements MutationError { message: String! }
type PostActionSuccess { post: Post } type DeletePostSuccess { id: PostId! }
union PostActionPayload = PostActionSuccess | InvalidInputError | LimitReachedError
union DeletePostPayload = DeletePostSuccess | VoidMutationError
type Query { account: Account! channels(input: ChannelsInput!): [Channel!]! post(input: PostInput!): Post! posts(after: String, first: Int, input: PostsInput!): PostsResults! assets(input: AssetsInput!): AssetsResult! }
type Mutation { createPost(input: CreatePostInput!): PostActionPayload! deletePost(input: DeletePostInput!): DeletePostPayload! }
""")
CHAVE = "chave-de-mentira-0123456789"


class BufferFalso:
    def __init__(self):
        self.canais = [dict(id="c-tt", name="igor.historias", displayName="Igor Histórias", service="tiktok", type="account"), dict(id="c-ig", name="igor_ig", displayName=None, service="instagram", type="business"),
                       dict(id="c-fb", name="Contos do Sertão", displayName="Contos do Sertão", service="facebook", type="page"), dict(id="c-x", name="igorx", displayName=None, service="twitter", type="profile"),
                       dict(id="c-yt", name="Contos do Igor", displayName="Contos do Igor", service="youtube", type="channel")]
        for c in self.canais:
            c.update(isDisconnected=False, isLocked=False, isQueuePaused=False, avatar="")
        self.zerar()
        falso = self

        class M(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                falso.atender(self)

            def log_message(self, *_):
                pass
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), M)
        self.porta = self.srv.server_port
        self.url = f"http://127.0.0.1:{self.porta}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def zerar(self):
        self.posts, self.assets, self.modo, self.pedidos, self.lento = {}, {}, "normal", [], 0

    def atender(self, h):
        tam = int(h.headers.get("Content-Length") or 0)
        h.close_connection = True
        if self.modo == "cai no envio" and h.path == "/uploads":
            h.rfile.read(min(tam, 1000))
            h.connection.close()
            return
        corpo = b""
        while len(corpo) < tam:
            corpo += h.rfile.read(min(65536, tam - len(corpo)))
            if self.lento and h.path == "/uploads":
                time.sleep(self.lento)
        self.pedidos.append((h.path, dict(h.headers)))
        if h.headers.get("Authorization") != f"Bearer {CHAVE}":
            return self.dizer(h, 401, {"message": "Unauthorized"})
        if self.modo == "devagar":
            return self.dizer(h, 429, {"window": "15m"}, {"Retry-After": "600"})
        if h.path == "/uploads":
            if self.modo == "sem permissao":
                return self.dizer(h, 403, {"message": "Missing scope assets:write"})
            assert h.headers["Tus-Resumable"] == "1.0.0" and h.headers["Content-Type"] == "application/offset+octet-stream" and int(h.headers["Upload-Length"]) == len(corpo)
            ficha = dict(p.split(" ") for p in h.headers["Upload-Metadata"].split(","))
            assert base64.b64decode(ficha["organizationId"]) == b"org1" and base64.b64decode(ficha["filename"]).endswith(b".mp4") and corpo[4:8] == b"ftyp"
            a = f"asset{len(self.assets) + 1}"
            self.assets[a] = corpo
            return self.dizer(h, 201, {"id": a, "type": "video", "mimeType": "video/mp4", "status": "ready"})
        d = json.loads(corpo)
        if self.modo == "erro 502" and "createPost" in d["query"]:
            return self.dizer(h, 502, {})
        r = graphql_sync(ESQUEMA, d["query"], root_value=self, variable_values=d["variables"], type_resolver=lambda v, *_: v["__typename"])
        if self.modo == "cai depois de criar" and "createPost" in d["query"]:
            h.connection.close()                         # criou, mas a resposta se perdeu
            return
        saida = {"data": r.data}
        if r.errors:
            saida["errors"] = [{"message": e.message, "extensions": getattr(e.original_error, "ext", {"code": "GRAPHQL_VALIDATION_FAILED"})} for e in r.errors]
        self.dizer(h, 200, saida)

    @staticmethod
    def dizer(h, codigo, d, mais=()):
        b = json.dumps(d).encode()
        h.send_response(codigo)
        for k, v in {"Content-Type": "application/json", "Content-Length": str(len(b)), "Connection": "close", **dict(mais)}.items():
            h.send_header(k, v)
        h.end_headers()
        h.wfile.write(b)

    # ---- o que o GraphQL chama
    def account(self, _):
        return {"organizations": [{"id": "org1", "name": "My Organization"}]}

    def channels(self, _, input):
        return self.canais

    def _achar(self, i):
        if i not in self.posts:
            e = Exception("Post not found")
            e.ext = {"code": "NOT_FOUND"}
            raise e
        return self.posts[i]

    def post(self, _, input):
        return self._achar(input["id"])

    def posts_(self, input):
        f = input["filter"]
        return [p for p in self.posts.values() if p["channelId"] in f["channelIds"] and p["status"] in f["status"]]

    def assets_(self, input):
        return {"edges": [{"node": {"id": i, "status": "ready", "type": "video"}} for i in input["ids"]]}

    def createPost(self, _, input):
        c = next(c for c in self.canais if c["id"] == input["channelId"])
        quando = datetime.fromisoformat(input["dueAt"].replace("Z", "+00:00"))
        if self.modo == "fila cheia" and c["service"] == "instagram":
            return {"__typename": "LimitReachedError", "message": "You've reached the limit of 10 scheduled posts."}
        yt = input["metadata"].get("youtube") or {}
        if c["service"] == "youtube" and not (yt.get("title") and yt.get("categoryId") and len(yt["title"]) <= 100):
            return {"__typename": "InvalidInputError", "message": "YouTube posts require a title. YouTube posts require a category."}
        if input["needsApproval"] or not input.get("text") or set(input["metadata"]) != {c["service"]} or input["assets"][0]["video"]["id"] not in self.assets or quando < datetime.now(timezone.utc) or input["mode"] != "customScheduled":
            return {"__typename": "InvalidInputError", "message": "Invalid post"}
        i = f"post{len(self.posts) + 1}"
        self.posts[i] = {"id": i, "status": "scheduled", "text": input["text"], "dueAt": input["dueAt"], "createdAt": input["dueAt"], "channelId": c["id"], "metadata": input["metadata"], "externalLink": None, "error": None, "sentAt": None}
        return {"__typename": "PostActionSuccess", "post": self.posts[i]}

    def deletePost(self, _, input):
        self._achar(input["id"])
        del self.posts[input["id"]]
        return {"__typename": "DeletePostSuccess", "id": input["id"]}


# "posts" e "assets" sao tambem o nome do que fica guardado; o GraphQL chega por aqui
ESQUEMA.query_type.fields["posts"].resolve = lambda raiz, _i, input, **_: {"edges": [{"node": p} for p in raiz.posts_(input)], "pageInfo": {"hasNextPage": False}}
ESQUEMA.query_type.fields["assets"].resolve = lambda raiz, _i, input: raiz.assets_(input)
