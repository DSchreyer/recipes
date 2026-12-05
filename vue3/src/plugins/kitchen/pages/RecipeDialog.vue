<template>
    <!-- The tap on a card: description, ingredients, numbers — without leaving
         the plan. "Rezept öffnen" is still there for the full page, but it is
         a choice now, not the only way to read what a dish is. -->
    <v-dialog :model-value="!!dish" max-width="640" scrollable @update:model-value="close">
        <v-card v-if="dish" class="pop">
            <div class="pop__art">
                <v-img v-if="dish.image" :src="img(dish.image)" cover max-height="240"></v-img>
                <v-sheet v-else class="pop__ph" color="surface-variant">
                    <span>{{ dish.name.slice(0, 1) }}</span>
                </v-sheet>
                <v-btn class="pop__close" icon="fa-solid fa-xmark" size="small" variant="text"
                       aria-label="Schließen" @click="close"></v-btn>
            </div>

            <v-card-title class="pop__title">{{ dish.name }}</v-card-title>

            <div class="pop__facts">
                <span v-if="dish.minutes"><v-icon icon="fa-regular fa-clock" size="12"></v-icon> {{ dish.minutes }}</span>
                <span v-if="dish.servings"><v-icon icon="fa-solid fa-utensils" size="12"></v-icon> {{ dish.servings }} Portionen</span>
                <span v-if="dish.vegetarian"><v-icon icon="fa-solid fa-leaf" size="12"></v-icon> vegetarisch</span>
                <span v-for="tag in dish.axes" :key="tag" class="pop__tag">{{ tag }}</span>
            </div>

            <v-card-text class="pop__body">
                <!-- Numbers first: they are the reason the popup exists. -->
                <section v-if="dish.nutrition" class="nut">
                    <p class="nut__head">Nährwerte je Portion</p>
                    <div class="nut__fd">
                        <span class="nut__fdval">{{ de(dish.nutrition.fd) }}</span>
                        <span class="nut__fdunit">FD</span>
                        <span class="nut__fdscale">Protein je 100 kcal</span>
                    </div>
                    <p class="nut__totals">
                        Ganzes Rezept: <strong>{{ dish.nutrition.protein_total }} g Protein</strong>
                        bei {{ dish.nutrition.kcal_total }} kcal.
                    </p>
                    <dl class="nut__grid">
                        <div class="nut__cell nut__cell--main">
                            <dt>Kalorien</dt>
                            <dd>{{ dish.nutrition.kcal }}<small>kcal</small></dd>
                        </div>
                        <div class="nut__cell" :class="{'nut__cell--rich': dish.nutrition.protein_rich}">
                            <dt>Protein</dt>
                            <dd>{{ grams(dish.nutrition.protein) }}<small>g</small></dd>
                        </div>
                        <div class="nut__cell">
                            <dt>Kohlenhydrate</dt>
                            <dd>{{ grams(dish.nutrition.carbs) }}<small>g</small></dd>
                        </div>
                        <div class="nut__cell">
                            <dt>Fett</dt>
                            <dd>{{ grams(dish.nutrition.fat) }}<small>g</small></dd>
                        </div>
                    </dl>
                    <p class="nut__note">
                        Aus {{ dish.nutrition.covered }} von {{ dish.nutrition.total }} Zutaten gerechnet
                        <template v-if="dish.nutrition.covered < dish.nutrition.total">
                            — der Rest ist ohne Mengenangabe in Gramm.
                        </template>
                    </p>
                </section>

                <p v-if="dish.description" class="pop__text">{{ dish.description }}</p>
                <p v-else class="pop__text pop__text--muted">Keine Beschreibung hinterlegt.</p>

                <section v-if="dish.ingredients && dish.ingredients.length" class="ing">
                    <p class="ing__head">Zutaten<template v-if="dish.servings"> für {{ dish.servings }} Portionen</template></p>
                    <ul class="ing__list">
                        <li v-for="(item, index) in dish.ingredients" :key="index">
                            <span v-if="item.amount" class="ing__amount">{{ item.amount }}</span>
                            <span class="ing__name">{{ item.name }}</span>
                        </li>
                    </ul>
                </section>

                <section v-if="dish.steps && dish.steps.length" class="steps">
                    <p class="ing__head">Zubereitung</p>
                    <ol class="steps__list">
                        <li v-for="(step, index) in dish.steps" :key="index">
                            <!-- one wrapper: the number is the grid's first column,
                                 so the header must not be a second child of the row -->
                            <div>
                                <p v-if="step.header" class="steps__header">{{ step.header }}</p>
                                <p class="steps__text">{{ step.text }}</p>
                            </div>
                        </li>
                    </ol>
                </section>
            </v-card-text>

            <v-card-actions class="pop__actions">
                <v-btn :to="{name: 'RecipeViewPage', params: {id: dish.id}}" variant="text" size="small">
                    Rezept öffnen
                </v-btn>
                <v-spacer></v-spacer>
                <v-btn color="primary" variant="flat" size="small"
                       :loading="busy === 'lock-' + iso + '-' + dish.id" @click="$emit('lock', iso, dish.id, swap)">
                    {{ swap ? 'Tauschen' : 'Einplanen' }}
                </v-btn>
            </v-card-actions>
        </v-card>
    </v-dialog>
