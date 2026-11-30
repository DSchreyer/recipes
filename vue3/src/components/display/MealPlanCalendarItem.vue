<template>
    <div class="cv-item cv-meal"
         :class="[value.classes, {'cv-meal--compact': compact}]"
         :style="{'top': itemTop, 'height': itemHeight, '--meal-ink': ink}"
         :draggable="true"
         :title="itemTitle"
         @dragstart="emit('onDragStart', value, $event)">
        <span class="cv-meal__accent" aria-hidden="true"></span>

        <div class="cv-meal__body">
            <div class="cv-meal__title">{{ itemTitle }}</div>
            <div v-if="!compact" class="cv-meal__meta">
                <span class="cv-meal__type">{{ typeName }}</span>
                <rating-stars v-if="mealPlan.recipe?.rating" :value="mealPlan.recipe.rating" size="xs"
                              :show-value="false" class="cv-meal__rating"></rating-stars>
            </div>
        </div>

        <i v-if="mealPlan.shopping" class="fas fa-basket-shopping cv-meal__cart" aria-hidden="true"></i>

        <model-edit-dialog model="MealPlan" :item="mealPlan"
                           @delete="(args: MealPlan) => emit('delete', args)"></model-edit-dialog>
    </div>
</template>

<script setup lang="ts">
import {computed, PropType} from "vue";
import {IMealPlanNormalizedCalendarItem} from "@/types/MealPlan";
import ModelEditDialog from "@/components/dialogs/ModelEditDialog.vue";
import RatingStars from "@/components/display/RatingStars.vue";
import {MealPlan} from "@/openapi";

/**
 * A planned meal on the calendar: a coloured spine, the dish, and the meal it belongs
 * to. The photo that used to sit in the left half of every block was 56px of cropped
 * thumbnail at calendar size — it made the grid read as a photo wall and left the
 * title three words wide. The kitchen's colours carry the meal type instead.
 */
const emit = defineEmits({
    onDragStart: (value: IMealPlanNormalizedCalendarItem, event: DragEvent) => {
        return true
    },
    delete: (value: MealPlan) => {
        return true
    }
})

let props = defineProps({
    value: {type: {} as PropType<IMealPlanNormalizedCalendarItem>, required: true},
    itemHeight: {type: String,},
    itemTop: {type: String,},
    detailedItems: {type: Boolean, default: true}
})

const mealPlan = computed(() => {
    return props.value.originalItem.mealPlan
})

const itemTitle = computed(() => {
    if (mealPlan.value.title != null && mealPlan.value.title !== "") {
        return mealPlan.value.title
    } else if (mealPlan.value.recipe != undefined) {
        return mealPlan.value.recipe.name
    } else {
        return 'ERROR'
    }
})

/** the month view gives each entry 26px; only the title fits there */
const compact = computed(() => props.itemHeight === '1.6rem')

const typeName = computed(() => mealPlan.value.mealType?.name ?? mealPlan.value.mealTypeName ?? '')

/** every meal type ships with the same grey; the name decides until someone sets a colour */
const INK: Record<string, string> = {
    'frühstück': '#c08a35',
    'mittagessen': '#6f8f5c',
    'abendessen': '#5a7590',
    'snack': '#b06a5c',
}

const NEUTRAL = ['#888888', '#808080', '#8c8c8c', '#999999', '#aaaaaa', '']

const ink = computed(() => {
    const configured = (mealPlan.value.mealType?.color ?? '').toLowerCase()
    if (configured && !NEUTRAL.includes(configured)) return configured
    const name = typeName.value.toLocaleLowerCase('de')
    for (const key in INK) {
        if (name.includes(key)) return INK[key]
    }
    return 'rgb(var(--v-theme-primary))'
})
</script>

<style scoped>
.cv-meal {
    display: flex;
    align-items: stretch;
    gap: 0;
    padding: 0;
    border: 0;
    white-space: normal;
    overflow: hidden;
    cursor: pointer;
}

.cv-meal__accent {
    flex: none;
    width: 4px;
    background: var(--meal-ink);
}

.cv-meal__body {
    display: flex;
    flex-direction: column;
    /* tight on purpose: the slot is 56px tall in a week, 26px in a month */
    justify-content: center;
    gap: 1px;
    flex-grow: 1;
    min-width: 0;
    padding: 2px 6px 2px 7px;
}

.cv-meal__title {
    font-size: .76rem;
    font-weight: 600;
    line-height: 1.2;
    color: rgb(var(--v-theme-on-surface));
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    word-break: break-word;
}

.cv-meal__meta {
    display: flex;
    align-items: center;
    gap: 6px;
    min-height: .95em;
}

.cv-meal__type {
    font-size: .62rem;
    font-weight: 600;
    letter-spacing: .06em;
    text-transform: uppercase;
    color: color-mix(in srgb, var(--meal-ink) 78%, rgb(var(--v-theme-on-surface)));
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
}

.cv-meal__rating {
    flex: none;
    margin-left: auto;
    font-size: .68rem;
    color: rgb(var(--v-theme-star));
    opacity: .85;
}

.cv-meal__cart {
    position: absolute;
    top: 3px;
    right: 4px;
    font-size: .58rem;
    color: color-mix(in srgb, var(--meal-ink) 70%, transparent);
}

/* a month cell is 26px: one line of title, no meta, no room for a second row */
.cv-meal--compact .cv-meal__body {
    padding: 0 4px 0 6px;
}

.cv-meal--compact .cv-meal__title {
    -webkit-line-clamp: 1;
    font-size: .72rem;
}

.cv-meal--compact .cv-meal__cart {
    top: 2px;
    right: 3px;
}
</style>
