<template>
    <v-container class="today" fluid>
        <header class="today__head">
            <div>
                <h1 class="today__title">Heute</h1>
                <p class="today__date">{{ todayLabel }}</p>
            </div>
            <div class="today__head-actions">
                <v-btn icon="$search" variant="text" :to="{name: 'SearchPage', params: {query: ''}}"
                       aria-label="Rezepte durchsuchen"></v-btn>
            </div>
        </header>

        <section class="today__section">
            <h2 class="today__h2">
                Geplant
                <span v-if="todayPlan.length" class="today__count">{{ todayPlan.length }}</span>
            </h2>

            <div v-if="todayPlan.length" class="plan">
                <article v-for="entry in todayPlan" :key="entry.id" class="plan__row">
                    <div class="plan__thumb" @click="openPlan(entry)">
                        <recipe-image :recipe="entry.recipe ?? undefined" height="100%" width="100%"></recipe-image>
                    </div>
                    <div class="plan__text" @click="openPlan(entry)">
                        <div class="plan__name">{{ planName(entry) }}</div>
                        <div class="plan__meta">{{ planMeta(entry) }}</div>
                    </div>
                    <cook-log-quick v-if="entry.recipe" :recipe="entry.recipe" :servings="entry.servings" compact
                                    class="plan__log"></cook-log-quick>
                </article>
            </div>

            <div v-else class="today__empty">
                <p class="today__empty-text">Nichts geplant für heute.</p>
                <div class="today__empty-actions">
                    <v-btn variant="tonal" color="create" size="small" prepend-icon="$create">
                        Gericht planen
                        <model-edit-dialog model="MealPlan" :item-defaults="{fromDate: new Date()}"
                                           @create="loadPlan"></model-edit-dialog>
                    </v-btn>
                    <v-btn variant="text" size="small" :to="{name: 'RecipeWishPage'}">Rezept wünschen</v-btn>
                    <v-btn variant="text" size="small" :to="{name: 'MealPlanPage'}">Wochenplan</v-btn>
                </div>
            </div>
        </section>


        <section v-if="cooked.length" class="today__section">
            <h2 class="today__h2">Zuletzt gekocht</h2>
            <div class="today__grid">
                <book-recipe-tile v-for="recipe in cooked" :key="recipe.id" :recipe="recipe"
                                  :meta="lastCookedLabel(recipe)"></book-recipe-tile>
            </div>
        </section>

        <section v-if="upcomingPlan.length" class="today__section">
            <h2 class="today__h2">Die nächsten Tage</h2>
            <div class="soon">
                <div v-for="day in upcomingPlan" :key="day.key" class="soon__day">
                    <div class="soon__label">{{ day.label }}</div>
                    <div class="soon__entries">
                        <span v-for="entry in day.entries" :key="entry.id" class="soon__entry" @click="openPlan(entry)">
                            {{ planName(entry) }}
                        </span>
                    </div>
                </div>
            </div>
        </section>

        <section class="today__section">
            <h2 class="today__h2">
                Vorschläge
                <span v-if="suggestions.length" class="today__count">{{ suggestions.length }}</span>
            </h2>
            <div v-if="suggestions.length" class="idea">
                <a v-for="dish in suggestions" :key="dish.id" class="idea__card"
                   :href="recipeHref(dish.id)">
                    <img v-if="dish.image" class="idea__photo" :src="dish.image" alt="">
                    <span v-else class="idea__photo idea__photo--empty">{{ dish.name.slice(0, 1) }}</span>
                    <span class="idea__text">
                        <span class="idea__name">{{ dish.name }}</span>
                        <span class="idea__meta">
                            <template v-if="dish.working_time">{{ dish.working_time }} Min.</template>
                            <template v-else>—</template>
                        </span>
                    </span>
                </a>
            </div>
            <div v-else class="today__idea">
                <span class="today__idea-label">Keine Idee?</span>
                <div class="today__idea-row">
                    <v-btn rounded="xl" variant="tonal" size="small" class="today__idea-btn"
                           :to="{name: 'SearchPage', query: {time: '20'}}">bis 20 Min</v-btn>
                    <v-btn rounded="xl" variant="tonal" size="small" class="today__idea-btn"
                           :to="{name: 'SearchPage', query: {time: '30'}}">bis 30 Min</v-btn>
                    <v-btn rounded="xl" variant="tonal" size="small" class="today__idea-btn"
                           :to="{name: 'SearchPage', query: {time: '30', rating: '4'}}">schnell &amp; gut</v-btn>
                    <v-btn rounded="xl" variant="text" size="small" class="today__idea-btn"
                           prepend-icon="fa-solid fa-dice" :to="{name: 'SearchPage', query: {sortOrder: 'random'}}">
                        Überrasch mich
                    </v-btn>
                </div>
            </div>
        </section>

        <section v-if="added.length" class="today__section">
            <h2 class="today__h2">
                Neu in der Sammlung
                <span v-if="addedTotal" class="today__count">{{ added.length }} / {{ addedTotal }}</span>
                <recipe-scope-toggle class="today__scope"></recipe-scope-toggle>
            </h2>
            <div class="today__grid">
                <book-recipe-tile v-for="recipe in added" :key="recipe.id" :recipe="recipe"
                                  :meta="addedLabel(recipe)"></book-recipe-tile>
            </div>
            <!-- the shelf keeps going: one sentinel at its foot pulls the next page -->
            <div ref="addedSentinel" class="today__more">
                <span v-if="addedBusy" class="today__more-text">lädt …</span>
                <span v-else-if="addedDone" class="today__more-text today__more-text--end">
                    {{ added.length }} Rezepte, das war es.
                </span>
            </div>
        </section>

    </v-container>
