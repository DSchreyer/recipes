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

            <!-- What the household wants, before the ranking runs. One quiet
                 strip: name, the two diet switches, time, how many dishes are
                 left, and the search. -->
            <section class="pre">
                <span class="pre__label">Vorauswahl</span>

                <!-- v-btn, not v-chip: VChip renders as an empty comment in this
                     app's Vuetify setup, and a switch that does not draw is worse
                     than a plain one that does. -->
                <v-btn v-for="m in MODES" :key="m.value" class="pre__chip"
                       :class="{'pre__chip--on': filters.mode === m.value}" rounded="pill"
                       :variant="filters.mode === m.value ? 'tonal' : 'outlined'"
                       :color="filters.mode === m.value ? 'primary' : undefined" size="small"
                       :prepend-icon="m.icon" :aria-pressed="filters.mode === m.value"
                       @click="setMode(m.value)">{{ m.label }}</v-btn>

                <span class="pre__sep"></span>

                <v-btn class="pre__time" variant="text" size="small" rounded="pill"
                       prepend-icon="fa-regular fa-clock" @click="cycleTime">
                    {{ filters.max ? `≤ ${filters.max} Min` : 'Zeit egal' }}
                </v-btn>

                <v-text-field v-model="filters.q" class="pre__q" density="compact" variant="solo-filled"
                              flat hide-details clearable prepend-inner-icon="fa-solid fa-magnifying-glass"
                              placeholder="Zutat oder Gericht" @update:model-value="queueSearch"/>

                <span v-if="state.pool" class="pre__count" :class="{'pre__count--none': !state.pool.matched}">
                    <template v-if="filters.mode === 'mix'">
                        aus {{ state.pool.total }} Gerichten
                    </template>
                    <template v-else>
                        {{ state.pool.matched }} von {{ state.pool.total }} Gerichten
                    </template>
                </span>
                <v-btn v-if="hasFilters" class="pre__reset" variant="text" size="small"
                       prepend-icon="fa-solid fa-xmark" @click="resetFilters">Zurücksetzen
                </v-btn>

                <!-- One sentence, only where it is needed: a mix is not the same
                     question as a filter, and the strip has to say so once. -->
                <p v-if="filters.mode === 'mix'" class="pre__hint">
                    Eine Karte mit viel Protein, eine vegetarische, eine in unter 30 Minuten – nie
                    zwei mit demselben Hauptbestandteil.
                </p>
            </section>

            <v-sheet class="plan__bar" color="transparent">
                <p class="plan__count">
                    <strong>{{ state.days.length }}</strong> {{ state.days.length === 1 ? 'Tag' : 'Tage' }}
                    <span class="dot">·</span>
                    <strong>{{ offers }}</strong> {{ offers === 1 ? 'Vorschlag' : 'Vorschläge' }}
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
                        <span v-if="day.planned.nutrition" class="set__nut">
                            FD {{ de(day.planned.nutrition.fd) }} ·
                            {{ day.planned.nutrition.kcal }} kcal ·
                            {{ Math.round(day.planned.nutrition.protein) }} g Protein
                        </span>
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
                                <dish-cards :day="day" :busy="busy" :swap="true" @lock="lock"
                                            @open="open"></dish-cards>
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

                <template v-else>
                    <dish-cards :day="day" :busy="busy" @lock="lock" @open="open"></dish-cards>
                    <!-- A filter that leaves a day empty is still an answer: the
                         household should see which wish was too narrow, not a gap. -->
                    <p v-if="!day.dishes.length" class="noff">
                        Nichts in der Bibliothek passt zu dieser Vorauswahl.
                        <template v-if="hasFilters">Nimm eine Bedingung heraus.</template>
                    </p>
                </template>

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

        <recipe-dialog :dish="shown" :iso="shownIso" :busy="busy"
                       :swap="!!shownIso && !!dayPlanned(shownIso)" @close="shown = null"
                       @lock="lockFromDialog"></recipe-dialog>
    </v-container>
</template>

<script setup lang="ts">
import {computed, onMounted, reactive, ref} from "vue"
import {useRoute, useRouter} from "vue-router"
import {useDjangoUrls} from "@/composables/useDjangoUrls"
import DishCards from "./DishCards.vue"
import RecipeDialog from "./RecipeDialog.vue"
import type {DishRow} from "./DishCards.vue"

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

