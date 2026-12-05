<template>
    <v-container class="plan" fluid>

        <header class="plan__head">
            <h1 class="plan__title">Was kochen wir?</h1>
            <p class="plan__lead">
                Tage antippen, drei Gerichte je Tag, eines festlegen. Was steht, wird zur Einkaufsliste.
            </p>
        </header>

        <v-skeleton-loader v-if="!state" type="list-item-three-line, image"></v-skeleton-loader>

        <template v-else>
            <!-- 1 — the days: a strip from today, not a calendar week -->
            <div class="plan__strip">
                <v-btn
                    v-for="day in state.picker"
                    :key="day.iso"
                    class="chip"
                    :class="{'chip--on': day.on}"
                    :variant="day.on ? 'flat' : 'outlined'"
                    :color="day.on ? 'primary' : undefined"
                    :aria-pressed="day.on"
                    density="compact"
                    @click="toggle(day.iso)"
                >
                    <span class="chip__in">
                        <span class="chip__dow">{{ dowShort(day.iso) }}</span>
                        <span class="chip__num">{{ dayNumber(day.iso) }}</span>
                    </span>
                </v-btn>
            </div>

            <div class="plan__presets">
                <span class="plan__label">Schnell</span>
                <v-btn v-for="preset in state.presets" :key="preset.label" variant="text" size="small"
                       color="primary" class="preset" @click="choose(preset.days)">{{ preset.label }}
                </v-btn>
            </div>

            <v-sheet class="plan__bar" color="transparent">
                <p class="plan__count">
                    <strong>{{ state.days.length }}</strong> {{ state.days.length === 1 ? 'Tag' : 'Tage' }}
                    <span class="dot">·</span>
                    <strong>{{ offers }}</strong> Vorschläge
                    <span class="dot">·</span>
                    <strong>{{ standing }}</strong> festgelegt
                </p>
                <div class="plan__tools">
                    <v-btn variant="text" size="small" prepend-icon="fa-solid fa-shuffle" :loading="busy === 'roll'"
                           @click="act('roll')">Alles neu
                    </v-btn>
                    <v-btn color="primary" size="small" variant="flat" prepend-icon="fa-solid fa-cart-shopping"
                           :disabled="standing === 0" :loading="busy === 'shopping'" @click="act('shopping')">
                        Auf die Einkaufsliste
                    </v-btn>
                </div>
            </v-sheet>

            <v-alert v-if="message" type="info" variant="tonal" density="compact" class="plan__note"
                     closable @click:close="message = ''">{{ message }}
            </v-alert>

            <!-- 2 — one section per day -->
            <section v-for="day in state.days" :key="day.iso" class="dayblock">
                <header class="dayblock__head">
                    <h2 class="dayblock__title">
                        {{ dowLong(day.iso) }}<span class="dayblock__date">{{ dateLong(day.iso) }}</span>
                    </h2>
                    <v-btn variant="text" size="small" prepend-icon="fa-solid fa-rotate"
                           :loading="busy === 'reroll-' + day.iso" @click="reroll(day.iso)">
                        Neue Vorschläge
                    </v-btn>
                </header>

                <!-- decided: the answer takes the room, the candidates fold away -->
                <div v-if="day.planned && day.planned.recipe_id" class="set">
                    <p class="set__label">Festgelegt</p>
                    <div class="set__row">
                        <router-link class="set__name" :to="{name: 'RecipeViewPage', params: {id: day.planned.recipe_id}}">
                            {{ day.planned.title }}
                        </router-link>
                        <span v-if="day.planned.servings" class="set__servings">{{ day.planned.servings }} Portionen</span>
                        <div class="set__tools">
                            <v-btn variant="text" size="small"
                                   :to="{name: 'RecipeViewPage', params: {id: day.planned.recipe_id}}">Rezept
                            </v-btn>
                            <v-btn variant="text" size="small" :loading="busy === 'unplan-' + day.iso"
                                   @click="unplan(day.iso)">Freigeben
                            </v-btn>
                        </div>
                    </div>

                    <v-expansion-panels v-if="day.dishes.length" flat class="set__more">
                        <v-expansion-panel>
                            <v-expansion-panel-title class="set__more-title">Andere Vorschläge</v-expansion-panel-title>
                            <v-expansion-panel-text>
                                <dish-cards :day="day" :busy="busy" :swap="true" @lock="lock"></dish-cards>
                            </v-expansion-panel-text>
                        </v-expansion-panel>
                    </v-expansion-panels>
                </div>

                <!-- open: three dishes, one tap -->
                <div v-else-if="state.needs_seed" class="empty">
                    <p>Für {{ state.days.length === 1 ? 'diesen Tag' : 'diese Tage' }} gibt es noch keine Vorschläge.</p>
                    <v-btn color="primary" variant="flat" size="small" :loading="busy === 'roll'" @click="act('roll')">
                        Drei Gerichte je Tag holen
                    </v-btn>
                </div>

                <dish-cards v-else :day="day" :busy="busy" @lock="lock"></dish-cards>

                <!-- one sentence becomes a recipe, for this day -->
                <form class="wish" @submit.prevent="sendWish(day.iso, !!day.planned)">
                    <v-text-field
                        v-model="wishText[day.iso]"
                        class="wish__field"
                        density="compact"
                        variant="outlined"
                        hide-details
                        prepend-inner-icon="fa-solid fa-wand-magic-sparkles"
                        :disabled="busy === 'wish-' + day.iso"
                        :placeholder="day.planned
                            ? 'Stattdessen etwas anderes — z. B. Kürbissuppe mit Kürbiskernen, 30 Minuten'
                            : 'Eigenes Rezept — z. B. Linsen-Dal mit Spinat, 30 Minuten'"
                    ></v-text-field>
                    <v-btn type="submit" color="primary" size="small"
                           :variant="day.planned ? 'tonal' : 'flat'"
                           :loading="busy === 'wish-' + day.iso"
                           :disabled="!wishText[day.iso]">
                        {{ day.planned ? 'Ersetzen' : 'Schreiben' }}
                    </v-btn>
                    <span class="wish__hint">
                        {{ busy === 'wish-' + day.iso
                            ? 'Die Küche schreibt. Bis zu einer Minute.'
                            : 'Erst wird die Bibliothek durchsucht, dann geschrieben.' }}
                    </span>
                </form>
            </section>
        </template>
    </v-container>