</template>

<script setup lang="ts">
import {computed, onMounted, onUnmounted, ref, watch} from "vue";
import {useRouter} from "vue-router";
import {DateTime} from "luxon";
import {ApiApi, MealPlan, RecipeOverview} from "@/openapi";
import {useDjangoUrls} from "@/composables/useDjangoUrls";
import RecipeImage from "@/components/display/RecipeImage.vue";
import BookRecipeTile from "@/components/display/BookRecipeTile.vue";
import CookLogQuick from "@/components/display/CookLogQuick.vue";
import RecipeScopeToggle from "@/components/display/RecipeScopeToggle.vue";
import ModelEditDialog from "@/components/dialogs/ModelEditDialog.vue";
import {useUserPreferenceStore} from "@/stores/UserPreferenceStore";

const api = new ApiApi()
const router = useRouter()

interface Suggestion {
    id: number
    name: string
    image: string
    working_time: number
    rating: number | null
}

const plan = ref<MealPlan[]>([])
const suggestions = ref<Suggestion[]>([])
const django = useDjangoUrls()
const cooked = ref<RecipeOverview[]>([])
const added = ref<RecipeOverview[]>([])

const today = DateTime.now()

const todayLabel = computed(() => today.setLocale('de').toFormat("EEEE, d. MMMM"))

/** an entry belongs to a day when its span covers it; multi-day entries are common */
function entriesOn(day: DateTime): MealPlan[] {
    const start = day.startOf('day')
    const end = day.endOf('day')
    return plan.value.filter((entry) => {
        const from = DateTime.fromJSDate(entry.fromDate).startOf('day')
        const to = DateTime.fromJSDate(entry.toDate ?? entry.fromDate).endOf('day')
        return from <= end && to >= start
    })
}

const todayPlan = computed(() => entriesOn(today))

const upcomingPlan = computed(() => {
    const days = []
    for (let offset = 1; offset <= 6; offset++) {
        const day = today.plus({days: offset})
        const entries = entriesOn(day)
        if (entries.length) {
            days.push({key: day.toISODate()!, label: day.setLocale('de').toFormat('EEEE, d.M.'), entries})
        }
    }
    return days
})