interface Dish extends DishRow {
}

interface Planned {
    title: string | null
    recipe_id: number | null
    servings: number | null
    nutrition?: { fd: number, kcal: number, protein: number } | null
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
    filters: PlanFilters
    pool?: { total: number, matched: number }
    needs_seed: boolean
    ok?: boolean
    message?: string
}

const {getDjangoUrl} = useDjangoUrls()
const route = useRoute()
const router = useRouter()

interface PlanFilters {
    mode: string
    max: number
    q: string
}

const state = ref<PlanState | null>(null)
const filters = reactive<PlanFilters>({mode: "mix", max: 0, q: ""})

/** The five questions the household actually asks of a dinner. */
const MODES: { value: string, label: string, icon: string }[] = [
    {value: "mix", label: "Mischung", icon: "fa-solid fa-shuffle"},
    {value: "protein", label: "Viel Protein", icon: "fa-solid fa-dumbbell"},
    {value: "veg", label: "Vegetarisch", icon: "fa-solid fa-leaf"},
    {value: "quick", label: "Schnell", icon: "fa-solid fa-bolt"},
    {value: "weekend", label: "Wochenende", icon: "fa-solid fa-wine-glass"},
]
const shown = ref<DishRow | null>(null)
const shownIso = ref<string>("")
let searchTimer: ReturnType<typeof setTimeout> | null = null
const busy = ref<string>("")
const message = ref<string>("")
const wishText = reactive<Record<string, string>>({})

const offers = computed(() => state.value?.days.reduce((n, d) => n + d.dishes.length, 0) ?? 0)
const standing = computed(() => state.value?.days.filter(d => d.planned && d.planned.recipe_id).length ?? 0)
const hasFilters = computed(() => filters.mode !== "mix" || filters.max > 0 || !!filters.q.trim())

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
const de = (value: number) => String(value).replace(".", ",")

function query() {
    if (!state.value) return {}
    const q: Record<string, string | string[]> = {days: state.value.days.map(d => d.iso)}
    if (state.value.seed) q.seed = state.value.seed
    if (state.value.re) q.re = state.value.re
    if (filters.mode !== "mix") q.mode = filters.mode
    if (filters.max) q.max = String(filters.max)
    if (filters.q.trim()) q.q = filters.q.trim()
    return q
}

/** The four switches travel with every request, so a lock never silently
 *  throws away the reason the household saw these dishes. */
function withFilters(body: Record<string, unknown>) {
    return {...filters, q: filters.q.trim(), ...body}
}

async function read(days: string[], seed: string, re: string) {
    const q = new URLSearchParams()
    days.forEach(d => q.append("days", d))
    if (seed) q.set("seed", seed)
    if (re) q.set("re", re)
    if (filters.mode !== "mix") q.set("mode", filters.mode)
    if (filters.max) q.set("max", String(filters.max))
    if (filters.q.trim()) q.set("q", filters.q.trim())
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
            body: JSON.stringify(withFilters(body)),
        })
        if (!res.ok) throw new Error(`plan ${res.status}`)
        const next = await res.json() as PlanState
        state.value = next
        if (next.filters) {
            filters.mode = next.filters.mode || "mix"
            filters.max = next.filters.max || 0
        }
        message.value = next.ok === false ? (next.message ?? "Das hat nicht geklappt.") : (next.message ?? "")
        await router.replace({name: "KitchenPlanPage", query: query()})
    } catch (e) {
        message.value = "Die Küche antwortet gerade nicht."
    } finally {
        busy.value = ""
    }
}

const selected = () => state.value?.days.map(d => d.iso) ?? []

function resetFilters() {
    filters.mode = "mix"
    filters.max = 0
    filters.q = ""
    reload()
}

/** A mode is a choice, not a switch: tapping the active one goes back to the mix. */
function setMode(value: string) {
    filters.mode = filters.mode === value ? "mix" : value
    reload()
}

/** One control instead of three: egal → 30 → 45 → egal. */
const TIMES = [0, 30, 45]
function cycleTime() {
    const index = TIMES.indexOf(filters.max)
    filters.max = TIMES[(index + 1) % TIMES.length]
    reload()
}

/**
 * A search field that fires on every keystroke would send a request per letter.
 * 350 ms is under the time it takes to type the next word and over the time a
 * request takes on this box.
 */
