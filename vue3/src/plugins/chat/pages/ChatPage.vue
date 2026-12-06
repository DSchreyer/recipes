<template>
    <v-container class="chat" fluid>

        <header class="chat__head">
            <div>
                <h1 class="chat__title">Küchen-Chat</h1>
                <p class="chat__lead">
                    Frag in einem Satz: Gerichte suchen, einen Plan, eine Einkaufsliste, ein neues Rezept.
                </p>
            </div>
            <v-btn variant="text" size="small" prepend-icon="fa-solid fa-plus"
                   :disabled="busy || !turns.length" @click="startFresh">Neue Unterhaltung
            </v-btn>
        </header>

        <div class="chat__thread" ref="thread">
            <div v-if="!turns.length && !busy" class="chat__empty">
                <p class="chat__empty-lead">Womit fangen wir an?</p>
                <div class="chat__hints">
                    <v-btn v-for="hint in HINTS" :key="hint" class="hint" variant="outlined"
                           size="small" @click="ask(hint)">{{ hint }}
                    </v-btn>
                </div>
            </div>

            <article v-for="(turn, index) in turns" :key="index" class="turn"
                     :class="'turn--' + turn.role">
                <p class="turn__text">{{ turn.text }}</p>

                <section v-if="turn.cards && turn.cards.length" class="cards">
                    <a v-for="card in turn.cards" :key="card.id + '-' + card.name" class="card"
                       :href="`${basePath}/recipe/${card.id}`" @click.prevent="open(card)">
                        <div class="card__frame">
                            <img v-if="card.image" :src="card.image" :alt="card.name" loading="lazy">
                            <span v-else class="card__mono">{{ card.name.slice(0, 1) }}</span>
                        </div>
                        <div class="card__body">
                            <p class="card__name">
                                <span v-if="card.state" class="card__state">{{ card.state }}</span>
                                {{ card.name }}
                            </p>
                            <p class="card__meta">
                                <span v-if="card.minutes">{{ card.minutes }} Min</span>
                                <span v-if="card.fd" class="card__fd">FD {{ de(card.fd) }}</span>
                                <span v-if="card.protein">{{ de(card.protein) }} g Protein</span>
                                <span v-if="card.kcal">{{ card.kcal }} kcal</span>
                            </p>
                        </div>
                    </a>
                </section>

                <details v-if="turn.steps && turn.steps.length" class="trace">
                    <summary>
                        {{ turn.steps.length }} {{ turn.steps.length === 1 ? 'Blick' : 'Blicke' }} in die Sammlung
                    </summary>
                    <ul>
                        <li v-for="(step, n) in turn.steps" :key="n">
                            <code>{{ step.werkzeug }}</code>
                            <span v-if="step.ergebnis" class="trace__out">{{ step.ergebnis }}</span>
                            <span class="trace__args">{{ args(step.argumente) }}</span>
                        </li>
                    </ul>
                </details>
            </article>

            <article v-if="busy" class="turn turn--assistant turn--busy">
                <p class="turn__text">
                    <span class="dot"></span>
                    {{ waiting }}
                </p>
            </article>

            <p v-if="error" class="chat__error">{{ error }}</p>
        </div>

        <div class="chat__composer">
            <v-textarea v-model="question" class="composer" rows="1" auto-grow max-rows="6"
                        variant="solo-filled" flat hide-details
                        placeholder="z. B. Fünf Hähnchengerichte mit hohem FD"
                        @keydown.enter.exact.prevent="send()"/>
            <v-btn class="composer__send" color="primary" variant="flat" icon="fa-solid fa-paper-plane"
                   :loading="busy" :disabled="!question.trim()" @click="send()"/>
        </div>
    </v-container>
</template>

<script setup lang="ts">
import {nextTick, onMounted, ref} from "vue"
import {useRoute, useRouter} from "vue-router"
import {useDjangoUrls} from "@/composables/useDjangoUrls"

/**
 * The chat window: one sentence in, an answer, the dishes it found and what it
 * looked at.
 *
 * The model decides which tool answers — this page only sends the sentence and
 * draws what came back. Nothing here filters, ranks or knows a recipe; a card's
 * id comes from the tool result, which is why a tile always opens a real
 * recipe.
 */

interface ChatCard {
    id: number
    name: string
    image: string
    url: string
    minutes: number
    servings: number
    rating: number | null
    axes: string[]
    fd: number | null
    protein: number | null
    kcal: number | null
    vegetarian: boolean
}

interface ChatStep {
    werkzeug: string
    argumente: Record<string, unknown>
    ergebnis: string
    karten: number
}