function planName(entry: MealPlan): string {
    return entry.recipe?.name || entry.title || '(ohne Titel)'
}

function planMeta(entry: MealPlan): string {
    const parts = [entry.mealType?.name ?? entry.mealTypeName ?? '']
    if (entry.servings) parts.push(`${entry.servings} Portionen`)
    if (!entry.recipe) parts.push('Notiz')
    return parts.filter(Boolean).join(' · ')
}

function openPlan(entry: MealPlan) {
    if (!entry.recipe) return
    router.push({
        name: 'RecipeViewPage',
        params: {id: String(entry.recipe.id)},
        query: {servings: String(entry.servings ?? '')},
    })
}

/** the recipes are Django pages, not SPA routes, so a suggestion is a link */
function recipeHref(id: number): string {
    return django.getDjangoUrl(`recipe/${id}`, false)
}

/**
 * Three dishes for tonight from the picker's own engine: what is in the house,
 * what was not cooked in the last three weeks, the season, the household's
 * ratings. The ranking lives in Python, so the SPA asks for it.
 */
function loadSuggestions() {
    fetch(django.getDjangoUrl('api/plugins/kitchen/suggest'), {credentials: 'same-origin'})
        .then((response) => {
            if (!response.ok) { throw new Error(String(response.status)); }
            return response.json();
        })
        .then((body) => {
            suggestions.value = (body.results ?? []) as Suggestion[];
        })
        .catch(() => {
            // No suggestions is a quiet state, not an error: the presets stand
            // in for the row instead.
            suggestions.value = [];
        })
}

function lastCookedLabel(recipe: RecipeOverview): string {
    if (!recipe.lastCooked) return ''
    const day = DateTime.fromJSDate(recipe.lastCooked).startOf('day')
    const diff = today.startOf('day').diff(day, 'days').days
    if (diff <= 0) return 'heute gekocht'
    if (diff === 1) return 'gestern gekocht'
    if (diff < 31) return `vor ${Math.round(diff)} Tagen gekocht`
    return `zuletzt ${day.setLocale('de').toFormat('d. MMM')}`
}

function addedLabel(recipe: RecipeOverview): string {
    if (!recipe.createdAt) return ''
    return `seit ${DateTime.fromJSDate(recipe.createdAt).setLocale('de').toFormat('d. MMM')}`
}

function loadPlan() {
    api.apiMealPlanList({
        fromDate: today.minus({days: 1}).toISODate()!,
        toDate: today.plus({days: 8}).toISODate()!,
        pageSize: 100,
    }).then((r) => {
        plan.value = r.results ?? []
    }).catch(() => {
        plan.value = []
    })
}

function loadCooked() {
    // -lastcooked keeps recipes that were never cooked out of the way, so the
    // strip is the cook log without a second request per entry
    api.apiRecipeList({sortOrder: '-lastcooked', pageSize: 24}).then((r) => {
        cooked.value = (r.results as RecipeOverview[]).filter((recipe) => recipe.lastCooked).slice(0, 8)
    }).catch(() => {
        cooked.value = []
    })
}

/**
 * The collection keeps arriving while the page is read — 24 a page, newest
 * first, until the library runs out. The two curated rows above it stay exactly
 * as they were: they are the reason to open the page, not its length.
 */
const ADDED_PAGE_SIZE = 24
const prefs = useUserPreferenceStore()
const showBasics = computed(() => prefs.deviceSettings.library_showBasics)
const addedTotal = ref(0)
const addedPage = ref(0)
const addedDone = ref(false)
const addedBusy = ref(false)
const addedSentinel = ref<HTMLElement | null>(null)

