<template>
    <!-- Three dishes for one day. Cards, not rows: the picture is what makes
         the choice fast, and Tandoor already has the pictures. -->
    <div class="dishes">
        <div v-for="dish in day.dishes" :key="dish.id">
            <v-card variant="outlined" hover class="dish">
                <router-link :to="{name: 'RecipeViewPage', params: {id: dish.id}}" class="dish__art">
                    <v-img v-if="dish.image" :src="img(dish.image)" cover></v-img>
                    <v-sheet v-else class="dish__ph" color="surface-variant">
                        <span>{{ dish.name.slice(0, 1) }}</span>
                    </v-sheet>
                </router-link>
                <div class="dish__body">
                    <router-link class="dish__name" :to="{name: 'RecipeViewPage', params: {id: dish.id}}">
                        {{ dish.name }}
                    </router-link>
                    <p class="dish__meta">
                        <span v-if="dish.minutes" class="dish__min">{{ dish.minutes }}</span>
                        <span v-for="tag in dish.axes.slice(0, 2)" :key="tag" class="dish__tag">{{ tag }}</span>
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

defineProps<{
    day: { iso: string, dishes: { id: number, name: string, image: string | null, axes: string[], minutes: string }[] }
    busy: string
    swap?: boolean
}>()

defineEmits<{ lock: [iso: string, recipe: number, replace: boolean] }>()

const {getDjangoUrl} = useDjangoUrls()
const img = (path: string) => getDjangoUrl(path.replace(/^\//, ""), false)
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
    text-decoration: none;
    /* The frame owns the ratio, not the picture: three cards whose photos were
       shot at different proportions otherwise end up three different heights. */
    aspect-ratio: 4 / 3;
    overflow: hidden;
    background: rgba(var(--v-theme-on-surface), 0.05);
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
    gap: 0.3rem;
    padding: 0.6rem 0.7rem 0.7rem;
    flex: 1 1 auto;
}

.dish__name {
    font-size: 0.95rem;
    font-weight: 500;
    line-height: 1.25;
    color: inherit;
    text-decoration: none;
}

.dish__name:hover {
    text-decoration: underline;
}

.dish__meta {
    display: flex;
    flex-wrap: wrap;
    gap: 0.15rem 0.5rem;
    margin: 0 0 0.35rem;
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

.dish__body .v-btn {
    margin-top: auto;
}
</style>
