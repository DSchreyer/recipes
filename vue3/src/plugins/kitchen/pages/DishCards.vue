<template>
    <!-- Three dishes for one day. Cards, not rows: the picture is what makes
         the choice fast, and Tandoor already has the pictures.
         A tap opens the popup; it does not leave the plan. -->
    <div class="dishes">
        <div v-for="dish in day.dishes" :key="dish.id">
            <v-card variant="outlined" hover class="dish">
                <button type="button" class="dish__art" :aria-label="`${dish.name} ansehen`" @click="$emit('open', dish)">
                    <v-img v-if="dish.image" :src="img(dish.image)" cover></v-img>
                    <v-sheet v-else class="dish__ph" color="surface-variant">
                        <span>{{ dish.name.slice(0, 1) }}</span>
                    </v-sheet>
                    <span class="dish__zoom"><v-icon icon="fa-solid fa-expand" size="12"></v-icon></span>
                </button>
                <div class="dish__body">
                    <button type="button" class="dish__name" @click="$emit('open', dish)">{{ dish.name }}</button>
                    <!-- Why this card is on screen: in a Mischung each one has a job. -->
                    <span v-if="dish.role" class="dish__role" :class="`dish__role--${dish.role}`">{{ roleLabel(dish.role) }}</span>
                    <p class="dish__meta">
                        <span v-if="dish.minutes" class="dish__min">{{ dish.minutes }}</span>
                        <span v-for="tag in dish.axes.slice(0, 2)" :key="tag" class="dish__tag">{{ tag }}</span>
                    </p>
                    <!-- The numbers the household actually weighs a dinner by. -->
                    <p v-if="dish.nutrition" class="dish__nut">
                        <span class="dish__fd" :class="{'dish__fd--high': dish.nutrition.fd >= 7}"
                              title="FD: Gramm Protein je 100 kcal">
                            FD {{ de(dish.nutrition.fd) }}
                        </span>
                        <span class="dish__kcal">{{ dish.nutrition.kcal }} kcal</span>
                        <span class="dish__prot" :class="{'dish__prot--rich': dish.nutrition.protein_rich}">
                            {{ grams(dish.nutrition.protein) }} Protein
                        </span>
                    </p>
                    <v-btn block variant="flat" color="primary" size="small"
                           :loading="busy === 'lock-' + day.iso + '-' + dish.id"
                           @click="$emit('lock', day.iso, dish.id, swap)">{{ swap ? 'Tauschen' : 'Einplanen' }}
                    </v-btn>
                </div>
            </v-card>
        </div>
    </div>
</template>

<script setup lang="ts">
import {useDjangoUrls} from "@/composables/useDjangoUrls"

export interface Nutrition {
    kcal: number
    protein: number
    carbs: number
    fat: number
    covered: number
    total: number
    protein_rich: boolean
    fd: number
    kcal_total: number
    protein_total: number
}

export interface DishRow {
    id: number
    name: string
    image: string | null
    axes: string[]
    minutes: string
    vegetarian?: boolean
    main?: string
    role?: string
    nutrition?: Nutrition | null
    description?: string
    servings?: number | null
    ingredients?: { amount: string, name: string, note?: string }[]
    steps?: { text: string, header: string }[]
}

defineProps<{
    day: { iso: string, dishes: DishRow[] }
    busy: string
    swap?: boolean
}>()

defineEmits<{
    lock: [iso: string, recipe: number, replace: boolean]
    open: [dish: DishRow]
}>()

const {getDjangoUrl} = useDjangoUrls()