function loadAdded() {
    if (addedBusy.value || addedDone.value) { return }
    addedBusy.value = true
    const page = addedPage.value + 1
    api.apiRecipeList({
        sortOrder: '-created_at',
        pageSize: ADDED_PAGE_SIZE,
        page,
        // the collection starts with the dishes; technique sheets are one flip away
        basics: showBasics.value ? undefined : 'hide',
    }).then((r) => {
        const rows = (r.results as RecipeOverview[]) ?? []
        const seen = new Set(added.value.map((recipe) => recipe.id))
        added.value = added.value.concat(rows.filter((recipe) => !seen.has(recipe.id)))
        addedPage.value = page
        addedTotal.value = r.count ?? added.value.length
        // The generated client turns a null `next` into `undefined`, so `!r.next`
        // reads "no more" on the very first page. The count is the honest
        // answer; a page shorter than 24 is the end because the server caps at
        // 100 and every page here asks for 24.
        addedDone.value = added.value.length >= r.count || rows.length < ADDED_PAGE_SIZE
    }).catch(() => {
        // A failed page is not the end of the library, but there is nothing
        // more to ask for until the reader reloads.
        addedDone.value = true
    }).finally(() => {
        addedBusy.value = false
    })
}

/** a different scope is a different shelf, so the endless scroll starts over */
watch(showBasics, () => {
    added.value = []
    addedPage.value = 0
    addedTotal.value = 0
    addedDone.value = false
    loadAdded()
})

/** the same one-screen-ahead rule as the search grid */
let addedObserver: IntersectionObserver | null = null
onMounted(() => {
    loadPlan()
    loadCooked()
    loadSuggestions()
    loadAdded()

    addedObserver = new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting)) { loadAdded() }
    }, {rootMargin: '800px 0px'})
    watch(addedSentinel, (element) => {
        addedObserver?.disconnect()
        if (element) { addedObserver?.observe(element) }
    }, {immediate: true})
})

onUnmounted(() => {
    addedObserver?.disconnect()
    addedObserver = null
})
</script>

<style scoped>
.today {
    max-width: 1100px;
    padding-bottom: 4rem;
}

.today__head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 1rem;
    margin: 1.5rem 0 1.75rem;
}

.today__title {
    font-family: 'Cormorant Garamond', Georgia, serif;
    font-size: clamp(2rem, 5vw, 2.8rem);
    font-weight: 600;
    line-height: 1.05;
    letter-spacing: -.01em;
}

.today__date {
    margin-top: .35rem;
    font-size: .92rem;
    color: rgba(var(--v-theme-on-surface), .6);
}

.today__section + .today__idea {
    display: flex;
    align-items: center;
    gap: .6rem;
    flex-wrap: wrap;
    padding: .2rem 0 1.1rem;
}

.today__idea-label {
    font-size: .84rem;
    letter-spacing: .04em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .45);
    margin-right: .2rem;
}

.today__idea-row {
    display: flex;
    gap: .45rem;
    flex-wrap: wrap;
}

.today__idea-btn {
    text-transform: none;
    letter-spacing: 0;
}

.today__section {
    margin-top: 2.25rem;
}

.today__h2 {
    display: flex;
    align-items: center;
    gap: .5rem;
    margin-bottom: .85rem;
    font-size: .74rem;
    font-weight: 700;
    letter-spacing: .12em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .55);
}

.idea {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: .7rem;
}

@media (max-width: 700px) {
    .idea {
        grid-template-columns: 1fr;
        gap: .45rem;
    }
}

.idea__card {
    display: flex;
    align-items: center;
    gap: .65rem;
    padding: .4rem;
    border: 1px solid rgba(var(--v-theme-on-surface), .1);
    border-radius: .55rem;
    text-decoration: none;
    color: inherit;
    background: rgb(var(--v-theme-surface));
}

.idea__photo {
    flex: none;
    width: 56px;
    height: 56px;
    border-radius: .4rem;
    object-fit: cover;
    background: rgba(var(--v-theme-on-surface), .06);
}

.idea__photo--empty {
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.4rem;
    color: rgba(var(--v-theme-on-surface), .35);
}

.idea__text {
    display: flex;
    flex-direction: column;
    min-width: 0;
}

.idea__name {
    font-size: .92rem;
    line-height: 1.25;
    overflow: hidden;
    text-overflow: ellipsis;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
}