function queueSearch() {
    if (searchTimer) clearTimeout(searchTimer)
    searchTimer = setTimeout(reload, 350)
}

function reload() {
    send({action: "read", days: selected(), seed: state.value?.seed ?? "", re: state.value?.re ?? ""},
        "filters")
}

function open(dish: DishRow) {
    shown.value = dish
    shownIso.value = state.value?.days.find(d => d.dishes.some(x => x.id === dish.id))?.iso ?? ""
}

function dayPlanned(iso: string) {
    return !!state.value?.days.find(d => d.iso === iso)?.planned?.recipe_id
}

/** Planning from inside the popup: the same action, then the popup closes
 *  because the card behind it has already changed. */
function lockFromDialog(iso: string, recipe: number, replace: boolean) {
    shown.value = null
    lock(iso, recipe, replace)
}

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
    // The filters are part of the link: opening a shared plan must show the
    // same dishes, not the same days with a different question asked.
    const mode = String(route.query.mode ?? "")
    // Old links carry protein=1 / veg=1: they still open the same question.
    filters.mode = mode
        || (String(route.query.protein ?? "") === "1" ? "protein"
            : String(route.query.veg ?? "") === "1" ? "veg" : "mix")
    filters.max = Number(route.query.max ?? 0) || 0
    filters.q = String(route.query.q ?? "")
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

/* ── the pre-selection ─────────────────────────────────────────────── */

.pre {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem 0.8rem;
    margin-top: 0.9rem;
    padding: 0.55rem 0;
    border-top: 1px solid rgba(var(--v-theme-on-surface), 0.1);
    border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.1);
}

.pre__label {
    font-size: 0.62rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), 0.5);
}

.pre__chip {
    text-transform: none;
    letter-spacing: 0;
    font-size: 0.78rem;
    height: 32px !important;
    border-color: rgba(var(--v-theme-on-surface), 0.22) !important;
}

.pre__chip--on {
    border-color: transparent !important;
    font-weight: 500;
}

.pre__chip--on .v-icon {
    opacity: 0.9;
}

.pre__sep {
    width: 1px;
    height: 20px;
    background: rgba(var(--v-theme-on-surface), 0.14);
    margin: 0 0.15rem;
}

.pre__time {
    text-transform: none;
    letter-spacing: 0;
    font-size: 0.78rem;
    color: rgba(var(--v-theme-on-surface), 0.7) !important;
    padding-inline: 0.4rem;
}

.pre__hint {
    flex: 1 0 100%;
    margin: 0;
    font-size: 0.72rem;
    line-height: 1.4;
    color: rgba(var(--v-theme-on-surface), 0.55);
}

.pre__q {
    flex: 1 1 10rem;
    max-width: 16rem;
    min-width: 10rem;
}

/* 32 px, like the switches beside it — a taller field breaks the baseline
   of a strip that is otherwise one line of equal-height controls. */
.pre__q :deep(.v-field) {
    min-height: 34px;
}

.pre__q :deep(.v-field__input) {
    min-height: 34px;
    padding-top: 0;
    padding-bottom: 0;
    font-size: 0.8rem;
}

.pre__q .v-field {
    border-radius: 999px;
    font-size: 0.82rem;
    min-height: 34px;
}

.pre__count {
    margin-left: auto;
    font-size: 0.74rem;
    font-variant-numeric: tabular-nums;
    color: rgba(var(--v-theme-on-surface), 0.7);
    white-space: nowrap;
}

.pre__count--none {
    color: rgb(var(--v-theme-error));
}

.pre__reset {
    text-transform: none;
    letter-spacing: 0;
    font-size: 0.76rem;
}

@media (max-width: 760px) {
    .pre {
        gap: 0.45rem 0.6rem;
    }

    .pre__sep {
        display: none;
    }

    .pre__q {
        flex: 1 1 100%;
        max-width: none;
    }

    .pre__count {
        margin-left: 0;
    }
}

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

.set__nut {
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.66);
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

.noff {
    margin: 0.6rem 0 0;
    font-size: 0.85rem;
    color: rgba(var(--v-theme-on-surface), 0.62);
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

    .set__nut {
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.66);
    font-variant-numeric: tabular-nums;
}

.set__tools {
        margin-left: 0;
    }
}
</style>