interface Turn {
    role: string
    text: string
    cards: ChatCard[]
    steps: ChatStep[]
}

const HINTS = [
    "Fünf Hähnchengerichte mit hohem FD-Anteil",
    "Was koche ich diese Woche, schnell und vegetarisch?",
    "Was passt zu Chorizo, Rosenkohl und Reis?",
    "Wie ziehe ich einen Fond?",
]

const STORE_KEY = "atlas_kitchen_chat"

const {getDjangoUrl, basePath} = useDjangoUrls()
const route = useRoute()
const router = useRouter()

const turns = ref<Turn[]>([])
const question = ref("")
const busy = ref(false)
const error = ref("")
const waiting = ref("Denkt nach …")
const thread = ref<HTMLElement | null>(null)
const session = ref(localStorage.getItem(STORE_KEY) || "")

const de = (value: number) => String(value).replace(".", ",")

function args(argumente: Record<string, unknown>) {
    const parts = Object.entries(argumente || {})
        .filter(([, value]) => value !== "" && value !== null && value !== undefined)
        .map(([key, value]) => `${key}=${Array.isArray(value) ? value.join(",") : value}`)
    return parts.length ? parts.join(" ") : ""
}

/** A card is a link to the recipe page, inside the SPA. */
function open(card: ChatCard) {
    router.push({name: "RecipeViewPage", params: {id: card.id}})
}

async function scrollDown() {
    await nextTick()
    const element = thread.value
    if (element) element.scrollTop = element.scrollHeight
}

function startFresh() {
    session.value = ""
    localStorage.removeItem(STORE_KEY)
    turns.value = []
    error.value = ""
    question.value = ""
}

async function restore() {
    const query = new URLSearchParams()
    if (session.value) query.set("session", session.value)
    try {
        const res = await fetch(getDjangoUrl(`api/plugins/chat/session/?${query.toString()}`, false),
            {headers: {Accept: "application/json"}, credentials: "same-origin"})
        if (!res.ok) return
        const data = await res.json()
        if (data.session) {
            session.value = data.session
            localStorage.setItem(STORE_KEY, data.session)
        }
        turns.value = (data.messages || []).map((m: any) => ({
            role: m.role, text: m.text || "", cards: m.cards || [], steps: m.steps || [],
        }))
        await scrollDown()
    } catch (e) {
        // A missing conversation is not an error: the page starts empty.
    }
}

async function ask(text: string) {
    const sentence = (text || "").trim()
    if (!sentence || busy.value) return
    question.value = ""
    error.value = ""
    turns.value.push({role: "user", text: sentence, cards: [], steps: []})
    busy.value = true
    const started = Date.now()
    waiting.value = "Denkt nach …"
    const ticker = setInterval(() => {
        const seconds = Math.round((Date.now() - started) / 1000)
        waiting.value = seconds >= 4 ? `Liest in der Sammlung … ${seconds} s` : "Denkt nach …"
    }, 1000)
    await scrollDown()
    try {
        const res = await fetch(getDjangoUrl("api/plugins/chat/turn/", false), {
            method: "POST",
            headers: {"Content-Type": "application/json", Accept: "application/json"},
            credentials: "same-origin",
            body: JSON.stringify({text: sentence, session: session.value}),
        })
        const data = await res.json()
        if (!res.ok || data.ok === false) {
            error.value = data.message || `Der Chat antwortet nicht (${res.status}).`
        } else {
            if (data.session) {
                session.value = data.session
                localStorage.setItem(STORE_KEY, data.session)
            }
            const reply = data.reply || {}
            turns.value.push({
                role: "assistant", text: reply.text || "", cards: reply.cards || [], steps: reply.steps || [],
            })
        }
    } catch (e) {
        error.value = "Die Verbindung zur Küche ist abgebrochen. Nochmal senden."
    } finally {
        clearInterval(ticker)
        busy.value = false
        await scrollDown()
    }
}

function send() {
    return ask(question.value)
}

onMounted(async () => {
    await restore()
    const preset = typeof route.query.q === "string" ? route.query.q : ""
    if (preset) {
        router.replace({name: "KitchenChatPage", query: {}})
        await ask(preset)
    }
})
</script>

<style scoped>
.chat {
    max-width: 62rem;
    padding-bottom: 0;
    display: flex;
    flex-direction: column;
    min-height: calc(100vh - 8rem);
}

.chat__head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 1rem;
    margin-bottom: .75rem;
}

.chat__title {
    font-size: 1.6rem;
    font-weight: 500;
    line-height: 1.2;
}