// A card in a Mischung has a job; saying which one is the difference between a
// set of suggestions and a set that was put together on purpose.
const ROLE_LABELS: Record<string, string> = {
    protein: "Viel Protein",
    veg: "Vegetarisch",
    quick: "Schnell",
}
const roleLabel = (role: string) => ROLE_LABELS[role] ?? ""
const img = (path: string) => getDjangoUrl(path.replace(/^\//, ""), false)
// "42,0 g" is a tabular column; "42 g" is a sentence. Nobody needs the tenth.
const grams = (value: number) => `${Math.round(value)} g`
// German writes 4,7 — the app speaks German everywhere else.
const de = (value: number) => String(value).replace(".", ",")
</script>

<style scoped>
.dishes {
    display: grid;
    /* A plain grid, not v-row/v-col: v-col's gutters started the cards eight
       pixels inside the day heading, which reads as a jitter down the page. */
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-top: 0.6rem;
}

@media (max-width: 900px) {
    .dishes {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}

@media (max-width: 560px) {
    .dishes {
        grid-template-columns: 1fr;
    }
}

.dish {
    height: 100%;
    display: flex;
    flex-direction: column;
}

.dish__art {
    display: block;
    width: 100%;
    padding: 0;
    border: 0;
    cursor: pointer;
    position: relative;
    /* The frame owns the ratio, not the picture: three cards whose photos were
       shot at different proportions otherwise end up three different heights. */
    aspect-ratio: 4 / 3;
    overflow: hidden;
    background: rgba(var(--v-theme-on-surface), 0.05);
}

.dish__zoom {
    position: absolute;
    right: 0.4rem;
    bottom: 0.4rem;
    display: grid;
    place-items: center;
    width: 22px;
    height: 22px;
    border-radius: 50%;
    color: rgb(var(--v-theme-on-surface));
    background: rgba(var(--v-theme-surface), 0.82);
    opacity: 0;
    transition: opacity 0.15s ease;
}

.dish__art:hover .dish__zoom,
.dish__art:focus-visible .dish__zoom {
    opacity: 1;
}

.dish__art .v-img {
    height: 100%;
    width: 100%;
}

.dish__ph {
    height: 100%;
    display: grid;
    place-items: center;
    font-size: 2.25rem;
    opacity: 0.7;
}

.dish__body {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    padding: 0.6rem 0.7rem 0.7rem;
    flex: 1 1 auto;
}

.dish__name {
    padding: 0;
    border: 0;
    background: none;
    text-align: left;
    font: inherit;
    font-size: 0.95rem;
    font-weight: 500;
    line-height: 1.25;
    color: inherit;
    cursor: pointer;
}

.dish__name:hover {
    text-decoration: underline;
}

/* The card's job in a Mischung. Muted, because it explains the card — it is
   not a reason to cook it. */
.dish__role {
    align-self: flex-start;
    margin-top: 2px;
    padding: 1px 7px;
    border-radius: 999px;
    font-size: 0.66rem;
    letter-spacing: 0.02em;
    text-transform: uppercase;
    font-weight: 600;
    background: rgba(var(--v-theme-on-surface), 0.07);
    color: rgba(var(--v-theme-on-surface), 0.7);
}

.dish__role--protein {
    background: rgba(198, 40, 40, 0.1);
    color: rgb(150, 30, 30);
}

.dish__role--veg {
    background: rgba(46, 125, 50, 0.11);
    color: rgb(32, 100, 38);
}

.dish__role--quick {
    background: rgba(2, 119, 189, 0.1);
    color: rgb(2, 95, 150);
}

.dish__meta {
    display: flex;
    flex-wrap: wrap;
    gap: 0.15rem 0.5rem;
    margin: 0;
    font-size: 0.7rem;
    color: rgba(var(--v-theme-on-surface), 0.6);
}

.dish__min {
    font-variant-numeric: tabular-nums;
}

/* "60 Min Kartoffel Punjab" reads as one word without a break between them. */
.dish__meta > * + *::before {
    content: "·";
    padding-right: 0.4rem;
    opacity: 0.55;
}

.dish__nut {
    display: flex;
    flex-wrap: wrap;
    gap: 0.15rem 0.45rem;
    margin: 0 0 0.35rem;
    font-size: 0.74rem;
    font-variant-numeric: tabular-nums;
    color: rgba(var(--v-theme-on-surface), 0.8);
}

.dish__nut > * + *::before {
    content: "·";
    padding-right: 0.35rem;
    opacity: 0.45;
}

.dish__prot {
    color: rgb(var(--v-theme-primary));
}

/* The household's own unit: protein against kcal, so a small plate and a big
   one sit on the same scale. */
.dish__fd {
    font-weight: 600;
    letter-spacing: 0.02em;
}

.dish__fd--high {
    color: rgb(var(--v-theme-primary));
    font-weight: 700;
}

/* 25 g and up is a third of the day: that one is worth saying out loud. */
.dish__prot--rich {
    font-weight: 700;
}

.dish__body .v-btn {
    margin-top: auto;
}
</style>