</template>

<script setup lang="ts">
import {useDjangoUrls} from "@/composables/useDjangoUrls"
import type {DishRow} from "./DishCards.vue"

defineProps<{
    dish: DishRow | null
    iso: string
    busy: string
    swap?: boolean
}>()

const emit = defineEmits<{
    close: []
    lock: [iso: string, recipe: number, replace: boolean]
}>()

const {getDjangoUrl} = useDjangoUrls()
const img = (path: string) => getDjangoUrl(path.replace(/^\//, ""), false)
const grams = (value: number) => `${Math.round(value)}`
const de = (value: number) => String(value).replace(".", ",")
const close = () => emit("close")
</script>

<style scoped>
.pop__art {
    position: relative;
    background: rgba(var(--v-theme-on-surface), 0.05);
}

.pop__ph {
    height: 160px;
    display: grid;
    place-items: center;
    font-size: 3rem;
    opacity: 0.7;
}

.pop__close {
    position: absolute;
    top: 0.35rem;
    right: 0.35rem;
    background: rgba(var(--v-theme-surface), 0.8);
}

.pop__title {
    font-size: 1.2rem;
    font-weight: 500;
    line-height: 1.25;
    padding: 0.85rem 1.1rem 0.15rem;
    white-space: normal;
}

.pop__facts {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.25rem 0.7rem;
    padding: 0 1.1rem;
    font-size: 0.75rem;
    color: rgba(var(--v-theme-on-surface), 0.66);
}

.pop__facts .v-icon {
    opacity: 0.7;
    margin-right: 0.15rem;
}

.pop__tag {
    padding: 0.05rem 0.4rem;
    border: 1px solid rgba(var(--v-theme-on-surface), 0.18);
    border-radius: 2px;
    font-size: 0.68rem;
}

.pop__body {
    padding-top: 0.85rem !important;
}

.nut {
    border: 1px solid rgba(var(--v-theme-on-surface), 0.12);
    border-radius: 3px;
    padding: 0.55rem 0.7rem 0.45rem;
    margin-bottom: 0.9rem;
}

.nut__head,
.ing__head {
    margin: 0 0 0.45rem;
    font-size: 0.62rem;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), 0.55);
}

.nut__fd {
    display: flex;
    align-items: baseline;
    gap: 0.3rem;
    margin: 0;
}

.nut__fdval {
    font-size: 1.6rem;
    font-weight: 600;
    line-height: 1;
    font-variant-numeric: tabular-nums;
    color: rgb(var(--v-theme-primary));
}

