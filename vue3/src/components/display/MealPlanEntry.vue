<template>
    <div class="entry" :style="{'--meal-ink': ink}" :title="title"
         @pointerdown="(event: PointerEvent) => emit('press', plan, event)"
         @click="dialog = true"
         @contextmenu.prevent>
        <div class="entry__body">
            <div class="entry__title">{{ title }}</div>
            <div class="entry__meta">
                <rating-stars v-if="plan.recipe?.rating" :value="plan.recipe.rating" size="xs"
                              :show-value="false" class="entry__rating"></rating-stars>
                <i v-if="plan.shopping" class="fas fa-basket-shopping entry__cart" aria-hidden="true"></i>
            </div>
        </div>
        <!-- v-model, not activator="parent": the dialog's own root element is a
             comment while it is closed, so Vuetify had nothing to hang the click
             on and a tap on the card did nothing. -->
        <model-edit-dialog v-model="dialog" model="MealPlan" :item="plan"
                           @delete="(p: MealPlan) => emit('delete', p)"></model-edit-dialog>
    </div>
</template>

<script setup lang="ts">
import {computed, ref} from "vue";
import {MealPlan} from "@/openapi";
import ModelEditDialog from "@/components/dialogs/ModelEditDialog.vue";
import RatingStars from "@/components/display/RatingStars.vue";

/**
 * One planned meal inside a slot of the week planner. The whole card is the link to the
 * editor (Vuetify's `activator: 'parent'`), and the drag handle is the card itself.
 */
const props = defineProps<{ plan: MealPlan }>()

const emit = defineEmits({
    /** pointerdown, not dragstart: touch browsers never fire the HTML5 drag events */
    press: (plan: MealPlan, event: PointerEvent) => true,
    delete: (plan: MealPlan) => true,
})

const dialog = ref(false)

const title = computed(() => {
    if (props.plan.title) return props.plan.title
    return props.plan.recipe?.name ?? 'ERROR'
})

const INK: Record<string, string> = {
    'frühstück': '#c08a35',
    'mittagessen': '#6f8f5c',
    'abendessen': '#5a7590',
    'snack': '#b06a5c',
}

const NEUTRAL = ['#888888', '#808080', '#8c8c8c', '#999999', '#aaaaaa', '']

const ink = computed(() => {
    const configured = (props.plan.mealType?.color ?? '').toLowerCase()
    if (configured && !NEUTRAL.includes(configured)) return configured
    const name = (props.plan.mealType?.name ?? '').toLocaleLowerCase('de')
    for (const key in INK) {
        if (name.includes(key)) return INK[key]
    }
    return 'rgb(var(--v-theme-primary))'
})
</script>

<style scoped>
.entry {
    display: flex;
    border-radius: 8px;
    background: color-mix(in srgb, var(--meal-ink) 12%, rgb(var(--v-theme-surface)));
    box-shadow: inset 3px 0 0 0 var(--meal-ink);
    cursor: pointer;
    overflow: hidden;
    /* a long press must not select the title or raise the iOS callout, it drags */
    user-select: none;
    -webkit-user-select: none;
    -webkit-touch-callout: none;
    transition: box-shadow .15s ease, transform .15s ease;
}

.entry:hover {
    transform: translateY(-1px);
    box-shadow: inset 3px 0 0 0 var(--meal-ink), 0 6px 14px -10px rgba(60, 40, 25, .6);
}

.entry__body {
    min-width: 0;
    flex-grow: 1;
    padding: 5px 7px 5px 9px;
}

.entry__title {
    font-size: .78rem;
    font-weight: 600;
    line-height: 1.25;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    word-break: break-word;
}

.entry__meta {
    display: flex;
    align-items: center;
    gap: 5px;
    min-height: .9em;
}

.entry__rating {
    font-size: .66rem;
    color: rgb(var(--v-theme-star));
    opacity: .85;
}

.entry__cart {
    font-size: .58rem;
    color: color-mix(in srgb, var(--meal-ink) 70%, transparent);
}
</style>