</template>

<script setup lang="ts">
import {computed, onMounted, reactive, ref} from "vue"
import {useRoute, useRouter} from "vue-router"
import {useDjangoUrls} from "@/composables/useDjangoUrls"
import DishCards from "./DishCards.vue"

/**
 * The household's dinner plan, inside Tandoor.
 *
 * The ranking lives in `recipes/plugins/kitchen/plan.py` and arrives as JSON
 * from `/api/plugins/kitchen/plan-data/`: one GET returns a whole screen, one
 * POST takes an action and returns the next screen. Nothing about which dish
 * belongs to which day is decided here — this file is the view.
 *
 * It replaces the Django-rendered page the sidebar used to link out to: leaving
 * the app for a page with Tandoor's template chrome was why nobody used it.
 *
 * The picker is 21 days from today, seven to a row, deliberately not a month
 * calendar: a link may name days outside the horizon, and those are appended at
 * the end so their chips are lit and can be unticked.
 */

interface Dish {
    id: number
    name: string
    image: string | null
    axes: string[]
    minutes: string
}

interface Planned {
    title: string | null
    recipe_id: number | null
    servings: number | null
}

interface Day {
    iso: string
    label: string
    planned: Planned | null
    dishes: Dish[]
}

interface PlanState {
    days: Day[]
    count: number
    presets: { label: string, days: string[] }[]
    picker: { iso: string, label: string, on: boolean }[]
    seed: string
    re: string
    needs_seed: boolean
    ok?: boolean
    message?: string
}

const {getDjangoUrl} = useDjangoUrls()
const route = useRoute()
const router = useRouter()

const state = ref<PlanState | null>(null)
const busy = ref<string>("")
const message = ref<string>("")
const wishText = reactive<Record<string, string>>({})

const offers = computed(() => state.value?.days.reduce((n, d) => n + d.dishes.length, 0) ?? 0)
const standing = computed(() => state.value?.days.filter(d => d.planned && d.planned.recipe_id).length ?? 0)

const DOW = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
const MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]

function parts(iso: string) {
    const [y, m, d] = iso.split("-").map(Number)
    const at = new Date(Date.UTC(y, m - 1, d))
    return {dow: DOW[(at.getUTCDay() + 6) % 7], day: d, month: MONTHS[m - 1]}
}

const dowShort = (iso: string) => parts(iso).dow.slice(0, 2)
const dayNumber = (iso: string) => parts(iso).day
const dowLong = (iso: string) => parts(iso).dow
const dateLong = (iso: string) => `${parts(iso).day}. ${parts(iso).month}`