.nut__fdunit {
    font-size: 0.7rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: rgb(var(--v-theme-primary));
    font-weight: 600;
}

.nut__fdscale {
    margin-left: 0.35rem;
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.6);
}

.nut__totals {
    margin: 0.1rem 0 0.55rem;
    padding-bottom: 0.5rem;
    border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.12);
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.6);
    font-variant-numeric: tabular-nums;
}

.nut__totals strong {
    color: rgb(var(--v-theme-on-surface));
}

.nut__grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.4rem;
    margin: 0;
}

.nut__cell {
    display: flex;
    flex-direction: column;
    gap: 0.05rem;
}

.nut__cell dt {
    font-size: 0.66rem;
    color: rgba(var(--v-theme-on-surface), 0.6);
}

.nut__cell dd {
    margin: 0;
    font-size: 1.05rem;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    line-height: 1.1;
}

.nut__cell dd small {
    margin-left: 0.15rem;
    font-size: 0.6rem;
    font-weight: 400;
    color: rgba(var(--v-theme-on-surface), 0.55);
}

.nut__cell--rich dd {
    color: rgb(var(--v-theme-primary));
    font-weight: 700;
}

.nut__note {
    margin: 0.45rem 0 0;
    font-size: 0.66rem;
    color: rgba(var(--v-theme-on-surface), 0.5);
}

.pop__text {
    margin: 0 0 0.9rem;
    font-size: 0.86rem;
    line-height: 1.55;
    white-space: pre-line;
}

.pop__text--muted {
    color: rgba(var(--v-theme-on-surface), 0.5);
}

.ing__list {
    margin: 0;
    padding: 0;
    list-style: none;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.15rem 1rem;
    font-size: 0.82rem;
}

.ing__list li {
    display: flex;
    gap: 0.4rem;
    border-bottom: 1px dotted rgba(var(--v-theme-on-surface), 0.12);
    padding-bottom: 0.15rem;
}

.ing__amount {
    min-width: 4.2rem;
    color: rgba(var(--v-theme-on-surface), 0.62);
    font-variant-numeric: tabular-nums;
}

.steps__list {
    margin: 0;
    padding: 0;
    list-style: none;
    counter-reset: step;
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
}

.steps__list > li {
    counter-increment: step;
    display: grid;
    grid-template-columns: 1.5rem minmax(0, 1fr);
    gap: 0.5rem;
}

.steps__list > li::before {
    content: counter(step);
    font-size: 0.7rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    color: rgb(var(--v-theme-primary));
    padding-top: 0.12rem;
}

.steps__header {
    margin: 0 0 0.1rem;
    font-size: 0.62rem;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), 0.55);
}

.steps__text {
    margin: 0;
    font-size: 0.84rem;
    line-height: 1.5;
}

.pop__actions {
    padding: 0.25rem 0.9rem 0.75rem;
}

@media (max-width: 560px) {
    .nut__fd {
    display: flex;
    align-items: baseline;
    gap: 0.3rem;
    margin: 0;
}

.nut__fdval {
    font-size: 1.6rem;
    font-weight: 600;
    line-height: 1;
    font-variant-numeric: tabular-nums;
    color: rgb(var(--v-theme-primary));
}

.nut__fdunit {
    font-size: 0.7rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: rgb(var(--v-theme-primary));
    font-weight: 600;
}

.nut__fdscale {
    margin-left: 0.35rem;
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.6);
}

.nut__totals {
    margin: 0.1rem 0 0.55rem;
    padding-bottom: 0.5rem;
    border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.12);
    font-size: 0.72rem;
    color: rgba(var(--v-theme-on-surface), 0.6);
    font-variant-numeric: tabular-nums;
}

.nut__totals strong {
    color: rgb(var(--v-theme-on-surface));
}

.nut__grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .ing__list {
        grid-template-columns: 1fr;
    }
}
</style>