.idea__meta {
    font-size: .76rem;
    color: rgba(var(--v-theme-on-surface), .5);
}

.today__scope {
    margin-left: auto;
    /* the heading is a 0.74rem uppercase label; the control keeps its own type */
    text-transform: none;
    letter-spacing: 0;
}

/* 390 px fit the label, the count and the control only by wrapping the label into
   two 91 px stubs; let the control take its own line instead */
@media (max-width: 700px) {
    .today__h2 {
        flex-wrap: wrap;
    }

    /* both rows then start at the same edge: label + count, the control under them */
    .today__scope {
        margin-left: 0;
    }
}

.today__more {
    padding: 1.1rem 0 .25rem;
    text-align: center;
}

.today__more-text {
    font-size: .78rem;
    color: rgba(var(--v-theme-on-surface), .45);
}

.today__more-text--end {
    border-top: 1px solid rgba(var(--v-theme-on-surface), .08);
    display: block;
    padding-top: .9rem;
}

.today__count {
    padding: .05rem .4rem;
    border-radius: 999px;
    background: rgba(var(--v-theme-primary), .12);
    color: rgb(var(--v-theme-primary));
    font-size: .7rem;
}

.plan {
    display: flex;
    flex-direction: column;
    gap: .5rem;
}

.plan__row {
    display: flex;
    align-items: center;
    gap: .85rem;
    padding: .6rem;
    border-radius: 14px;
    background: rgb(var(--v-theme-surface));
    box-shadow: 0 1px 2px rgba(60, 40, 25, .08), 0 10px 26px -22px rgba(60, 40, 25, .5);
}

.plan__thumb {
    flex: none;
    width: 56px;
    height: 56px;
    border-radius: 10px;
    overflow: hidden;
    cursor: pointer;
}

.plan__text {
    flex-grow: 1;
    min-width: 0;
    cursor: pointer;
}

.plan__name {
    font-weight: 600;
    line-height: 1.25;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.plan__meta {
    margin-top: .15rem;
    font-size: .78rem;
    color: rgba(var(--v-theme-on-surface), .6);
}

.plan__log {
    flex: none;
}

.today__empty {
    padding: 1.4rem 1.25rem;
    border-radius: 14px;
    border: 1px dashed rgba(var(--v-theme-on-surface), .18);
    background: rgba(var(--v-theme-surface), .55);
}

.today__empty-text {
    margin-bottom: .9rem;
    color: rgba(var(--v-theme-on-surface), .7);
}

.today__empty-actions {
    display: flex;
    flex-wrap: wrap;
    gap: .5rem;
}

.soon {
    display: flex;
    flex-direction: column;
    gap: .4rem;
}

.soon__day {
    display: flex;
    align-items: baseline;
    gap: .75rem;
    padding: .45rem .1rem;
    border-bottom: 1px solid rgba(var(--v-theme-on-surface), .07);
}

.soon__label {
    flex: none;
    width: 8.5rem;
    font-size: .78rem;
    color: rgba(var(--v-theme-on-surface), .55);
}

.soon__entries {
    display: flex;
    flex-wrap: wrap;
    gap: .35rem .9rem;
}

.soon__entry {
    font-size: .9rem;
    cursor: pointer;
}

.soon__entry:hover {
    color: rgb(var(--v-theme-primary));
}

.today__grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: .9rem;
}

@media (min-width: 700px) {
    .today__grid {
        grid-template-columns: repeat(3, minmax(0, 1fr));
    }
}

@media (min-width: 1100px) {
    .today__grid {
        grid-template-columns: repeat(4, minmax(0, 1fr));
    }
}

.today__foot {
    display: flex;
    flex-wrap: wrap;
    gap: .25rem;
    margin-top: 2.5rem;
    padding-top: 1rem;
    border-top: 1px solid rgba(var(--v-theme-on-surface), .08);
}

@media (max-width: 600px) {
    .soon__label {
        width: 6.5rem;
    }

    .today__grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}
</style>