function query() {
    if (!state.value) return {}
    const q: Record<string, string | string[]> = {days: state.value.days.map(d => d.iso)}
    if (state.value.seed) q.seed = state.value.seed
    if (state.value.re) q.re = state.value.re
    return q
}

async function read(days: string[], seed: string, re: string) {
    const q = new URLSearchParams()
    days.forEach(d => q.append("days", d))
    if (seed) q.set("seed", seed)
    if (re) q.set("re", re)
    const res = await fetch(getDjangoUrl(`api/plugins/kitchen/plan-data/?${q.toString()}`, false), {
        headers: {Accept: "application/json"},
        credentials: "same-origin",
    })
    if (!res.ok) throw new Error(`plan ${res.status}`)
    return await res.json() as PlanState
}

async function send(body: Record<string, unknown>, key: string) {
    busy.value = key
    message.value = ""
    try {
        const res = await fetch(getDjangoUrl("api/plugins/kitchen/plan-data/", false), {
            method: "POST",
            headers: {"Content-Type": "application/json", Accept: "application/json"},
            credentials: "same-origin",
            body: JSON.stringify(body),
        })
        if (!res.ok) throw new Error(`plan ${res.status}`)
        const next = await res.json() as PlanState
        state.value = next
        message.value = next.ok === false ? (next.message ?? "Das hat nicht geklappt.") : (next.message ?? "")
        await router.replace({name: "KitchenPlanPage", query: query()})
    } catch (e) {
        message.value = "Die Küche antwortet gerade nicht."
    } finally {
        busy.value = ""
    }
}

const selected = () => state.value?.days.map(d => d.iso) ?? []

function toggle(iso: string) {
    const now = selected()
    const next = now.includes(iso) ? now.filter(d => d !== iso) : [...now, iso].sort()
    if (!next.length) {
        message.value = "Mindestens ein Tag."
        return
    }
    send({action: "read", days: next, seed: state.value?.seed ?? "", re: state.value?.re ?? ""}, "read")
}

function choose(days: string[]) {
    send({action: "read", days, seed: state.value?.seed ?? "", re: state.value?.re ?? ""}, "read")
}

function act(action: "roll" | "shopping") {
    send({action, days: selected(), seed: state.value?.seed ?? "", re: state.value?.re ?? ""}, action)
}

function reroll(iso: string) {
    send({action: "reroll", days: selected(), seed: state.value?.seed ?? "", re: state.value?.re ?? "", day: iso}, `reroll-${iso}`)
}

function lock(iso: string, recipe: number, replace: boolean) {
    send({
        action: "lock", days: selected(), seed: state.value?.seed ?? "", re: state.value?.re ?? "",
        day: iso, recipe, replace,
    }, `lock-${iso}-${recipe}`)
}

function unplan(iso: string) {
    send({action: "unplan", days: selected(), seed: state.value?.seed ?? "", re: state.value?.re ?? "", day: iso}, `unplan-${iso}`)
}

/**
 * The one request the ranking cannot answer: a dish the library does not have.
 * The backend looks for a name match first (one hit plans it, several are
 * listed, none calls the model), so a wish costs a second and not a minute
 * unless it has to write something new.
 *
 * `replace` is set when a dish already stands on that day: then the household
 * asked for a different dinner, not for a second one.
 */
async function sendWish(iso: string, replace: boolean) {
    const text = (wishText[iso] ?? "").trim()
    if (!text) return
    await send({
        action: "wish", days: selected(), seed: state.value?.seed ?? "", re: state.value?.re ?? "",
        day: iso, text, replace,
    }, `wish-${iso}`)
    wishText[iso] = ""
}

onMounted(async () => {
    const raw = route.query.days
    const days = (Array.isArray(raw) ? raw : raw ? [raw] : []).map(String)
    try {
        state.value = await read(days, String(route.query.seed ?? ""), String(route.query.re ?? ""))
        if (state.value.seed || days.length) await router.replace({name: "KitchenPlanPage", query: query()})
        // Opening the planner and being told to ask for suggestions is a click
        // for nothing: the first visit rolls the four default days itself.
        if (state.value.needs_seed) await act("roll")
    } catch (e) {
        message.value = "Die Küche antwortet gerade nicht."
        state.value = {days: [], count: 0, presets: [], picker: [], seed: "", re: "", needs_seed: true}
    }
})
</script>