.chat__lead {
    color: rgba(var(--v-theme-on-surface), .66);
    font-size: .9rem;
    margin-top: .25rem;
}

.chat__thread {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 1.15rem;
    padding: .5rem 0 1rem;
}

.chat__empty {
    padding: 2.5rem 0 1rem;
}

.chat__empty-lead {
    color: rgba(var(--v-theme-on-surface), .6);
    margin-bottom: .75rem;
}

.chat__hints {
    display: flex;
    flex-wrap: wrap;
    gap: .5rem;
}

.hint {
    text-transform: none;
    letter-spacing: 0;
}

.turn {
    max-width: 44rem;
}

.turn--user {
    align-self: flex-end;
    background: rgba(var(--v-theme-primary), .1);
    border-radius: 14px 14px 4px 14px;
    padding: .6rem .9rem;
}

.turn--user .turn__text {
    margin: 0;
}

.turn--assistant .turn__text {
    white-space: pre-line;
    line-height: 1.55;
}

.turn--busy .turn__text {
    color: rgba(var(--v-theme-on-surface), .6);
}

.dot {
    display: inline-block;
    width: .5rem;
    height: .5rem;
    border-radius: 50%;
    margin-right: .45rem;
    background: rgb(var(--v-theme-primary));
    animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
    0%, 100% { opacity: .25; }
    50% { opacity: 1; }
}

.cards {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(9.5rem, 1fr));
    gap: .6rem;
    margin-top: .75rem;
}

.card {
    display: block;
    text-decoration: none;
    color: inherit;
    border-radius: 10px;
    overflow: hidden;
    border: 1px solid rgba(var(--v-theme-on-surface), .1);
    background: rgba(var(--v-theme-surface), .5);
    transition: border-color .15s ease;
}

.card:hover {
    border-color: rgba(var(--v-theme-primary), .5);
}

.card__frame {
    position: relative;
    height: 0;
    padding-top: 66%;
    background: rgba(var(--v-theme-on-surface), .06);
}

.card__frame img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
}

.card__mono {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.6rem;
    color: rgba(var(--v-theme-on-surface), .4);
}

.card__body {
    padding: .45rem .55rem .55rem;
}

/* A tile that was just written says so: the household asked for a new dish and
   needs to see which one it is before it is on a plan. */
.card__state {
    display: inline-block;
    margin-right: .35rem;
    padding: 0 .35rem;
    border-radius: 4px;
    background: #1f7a50;
    color: #fff;
    font-size: .62rem;
    font-weight: 600;
    letter-spacing: .04em;
    text-transform: uppercase;
    vertical-align: .08em;
}

.card__name {
    font-size: .82rem;
    font-weight: 500;
    line-height: 1.25;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
}

.card__meta {
    display: flex;
    flex-wrap: wrap;
    gap: .1rem .5rem;
    margin-top: .3rem;
    font-size: .72rem;
    color: rgba(var(--v-theme-on-surface), .62);
}

.card__fd {
    color: rgb(var(--v-theme-primary));
    font-weight: 600;
}

.trace {
    margin-top: .5rem;
    font-size: .75rem;
    color: rgba(var(--v-theme-on-surface), .55);
}

.trace summary {
    cursor: pointer;
    width: fit-content;
}

.trace ul {
    list-style: none;
    padding: .35rem 0 0;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: .15rem;
}

.trace code {
    font-size: .72rem;
    color: rgba(var(--v-theme-on-surface), .75);
}

.trace__out {
    margin-left: .4rem;
}

.trace__args {
    margin-left: .4rem;
    opacity: .7;
}

.chat__error {
    color: rgb(var(--v-theme-error));
    font-size: .85rem;
}

.chat__composer {
    position: sticky;
    bottom: 0;
    display: flex;
    align-items: flex-end;
    gap: .5rem;
    padding: .6rem 0 1rem;
    background: linear-gradient(to top, rgb(var(--v-theme-background)) 65%, transparent);
}

.composer {
    flex: 1;
}

.composer__send {
    margin-bottom: .25rem;
}

@media (max-width: 700px) {
    .chat {
        padding-inline: .75rem;
        padding-bottom: 5.5rem;
    }

    .turn {
        max-width: 100%;
    }

    .cards {
        grid-template-columns: repeat(auto-fill, minmax(8rem, 1fr));
    }

    .chat__composer {
        position: fixed;
        left: 0;
        right: 0;
        bottom: 3.6rem;
        padding: .5rem .75rem .6rem;
    }
}
</style>
