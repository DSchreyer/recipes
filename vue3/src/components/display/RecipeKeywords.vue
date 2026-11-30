<template>
    <div v-if="keywords && keywords.length" class="mk">
        <div class="mk__head">
            <span class="mk__label">Merkmale</span>
            <button v-if="moreCount > 0" type="button" class="mk__toggle"
                    :aria-expanded="expanded" @click="expanded = !expanded">
                <span v-if="expanded">weniger</span>
                <span v-else>+{{ moreCount }} Merkmale</span>
                <i class="fas" :class="expanded ? 'fa-chevron-up' : 'fa-chevron-down'" aria-hidden="true"></i>
            </button>
        </div>

        <!-- one chip per axis: what the dish is, where it comes from, how much work -->
        <div class="mk__chips">
            <v-chip v-for="chip in chips" :key="chip.axis" size="x-small" label variant="tonal"
                    class="mk__chip" :to="target(chip.id)">{{ chip.value }}</v-chip>
        </div>

        <v-expand-transition>
            <div v-if="expanded" class="mk__panel">
                <section v-for="group in rest" :key="group.axis" class="mk__group">
                    <h3 class="mk__axis">{{ group.axis }}</h3>
                    <div class="mk__chips">
                        <v-chip v-for="value in group.values" :key="value.value" size="x-small" label
                                variant="outlined" class="mk__chip" :to="target(value.id)">{{ value.value }}
                        </v-chip>
                    </div>
                </section>
            </div>
        </v-expand-transition>
    </div>
</template>

<script setup lang="ts">
import {computed, PropType, ref} from "vue";
import {Keyword, KeywordLabel} from "@/openapi";
import {axisChips, groupedKeywords} from "@/utils/recipe_axes";
import type {KeywordGroup} from "@/utils/recipe_axes";
import {useUserPreferenceStore} from "@/stores/UserPreferenceStore.ts";

/**
 * The recipe page used to print every keyword it carries — 22 to 30 on a hand-kept
 * recipe, half of them English and German names for the same thing, six rows of chips
 * above the description. Collapsed it is one line: four axis chips and the count of
 * what is behind them; the rest stays one click away, grouped by axis.
 */
const props = defineProps({
    keywords: Array as PropType<Array<Keyword> | Array<KeywordLabel> | undefined>,
})

const expanded = ref(false)

const chips = computed(() => axisChips(props.keywords))

const groups = computed(() => groupedKeywords(props.keywords))

/** only what the summary chips do not already say, so expanding adds information */
const rest = computed<KeywordGroup[]>(() => {
    const shown = new Set(chips.value.map(c => c.value.toLocaleLowerCase('de')))
    return groups.value
        .map(group => ({
            axis: group.axis,
            values: group.values.filter(v => !shown.has(v.value.toLocaleLowerCase('de'))),
        }))
        .filter(group => group.values.length > 0)
})

const moreCount = computed(() => rest.value.reduce((n, g) => n + g.values.length, 0))

function target(id?: number) {
    if (!id || !useUserPreferenceStore().isAuthenticated) return undefined
    return {name: 'SearchPage', query: {keywords: id}}
}
</script>

<style scoped>
.mk__head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: .5rem;
    margin-bottom: .25rem;
}

.mk__label {
    font-size: .68rem;
    font-weight: 700;
    letter-spacing: .12em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .5);
}

.mk__toggle {
    display: inline-flex;
    align-items: center;
    gap: .35rem;
    padding: 0;
    border: 0;
    background: none;
    font-size: .74rem;
    color: rgba(var(--v-theme-on-surface), .55);
    cursor: pointer;
}

.mk__toggle:hover,
.mk__toggle:focus-visible {
    color: rgb(var(--v-theme-primary));
}

.mk__toggle i {
    font-size: .6rem;
}

.mk__chips {
    display: flex;
    flex-wrap: wrap;
    gap: .25rem;
}

.mk__chip {
    /* the chips are labels here, not buttons: same height, no inner padding drift */
    text-transform: none;
}

.mk__panel {
    margin-top: .6rem;
    padding-top: .55rem;
    border-top: 1px solid rgba(var(--v-theme-on-surface), .08);
}

.mk__group + .mk__group {
    margin-top: .7rem;
}

.mk__axis {
    margin-bottom: .3rem;
    font-size: .64rem;
    font-weight: 700;
    letter-spacing: .1em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .45);
}
</style>