<style scoped>
.plan {
    max-width: 1200px;
    padding-bottom: 4rem;
}

.plan__head {
    margin-bottom: 1.1rem;
}

.plan__title {
    font-size: 1.75rem;
    font-weight: 400;
    line-height: 1.15;
    margin: 0 0 0.3rem;
}

.plan__lead {
    color: rgba(var(--v-theme-on-surface), 0.68);
    margin: 0;
    max-width: 46ch;
    font-size: 0.9rem;
}

/* ── the strip of days ─────────────────────────────────────────────── */

.plan__strip {
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
    gap: 4px;
}

.chip {
    min-width: 0;
    height: 46px !important;
    padding: 0 !important;
    letter-spacing: 0;
}

.chip__in {
    display: flex;
    flex-direction: column;
    align-items: center;
    line-height: 1.15;
}

.chip__dow {
    font-size: 0.6rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    opacity: 0.65;
}

.chip--on .chip__dow {
    opacity: 0.85;
}

.chip__num {
    font-size: 0.85rem;
    font-variant-numeric: tabular-nums;
}

.plan__presets {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.15rem 0.35rem;
    margin-top: 0.5rem;
}

.plan__label {
    font-size: 0.65rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), 0.55);
    margin-right: 0.25rem;
}

.preset {
    text-transform: none;
    letter-spacing: 0;
}

/* ── the bar ───────────────────────────────────────────────────────── */

.plan__bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.4rem 1rem;
    margin: 1rem 0 0;
    padding: 0.4rem 0;
    border-top: 1px solid rgba(var(--v-theme-on-surface), 0.12);
    border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.12);
}

.plan__count {
    margin: 0;
    font-size: 0.85rem;
    color: rgba(var(--v-theme-on-surface), 0.7);
}

.plan__count strong {
    color: rgb(var(--v-theme-on-surface));
    font-variant-numeric: tabular-nums;
}

.dot {
    padding: 0 0.35rem;
    opacity: 0.5;
}

.plan__tools {
    display: flex;
    gap: 0.35rem;
}

.plan__note {
    margin-top: 0.9rem;
}

/* ── a day ─────────────────────────────────────────────────────────── */

.dayblock {
    margin-top: 1.9rem;
}

.dayblock__head {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 0.25rem 1rem;
    border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.12);
    padding-bottom: 0.15rem;
}

.dayblock__title {
    font-size: 1.15rem;
    font-weight: 500;
    margin: 0;
}

.dayblock__date {
    margin-left: 0.5rem;
    font-size: 0.7rem;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), 0.55);
}

/* ── a decided day ─────────────────────────────────────────────────── */

.set {
    margin-top: 0.75rem;
    padding: 0.6rem 0.75rem;
    border-left: 3px solid rgb(var(--v-theme-primary));
    background: rgba(var(--v-theme-primary), 0.07);
    border-radius: 0 2px 2px 0;
}

.set__label {
    margin: 0;
    font-size: 0.6rem;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: rgb(var(--v-theme-primary));
}

.set__row {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.25rem 0.85rem;
}

.set__name {
    font-size: 1.15rem;
    color: inherit;
    text-decoration: none;
}

.set__name:hover {
    text-decoration: underline;
}

.set__servings {
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.6);
    font-variant-numeric: tabular-nums;
}

.set__tools {
    margin-left: auto;
    display: flex;
    gap: 0.15rem;
}

.set__more {
    margin-top: 0.25rem;
    background: transparent;
}

.set__more-title {
    min-height: 1.9rem;
    font-size: 0.78rem;
    padding: 0;
}

/* ── wish ──────────────────────────────────────────────────────────── */

.wish {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
    margin-top: 0.75rem;
}

.wish__field {
    flex: 1 1 18rem;
    max-width: 34rem;
}

.wish__hint {
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.55);
}

.empty {
    margin-top: 0.75rem;
    padding: 1.25rem;
    text-align: center;
    border: 1px dashed rgba(var(--v-theme-on-surface), 0.22);
    border-radius: 3px;
}

.empty p {
    margin: 0 0 0.65rem;
    font-size: 0.9rem;
    color: rgba(var(--v-theme-on-surface), 0.7);
}

@media (max-width: 700px) {
    .plan__title {
        font-size: 1.4rem;
    }

    .chip {
        height: 42px !important;
    }

    .set__tools {
        margin-left: 0;
    }
}
</style>
